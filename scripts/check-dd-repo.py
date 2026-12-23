#!/usr/bin/env python3
"""Consistency checks for the Daily-Dev repository (both editions).

Usage: scripts/check-dd-repo.py   (from anywhere; Python 3 standard library only)
Prints one line per problem and exits non-zero when any check fails.

Checks:
  1. Skill frontmatter: `name` matches the folder, carries the dd- prefix, a
     `description` exists, and no unquoted value holds ` #` on its first or a
     continuation line, which YAML reads as the start of a comment.
  2. Skill index: every skill is listed in its edition's SKILL-INDEX.md, and
     every skill link in the index points at an existing skill.
  3. Edition parity: both editions ship the same skills and hooks, apart from
     the documented edition-only ones below; shared hooks with identical
     behavior stay byte-identical, and so do the copies of a bundled script
     (skills/*/scripts/ files with the same name, in any skill or edition).
  4. Continuation line: every skill that a task-tracked skill uses (per the
     index "Uses" column) and that has numbered steps contains its edition's
     continuation line, apart from the documented exceptions below.
  5. Vocabulary: no Codex tool names in Claude skills and no Claude Code tool
     names, /skill invocations, or $ARGUMENTS (Codex leaves it unsubstituted)
     in Codex skills.
  6. Names: hooks, presets, and rule files carry the dd- prefix.
  7. Relative Markdown links resolve, and a #fragment, in a link to another
     Markdown file or to a heading of the same file, names one of its headings
     (GitHub's anchor rules, with -1, -2 for repeated headings).
  8. Invocation: no skill turns off model invocation (frontmatter
     `disable-model-invocation: true`, or `allow_implicit_invocation: false` in
     a Codex skill's agents/openai.yaml), because skills invoke each other.
  9. Codex read size: every Codex skill file over CODEX_READ_LIMIT bytes is
     listed in CODEX_LARGE_FILES with how it is read, because one Codex tool
     output drops the middle of a longer file.
 10. Settings: every setting a skill names as `key` (default `value`) or
     `key` (default unset) exists in config/config.schema.json with that
     default, every key the skill passes to the project copy
     .daily-dev/bin/dd-config get states such a default, the skill runs
     that command (never the user copy ~/.daily-dev/bin/dd-config, which only
     restores the project copy), and the key's
     x-usedBy lists exactly the skills that name it. Both editions of a skill
     name the same keys, apart from the subagents.<edition> keys, and no
     SKILL.md hard-codes model: "opus" in place of that setting, or names a
     durable artifact as a literal .daily-dev/ path after its intro.
 11. Config version: the highest `## Version N` in each edition's
     MIGRATION.md equals the CLI's config_version for that edition
     (cli/src/daily_dev/core/editions.py) and the "**Current version: N**"
     line in that edition's UPDATE.md.
 11b. Ignore template: config/daily-dev.gitignore ignores no durable artifact path
     (plans/, specs/, playbook/, and the others in DURABLE_NAMES), as git check-ignore
     judges it, so it cannot hide files the team shares; both editions' /dd-config move
     step lists exactly DURABLE_NAMES.
 12. Releases: release-please-config.json bumps the patch for a feat below
     1.0, carries no release-as, writes CHANGELOG.md, and bumps
     cli/pyproject.toml and cli/uv.lock; the release workflow hands
     release-please the token of its create-github-app-token step, so CI
     runs on the release PR.
 13. Status: no skill reads `daily-dev version --json` for the installs; the
     skills read `daily-dev status --json`.
 14. Risk surfaces: the "Risk surfaces are ..." sentence that dd-planning and
     dd-implement each keep for their own planning check appears once in each
     and is byte-identical across both skills and editions.
 15. Dev-server command: the "To work out an unset command:" paragraph that
     dd-smoke-test and dd-exploratory-test each keep appears once in each and
     is byte-identical across the two skills within each edition.
 16. Repo rename: no tracked file outside SKIP_DIRS and CHANGELOG.md names the
     command that `daily-dev repo` replaced, `upstream`, with its mode and
     sync subcommands or as an argument list, unless the line tells of the
     rename (it says renamed and names `daily-dev repo`).
"""

import json

import os
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EDITIONS = ("claude", "codex")

# Skills and hooks that exist in one edition only, by design.
EDITION_ONLY_SKILLS = {
    "claude": {"dd-codex-exec", "dd-codex-review", "dd-consult-codex"},
    "codex": {"dd-claude-print", "dd-consult-claude"},
}
EDITION_ONLY_HOOKS = {
    # Codex keeps no task state a hook can check, and its hooks cannot change the session's PATH.
    "claude": {"dd-task-continuation.sh", "dd-python-shims.sh", "dd-python-shims"},
    "codex": {"dd-python-guard.sh"},  # the Codex stand-in for the Python shims
}
# Shared hooks whose behavior is identical, so the files must match.
IDENTICAL_HOOKS = {"dd-secret-guard.sh", "dd-python-policy.sh"}

