#!/usr/bin/env python3
"""Validate cited claims in a knowledge note against the git tree.

Usage:
    python3 validate-claims.py [--repo DIR] [--as TARGET] <file>...

    --repo DIR   Repository whose tree the citations are checked against.
                 Default: the repository holding the file, else the one
                 holding the current directory. Pass it for notes kept
                 outside the repository, such as memory files.
    --as TARGET  Check a draft (one file) as if it were saved at TARGET, so
                 relative links resolve from where the text will live.

Exit codes:
    0 — nothing flagged
    1 — one or more flags need adjudication (report on stdout)
    2 — usage error (bad arguments, missing, unreadable, or non-UTF-8 file)

Scope: mechanical grounding checks on a note's *body* (YAML frontmatter is
skipped). It checks the body's citations against the repository:

    1. Cited repo-relative paths (backticked, containing at least one '/',
       or a slash-less file name with a line suffix such as `Makefile:40`
       when that file exists) exist in the working tree, including already-absolute citations that
       fall inside the repo (rewritten to repo-relative before candidacy).
       Tokens containing '../' resolve from the note's directory (those
       escaping the repo are skipped), and a token missing at the repository
       root also counts when it names a file beside the note, since a nested
       instruction file cites paths relative to its own folder. Misses tracked at HEAD or the
       upstream default branch still count as real paths and are classified
       (deleted/uncommitted vs stale checkout). Tokens missing everywhere
       are flagged only when path-shaped (a trailing-slash directory found
       nowhere is a NOTE, since it often names a folder outside the repo);
       slash-delimited identifiers
       (branch names, git refs, provider/model IDs) and slash-prefixed
       URL routes are skipped. A `:N` or `:A-B` suffix on a path that
       exists in the working tree is also checked: a line, or range end,
       past the end of that file is flagged as a stale line number.
    2. Cited commit SHAs (7-40 hex chars with at least one digit and one
       a-f letter) resolve to commits, classified by reachability from
       HEAD and the upstream default branch. Session ids, content hashes
       and blob hashes are hex too, so an unresolvable hex word is
       reported in one of two tiers rather than asserted to be fabricated:
       FLAG when the text right before it presents it as a commit (a
       likely fabricated citation), NOTE otherwise (an identifier this
       script cannot classify). A commit pinned to another repository
       (owner/repo@<sha>, or a commit URL naming a repository that is not
       one of this checkout's remotes) is a NOTE too: it cannot be checked
       here. Only FLAG affects the exit code. The
       cue vocabulary therefore ranks confidence; it does not decide
       whether an item is surfaced, so a phrasing it misses is reported
       one tier down instead of disappearing.
    3. Relative markdown link targets resolve from the note's location
       (links inside code spans and fenced code blocks are skipped).
    4. Leftover template placeholders: unresolved {{...}} tokens are
       flagged; bare TODO, TBD, and FIXME words are reported as NOTE, since
       a note may name them on purpose. Inline code spans and fenced code
       blocks are masked first, so a {{...}} shown as documented syntax
       (Handlebars, a CI variable) is not mistaken for a leftover; only a
       bare token in prose is reported.

Flags are adjudication input, NOT hard failures, and the script never
rewrites a file — a note may legitimately cite a path that a change it
records removed. The agent decides per flag: fix, annotate as historical,
or confirm intentional. Only the summary exit code distinguishes "clean"
from "needs a look".

The script never touches the network (no fetch); classification uses
whatever refs exist locally. Run a best-effort `git fetch --quiet` first
when freshness matters. Pure stdlib (no third-party deps).
"""
from __future__ import annotations

import os
import re
import subprocess
import sys

# Tokens containing these are placeholders/examples, not real citations.
PLACEHOLDER_CHARS = set("<>{}*$")
PLACEHOLDER_SUBSTRINGS = ("path/to", "...", "…")

