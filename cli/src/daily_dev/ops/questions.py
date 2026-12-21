"""The install questions, with the same options and recommended answers as SETUP.md.

Questions of one edition are named ``<edition>.<id>``; the shared ones have no prefix. A question whose earlier
answer the install record holds offers that answer for ``--yes``, so a repeated ``install --yes`` keeps every
choice. Follow-up questions appear once the answer they depend on is known.
"""

import dataclasses
import shutil
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

from daily_dev.core import tomlfile
from daily_dev.core.answers import Answer, Option, Question
from daily_dev.core.editions import EDITIONS
from daily_dev.core.target import InstallTarget, shown
from daily_dev.ops import clone, codex_settings, instructions, mcp, record, shared_settings, skills
from daily_dev.ops.base import Context

O = Option


def edition_choice() -> Question:
    found = [name for name in EDITIONS if shutil.which(name)]
    order = (
        ["all", "claude", "codex"]
        if len(found) != 1
        else [found[0], *(n for n in ("claude", "codex", "all") if n != found[0])]
    )
    labels = {"claude": "Claude Code", "codex": "Codex", "all": "Both editions"}
    return Question("edition", "Which edition of Daily-Dev should be installed?", tuple(O(v, labels[v]) for v in order))


SCOPE = Question(
    "scope",
    "Where should Daily-Dev's skills load?",
    (
        O("user", "User", "In every repository; this machine's user-level folders"),
        O("repository", "Repository", "In one git repository only, with its skills, settings, and hooks inside it"),
    ),
)
REPO_MODE = Question(
    "repoMode",
    "What is your relationship to Daily-Dev?",
    (
        O("clone", "Consume only (clone)", "Read-only; pull updates"),
        O("fork", "Contribute (fork)", "Submit improvements back through pull requests from your fork"),
        O("source", "Maintain (source)", "Push directly to the upstream repository"),
    ),
)
GITHUB_USER = Question(
    "githubUser", "Which GitHub user owns your fork of AndreHahm/daily-dev?", (), pattern=clone.GITHUB_USER
)


def bootstrap(
    edition_given: bool, scope_given: bool, mode: str | None, clone_exists: bool
) -> Callable[[dict[str, Answer]], list[Question]]:
    """The questions before anything is written. ``mode`` is the repo mode already known, from the clone or the
    record, so it is asked only before Daily-Dev is on the machine; the fork's GitHub user only for a new clone."""

    def build(answers: dict[str, Answer]) -> list[Question]:
        out = [] if edition_given else [edition_choice()]
        if not scope_given:
            out.append(SCOPE)
        if mode is None:
            out.append(REPO_MODE)
        if not clone_exists and (mode or answers.get("repoMode")) == "fork":
            out.append(GITHUB_USER)
        return out

    return build


def _recorded(ctx: Context) -> dict[str, Any]:
    obj = (ctx.ws.read_json(ctx.target.record) or {}).get(ctx.edition.name)
    return obj if isinstance(obj, dict) else {}


def _q(ctx: Context, qid: str, text: str, options: tuple[Option, ...], **kw: Any) -> Question:
    return Question(f"{ctx.prefix}.{qid}", text, options, **kw)


def _was(value: object, options: tuple[Option, ...]) -> Answer | None:
    """The recorded answer, when it is one of the options."""
    return value if isinstance(value, str) and value in {o.value for o in options} else None


def _feature(rec: dict[str, Any], key: str, on: str, off: str = "skip") -> str | None:
    obj = rec.get(key)
    if not isinstance(obj, dict) or "enabled" not in obj:
        return None
    return on if obj["enabled"] else off


