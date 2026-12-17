"""``daily-dev install``: everything both editions' SETUP.md do, in either scope, safe to repeat."""

import dataclasses
from collections.abc import Callable
from contextlib import nullcontext
from pathlib import Path

from daily_dev.commands import uninstall
from daily_dev.core import gitops, source_tree, target
from daily_dev.core.answers import Answer, Answers
from daily_dev.core.editions import Scope, selected
from daily_dev.core.lock import write_lock
from daily_dev.core.resolver import ResolverError
from daily_dev.core.result import Exit, Refused, Report, run
from daily_dev.ops import (
    claude_settings,
    clone,
    codex_settings,
    gitignore,
    hooks,
    instructions,
    mcp,
    oracle,
    prereqs,
    presets,
    questions,
    record,
    remotes,
    resolver_install,
    scope,
    self_install,
    shared_settings,
    skills,
)
from daily_dev.ops.base import Context, StepFailed, Workspace, commit_list
from daily_dev.options import (
    Answers as AnswersOption,
)
from daily_dev.options import (
    ConfirmUserAnswers,
    DryRun,
    EditionOption,
    Json,
    Root,
    ScopeOption,
    Yes,
)

SETTINGS = {"s": claude_settings.plan, "toml": codex_settings.plan}


def _settings(ctx: Context) -> None:
    for kind, step in SETTINGS.items():
        if kind in ctx.edition.settings:
            step(ctx)


def _init(ctx: Context) -> None:
    if ctx.target.root is not None:
        resolver_install.init(ctx.ws, ctx.target.root)


# One install's steps, in SETUP.md's order; each is applied before the next plans.
STEPS: tuple[Callable[[Context], None], ...] = (
    record.start,
    shared_settings.record,  # before any step claims a shared setting
    gitignore.exclude_lines,
    skills.plan,
    _settings,
    gitignore.daily_dev_folder,
    _init,
    instructions.plan,
    hooks.plan,
    presets.plan,
    prereqs.companion,
    mcp.plan,
    record.finish,  # last: ref marks the install as complete
)


@dataclasses.dataclass
class Options:
    edition: str | None
    scope: Scope | None
    root: Path | None
    answers: Answers
    dry_run: bool


def _repo_mode(ws: Workspace, config: Path) -> str | None:
    value = (ws.read_json(config) or {}).get("repoMode")
    return value if isinstance(value, str) else None


def install_report(opts: Options, home: Path) -> Report:
    ws = Workspace(home, dry_run=opts.dry_run)
    report = Report(changes=ws.changes, warnings=ws.warnings, dry_run=opts.dry_run)
    config = home / ".daily-dev" / "config.json"
    repo = clone.path(home)
    exists = clone.check(home)
    mode = _repo_mode(ws, config)
    # A fork has both remotes: upstream to update from and origin to push to.
    fork_remotes = exists and {"origin", "upstream"} <= set(remotes.names(repo))
    first = opts.answers.resolve_all(
        questions.bootstrap(opts.edition is not None, opts.scope is not None, fork_remotes, mode)
    )
    editions = selected(opts.edition or str(first["edition"]))
    install_scope = opts.scope or Scope(str(first["scope"]))
    mode = mode or str(first["repoMode"])
    fork = _fork_switch(repo, mode, _text(first.get("githubUser"))) if exists and not fork_remotes else None
    targets = [target.resolve(e, install_scope, opts.root, home=home) for e in editions]
    ws.warnings.extend(prereqs.missing(editions))
    if not exists:
        clone.plan(ws, mode, _text(first.get("githubUser")))
        if opts.dry_run:
            ws.warnings.append(f"the rest of the install reads {repo}, which a dry run does not clone")
            return report
        ws.apply()

    contexts = [Context(ws, t, repo, {}, mode) for t in targets]

    def build(answers: dict[str, Answer]) -> list:
        repository = install_scope is Scope.repository
        found = list(questions.shared(self_install.needed(ws, repo, config), repo, repository)(answers))
        for ctx in contexts:
            ctx.answers = answers
            names = clone.skill_names(repo, ctx.edition.source)
            if conflict := scope.question(ctx, names):
                found.append(conflict)
                if ctx.answer("otherScope") == "uninstall":
                    other = Context(ws, scope.other_installs(ctx)[0], repo, answers, mode)
                    asked = questions.for_uninstall(other)
                    found += asked
                    if all(q.id in answers for q in asked):
                        qid = f"{ctx.edition.name}.confirmUninstall"
                        found += [q for q in [uninstall.confirm_question(qid, other)] if q is not None]
            found += questions.for_edition(_with_instructions(ctx))
        return found

    answers = opts.answers.resolve_all(build)
    contexts = [_with_instructions(dataclasses.replace(ctx, answers=answers)) for ctx in contexts]
    # Every check passes before the other scope's install is removed, so a refusal never leaves neither.
    removals = []
    for ctx in contexts:
        removed = ctx.answer("otherScope") == "uninstall" and ctx.answer("confirmUninstall") != "stop"
        if removed:
            removals.append(_removal(ctx, repo, answers, mode))
        scope.check(
            ctx,
            clone.skill_names(repo, ctx.edition.source),
            any(hooks.enabled(ctx, f) for f in hooks.FEATURES),
            conflicts=not removed,
        )
    if fork is not None:
        # Before the other scope's install goes and before repoMode, so a failed rewrite leaves both as they were.
        remotes.rewrite(ws, repo, "clone", "fork", fork)
    for other in removals:
        uninstall.remove_install(other)

    ws.record(config, [(("repoMode",), mode)])
    resolver_install.user_copy(ws, repo)
    if answers.get("selfInstall") == "install":
        # From the commit the installs are at, never a clone checkout that moved past them.
        built = self_install.reference(ws, repo)
        tree = source_tree.extract(repo, built, home) if built != "HEAD" else None
        self_install.plan(ws, repo, config, ref=built, source=tree)
    if any(not ctx.repository for ctx in contexts):
        gitignore.user_scope(ws)
    oracle.plan(ws, config, answers)
    ws.apply()
    for ctx in contexts:
        for step in STEPS:
            step(ctx)
            ws.apply()
        if ctx.target.root is not None and not opts.dry_run:
            for problem in resolver_install.ignore_problems(ctx.target.root):
                report.problem("not-ignored", problem)
    ws.warnings.extend(w for w in opts.answers.warnings if w not in ws.warnings)
    roots = {ctx.target.root for ctx in contexts if ctx.target.root is not None}
    report.data = {"targets": [ctx.target.to_json() for ctx in contexts], "commit": commit_list(ws, roots)}
    hint = self_install.path_hint()
    notes = [hint] if hint else []
    if report.data["commit"]:
        notes.append("Commit these tracked files yourself: " + ", ".join(report.data["commit"]))
    notes.append(
        "Start a new session to load the skills, then run /dd-planning to plan a change and /dd-finalize to ship it."
    )
    report.data["notes"] = notes
    return report


