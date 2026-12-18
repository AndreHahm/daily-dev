"""``daily-dev contribute``: the mechanical part of contributing skill changes back to Daily-Dev.

``status`` lists how each installed skill differs from the version it was installed from (the source tree at the
install's ``ref``, or the clone for a link-mode install), for the contribute skill to classify. The skill then
mirrors the corrections into the clone; ``submit`` commits only what the clone's named skill folders hold, never
copying from an installed folder, pushes it, and opens the pull request (fork) or pushes to the base branch
(source). In clone mode it first offers the switch to a fork. Classifying drift, the cross-edition check, the
review, and the "why" text stay the skill's work.
"""

import hashlib
import os
import re
import shutil
from collections.abc import Callable
from contextlib import nullcontext
from pathlib import Path
from typing import Annotated

import typer

from daily_dev.commands.uninstall import label
from daily_dev.core import files, gitops, records, source_tree, target, validate
from daily_dev.core.answers import Answers, Option, Question
from daily_dev.core.editions import EDITIONS
from daily_dev.core.lock import write_lock
from daily_dev.core.result import Action, Change, Refused, Report, UsageProblem, run
from daily_dev.core.target import InstallTarget
from daily_dev.ops import clone, remotes, repo_mode
from daily_dev.options import Answers as AnswersOption
from daily_dev.options import ConfirmUserAnswers, DryRun, EditionOption, Json, Yes

contribute_app = typer.Typer(
    no_args_is_help=True, help="List installed-skill changes and submit the clone's skill fixes upstream."
)

SkillOption = Annotated[
    list[str], typer.Option("--skill", help="A skill to submit; repeat it for several.", show_default=False)
]
PushOnly = Annotated[
    bool,
    typer.Option(
        "--push-only", help="Source mode: push the commit a run before held back, once nothing new is upstream."
    ),
]
CONFIRM = "contribute.confirm"
FORK = Question(
    "contribute.fork",
    "Contributing needs a fork, and the clone is a plain clone. Make the clone a fork now? This is the switch "
    "daily-dev repo mode fork makes; the submit continues after it.",
    (
        Option("fork", "Make it a fork", "Rename origin to upstream, add your fork as origin, then submit."),
        Option("stop", "Stop", "Change nothing."),
    ),
    user_only=True,
    yes="stop",
)
NEEDS_FORK = "contributing needs a fork; switch with daily-dev repo mode fork"


# Status


def _files(folder: Path) -> dict[str, Path]:
    out: dict[str, Path] = {}
    if not folder.is_dir():
        return out
    for base, dirs, names in os.walk(folder):
        for name in [*names, *(d for d in dirs if (Path(base) / d).is_symlink())]:
            path = Path(base) / name
            out[str(path.relative_to(folder))] = path
    return out


def _same(a: Path, b: Path) -> bool:
    if a.is_symlink() or b.is_symlink():
        return a.is_symlink() and b.is_symlink() and a.readlink() == b.readlink()
    return a.read_bytes() == b.read_bytes() and bool(a.stat().st_mode & 0o100) == bool(b.stat().st_mode & 0o100)


def compare(installed: Path, base: Path) -> dict[str, list[str]]:
    """Files only the installed copy has (added), both have but differ (changed), and only ``base`` has
    (removed)."""
    mine, theirs = _files(installed), _files(base)
    return {
        "added": sorted(set(mine) - set(theirs)),
        "changed": sorted(n for n in set(mine) & set(theirs) if not _same(mine[n], theirs[n])),
        "removed": sorted(set(theirs) - set(mine)),
    }


