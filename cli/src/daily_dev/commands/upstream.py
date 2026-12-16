"""``daily-dev upstream``: show the repo mode and remotes, switch the mode, and sync a fork with upstream.

A mode switch rewrites the clone's remotes, sets ``repoMode``, and reconciles ``dd-contribute-daily-dev`` in every
install: a clone leaves it out, a fork or a source checkout installs it, so each record and its skills folder agree.
"""

import dataclasses
from contextlib import nullcontext
from pathlib import Path
from typing import Annotated, Any

import typer

from daily_dev.core import files, gitops, target, validate
from daily_dev.core.answers import Answers
from daily_dev.core.lock import write_lock
from daily_dev.core.result import Action, Change, Refused, Report, UsageProblem, run
from daily_dev.doctor.checks import recorded_context, skills_step
from daily_dev.ops import clone, questions, remotes, skills
from daily_dev.ops.base import Context, StepFailed, Workspace
from daily_dev.ops.record import CONTRIBUTE
from daily_dev.options import Answers as AnswersOption
from daily_dev.options import ConfirmUserAnswers, DryRun, Json, Yes

upstream_app = typer.Typer(
    help="Show the repo mode and remotes, switch between clone, fork, and source, and sync a fork.",
    invoke_without_command=True,
)

Mode = Annotated[str, typer.Argument(help="The repo mode to switch to: clone, fork, or source.", show_default=False)]
Fork = Annotated[
    str | None, typer.Option("--fork", help="The fork's remote URL, for a switch to fork mode.", show_default=False)
]


def _repo(home: Path) -> Path:
    repo = clone.path(home)
    if not clone.check(home):
        msg = f"{repo} does not exist; run daily-dev install first"
        raise Refused(msg)
    return repo


def _mode(home: Path) -> str:
    try:
        value = (files.read_json(home / ".daily-dev" / "config.json") or {}).get("repoMode")
    except ValueError as error:
        msg = f"~/.daily-dev/config.json does not parse: {error}"
        raise Refused(msg) from error
    return value if isinstance(value, str) and value in remotes.MODES else "clone"


# Show


def show_report(*, as_json: bool, home: Path | None = None) -> Report:
    home = home or Path.home()
    repo, mode = _repo(home), _mode(home)
    report = Report()
    found = []
    for name, remote_url in remotes.urls(repo).items():
        branch = remotes.default_branch(repo, name)
        far = remotes.distance(repo, f"refs/remotes/{name}/{branch}") if branch else None
        found.append(
            {
                "name": name,
                "url": remote_url,
                "defaultBranch": branch,
                "ahead": far.ahead if far else None,
                "behind": far.behind if far else None,
            }
        )
    expected = remotes.upstream_remote(mode)
    if expected not in {r["name"] for r in found}:
        report.warn(f"repo mode {mode} updates from a remote named {expected}, which {repo} does not have")
    report.data = {"repoMode": mode, "clone": str(repo), "branch": remotes.current_branch(repo), "remotes": found}
    if not as_json:
        notes = [f"Repo mode: {mode}, clone {repo} on {report.data['branch'] or 'a detached HEAD'}."]
        for r in found:
            where = f", default branch {r['defaultBranch']}" if r["defaultBranch"] else ""
            far = f", {r['ahead']} ahead and {r['behind']} behind" if r["ahead"] is not None else ""
            notes.append(f"  {r['name']}: {r['url']}{where}{far}")
        report.data["notes"] = notes
    return report


@upstream_app.callback()
def upstream(ctx: typer.Context, json: Json = False) -> None:
    """Show the repo mode, the clone's remotes, and how far the clone is ahead or behind each."""
    if ctx.invoked_subcommand is None:
        run(remotes.refusing_git(lambda: show_report(as_json=json)), as_json=json)


# Switch the mode


def _fork_url(given: str | None, answers: Answers) -> str:
    if given is not None:
        return validate.remote_url(given)
    question = dataclasses.replace(questions.GITHUB_USER, default=remotes.gh_user())
    user = answers.resolve([question])["githubUser"]
    return clone.fork_url(str(user))


