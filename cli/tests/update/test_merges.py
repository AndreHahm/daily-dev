"""The merge hand-off: the prepared result, the choices for customized skills, and ``--finish-merges``."""

import json
from pathlib import Path

from daily_dev.update import merge
from tests.fixtures import git
from tests.update.conftest import FULL, config, load, save

LINES = "".join(f"line {i}\n" for i in range(1, 11))


def tree(root: Path, files: dict[str, str | bytes]) -> Path:
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(text, bytes):
            path.write_bytes(text)
        else:
            path.write_text(text, encoding="utf-8")
    return root


def test_the_result_takes_each_file_from_where_it_changed(tmp_path):
    base = tree(tmp_path / "b", {"SKILL.md": LINES, "same.md": "s\n", "gone.md": "g\n", "mine-gone.md": "m\n"})
    ours = tree(
        tmp_path / "o",
        {
            "SKILL.md": LINES.replace("line 2\n", "line 2 mine\n"),
            "same.md": "s\n",
            "mine-gone.md": "m\n",
            "notes.md": "my notes\n",
        },
    )
    theirs = tree(
        tmp_path / "t",
        {
            "SKILL.md": LINES.replace("line 9\n", "line 9 upstream\n"),
            "same.md": "s2\n",
            "gone.md": "g\n",
            "new.md": "n\n",
        },
    )
    out = tmp_path / "out"
    listed = {e["path"]: e for e in merge.prepare(base, ours, theirs, out)}
    result = out / "result"
    assert (result / "SKILL.md").read_text(encoding="utf-8") == LINES.replace("line 2\n", "line 2 mine\n").replace(
        "line 9\n", "line 9 upstream\n"
    )
    assert listed["SKILL.md"] == {"path": "SKILL.md", "kind": "changed by both", "conflict": False}
    assert (result / "same.md").read_text(encoding="utf-8") == "s2\n" and listed["same.md"]["kind"] == "upstream"
    assert (result / "notes.md").read_text(encoding="utf-8") == "my notes\n" and listed["notes.md"][
        "kind"
    ] == "yours only"
    assert (result / "new.md").exists() and listed["new.md"]["kind"] == "new upstream"
    assert not (result / "gone.md").exists() and listed["gone.md"]["kind"] == "deleted by you"
    assert not (result / "mine-gone.md").exists() and listed["mine-gone.md"]["kind"] == "removed upstream"
    for name in ("base", "ours", "theirs"):
        assert (out / name / "SKILL.md").is_file()


def test_overlapping_changes_are_a_flagged_conflict(tmp_path):
    base = tree(tmp_path / "b", {"SKILL.md": LINES, "icon.bin": b"\0\1"})
    ours = tree(tmp_path / "o", {"SKILL.md": LINES.replace("line 5\n", "line 5 mine\n"), "icon.bin": b"\0\2"})
    theirs = tree(tmp_path / "t", {"SKILL.md": LINES.replace("line 5\n", "line 5 upstream\n"), "icon.bin": b"\0\3"})
    listed = {e["path"]: e for e in merge.prepare(base, ours, theirs, tmp_path / "out")}
    assert listed["SKILL.md"]["conflict"] is True and listed["icon.bin"]["conflict"] is True
    text = (tmp_path / "out/result/SKILL.md").read_text(encoding="utf-8")
    assert "<<<<<<< yours" in text and ">>>>>>> upstream" in text
    assert (tmp_path / "out/result/icon.bin").read_bytes() == b"\0\2"  # a binary file keeps yours
    manifest = {"files": list(listed.values())}
    found = merge.problems(tmp_path / "out", manifest)
    assert any("conflict markers" in p for p in found)
    assert any("icon.bin" in p and "needs a decision" in p for p in found)  # a binary conflict has no markers
    listed["icon.bin"]["resolved"] = True
    assert not any("icon.bin" in p for p in merge.problems(tmp_path / "out", {"files": list(listed.values())}))


