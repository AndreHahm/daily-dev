"""``daily-dev uninstall``: remove one install of one edition, as both editions' SETUP.md Uninstall sections do.

Only what Daily-Dev added goes, and it goes to the trash. Every question is answered and the full removal list
confirmed before anything changes; the steps then plan through the same workspace a dry run uses.
"""

import dataclasses
import os
from collections.abc import Callable
from contextlib import nullcontext
from pathlib import Path

from daily_dev.core import files, gitops, source_tree, target
from daily_dev.core.answers import Answer, Answers, Option, Question
from daily_dev.core.editions import EDITIONS, Scope
from daily_dev.core.lock import write_lock
from daily_dev.core.result import Action, Change, Exit, Refused, Report, UsageProblem, run
from daily_dev.core.target import InstallTarget
from daily_dev.ops import (
    claude_settings,
    clone,
    codex_settings,
    gitignore,
    hooks,
    instructions,
    mcp,
    presets,
    questions,
    record,
    self_install,
    skills,
)
from daily_dev.ops.base import Context, StepFailed, Workspace, commit_list
from daily_dev.options import Answers as AnswersOption
from daily_dev.options import ConfirmUserAnswers, DryRun, EditionOption, Json, Root, ScopeOption, Self, Yes

O = Option


def _shared(ctx: Context) -> None:
    if "s" in ctx.edition.settings:
        claude_settings.remove(ctx)
    if "toml" in ctx.edition.settings:
        codex_settings.remove(ctx)


def target_file(ctx: Context) -> Path:
    """The shell setup's install target file of the edition (D11)."""
    return ctx.home / ".daily-dev" / f"target-{ctx.edition.name}.sh"


def _finish(ctx: Context) -> None:
    """Remove the shell setup's target file, then every folder the removals left empty."""
    t, shell_target = ctx.target, target_file(ctx)
    if shell_target.exists():
        ctx.ws.remove(shell_target)
        ctx.ws.change(shell_target, "", Action.removed)
    folders = [t.skills, t.hooks, t.instructions.parent, *(t.settings(k).parent for k in ctx.edition.settings)]

    def prune() -> None:
        for folder in dict.fromkeys(folders):
            stop = t.home / ".daily-dev" if folder.is_relative_to(t.home / ".daily-dev") else t.base
            hooks.prune(folder, stop)

    ctx.ws.act(prune)


# One install's removals; the record goes last, so an interrupted uninstall still finds the install.
STEPS: tuple[Callable[[Context], None], ...] = (
    skills.remove,
    hooks.remove,
    presets.remove,
    mcp.remove,
    instructions.remove,
    _shared,
    gitignore.remove_exclude_lines,
    record.remove,
    _finish,
)


def remove_install(ctx: Context) -> None:
    """Remove one install, applying each step before the next plans (a dry run only stages)."""
    for step in STEPS:
        step(ctx)
        ctx.ws.apply()


@dataclasses.dataclass
class Options:
    edition: str | None
    scope: Scope | None
    root: Path | None
    answers: Answers
    dry_run: bool
    self_: bool = False


def key(t: InstallTarget) -> str:
    return f"{t.edition.name}:{t.scope}:{t.root or ''}"


def label(t: InstallTarget) -> str:
    where = "User scope" if t.root is None else f"Repository scope in {t.root}"
    return f"{t.edition.title}, {where}"


def _same_root(recorded: Path, given: Path) -> bool:
    candidates = {os.path.realpath(given)}
    top = gitops.toplevel(given) if given.is_dir() else None
    if top is not None:
        candidates.add(os.path.realpath(top))
    return os.path.realpath(recorded) in candidates


def matching(opts: Options, home: Path) -> list[InstallTarget]:
    """The recorded installs the options name, interrupted ones included."""
    scope = Scope.repository if opts.root is not None and opts.scope is None else opts.scope
    out = []
    for t in target.installs(home, partial=True):
        if opts.edition not in (None, "all") and t.edition.name != opts.edition:
            continue
        if scope is not None and t.scope is not scope:
            continue
        if opts.root is not None and (t.root is None or not _same_root(t.root, opts.root)):
            continue
        out.append(t)
    return out


def others_remain(ws: Workspace, home: Path) -> bool:
    """Whether any install is still recorded: an edition object in config.json, or any file in projects/."""
    shared = ws.read_json(home / ".daily-dev" / "config.json") or {}
    if any(isinstance(shared.get(name), dict) for name in EDITIONS):
        return True
    projects = home / ".daily-dev" / "projects"
    return projects.is_dir() and any(ws.exists(p) for p in projects.iterdir())