def _reconcile(ws: Workspace, repo: Path, mode: str) -> None:
    """Every install's record and skills folder agree on dd-contribute-daily-dev for ``mode``."""
    for t in target.installs(ws.home):
        if t.root is not None and not t.root.is_dir():
            continue
        ctx = recorded_context(ws, t, repo, mode)
        rec = (ws.read_json(t.record) or {}).get(t.edition.name)
        found = rec.get("excludeSkills") if isinstance(rec, dict) else None
        excluded = list(found) if isinstance(found, list) else []
        rest = [n for n in excluded if n != CONTRIBUTE]
        want = [*rest, CONTRIBUTE] if mode == "clone" else rest
        if want != excluded:
            ws.record(t.record, [ctx.edit(("excludeSkills",), want)])
        ws.apply()
        if mode == "clone":
            _remove_contribute(ctx)
        else:
            _add_contribute(ctx)
        ws.apply()


def _add_contribute(ctx: Context) -> None:
    """Only dd-contribute-daily-dev, as install puts a skill in place, with its skill permissions."""
    if not ctx.source("skills", CONTRIBUTE).is_dir():
        return
    skills_step(ctx, only=CONTRIBUTE)
    if "sl" in ctx.edition.settings and ctx.answer("autoMode") != "auto":
        sl = ctx.target.settings("sl")
        personal = ctx.ws.read_json(sl) or {}
        perms = personal.setdefault("permissions", {})
        if not isinstance(perms, dict):
            ctx.ws.warnings.append(f"{sl} has permissions that are not an object; add Skill({CONTRIBUTE}) yourself")
            return
        allow = perms.setdefault("allow", [])
        added = [r for r in (f"Skill({CONTRIBUTE})", f"Skill({CONTRIBUTE} *)") if r not in allow]
        if isinstance(allow, list) and added:
            allow.extend(added)
            for rule in added:
                ctx.ws.change(sl, "permissions.allow", Action.added, rule)
            ctx.ws.write_json(sl, personal, root=ctx.root_for(sl))


def _remove_contribute(ctx: Context) -> None:
    ws, dest = ctx.ws, ctx.target.skills / CONTRIBUTE
    source = ctx.source("skills", CONTRIBUTE)
    if dest.is_symlink():
        if not skills._ours(ctx, dest):
            ws.warnings.append(f"kept a link that points outside the clone: {dest}")
            return
    elif not dest.is_dir():
        return
    elif not source.is_dir() or not files._same_tree(source, dest):
        ws.warnings.append(f"kept {dest}, which you changed; remove it yourself if you no longer want it")
        return
    ws.remove(dest, root=ctx.root_for(dest))
    ws.change(dest, "", Action.removed)
    if "sl" in ctx.edition.settings:
        sl = ctx.target.settings("sl")
        personal = ws.read_json(sl) or {}
        perms = personal.get("permissions")
        allow = perms.get("allow") if isinstance(perms, dict) else None
        rules = [f"Skill({CONTRIBUTE})", f"Skill({CONTRIBUTE} *)"]
        if isinstance(allow, list) and any(r in allow for r in rules):
            personal["permissions"]["allow"] = [r for r in allow if r not in rules]
            for rule in rules:
                if rule in allow:
                    ws.change(sl, "permissions.allow", Action.removed, rule)
            ws.write_json(sl, personal, root=ctx.root_for(sl))


