"""Doctor and repair judge each install against the source tree at its ``ref``, never the clone's checkout."""

import shutil
from pathlib import Path

import pytest

from tests.doctor.conftest import FULL, ids
from tests.fixtures import git, make_repo
from tests.install.conftest import commands, load, save
from tests.update.conftest import push, update, upstream  # noqa: F401 - the update fixtures, shared


@pytest.fixture
def here(home, clone, upstream, install, machine, tmp_path, monkeypatch):  # noqa: F811
    """Both editions in User scope, run from outside any repository, with the clone's origin still the bare upstream."""
    code, out = install("--edition", "all", "--scope", "user", "--yes", answers=FULL)
    assert code == 0, out
    folder = tmp_path / "elsewhere"
    folder.mkdir()
    monkeypatch.chdir(folder)
    return home


def problems(out: dict) -> list[str]:
    """The problems, apart from the clone's remote, which here is a local stand-in for GitHub."""
    return [i for i in ids(out) if i != "clone.remote"]


def ahead_commit(clone: Path) -> None:
    """A commit only the clone has: a new skill, a changed hook script, and a new additions section."""
    for edition in ("claude", "codex"):
        folder = clone / edition / "skills" / "dd-head-only"
        folder.mkdir(parents=True)
        (folder / "SKILL.md").write_text("---\nname: dd-head-only\ndescription: test\n---\n", encoding="utf-8")
        with (clone / edition / "hooks" / "dd-secret-guard.sh").open("a", encoding="utf-8") as f:
            f.write("# only at HEAD\n")
        with (clone / edition / "ADDITIONS.md").open("a", encoding="utf-8") as f:
            f.write("\n## Only At Head\n\nA section the release does not have.\n")
    git(clone, "add", "-A")
    git(clone, "commit", "-q", "-m", "ahead")


def test_a_clone_ahead_of_ref_gives_no_drift(here, clone, doctor, repair):
    ahead_commit(clone)
    _, out = doctor()
    assert problems(out) == [], out["findings"]
    assert "skills.differ" not in ids(out, "note") and "additions.changed" not in ids(out, "note")
    guard = here / ".daily-dev/hooks/claude/dd-secret-guard.sh"
    before = guard.read_text(encoding="utf-8")
    repair()
    assert guard.read_text(encoding="utf-8") == before and not (here / ".claude/skills/dd-head-only").exists()


def test_a_missing_part_comes_back_from_ref_not_from_the_clone(here, clone, doctor, repair):
    guard = here / ".daily-dev/hooks/claude/dd-secret-guard.sh"
    released = guard.read_text(encoding="utf-8")
    ahead_commit(clone)
    guard.unlink()
    _, out = doctor()
    assert "hooks.missing" in ids(out)
    repair()
    assert guard.read_text(encoding="utf-8") == released


def test_a_repo_mode_that_disagrees_with_the_remotes_is_a_problem(here, clone, upstream, doctor, tmp_path):  # noqa: F811
    git(clone, "remote", "rename", "origin", "upstream")
    git(clone, "remote", "add", "origin", str(tmp_path / "fork.git"))
    code, out = doctor()
    assert code == 1
    [finding] = [f for f in out["findings"] if f["id"] == "clone.mode"]
    assert finding["fix"] == "user" and "daily-dev repo mode fork" in finding["message"]


def test_a_recorded_fork_on_plain_remotes_is_a_problem(here, clone, doctor):
    rec = load(here / ".daily-dev/config.json")
    rec["repoMode"] = "fork"
    save(here / ".daily-dev/config.json", rec)
    code, out = doctor()
    assert code == 1
    [finding] = [f for f in out["findings"] if f["id"] == "clone.mode"]
    assert finding["fix"] == "user" and "daily-dev repo mode clone" in finding["message"]
    assert "repoMode is fork" in finding["message"], "the recorded mode"
    assert "no upstream remote, as a clone or a source checkout has" in finding["message"], "and what the remotes show"


def test_a_recorded_source_on_fork_remotes_is_a_problem(here, clone, doctor, tmp_path):
    rec = load(here / ".daily-dev/config.json")
    rec["repoMode"] = "source"
    save(here / ".daily-dev/config.json", rec)
    git(clone, "remote", "rename", "origin", "upstream")
    git(clone, "remote", "add", "origin", str(tmp_path / "fork.git"))
    code, out = doctor()
    assert code == 1
    [finding] = [f for f in out["findings"] if f["id"] == "clone.mode"]
    assert finding["fix"] == "user" and "daily-dev repo mode fork" in finding["message"]
    assert "repoMode is source" in finding["message"], "the recorded mode"
    assert "a fork's remotes, origin and upstream" in finding["message"], "and what the remotes show"