CONTINUATION = {
    "claude": "Then use the TaskList tool and proceed to any remaining task.",
    "codex": "Then update or check the active plan and proceed to any remaining task.",
}
# Used skills that intentionally end without the continuation line.
CONTINUATION_EXEMPT: dict[str, str] = {}
INVOKE = {"claude": "/", "codex": "$"}

# Cross-edition vocabulary that must not appear in an edition's skills.
FOREIGN_VOCAB = {
    "claude": re.compile(r"\bupdate_plan\b|\brequest_user_input\b|~/\.agents/skills|\bapply_patch\b|(?<![\w$])\$dd-[a-z0-9-]+"),
    "codex": re.compile(r"\bTask(Create|Update|List)\b|\bAskUserQuestion\b|~/\.claude/skills|(?<![\w/.~-])/dd-[a-z0-9-]+|\$ARGUMENTS\b"),
}

# Files whose links are illustrative examples, not real targets.
LINK_CHECK_SKIP = {
    os.path.join("claude", "skills", "dd-create-skill", "references", "best-practices.md"),
    os.path.join("codex", "skills", "dd-create-skill", "references", "best-practices.md"),
}
# One Codex tool output keeps a fixed token count, about 40 KB of prose (codex-cli 0.173.0, checked 2026-12-14); leave a margin.
CODEX_READ_LIMIT = 36 * 1024
# Codex skill files over the limit, each with how the skills that read it do so.
CODEX_LARGE_FILES = {
    os.path.join("codex", "skills", "dd-create-skill", "references", "best-practices.md"):
        "dd-create-skill Step 4 reads it in line ranges",
}
# A subagent starts in the user's project, so a reference it is told to read needs an absolute path (<skill-dir>/references/...).
SUBAGENT_BRIEF = re.compile(r"\b(?:subagent|sub-agent|Agent tool|spawn_agent|instruct(?:s|ed|ing)?\b)", re.I)
RELATIVE_REFERENCE_READ = re.compile(r"\breads?\b.{0,40}?\[?`?references/[\w-]+\.md", re.I)
OWN_REFERENCE = re.compile(r"\bif you are a sub-?agent\b", re.I)
IMPLICIT_OFF = re.compile(r"^[^#\n]*\ballow_implicit_invocation:\s*false\b", re.M | re.I)
# In an unquoted YAML value, whitespace followed by # starts a comment that cuts the value off.
UNQUOTED_COMMENT = re.compile(r"(?:^|\s)#")
# Skills that each keep their own copy of the risk-surface list, which must stay identical.
RISK_SURFACE_SKILLS = ("dd-planning", "dd-implement")
RISK_SURFACE = re.compile(r"Risk surfaces are .+?\.(?=\s|$)")
# Skills that each keep their own copy of the dev-server command paragraph, identical per edition.
DEV_COMMAND_SKILLS = ("dd-smoke-test", "dd-exploratory-test", "dd-polish-ui")
DEV_COMMAND = re.compile(r"^To work out an unset command:.*$", re.M)
SKIP_DIRS = {".git", ".temp", ".claude", ".agentkit", ".daily-dev", ".idea", "plans", "node_modules"}

problems = []


def problem(msg):
    problems.append(msg)


def read(path):
    with open(os.path.join(ROOT, path), encoding="utf-8") as f:
        return f.read()


def frontmatter(text):
    m = re.match(r"---\n(.*?)\n---\n", text, re.S)
    if not m:
        return None
    fields = {}
    for line in m.group(1).splitlines():
        kv = re.match(r"([A-Za-z_-]+):\s*(.*)$", line)
        if kv:
            value = kv.group(2).strip()
            if not value.startswith(("'", '"')):
                value = UNQUOTED_COMMENT.split(value, 1)[0]
            fields[kv.group(1)] = value.strip('"')
    return fields


def unquoted_comments(text):
    """Frontmatter keys whose unquoted value holds ` #`, on its first line or an indented continuation line of a
    plain multi-line value, which YAML reads as a comment."""
    m = re.match(r"---\n(.*?)\n---\n", text, re.S)
    if not m:
        return []
    found = []
    plain = None  # the key whose plain (unquoted, not block) value may continue on the next lines
    for line in m.group(1).splitlines():
        kv = re.match(r"([A-Za-z_-]+):\s*(.*)$", line)
        if kv:
            value = kv.group(2)
            plain = kv.group(1) if value and not value.startswith(("'", '"', "|", ">")) else None
            if plain and UNQUOTED_COMMENT.search(value) and plain not in found:
                found.append(plain)
        elif plain and line[:1].isspace() and line.strip():
            if UNQUOTED_COMMENT.search(line.strip()) and plain not in found:
                found.append(plain)
        else:
            plain = None
    return found


def skills(edition):
    base = os.path.join(ROOT, edition, "skills")
    return sorted(d for d in os.listdir(base) if os.path.isdir(os.path.join(base, d)))