def _base(t: InstallTarget, repo: Path, home: Path, report: Report) -> tuple[Path, str | None]:
    """The tree the install's skills came from, and its commit: the source tree at the recorded ``ref``, or the
    clone for a link-mode install, which follows it. Without a ``ref`` the clone has, the clone stands in, with a
    warning, since its newer upstream changes then show as the user's."""
    caveat = "so contribute status compares it with the clone, and the comparison may include upstream changes"
    try:
        raw = files.read_json(t.record) or {}
    except ValueError as error:
        report.warn(f"the {label(t)} install's record {t.record} does not parse ({error}), {caveat}; fix that file")
        return repo, None
    rec = raw.get(t.edition.name)
    if isinstance(rec, dict) and rec.get("linkSkills") is True:
        return repo, None
    ref = records.completed_ref(rec)
    if ref is not None and records.COMMIT.fullmatch(ref) and gitops.has_commit(repo, ref):
        return source_tree.extract(repo, ref, home), ref
    if ref is None and records.unmigrated(raw, t.edition.name):
        report.warn(
            f"the {label(t)} install records its commit as lastUpdateHead, the key an earlier daily-dev wrote, "
            f"{caveat}; daily-dev update migrates the record"
        )
        return repo, None
    shown = "no commit" if ref is None else f"{ref[:12]}, which is not a commit {repo} has"
    report.warn(f"the {label(t)} install records {shown}, {caveat}; daily-dev update records a release")
    return repo, None


def status_report(edition: str | None, *, as_json: bool, home: Path | None = None, cwd: Path | None = None) -> Report:
    home, cwd = home or Path.home(), cwd or Path.cwd()
    repo = remotes.require_clone(home)
    report = Report()
    found = []
    editions = [EDITIONS[edition]] if edition not in (None, "all") else list(EDITIONS.values())
    notes = []
    for ed in editions:
        t = target.active(ed, cwd, home=home)
        if t is None:
            continue
        root, ref = _base(t, repo, home, report)
        skills = []
        for name in clone.skill_names(root, ed.source):
            installed, base = t.skills / name, root / ed.source / "skills" / name
            if installed.is_symlink() or not installed.is_dir():
                continue
            diff = compare(installed, base)
            if not any(diff.values()):
                continue
            pending = gitops.status_paths(repo, f"{ed.source}/skills/{name}")
            folder = repo / ed.source / "skills" / name
            skills.append(
                {
                    "name": name,
                    "installed": str(installed),
                    "clone": str(folder),
                    "base": str(base),
                    **diff,
                    "clonePending": pending,
                }
            )
            notes.append(
                f"{name} ({label(t)}): {len(diff['added'])} added, {len(diff['changed'])} changed, "
                f"{len(diff['removed'])} removed"
                + (f"; the clone copy has {len(pending)} uncommitted" if pending else "")
            )
        found.append({"install": t.to_json(), "ref": ref, "skills": skills})
    report.data = {"clone": str(repo), "repoMode": remotes.recorded_mode(home), "installs": found}
    if not as_json:
        report.data["notes"] = notes or ["Every installed skill matches the version it was installed from."]
    return report


@contribute_app.command("status")
def status(edition: EditionOption = None, json: Json = False) -> None:
    """List each installed skill that differs from the version it was installed from, file by file."""
    run(remotes.refusing_git(lambda: status_report(str(edition) if edition else None, as_json=json)), as_json=json)


# Submit


def _paths(repo: Path, names: list[str]) -> list[str]:
    """Each named skill's folders in the clone, in every edition that has it; refuses other names."""
    available = {n for ed in EDITIONS.values() for n in clone.skill_names(repo, ed.source)}
    if not names:
        msg = "name at least one skill with --skill"
        raise UsageProblem(msg)
    out = []
    for name in names:
        validate.skill_name(name, available)
        out += [
            f"{ed.source}/skills/{name}" for ed in EDITIONS.values() if (repo / ed.source / "skills" / name).is_dir()
        ]
    return out


def _check_folders(repo: Path, paths: list[str]) -> None:
    for path in paths:
        folder = repo / path
        if folder.is_symlink():
            msg = f"{folder} is a symbolic link; daily-dev commits only real skill folders"
            raise Refused(msg)
        for base, dirs, names in os.walk(folder):
            for name in [*dirs, *names]:
                if (Path(base) / name).is_symlink():
                    msg = f"{Path(base) / name} is a symbolic link; replace it with the file before submitting"
                    raise Refused(msg)
    ignored = gitops.ls_files_args(repo, ["--others", "--ignored", "--exclude-standard"], paths)
    if ignored:
        msg = f"the skill folders hold files git ignores ({', '.join(ignored[:5])}); move them out before submitting"
        raise Refused(msg)


