"""Uninstall reads what to remove from the install record, so it works without the clone, and --all removes
every recorded install after one confirmation."""

import shutil
from pathlib import Path

import pytest

from daily_dev.core.result import Refused
from daily_dev.ops import missing
from daily_dev.ops import record as record_ops
from tests.fixtures import git, make_repo
from tests.install.conftest import load, save
from tests.uninstall.conftest import ALL, FULL, snapshot_tree

USER = ("--edition", "claude", "--scope", "user", "--yes")
SKIP_CACHE = (".daily-dev/trees", ".local/share/Trash")


def repo_args(root: Path, edition: str) -> tuple[str, ...]:
    return ("--edition", edition, "--scope", "repository", "--root", str(root), "--yes")


def move_clone_away(clone: Path, tmp_path: Path) -> None:
    clone.rename(tmp_path / "moved-clone")


def drop_source_trees(home: Path) -> None:
    shutil.rmtree(home / ".daily-dev/trees")


def skill_names(home: Path) -> list[str]:
    return load(home / ".daily-dev/config.json")["claude"]["installed"]["skills"]


def snapshot(home: Path) -> dict[str, bytes]:
    """Everything under ``home`` but the trash and the source-tree cache, which a dry run may fill."""
    return snapshot_tree(home, tuple(home / s for s in SKIP_CACHE))


def everything(home: Path) -> dict[str, bytes]:
    """Everything under ``home`` but the trash: a refusal writes nothing, not even a source tree."""
    return snapshot_tree(home, (home / ".local/share/Trash",))


def test_without_the_clone_the_skills_sections_and_skill_rules_go(home, clone, install, uninstall, tmp_path):
    install(*USER, answers=FULL)
    assert "Skill(dd-help)" in load(home / ".claude/settings.json")["permissions"]["allow"]
    assert "# Skill Loading" in (home / ".claude/CLAUDE.md").read_text(encoding="utf-8")
    move_clone_away(clone, tmp_path)
    code, out = uninstall(*USER, answers=ALL)
    assert code == 0, out["problems"]
    assert not (home / ".claude/skills").exists()
    assert not (home / ".claude/CLAUDE.md").exists(), "the file held only Daily-Dev's sections"
    settings = load(home / ".claude/settings.json") if (home / ".claude/settings.json").exists() else {}
    assert not any(r.startswith("Skill(") for r in settings.get("permissions", {}).get("allow", []))
    assert "claude" not in load(home / ".daily-dev/config.json")


def test_without_any_source_one_question_asks_about_every_copy_and_yes_keeps_them(
    home, clone, install, uninstall, tmp_path
):
    install(*USER, answers=FULL)
    names = skill_names(home)
    move_clone_away(clone, tmp_path)
    drop_source_trees(home)
    code, out = uninstall("--edition", "claude", "--scope", "user", answers=ALL)
    asked = [q["id"] for q in out["questions"]]
    assert code == 4 and "claude.removeUncompared" in asked
    assert not [q for q in asked if q.startswith("claude.removeCustomized.")], "one question, not one per skill"
    assert "claude.removeSections" in asked
    code, out = uninstall(*USER, answers=ALL)
    assert code == 0, out["problems"]
    assert all((home / ".claude/skills" / n).is_dir() for n in names), "--yes keeps what it cannot compare"
    assert "# Skill Loading" in (home / ".claude/CLAUDE.md").read_text(encoding="utf-8")


def test_without_any_source_trash_all_removes_every_copy(home, clone, install, uninstall, tmp_path):
    install(*USER, answers=FULL)
    move_clone_away(clone, tmp_path)
    drop_source_trees(home)
    answers = {**ALL, "claude.removeUncompared": "trash", "claude.removeSections": "remove"}
    code, out = uninstall(*USER, answers=answers)
    assert code == 0, out["problems"]
    assert not (home / ".claude/skills").exists() and not (home / ".claude/CLAUDE.md").exists()


