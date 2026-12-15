"""Instructions (I22): each ``##`` section of ADDITIONS.md becomes a ``#`` section of the instructions file.

Sections merge by heading. A missing section is appended; a section whose text differs is replaced only when
its question was answered ``replace``, after showing the difference.
"""

import difflib
import re
from dataclasses import dataclass
from pathlib import Path

from daily_dev.core import gitops
from daily_dev.core.result import Action, UsageProblem
from daily_dev.ops.base import Context

FENCE = re.compile(r"^\s*(```|~~~)")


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

    Codex in User scope may add the current repository's own file.
    """
    target = ctx.target.instructions
    own = (target, ctx.root_for(target))
    choice = ctx.answer("instructionsTarget")
    if choice in (None, "user"):
        return [own]
    top = gitops.toplevel(Path.cwd())
    if top is None:
        msg = "project-local instructions need a repository; run install from inside one"
        raise UsageProblem(msg)
    project = (top / ctx.edition.repository_instructions, top)
    return [project] if choice == "project" else [own, project]


def differing(ctx: Context) -> list[tuple[Path, Section, str]]:
    """The sections present in an instructions file whose text differs, with a diff of each."""
    out = []
    for path, _ in files(ctx):
        existing = dict(_existing(ctx, path))
        for section in additions(ctx.source("ADDITIONS.md")):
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