def _rewrite(ws: Workspace, repo: Path, old: str, new: str, fork: str | None) -> dict[str, Any]:
    """Stage the remote changes of one switch; returns the remotes before and after."""
    before = remotes.urls(repo)
    after = dict(before)
    # Each git command with the one that undoes it, so a failure partway leaves the remotes as they were.
    commands: list[tuple[list[str], list[str]]] = []
    if new == "fork" and old != "fork":
        upstream_url = before.get("origin")
        if upstream_url is None:
            msg = f"{repo} has no origin remote to keep as upstream"
            raise Refused(msg)
        if "upstream" in before:
            msg = f"{repo} already has a remote named upstream; remove or rename it first"
            raise Refused(msg)
        commands += [
            (["remote", "rename", "origin", "upstream"], ["remote", "rename", "upstream", "origin"]),
            (["remote", "add", "origin", str(fork)], ["remote", "remove", "origin"]),
        ]
        after = {**{k: v for k, v in before.items() if k != "origin"}, "upstream": upstream_url, "origin": str(fork)}
    elif old == "fork" and new != "fork":
        upstream_url = before.get("upstream")
        if upstream_url is None:
            msg = f"{repo} has no upstream remote, so it cannot tell which repository the fork came from"
            raise Refused(msg)
        # Renaming keeps upstream's remote-tracking refs and the branches' tracking, so the clone stays usable.
        fork_url = before.get("origin")
        undo_remove = ["remote", "add", "origin", fork_url] if fork_url else ["remote", "-v"]
        commands += [
            (["remote", "remove", "origin"], undo_remove),
            (["remote", "rename", "upstream", "origin"], ["remote", "rename", "origin", "upstream"]),
        ]
        after = {k: v for k, v in before.items() if k != "upstream"}
        after["origin"] = upstream_url
    for args, _ in commands:
        ws.change(repo, "remote " + " ".join(args[1:]), Action.changed)

    def rewrite() -> None:
        done: list[list[str]] = []
        for args, undo in commands:
            try:
                gitops.git(args, repo)
            except gitops.GitError as error:
                for back in reversed(done):
                    gitops.try_git(back, repo)
                msg = f"git {' '.join(args)} failed: {error}; the remotes are as they were, and nothing else changed"
                raise Refused(msg) from error
            done.append(undo)

    if commands:
        ws.act(rewrite)
    return {"before": before, "after": after}


def mode_report(new: str, fork: str | None, answers: Answers, *, dry_run: bool, home: Path | None = None) -> Report:
    home = home or Path.home()
    if new not in remotes.MODES:
        msg = f"the repo mode must be one of {', '.join(remotes.MODES)}"
        raise UsageProblem(msg)
    if fork is not None and new != "fork":
        msg = "--fork goes with a switch to fork mode"
        raise UsageProblem(msg)
    repo, old = _repo(home), _mode(home)
    ws = Workspace(home, dry_run=dry_run)
    report = Report(changes=ws.changes, warnings=ws.warnings, dry_run=dry_run)
    report.data = {"from": old, "to": new}
    if new == old:
        # The remotes are as the mode expects; finish reconciling the installs, which a failed switch may not have.
        with nullcontext() if dry_run else write_lock(home):
            _reconcile(ws, repo, new)
        report.data["notes"] = [f"The repo mode is already {new}" + ("; nothing changed." if not ws.changes else ".")]
        return report
    remotes.require_clean(repo, "switching the repo mode")
    url = _fork_url(fork, answers) if new == "fork" and old != "fork" else None
    if url is not None and not remotes.reachable(repo, url):
        msg = f"git cannot reach the fork {url}; create it on GitHub first, or pass --fork with its URL"
        raise Refused(msg)
    report.warn(*answers.warnings)
    with nullcontext() if dry_run else write_lock(home):
        report.data["remotes"] = _rewrite(ws, repo, old, new, url)
        ws.record(home / ".daily-dev" / "config.json", [(("repoMode",), new)])
        ws.apply()
        try:
            _reconcile(ws, repo, new)
        except (OSError, Refused, StepFailed) as error:
            msg = (
                f"the repo mode is now {new}, but adding or removing {CONTRIBUTE} stopped: {error}; fix that, then "
                f"run daily-dev upstream mode {new} again to finish"
            )
            raise Refused(msg) from error
    report.data["notes"] = [
        f"Switched the repo mode from {old} to {new}. To switch back, run daily-dev upstream mode {old}"
        + (" --fork <url>" if old == "fork" else "")
        + "."
    ]
    return report