SHA_RE = re.compile(r"\b[0-9a-f]{7,40}\b")
# Words that name a commit or a commit operation, so a hex token right after
# one is a commit citation. Words naming some other git object ("blob", "tree"),
# any hash ("sha"), and the bare tool name ("git", which precedes every object
# kind equally) are deliberately absent — they are what the flag used to mistake
# for commits.
COMMIT_WORDS = frozenset(
    "commit commits committed committing revision revisions rev revs "
    "revert reverts reverted cherry-pick cherry-picked rebase rebased "
    "bisect bisected".split()
)
# A hex token is also a citation when the sentence attributes a change landing
# in this repository to it: "landed in <sha>", "resolved by <sha>". Both halves
# are needed. The preposition alone attributes without saying what to, so it
# would read "recorded at <digest>" as a commit; the verb alone does not point
# at the token. Membership below is that condition, not a tally of phrasings
# seen so far: a verb belongs when it says a change landed, and does not when
# it says an identifier was assigned or a value stored.
CITATION_VERBS = frozenset(
    "fixed fix fixes landed lands land introduced introduces introduce "
    "shipped ships ship merged merges merge resolved resolves resolve "
    "reverted reverts broke breaks broken caused causes regressed "
    "added adds removed removes released releases".split()
)
CITATION_PREPS = frozenset(("in", "by", "at", "with"))
# The pin form that names a commit is owner/repo@<sha>. A bare "@" is not it:
# it also prefixes account names and image tags, whose identifiers are hex too.
REPO_PIN_RE = re.compile(r"(?<![\w./@-])([\w.-]+)/([\w.-]+)@$")
# A commit URL: https://<host>/<owner>/<repo>/commit/<sha> (GitHub, GitLab's
# /-/commit/, and a pull request's /pull/<n>/commits/<sha>).
COMMIT_URL_RE = re.compile(
    r"https?://[^/\s]+/([\w.-]+)/([\w.-]+)/(?:-/)?(?:pull/\d+/)?commits?/$"
)
REMOTE_RE = re.compile(r"[:/]([\w.-]+)/([\w.-]+?)(?:\.git)?/?$")
BACKTICK_RE = re.compile(r"`([^`\n]+)`")
MD_LINK_RE = re.compile(r"\[[^\]]*\]\(([^)\s]+)\)")
FENCE_RE = re.compile(r"^\s*(`{3,}|~{3,})(.*)$")
PLACEHOLDER_RE = re.compile(r"\{\{[^}\n]*\}\}")
TODO_RE = re.compile(r"\b(?:TODO|TBD|FIXME)\b")


def usage_fail(msg: str) -> "NoReturn":
    sys.stderr.write(f"validate-claims: {msg}\n")
    sys.exit(2)


def git(args: list[str], cwd: str) -> tuple[int, str]:
    try:
        result = subprocess.run(
            ["git", *args],
            cwd=cwd,
            capture_output=True,
            text=True,
            timeout=30,
        )
        return result.returncode, result.stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        return 1, ""


def split_body(text: str) -> tuple[str, int]:
    """Return (body, 1-indexed line number the body starts on).

    Skips YAML frontmatter when present so frontmatter fields are not
    scanned as body citations.
    """
    lines = text.split("\n")
    if lines and lines[0].rstrip() == "---":
        for i in range(1, len(lines)):
            if lines[i].rstrip() == "---":
                return "\n".join(lines[i + 1 :]), i + 2
    return text, 1


def is_path_candidate(token: str, *, known_path: bool = False) -> bool:
    if any(ch.isspace() for ch in token):
        return False
    if not known_path and "/" not in token:
        return False
    if "://" in token or token.startswith(("http", "#", "/", "~")):
        return False
    if token.startswith(("origin/", "upstream/", "refs/")):
        return False  # git refs, not repo paths
    if PLACEHOLDER_CHARS & set(token):
        return False
    if any(sub in token for sub in PLACEHOLDER_SUBSTRINGS):
        return False
    return True


def is_path_shaped(token: str, base: str) -> bool:
    """Distinguish a path citation from a slash-delimited identifier
    (branch name, provider/model ID) among tokens found nowhere in git."""
    segments = token.split("/")
    if re.search(r"\.[A-Za-z0-9]{1,8}$", segments[-1]):
        return True
    if token.endswith("/"):
        return True
    return os.path.isdir(os.path.join(base, segments[0]))


def mask_code(lines: list[str]) -> list[str]:
    """Blank out fenced code blocks and inline code spans, preserving line
    count and length. Illustrative {{...}} in quoted code must not read as a
    leftover placeholder; only bare tokens in prose should."""
    masked: list[str] = []
    fence: str | None = None  # active fence run (e.g. "```"), or None
    for line in lines:
        m = FENCE_RE.match(line)
        if fence is None and m:
            fence = m.group(1)
            masked.append(" " * len(line))
            continue
        if fence is not None:
            # CommonMark: a closing fence is the same char, at least as long,
            # and followed only by whitespace — an info string (```json) opens
            # but never closes, so it stays block content.
            if (
                m
                and m.group(1)[0] == fence[0]
                and len(m.group(1)) >= len(fence)
                and not m.group(2).strip()
            ):
                fence = None
            masked.append(" " * len(line))
            continue
        masked.append(BACKTICK_RE.sub(lambda x: " " * len(x.group(0)), line))
    return masked


