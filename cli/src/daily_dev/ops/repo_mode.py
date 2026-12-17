"""Switching the repo mode: rewrite the clone's remotes, set ``repoMode``, and reconcile ``dd-contribute-daily-dev``.

A clone leaves the contribute skill out of every install; a fork or a source checkout installs it, so each record
and its skills folder agree with the mode. ``daily-dev repo mode`` and a clone-mode ``contribute submit`` run it.
"""

import dataclasses
from collections.abc import Sequence
from contextlib import nullcontext
from pathlib import Path

from daily_dev.core import files, records, target, validate
from daily_dev.core.answers import Answers
from daily_dev.core.lock import write_lock
from daily_dev.core.result import Action, Refused, Report, UsageProblem
from daily_dev.doctor.checks import recorded_context, skills_step
from daily_dev.ops import claude_settings, clone, questions, record, remotes, skills
from daily_dev.ops.base import Context, StepFailed, Workspace
from daily_dev.ops.record import CONTRIBUTE


def fork_url(given: str | None, answers: Answers) -> str:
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
        if records.top_level_legacy(ws.read_json(t.record) or {}, t.edition.name):
            # Its keys sit at the top level until update's migrations move them; an edit here would split them.
            ws.warnings.append(
                f"left the {t.edition.title} User install alone: its record is from an earlier daily-dev; run "
                "daily-dev update, then switch the mode again"
            )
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
        _record_contribute(ctx, mode)
        ws.apply()


def _record_contribute(ctx: Context, mode: str) -> None:
    """Keep ``installed`` in step with dd-contribute-daily-dev; a record without it stays for the update to fill."""
    rec = (ctx.ws.read_json(ctx.target.record) or {}).get(ctx.edition.name)
    have = rec.get("installed") if isinstance(rec, dict) else None
    names = have.get("skills") if isinstance(have, dict) else None
    if not isinstance(names, list):
        return
    want = [n for n in names if n != CONTRIBUTE]
    if (
        mode != "clone"
        and ctx.source("skills", CONTRIBUTE).is_dir()
        and record.owned(ctx, CONTRIBUTE, present_only=False)
    ):
        want = sorted([*want, CONTRIBUTE])
    if want != names:
        ctx.ws.record(ctx.target.record, [ctx.edit(("installed", "skills"), want)])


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
            claude_settings.claim_rules(ctx, added)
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
        claude_settings.remove_rules(ctx, [CONTRIBUTE])


def switch(
    new: str,
    fork: str | None,
    answers: Answers,
    *,
    dry_run: bool,
    home: Path | None = None,
    keep: Sequence[str] = (),
    locked: bool = False,
) -> Report:
    """Switch to ``new``. ``keep`` names clone folders whose changes the caller commits next, so they do not count
    as local changes; ``locked`` says the caller holds the write lock already."""
    home = home or Path.home()
    if new not in remotes.MODES:
        msg = f"the repo mode must be one of {', '.join(remotes.MODES)}"
        raise UsageProblem(msg)
    if fork is not None and new != "fork":
        msg = "--fork goes with a switch to fork mode"
        raise UsageProblem(msg)
    repo, old = remotes.require_clone(home), remotes.recorded_mode(home)
    ws = Workspace(home, dry_run=dry_run)
    report = Report(changes=ws.changes, warnings=ws.warnings, dry_run=dry_run)
    report.data = {"from": old, "to": new}
    if new == old:
        # The remotes are as the mode expects; finish reconciling the installs, which a failed switch may not have.
        with nullcontext() if dry_run or locked else write_lock(home):
            _reconcile(ws, repo, new)
        report.data["notes"] = [f"The repo mode is already {new}" + ("; nothing changed." if not ws.changes else ".")]
        return report
    # When the recorded mode disagrees with the remotes and the new one agrees, only the record moves.
    mismatch = remotes.mode_mismatch(repo, old) is not None
    shaped = mismatch and remotes.mode_mismatch(repo, new) is None
    if mismatch and not shaped:
        have = "fork" if remotes.fork_remotes(repo) else "clone (or source)"
        msg = (
            f"repoMode is {old} and {repo}'s remotes are a {have}'s, so {new} would disagree with them too; run "
            f"daily-dev repo mode {have.split()[0]} to record the mode the remotes have, then switch from there"
        )
        raise Refused(msg)
    if not shaped:
        remotes.require_clean(repo, "switching the repo mode", keep)
    url = fork_url(fork, answers) if new == "fork" and old != "fork" and not shaped else None
    if url is not None and not remotes.reachable(repo, url):
        msg = f"git cannot reach the fork {url}; create it on GitHub first, or pass --fork with its URL"
        raise Refused(msg)
    report.warn(*answers.warnings)
    with nullcontext() if dry_run or locked else write_lock(home):
        before = remotes.urls(repo)
        report.data["remotes"] = (
            {"before": before, "after": before} if shaped else remotes.rewrite(ws, repo, old, new, url)
        )
        ws.record(home / ".daily-dev" / "config.json", [(("repoMode",), new)])
        ws.apply()
        try:
            _reconcile(ws, repo, new)
        except (OSError, Refused, StepFailed) as error:
            msg = (
                f"the repo mode is now {new}, but adding or removing {CONTRIBUTE} stopped: {error}; fix that, then "
                f"run daily-dev repo mode {new} again to finish"
            )
            raise Refused(msg) from error
    report.data["notes"] = [
        f"Switched the repo mode from {old} to {new}. To switch back, run daily-dev repo mode {old}"
        + (" --fork <url>" if old == "fork" else "")
        + "."
    ]
    return report