def _left_after(home: Path, chosen: InstallTarget | None) -> bool:
    """Whether an install would remain once ``chosen`` is removed, from the records on disk."""
    ws = Workspace(home, dry_run=True)
    if chosen is not None:
        raw = ws.read_json(chosen.record) or {}
        raw.pop(chosen.edition.name, None)
        if raw or chosen.scope is Scope.user:
            ws.write_json(chosen.record, raw, root=None)
        else:
            ws.remove(chosen.record)
    return others_remain(ws, home)


def _home_listing(home: Path) -> str:
    folder = home / ".daily-dev"
    names = sorted(p.name + ("/" if p.is_dir() else "") for p in folder.iterdir() if p.name != ".lock")
    text = ", ".join(names) or "nothing"
    repo = clone.path(home)
    if repo.is_dir():
        if gitops.try_git(["status", "--porcelain"], repo):
            text += f". {repo} has uncommitted changes"
        if gitops.try_git(["log", "--oneline", "@{upstream}..HEAD"], repo):
            text += f". {repo} has commits that are not pushed"
    return text


def home_question(home: Path) -> Question:
    text = (
        f"No Daily-Dev install remains. Move {home / '.daily-dev'} to the trash as well? "
        f"It holds: {_home_listing(home)}."
    )
    opts = (O("keep", "Keep it"), O("remove", "Move it to the trash"))
    return Question("removeHome", text, opts, user_only=True, yes="keep")


SELF = Question(
    "removeSelf",
    "Uninstall the daily-dev command itself too? This runs uv tool uninstall daily-dev.",
    (O("keep", "Keep it"), O("remove", "Uninstall it")),
    user_only=True,
    yes="keep",
)


def _pick(found: list[InstallTarget]) -> Question:
    opts = tuple(O(key(t), label(t)) for t in found)
    return Question("install", "Which install should be removed?", opts, user_only=True)


def _repo_mode(ws: Workspace, home: Path) -> str:
    mode = (ws.read_json(home / ".daily-dev" / "config.json") or {}).get("repoMode")
    return mode if isinstance(mode, str) else "clone"


def _stage(ws: Workspace, home: Path, chosen: InstallTarget | None, answers: dict[str, Answer], opts: Options) -> None:
    """Stage the whole uninstall in ``ws``: the install, then the Daily-Dev home, then the CLI."""
    if chosen is not None:
        remove_install(Context(ws, chosen, clone.path(home), answers, _repo_mode(ws, home)))
    folder = home / ".daily-dev"
    if answers.get("removeHome") == "remove" and folder.exists() and not others_remain(ws, home):
        ws.remove(folder)
        ws.change(folder, "", Action.removed)
        ws.apply()
    if opts.self_ or answers.get("removeSelf") == "remove":
        self_install.remove(ws)
        ws.apply()


def _describe(change: Change) -> str:
    data = change.to_json()
    value = f" = {data['value']}" if "value" in data else ""
    return f"  {change.action} {change.file}: {change.key or '(file)'}{value}"


def _removal_list(qid: str, changes: list[Change]) -> Question | None:
    if not changes:
        return None
    listing = "\n".join(_describe(c) for c in changes)
    text = f"Remove these? Files go to the trash.\n{listing}"
    return Question(qid, text, (O("remove", "Remove them"), O("stop", "Stop")))


def _confirm(home: Path, chosen: InstallTarget | None, answers: dict[str, Answer], opts: Options) -> Question | None:
    ws = Workspace(home, dry_run=True)
    _stage(ws, home, chosen, answers, opts)
    return _removal_list("confirm", ws.changes)


def confirm_question(qid: str, ctx: Context) -> Question | None:
    """The removal list of one install, planned on a scratch workspace, to confirm before it is removed."""
    ws = Workspace(ctx.home, dry_run=True)
    remove_install(dataclasses.replace(ctx, ws=ws))
    return _removal_list(qid, ws.changes)


def _chosen(found: list[InstallTarget], answers: dict[str, Answer]) -> InstallTarget | None:
    if len(found) == 1:
        return found[0]
    return next((t for t in found if key(t) == answers.get("install")), None)


def _check(home: Path, chosen: InstallTarget) -> None:
    if not clone.path(home).is_dir():
        msg = (
            f"uninstall reads the skill names and instruction headings from the clone at {clone.path(home)}, "
            f"which is missing; restore it, then run uninstall again"
        )
        raise Refused(msg)
    if chosen.root is not None and chosen.root.is_dir() and (tracked := gitops.tracked_resolver(chosen.root)):
        msg = f"git tracks a resolver in .daily-dev ({', '.join(tracked)}); daily-dev never runs or changes one"
        raise Refused(msg)