def test_the_mode_switch_named_by_the_finding_fixes_it(here, clone, upstream, doctor, run, tmp_path):  # noqa: F811
    git(clone, "remote", "rename", "origin", "upstream")
    git(clone, "remote", "add", "origin", str(tmp_path / "fork.git"))
    result = run("repo", "mode", "fork", "--json")
    assert result.exit_code == 0, result.stdout
    assert load(here / ".daily-dev/config.json")["repoMode"] == "fork"
    _, out = doctor()
    assert "clone.mode" not in ids(out)


def test_a_ref_the_clone_lacks_puts_back_nothing_and_other_fixes_still_run(here, doctor, repair):
    rec = load(here / ".daily-dev/config.json")
    rec["claude"]["ref"] = "1" * 40
    save(here / ".daily-dev/config.json", rec)
    shutil.rmtree(here / ".claude/skills/dd-help")
    shutil.rmtree(here / ".agents/skills/dd-help")
    (here / ".config/git/ignore").write_text("", encoding="utf-8")
    _, out = doctor()
    [behind] = [f for f in out["findings"] if f["id"] == "update.behind" and f["install"].startswith("Claude")]
    assert behind["fix"] == "update" and "puts back nothing" in behind["message"]
    _, fixed = repair()
    [pointer] = [f for f in fixed["findings"] if f["id"] == "update.behind" and f["install"].startswith("Claude")]
    assert pointer["fix"] == "update" and "daily-dev update" in pointer["message"], "repair names update itself"
    assert not (here / ".claude/skills/dd-help").exists(), "nothing of that install is put back"
    assert (here / ".agents/skills/dd-help/SKILL.md").is_file()
    assert ".daily-dev/" in (here / ".config/git/ignore").read_text(encoding="utf-8")


def test_an_ahead_install_gets_the_files_of_a_feature_it_accepted(here, clone, install, update, push, doctor, repair):  # noqa: F811
    off = {**FULL, "claude.secretProtection": "skip"}
    code, out = install("--edition", "claude", "--scope", "user", "--yes", "--reconfigure", answers=off)
    assert code == 0, out
    ahead = push(lambda w: (w / "NEWS").write_text("later\n", encoding="utf-8"), "unreleased", tag=None)
    code, out = update("--yes", "--to", ahead)
    assert code == 0, out
    rec = load(here / ".daily-dev/config.json")
    del rec["claude"]["secretProtection"]  # as a record from before the offer
    rec["claude"]["configVersion"] = 6
    save(here / ".daily-dev/config.json", rec)
    code, out = update("--yes", answers={"claude.secretProtection": "hooks"})
    assert code == 0, out
    assert out["targets"][0]["status"] == "ahead"
    assert load(here / ".daily-dev/config.json")["claude"]["secretProtection"]["enabled"] is True
    guard = here / ".daily-dev/hooks/claude/dd-secret-guard.sh"
    assert not guard.exists(), "the ahead install keeps its files"
    _, out = doctor()
    assert "hooks.missing" in ids(out)
    repair()
    assert guard.is_file()
    hooks = load(here / ".claude/settings.json")["hooks"]
    assert str(guard) in commands(hooks, "PreToolUse")
    assert load(here / ".daily-dev/config.json")["claude"]["ref"] == ahead


# A Repository install committed with the repository, which a teammate updates


@pytest.fixture
def team(home, clone, upstream, install, machine, tmp_path, monkeypatch):  # noqa: F811
    root = make_repo(tmp_path / "team")
    answers = {**FULL, "claude.skillsTracked": "commit", "claude.instructions": "CLAUDE.md"}
    args = ("--edition", "claude", "--scope", "repository", "--root", str(root), "--yes")
    code, out = install(*args, answers=answers)
    assert code == 0, out
    monkeypatch.chdir(root)
    return root


def teammate_updates(clone: Path, root: Path, publish_release) -> str:
    """A newer release changes a skill and a hook; a teammate's update commits its files, which this checkout pulls."""

    def change(work: Path) -> None:
        with (work / "claude/skills/dd-help/SKILL.md").open("a", encoding="utf-8") as f:
            f.write("\nreleased later\n")
        with (work / "claude/hooks/dd-secret-guard.sh").open("a", encoding="utf-8") as f:
            f.write("# released later\n")

    release = publish_release(change, "release")
    git(
        clone,
        "fetch",
        "-q",
        "origin",
        "+refs/heads/main:refs/remotes/origin/main",
        "+refs/tags/v*:refs/daily-dev/tags/v*",
    )
    for path in ("claude/skills/dd-help/SKILL.md", "claude/hooks/dd-secret-guard.sh"):
        dest = root / ".claude" / path.split("/", 1)[1]
        dest.write_text(git(clone, "show", f"{release}:{path}") + "\n", encoding="utf-8")
    return release