def test_ask_about_each_asks_one_question_per_uncompared_skill(home, clone, install, uninstall, tmp_path):
    install(*USER, answers=FULL)
    names = skill_names(home)
    move_clone_away(clone, tmp_path)
    drop_source_trees(home)
    answers = {**ALL, "claude.removeUncompared": "each"}
    code, out = uninstall("--edition", "claude", "--scope", "user", answers=answers)
    asked = {q["id"] for q in out["questions"]}
    assert code == 4 and {f"claude.removeCustomized.{n}" for n in names} <= asked
    answers |= {f"claude.removeCustomized.{n}": "keep" for n in names} | {"claude.removeCustomized.dd-help": "trash"}
    code, out = uninstall(*USER, answers=answers)
    assert code == 0, out["problems"]
    assert not (home / ".claude/skills/dd-help").exists() and (home / ".claude/skills/dd-config").is_dir()


def test_trash_all_trashes_only_the_skills_it_cannot_compare(home, clone, install, uninstall):
    install(*USER, answers=FULL)
    extra = home / ".claude/skills/dd-extra"
    extra.mkdir()
    (extra / "SKILL.md").write_text("an older release's skill\n", encoding="utf-8")
    config = load(home / ".daily-dev/config.json")
    config["claude"]["installed"]["skills"].append("dd-extra")
    save(home / ".daily-dev/config.json", config)
    mine = home / ".claude/skills/dd-help/SKILL.md"
    mine.write_text("mine\n", encoding="utf-8")
    code, out = uninstall(*USER, answers={**ALL, "claude.removeUncompared": "trash"})
    assert code == 0, out["problems"]
    assert not extra.exists(), "the skill the source tree lacks goes with the grouped answer"
    assert mine.read_text(encoding="utf-8") == "mine\n", "a compared, customized skill keeps its own question"
    assert not (home / ".claude/skills/dd-config").exists()


def test_a_customized_skill_without_the_clone_is_kept_with_yes(home, clone, install, uninstall, tmp_path):
    install(*USER, answers=FULL)
    skill = home / ".claude/skills/dd-help/SKILL.md"
    skill.write_text("mine\n", encoding="utf-8")
    move_clone_away(clone, tmp_path)
    code, out = uninstall(*USER, answers=ALL)
    assert code == 0, out["problems"]
    assert skill.read_text(encoding="utf-8") == "mine\n"
    assert f"kept your customized skill: {skill.parent}" in out["warnings"]
    assert not (home / ".claude/skills/dd-config").exists(), "an unchanged skill still goes"


def test_a_record_without_installed_needs_the_clone(home, clone, install, uninstall, tmp_path):
    install(*USER, answers=FULL)
    root = make_repo(home / "work")
    code, out = install(*repo_args(root, "codex"), answers=FULL)
    assert code == 0, out["problems"]
    (record,) = (home / ".daily-dev/projects").glob("*.json")
    data = load(record)
    del data["codex"]["installed"]
    save(record, data)
    move_clone_away(clone, tmp_path)
    before = everything(home)
    code, out = uninstall(*repo_args(root, "codex"), answers=ALL)
    assert code == 3 and "records no list of what it installed" in out["problems"][0]["message"]
    assert "clone" in out["problems"][0]["message"]
    assert everything(home) == before, "nothing changes"
    code, out = uninstall(*USER, answers=ALL)
    assert code == 0, out["problems"]
    assert not (home / ".claude/skills").exists(), "a record with the list needs no clone"


@pytest.mark.parametrize("bad", ["skill", "section", "instructions", "instructionsFiles"])
def test_a_record_naming_something_else_refuses_and_touches_nothing(home, clone, install, uninstall, bad):
    secret = home / ".ssh/id_test"
    secret.parent.mkdir()
    secret.write_text("key\n", encoding="utf-8")
    install(*USER, answers=FULL)
    config = load(home / ".daily-dev/config.json")
    if bad == "skill":
        config["claude"]["installed"]["skills"].append("../../.ssh")
    elif bad == "instructions":
        config["claude"]["instructions"] = str(home / ".bashrc")
    elif bad == "instructionsFiles":
        config["claude"]["instructionsFiles"] = [str(home / ".bashrc")]
        config["claude"]["installed"]["sections"].append({"file": str(home / ".bashrc"), "title": "Skill Loading"})
    else:
        (home / "notes.md").write_text("# Skill Loading\n\nmine\n", encoding="utf-8")
        config["claude"]["installed"]["sections"].append({"file": str(home / "notes.md"), "title": "Skill Loading"})
    save(home / ".daily-dev/config.json", config)
    drop_source_trees(home)
    before = everything(home)
    code, out = uninstall(*USER, answers=ALL)
    assert code == 3 and "nothing was removed" in out["problems"][0]["message"]
    assert everything(home) == before, "not even a source tree is extracted"
    assert secret.read_text(encoding="utf-8") == "key\n"