def index_rows(edition):
    """Map each skill in SKILL-INDEX.md to the skills in its Uses column."""
    rows = {}
    for line in read(os.path.join(edition, "SKILL-INDEX.md")).splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) < 3:
            continue
        name = re.match(r"\[`.(dd-[a-z0-9-]+)`\]", cells[0])
        if name:
            rows[name.group(1)] = re.findall(r"`.(dd-[a-z0-9-]+)`", cells[-1])
    return rows


def check_editions():
    names = {}
    for ed in EDITIONS:
        names[ed] = set(skills(ed))
        texts = {}
        for s in names[ed]:
            path = os.path.join(ed, "skills", s, "SKILL.md")
            if not os.path.isfile(os.path.join(ROOT, path)):
                problem(f"{path}: missing")
                continue
            texts[s] = read(path)
            fm = frontmatter(texts[s])
            if fm is None:
                problem(f"{path}: no YAML frontmatter")
                continue
            if fm.get("name") != s:
                problem(f"{path}: frontmatter name '{fm.get('name')}' does not match the folder")
            if not s.startswith("dd-"):
                problem(f"{path}: skill folder lacks the dd- prefix")
            if not fm.get("description"):
                problem(f"{path}: frontmatter description is missing")
            for key in unquoted_comments(texts[s]):
                problem(f"{path}: frontmatter {key}: ` #` starts a YAML comment, which cuts the value; quote the value if the `#` is content")
            for m in FOREIGN_VOCAB[ed].finditer(texts[s]):
                line = texts[s].count("\n", 0, m.start()) + 1
                problem(f"{path}:{line}: other-edition vocabulary '{m.group(0)}'")

        rows = index_rows(ed)
        index_text = read(os.path.join(ed, "SKILL-INDEX.md"))
        for s in sorted(names[ed]):
            if f"skills/{s}/SKILL.md" not in index_text:
                problem(f"{ed}/SKILL-INDEX.md: skill {s} is not listed")
        for linked in sorted(set(re.findall(r"skills/(dd-[a-z0-9-]+)/SKILL\.md", index_text)) - names[ed]):
            problem(f"{ed}/SKILL-INDEX.md: links missing skill {linked}")

        parents = [s for s in texts if "## Task Tracking" in texts[s]]
        used = {c for p in parents for c in rows.get(p, []) if c in texts}
        for s in sorted(used):
            if s in CONTINUATION_EXEMPT or not re.search(r"^## Step", texts[s], re.M):
                continue
            if CONTINUATION[ed] not in texts[s]:
                problem(f"{ed}/skills/{s}/SKILL.md: used by a task-tracked skill but lacks '{CONTINUATION[ed]}'")

    for ed, other in (("claude", "codex"), ("codex", "claude")):
        for s in sorted(names[ed] - names[other] - EDITION_ONLY_SKILLS[ed]):
            problem(f"{ed}/skills/{s}: no {other} counterpart and not listed as {ed}-only")

    hooks = {}
    for ed in EDITIONS:
        d = os.path.join(ROOT, ed, "hooks")
        hooks[ed] = set(os.listdir(d)) if os.path.isdir(d) else set()
        for h in sorted(hooks[ed]):
            if not h.startswith("dd-"):
                problem(f"{ed}/hooks/{h}: lacks the dd- prefix")
            elif not os.access(os.path.join(d, h), os.X_OK):
                problem(f"{ed}/hooks/{h}: not executable")
    for ed, other in (("claude", "codex"), ("codex", "claude")):
        for h in sorted(hooks[ed] - hooks[other] - EDITION_ONLY_HOOKS[ed]):
            problem(f"{ed}/hooks/{h}: no {other} counterpart and not listed as {ed}-only")
    for h in sorted(IDENTICAL_HOOKS):
        if all(h in hooks[ed] for ed in EDITIONS) and read(f"claude/hooks/{h}") != read(f"codex/hooks/{h}"):
            problem(f"hooks/{h}: claude and codex copies differ")

    # Each skill installs on its own, so a shared script ships as copies that must
    # stay identical; a fix applied to one copy only would otherwise go unnoticed.
    copies = {}
    for ed in EDITIONS:
        for s in sorted(skills(ed)):
            d = os.path.join(ROOT, ed, "skills", s, "scripts")
            if os.path.isdir(d):
                for f in sorted(os.listdir(d)):
                    if os.path.isfile(os.path.join(d, f)):
                        copies.setdefault(f, []).append(f"{ed}/skills/{s}/scripts/{f}")
    for f, paths in sorted(copies.items()):
        if len({read(p) for p in paths}) > 1:
            problem(f"scripts/{f}: copies differ: {', '.join(paths)}")

    for ed in EDITIONS:
        d = os.path.join(ROOT, ed, "presets")
        if os.path.isdir(d):
            for f in sorted(os.listdir(d)):
                if not f.startswith("dd-"):
                    problem(f"{ed}/presets/{f}: lacks the dd- prefix")