def _fork_switch(repo: Path, mode: str, user: str | None) -> str | None:
    """For fork mode on an existing plain clone, the fork URL its origin becomes, as ``upstream mode fork`` does.

    The checks run before any write: the update fetches the ``upstream`` remote in fork mode, so install records
    fork only together with the remotes a fork has.
    """
    if mode != "fork":
        return None
    names = remotes.names(repo)
    if "upstream" in names and "origin" not in names:
        msg = (
            f"{repo} has an upstream remote but no origin for the fork; add it with git -C {repo} remote add origin "
            f"{clone.fork_url(str(user))}, then run install again"
        )
        raise Refused(msg)
    if "origin" not in names:
        msg = f"{repo} has no origin remote to keep as upstream; add it with git -C {repo} remote add origin {clone.UPSTREAM}"
        raise Refused(msg)
    remotes.require_clean(repo, "making it a fork")
    url = clone.fork_url(str(user))
    if not remotes.reachable(repo, url):
        msg = f"git cannot reach the fork {url}; create it on GitHub first, then run install again"
        raise Refused(msg)
    return url


def _removal(ctx: Context, repo: Path, answers: dict[str, Answer], mode: str) -> Context:
    """The other scope's install to remove first; refused when skills it keeps would still shadow this one."""
    other = Context(ctx.ws, scope.other_installs(ctx)[0], repo, answers, mode)
    left = skills.kept(other) if other.target.scope is Scope.user else []
    if left:
        msg = (
            f"uninstalling the User install would keep {', '.join(left)} in {other.target.skills}, which would "
            f"shadow this install's skills; answer trash for them or move them away, then run install again"
        )
        raise scope.ScopeConflict(msg)
    return other


def _text(value: Answer | None) -> str | None:
    return value if isinstance(value, str) else None


def _with_instructions(ctx: Context) -> Context:
    name = ctx.answer("instructions")
    if not isinstance(name, str) or name == ctx.target.instructions_name:
        return ctx
    return dataclasses.replace(ctx, target=dataclasses.replace(ctx.target, instructions_name=name))


def execute(opts: Options, home: Path | None = None) -> Report:
    home = home or Path.home()
    lock = nullcontext() if opts.dry_run else write_lock(home)
    with lock:
        try:
            return install_report(opts, home)
        except (StepFailed, gitops.GitError, ResolverError, OSError) as error:
            report = Report(exit=Exit.problems, dry_run=opts.dry_run)
            report.problem("step-failed", f"{error}; run install again to resume")
            return report


def install(
    edition: EditionOption = None,
    scope_: ScopeOption = None,
    root: Root = None,
    yes: Yes = False,
    answers: AnswersOption = None,
    confirm_user_answers: ConfirmUserAnswers = False,
    json: Json = False,
    dry_run: DryRun = False,
) -> None:
    """Install Daily-Dev for one or both editions, in User or Repository scope."""

    def operation() -> Report:
        given = Answers(answers, yes=yes, confirm_user_answers=confirm_user_answers, json_output=json)
        opts = Options(str(edition) if edition else None, scope_, root, given, dry_run)
        return execute(opts)

    run(operation, as_json=json, dry_run=dry_run)