def _answer_until_confirm(uninstall, answers: dict) -> tuple[int, dict]:
    """Answer every question with its recommended option until only the confirmation is left, apart from the
    shared settings, which go too, so no claim on them keeps a record."""
    while True:
        code, out = uninstall("--all", answers=answers, confirm=True)
        rest = [q for q in out.get("questions", []) if q["id"] != "confirm"]
        if code != 4 or not rest:
            return code, out
        answers.update(
            {q["id"]: "remove" if q["id"].endswith(".removeShared") else q["options"][0]["value"] for q in rest}
        )


def _two_installs(home: Path, install) -> Path:
    install(*USER, answers=FULL)
    root = make_repo(home / "work")
    code, out = install(*repo_args(root, "codex"), answers=FULL)
    assert code == 0, out["problems"]
    return root


def test_all_asks_one_confirmation_for_a_user_and_a_repository_install(home, clone, install, uninstall):
    root = _two_installs(home, install)
    answers: dict = {}
    code, out = _answer_until_confirm(uninstall, answers)
    asked = [q["id"] for q in out["questions"]]
    assert code == 4 and asked == ["confirm"], "one confirmation, and the home question only after it"
    text = out["questions"][0]["text"]
    assert str(home / ".claude/skills/dd-help") in text and str(root / ".agents/skills/dd-help") in text
    assert any(k.startswith("codex@") for k in answers), "each install's questions are its own"
    answers["confirm"] = "remove"
    code, out = uninstall("--all", answers=answers, confirm=True)
    assert code == 4 and {q["id"] for q in out["questions"]} == {"removeHome", "removeSelf"}
    code, out = uninstall("--all", answers={**answers, "removeHome": "keep", "removeSelf": "keep"}, confirm=True)
    assert code == 0, out["problems"]
    assert len(out["targets"]) == 2
    assert not (home / ".claude/skills").exists() and not (root / ".agents/skills").exists()
    assert "claude" not in load(home / ".daily-dev/config.json")
    assert not list((home / ".daily-dev/projects").glob("*.json"))
    assert not any((home / ".daily-dev/trees").iterdir()), "no record references a source tree any more"


def test_all_with_a_stop_answer_removes_nothing(home, clone, install, uninstall):
    _two_installs(home, install)
    before = snapshot(home)
    answers: dict = {}
    code, out = _answer_until_confirm(uninstall, answers)
    assert code == 4 and [q["id"] for q in out["questions"]] == ["confirm"]
    code, out = uninstall("--all", answers={**answers, "confirm": "stop"}, confirm=True)
    assert code == 0 and out["changes"] == [] and "Stopped; nothing was removed." in out["notes"]
    assert snapshot(home) == before


def test_all_takes_no_filter(home, clone, install, uninstall):
    install(*USER, answers=FULL)
    code, out = uninstall("--all", "--edition", "claude", "--yes")
    assert code == 2 and "leave out --edition, --scope, and --root" in out["problems"][0]["message"]


def test_all_as_a_dry_run_lists_every_removal_and_writes_nothing(home, clone, install, uninstall):
    root = _two_installs(home, install)
    before = snapshot(home)
    code, out = uninstall("--all", "--dry-run", "--yes", answers=ALL)
    assert code == 0, out["problems"]
    removed = {c["file"] for c in out["changes"]}
    assert str(home / ".claude/skills/dd-help") in removed and str(root / ".agents/skills/dd-help") in removed
    assert snapshot(home) == before


@pytest.mark.parametrize("record", ["no ref", "a ref the clone lacks"])
def test_an_incomplete_record_compares_with_the_clone_and_keeps_a_changed_skill(
    home, clone, install, uninstall, record
):
    install(*USER, answers=FULL)
    config = load(home / ".daily-dev/config.json")
    if record == "no ref":
        del config["claude"]["ref"]
    else:
        config["claude"]["ref"] = "0" * 40
    save(home / ".daily-dev/config.json", config)
    drop_source_trees(home)
    mine = home / ".claude/skills/dd-help/SKILL.md"
    mine.write_text("mine\n", encoding="utf-8")
    code, out = uninstall(*USER, answers=ALL)
    assert code == 0, out["problems"]
    assert mine.read_text(encoding="utf-8") == "mine\n"
    assert not (home / ".claude/skills/dd-config").exists(), "a copy equal to the clone's goes"