def anchors(path):
    """The anchors GitHub gives a Markdown file's headings: lowercase, punctuation other than - and spaces
    dropped, spaces to -, and a repeated anchor suffixed -1, -2, and so on."""
    # Fences close CommonMark style: the same character, at least as many, and nothing after it, so an inner
    # ``` inside a ````markdown example does not end the outer fence.
    lines, fence = [], None
    for line in read(path).splitlines():
        m = re.match(r" {0,3}(`{3,}|~{3,})", line)
        if fence is None:
            if m:
                fence = m.group(1)
            else:
                lines.append(line)
        elif m and m.group(1)[0] == fence[0] and len(m.group(1)) >= len(fence) and not line.strip()[len(m.group(1)):].strip():
            fence = None
    text = "\n".join(lines)
    seen, out = {}, set()
    for m in re.finditer(r"^ {0,3}#{1,6}[ \t]+(.*?)[ \t]*#*[ \t]*$", text, re.M):
        title = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", m.group(1))  # a link's text only
        title = re.sub(r"<[^>]+>", "", title)
        slug = re.sub(r"[^\w\- ]", "", title.lower().replace("`", "")).replace(" ", "-")
        n = seen.get(slug, 0)
        seen[slug] = n + 1
        out.add(slug if n == 0 else f"{slug}-{n}")
    return out


def check_links():
    cache = {}
    for dirpath, dirnames, filenames in os.walk(ROOT):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        for f in filenames:
            if not f.endswith(".md"):
                continue
            rel = os.path.relpath(os.path.join(dirpath, f), ROOT)
            if rel in LINK_CHECK_SKIP:
                continue
            text = read(rel)
            text = re.sub(r"```.*?```", "", text, flags=re.S)
            text = re.sub(r"`[^`\n]*`", "", text)  # inline code is not a link
            for target, frag in re.findall(r"\]\(([^)\s#]*)(?:#([^)\s]*))?(?:\s+\"[^\"]*\")?\)", text):
                if re.match(r"[a-z]+:", target) or (not target and not frag):
                    continue
                path = os.path.normpath(os.path.join(dirpath, target)) if target else os.path.join(ROOT, rel)
                if not os.path.exists(path):
                    problem(f"{rel}: broken link {target}")
                    continue
                if frag and path.endswith(".md") and os.path.isfile(path):
                    key = os.path.relpath(path, ROOT)
                    if key not in cache:
                        cache[key] = anchors(key)
                    if frag.lower() not in cache[key]:
                        problem(f"{rel}: broken anchor {target}#{frag}")


def check_config_versions():
    """MIGRATION.md, the CLI's config_version, and UPDATE.md's current version agree for each edition."""
    src = read(os.path.join("cli", "src", "daily_dev", "core", "editions.py"))
    cli = {}
    for m in re.finditer(r'Edition\(\s*name="(\w+)"(.*?)\n\)', src, re.S):
        v = re.search(r"\bconfig_version=(\d+)", m.group(2))
        cli[m.group(1)] = int(v.group(1)) if v else 0
    for ed in EDITIONS:
        found = [int(n) for n in re.findall(r"^## Version (\d+)\b", read(os.path.join(ed, "MIGRATION.md")), re.M)]
        current = re.findall(r"^\*\*Current version: (\d+)\*\*", read(os.path.join(ed, "UPDATE.md")), re.M)
        newest = max(found) if found else None
        if ed not in cli:
            problem(f"cli/src/daily_dev/core/editions.py: no Edition(name=\"{ed}\") with a config_version")
        elif newest != cli[ed]:
            problem(f"{ed}/MIGRATION.md: newest ## Version is {newest}, the CLI's config_version is {cli[ed]}")
        if len(current) != 1:
            problem(f"{ed}/UPDATE.md: expected one **Current version: N** line, found {len(current)}")
        elif int(current[0]) != newest:
            problem(f"{ed}/UPDATE.md: **Current version: {current[0]}** but the newest ## Version in {ed}/MIGRATION.md is {newest}")


