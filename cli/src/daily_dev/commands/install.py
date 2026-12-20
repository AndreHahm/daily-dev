"""``daily-dev install``: everything both editions' SETUP.md do, in either scope, safe to repeat.

A new install lands on the latest trusted release and installs every part from its source tree. An install that
exists gets only what is missing, from the source tree at its recorded ``ref``, and is asked only the choices its
record does not hold; ``--reconfigure`` asks the feature choices again and removes what they turn off. The repo
mode of an existing clone comes from the clone, never from a question.
"""

import dataclasses
from contextlib import nullcontext
from pathlib import Path

from daily_dev.commands import uninstall
from daily_dev.core import files, gitops, records, source_tree, target, validate
from daily_dev.core.answers import Answer, Answers, Option, Question
from daily_dev.core.editions import Scope, selected
from daily_dev.core.lock import write_lock
from daily_dev.core.resolver import ResolverError
from daily_dev.core.result import Exit, Refused, Report, run
from daily_dev.ops import (
    clone,
    gitignore,
    hooks,
    missing,
    oracle,
    prereqs,
    questions,
    reconfigure,
    record,
    remotes,
    resolver_install,
    scope,
    self_install,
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
    Reconfigure,
    Root,
    ScopeOption,
    To,
    Yes,
)
from daily_dev.update import recorded, source

# One install's steps, shared with repair; kept here under their old name for the modules that import it.
STEPS = missing.STEPS
# Asked first for a new install, since a link-mode install follows the clone and needs no release.
LINK_QUESTIONS = ("skillsTracked", "skillMode")


@dataclasses.dataclass
class Options:
    edition: str | None
    scope: Scope | None
    root: Path | None
    answers: Answers
    dry_run: bool
    reconfigure: bool = False
    to: str | None = None


def _repo_mode(ws: Workspace, config: Path) -> str | None:
    value = (ws.read_json(config) or {}).get("repoMode")
    return value if isinstance(value, str) else None


def clone_mode(repo: Path, recorded: str | None, config: Path) -> tuple[str, str | None]:
    """The repo mode of an existing clone, never asked: the recorded one when the remotes agree, else from the
    remotes; with a note when only the remotes decided. A mismatch refuses before anything is written."""
    problem = remotes.mode_mismatch(repo, recorded)
    if problem is not None:
        msg = f"{config}: {problem}; install changes nothing until they agree"
        raise Refused(msg)
    if recorded is not None:
        return recorded, None
    if remotes.fork_remotes(repo):
        return "fork", None
    note = (
        f"Recorded repoMode clone, since {repo} has no upstream remote. If you push to the Daily-Dev repository "
        "itself, run daily-dev repo mode source."
    )
    return "clone", note


def off_branch(pinned: source.Pinned, remote: str, branch: str) -> Question:
    text = (
        f"{pinned.to} ({pinned.head[:12]}) is not on {remote}/{branch}, so no review of that branch covers it. "
        "Install it anyway?"
    )
    options = (Option("stop", "Stop"), Option("install", "Install it"))
    return Question("offBranch", text, options, user_only=True, yes="stop")


def _pin(ws: Workspace, repo: Path, mode: str, opts: Options) -> str:
    """The commit a new copy-mode install lands on: the latest trusted release, or the commit ``--to`` names.

    Refuses when there is no release, the fetch fails, or the user declines a commit off the default branch.
    """
    fetched = source.fetch(repo, mode, command="install")
    ws.warnings.extend(fetched.warnings)
    if opts.to is not None:
        pinned, on_branch = source.to(repo, fetched, opts.to)
        if not on_branch:
            question = off_branch(pinned, fetched.remote, fetched.branch)
            ws.warnings.append(question.text.removesuffix(" Install it anyway?"))
            if opts.answers.resolve_all(lambda _: [question])[question.id] != "install":
                msg = f"stopped before installing {opts.to}, which is not on {fetched.remote}/{fetched.branch}"
                raise Refused(msg)
        return pinned.head
    if not fetched.releases:
        msg = (
            f"{fetched.remote}/{fetched.branch} has no release yet (a vX.Y.Z tag on it), so a new install has none "
            "to land on; daily-dev install --to <ref> installs a commit instead"
        )
        raise Refused(msg)
    return fetched.releases[-1].commit