def test_a_linked_source_tree_refuses(home, clone, install, uninstall, tmp_path):
    install(*USER, answers=FULL)
    ref = load(home / ".daily-dev/config.json")["claude"]["ref"]
    tree = home / ".daily-dev/trees" / ref
    tree.rename(tmp_path / "tree")
    tree.symlink_to(tmp_path / "tree")
    for moved in (False, True):
        if moved:
            move_clone_away(clone, tmp_path)
        code, out = uninstall(*USER, answers=ALL)
        assert code == 3 and "symbolic link" in out["problems"][0]["message"], moved
    assert (home / ".claude/skills/dd-help").is_dir()


def test_an_interrupted_reconfigure_leaves_a_record_uninstall_accepts(home, clone, install, uninstall, monkeypatch):
    root = make_repo(home / "team")
    args = repo_args(root, "claude")
    code, out = install(*args, answers=FULL)
    assert code == 0, out["problems"]
    (record,) = (home / ".daily-dev/projects").glob("*.json")
    local = str(root / "CLAUDE.local.md")
    assert {s["file"] for s in load(record)["claude"]["installed"]["sections"]} == {local}

    def interrupted(ctx):
        raise Refused("interrupted")

    steps = tuple(interrupted if step is record_ops.finish else step for step in missing.STEPS)
    monkeypatch.setattr(missing, "STEPS", steps)
    code, out = install(*args, "--reconfigure", answers={**FULL, "claude.instructions": "CLAUDE.md"})
    assert code != 0 and load(record)["claude"]["instructions"] == "CLAUDE.md"
    assert local not in {s["file"] for s in load(record)["claude"]["installed"]["sections"]}
    code, out = uninstall(*args, answers=ALL)
    assert code == 0, out["problems"]


def test_a_section_in_a_file_the_record_no_longer_names_points_to_install(home, clone, install, uninstall):
    root = make_repo(home / "team")
    args = repo_args(root, "claude")
    install(*args, answers=FULL)
    (record,) = (home / ".daily-dev/projects").glob("*.json")
    data = load(record)
    data["claude"]["instructions"] = "CLAUDE.md"
    save(record, data)
    code, out = uninstall(*args, answers=ALL)
    assert code == 3 and "Run daily-dev install to finish that run" in out["problems"][0]["message"]


def test_a_refused_all_run_extracts_no_source_tree_for_any_install(home, clone, install, uninstall):
    root = _two_installs(home, install)
    drop_source_trees(home)  # the clone still has the User install's commit, so a check after it would extract
    (record,) = (home / ".daily-dev/projects").glob("*.json")
    data = load(record)
    data["codex"]["installed"]["skills"].append("../../.ssh")
    save(record, data)
    before = everything(home)
    code, out = uninstall("--all", "--yes", answers=ALL)
    assert code == 3 and "nothing was removed" in out["problems"][0]["message"]
    assert everything(home) == before, "not even the valid install's source tree is extracted"
    assert (root / ".agents/skills/dd-help").is_dir()


CODEX_USER = ("--edition", "codex", "--scope", "user", "--yes")


def _codex_with_instructions_file(home, install, path: Path) -> None:
    """A Codex User install whose record also names ``path``, with a Daily-Dev section in it."""
    code, out = install(*CODEX_USER, answers=FULL)
    assert code == 0, out["problems"]
    config = load(home / ".daily-dev/config.json")
    config["codex"]["instructionsFiles"] = [str(path)]
    config["codex"]["installed"]["sections"].append({"file": str(path), "title": "Skill Loading"})
    save(home / ".daily-dev/config.json", config)


@pytest.mark.parametrize("where", ["outside any repository", "below a repository's top level"])
def test_an_instructions_file_not_at_a_repository_root_refuses(home, clone, install, uninstall, where):
    folder = home / "elsewhere" if where == "outside any repository" else make_repo(home / "work") / "sub"
    folder.mkdir(parents=True, exist_ok=True)
    agents = folder / "AGENTS.md"
    agents.write_text("# Skill Loading\n\nmine\n", encoding="utf-8")
    _codex_with_instructions_file(home, install, agents)
    before = everything(home)
    code, out = uninstall(*CODEX_USER, answers={**ALL, "codex.removeSections": "remove"})
    assert code == 3 and "not at the top level of a git repository" in out["problems"][0]["message"]
    assert "nothing was removed" in out["problems"][0]["message"]
    assert everything(home) == before