def test_a_committed_install_updated_elsewhere_is_a_note_and_update_adopts_it(
    team,
    home,
    clone,
    push,  # noqa: F811
    doctor,
    repair,
    update,  # noqa: F811
):
    record = next((home / ".daily-dev/projects").glob("*.json"))
    old = load(record)["claude"]["ref"]
    release = teammate_updates(clone, team, push)
    skill = team / ".claude/skills/dd-help/SKILL.md"
    script = team / ".claude/hooks/dd-secret-guard.sh"
    pulled = (skill.read_text(encoding="utf-8"), script.read_text(encoding="utf-8"))
    code, out = doctor()
    [note] = [f for f in out["findings"] if f["id"] == "update.elsewhere"]
    assert note["severity"] == "note" and note["fix"] == "update" and "v0.1.1" in note["message"]
    assert not {"skills.missing", "hooks.missing"} & set(ids(out)) and "skills.differ" not in ids(out, "note")
    repair()
    assert (skill.read_text(encoding="utf-8"), script.read_text(encoding="utf-8")) == pulled, "never older files"
    assert load(record)["claude"]["ref"] == old
    code, out = update("--yes")
    assert code == 0, out
    assert out["targets"][0]["adopted"] == "v0.1.1"
    assert load(record)["claude"]["ref"] == release
    assert (skill.read_text(encoding="utf-8"), script.read_text(encoding="utf-8")) == pulled
    _, out = doctor()
    assert "update.elsewhere" not in ids(out, "note")


def trees(home: Path) -> set[str]:
    folder = home / ".daily-dev/trees"
    return {p.name for p in folder.iterdir()} if folder.is_dir() else set()


def test_a_customized_skill_does_not_hide_an_update_made_elsewhere(team, home, clone, push, doctor, repair):  # noqa: F811
    mine = team / ".claude/skills/dd-config/SKILL.md"
    mine.write_text(mine.read_text(encoding="utf-8") + "\nmine\n", encoding="utf-8")
    teammate_updates(clone, team, push)
    script = team / ".claude/hooks/dd-secret-guard.sh"
    pulled = script.read_text(encoding="utf-8")
    later = push(lambda w: (w / "NEWS").write_text("later\n", encoding="utf-8"), "a later release")
    git(
        clone,
        "fetch",
        "-q",
        "origin",
        "+refs/heads/main:refs/remotes/origin/main",
        "+refs/tags/v*:refs/daily-dev/tags/v*",
    )
    before = trees(home)
    _, out = doctor()
    [note] = [f for f in out["findings"] if f["id"] == "update.elsewhere"]
    assert "v0.1.1" in note["message"] and "hooks.missing" not in ids(out)
    repair()
    doctor()
    assert script.read_text(encoding="utf-8") == pulled, "repair never puts the older hook script back"
    assert mine.read_text(encoding="utf-8").endswith("mine\n")
    assert later not in trees(home) and len(trees(home) - before) <= 1, "only the matched release's tree is read"


def test_install_refuses_an_install_updated_elsewhere_and_points_to_update(team, home, clone, push, install):  # noqa: F811
    def drop(work: Path) -> None:
        shutil.rmtree(work / "claude/skills/dd-config")

    push(drop, "drop dd-config")
    git(
        clone,
        "fetch",
        "-q",
        "origin",
        "+refs/heads/main:refs/remotes/origin/main",
        "+refs/tags/v*:refs/daily-dev/tags/v*",
    )
    shutil.rmtree(team / ".claude/skills/dd-config")  # the teammate's update, committed and pulled
    args = ("--edition", "claude", "--scope", "repository", "--root", str(team), "--yes")
    code, out = install(*args, answers={**FULL, "claude.skillsTracked": "commit", "claude.instructions": "CLAUDE.md"})
    assert (
        code == 3 and "daily-dev update" in out["problems"][0]["message"] and "v0.1.1" in out["problems"][0]["message"]
    )
    assert not (team / ".claude/skills/dd-config").exists(), "a skill the newer release removed stays removed"


def test_a_switch_that_still_disagrees_with_the_remotes_refuses(here, clone, run, tmp_path):
    git(clone, "remote", "rename", "origin", "upstream")
    git(clone, "remote", "add", "origin", str(tmp_path / "fork.git"))
    result = run("repo", "mode", "source", "--json")
    assert result.exit_code == 3 and "repo mode fork" in result.stdout, result.stdout
    assert load(here / ".daily-dev/config.json")["repoMode"] == "clone"


def test_uninstall_prunes_the_source_trees_only_it_read(here, clone, run, tmp_path):
    [tree] = trees(here)
    result = run("uninstall", "--edition", "claude", "--scope", "user", "--yes", "--json")
    assert result.exit_code == 0, result.stdout
    assert trees(here) == {tree}, "the Codex install still reads it"
    result = run("uninstall", "--edition", "codex", "--scope", "user", "--yes", "--json")
    assert result.exit_code == 0, result.stdout
    assert trees(here) == set()