def test_conflicts_without_markers_need_a_decision(tmp_path):
    base = tree(tmp_path / "b", {"a.md": "a\n", "run.sh": "x\n", "x": "file\n"})
    ours = tree(tmp_path / "o", {"run.sh": "x\n", "x": "file\n"})
    (tmp_path / "o/run.sh").chmod(0o755)  # yours differ only in the executable bit
    theirs = tree(tmp_path / "t", {"a.md": "a changed\n", "run.sh": "x\n", "x/inner.md": "now a folder\n"})
    listed = {e["path"]: e for e in merge.prepare(base, ours, theirs, tmp_path / "out")}
    assert listed["a.md"]["kind"] == "deleted by you, changed upstream" and listed["a.md"]["needsResolution"]
    assert listed["run.sh"]["kind"] == "changed by you"
    assert (tmp_path / "out/result/run.sh").stat().st_mode & 0o100
    assert listed["x"]["needsResolution"] and (tmp_path / "out/result/x").read_text(encoding="utf-8") == "file\n"
    assert "x/inner.md" not in listed


# End to end


def _customize(home: Path) -> Path:
    mine = home / ".claude/skills/dd-help/SKILL.md"
    mine.write_text(mine.read_text(encoding="utf-8") + "\nMy own rule.\n", encoding="utf-8")
    return mine


def _upstream_edit(work: Path) -> None:
    path = work / "claude/skills/dd-help/SKILL.md"
    path.write_text("Upstream intro.\n\n" + path.read_text(encoding="utf-8"), encoding="utf-8")


def _install(install, home: Path) -> str:
    code, out = install("--edition", "claude", "--scope", "user", "--yes", answers=FULL)
    assert code == 0, out
    return load(config(home))["claude"]["ref"]


def test_a_clean_merge_still_waits_for_finish_merges(home, upstream, install, update, push, fallback_trash):
    before = _install(install, home)
    mine = _customize(home)
    head = push(_upstream_edit, "upstream edit")
    code, out = update("--yes")  # --yes takes Merge
    assert code == 0, out
    (entry,) = out["merges"]
    folder = Path(entry["folder"])
    assert entry["skill"] == "dd-help" and entry["head"] == head
    assert {f["path"]: f["conflict"] for f in entry["files"]}["SKILL.md"] is False
    assert "Upstream intro." not in mine.read_text(encoding="utf-8")  # untouched until finish
    c = load(config(home))["claude"]
    assert c["ref"] == before and c["pendingMerges"]["dd-help"]["folder"] == str(folder)
    # A second update while the merge waits still reports it.
    code, out = update("--yes")
    assert code == 0 and [m["skill"] for m in out["merges"]] == ["dd-help"]
    folder = Path(out["merges"][0]["folder"])
    code, out = update("--finish-merges")
    assert code == 0, out
    text = mine.read_text(encoding="utf-8")
    assert "Upstream intro." in text and "My own rule." in text
    c = load(config(home))["claude"]
    assert c["ref"] == head and "pendingMerges" not in c
    assert not folder.exists()  # in the trash


def test_installed_is_rewritten_while_a_merge_waits_and_when_it_finishes(home, upstream, install, update, push):
    before = _install(install, home)
    _customize(home)

    def edit_and_add(work: Path) -> None:
        _upstream_edit(work)
        (work / "claude/skills/dd-new").mkdir()
        (work / "claude/skills/dd-new/SKILL.md").write_text("---\nname: dd-new\n---\n", encoding="utf-8")

    head = push(edit_and_add, "upstream edit and a new skill")
    code, out = update("--yes")
    assert code == 0, out
    c = load(config(home))["claude"]
    assert c["ref"] == before and "dd-help" in c["pendingMerges"]  # the install waits for its merge
    assert "dd-new" in c["installed"]["skills"]  # what the update did put in place is recorded already
    data = load(config(home))
    del data["claude"]["installed"]
    save(config(home), data)
    code, out = update("--finish-merges")
    assert code == 0, out
    c = load(config(home))["claude"]
    assert c["ref"] == head and {"dd-help", "dd-new"} <= set(c["installed"]["skills"])