def _notes(chosen: InstallTarget | None, servers: list[str], answers: dict[str, Answer]) -> list[str]:
    if chosen is None:
        return []
    notes = []
    kept = [".daily-dev entries in the gitignore files, since project .daily-dev folders may still exist"]
    if chosen.root is not None:
        kept.append(f"{chosen.root}/.daily-dev, which holds your plans and notes")
        kept.append("the lines for personal files in the exclude file")
        if chosen.edition.companion:
            kept.append("the agent-browser companion skill and skills-lock.json, if setup added them")
        notes.append(
            "The repository's MCP servers follow the team settings in .daily-dev.json and were left unchanged; "
            "the team removes a server by setting it to false and running update."
        )
    notes.append("Left in place on purpose: " + "; ".join(kept) + ".")
    if servers and chosen.root is None:
        cli = "claude" if "s" in chosen.edition.settings else "codex"
        notes.append(f"OAuth tokens stay until you run {cli} mcp logout <name> for: {', '.join(servers)}.")
    if answers.get(f"{chosen.edition.name}.removeShared") != "remove":
        notes.append("The shared settings stayed; uninstall again to be asked about them.")
    return notes


def uninstall_report(opts: Options, home: Path) -> Report:
    found = matching(opts, home)
    filtered = opts.edition not in (None, "all") or opts.scope is not None or opts.root is not None
    if not found and filtered and target.installs(home, partial=True):
        msg = "no recorded install matches the given --edition, --scope, and --root"
        raise UsageProblem(msg)
    folder = home / ".daily-dev"

    def build(answers: dict[str, Answer]) -> list[Question]:
        out: list[Question] = []
        if len(found) > 1:
            out.append(_pick(found))
        chosen = _chosen(found, answers)
        if found and chosen is None:
            return out
        if chosen is not None:
            _check(home, chosen)
            ws = Workspace(home, dry_run=True)
            out += questions.for_uninstall(Context(ws, chosen, clone.path(home), answers, _repo_mode(ws, home)))
        if folder.exists() and not _left_after(home, chosen):
            out.append(home_question(home))
            if not opts.self_ and chosen is not None:
                out.append(SELF)
        if not opts.dry_run and all(q.id in answers for q in out):
            confirm = _confirm(home, chosen, answers, opts)
            if confirm is not None:
                out.append(confirm)
        return out

    answers = opts.answers.resolve_all(build)
    chosen = _chosen(found, answers)
    ws = Workspace(home, dry_run=opts.dry_run)
    report = Report(changes=ws.changes, warnings=ws.warnings, dry_run=opts.dry_run)
    if answers.get("confirm") == "stop":
        report.data = {"notes": ["Stopped; nothing was removed."]}
        return report
    servers = mcp.recorded(Context(ws, chosen, clone.path(home), answers, "clone")) if chosen is not None else []
    _stage(ws, home, chosen, answers, opts)
    if not opts.dry_run:
        source_tree.prune(home)  # the source trees only the removed install read from; under the write lock
    ws.warnings.extend(w for w in opts.answers.warnings if w not in ws.warnings)
    # Every repository a removal touched, such as one whose own instructions file the additions also went to.
    parents = {Path(c.file).parent for c in ws.changes if Path(c.file).is_absolute()}
    roots = {top for folder in parents if folder.is_dir() and (top := gitops.toplevel(folder)) is not None}
    roots |= {chosen.root} if chosen is not None and chosen.root is not None else set()
    notes = _notes(chosen, servers, answers)
    if not found:
        notes.insert(0, "No Daily-Dev install is recorded.")
    report.data = {
        "target": chosen.to_json() if chosen is not None else None,
        "commit": commit_list(ws, roots),
    }
    if report.data["commit"]:
        notes.append("Commit these removals yourself: " + ", ".join(report.data["commit"]))
    report.data["notes"] = notes
    return report


def execute(opts: Options, home: Path | None = None) -> Report:
    home = home or Path.home()
    lock = nullcontext() if opts.dry_run or not (home / ".daily-dev").is_dir() else write_lock(home)
    with lock:
        try:
            return uninstall_report(opts, home)
        except (StepFailed, gitops.GitError, OSError, files.TrashUnavailable) as error:
            report = Report(exit=Exit.problems, dry_run=opts.dry_run)
            report.problem("step-failed", f"{error}; run uninstall again to resume")
            return report


def uninstall(
    edition: EditionOption = None,
    scope_: ScopeOption = None,
    root: Root = None,
    self_: Self = False,
    yes: Yes = False,
    answers: AnswersOption = None,
    confirm_user_answers: ConfirmUserAnswers = False,
    json: Json = False,
    dry_run: DryRun = False,
) -> None:
    """Uninstall one install of Daily-Dev, moving what it added to the trash; --self also removes the CLI."""

    def operation() -> Report:
        given = Answers(answers, yes=yes, confirm_user_answers=confirm_user_answers, json_output=json)
        opts = Options(str(edition) if edition else None, scope_, root, given, dry_run, self_)
        return execute(opts)

    run(operation, as_json=json, dry_run=dry_run)