def _existing(ctx: Context) -> bool:
    """Whether the install is complete: its record names the commit it is at, or an earlier daily-dev wrote it.

    Install never takes the fresh path over the second kind; reading its parts refuses until update migrates it.
    """
    if missing.recorded_ref(ctx) is not None:
        return True
    return records.unmigrated(ctx.ws.read_json(ctx.target.record) or {}, ctx.edition.name)


@dataclasses.dataclass
class Planned:
    """Everything install decided before its first write: each install's context, the answers, and more."""

    contexts: list[Context]
    answers: dict[str, Answer]
    before: dict[str, dict[str, Answer]]  # an existing install's recorded answers, by question prefix
    old_sources: dict[str, Path | None]  # the source tree each existing install was read from
    removals: list[Context]
    built: str
    fresh: bool


def install_report(opts: Options, home: Path) -> Report:
    ws = Workspace(home, dry_run=opts.dry_run)
    report = Report(changes=ws.changes, warnings=ws.warnings, dry_run=opts.dry_run)
    config = home / ".daily-dev" / "config.json"
    repo = clone.path(home)
    exists = clone.check(home)
    recorded_mode = _repo_mode(ws, config)
    notes: list[str] = []
    known_mode = recorded_mode
    if exists:
        known_mode, note = clone_mode(repo, recorded_mode, config)
        notes += [note] if note else []
    first = opts.answers.resolve_all(
        questions.bootstrap(opts.edition is not None, opts.scope is not None, known_mode, exists)
    )
    editions = selected(opts.edition or str(first["edition"]))
    install_scope = opts.scope or Scope(str(first["scope"]))
    mode = known_mode or str(first["repoMode"])
    targets = [target.resolve(e, install_scope, opts.root, home=home) for e in editions]
    ws.warnings.extend(prereqs.missing(editions))
    created: list[Path] = []
    previous: bytes | None = None  # the config this run found, put back exactly when it refuses
    if not exists:
        clone.plan(ws, mode, _text(first.get("githubUser")))
        if opts.dry_run:
            ws.warnings.append(f"the rest of the install reads {repo}, which a dry run does not clone")
            return report
        # Read before the clone, so a config that cannot be read leaves no new clone behind.
        previous = config.read_bytes() if config.is_file() else None
        ws.apply()
        created.append(repo)
        if previous is None:
            created.append(config)
        ws.record(config, [(("repoMode",), mode)])  # so a run that stops for answers keeps the mode
        ws.apply()
    try:
        planned = _plan(ws, opts, targets, repo, config, mode, install_scope)
    except Refused:
        for path in reversed(created):  # what this run created, before it wrote to any install
            files.trash(path, home=home)
        if previous is not None:
            files.atomic_write(config, previous, root=None, home=home)
        raise
    contexts, answers = planned.contexts, planned.answers
    for other in planned.removals:
        uninstall.remove_install(other)
        if record.claim_only(other):
            notes.append(
                f"The shared settings of the {other.target.label} install stayed; a later daily-dev uninstall can "
                "remove them."
            )

    ws.record(config, [(("repoMode",), mode)])
    _user_copy(ws, repo, config, planned.built, add_only=not planned.fresh)
    if answers.get("selfInstall") == "install":
        # From the commit the installs are at, never a clone checkout that moved past them.
        tree = source_tree.extract(repo, planned.built, home) if planned.built != "HEAD" else None
        self_install.plan(ws, repo, config, ref=planned.built, source=tree)
    if any(not ctx.repository for ctx in contexts):
        gitignore.user_scope(ws)
    oracle.plan(ws, config, answers)
    ws.apply()
    for ctx in contexts:
        if ctx.reconfigure:
            reconfigure.undo(ctx, planned.before[ctx.prefix], planned.old_sources[ctx.prefix])
            ws.apply()
        missing.put_back(ctx)
        if ctx.target.root is not None and not opts.dry_run:
            for problem in resolver_install.ignore_problems(ctx.target.root):
                report.problem("not-ignored", problem)
    ws.warnings.extend(w for w in opts.answers.warnings if w not in ws.warnings)
    roots = {ctx.target.root for ctx in contexts if ctx.target.root is not None}
    report.data = {"targets": [ctx.target.to_json() for ctx in contexts], "commit": commit_list(ws, roots)}
    hint = self_install.path_hint()
    notes += [hint] if hint else []
    if report.data["commit"]:
        notes.append("Commit these tracked files yourself: " + ", ".join(report.data["commit"]))
    notes.append(
        "Start a new session to load the skills, then run /dd-planning to plan a change and /dd-finalize to ship it."
    )
    report.data["notes"] = notes
    return report