def _question(changed: list[str], stat: str, where: str) -> Question:
    listed = "\n".join(f"  {line}" for line in changed)
    return Question(
        CONFIRM,
        f"Commit these changes and {where}?\n{listed}\n{stat}".rstrip(),
        (Option("submit", "Submit them"), Option("cancel", "Cancel", "Change nothing.")),
        user_only=True,
        yes="cancel",
    )


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:40].strip("-") or "change"


def submit_report(
    names: list[str],
    title: str | None,
    body_file: Path | None,
    answers: Answers,
    *,
    push_only: bool,
    dry_run: bool = False,
    home: Path | None = None,
) -> Report:
    home = home or Path.home()
    repo, mode = remotes.require_clone(home), remotes.recorded_mode(home)
    if push_only and (names or title or body_file):
        msg = "--push-only takes no --skill, --title, or --body-file; it pushes the commit a run before held back"
        raise UsageProblem(msg)
    if push_only and mode != "source":
        msg = "--push-only is for source mode"
        raise UsageProblem(msg)
    # In clone mode origin is the upstream repository, and stays it after the switch, renamed to upstream.
    upstream_remote = remotes.upstream_remote(mode)
    base = remotes.default_branch(repo, upstream_remote)
    if base is None:
        msg = f"cannot tell the default branch of {upstream_remote}; check that {repo} can reach it"
        raise Refused(msg)
    report = Report(dry_run=dry_run)
    # Held for the whole run, so no update changes the clone between what the question shows and the commit.
    with nullcontext() if dry_run else write_lock(home):
        if push_only:
            _push_source(repo, base, report, dry_run=dry_run)
            return report
        _submit(repo, mode, base, names, title, body_file, answers, report, home=home, dry_run=dry_run)
    return report


def _offer_fork(repo: Path, paths: list[str], answers: Answers, home: Path) -> Callable[[], Report]:
    """Clone mode: ask whether to make the clone a fork, and the fork's GitHub user, before anything is written.

    Returns the switch, which the submit runs after its own question and before it commits. The changes under
    ``paths`` are the ones the submit commits, so they do not keep the switch from running.
    """
    if answers.resolve([FORK])[FORK.id] != "fork":
        raise Refused(NEEDS_FORK)
    url = None if remotes.fork_remotes(repo) else repo_mode.fork_url(None, answers)
    fork = url if url is not None else str(remotes.url(repo, "origin"))
    # The fork submit reads the fork's owner with gh after the switch; a fork gh cannot read refuses here instead.
    if remotes.gh_repo(fork, "owner", ".owner.login") is None:
        msg = (
            f"gh cannot read the fork {fork}; check that it exists and gh auth status, then run contribute submit again"
        )
        raise Refused(msg)
    return lambda: repo_mode.switch("fork", url, answers, dry_run=False, home=home, keep=paths, locked=True)


