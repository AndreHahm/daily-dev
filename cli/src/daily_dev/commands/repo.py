"""``daily-dev repo``: show the repo mode and remotes, switch the mode, and sync a fork with upstream.

``ops.repo_mode`` does the switch itself.
"""

from pathlib import Path
from typing import Annotated

import typer

from daily_dev.core import gitops
from daily_dev.core.answers import Answers
from daily_dev.core.lock import write_lock
from daily_dev.core.result import Action, Change, Refused, Report, run
from daily_dev.ops import remotes, repo_mode
from daily_dev.options import Answers as AnswersOption
from daily_dev.options import ConfirmUserAnswers, DryRun, Json, Yes

repo_app = typer.Typer(
    help="Show the repo mode and remotes, switch between clone, fork, and source, and sync a fork.",
    invoke_without_command=True,
)

Mode = Annotated[str, typer.Argument(help="The repo mode to switch to: clone, fork, or source.", show_default=False)]
Fork = Annotated[
    str | None, typer.Option("--fork", help="The fork's remote URL, for a switch to fork mode.", show_default=False)
]


# Show


def show_report(*, as_json: bool, home: Path | None = None) -> Report:
    home = home or Path.home()
    repo, mode = remotes.require_clone(home), remotes.recorded_mode(home)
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


@repo_app.callback()
def show(ctx: typer.Context, json: Json = False) -> None:
    """Show the repo mode, the clone's remotes, and how far the clone is ahead or behind each."""
    if ctx.invoked_subcommand is None:
        run(remotes.refusing_git(lambda: show_report(as_json=json)), as_json=json)


# Switch the mode


@repo_app.command("mode")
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
        return repo_mode.switch(new, fork, given, dry_run=dry_run)

    run(remotes.refusing_git(operation), as_json=json, dry_run=dry_run)


# Sync a fork


def sync_report(*, dry_run: bool, home: Path | None = None) -> Report:
    home = home or Path.home()
    repo, mode_now = remotes.require_clone(home), remotes.recorded_mode(home)
    if mode_now != "fork":
        msg = f"repo sync is for a fork; the repo mode is {mode_now}, which daily-dev update keeps current"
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


@repo_app.command("sync")
def sync(json: Json = False, dry_run: DryRun = False) -> None:
    """Fork only: fast-forward the default branch to upstream's and push it to the fork."""
    run(remotes.refusing_git(lambda: sync_report(dry_run=dry_run)), as_json=json, dry_run=dry_run)
