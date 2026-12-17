"""Instructions (I22): each ``##`` section of ADDITIONS.md becomes a ``#`` section of the instructions file.

Sections merge by heading. A missing section is appended; a section whose text differs is replaced only when
its question was answered ``replace``, after showing the difference.
"""

import difflib
import re
import shutil
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from daily_dev.core import files as core_files
from daily_dev.core import gitops
from daily_dev.core.result import Action, UsageProblem
from daily_dev.ops import installed
from daily_dev.ops.base import Context

FENCE = re.compile(r"^\s*(```|~~~)")
# The instructionsTarget answers an update gives: the recorded files, with or without the edition's own one.
RECORDED, RECORDED_ONLY = "recorded", "recorded-only"


@dataclass(frozen=True)
class Section:
    title: str
    body: str  # without the heading line, stripped of surrounding blank lines


def _split(text: str, marker: str) -> tuple[str, list[tuple[str, list[str]]]]:
    """The text before the first ``marker`` heading, and each heading's title with its lines, outside fences."""
    preamble: list[str] = []
    sections: list[tuple[str, list[str]]] = []
    fenced = False
    for line in text.splitlines():
        if FENCE.match(line):
            fenced = not fenced
        if not fenced and line.startswith(marker) and not line.startswith(marker + "#"):
            sections.append((line[len(marker) :].strip(), []))
        elif sections:
            sections[-1][1].append(line)
        else:
            preamble.append(line)
    return "\n".join(preamble), sections


def additions(path: Path) -> list[Section]:
    _, found = _split(path.read_text(encoding="utf-8"), "## ")
    return [Section(title, "\n".join(lines).strip("\n")) for title, lines in found]


def render(section: Section) -> str:
    return f"# {section.title}\n\n{section.body}\n"