def _submit(
    repo: Path,
    mode: str,
    base: str,
    names: list[str],
    title: str | None,
    body_file: Path | None,
    answers: Answers,
    report: Report,
    *,
    home: Path,
    dry_run: bool,
) -> None:
    if not title or body_file is None:
        msg = "submit needs --title and --body-file"
        raise UsageProblem(msg)
    if "\n" in title or "\r" in title:
        msg = "--title must be one line"
        raise UsageProblem(msg)
    try:
        body = body_file.read_text(encoding="utf-8").strip()
    except OSError as error:
        msg = f"cannot read {body_file}: {error}"
        raise UsageProblem(msg) from error
    paths = _paths(repo, names)
    _check_folders(repo, paths)
    changed = gitops.status_paths(repo, *paths)
    if not changed:
        msg = f"the clone's {', '.join(paths)} hold no changes; mirror the corrections into the clone first"
        raise Refused(msg)
    current = remotes.current_branch(repo)
    if current is None:
        msg = f"{repo} has a detached HEAD; check out {base} first"
        raise Refused(msg)
    if mode == "source":
        if current != base:
            msg = f"{repo} is on {current}, not {base}; switch to {base} first"
            raise Refused(msg)
        others = [e for e in gitops.status_paths(repo) if e not in changed]
        if others:
            msg = (
                f"{repo} has other changes ({', '.join(e[3:] for e in others[:5])}); commit or stash them first, "
                "since the push needs a clean clone"
            )
            raise Refused(msg)
    stat = gitops.try_git(["diff", "--stat", "HEAD", "--", *paths], repo) or ""
    if dry_run and mode == "clone":
        # It asks neither the fork switch nor the confirmation; it reports that it would offer the switch.
        _plan(repo, mode, base, names, title, changed, stat, report)
        return
    switch = None
    if mode == "clone":
        _before_switch(repo, names, title)
        switch = _offer_fork(repo, paths, answers, home)
    shown = _fingerprint(repo, paths)
    where = f"open a pull request against {base} upstream" if mode != "source" else f"push them to {base}"
    choice = answers.resolve([_question(changed, stat, where)])[CONFIRM]
    report.warn(*answers.warnings)
    if choice != "submit":
        report.data["notes"] = ["Cancelled; nothing changed."]
        return
    if dry_run:  # the same question as the real run, then the plan instead of the submit
        _plan(repo, mode, base, names, title, changed, stat, report)
        return
    # The answer covers exactly what the question listed, down to the bytes of each file.
    _check_folders(repo, paths)
    if gitops.status_paths(repo, *paths) != changed or _fingerprint(repo, paths) != shown:
        msg = "the skill folders changed after the question listed them; run contribute submit again"
        raise Refused(msg)
    message = f"{title}\n\n{body}\n" if body else f"{title}\n"
    if switch is not None:
        _switch(switch, report)
        try:
            _submit_fork(repo, paths, names, title, body, message, base, current, report)
        except Refused as error:
            msg = (
                f"the clone is a fork now and stays one, but the submit stopped: {error}. Running daily-dev "
                "contribute submit again continues it"
            )
            raise Refused(msg) from error
        report.data["notes"] = [*report.data.pop("switchNotes"), *report.data["notes"]]
    elif mode == "fork":
        _submit_fork(repo, paths, names, title, body, message, base, current, report)
    else:
        try:
            _commit(repo, paths, message, report)
        except gitops.GitError as error:
            msg = f"git commit failed: {error}; the changes stay in the clone, uncommitted"
            raise Refused(msg) from error
        _push_source(repo, base, report)


def _before_switch(repo: Path, names: list[str], title: str) -> None:
    """Clone mode: the refusals a fork submit would meet that do not need the fork, checked before the offer, so a
    submit that cannot succeed never switches the mode. ``origin`` is still the upstream repository here."""
    _branch(repo, names, title)
    if shutil.which("gh") is None:
        msg = "a fork submit opens the pull request with gh, which is missing; install the GitHub CLI first"
        raise Refused(msg)
    if remotes.gh_repo(str(remotes.url(repo, "origin")), "nameWithOwner", ".nameWithOwner") is None:
        msg = "gh cannot read the upstream repository; check gh auth status"
        raise Refused(msg)


def _switch(switch: Callable[[], Report], report: Report) -> None:
    """Run the switch to a fork and carry its changes, warnings, and remotes into the submit's report."""
    done = switch()
    report.changes.extend(done.changes)
    report.warn(*done.warnings)
    report.data["switched"] = {k: done.data[k] for k in ("from", "to", "remotes") if k in done.data}
    report.data["switchNotes"] = list(done.data.get("notes", []))


def _branch(repo: Path, names: list[str], title: str) -> str:
    """The fork branch for the pull request; refuses one that exists already."""
    branch = validate.branch_name(f"improve/{names[0].removeprefix('dd-')}-{_slug(title)}", repo)
    if gitops.try_git(["show-ref", "--verify", "--quiet", f"refs/heads/{branch}"], repo) is not None:
        msg = f"the branch {branch} exists already; delete it or choose another title"
        raise Refused(msg)
    return branch