def pinned_repo(prefix: str) -> tuple[str, str] | None:
    """The (owner, repo) a hex word is pinned to, when the text right before
    it is an owner/repo@ pin or a commit URL; None otherwise."""
    m = REPO_PIN_RE.search(prefix) or COMMIT_URL_RE.search(prefix)
    if not m:
        return None
    repo = m.group(2)
    if repo.endswith(".git"):
        repo = repo[:-4]
    return m.group(1).lower(), repo.lower()


def remote_repos(repo_root: str) -> set[tuple[str, str]]:
    """(owner, repo) of every remote of this checkout, lowercased."""
    code, names = git(["remote"], repo_root)
    found: set[tuple[str, str]] = set()
    if code != 0:
        return found
    for name in names.split():
        code, urls = git(["remote", "get-url", "--all", name], repo_root)
        if code != 0:
            continue
        for url in urls.splitlines():
            m = REMOTE_RE.search(url.strip())
            if m:
                found.add((m.group(1).lower(), m.group(2).lower()))
    return found


def cites_a_commit(prefix: str) -> bool:
    """True when the text just before a hex word presents it as a commit.

    Only the last few words on the same line count: a cue further away
    ("the git history shows session 7e6861b4") describes the surroundings,
    not the token. Digits are word characters so a hash named after its
    algorithm ("SHA256") stays one non-cue word, and command flags drop out
    first so `git show --format=%H <sha>` reads like `git show <sha>`.
    """
    if REPO_PIN_RE.search(prefix):
        return True  # owner/repo@<sha> pins a commit
    unflagged = " ".join(w for w in prefix.split() if not w.startswith("-"))
    words = [
        w.lower() for w in re.findall(r"[A-Za-z][A-Za-z0-9-]*", unflagged)[-3:]
    ]
    if any(word in COMMIT_WORDS for word in words):
        return True
    return (
        len(words) >= 2
        and words[-1] in CITATION_PREPS
        and words[-2] in CITATION_VERBS
    )


LINE_REF_RE = re.compile(r":(\d+)(?:-(\d+))?$")


def trim_token(token: str) -> str:
    return token.strip().rstrip(".,;")


def cited_line_end(token: str) -> int | None:
    m = LINE_REF_RE.search(trim_token(token))
    if not m:
        return None
    return int(m.group(2) or m.group(1))


def count_lines(path: str) -> int | None:
    try:
        with open(path, "rb") as f:
            data = f.read()
    except OSError:
        return None
    return data.count(b"\n") + (1 if data and not data.endswith(b"\n") else 0)


def normalize_path(token: str) -> str:
    token = LINE_REF_RE.sub("", trim_token(token))
    if token.startswith("./"):
        token = token[2:]
    return token


def strip_repo_prefix(token: str, base: str) -> str:
    """Rewrite an already-absolute path inside the repo to repo-relative.

    Relative tokens, URL routes, and out-of-repo absolute paths are
    unchanged so the existing candidacy guard still drops them. Realpath
    both sides so a host where /tmp is a symlink still matches. A
    successful rewrite is slash-normalized so Windows relpath output
    stays a candidate.
    """
    if not os.path.isabs(token):
        return token
    try:
        rel = os.path.relpath(os.path.realpath(token), os.path.realpath(base))
    except ValueError:
        return token
    if rel == ".." or rel.startswith(".." + os.sep):
        return token
    return rel.replace("\\", "/")


def parse_args(argv: list[str]) -> tuple[list[str], str | None, str | None]:
    usage = (
        f"usage: {os.path.basename(argv[0])} [--repo DIR] [--as TARGET] <file>..."
    )
    files: list[str] = []
    repo: str | None = None
    target: str | None = None
    args = argv[1:]
    i = 0
    while i < len(args):
        arg = args[i]
        if arg in ("--repo", "--as"):
            if i + 1 >= len(args):
                usage_fail(f"{arg} needs a value\n{usage}")
            if arg == "--repo":
                repo = args[i + 1]
            else:
                target = args[i + 1]
            i += 2
            continue
        if arg in ("-h", "--help"):
            print(usage)
            sys.exit(0)
        if arg.startswith("--"):
            usage_fail(f"unknown option {arg}\n{usage}")
        files.append(arg)
        i += 1
    if not files:
        usage_fail(usage)
    if target is not None and len(files) != 1:
        usage_fail("--as takes exactly one file")
    if repo is not None and not os.path.isdir(repo):
        usage_fail(f"not a directory: {repo}")
    for path in files:
        if not os.path.isfile(path):
            usage_fail(f"file not found: {path}")
    return files, repo, target


