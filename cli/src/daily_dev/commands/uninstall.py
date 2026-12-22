"""``daily-dev uninstall``: remove one install of one edition, or with ``--all`` every recorded install, as both
editions' SETUP.md Uninstall sections do.

Only what Daily-Dev added goes, and it goes to the trash. The skills and instruction sections come from the
install's record, so the clone is needed only for a record without that list; a skill is compared with the source
tree of the recorded commit when one is here. Every question is answered and the full removal list confirmed
before anything changes; the steps then plan through the same workspace a dry run uses.
"""

import dataclasses
import os
from collections.abc import Callable, Sequence
from contextlib import nullcontext
from pathlib import Path

from daily_dev.core import files, gitops, records, source_tree, target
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
    installed,
    instructions,
    mcp,
    missing,
    presets,
    questions,
    record,
    self_install,
    shared_settings,
    skills,
)
from daily_dev.ops.base import Context, StepFailed, Workspace, commit_list
from daily_dev.options import All, ConfirmUserAnswers, DryRun, EditionOption, Json, Root, ScopeOption, Self, Yes
from daily_dev.options import Answers as AnswersOption
from daily_dev.update.plan import prefix as install_prefix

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
            if folder.is_relative_to(t.home / ".daily-dev"):
                stop = t.home / ".daily-dev"
            elif t.root is None and folder.is_relative_to(t.config_home):
                stop = t.config_home  # the harness's own folder stays, wherever it is; only its empty subfolders go
            else:
                stop = t.base
            hooks.prune(folder, stop)

    ctx.ws.act(prune)


def _record(ctx: Context) -> None:
    """Remove the install's record, keeping its claim on the shared settings that stay (``shared_settings.claim``)."""
    record.remove(ctx, keep=shared_settings.claim(ctx))


# One install's removals; the record goes last, so an interrupted uninstall still finds the install.
STEPS: tuple[Callable[[Context], None], ...] = (
    skills.remove,
    hooks.remove,
    presets.remove,
    mcp.remove,
    instructions.remove,
    _shared,
    gitignore.remove_exclude_lines,
    _record,
    _finish,
)
# What an earlier uninstall left to claim the shared settings it kept: those settings, then that claim.
CLAIM_STEPS: tuple[Callable[[Context], None], ...] = (_shared, _record, _finish)


def remove_install(ctx: Context) -> None:
    """Remove one install, applying each step before the next plans (a dry run only stages)."""
    for step in CLAIM_STEPS if record.claim_only(ctx) else STEPS:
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
    all_: bool = False


def key(t: InstallTarget) -> str:
    return f"{t.edition.name}:{t.scope}:{t.root or ''}"


def _same_root(recorded: Path, given: Path) -> bool:
    candidates = {os.path.realpath(given)}
    top = gitops.toplevel(given) if given.is_dir() else None
    if top is not None:
        candidates.add(os.path.realpath(top))
    return os.path.realpath(recorded) in candidates


def is_claim(t: InstallTarget) -> bool:
    """Whether ``t`` is the claim an earlier uninstall kept on shared settings, not an install."""
    try:
        return records.claim_only((files.read_json(t.record) or {}).get(t.edition.name))
    except ValueError:
        return False


def label(t: InstallTarget) -> str:
    """The install's name in messages; a claim says so, so it never reads as an install."""
    return f"{t.label} (shared settings kept)" if is_claim(t) else t.label


def matching(opts: Options, home: Path) -> list[InstallTarget]:
    """The recorded installs the options name, interrupted ones included.

    The claims earlier uninstalls kept on shared settings count only when no install matches, or with ``--all``.
    """
    scope = Scope.repository if opts.root is not None and opts.scope is None else opts.scope
    out = []
    for t in target.installs(home, partial=True, claims=True):
        if opts.edition not in (None, "all") and t.edition.name != opts.edition:
            continue
        if scope is not None and t.scope is not scope:
            continue
        if opts.root is not None and (t.root is None or not _same_root(t.root, opts.root)):
            continue
        out.append(t)
    real = [t for t in out if not is_claim(t)]
    return out if opts.all_ or not real else real


def _only_claims(raw: dict) -> bool:
    """Whether a record holds nothing but claims on shared settings."""
    return bool(raw) and all(name in EDITIONS and records.claim_only(obj) for name, obj in raw.items())