def _plan(
    ws: Workspace, opts: Options, targets: list, repo: Path, config: Path, mode: str, install_scope: Scope
) -> Planned:
    """Every question and every check, before the first write to an install; a refusal here writes nothing."""
    home = ws.home
    contexts = [Context(ws, t, repo, {}, mode) for t in targets]
    before: dict[str, dict[str, Answer]] = {}
    old_sources: dict[str, Path | None] = {}
    known: dict[str, Answer] = {}
    for i, ctx in enumerate(contexts):
        ctx.target.check_config_home()  # an install this run would add to was made for another config home
        if not _existing(ctx):
            continue
        at = missing.at_ref(ctx)
        found = recorded.answers(at)
        newer = missing.updated_elsewhere(dataclasses.replace(at, answers=found), missing.trusted(repo, mode))
        if newer is not None:
            msg = (
                f"the committed files of the {ctx.edition.title} install in {ctx.target.base} are {newer.tag}, "
                f"newer than the {str(at.ref)[:12]} this machine records; run daily-dev update, which records that "
                "release without rewriting them, then run install again"
            )
            raise Refused(msg)
        before[ctx.prefix], old_sources[ctx.prefix] = found, at.source_root
        contexts[i] = dataclasses.replace(at, add_only=True, reconfigure=opts.reconfigure)
        if not opts.reconfigure:
            known.update(found)  # recorded choices are never asked again
    fresh = [ctx for ctx in contexts if not ctx.add_only]
    if fresh:
        known.update(_link_answers(opts, fresh, mode, known))
    pin: str | None = None
    for i, ctx in enumerate(contexts):
        if ctx.add_only or dataclasses.replace(ctx, answers=known).answer("skillMode") == "link":
            continue
        pin = pin or _pin(ws, repo, mode, opts)
        contexts[i] = dataclasses.replace(ctx, source_root=source_tree.extract(repo, pin, home), ref=pin)
    if opts.to is not None and pin is None:
        ws.warnings.append("--to pins a new copy-mode install only; daily-dev update --to moves one that exists")
    refs = {ctx.ref for ctx in contexts if ctx.ref} | source_tree.referenced(home)
    built = self_install.newest(repo, refs) or "HEAD"
    tag = self_install.release_at(repo, built, mode)
    # Records whose commits the clone lacks, or interrupted ones with none, leave only the clone's checkout, which
    # never judges the CLI, as in doctor; with no record at all, HEAD is what a new link-mode install records.
    judged = built != "HEAD" or not target.installs(home, partial=True)

    def build(answers: dict[str, Answer]) -> list:
        repository = install_scope is Scope.repository
        choices = bool(fresh) or opts.reconfigure
        shared = questions.shared(
            judged and self_install.needed(ws, repo, config, ref=built, tag=tag),
            contexts[0].source_base,
            repository,
            choices=choices,
        )
        found = list(shared(answers))
        for ctx in contexts:
            ctx.answers = answers
            names = clone.skill_names(repo, ctx.edition.source)
            if conflict := scope.question(ctx, names):
                found.append(conflict)
                if ctx.answer("otherScope") == "uninstall":
                    other = uninstall.at_ref(Context(ws, scope.other_installs(ctx)[0], repo, answers, mode))
                    asked = questions.for_uninstall(other)
                    found += asked
                    if all(q.id in answers for q in asked):
                        qid = f"{ctx.edition.name}.confirmUninstall"
                        found += [q for q in [uninstall.confirm_question(qid, other)] if q is not None]
            asked = questions.for_edition(_with_instructions(ctx), reconfigure=ctx.reconfigure)
            if ctx.add_only:  # a part that exists stays as it is, so nothing asks about replacing one
                asked = [q for q in asked if not _replaces(q.id, ctx.prefix)]
            if ctx.reconfigure:
                asked = [reconfigure.default(q, before[ctx.prefix].get(q.id)) for q in asked]
            found += asked
        return found

    answers = opts.answers.resolve_all(build, known)
    ws.warnings.extend(_kept_answers(opts.answers, known))
    for prefix, found in before.items():  # a recorded choice this run did not ask keeps its answer
        answers = {**{k: v for k, v in found.items() if k.startswith(f"{prefix}.")}, **answers}
    contexts = [_with_instructions(_answered(ctx, answers, old_sources)) for ctx in contexts]
    # Every check passes before the other scope's install is removed, so a refusal never leaves neither.
    removals = []
    for ctx in contexts:
        if ctx.reconfigure:
            reconfigure.check(ctx, before[ctx.prefix])
        removed = ctx.answer("otherScope") == "uninstall" and ctx.answer("confirmUninstall") != "stop"
        if removed:
            removals.append(_removal(ctx, repo, answers, mode))
        scope.check(
            ctx,
            clone.skill_names(repo, ctx.edition.source),
            any(hooks.enabled(ctx, f) for f in hooks.FEATURES),
            conflicts=not removed,
        )
    return Planned(contexts, answers, before, old_sources, removals, built, bool(fresh))