def _plan(
    repo: Path, mode: str, base: str, names: list[str], title: str, changed: list[str], stat: str, report: Report
) -> None:
    """A dry run's report: what the submit would commit, on which branch, and the pull request it would open."""
    fork = mode != "source"
    branch = _branch(repo, names, title) if fork else base
    report.data.update(files=[line[3:] for line in changed], diffStat=stat, branch=branch, base=base)
    report.data["title"] = title
    notes = []
    if mode == "clone":
        notes.append(
            "Would ask to make the clone a fork first, as daily-dev repo mode fork does, and stop on no; "
            "the dry run leaves the mode as it is."
        )
    notes.append(
        f"Would commit these changes on {branch}, started from upstream's {base}, push it to your fork, and open "
        f'the pull request "{title}" against {base} upstream:'
        if fork
        else f'Would commit these changes on {base} as "{title}", and push them to origin once it has nothing new:'
    )
    notes += [f"  {line}" for line in changed]
    notes += [f"  {line}" for line in stat.splitlines()]
    report.data["notes"] = notes


def _fingerprint(repo: Path, paths: list[str]) -> str:
    """A hash of every file's name, mode, and bytes under the skill folders."""
    digest = hashlib.sha256()
    for path in paths:
        for name, file in sorted(_files(repo / path).items()):
            digest.update(f"{path}/{name}\0{file.stat().st_mode & 0o111}\0".encode())
            digest.update(file.read_bytes() if file.is_file() else b"")
    return digest.hexdigest()


def _commit(repo: Path, paths: list[str], message: str, report: Report) -> None:
    gitops.git(["add", "-A", "--", *paths], repo)
    gitops.git(["commit", "--quiet", "-F", "-", "--", *paths], repo, stdin=message)
    report.changes.append(Change(str(repo), gitops.head(repo)[:12], Action.added, message.splitlines()[0]))


def _back(repo: Path, start: str, report: Report) -> None:
    if gitops.try_git(["switch", "--quiet", start], repo) is None:
        report.warn(f"could not switch {repo} back to {start}; switch yourself with git -C {repo} switch {start}")


def _submit_fork(
    repo: Path,
    paths: list[str],
    names: list[str],
    title: str,
    body: str,
    message: str,
    base: str,
    start: str,
    report: Report,
) -> None:
    """Commit on a branch started from upstream's base, so the pull request holds the skill changes alone."""
    upstream_repo = remotes.gh_repo(str(remotes.url(repo, "upstream")), "nameWithOwner", ".nameWithOwner")
    user = remotes.gh_repo(str(remotes.url(repo, "origin")), "owner", ".owner.login")
    if upstream_repo is None or user is None:
        msg = "gh cannot read the upstream repository or the fork's owner; check gh auth status"
        raise Refused(msg)
    branch = _branch(repo, names, title)
    try:
        gitops.fetch(repo, "upstream", f"+refs/heads/{base}:refs/remotes/upstream/{base}")
        gitops.git(["switch", "--quiet", "--no-track", "-c", branch, f"refs/remotes/upstream/{base}"], repo)
    except gitops.GitError as error:
        msg = f"cannot start {branch} from upstream's {base} with these changes: {error}; nothing changed"
        raise Refused(msg) from error
    try:
        _commit(repo, paths, message, report)
    except gitops.GitError as error:
        _back(repo, start, report)
        gitops.try_git(["branch", "-D", branch], repo)
        msg = f"git commit failed: {error}; the changes stay in the clone, uncommitted"
        raise Refused(msg) from error
    try:
        gitops.push(repo, "origin", f"{branch}:{branch}")
    except gitops.GitError as error:
        _back(repo, start, report)
        # Put the corrections back where they were, uncommitted, and drop the branch nobody else has.
        gitops.try_git(["restore", f"--source={branch}", "--worktree", "--", *paths], repo)
        gitops.try_git(["branch", "-D", branch], repo)
        report.changes.clear()
        msg = f"pushing {branch} to origin failed: {error}; the changes are back in the clone, uncommitted"
        raise Refused(msg) from error
    try:
        url = remotes.gh_pr_create(repo, upstream_repo, base, f"{user}:{branch}", title, body)
    except Refused as error:
        _back(repo, start, report)
        msg = (
            f"{error}; {branch} is pushed to your fork, so open the pull request yourself: gh pr create --repo "
            f"{upstream_repo} --base {base} --head {user}:{branch}"
        )
        raise Refused(msg) from error
    _back(repo, start, report)
    report.data.update(branch=branch, pullRequest=url, base=base, upstream=upstream_repo)
    report.data["notes"] = [f"Opened {url} from {user}:{branch}."]