def test_a_recorded_instructions_file_that_is_gone_does_not_refuse(home, clone, install, uninstall):
    _codex_with_instructions_file(home, install, home / "gone/AGENTS.md")
    code, out = uninstall(*CODEX_USER, answers=ALL)
    assert code == 0, out["problems"]
    assert "codex" not in load(home / ".daily-dev/config.json")


def test_an_instructions_file_at_a_repository_root_is_cleaned(home, clone, install, uninstall):
    root = make_repo(home / "work")
    agents = root / "AGENTS.md"
    agents.write_text("# Team\n\nShip small.\n", encoding="utf-8")
    code, out = install(*CODEX_USER, answers=FULL)
    assert code == 0, out["problems"]
    text = (home / ".codex/AGENTS.md").read_text(encoding="utf-8")
    agents.write_text("# Team\n\nShip small.\n\n" + text, encoding="utf-8")
    config = load(home / ".daily-dev/config.json")
    config["codex"]["instructionsFiles"] = [str(agents)]
    sections = config["codex"]["installed"]["sections"]
    sections += [{"file": str(agents), "title": s["title"]} for s in list(sections)]
    save(home / ".daily-dev/config.json", config)
    code, out = uninstall(*CODEX_USER, answers={**ALL, "codex.removeSections": "remove"})
    assert code == 0, out["problems"]
    assert agents.read_text(encoding="utf-8") == "# Team\n\nShip small.\n"


def test_with_the_clone_past_the_ref_uninstall_compares_with_the_ref_and_leaves_unlisted_folders(
    home, clone, install, uninstall
):
    install(*USER, answers=FULL)
    # Upstream changes a skill and adds one after the install's ref; the user also has a folder of that name.
    upstream_help = clone / "claude/skills/dd-help/SKILL.md"
    upstream_help.write_text(upstream_help.read_text(encoding="utf-8") + "\nchanged upstream\n", encoding="utf-8")
    (clone / "claude/skills/dd-later").mkdir()
    (clone / "claude/skills/dd-later/SKILL.md").write_text("later\n", encoding="utf-8")
    git(clone, "add", "-A")
    git(clone, "commit", "-q", "-m", "after the ref")
    later = home / ".claude/skills/dd-later"
    later.mkdir()
    (later / "SKILL.md").write_text("later\n", encoding="utf-8")
    assert "dd-later" not in skill_names(home)
    code, out = uninstall(*USER, answers=ALL)
    assert code == 0, out["problems"]
    assert not (home / ".claude/skills/dd-help").exists(), "equal to the ref's copy, so not a customized skill"
    assert not any("dd-help" in w for w in out["warnings"])
    assert (later / "SKILL.md").read_text(encoding="utf-8") == "later\n", "the record does not list it"


@pytest.mark.parametrize("shape", ["nested", "top-level"])
def test_an_old_record_compares_with_the_clone_and_keeps_a_changed_skill(home, clone, install, uninstall, shape):
    install(*USER, answers=FULL)
    config = load(home / ".daily-dev/config.json")
    claude = config["claude"]
    if shape == "nested":
        claude["lastUpdateHead"] = claude.pop("ref")
        del claude["installed"]
        claude["configVersion"] -= 1
    else:
        del config["claude"]
        config.update(lastUpdateHead=claude["ref"], excludeSkills=[], configVersion=2)
    save(home / ".daily-dev/config.json", config)
    drop_source_trees(home)
    mine = home / ".claude/skills/dd-help/SKILL.md"
    mine.write_text("mine\n", encoding="utf-8")
    code, out = uninstall(*USER, answers=ALL)
    assert code == 0, out["problems"]
    assert mine.read_text(encoding="utf-8") == "mine\n", "--yes keeps a changed skill"
    assert f"kept your customized skill: {mine.parent}" in out["warnings"]
    assert not (home / ".claude/skills/dd-config").exists(), "a copy equal to the clone's goes"
    assert "lastUpdateHead" not in load(home / ".daily-dev/config.json")