def check_invocation_and_size():
    for ed in EDITIONS:
        for s in skills(ed):
            base = os.path.join(ROOT, ed, "skills", s)
            for dirpath, _, files in os.walk(base):
                for f in files:
                    full = os.path.join(dirpath, f)
                    rel = os.path.relpath(full, ROOT)
                    if f == "SKILL.md" and (frontmatter(read(rel)) or {}).get("disable-model-invocation", "").lower() == "true":
                        problem(f"{rel}: frontmatter sets disable-model-invocation: true; skills invoke each other")
                    if f == "openai.yaml" and os.path.basename(dirpath) == "agents" and IMPLICIT_OFF.search(read(rel)):
                        problem(f"{rel}: sets allow_implicit_invocation: false; skills invoke each other")
                    if f.endswith(".md"):
                        for n, line in enumerate(read(rel).splitlines(), 1):
                            if (SUBAGENT_BRIEF.search(line) and RELATIVE_REFERENCE_READ.search(line) and not OWN_REFERENCE.search(line)
                                    and "absolute path" not in line and "<skill-dir>" not in line):
                                problem(f"{rel}:{n}: tells a subagent to read a relative references/ path; pass <skill-dir>/references/<file>.md as an absolute path")
                    if ed == "codex" and f.endswith(".md") and rel not in CODEX_LARGE_FILES and os.path.getsize(full) > CODEX_READ_LIMIT:
                        problem(f"{rel}: {os.path.getsize(full)} bytes is more than one Codex tool output keeps; add it to CODEX_LARGE_FILES with how it is read")
    for rel in CODEX_LARGE_FILES:
        if not os.path.isfile(os.path.join(ROOT, rel)):
            problem(f"{rel}: listed in CODEX_LARGE_FILES but missing")


SETTING_REF = re.compile(r"`([a-z][A-Za-z]*(?:\.[A-Za-z]+)*)`\s+\(default:?\s+(?:`([^`]*)`|(unset))\)")
# Durable artifact names in the artifact root: skills name them through <artifacts>, and
# config/daily-dev.gitignore must never list them.
DURABLE_NAMES = {"plans", "specs", "shells", "ideas", "playbook", "understand", "prototypes", "issues", "bakeoffs", "recaps",
                 "optimize-reports", "improvements.md", "threat-model.md", "test-plan.md", "audit.md", "audit.html",
                 "onboarding.md", "onboarding.html", "swot.md", "swot.html", "codebase-map.md", "codebase-map.html"}
DURABLE = re.compile(r"(?<![~\w/])\.daily-dev/(" + "|".join(re.escape(n) for n in sorted(DURABLE_NAMES)) + ")")
# Skills run the project copy; the user copy only restores it (dd-config bin sync).
RESOLVER_GET = re.compile(r"(?<![~\w/])\.daily-dev/bin/dd-config get ([^`\n&|;>]+)")
USER_COPY_GET = re.compile(r"~/\.daily-dev/bin/dd-config (?:get|show|validate|set|unset|example)\b")
# Keys only one edition reads: its own subagents, and the peer it calls (Codex for Claude, Claude for Codex).
EDITION_KEYS = {"subagents.claude.": "claude", "subagents.codex.": "codex", "peerReview.codex.": "claude", "peerReview.claude.": "codex"}


def key_edition(key):
    return next((ed for prefix, ed in EDITION_KEYS.items() if key.startswith(prefix)), None)


def schema_leaves():
    with open(os.path.join(ROOT, "config", "config.schema.json"), encoding="utf-8") as f:
        schema = json.load(f)
    leaves = {}

    def walk(spec, prefix):
        for name, sub in spec.get("properties", {}).items():
            if sub.get("type") == "object" and "properties" in sub:
                walk(sub, f"{prefix}{name}.")
            else:
                leaves[f"{prefix}{name}"] = sub
    walk(schema, "")
    return leaves


def shown(default):
    """A schema default as a skill writes it after `(default`."""
    if default is None:
        return None
    if isinstance(default, bool):
        return "true" if default else "false"
    return default if isinstance(default, str) else json.dumps(default)


# Refuses a tracked file under .daily-dev/bin and a committed link or submodule in .daily-dev, in any letter case.
RESOLVER_GUARD = "git ls-files -s ':(icase).daily-dev' | grep -Eiq '^1[26]0000 |[[:space:]]\\.daily-dev/bin(/|$)'"