def _claims(ws: Workspace, home: Path) -> list[Path]:
    """The records that hold a claim on shared settings an uninstall kept."""
    folder = home / ".daily-dev"
    paths = [
        folder / "config.json",
        *(sorted((folder / "projects").glob("*.json")) if (folder / "projects").is_dir() else []),
    ]
    out = []
    for path in paths:
        try:
            raw = ws.read_json(path) or {}
        except ValueError:
            continue
        if any(records.claim_only(raw.get(name)) for name in EDITIONS):
            out.append(path)
    return out


def others_remain(ws: Workspace, home: Path) -> bool:
    """Whether any install is still recorded: an edition object in config.json, or any file in projects/.

    A claim on shared settings an uninstall kept is no install, so it never keeps the home.
    """
    shared = ws.read_json(home / ".daily-dev" / "config.json") or {}
    if any(isinstance(obj := shared.get(name), dict) and not records.claim_only(obj) for name in EDITIONS):
        return True
    projects = home / ".daily-dev" / "projects"
    return projects.is_dir() and any(ws.exists(p) and not _claim_file(ws, p) for p in projects.iterdir())


def _claim_file(ws: Workspace, path: Path) -> bool:
    try:
        return path.suffix == ".json" and _only_claims(ws.read_json(path) or {})
    except ValueError:
        return False


def _left_after(
    home: Path, chosen: list[InstallTarget], answers: dict[str, Answer], opts: Options
) -> tuple[bool, list[Path]]:
    """Whether an install would remain once ``chosen`` are removed, from the records on disk, and the records
    that would still hold a claim on shared settings."""
    ws = Workspace(home, dry_run=True)
    for t in chosen:
        raw = ws.read_json(t.record) or {}
        claim = shared_settings.claim(_plain(ws, t, answers, _prefix(t, opts)))
        raw.pop(t.edition.name, None)
        if claim is not None:
            raw[t.edition.name] = claim
        if raw or t.scope is Scope.user:
            ws.write_json(t.record, raw, root=None)
        else:
            ws.remove(t.record)
    return others_remain(ws, home), _claims(ws, home)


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


def _claimed_in(claims: Sequence[Path]) -> str:
    return ", ".join(str(p) for p in claims)


def home_question(home: Path, claims: Sequence[Path] = ()) -> Question:
    text = (
        f"No Daily-Dev install remains. Move {home / '.daily-dev'} to the trash as well? "
        f"It holds: {_home_listing(home)}."
    )
    if claims:
        text += (
            f" The shared settings an uninstall kept are claimed in {_claimed_in(claims)}: moving the folder drops "
            "that claim, so no later run can remove those settings."
        )
    opts = (O("keep", "Keep it"), O("remove", "Move it to the trash"))
    return Question("removeHome", text, opts, user_only=True, yes="keep")


def self_question(claims: Sequence[Path] = ()) -> Question:
    text = "Uninstall the daily-dev command itself too? This runs uv tool uninstall daily-dev."
    if claims:
        text += f" The shared settings an uninstall kept stay claimed in {_claimed_in(claims)} until a reinstalled daily-dev uninstalls them."
    return Question("removeSelf", text, (O("keep", "Keep it"), O("remove", "Uninstall it")), user_only=True, yes="keep")


def _pick(found: list[InstallTarget]) -> Question:
    opts = tuple(O(key(t), label(t)) for t in found)
    return Question("install", "Which install should be removed?", opts, user_only=True)


def _repo_mode(ws: Workspace, home: Path) -> str:
    mode = (ws.read_json(home / ".daily-dev" / "config.json") or {}).get("repoMode")
    return mode if isinstance(mode, str) else "clone"


def at_ref(ctx: Context) -> Context:
    """The install comparing its parts with the source tree of its recorded ``ref``, when one is here.

    That tree comes from the clone when it has the commit, else from the tree an install extracted before. A
    link-mode install, and one without either, keep the clone's working tree, which may be missing too. The record
    is checked first, so a record uninstall refuses never extracts a tree; a tree folder that is a link refuses.
    """
    ctx.target.check_config_home()
    installed.check(ctx)
    if missing.linked(ctx):
        return ctx
    ref = missing.recorded_ref(ctx)
    if ref is None or not records.COMMIT.fullmatch(ref):
        return ctx
    tree = source_tree.folder(ctx.home) / ref
    if tree.is_symlink():
        msg = f"{tree} is a symbolic link, so daily-dev does not use it as a source tree"
        raise Refused(msg)
    if ctx.clone.is_dir() and gitops.has_commit(ctx.clone, ref):
        tree = source_tree.extract(ctx.clone, ref, ctx.home)
    elif not tree.is_dir():
        return ctx
    return dataclasses.replace(ctx, source_root=tree, ref=ref)


