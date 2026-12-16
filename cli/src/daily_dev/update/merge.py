"""The merge hand-off: for a customized skill the user chose to merge, everything a merge needs, prepared.

The CLI never applies a merge. For each skill it writes, under ``~/.daily-dev/merges/<run>/<install>/<skill>/``,
the old upstream (``base``), the installed copy (``ours``), the new upstream (``theirs``), and a ``result``
folder: the new upstream, plus files only the user has, plus a ``git merge-file`` proposal for each file both
changed, flagged when it conflicts. ``manifest.json`` lists every file and what happened to it. The update skill
reviews and edits ``result``; ``update --finish-merges`` installs it.
"""

import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any

from daily_dev.core import files
from daily_dev.core.records import REMOVE
from daily_dev.core.result import Action, Refused
from daily_dev.ops.base import Context

MARKERS = ("<<<<<<< ", ">>>>>>> ")


def root(home: Path) -> Path:
    return home / ".daily-dev" / "merges"


def inside(home: Path, path: Path) -> bool:
    """Whether ``path`` is a folder under ``~/.daily-dev/merges``, after resolving ``..`` and links."""
    top = os.path.realpath(root(home))
    return os.path.realpath(path).startswith(top + os.sep)


def folder(home: Path, run_id: str, install: str, skill: str) -> Path:
    return home / ".daily-dev" / "merges" / run_id / install / skill


def _walk(root: Path) -> dict[str, Path]:
    if not root.is_dir():
        return {}
    out = {}
    for base, dirs, names in os.walk(root):
        for name in [*names, *(d for d in dirs if (Path(base) / d).is_symlink())]:
            path = Path(base) / name
            out[str(path.relative_to(root))] = path
    return out


def _same(a: Path | None, b: Path | None) -> bool:
    if a is None or b is None:
        return a is b
    if a.is_symlink() or b.is_symlink():
        return a.is_symlink() and b.is_symlink() and a.readlink() == b.readlink()
    executable = bool(a.stat().st_mode & 0o100) == bool(b.stat().st_mode & 0o100)
    return executable and a.read_bytes() == b.read_bytes()


def _copy(src: Path, dest: Path) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    if src.is_symlink():
        dest.symlink_to(src.readlink())
    else:
        shutil.copy2(src, dest)


def _merge_file(ours: Path, base: Path | None, theirs: Path, dest: Path) -> bool:
    """Write git's three-way merge of one file to ``dest``; True when it has conflicts or cannot be merged."""
    with tempfile.TemporaryDirectory(prefix="daily-dev-merge.", dir=os.environ.get("TMPDIR") or None) as tmp:
        empty = Path(tmp) / "empty"
        empty.write_bytes(b"")
        result = subprocess.run(  # noqa: S603 - list arguments, never a shell
            [  # noqa: S607 - git from PATH
                "git",
                "merge-file",
                "-p",
                "-L",
                "yours",
                "-L",
                "base",
                "-L",
                "upstream",
                str(ours),  # absolute paths, so none reads as an option
                str(base or empty),
                str(theirs),
            ],
            capture_output=True,
            check=False,
        )
    dest.parent.mkdir(parents=True, exist_ok=True)
    if result.returncode < 0 or result.returncode > 127 or b"\0" in result.stdout:
        shutil.copy2(ours, dest)  # a file git cannot merge, such as a binary one: yours, flagged
        return True
    dest.write_bytes(result.stdout)
    shutil.copymode(theirs, dest)
    return result.returncode != 0


def _contested(paths: set[str]) -> set[str]:
    """Paths that are a file in one tree and a folder in another."""
    return {p for p in paths if any(q.startswith(p + "/") for q in paths)}


