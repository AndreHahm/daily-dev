"""``install --reconfigure``: every recorded choice asked again, then each change applied or undone.

The recorded answer is each question's default, so ``--yes`` changes nothing. Turning a choice on is the add-only
run's job; turning one off removes only what Daily-Dev recorded as its own, never the user's. A change that cannot
be undone that way is refused, before anything is written, with what to do instead.
"""

import dataclasses
import os
from pathlib import Path

from daily_dev.core import files, gitops, tomlfile
from daily_dev.core.answers import Answer, Question
from daily_dev.core.result import Action, Refused
from daily_dev.core.target import shown
from daily_dev.core.values import same
from daily_dev.ops import (
    claude_settings,
    codex_settings,
    gitignore,
    hooks,
    installed,
    instructions,
    presets,
    record,
    skills,
)
from daily_dev.ops.base import Context

CODEX_OPTIONAL = {"userInput": ("features", "default_mode_request_user_input"), "maxThreads": ("agents", "max_threads")}
TARGETS = {instructions.RECORDED: "both", instructions.RECORDED_ONLY: "project"}


def default(question: Question, value: Answer | None) -> Question:
    """``question`` with the recorded answer as its default: first among the options (for a multi-choice question,
    the recorded values, which its JSON marks recommended), and what ``--yes`` gives."""
    if isinstance(value, str):
        value = TARGETS.get(value, value)
    if question.multiple:
        if isinstance(value, list):
            return dataclasses.replace(question, yes=[v for v in value if v in {o.value for o in question.options}])
        return question
    match = [o for o in question.options if o.value == value]
    if not match:
        return question
    options = (match[0], *(o for o in question.options if o.value != value))
    return dataclasses.replace(question, options=options, yes=value)


def _was(ctx: Context, before: dict[str, Answer], qid: str) -> Answer | None:
    return before.get(f"{ctx.prefix}.{qid}")


def check(ctx: Context, before: dict[str, Answer]) -> None:
    """Refuse, before any write, a change install cannot undo by removing only what it recorded."""
    root = ctx.target.root
    if _was(ctx, before, "trust") == "add" and ctx.answer("trust") == "prompt":
        msg = (
            f"install records no trust entry of its own for {root}, so it does not remove it; remove "
            f'projects."{root}".trust_level from {shown(ctx.target.user_settings("toml"), ctx.home)} yourself, then run '
            "install --reconfigure again"
        )
        raise Refused(msg)
    if root is not None and _was(ctx, before, "skillsTracked") == "commit" and ctx.answer("skillsTracked") == "keep":
        folders = [os.path.relpath(ctx.target.skills, root), os.path.relpath(ctx.target.hooks, root)]
        tracked = gitops.ls_files(root, *folders)
        if tracked:
            msg = (
                f"git tracks the installed skills and hooks in {root}, so keeping them out of git needs "
                f"git -C {root} rm -r --cached -- {' '.join(folders)} first (the files stay); commit that, then run "
                "install --reconfigure again"
            )
            raise Refused(msg)


def undo(ctx: Context, before: dict[str, Answer], old_source: Path | None) -> None:
    """Remove what the new answers turned off. ``old_source`` is the source tree the install was read from."""
    was = dataclasses.replace(ctx, answers={**ctx.answers, **before})
    for feature in hooks.FEATURES:
        if feature in ctx.edition.features() and hooks.enabled(was, feature) and not hooks.enabled(ctx, feature):
            hooks.remove_feature(ctx, feature)
    secret, permission = presets.chosen(ctx)
    for name in presets.recorded(ctx):
        if name not in (*secret, *permission):
            presets.remove_preset(ctx, name)
    _skills(ctx, before, old_source)
    _codex_optional(ctx, before)
    if ctx.repository and _was(ctx, before, "skillsTracked") == "keep" and ctx.answer("skillsTracked") == "commit":
        gitignore.remove_exclude_lines(ctx)
    _instructions(ctx, before)


def _skills(ctx: Context, before: dict[str, Answer], old_source: Path | None) -> None:
    old = _was(ctx, before, "excludeSkills")
    new = ctx.answer("excludeSkills")
    dropped = []
    if isinstance(new, list):
        dropped = [n for n in new if n not in (old if isinstance(old, list) else []) and _ours(ctx, n)]
        if dropped:
            skills.remove(ctx, only=sorted(dropped))
    was_link, link = _was(ctx, before, "skillMode") == "link", ctx.answer("skillMode") == "link"
    if not was_link and link and old_source is not None:
        for name in skills.names(ctx):
            dest = ctx.target.skills / name
            if dest.is_dir() and not dest.is_symlink() and name not in dropped:
                if files._same_tree(old_source / ctx.edition.source / "skills" / name, dest):
                    ctx.ws.remove(dest, root=ctx.root_for(dest))
                    ctx.ws.change(dest, "", Action.removed)
                else:
                    ctx.ws.warnings.append(f"kept your customized copy, which stays a folder: {dest}")
    if was_link and not link:
        clone_skills = os.path.realpath(ctx.clone / ctx.edition.source / "skills")
        for path in sorted(ctx.target.skills.iterdir()) if ctx.target.skills.is_dir() else []:
            if path.is_symlink() and Path(os.path.realpath(path)).is_relative_to(clone_skills):
                ctx.ws.remove(path, root=ctx.root_for(path))
                ctx.ws.change(path, "", Action.removed)
    rules = list(dropped)
    if "sl" in ctx.edition.settings and _was(ctx, before, "autoMode") != "auto" and ctx.answer("autoMode") == "auto":
        rules = [p.name for p in ctx.source("skills").iterdir()] if ctx.source("skills").is_dir() else []
    if "sl" in ctx.edition.settings and rules:
        claude_settings.remove_rules(ctx, rules)