def _plain(ws: Workspace, t: InstallTarget, answers: dict[str, Answer], qid_prefix: str | None) -> Context:
    t.check_config_home()  # its files are in the config home it recorded, which the harness no longer reads
    return Context(ws, t, clone.path(t.home), answers, _repo_mode(ws, t.home), qid_prefix)


def context(ws: Workspace, t: InstallTarget, answers: dict[str, Answer], qid_prefix: str | None = None) -> Context:
    """The context that removes install ``t``."""
    return at_ref(_plain(ws, t, answers, qid_prefix))


def _prefix(t: InstallTarget, opts: Options) -> str | None:
    """The question prefix: the edition for one install, and with --all each install's own, as update names it."""
    return install_prefix(t) if opts.all_ else None


def _stage(ws: Workspace, home: Path, chosen: list[InstallTarget], answers: dict[str, Answer], opts: Options) -> None:
    """Stage the whole uninstall in ``ws``: each install, then the Daily-Dev home, then the CLI."""
    for t in chosen:
        remove_install(context(ws, t, answers, _prefix(t, opts)))
    folder = home / ".daily-dev"
    if answers.get("removeHome") == "remove" and folder.exists() and not others_remain(ws, home):
        ws.remove(folder)
        ws.change(folder, "", Action.removed)
        ws.apply()
    if opts.self_ or answers.get("removeSelf") == "remove":
        before = len(ws.changes)
        self_install.remove(ws)
        ws.apply()
        claims = [] if ws.removed(folder) else _claims(ws, home)
        if claims and len(ws.changes) > before:
            ws.warnings.append(
                f"the shared settings an uninstall kept stay claimed in {_claimed_in(claims)} until a reinstalled "
                "daily-dev uninstalls them"
            )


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


def _confirm(home: Path, chosen: list[InstallTarget], answers: dict[str, Answer], opts: Options) -> Question | None:
    ws = Workspace(home, dry_run=True)
    empty = all(is_claim(t) and not shared_settings.claimable(_plain(ws, t, answers, None)) for t in chosen)
    _stage(ws, home, chosen, answers, opts)
    records_only = {str(t.record) for t in chosen}
    if chosen and empty and all(c.file in records_only for c in ws.changes):
        return None  # a claim whose settings no longer hold Daily-Dev's value just goes, unasked
    return _removal_list("confirm", ws.changes)


def confirm_question(qid: str, ctx: Context) -> Question | None:
    """The removal list of one install, planned on a scratch workspace, to confirm before it is removed."""
    ws = Workspace(ctx.home, dry_run=True)
    remove_install(dataclasses.replace(ctx, ws=ws))
    return _removal_list(qid, ws.changes)


def _chosen(found: list[InstallTarget], answers: dict[str, Answer], opts: Options) -> list[InstallTarget]:
    if opts.all_ or len(found) == 1:
        return found
    return [t for t in found if key(t) == answers.get("install")][:1]


def _check(ctx: Context) -> None:
    """Refuse before anything changes: a record that does not validate, or one without the list of what the
    install put in place while the clone that list comes from is missing. It runs before any source tree is
    extracted."""
    installed.check(ctx)
    chosen = ctx.target
    if installed.recorded(ctx) is None and not ctx.clone.is_dir() and not record.claim_only(ctx):
        msg = (
            f"the {chosen.label} install records no list of what it installed, so uninstall reads the skill names "
            f"and instruction headings from the clone at {ctx.clone}, which is missing; restore the clone, then "
            "run uninstall again"
        )
        raise Refused(msg)
    if chosen.root is not None and chosen.root.is_dir() and (tracked := gitops.tracked_resolver(chosen.root)):
        msg = f"git tracks a resolver in .daily-dev ({', '.join(tracked)}); daily-dev never runs or changes one"
        raise Refused(msg)


def _notes(chosen: InstallTarget, servers: list[str], claimed: bool, *, claim_run: bool = False) -> list[str]:
    """The notes about one install's removal; a run on a claim touched only the shared settings, so only they."""
    shared = ["The shared settings stayed; uninstall again to be asked about them."] if claimed else []
    if claim_run:
        return shared
    notes = []
    kept = ["each repository's .daily-dev/.gitignore, since project .daily-dev folders may still exist"]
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
    return notes + shared