def check_settings():
    leaves = schema_leaves()
    named = {}  # (edition, skill) -> set of keys
    for ed in EDITIONS:
        for s in skills(ed):
            keys, asked = set(), set()
            calls = False
            base = os.path.join(ed, "skills", s)
            for dirpath, _, files in os.walk(os.path.join(ROOT, base)):
                for f in (x for x in files if x.endswith(".md")):
                    rel = os.path.relpath(os.path.join(dirpath, f), ROOT)
                    text = read(rel)
                    if RESOLVER_GET.search(text) and RESOLVER_GUARD not in text:
                        problem(f"{rel}: runs the project copy without the tracked-resolver guard (`{RESOLVER_GUARD}`)")
                    if USER_COPY_GET.search(text):
                        problem(f"{rel}: runs ~/.daily-dev/bin/dd-config to read settings; run the project copy .daily-dev/bin/dd-config and let the user copy only restore it")
                    for m in RESOLVER_GET.finditer(re.sub(r"\\\n\s*", " ", text)):  # join continued lines
                        calls = True
                        asked |= {(rel, k) for k in m.group(1).split()
                                  if re.fullmatch(r"[a-z][A-Za-z]*(\.[A-Za-z]+)*", k) and ("." in k or k in leaves)}
                    for m in SETTING_REF.finditer(text):
                        key, value, unset = m.group(1), m.group(2), m.group(3)
                        if "." not in key and key not in leaves:
                            continue  # a plain word such as a script flag, not a setting
                        if key not in leaves:
                            problem(f"{rel}: setting `{key}` is not in config/config.schema.json")
                            continue
                        want = shown(leaves[key].get("default"))
                        got = None if unset else value
                        if got != want:
                            problem(f"{rel}: `{key}` states default {got or 'unset'}, the schema has {want or 'unset'}")
                        if key_edition(key) not in (None, ed):
                            problem(f"{rel}: `{key}` belongs to the other edition")
                        keys.add(key)
            body = read(os.path.join(base, "SKILL.md"))
            intro = re.search(r"^# .*\n\n(?:.+\n)+\n", body, re.M)
            after = body[intro.end():] if intro else body
            refs = sorted(set(DURABLE.findall(after)))
            if refs:
                problem(f"{base}/SKILL.md: names durable path(s) {', '.join('.daily-dev/' + r for r in refs)} literally; write <artifacts>/... after reading artifactRoot")
            if "Below, `<artifacts>` stands" in body:
                for n, line in enumerate(body.splitlines(), 1):
                    if "`.daily-dev/`" in line and "<artifacts>" not in line and "artifact root" not in line:
                        problem(f"{base}/SKILL.md:{n}: names `.daily-dev/` in a skill that writes durable files to <artifacts>; say which one is meant")
            inline = CONTINUATION[ed][0].lower() + CONTINUATION[ed][1:]  # the line, continuing a sentence
            if "Below, `<artifacts>` stands" in body and f"instead of using `.daily-dev`, {inline}" not in body:
                problem(f"{base}/SKILL.md: reads artifactRoot without the fail-closed stop that ends with \"{inline}\"")
            for m in re.finditer(r"instead of using `\.daily-dev`(.{0,90})", body):
                if not m.group(1).startswith(", " + inline):
                    problem(f"{base}/SKILL.md: the fail-closed artifactRoot stop does not end with \"{inline}\", so a parent workflow stalls there")
            if "<artifacts>/" in body and "Below, `<artifacts>` stands" not in body:
                problem(f"{base}/SKILL.md: uses <artifacts>/ without reading artifactRoot after its intro")
            if 'model: "opus"' in body:
                problem(f"{base}/SKILL.md: hard-codes model: \"opus\"; read subagents.{ed}.model instead")
            if keys and not calls and s != "dd-config":
                problem(f"{base}: names settings but never runs .daily-dev/bin/dd-config get")
            for rel, k in sorted(asked):
                if k not in leaves:
                    problem(f"{rel}: dd-config get asks for `{k}`, which is not in config/config.schema.json")
                elif k not in keys:
                    problem(f"{rel}: dd-config get asks for `{k}` but the skill states no `{k}` (default ...)")
            named[(ed, s)] = keys
    for key, spec in leaves.items():
        used = set(spec.get("x-usedBy") or [])
        readers = {s for (ed, s), keys in named.items() if key in keys}
        for s in sorted(readers - used):
            problem(f"config/config.schema.json: {key} x-usedBy lacks {s}, which names it")
        for s in sorted(used - readers):
            problem(f"config/config.schema.json: {key} x-usedBy lists {s}, which does not name it")
    for (ed, s), keys in named.items():
        if ed != "claude" or ("codex", s) not in named:
            continue
        def comparable(ks):  # subagents.<edition>.* pairs across editions; peer keys have no sibling
            return {re.sub(r"^subagents\.(claude|codex)\.", "subagents.<edition>.", k) for k in ks if not k.startswith("peerReview.")}
        shared = comparable(keys)
        other = comparable(named[("codex", s)])
        for k in sorted(shared ^ other):
            problem(f"{s}: only one edition names setting `{k}`")