def for_edition(ctx: Context, *, reconfigure: bool = False) -> list[Question]:
    """The edition's questions, each offering its recorded answer for ``--yes``; ``reconfigure`` asks the skill
    exclusions again too, which are otherwise never asked once recorded."""
    ed, rec, out = ctx.edition, _recorded(ctx), []
    a = ctx.answer
    if ctx.repository:
        opts = (
            O("keep", "Keep them out of git", "Each checkout installs its own; teammates run setup too"),
            O("commit", "Commit them with the repository", "Daily-Dev is MIT-licensed; teammates get it on pull"),
        )
        tracked = rec.get("skillsTracked")
        out.append(
            _q(
                ctx,
                "skillsTracked",
                "Commit the installed skills and hook scripts?",
                opts,
                yes=None if tracked is None else ("commit" if tracked else "keep"),
            )
        )
    names = clone.skill_names(ctx.source_base, ed.source)
    recorded_excluded = rec.get("excludeSkills")
    if reconfigure or not isinstance(recorded_excluded, list):
        suggest = ["dd-consult-oracle"] if sys.platform != "darwin" and "dd-consult-oracle" in names else []
        if reconfigure:  # what is excluded now: the record's list, or nothing for a record from before it
            suggest = [n for n in recorded_excluded if n in names] if isinstance(recorded_excluded, list) else []
        out.append(
            _q(
                ctx,
                "excludeSkills",
                "Which skills should be left out? Skills depend on each other.",
                tuple(O(n, n) for n in names),
                multiple=True,
                yes=suggest,
            )
        )
    if ctx.repo_mode in ("fork", "source") and (not ctx.repository or a("skillsTracked") == "keep"):
        opts = (
            O("copy", "Copy", "Install copies, as an update keeps them"),
            O("link", "Link", "Link to the clone, so edits there take effect in the next session"),
        )
        out.append(
            _q(
                ctx,
                "skillMode",
                "Copy the skills or link them to the clone?",
                opts,
                yes="link" if rec.get("linkSkills") is True else None,
            )
        )
        if a("skillMode") == "link" and (changed := skills.customized(ctx)):
            opts = (O("keep", "Keep them as copies"), O("trash", "Move them to the trash and link"))
            out.append(_q(ctx, "customized", f"These copied skills differ from the clone: {', '.join(changed)}.", opts))
    if "sl" in ed.settings:
        out.append(auto_mode(ctx))
    if "toml" in ed.settings:
        opts = (O("enable", "Enable it"), O("skip", "Skip"))
        out.append(_q(ctx, "userInput", "Enable structured user input (request_user_input) in Default mode?", opts))
        opts = (O("raise", "Raise it to 16"), O("skip", "Skip"))
        out.append(
            _q(ctx, "maxThreads", "Raise the concurrent subagent limit (agents.max_threads) from 6 to 16?", opts)
        )
        if ctx.repository:
            opts = (
                O("prompt", "Use Codex's trust prompt", "Accept it in the next Codex session in the repository"),
                O(
                    "add",
                    "Add the entry now",
                    f'Writes trust_level = "trusted" to {shown(ctx.target.user_settings("toml"), ctx.home)}',
                ),
            )
            out.append(_q(ctx, "trust", "How should Codex trust this project?", opts, user_only=True, yes="prompt"))
    if ctx.repository:
        opts = tuple(O(v, label) for v, label in ed.instruction_choices)
        out.append(
            _q(
                ctx,
                "instructions",
                "Where should the instruction additions go?",
                opts,
                yes=_was(rec.get("instructions"), opts),
            )
        )
    elif ed.user_instruction_targets:
        opts = (
            O("user", "User-global", f"{shown(ctx.target.instructions, ctx.home)}, for every project"),
            O("project", "Project-local", "The current repository's AGENTS.md"),
            O("both", "Both"),
        )
        out.append(_q(ctx, "instructionsTarget", "Where should the instruction additions go?", opts))
    if not ctx.repository or a("instructions") is not None:
        out += replace_sections(_with_instructions(ctx))
    out += secret_protection(ctx)
    out.append(task_continuation(ctx))
    out.append(python_shims(ctx))
    if ed.presets is not None:
        out.append(permission_presets(ctx))
    if ed.companion:
        opts = (O("install", "Install agent-browser", "Browser automation for web app smoke tests"), O("skip", "Skip"))
        out.append(_q(ctx, "agentBrowser", "Install the agent-browser companion skill?", opts))
    return out


def replace_sections(ctx: Context, source: Path | None = None, *, keep_on_yes: bool = False) -> list[Question]:
    """One question per instruction section whose text differs from Daily-Dev's (from ``source``, if given).

    ``keep_on_yes`` makes ``--yes`` keep the user's text, as an update does for a section they edited.
    """
    out = []
    for path, section, diff in instructions.differing(ctx, source):
        opts = (O("replace", "Replace it with Daily-Dev's"), O("keep", "Keep yours"))
        text = f'The section "{section.title}" in {path} differs from Daily-Dev\'s:\n{diff}'
        qid = f"replaceSection.{instructions.slug(section.title)}"
        out.append(_q(ctx, qid, text, opts, yes="keep" if keep_on_yes else None))
    return out