def uninstall_report(opts: Options, home: Path) -> Report:
    filtered = opts.edition not in (None, "all") or opts.scope is not None or opts.root is not None
    if opts.all_ and filtered:
        msg = "--all removes every recorded install; leave out --edition, --scope, and --root"
        raise UsageProblem(msg)
    found = matching(opts, home)
    if not found and filtered and target.installs(home, partial=True, claims=True):
        msg = "no recorded install matches the given --edition, --scope, and --root"
        raise UsageProblem(msg)
    folder = home / ".daily-dev"

    def build(answers: dict[str, Answer]) -> list[Question]:
        out: list[Question] = []
        if not opts.all_ and len(found) > 1:
            out.append(_pick(found))
        chosen = _chosen(found, answers, opts)
        if found and not chosen:
            return out
        ws = Workspace(home, dry_run=True)
        plain = [_plain(ws, t, answers, _prefix(t, opts)) for t in chosen]
        for ctx in plain:  # every refusal first, so a refused run extracts no source tree for any install
            _check(ctx)
        for ctx in plain:
            out += questions.for_uninstall(at_ref(ctx))
        if opts.all_ and not opts.dry_run:
            # One confirmation of every install's removals; the home and CLI questions come after it.
            if not all(q.id in answers for q in out):
                return out
            confirm = _confirm(home, chosen, answers, opts)
            if confirm is not None:
                out.append(confirm)
                if answers.get("confirm") != "remove":
                    return out
        # Once the shared-settings questions are answered, so the texts know which settings stay claimed.
        ready = folder.exists() and all(q.id in answers for q in out if q.id.endswith(".removeShared"))
        left, claims = _left_after(home, chosen, answers, opts) if ready else (True, [])
        if ready and not left:
            out.append(home_question(home, claims))
            if not opts.self_ and chosen:
                out.append(self_question(claims))
        if not opts.all_ and not opts.dry_run and all(q.id in answers for q in out):
            confirm = _confirm(home, chosen, answers, opts)
            if confirm is not None:
                out.append(confirm)
        return out

    answers = opts.answers.resolve_all(build)
    chosen = _chosen(found, answers, opts)
    ws = Workspace(home, dry_run=opts.dry_run)
    report = Report(changes=ws.changes, warnings=ws.warnings, dry_run=opts.dry_run)
    if answers.get("confirm") == "stop":
        report.data = {"notes": ["Stopped; nothing was removed."]}
        return report
    servers = {key(t): mcp.recorded(context(ws, t, answers)) for t in chosen}
    was_claim = {key(t): is_claim(t) for t in chosen}
    _stage(ws, home, chosen, answers, opts)
    if not opts.dry_run:
        source_tree.prune(home)  # the source trees only the removed installs read from; under the write lock
    ws.warnings.extend(w for w in opts.answers.warnings if w not in ws.warnings)
    # Every repository a removal touched, such as one whose own instructions file the additions also went to.
    parents = {Path(c.file).parent for c in ws.changes if Path(c.file).is_absolute()}
    roots = {top for folder in parents if folder.is_dir() and (top := gitops.toplevel(folder)) is not None}
    roots |= {t.root for t in chosen if t.root is not None}
    notes = []
    home_gone = ws.removed(folder)
    for t in chosen:
        claimed = not home_gone and records.claim_only((ws.read_json(t.record) or {}).get(t.edition.name))
        found_notes = _notes(t, servers[key(t)], claimed, claim_run=was_claim[key(t)])
        notes += (
            [f"{label(t) if was_claim[key(t)] else t.label}: {n}" for n in found_notes]
            if len(chosen) > 1
            else found_notes
        )
    old = gitignore.global_lines(home)
    if old and found:
        notes.append(
            f"{gitignore.global_file(home)} still ignores .daily-dev/, a line an older setup added; daily-dev doctor "
            "offers to remove it, and uninstall leaves it alone."
        )
    if not found:
        notes.insert(0, "No Daily-Dev install is recorded.")
    report.data = {
        "target": chosen[0].to_json() if len(chosen) == 1 else None,
        "targets": [t.to_json() for t in chosen],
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
    all_: All = False,
    self_: Self = False,
    yes: Yes = False,
    answers: AnswersOption = None,
    confirm_user_answers: ConfirmUserAnswers = False,
    json: Json = False,
    dry_run: DryRun = False,
) -> None:
    """Uninstall one install of Daily-Dev, or every one with --all, moving what it added to the trash; --self also
    removes the CLI."""

    def operation() -> Report:
        given = Answers(answers, yes=yes, confirm_user_answers=confirm_user_answers, json_output=json)
        opts = Options(str(edition) if edition else None, scope_, root, given, dry_run, self_, all_)
        return execute(opts)

    run(operation, as_json=json, dry_run=dry_run)