def _link_answers(opts: Options, fresh: list[Context], mode: str, known: dict[str, Answer]) -> dict[str, Answer]:
    """The answers that decide whether a new install links its skills, asked before its release is looked up."""
    if mode not in ("fork", "source"):
        return {}

    def build(answers: dict[str, Answer]) -> list[Question]:
        out = []
        for ctx in fresh:
            ctx.answers = answers
            ids = {f"{ctx.prefix}.{q}" for q in LINK_QUESTIONS}
            out += [q for q in questions.for_edition(ctx) if q.id in ids]
        return out

    return opts.answers.resolve_all(build, known)


def _answered(ctx: Context, answers: dict[str, Answer], old_sources: dict[str, Path | None]) -> Context:
    """The context with the run's answers. A new install that links its skills follows the clone, and so does an
    install reconfigured to link; one reconfigured from links to copies reads the source tree at its ``ref``."""
    ctx = dataclasses.replace(ctx, answers=answers)
    link = ctx.answer("skillMode") == "link"
    if link and (not ctx.add_only or ctx.reconfigure):
        return dataclasses.replace(ctx, source_root=None, ref=None)
    if ctx.reconfigure and not link and ctx.source_root is None and old_sources.get(ctx.prefix) is None:
        commit = gitops.head(ctx.clone, str(ctx.ref or "HEAD"))
        return dataclasses.replace(ctx, source_root=source_tree.extract(ctx.clone, commit, ctx.home), ref=commit)
    return ctx


def _replaces(qid: str, prefix: str) -> bool:
    return qid.startswith((f"{prefix}.replaceSection.", f"{prefix}.customized"))


def _kept_answers(given: Answers, known: dict[str, Answer]) -> list[str]:
    """A warning for each answer the answers file gives that differs from the install's recorded choice."""
    differ = sorted(k for k, v in known.items() if k in given.given and given.given[k] != v)
    if not differ:
        return []
    return [f"kept the recorded answers to {', '.join(differ)}; install --reconfigure asks the choices again"]


def _user_copy(ws: Workspace, repo: Path, config: Path, built: str, *, add_only: bool) -> None:
    """The resolver's user copy from the newest commit the installs are at. Only a missing one is put back when
    every install exists already, and it never moves backwards from where the CLI was built."""
    if built == "HEAD":
        resolver_install.user_copy(ws, repo, add_only=add_only)
        return
    older = self_install.backwards(repo, built, self_install.built_from(ws, repo, config))
    tree = source_tree.extract(repo, built, ws.home)
    resolver_install.user_copy(ws, tree, add_only=add_only or older)


def _removal(ctx: Context, repo: Path, answers: dict[str, Answer], mode: str) -> Context:
    """The other scope's install to remove first; refused when skills it keeps would still shadow this one."""
    other = uninstall.at_ref(Context(ctx.ws, scope.other_installs(ctx)[0], repo, answers, mode))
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
    reconfigure_: Reconfigure = False,
    to: To = None,
    json: Json = False,
    dry_run: DryRun = False,
) -> None:
    """Install Daily-Dev for one or both editions, in User or Repository scope; a rerun adds only what is missing."""

    def operation() -> Report:
        ref = validate.ref(to, Path.cwd()) if to is not None else None
        given = Answers(answers, yes=yes, confirm_user_answers=confirm_user_answers, json_output=json)
        opts = Options(str(edition) if edition else None, scope_, root, given, dry_run, reconfigure_, ref)
        return execute(opts)

    run(operation, as_json=json, dry_run=dry_run)