def main(argv: list[str]) -> int:
    files, repo, target = parse_args(argv)
    status = 0
    for i, path in enumerate(files):
        if len(files) > 1:
            if i:
                print()
            print(f"== {path}")
        status = max(status, check(path, target or path, repo))
    return status


def check(doc_path: str, target: str, repo_opt: str | None) -> int:
    try:
        with open(doc_path, encoding="utf-8") as f:
            text = f.read()
    except UnicodeDecodeError:
        usage_fail(f"not UTF-8 text: {doc_path}")
    except OSError as exc:
        usage_fail(f"cannot read {doc_path}: {exc.strerror or exc}")

    # Links and ../ citations resolve from where the text lives (or will live).
    doc_dir = os.path.dirname(os.path.abspath(target))
    if not os.path.isdir(doc_dir):
        usage_fail(f"directory of --as target does not exist: {doc_dir}")
    body, body_start = split_body(text)
    body_lines = body.split("\n")

    def loc_suffix(*needles: str) -> str:
        """Line of the first needle found, trying the needles in order."""
        for needle in needles:
            for i, line in enumerate(body_lines):
                if needle in line:
                    return f" (line {body_start + i})"
        return ""

    infos: list[str] = []
    notes: list[str] = []
    flags: list[str] = []

    # --- Repo context -----------------------------------------------------
    repo_root = ""
    for start in ([repo_opt] if repo_opt else [doc_dir, os.getcwd()]):
        code, repo_root = git(["rev-parse", "--show-toplevel"], start)
        if code == 0 and repo_root:
            break
    in_git = code == 0 and bool(repo_root)
    upstream: str | None = None
    if in_git:
        code, ref = git(["rev-parse", "--abbrev-ref", "origin/HEAD"], repo_root)
        if code == 0 and ref:
            upstream = ref
        else:
            for candidate in ("origin/main", "origin/master"):
                code, _ = git(
                    ["rev-parse", "--verify", "--quiet", candidate], repo_root
                )
                if code == 0:
                    upstream = candidate
                    break
        if upstream:
            code, behind = git(
                ["rev-list", "--count", f"HEAD..{upstream}"], repo_root
            )
            if code == 0 and behind.isdigit() and int(behind) > 0:
                infos.append(
                    f"INFO: worktree is {behind} commits behind {upstream} — "
                    "verify merge-state claims against remote truth (gh pr view), "
                    "not this checkout"
                )
        else:
            infos.append(
                "INFO: no upstream default branch found — "
                "path/SHA classification limited to HEAD"
            )
    else:
        infos.append(
            "INFO: not a git repository — cited paths are checked against the "
            f"current directory ({os.getcwd()}) only, without git "
            "classification; SHA checks skipped (placeholder and link checks "
            "still apply)"
        )

    def upstream_has_path(path: str) -> bool:
        if not (in_git and upstream):
            return False
        code, _ = git(["cat-file", "-e", f"{upstream}:{path}"], repo_root)
        return code == 0

    def head_has_path(path: str) -> bool:
        if not in_git:
            return False
        code, _ = git(["cat-file", "-e", f"HEAD:{path}"], repo_root)
        return code == 0

    # --- 1. Cited repo paths ----------------------------------------------
    checked_paths = 0
    seen_paths: set[str] = set()
    seen_line_refs: set[tuple[str, int]] = set()
    line_totals: dict[str, int | None] = {}
    base = repo_root if in_git else os.getcwd()
    for raw in BACKTICK_RE.findall(body):
        token = normalize_path(raw)
        rewritten_abs = False
        if in_git:
            before = token
            token = strip_repo_prefix(token, base)
            rewritten_abs = token != before
        # A slash-less file name is a citation when it carries a line suffix
        # and names an existing file (`Makefile:40`).
        named_file = (
            "/" not in token
            and cited_line_end(raw) is not None
            and (
                os.path.isfile(os.path.join(base, token))
                or os.path.isfile(os.path.join(doc_dir, token))
            )
        )
        if not is_path_candidate(token, known_path=rewritten_abs or named_file):
            continue
        rel_path = token
        if token.startswith("../") or "/../" in token:
            # A `../` citation is note-relative (matching how markdown links
            # resolve), so map it to a repo-root path before checking.
            if not in_git:
                continue
            resolved = os.path.realpath(os.path.join(doc_dir, token))
            rel_path = os.path.relpath(resolved, os.path.realpath(base))
            if rel_path.startswith(".."):
                continue  # escapes the repo — not checkable as a repo path
        elif in_git and not os.path.exists(os.path.join(base, rel_path)):
            # A nested instruction file often cites paths relative to its own
            # folder; accept that reading when it names an existing file.
            beside = os.path.relpath(
                os.path.realpath(os.path.join(doc_dir, token)),
                os.path.realpath(base),
            )
            if not beside.startswith("..") and os.path.exists(
                os.path.join(base, beside)
            ):
                rel_path = beside
        full = os.path.join(base, rel_path)
        line_end = cited_line_end(raw)
        if line_end is not None and (rel_path, line_end) not in seen_line_refs:
            seen_line_refs.add((rel_path, line_end))
            if full not in line_totals:
                line_totals[full] = count_lines(full)
            total = line_totals[full]
            if total is not None and line_end > total:
                loc = loc_suffix(f"`{raw}`", raw)
                flags.append(
                    f"FLAG line `{raw.strip()}`{loc} — {rel_path} has "
                    f"{total} line{'' if total == 1 else 's'}, so line {line_end} "
                    "is past its end: a stale or memory-drafted line number. "
                    "Cite the function, class, or config key instead, or "
                    "annotate it as a pre-fix state."
                )
        if rel_path in seen_paths:
            continue
        seen_paths.add(rel_path)
        if os.path.exists(full):
            checked_paths += 1
            continue
        tracked_head = head_has_path(rel_path)
        tracked_upstream = upstream_has_path(rel_path)
        if not (tracked_head or tracked_upstream) and not is_path_shaped(
            rel_path, base
        ):
            continue  # branch name / provider ID, not a path citation
        checked_paths += 1
        loc = loc_suffix(f"`{raw}`", raw)
        if tracked_head:
            flags.append(
                f"FLAG path `{token}`{loc} — tracked at HEAD but missing from "
                "the working tree: deleted or uncommitted removal? Annotate as "
                "historical (e.g. removed by this fix) or restore it."
            )
        elif tracked_upstream:
            flags.append(
                f"FLAG path `{token}`{loc} — not in working tree but exists at "
                f"{upstream}: stale checkout? Annotate or verify against upstream."
            )
        elif rel_path.endswith("/"):
            notes.append(
                f"NOTE path `{token}`{loc} — a directory not found under {base}"
                + (f" or {upstream}" if upstream else "")
                + ". It may name a folder outside this repository; check it "
                "if it was meant as one inside."
            )
        else:
            flags.append(
                f"FLAG path `{token}`{loc} — not found under {base}"
                + (f" or {upstream}" if upstream else "")
                + ". Only that location was searched; check other repos or "
                "stores before treating the citation as wrong. Fix the "
                "citation, or annotate it as historical (e.g. removed by "
                "this fix)."
            )

    # --- 2. Cited commit SHAs ----------------------------------------------
    checked_shas = 0
    if in_git:
        # One entry per distinct hex word: the line to report it at, and
        # whether any occurrence of it is presented as a commit. A note often
        # quotes a token in a transcript before citing it, so a later citing
        # occurrence upgrades the tier and supplies the line.
        seen_shas: dict[str, tuple[int, bool]] = {}
        order: list[str] = []
        own_repos = remote_repos(repo_root)
        foreign_shas: set[str] = set()
        for m in SHA_RE.finditer(body):
            sha = m.group(0)
            if not (any(c.isdigit() for c in sha) and any(c in "abcdef" for c in sha)):
                continue  # dates and decimal ids are not SHAs
            line_start = body.rfind("\n", 0, m.start()) + 1
            prefix = body[line_start : m.start()]
            line_no = body_start + body.count("\n", 0, m.start())
            pin = pinned_repo(prefix)
            if pin is not None and pin not in own_repos:
                if sha not in foreign_shas:
                    foreign_shas.add(sha)
                    notes.append(
                        f"NOTE sha {sha} (line {line_no}) — commit in another "
                        f"repository ({pin[0]}/{pin[1]}); not checkable here."
                    )
                continue
            cited = cites_a_commit(prefix)
            if sha not in seen_shas:
                seen_shas[sha] = (line_no, cited)
                order.append(sha)
            elif cited and not seen_shas[sha][1]:
                seen_shas[sha] = (line_no, True)
        for sha in order:
            line_no, cited = seen_shas[sha]
            code, _ = git(["cat-file", "-e", f"{sha}^{{commit}}"], repo_root)
            resolved = code == 0
            loc = f" (line {line_no})"
            if not resolved:
                if not cited:
                    # Nothing here says "commit", and hex is also how session
                    # ids and content hashes are written. Surface it without
                    # claiming to know which it is; the reader adjudicates.
                    notes.append(
                        f"NOTE sha {sha}{loc} — an unresolved hex identifier "
                        "with no commit reference around it. This script cannot "
                        "tell a session id or content hash from a commit; verify "
                        "it if it was meant as one."
                    )
                    continue
                checked_shas += 1
                flags.append(
                    f"FLAG sha {sha}{loc} — does not resolve to a commit in this "
                    "repository. Replace with the PR number, or drop it."
                )
                continue
            checked_shas += 1
            in_head = (
                git(["merge-base", "--is-ancestor", sha, "HEAD"], repo_root)[0] == 0
            )
            in_up = (
                upstream is not None
                and git(["merge-base", "--is-ancestor", sha, upstream], repo_root)[0]
                == 0
            )
            if in_head and (in_up or upstream is None):
                continue
            if in_head and not in_up:
                flags.append(
                    f"FLAG sha {sha}{loc} — reachable from HEAD but not {upstream}: "
                    "local-only commit whose SHA may be rewritten on merge "
                    "(rebase/squash). Prefer citing the PR number."
                )
            elif in_up:
                flags.append(
                    f"FLAG sha {sha}{loc} — not reachable from HEAD but reachable "
                    f"from {upstream}: this checkout predates the merge. Add a "
                    "temporal qualifier or verify the claim via gh."
                )
            else:
                flags.append(
                    f"FLAG sha {sha}{loc} — exists but unreachable from HEAD"
                    + (f" or {upstream}" if upstream else "")
                    + ": likely a rebased-away commit. Prefer citing the PR number."
                )

    # --- 3. Relative markdown links -----------------------------------------
    # Code spans and fenced blocks are masked, so a link shown as an example
    # is not checked.
    masked_lines = mask_code(body_lines)
    checked_links = 0
    seen_links: set[str] = set()
    for i, line_text in enumerate(masked_lines):
        for link in MD_LINK_RE.findall(line_text):
            if re.match(r"^[a-z][a-z0-9+.-]*:", link, re.IGNORECASE):
                continue  # URL scheme
            if link.startswith("#"):
                continue  # intra-doc anchor
            bare = link.split("#", 1)[0]
            if not bare or bare in seen_links:
                continue
            seen_links.add(bare)
            checked_links += 1
            if not os.path.exists(os.path.normpath(os.path.join(doc_dir, bare))):
                flags.append(
                    f"FLAG link ({link}) (line {body_start + i}) — relative "
                    "target does not resolve from the note's location. Fix the "
                    "path."
                )

    # --- 4. Leftover template placeholders ----------------------------------
    for i, line_text in enumerate(masked_lines):
        for m in PLACEHOLDER_RE.finditer(line_text):
            flags.append(
                f'FLAG placeholder "{m.group(0)}" (line {body_start + i}) — '
                "an unfilled template token in prose. Replace it with the real "
                "value, or remove it."
            )
        for m in TODO_RE.finditer(line_text):
            notes.append(
                f'NOTE placeholder "{m.group(0)}" (line {body_start + i}) — '
                "possibly a leftover from a template. Fill it in, or confirm "
                "the note names it on purpose."
            )

    # --- Report ---------------------------------------------------------------
    for info in infos:
        print(info)
    for note in notes:
        print(note)
    for flag in flags:
        print(flag)
    summary = (
        f"checked {checked_paths} paths, {checked_shas} SHAs, "
        f"{checked_links} links; {len(flags)} flags"
    )
    if notes:
        summary += f", {len(notes)} notes"
    print(summary)
    if flags:
        return 1
    print(f"OK: {doc_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