def check_resolver_files():
    """config/SHA256SUMS records the resolver setup installs; the example file matches the schema."""
    import hashlib
    import subprocess
    sums = {}
    for line in read("config/SHA256SUMS").splitlines():
        m = re.fullmatch(r"([0-9a-f]{64}) [ *](\S+)", line.strip())
        if m:
            sums[m.group(2)] = m.group(1)
    for name in ("dd-config", "config.schema.json", "daily-dev.gitignore"):
        with open(os.path.join(ROOT, "config", name), "rb") as f:
            digest = hashlib.sha256(f.read()).hexdigest()
        if sums.get(name) != digest:
            problem(f"config/SHA256SUMS: {name} does not match; run (cd config && sha256sum dd-config config.schema.json daily-dev.gitignore > SHA256SUMS)")
    # The template is what keeps files out of git, so it must never list a durable artifact, which teammates share.
    # /dd-config's move step lists the durable files by hand; keep it in step with DURABLE_NAMES.
    for ed in EDITIONS:
        rel = f"{ed}/skills/dd-config/SKILL.md"
        m = re.search(r"list the durable files in the old root: (.+?)\. Offer", read(rel))
        if not m:
            problem(f"{rel}: the artifactRoot move step no longer lists the durable files where the check expects them")
            continue
        listed, reports = m.group(1).split("the reports", 1) if "the reports" in m.group(1) else (m.group(1), "")
        names = {n.rstrip("/") for n in re.findall(r"`([^`]+)`", listed)}
        names |= {f"{n}{ext}" for n in re.findall(r"`([\w-]+)`", reports) for ext in (".md", ".html")}
        for n in sorted(DURABLE_NAMES - names):
            problem(f"{rel}: the artifactRoot move step does not list {n}, a durable file in DURABLE_NAMES")
        for n in sorted(names - DURABLE_NAMES):
            problem(f"{rel}: the artifactRoot move step lists {n}, which DURABLE_NAMES does not hold")
    # Ask git itself, so globs such as **/plans/ or *.md count, and a negation that keeps a file counts too.
    with tempfile.TemporaryDirectory(prefix="daily-dev-check.") as tmp:
        os.makedirs(os.path.join(tmp, ".daily-dev"))
        shutil.copy(os.path.join(ROOT, "config", "daily-dev.gitignore"), os.path.join(tmp, ".daily-dev", ".gitignore"))
        git_env = {**{k: v for k, v in os.environ.items() if not k.startswith("GIT_")}, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}
        probes = {}
        for n in sorted(DURABLE_NAMES):
            for path in ([f".daily-dev/{n}"] if "." in n else [f".daily-dev/{n}/file{ext}" for ext in (".md", ".html", ".json", ".txt")]):
                probes[path] = n
        init = subprocess.run(["git", "init", "-q", tmp], capture_output=True, text=True, env=git_env)
        ignored = subprocess.run(["git", "-C", tmp, "-c", "core.excludesFile=" + os.devnull, "check-ignore", "--no-index", "--stdin"],
                                 input="\n".join(probes) + "\n", capture_output=True, text=True, env=git_env)
        if init.returncode != 0 or ignored.returncode not in (0, 1):
            problem(f"config/daily-dev.gitignore: git check-ignore could not run: {(init.stderr or ignored.stderr).strip()}")
        for name in sorted({probes.get(path, path) for path in ignored.stdout.split()}):
            problem(f"config/daily-dev.gitignore: ignores files of {name}, a durable artifact; ignoring it hides shared files")
    # A probe cannot guess a specific name such as plans/secret.md, so also flag any entry inside a durable folder.
    for n, line in enumerate(read("config/daily-dev.gitignore").splitlines(), 1):
        entry = line.strip()
        segs = [s for s in entry.strip("/").split("/") if s != "**"]
        if entry and not entry.startswith(("#", "!")) and segs and segs[0] in DURABLE_NAMES:
            problem(f"config/daily-dev.gitignore:{n}: '{entry}' is inside a durable artifact path; ignoring it hides shared files")
    out = subprocess.run([sys.executable, os.path.join(ROOT, "config", "dd-config"), "example"],
                         capture_output=True, text=True, cwd=ROOT)
    example = os.path.join(".daily-dev", "config.example.json")
    if not os.path.isfile(os.path.join(ROOT, example)):
        problem(f"{example} is missing; run config/dd-config example > {example}")
    elif out.returncode != 0 or json.loads(out.stdout) != json.loads(read(example)):
        problem(f"{example} does not match config/dd-config example; run config/dd-config example > {example}")


RELEASE_CONFIG = "release-please-config.json"
RELEASE_WORKFLOW = ".github/workflows/release-please.yml"


def check_releases():
    """release-please manages the releases, with the patch bump below 1.0 and a GitHub App token."""
    try:
        config = json.loads(read(RELEASE_CONFIG))
    except (OSError, ValueError) as e:
        problem(f"{RELEASE_CONFIG}: cannot read it: {e}")
        return
    root = (config.get("packages") or {}).get(".")
    if not isinstance(root, dict):
        problem(f'{RELEASE_CONFIG}: has no "." package')
        return
    for where in (config, root):
        if "release-as" in where:
            problem(f"{RELEASE_CONFIG}: release-as is set; it is set for one release only and removed after it")
    if root.get("bump-patch-for-minor-pre-major") is not True:
        problem(f"{RELEASE_CONFIG}: bump-patch-for-minor-pre-major must be true, so a feat bumps the patch below 1.0")
    if root.get("changelog-path") != "CHANGELOG.md":
        problem(f"{RELEASE_CONFIG}: changelog-path must be CHANGELOG.md")
    extra = root.get("extra-files")
    bumped = {f.get("path") for f in (extra if isinstance(extra, list) else []) if isinstance(f, dict)}
    for path in ("cli/pyproject.toml", "cli/uv.lock"):
        if path not in bumped:
            problem(f"{RELEASE_CONFIG}: extra-files must bump {path}")
    try:
        workflow = read(RELEASE_WORKFLOW)
    except OSError as e:
        problem(f"{RELEASE_WORKFLOW}: cannot read it: {e}")
        return
    steps = re.split(r"\n\s*- ", workflow)  # one chunk per step, its id and uses: together
    token = next((c for c in steps if re.search(r"uses:\s*actions/create-github-app-token@", c)), None)
    found = re.search(r"\bid:\s*([\w-]+)", token) if token else None
    if found is None:
        problem(f"{RELEASE_WORKFLOW}: must create a GitHub App token with an id, since GITHUB_TOKEN starts no CI on "
                "the release PR")
        return
    release = next((c for c in steps if re.search(r"uses:\s*googleapis/release-please-action@", c)), None)
    wanted = r"token:\s*\$\{\{\s*steps\." + re.escape(found.group(1)) + r"\.outputs\.token\s*\}\}"
    if release is None:
        problem(f"{RELEASE_WORKFLOW}: must run googleapis/release-please-action")
    elif not re.search(wanted, release):
        problem(f"{RELEASE_WORKFLOW}: release-please must get the App token (steps.{found.group(1)}.outputs.token)")