def slug(title: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")


def files(ctx: Context) -> list[tuple[Path, Path | None]]:
    """The instructions files to write, each with the repository root it stays inside (None outside one).

    Codex in User scope may add the current repository's own file; an update uses the files install recorded.
    """
    target = ctx.target.instructions
    own = (target, ctx.root_for(target))
    choice = ctx.answer("instructionsTarget")
    if choice in (RECORDED, RECORDED_ONLY):
        others = [Path(p) for p in recorded(ctx) if Path(p) != target and Path(p).parent.is_dir()]
        found = [(p, gitops.toplevel(p.parent)) for p in others]
        return [own, *found] if choice == RECORDED else found
    if choice in (None, "user"):
        return [own]
    top = gitops.toplevel(Path.cwd())
    if top is None:
        msg = "project-local instructions need a repository; run install from inside one"
        raise UsageProblem(msg)
    project = (top / ctx.edition.repository_instructions, top)
    return [project] if choice == "project" else [own, project]


def differing(ctx: Context, source: Path | None = None) -> list[tuple[Path, Section, str]]:
    """The sections present in an instructions file whose text differs, with a diff of each.

    ``source`` is the ADDITIONS.md to compare with, by default the clone's.
    """
    out = []
    for path, _ in files(ctx):
        existing = dict(_existing(ctx, path))
        for section in additions(source or ctx.source("ADDITIONS.md")):
            have = existing.get(section.title)
            if have is not None and have.strip() != section.body.strip():
                diff = "".join(
                    difflib.unified_diff(
                        (have.strip() + "\n").splitlines(keepends=True),
                        (section.body.strip() + "\n").splitlines(keepends=True),
                        fromfile=f"{path} (yours)",
                        tofile="Daily-Dev",
                    )
                )
                out.append((path, section, diff))
    return out


def _existing(ctx: Context, path: Path) -> list[tuple[str, str]]:
    _, found = _split(ctx.ws.read_text(path) or "", "# ")
    return [(title, "\n".join(lines)) for title, lines in found]


def plan(ctx: Context) -> None:
    sections = additions(ctx.source("ADDITIONS.md"))
    for path, root in files(ctx):
        text = ctx.ws.read_text(path)
        current = text or ""
        preamble, found = _split(current, "# ")
        titles = [title for title, _ in found]
        out_sections = []
        changed = False
        for title, lines in found:
            add = next((s for s in sections if s.title == title), None)
            body = "\n".join(lines)
            if add and body.strip() != add.body.strip() and ctx.answer(f"replaceSection.{slug(title)}") == "replace":
                out_sections.append(render(add) + "\n")
                ctx.ws.change(path, title, Action.changed)
                changed = True
            else:
                out_sections.append(f"# {title}\n{body}\n")
        new = [s for s in sections if s.title not in titles]
        if not new and not changed:
            continue
        result = (preamble + "\n" if preamble else "") + "".join(out_sections) if changed else current
        for section in new:
            if result and not result.endswith("\n"):
                result += "\n"
            if result and not result.endswith("\n\n"):
                result += "\n"
            result += render(section)
            ctx.ws.change(path, section.title, Action.added)
        ctx.ws.write_text(path, result, root=root)


def strip(text: str, titles: set[str]) -> str:
    """``text`` without the ``#`` sections named in ``titles``, outside fences; other lines stay as they are."""
    out: list[str] = []
    fenced = skipping = False
    for line in text.splitlines(keepends=True):
        if FENCE.match(line):
            fenced = not fenced
        elif not fenced and line.startswith("# "):
            skipping = line[2:].strip() in titles
        if not skipping:
            out.append(line)
    result = "".join(out).rstrip("\n")
    return result + "\n" if result.strip() else ""


def removable(ctx: Context) -> list[tuple[Path, Path | None, list[Section], list[str]]]:
    """Each instructions file with Daily-Dev sections: its root, the sections, and the titles that may be edited.

    The sections are the ones the record says install wrote, or for a record without that list, the headings of
    the source's ADDITIONS.md. Codex in User scope may also have written a repository's own file, which install
    recorded. A section counts as edited when its text differs from the source's, or when no source is here to
    compare it with.
    """
    target = ctx.target.instructions
    candidates = [(target, ctx.root_for(target))]
    for name in recorded(ctx):
        path = Path(name)
        if path != target:
            candidates.append((path, gitops.toplevel(path.parent) if path.parent.is_dir() else None))
    source = ctx.source("ADDITIONS.md")
    reference = {s.title: s.body for s in additions(source)} if source.is_file() else {}
    owned = installed.sections(ctx)
    out = []
    for path, root in dict.fromkeys(candidates):
        titles = set(owned.get(path, [])) if owned is not None else set(reference)
        found = [(title, body) for title, body in _existing(ctx, path) if title in titles]
        if found:
            edited = [t for t, body in found if t not in reference or body.strip() != reference[t].strip()]
            out.append((path, root, [Section(t, body.strip("\n")) for t, body in found], edited))
    return out


def present(ctx: Context) -> list[tuple[Path, str]]:
    """The sections of the source's ADDITIONS.md that the install's instructions files hold, by file and title.

    The files are the edition's own and those install recorded besides it, the ones uninstall looks in.
    """
    source = ctx.source("ADDITIONS.md")
    if not source.is_file():
        return []
    titles = {s.title for s in additions(source)}
    target = ctx.target.instructions
    out = []
    for path in dict.fromkeys([target, *(Path(p) for p in recorded(ctx))]):
        found = dict.fromkeys(title for title, _ in _existing(ctx, path) if title in titles)
        out += [(path, title) for title in found]
    return out


def remove(ctx: Context) -> None:
    """Remove the install's sections (D6), once the user agreed after seeing them."""
    found = removable(ctx)
    if found and ctx.answer("removeSections") != "remove":
        ctx.ws.warnings.append("kept the instruction sections: " + ", ".join(str(path) for path, *_ in found))
        return
    for path, root, sections, _ in found:
        text = strip(ctx.ws.read_text(path) or "", {s.title for s in sections})
        for section in sections:
            ctx.ws.change(path, section.title, Action.removed)
        if text:
            ctx.ws.act(_trash_copy(path, ctx.home))  # the removed text stays recoverable
            ctx.ws.write_text(path, text, root=root)
        else:
            ctx.ws.remove(path, root=root)


def _trash_copy(path: Path, home: Path) -> Callable[[], None]:
    def copy() -> None:
        folder = core_files.temp_dir("instructions")
        shutil.copy2(path, folder / path.name)
        core_files.trash(folder / path.name, home=home)
        folder.rmdir()

    return copy


def recorded(ctx: Context) -> list[str]:
    """The instruction files install recorded besides the edition's own one."""
    return installed.instruction_files(ctx)