def test_finish_merges_refuses_conflicts_and_unnamed_files(home, upstream, install, update, push):
    _install(install, home)
    mine = home / ".claude/skills/dd-help/SKILL.md"
    lines = mine.read_text(encoding="utf-8").splitlines(keepends=True)
    mine.write_text("".join(["MINE\n", *lines[1:]]), encoding="utf-8")
    push(
        lambda w: (w / "claude/skills/dd-help/SKILL.md").write_text("".join(["THEIRS\n", *lines[1:]]), encoding="utf-8")
    )
    code, out = update("--yes")
    assert code == 0, out
    folder = Path(out["merges"][0]["folder"])
    code, out = update("--finish-merges")
    assert code == 3 and "conflict markers" in out["problems"][0]["message"]
    (folder / "result/SKILL.md").write_text("".join(["MERGED\n", *lines[1:]]), encoding="utf-8")
    (folder / "result/extra.md").write_text("x\n", encoding="utf-8")
    code, out = update("--finish-merges")
    assert code == 3 and "extra.md is not a file the merge named" in out["problems"][0]["message"]
    (folder / "result/extra.md").unlink()
    code, out = update("--finish-merges")
    assert code == 0, out
    assert mine.read_text(encoding="utf-8").startswith("MERGED\n")


def test_finish_merges_ignores_paths_in_the_manifest(home, upstream, install, update, push, tmp_path):
    _install(install, home)
    _customize(home)
    push(_upstream_edit)
    code, out = update("--yes")
    folder = Path(out["merges"][0]["folder"])
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    manifest |= {"dest": str(tmp_path / "somewhere-else"), "remove": str(home / ".claude/skills/..")}
    (folder / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    code, out = update("--finish-merges")
    assert code == 0, out
    assert not (tmp_path / "somewhere-else").exists() and (home / ".claude/settings.json").is_file()
    assert "Upstream intro." in (home / ".claude/skills/dd-help/SKILL.md").read_text(encoding="utf-8")


def test_finish_merges_refuses_a_record_daily_dev_did_not_write(home, upstream, install, update, push, tmp_path):
    _install(install, home)
    _customize(home)
    push(_upstream_edit)
    update("--yes")
    c = load(config(home))
    entry = c["claude"]["pendingMerges"]["dd-help"]
    for bad in ({**entry, "from": ".."}, {**entry, "folder": str(tmp_path)}):
        c["claude"]["pendingMerges"]["dd-help"] = bad
        save(config(home), c)
        code, out = update("--finish-merges")
        assert code == 3 and "not one daily-dev prepared" in out["problems"][0]["message"]
    assert (home / ".claude/settings.json").is_file() and tmp_path.is_dir()


def test_finish_merges_dry_run_writes_nothing(home, upstream, install, update, push):
    _install(install, home)
    mine = _customize(home)
    push(_upstream_edit)
    update("--yes")
    before = load(config(home))
    code, out = update("--finish-merges", "--dry-run")
    assert code == 0 and out["dryRun"] is True and out["changes"]
    assert load(config(home)) == before and "Upstream intro." not in mine.read_text(encoding="utf-8")


def test_a_later_choice_drops_the_pending_merge(home, upstream, install, update, push):
    _install(install, home)
    _customize(home)
    push(_upstream_edit)
    code, out = update("--yes")
    folder = Path(out["merges"][0]["folder"])
    head = push(lambda w: (w / "codex/NEWS").write_text("x\n", encoding="utf-8"))
    code, out = update(answers={"claude.skill.dd-help": "overwrite", "proceed": "update"})
    assert code == 0, out
    c = load(config(home))["claude"]
    assert "pendingMerges" not in c and c["ref"] == head and not folder.exists()
    code, out = update("--finish-merges")
    assert code == 0 and "no merge waits" in out["warnings"][0]
    assert load(config(home))["claude"]["ref"] == head


def test_a_repeated_update_keeps_the_edits_in_a_pending_result(home, upstream, install, update, push):
    _install(install, home)
    _customize(home)
    push(_upstream_edit)
    code, out = update("--yes")
    folder = Path(out["merges"][0]["folder"])
    (folder / "result/SKILL.md").write_text("RESOLVED BY HAND\n", encoding="utf-8")
    code, out = update("--yes")
    assert code == 0 and Path(out["merges"][0]["folder"]) == folder
    assert update("--finish-merges")[0] == 0
    assert (home / ".claude/skills/dd-help/SKILL.md").read_text(encoding="utf-8") == "RESOLVED BY HAND\n"


def test_a_merge_whose_folder_is_gone_is_dropped(home, upstream, install, update, push, fallback_trash):
    from daily_dev.core import files

    _install(install, home)
    _customize(home)
    push(_upstream_edit)
    code, out = update("--yes")
    files.trash(Path(out["merges"][0]["folder"]), home=home)
    code, out = update("--finish-merges")
    assert code == 0 and any("merge was dropped" in w for w in out["warnings"])
    assert "pendingMerges" not in load(config(home))["claude"]


def test_finish_merges_never_moves_the_head_back(home, upstream, install, update, push, clone):
    _install(install, home)
    _customize(home)
    push(_upstream_edit)
    update("--yes")
    newer = push(lambda w: (w / "codex/NEWS").write_text("x\n", encoding="utf-8"))
    git(clone, "fetch", "-q", "origin")
    c = load(config(home))
    c["claude"]["ref"] = newer
    save(config(home), c)
    assert update("--finish-merges")[0] == 0
    assert load(config(home))["claude"]["ref"] == newer


def test_the_other_choices(home, upstream, install, update, push):
    _install(install, home)
    _customize(home)
    other = home / ".claude/skills/dd-config/SKILL.md"
    other.write_text(other.read_text(encoding="utf-8") + "\nMine too.\n", encoding="utf-8")

    def release(work: Path) -> None:
        _upstream_edit(work)
        cfg = work / "claude/skills/dd-config/SKILL.md"
        cfg.write_text("Changed upstream.\n\n" + cfg.read_text(encoding="utf-8"), encoding="utf-8")

    head = push(release)
    answers = {"claude.skill.dd-help": "overwrite", "claude.skill.dd-config": "exclude", "proceed": "update"}
    code, out = update(answers=answers)
    assert code == 0, out
    assert "My own rule." not in (home / ".claude/skills/dd-help/SKILL.md").read_text(encoding="utf-8")
    assert "Mine too." in other.read_text(encoding="utf-8")
    c = load(config(home))["claude"]
    assert "dd-config" in c["excludeSkills"] and c["ref"] == head and out["merges"] == []


def test_migrate_installs_the_merge_under_the_new_name(home, upstream, install, update, push):
    _install(install, home)
    old = home / ".claude/skills/dd-config/SKILL.md"
    old.write_text(old.read_text(encoding="utf-8") + "\nMine.\n", encoding="utf-8")
    head = push(lambda w: git(w, "mv", "claude/skills/dd-config", "claude/skills/dd-settings"), "rename")
    code, out = update("--yes")  # --yes takes Migrate
    assert code == 0, out
    assert [m["skill"] for m in out["merges"]] == ["dd-settings"]
    code, out = update("--finish-merges")
    assert code == 0, out
    skills = home / ".claude/skills"
    assert not (skills / "dd-config").exists()
    assert "Mine." in (skills / "dd-settings/SKILL.md").read_text(encoding="utf-8")
    assert load(config(home))["claude"]["ref"] == head


def test_finish_merges_with_nothing_waiting(home, upstream, install, update):
    _install(install, home)
    code, out = update("--finish-merges")
    assert code == 0 and "no merge waits" in out["warnings"][0]


def test_the_question_ids_and_yes_answers(home, upstream, install, update, push):
    _install(install, home)
    _customize(home)
    push(_upstream_edit)
    code, out = update()
    assert code == 4
    (q,) = [q for q in out["questions"] if q["id"] == "claude.skill.dd-help"]
    assert [o["value"] for o in q["options"]] == ["merge", "overwrite", "skip", "exclude"]


def test_a_skill_edited_after_its_merge_was_prepared_is_not_overwritten(home, upstream, install, update, push):
    _install(install, home)
    mine = _customize(home)
    push(_upstream_edit)
    code, out = update("--yes")
    first = Path(out["merges"][0]["folder"])
    mine.write_text(mine.read_text(encoding="utf-8") + "\nA later edit.\n", encoding="utf-8")
    code, out = update("--finish-merges")
    assert code == 3 and "changed since its merge was prepared" in out["problems"][0]["message"]
    assert "A later edit." in mine.read_text(encoding="utf-8")
    code, out = update("--yes")  # the same head: prepared again from the copy installed now
    assert code == 0 and Path(out["merges"][0]["folder"]) != first
    assert update("--finish-merges")[0] == 0
    text = mine.read_text(encoding="utf-8")
    assert "A later edit." in text and "Upstream intro." in text