def _push_source(repo: Path, base: str, report: Report, *, dry_run: bool = False) -> None:
    """Rebase on origin's base; push only when that brought nothing new. The installs keep their ref.

    A dry run fetches, then says whether it would push or hold the push back.
    """
    if remotes.current_branch(repo) != base:
        msg = f"{repo} is not on {base}; switch to it first"
        raise Refused(msg)
    if gitops.status(repo):
        msg = f"{repo} has uncommitted changes; commit or stash them before pushing"
        raise Refused(msg)
    retry = "your commit stays on {base}, unpushed; run daily-dev contribute submit --push-only to retry"
    try:
        gitops.fetch(repo, "origin", f"+refs/heads/{base}:refs/remotes/origin/{base}")
    except gitops.GitError as error:
        msg = f"fetching origin failed: {error}; " + retry.format(base=base)
        raise Refused(msg) from error
    remote = f"refs/remotes/origin/{base}"
    far = remotes.distance(repo, remote)
    if far is None or far.ahead == 0:
        msg = f"{base} has nothing to push to origin"
        raise Refused(msg)
    if dry_run:
        report.data.update(base=base, heldBack=bool(far.behind))
        report.data["notes"] = [
            f"Would rebase {base} onto origin's {far.behind} new commit{'s' if far.behind != 1 else ''} and hold "
            "the push back."
            if far.behind
            else f"Would push {far.ahead} commit{'s' if far.ahead != 1 else ''} to origin's {base}."
        ]
        return
    if far.behind:
        try:
            gitops.git(["rebase", "--quiet", remote], repo)
        except gitops.GitError as error:
            gitops.try_git(["rebase", "--abort"], repo)
            msg = (
                f"rebasing onto origin's {base} conflicts ({error}); the rebase is undone and your commit stays on "
                f"{base}, unpushed. Rebase it yourself with git -C {repo} rebase origin/{base}, then run daily-dev "
                "contribute submit --push-only"
            )
            raise Refused(msg) from error
        report.data["heldBack"] = True
        head = gitops.head(repo)
        held = (
            f"origin's {base} has {far.behind} new commit{'s' if far.behind != 1 else ''}; your commit is rebased onto "
            "them and not pushed. Run daily-dev contribute submit --push-only to push it. The installs stay at their "
            f"recorded ref: the change arrives with the next release, or now through daily-dev update --to {head}."
        )
        report.data["notes"] = [held]
        return
    try:
        gitops.push(repo, "origin", f"{base}:{base}")
    except gitops.GitError as error:
        msg = f"pushing {base} failed: {error}; " + retry.format(base=base)
        raise Refused(msg) from error
    head = gitops.head(repo)
    report.data.update(pushed=head, base=base)
    note = (
        f"Pushed {head[:12]} to origin's {base}. The installs stay at their recorded ref: the change arrives with the "
        f"next release, or now through daily-dev update --to {head}."
    )
    report.data["notes"] = [note]


@contribute_app.command("submit")
def submit(
    skill: SkillOption = [],  # noqa: B006 - typer reads the default, never mutates it
    title: Annotated[str | None, typer.Option("--title", help="The commit and pull request title.")] = None,
    body_file: Annotated[
        Path | None, typer.Option("--body-file", help="A file with the commit and pull request body.", dir_okay=False)
    ] = None,
    push_only: PushOnly = False,
    yes: Yes = False,
    answers: AnswersOption = None,
    confirm_user_answers: ConfirmUserAnswers = False,
    json: Json = False,
    dry_run: DryRun = False,
) -> None:
    """Commit the clone's changes to the named skills, push, and open the pull request (fork) or push (source).

    In clone mode it first offers to make the clone a fork."""

    def operation() -> Report:
        given = Answers(answers, yes=yes, confirm_user_answers=confirm_user_answers, json_output=json)
        return submit_report(list(skill), title, body_file, given, push_only=push_only, dry_run=dry_run)

    run(remotes.refusing_git(operation), as_json=json, dry_run=dry_run)