def auto_mode(ctx: Context) -> Question:
    opts = (
        O("add", "No, add skill permissions", "Claude Code asks before each skill's first use otherwise"),
        O("auto", "Yes, auto mode"),
    )
    return _q(
        ctx, "autoMode", "Do you run Claude Code in auto mode?", opts, yes=_was(_recorded(ctx).get("autoMode"), opts)
    )


def secret_protection(ctx: Context) -> list[Question]:
    """The secret protection question, with the tripwire follow-up where the edition has deny-rule presets."""
    rec, out = _recorded(ctx), []
    if ctx.edition.presets is None:
        opts = (O("enable", "Enable"), O("skip", "Skip"))
        was = _feature(rec, "secretProtection", "enable")
        return [_q(ctx, "secretProtection", "Enable the secret protection hooks?", opts, yes=was)]
    opts = (O("hooks-baseline", "Hooks and baseline rules"), O("hooks", "Hooks only"), O("skip", "Skip"))
    found = rec.get("secretProtection")
    sp: dict = found if isinstance(found, dict) else {}
    was = (
        None
        if "enabled" not in sp
        else "skip"
        if not sp["enabled"]
        else ("hooks-baseline" if "dd-security-baseline" in sp.get("presets", []) else "hooks")
    )
    out.append(_q(ctx, "secretProtection", "Enable secret protection?", opts, yes=was))
    if ctx.answer("secretProtection") == "hooks-baseline":
        opts = (O("no", "No"), O("yes", "Yes", "Deny rules for production names and ssh; expect false positives"))
        out.append(
            _q(
                ctx,
                "tripwires",
                "Add the opinionated tripwire rules too?",
                opts,
                yes=("yes" if "dd-security-tripwires" in sp.get("presets", []) else "no") if sp else None,
            )
        )
    return out


def task_continuation(ctx: Context) -> Question:
    opts = (O("enable", "Enable"), O("skip", "Skip"))
    was = _feature(_recorded(ctx), "taskContinuation", "enable")
    return _q(ctx, "taskContinuation", "Enable the task continuation hooks?", opts, yes=was)


def python_shims(ctx: Context) -> Question:
    opts = (
        O("skip", "Skip"),
        O("enable", "Enable", "In uv projects, refuse pip, pipx, and bare python script runs, naming the uv command"),
    )
    was = _feature(_recorded(ctx), "pythonShims", "enable")
    return _q(ctx, "pythonShims", "Enable the Python shims for uv projects?", opts, yes=was)


def permission_presets(ctx: Context) -> Question:
    opts = (O("readonly", "Read-only only"), O("readonly-dev", "Read-only and dev tools"), O("skip", "Skip"))
    found = _recorded(ctx).get("permissionPresets")
    pp = found if isinstance(found, dict) else None
    was = (
        None
        if pp is None
        else "readonly-dev"
        if "dd-dev-tools" in pp.get("presets", [])
        else "readonly"
        if pp.get("presets")
        else "skip"
    )
    return _q(ctx, "permissionPresets", "Enable permission presets?", opts, yes=was)


def _with_instructions(ctx: Context) -> Context:
    name = ctx.answer("instructions")
    if not isinstance(name, str):
        return ctx
    target: InstallTarget = dataclasses.replace(ctx.target, instructions_name=name)
    return dataclasses.replace(ctx, target=target)