def prepare(base: Path, ours: Path, theirs: Path, out: Path) -> list[dict[str, Any]]:
    """Snapshot the three trees under ``out`` and build ``result``; return the manifest's file list.

    A conflict git leaves no markers for (a binary file, a link, a file deleted on one side and changed on the
    other, a file that is a folder elsewhere) is marked ``needsResolution``: ``--finish-merges`` installs it only
    once its manifest entry also says ``"resolved": true``.
    """
    for name, src in (("base", base), ("ours", ours), ("theirs", theirs)):
        if src.is_dir():
            shutil.copytree(src, out / name, symlinks=True)
        else:
            (out / name).mkdir(parents=True)
    b, o, t = _walk(out / "base"), _walk(out / "ours"), _walk(out / "theirs")
    result = out / "result"
    result.mkdir()
    every = set(b) | set(o) | set(t)
    contested, blocked = _contested(every), set()
    unresolved = {"conflict": True, "needsResolution": True}
    listed = []
    for rel in sorted(every):
        if any(rel.startswith(x + "/") for x in blocked):
            continue  # under a file of yours that is a folder elsewhere; the file stays
        bf, of, tf = b.get(rel), o.get(rel), t.get(rel)
        entry: dict[str, Any] = {"path": rel, "conflict": False}
        if rel in contested:
            entry |= {"kind": "a file in one tree, a folder in another", **unresolved}
            if of is not None:
                _copy(of, result / rel)
                blocked.add(rel)
            listed.append(entry)
            continue
        if tf is not None and of is None:
            if bf is None:
                entry["kind"] = "new upstream"
                _copy(tf, result / rel)
            elif _same(tf, bf):
                entry["kind"] = "deleted by you"
            else:
                entry |= {"kind": "deleted by you, changed upstream", **unresolved}
        elif of is not None and tf is None:
            if bf is None:
                entry["kind"] = "yours only"
                _copy(of, result / rel)
            elif _same(of, bf):
                entry["kind"] = "removed upstream"
            else:
                entry |= {"kind": "removed upstream, changed by you", **unresolved}
                _copy(of, result / rel)
        elif of is not None and tf is not None:
            if _same(of, bf) or _same(of, tf):
                entry["kind"] = "upstream"
                _copy(tf, result / rel)
            elif _same(tf, bf):
                entry["kind"] = "changed by you"
                _copy(of, result / rel)
            elif of.is_symlink() or tf.is_symlink():
                entry |= {"kind": "changed by both", **unresolved}
                _copy(of, result / rel)
            else:
                entry["kind"] = "changed by both"
                if _merge_file(of, bf, tf, result / rel):
                    entry["conflict"] = True
                    if (result / rel).read_bytes() == of.read_bytes():
                        entry["needsResolution"] = True  # a file git could not merge: no markers to look for
        else:
            continue
        listed.append(entry)
    return listed


def hand_off(
    ctx: Context,
    run_id: str,
    install: str,
    name: str,
    trees: tuple[Path, Path, Path],
    head: str,
    *,
    base_ref: str | None,
    renamed_from: str | None,
) -> Path:
    """Stage a skill's merge folder and its ``pendingMerges`` record; the installed copy stays as it is.

    The record, not the manifest, says which skill folders the merge replaces: the manifest is a file the user
    and the update skill edit.
    """
    base, ours, theirs = trees
    out = folder(ctx.home, run_id, install, name)
    manifest = {"skill": name, "from": renamed_from, "head": head, "base": base_ref}
    ctx.ws.change(out, "", Action.added)

    def write() -> None:
        if out.exists():
            files.trash(out, home=ctx.home)  # an earlier, unfinished preparation of this run
        out.mkdir(parents=True)
        listed = prepare(base, ours, theirs, out)
        text = json.dumps({**manifest, "files": listed}, indent=2, ensure_ascii=False) + "\n"
        (out / "manifest.json").write_text(text, encoding="utf-8")

    ctx.ws.act(write)
    entry = {"folder": str(out), "head": head, **({"from": renamed_from} if renamed_from else {})}
    ctx.ws.record(ctx.target.record, [ctx.edit(("pendingMerges", name), entry)])
    return out


def forget(ctx: Context, name: str) -> None:
    """Stage removing one pending merge from the record, and the key itself once none is left."""
    obj = (ctx.ws.read_json(ctx.target.record) or {}).get(ctx.edition.name)
    pending = obj.get("pendingMerges") if isinstance(obj, dict) else None
    rest = {k: v for k, v in pending.items() if k != name} if isinstance(pending, dict) else {}
    ctx.ws.record(ctx.target.record, [ctx.edit(("pendingMerges",), rest or REMOVE)])


def load(path: Path) -> dict[str, Any]:
    try:
        data = json.loads((path / "manifest.json").read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        msg = f"{path} holds no readable manifest.json ({error}); run daily-dev update again to prepare the merge"
        raise Refused(msg) from error
    if not isinstance(data, dict) or not isinstance(data.get("files"), list):
        msg = f"{path / 'manifest.json'} is not a merge manifest"
        raise Refused(msg)
    return data


def problems(path: Path, manifest: dict[str, Any]) -> list[str]:
    """What keeps a result from being installed: unnamed files, conflict markers, and unresolved conflicts."""
    entries = [e for e in manifest["files"] if isinstance(e, dict) and isinstance(e.get("path"), str)]
    named = {e["path"] for e in entries}
    out = [
        f'{path / "result" / e["path"]} ({e.get("kind")}) needs a decision; set "resolved": true in its manifest entry'
        for e in entries
        if e.get("needsResolution") and e.get("resolved") is not True
    ]
    for rel, file in sorted(_walk(path / "result").items()):
        if rel not in named:
            out.append(f"{file} is not a file the merge named")
        elif not file.is_symlink() and any(
            line.startswith(MARKERS) for line in file.read_bytes().decode("utf-8", "replace").splitlines()
        ):
            out.append(f"{file} still has conflict markers")
    return out