@upstream_app.command("mode")
def mode(
    new: Mode,
    fork: Fork = None,
    yes: Yes = False,
    answers: AnswersOption = None,
    confirm_user_answers: ConfirmUserAnswers = False,
    json: Json = False,
    dry_run: DryRun = False,
) -> None:
    """Switch the repo mode: rewrite the remotes, set repoMode, and add or remove dd-contribute-daily-dev."""

    def operation() -> Report:
        given = Answers(answers, yes=yes, confirm_user_answers=confirm_user_answers, json_output=json)
        return mode_report(new, fork, given, dry_run=dry_run)

    run(remotes.refusing_git(operation), as_json=json, dry_run=dry_run)


# Sync a fork


def sync_report(*, dry_run: bool, home: Path | None = None) -> Report:
    home = home or Path.home()
    repo, mode_now = _repo(home), _mode(home)
    if mode_now != "fork":
        msg = f"upstream sync is for a fork; the repo mode is {mode_now}, which daily-dev update keeps current"
        raise Refused(msg)
    branch = remotes.default_branch(repo, "upstream")
    if branch is None:
        msg = f"cannot tell the default branch of {repo}'s upstream remote; check that it can be reached"
        raise Refused(msg)
    if remotes.current_branch(repo) != branch:
        msg = f"check out {branch} in {repo} first (git -C {repo} switch {branch}); sync fast-forwards that branch"
        raise Refused(msg)
    dirty = gitops.status(repo)
    if dirty:
        msg = f"{repo} has local changes; commit or stash them before syncing"
        raise Refused(msg)
    report = Report(dry_run=dry_run)
    gitops.fetch(repo, "upstream", f"+refs/heads/{branch}:refs/remotes/upstream/{branch}")
    ref = f"refs/remotes/upstream/{branch}"
    far = remotes.distance(repo, ref)
    if far is None:
        msg = f"fetching upstream did not bring {branch}"
        raise Refused(msg)
    if far.ahead:
        msg = (
            f"{branch} has {far.ahead} commit{'s' if far.ahead != 1 else ''} upstream does not have, so it cannot "
            f"fast-forward; open a pull request for them, or reset {branch} to upstream/{branch} yourself"
        )
        raise Refused(msg)
    gitops.fetch(repo, "origin", f"+refs/heads/{branch}:refs/remotes/origin/{branch}")
    fork_ref = f"refs/remotes/origin/{branch}"
    if gitops.has_commit(repo, fork_ref) and not gitops.is_ancestor(repo, fork_ref, ref):
        msg = (
            f"your fork's {branch} has commits upstream does not have, so pushing upstream's {branch} there would "
            f"not fast-forward; merge or drop them on the fork first"
        )
        raise Refused(msg)
    report.data = {"branch": branch, "behind": far.behind, "head": gitops.head(repo, ref)}
    if dry_run:
        report.data["notes"] = [f"Would fast-forward {branch} by {far.behind} commits and push it to origin."]
        return report
    with write_lock(home):
        if far.behind:
            gitops.git(["merge", "--ff-only", "--quiet", ref], repo)
            report.changes.append(Change(str(repo), f"{branch} fast-forwarded by {far.behind}", Action.changed))
        gitops.push(repo, "origin", f"{branch}:{branch}")
    report.data["notes"] = [
        f"{branch} is at upstream's {report.data['head'][:12]} and pushed to origin; run daily-dev update to bring "
        "the installs along."
        if far.behind
        else f"{branch} already matches upstream; pushed it to origin."
    ]
    return report


@upstream_app.command("sync")
def sync(json: Json = False, dry_run: DryRun = False) -> None:
    """Fork only: fast-forward the default branch to upstream's and push it to the fork."""
    run(remotes.refusing_git(lambda: sync_report(dry_run=dry_run)), as_json=json, dry_run=dry_run)