def _ours(ctx: Context, name: str) -> bool:
    """Whether the skill's entry is one install put in place: a copy, or a link into the clone."""
    dest = ctx.target.skills / name
    if dest.is_symlink():
        return Path(os.path.realpath(dest)).is_relative_to(os.path.realpath(ctx.clone / ctx.edition.source / "skills"))
    return dest.is_dir() and record.owned(dataclasses.replace(ctx, add_only=False), name)


def _codex_optional(ctx: Context, before: dict[str, Answer]) -> None:
    """The optional Codex settings turned off: removed only while recorded as added and still Daily-Dev's value."""
    if "toml" not in ctx.edition.settings:
        return
    off = [
        k for q, k in CODEX_OPTIONAL.items() if _was(ctx, before, q) not in (None, "skip") and ctx.answer(q) == "skip"
    ]
    added = ctx.added_settings() or []
    toml = ctx.target.settings("toml")
    doc = ctx.ws.read_toml(toml)
    values = dict(codex_settings.OWN)
    removed = []
    for key in off:
        name = ".".join(key)
        current = tomlfile.get(doc, list(key))
        if name in added and current is not None and same(tomlfile.plain_value(current), values[key]):
            tomlfile.remove_key(doc, list(key))
            ctx.ws.change(toml, name, Action.removed)
            removed.append(name)
    if removed:
        ctx.ws.save_toml(toml, doc, root=ctx.root_for(toml))
        ctx.ws.record(ctx.target.record, [ctx.edit(("settingsAdded",), [k for k in added if k not in removed])])


def _instructions(ctx: Context, before: dict[str, Answer]) -> None:
    """The instruction files no longer chosen lose Daily-Dev's sections; a section the user edited stays."""
    if ctx.repository:
        old_name = _was(ctx, before, "instructions")
        if not isinstance(old_name, str) or old_name == ctx.answer("instructions"):
            return
        old = dataclasses.replace(ctx, target=dataclasses.replace(ctx.target, instructions_name=old_name))
        _strip(ctx, [old.target.instructions])
        # Before the record names the new file, so an interrupted run never lists a section in an unnamed one.
        edits = installed.without_files(ctx, [old.target.instructions])
        if edits:
            ctx.ws.record(ctx.target.record, edits)
        return
    if not ctx.edition.user_instruction_targets:
        return
    old_target = _was(ctx, before, "instructionsTarget")
    if old_target is None or TARGETS.get(str(old_target), old_target) == ctx.answer("instructionsTarget"):
        return
    was = dataclasses.replace(ctx, answers={**ctx.answers, f"{ctx.prefix}.instructionsTarget": old_target})
    keep = {p for p, _ in instructions.files(ctx)}
    gone = [p for p, _ in instructions.files(was) if p not in keep]
    _strip(ctx, gone)
    listed = instructions.recorded(ctx)
    edits = [ctx.edit(("instructionsFiles",), [p for p in listed if Path(p) not in gone])]
    ctx.ws.record(ctx.target.record, [*edits, *installed.without_files(ctx, gone)])


def _strip(ctx: Context, paths: list[Path]) -> None:
    sections = {s.title: s for s in instructions.additions(ctx.source("ADDITIONS.md"))}
    for path in paths:
        text = ctx.ws.read_text(path)
        if text is None:
            continue
        found = dict(instructions._existing(ctx, path))
        ours = {t for t, body in found.items() if t in sections and body.strip() == sections[t].body.strip()}
        for title in sorted(set(found) & set(sections) - ours):
            ctx.ws.warnings.append(f'kept the section "{title}" in {path}, which you edited')
        if not ours:
            continue
        root = gitops.toplevel(path.parent) if path.parent.is_dir() else None
        rest = instructions.strip(text, ours)
        for title in sorted(ours):
            ctx.ws.change(path, title, Action.removed)
        if rest:
            ctx.ws.write_text(path, rest, root=root)
        else:
            ctx.ws.remove(path, root=root)