def shared(
    self_install_needed: bool, clone_path: Path, repository: bool, *, choices: bool = True
) -> Callable[[dict[str, Answer]], list[Question]]:
    """The questions every edition of the run shares; the MCP settings layer is one for both editions.

    ``clone_path`` is the source the MCP servers come from. Without ``choices`` (a run that only adds what is
    missing to installs that exist), the MCP and oracle choices are not asked again.
    """

    def build(answers: dict[str, Answer]) -> list[Question]:
        out = []
        opts = (O("keep", "Keep the current MCP settings"), O("choose", "Choose the servers"))
        if choices:
            out.append(Question("mcp", "Change which optional MCP servers are enabled?", opts))
        if answers.get("mcp") == "choose":
            team = " This writes the team settings in .daily-dev.json." if repository else ""
            names = tuple(O(n, n) for n in mcp.servers(clone_path))
            text = f"Which MCP servers should be enabled?{team}"
            out.append(Question("mcpServers", text, names, multiple=True, user_only=repository))
        if self_install_needed:
            out.append(
                Question(
                    "selfInstall",
                    "Reinstall daily-dev itself from the commit the installs are at, so the CLI matches them? This runs uv.",
                    (O("install", "Reinstall it"), O("skip", "Skip")),
                    user_only=True,
                    yes="skip",
                )
            )
        if sys.platform == "darwin" and choices:
            out.append(
                Question(
                    "oracle",
                    "Set up the oracle (/dd-consult-oracle consults ChatGPT when stuck)?",
                    (O("skip", "Skip"), O("setup", "Set it up")),
                )
            )
            if answers.get("oracle") == "setup":
                out.append(
                    Question(
                        "oracleProfile",
                        "Which Chrome profile holds your ChatGPT session?",
                        (),
                        pattern=r"[A-Za-z0-9 ._-]{1,64}",
                        default="Default",
                    )
                )
        return out

    return build


def _remove_shared(ctx: Context) -> Question:
    t = ctx.target
    if "sl" in ctx.edition.settings:
        text = (
            f"Remove the shared settings too: the task-tools setting in {t.settings('s')}, which other tools may "
            f"rely on, and the skill permissions and status line in {t.settings('sl')}?"
        )
    else:
        text = (
            f"Remove the Codex settings in {t.settings('toml')} too (tools.update_plan.enabled, "
            "features.default_mode_request_user_input, agents.max_threads)? Other workflows may rely on them."
        )
    return _q(ctx, "removeShared", text, (O("keep", "Keep them"), O("remove", "Remove them")))


def for_uninstall(ctx: Context) -> list[Question]:
    """The questions before one install is removed; each recommends keeping what may be the user's.

    What an earlier uninstall left to claim the shared settings it kept is asked about only those settings, and
    not at all once none of them holds Daily-Dev's value any more: that claim just goes.
    """
    if record.claim_only(ctx):
        return [_remove_shared(ctx)] if shared_settings.claimable(ctx) else []
    ed, out = ctx.edition, []
    changed = skills.edited(ctx, skills.removal_names(ctx))
    loose = skills.uncompared(ctx, changed)
    opts = (O("keep", "Keep it"), O("trash", "Move it to the trash too"))
    for name in changed:
        if name not in loose:
            text = f"{ctx.target.skills / name} differs from Daily-Dev's {name}, so you may have customized it."
            out.append(_q(ctx, f"removeCustomized.{name}", text, opts))
    if loose:
        text = (
            f"{len(loose)} skill{'s' if len(loose) != 1 else ''} in {ctx.target.skills} cannot be compared with "
            "Daily-Dev's, since neither the clone nor a source tree of the install's commit holds them, so any may "
            f"hold your changes: {', '.join(loose)}."
        )
        group = (O("keep", "Keep them all"), O("trash", "Move them all to the trash"), O("each", "Ask about each"))
        out.append(_q(ctx, skills.UNCOMPARED, text, group))
        if ctx.answer(skills.UNCOMPARED) == "each":
            for name in loose:
                text = f"{ctx.target.skills / name} cannot be compared with Daily-Dev's {name}; keep it?"
                out.append(_q(ctx, f"removeCustomized.{name}", text, opts))
    found = instructions.removable(ctx)
    if found:
        listing = "\n".join(
            f"  {path}: " + ", ".join(f"{s.title} (edited)" if s.title in edited else s.title for s in sections)
            for path, _, sections, edited in found
        )
        opts = (O("remove", "Remove them"), O("keep", "Keep them"))
        edited = any(e for *_, e in found)  # --yes keeps text the user wrote
        text = f"Remove Daily-Dev's instruction sections? A copy of each file goes to the trash.\n{listing}"
        out.append(_q(ctx, "removeSections", text, opts, yes="keep" if edited else None))
    out.append(_remove_shared(ctx))
    if ctx.repository and "toml" in ed.settings:
        user_toml = ctx.target.user_settings("toml")
        if user_toml.is_file() and tomlfile.get(tomlfile.load(user_toml), codex_settings.trust_entry(ctx)):
            opts = (O("keep", "Keep it"), O("remove", "Remove it"))
            text = f"Remove the project's trust_level from {user_toml}? You may want it for other reasons."
            out.append(_q(ctx, "removeTrust", text, opts))
    return out