VERSION_JSON = re.compile(r"daily-dev\s+version\s+--json\b")
OLD_UPSTREAM = re.compile(
    r"daily-dev\s+upstream\b|\bupstream\s+(?:mode|sync)\b|[\"']daily-dev[\"']\s*,\s*[\"']upstream[\"']"
)
# A line that tells of the rename: it says so and names the new command.
EXPLAINS_RENAME = (re.compile(r"\brenamed?\b", re.IGNORECASE), re.compile(r"daily-dev\s+repo\b"))


def tracked():
    """The files git tracks, relative to the repository root, outside SKIP_DIRS."""
    out = subprocess.run(["git", "-C", ROOT, "ls-files", "-z"], capture_output=True, text=True, check=False)
    found = [p for p in out.stdout.split("\0") if p] if out.returncode == 0 else []
    return [p for p in found if not SKIP_DIRS & set(p.split("/")[:-1])]


def check_status_and_rename():
    """Skills read the installs from status --json, and the old upstream command is gone everywhere."""
    for ed in EDITIONS:
        for name in skills(ed):
            folder = os.path.join(ed, "skills", name)
            for dirpath, _, files in os.walk(os.path.join(ROOT, folder)):
                for f in files:
                    rel = os.path.relpath(os.path.join(dirpath, f), ROOT)
                    try:
                        text = read(rel)
                    except (OSError, UnicodeDecodeError):
                        continue
                    if VERSION_JSON.search(text):
                        problem(f"{rel}: reads daily-dev version --json; the installs come from daily-dev status --json")
    for rel in tracked():
        if rel == "CHANGELOG.md" or not os.path.isfile(os.path.join(ROOT, rel)):
            continue
        try:
            text = read(rel)
        except (OSError, UnicodeDecodeError):
            continue
        for i, line in enumerate(text.splitlines(), 1):
            if OLD_UPSTREAM.search(line) and not all(p.search(line) for p in EXPLAINS_RENAME):
                problem(f"{rel}:{i}: names the old upstream command; it is daily-dev repo now")


def check_risk_surfaces():
    """The risk-surface list is one sentence, copied unchanged into each skill that checks it."""
    copies = {}
    for ed in EDITIONS:
        for name in RISK_SURFACE_SKILLS:
            rel = os.path.join(ed, "skills", name, "SKILL.md")
            found = RISK_SURFACE.findall(read(rel))
            if len(found) != 1:
                problem(f"{rel}: has {len(found)} risk-surface sentences; keep exactly one")
            else:
                copies[rel] = found[0]
    if len(set(copies.values())) > 1:
        problem("risk-surface sentences differ: " + ", ".join(sorted(copies)) + "; keep them byte-identical")



def check_dev_command():
    """The dev-server command paragraph is copied unchanged into each skill that starts a dev server."""
    for ed in EDITIONS:
        copies = {}
        for name in DEV_COMMAND_SKILLS:
            rel = os.path.join(ed, "skills", name, "SKILL.md")
            found = DEV_COMMAND.findall(read(rel))
            if len(found) != 1:
                problem(f"{rel}: has {len(found)} dev-server command paragraphs; keep exactly one")
            else:
                copies[rel] = found[0]
        if len(set(copies.values())) > 1:
            problem("dev-server command paragraphs differ: " + ", ".join(sorted(copies)) + "; keep them byte-identical")


def main():
    check_editions()
    check_resolver_files()
    check_links()
    check_config_versions()
    check_invocation_and_size()
    check_settings()
    check_releases()
    check_risk_surfaces()
    check_dev_command()
    check_status_and_rename()
    for p in problems:
        print(f"FAIL: {p}")
    print(f"problems: {len(problems)}")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
