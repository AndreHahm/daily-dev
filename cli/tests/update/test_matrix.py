"""The audit matrix: one three-tree fixture holds every category, then the actions that need no choice."""

import shutil
from pathlib import Path

import pytest

from daily_dev.core import source_tree
from daily_dev.core.editions import EDITIONS, Scope
from daily_dev.core.target import InstallTarget
from daily_dev.ops.base import Context, Workspace
from daily_dev.update import matrix
from tests.fixtures import git
from tests.update.conftest import config, save

SKILLS = "claude/skills"


def skill(folder: Path, name: str, text: str = "base") -> None:
    (folder / name).mkdir(parents=True, exist_ok=True)
    # Content of its own, so git pairs only the folders a test moves as renames.
    body = "".join(f"{name} line {i}\n" for i in range(20))
    (folder / name / "SKILL.md").write_text(f"---\nname: {name}\ndescription: {text}\n---\n{body}", encoding="utf-8")


def commit(clone: Path, message: str) -> str:
    git(clone, "add", "-A")
    git(clone, "commit", "-q", "-m", message)
    return git(clone, "rev-parse", "HEAD")


@pytest.fixture
def three_trees(home, clone):
    """The old upstream, the new upstream, and an installed folder that together hold every category."""
    up = clone / SKILLS
    for name in ("dd-help", "dd-config", "dd-consult-oracle"):
        shutil.rmtree(up / name)
    for name in ("same", "noop", "renamed-clean", "renamed-custom", "mod-clean", "mod-custom", "mod-mode"):
        skill(up, name)
    for name in ("rm-clean", "rm-custom", "uninstalled", "gone", "linked", "excluded"):
        skill(up, name)
    old = commit(clone, "old")
    skill(up, "same", "new")
    for name in ("mod-clean", "mod-custom", "mod-mode", "uninstalled", "excluded"):
        skill(up, name, "new")
    git(clone, "mv", f"{SKILLS}/renamed-clean", f"{SKILLS}/renamed-clean-2")
    git(clone, "mv", f"{SKILLS}/renamed-custom", f"{SKILLS}/renamed-custom-2")
    for name in ("rm-clean", "rm-custom", "gone"):
        shutil.rmtree(up / name)
    skill(up, "collision", "upstream")
    skill(up, "brand-new")
    new = commit(clone, "new")

    installed = home / ".claude/skills"
    git(clone, "checkout", "-q", old)
    for name in ("noop", "renamed-clean", "renamed-custom", "mod-clean", "mod-custom", "mod-mode", "rm-clean"):
        shutil.copytree(up / name, installed / name)
    shutil.copytree(up / "rm-custom", installed / "rm-custom")
    shutil.copytree(up / "excluded", installed / "excluded")
    git(clone, "checkout", "-q", new)
    shutil.copytree(up / "same", installed / "same")
    for name in ("noop", "renamed-custom", "mod-custom", "rm-custom"):
        (installed / name / "notes.md").write_text("mine\n", encoding="utf-8")
    (installed / "mod-mode" / "SKILL.md").chmod(0o755)  # only the executable bit differs
    skill(installed, "collision", "mine")
    skill(installed, "user-local")
    (installed / "linked").symlink_to(home / "elsewhere", target_is_directory=True)
    save(config(home), {"repoMode": "clone", "claude": {"ref": old, "excludeSkills": ["excluded"]}})
    return old, new


def build(home, clone, old, new, tmp_path, dry_run=True):
    ws = Workspace(home, dry_run=dry_run)
    ctx = Context(ws, InstallTarget(EDITIONS["claude"], Scope.user, home, config(home)), clone, {}, "clone")
    old_root = source_tree.extract(clone, old, home) / SKILLS if old else tmp_path / "empty" / SKILLS
    new_root = source_tree.extract(clone, new, home) / SKILLS
    return ctx, matrix.build(ctx, old, new, old_root, new_root), new_root


EXPECTED = {
    "linked": "user-managed link",
    "same": "already current",
    "noop": "no-op",
    "renamed-clean-2": "renamed, clean",
    "renamed-custom-2": "renamed, customized",
    "mod-clean": "modified, clean",
    "mod-custom": "modified, customized",
    "mod-mode": "modified, customized",
    "rm-clean": "removed upstream, clean",
    "rm-custom": "removed upstream, customized",
    "collision": "collision",
    "brand-new": "new upstream",
    "user-local": "user-local",
    "uninstalled": "user-uninstalled",
    "gone": "already gone",
    "excluded": "excluded",
}


@pytest.mark.parametrize(("name", "category"), EXPECTED.items())
def test_each_category(home, clone, three_trees, tmp_path, name, category):
    _, entries, _ = build(home, clone, *three_trees, tmp_path)
    found = {e.name: e.category for e in entries}
    assert found[name] == category


def test_every_skill_has_one_entry_and_renames_name_their_old_skill(home, clone, three_trees, tmp_path):
    _, entries, _ = build(home, clone, *three_trees, tmp_path)
    assert {e.name for e in entries} == set(EXPECTED)
    assert {e.name: e.renamed_from for e in entries if e.renamed_from} == {
        "renamed-clean-2": "renamed-clean",
        "renamed-custom-2": "renamed-custom",
    }


def test_the_actions_that_need_no_choice(home, clone, three_trees, tmp_path, fallback_trash):
    ctx, entries, new_root = build(home, clone, *three_trees, tmp_path, dry_run=False)
    waiting = matrix.apply(ctx, entries, new_root)
    assert sorted(waiting) == ["collision", "mod-custom", "mod-mode", "renamed-custom-2", "rm-custom"]
    installed = home / ".claude/skills"
    assert sorted(p.name for p in installed.iterdir()) == sorted(
        [
            "brand-new",
            "collision",
            "excluded",
            "linked",
            "mod-clean",
            "mod-custom",
            "mod-mode",
            "noop",
            "renamed-clean-2",
            "renamed-custom",
            "rm-custom",
            "same",
            "user-local",
        ]
    )
    assert "description: new" in (installed / "mod-clean/SKILL.md").read_text(encoding="utf-8")
    assert (installed / "mod-custom/notes.md").exists()  # a customized skill waits untouched
    assert (installed / "linked").is_symlink()
    assert (home / ".local/share/Trash/files/rm-clean").is_dir()  # removed to the trash, not deleted
    assert any("rm-clean was removed upstream" in w for w in ctx.ws.warnings)


def test_a_missing_old_commit_makes_every_installed_skill_a_collision(home, clone, three_trees, tmp_path):
    _, new = three_trees
    _, entries, _ = build(home, clone, None, new, tmp_path)
    found = {e.name: e.category for e in entries}
    assert found["mod-clean"] == "collision" and found["same"] == "already current"
    assert found["brand-new"] == "new upstream"
