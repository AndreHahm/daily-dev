"""``doctor --online`` fetches the release tags first; without it, doctor judges against the tags as last fetched."""

import subprocess
from pathlib import Path

import pytest

from tests.doctor.conftest import github, ids
from tests.fixtures import git
from tests.install.conftest import load, save
from tests.update.conftest import push, upstream  # noqa: F401 - the update fixtures, shared


@pytest.fixture
def here(installed, clone, upstream, tmp_path, monkeypatch):  # noqa: F811
    """Both editions in User scope at v0.1.0, run from outside any repository, with the network a local bare repo."""
    github(clone, tmp_path)
    folder = tmp_path / "elsewhere"
    folder.mkdir()
    monkeypatch.chdir(folder)
    return installed


def has_ref(repo: Path, ref: str) -> bool:
    result = subprocess.run(["git", "rev-parse", "--verify", "-q", ref], cwd=repo, capture_output=True, check=False)
    return result.returncode == 0


def later(push) -> str:  # noqa: F811
    return push(lambda w: (w / "NEWS").write_text("later\n", encoding="utf-8"), "a later release")


def test_a_newer_release_is_a_note_only_once_fetched(here, clone, push, doctor):  # noqa: F811
    tracked = git(clone, "rev-parse", "refs/remotes/origin/main")
    commit = later(push)
    code, out = doctor()
    assert code == 0, out["findings"]
    assert "update.release" not in ids(out, "note")
    assert not has_ref(clone, "refs/daily-dev/tags/v0.1.1"), "no fetch without --online"
    assert git(clone, "rev-parse", "refs/remotes/origin/main") == tracked

    code, out = doctor("--online")
    assert code == 0, out["findings"]
    notes = [f for f in out["findings"] if f["id"] == "update.release"]
    assert len(notes) == 2 and {f["install"] for f in notes} == {"Claude Code, User scope", "Codex, User scope"}
    assert all(f["fix"] == "update" and "v0.1.1" in f["message"] and "v0.1.0" in f["message"] for f in notes)
    assert has_ref(clone, "refs/daily-dev/tags/v0.1.1"), "fetched through url.insteadOf from the local bare remote"
    assert git(clone, "rev-parse", "refs/remotes/origin/main") == commit, "with the default branch the tags must be on"
    assert not has_ref(clone, "refs/tags/v0.1.1"), "into the release namespace only; no tag follows the branch"

    # The tags stay fetched, so a later run without --online still reports it.
    _, out = doctor()
    assert "update.release" in ids(out, "note")


def test_a_tag_off_the_default_branch_is_no_newer_release(here, clone, upstream, doctor):  # noqa: F811
    git(upstream, "tag", "v0.2.0", "refs/tags/v0.9.0")  # off main, as a stolen token could push
    _, out = doctor("--online")
    assert has_ref(clone, "refs/daily-dev/tags/v0.2.0"), "the tag was fetched, so the ancestor check decides"
    assert "releases.fetch" not in ids(out, "note")
    assert "update.release" not in ids(out, "note"), out["findings"]


def test_an_unreachable_remote_is_a_note(here, tmp_path, doctor):
    (tmp_path / "github.com/AndreHahm/daily-dev.git").unlink()  # the network is gone
    code, out = doctor("--online")
    assert code == 0, out["findings"]
    [note] = [f for f in out["findings"] if f["id"] == "releases.fetch"]
    assert note["severity"] == "note" and "doctor --online" in note["message"]
    assert "update.release" not in ids(out, "note")


def test_a_moved_tag_is_named(here, clone, upstream, push, doctor):  # noqa: F811
    commit = later(push)
    doctor("--online")
    git(upstream, "tag", "-f", "v0.1.1", f"{commit}^")
    _, out = doctor("--online")
    assert any(f["id"] == "releases.moved" and "v0.1.1" in f["message"] for f in out["findings"])


def test_a_fork_fetches_its_releases_from_upstream_only(here, clone, upstream, push, doctor, tmp_path):  # noqa: F811
    fork = tmp_path / "fork.git"
    git(tmp_path, "clone", "-q", "--bare", str(upstream), str(fork))
    work = tmp_path / "fork-work"
    git(tmp_path, "clone", "-q", str(fork), str(work))
    (work / "MINE").write_text("the fork's own release\n", encoding="utf-8")
    git(work, "add", "MINE")
    git(work, "-c", "user.name=Test", "-c", "user.email=test@example.invalid", "commit", "-q", "-m", "mine")
    git(work, "tag", "v0.5.0")
    git(work, "push", "-q", "origin", "HEAD", "refs/tags/v0.5.0")  # on the fork's own main
    git(clone, "remote", "rename", "origin", "upstream")
    git(clone, "remote", "add", "origin", str(fork))
    config = here / ".daily-dev/config.json"
    rec = load(config)
    rec["repoMode"] = "fork"
    save(config, rec)
    later(push)
    _, out = doctor("--online")
    assert "releases.fetch" not in ids(out, "note"), out["findings"]
    assert has_ref(clone, "refs/daily-dev/tags/v0.1.1") and not has_ref(clone, "refs/daily-dev/tags/v0.5.0")
    notes = [f for f in out["findings"] if f["id"] == "update.release"]
    assert notes and all("v0.1.1" in f["message"] for f in notes)


def test_a_remote_that_is_not_upstream_is_not_fetched_from(here, clone, push, doctor):  # noqa: F811
    later(push)
    git(clone, "remote", "set-url", "origin", "https://github.com/someone/else.git")
    _, out = doctor("--online")
    assert "clone.remote" in ids(out)
    [note] = [f for f in out["findings"] if f["id"] == "releases.fetch"]
    assert "not Daily-Dev's upstream remote" in note["message"]
    assert not has_ref(clone, "refs/daily-dev/tags/v0.1.1")


def test_a_clone_past_the_install_says_update_moves_only_to_releases(here, clone, doctor):
    (clone / "NEWS").write_text("ahead\n", encoding="utf-8")
    git(clone, "add", "NEWS")
    git(clone, "commit", "-q", "-m", "ahead")
    _, out = doctor()
    notes = [f for f in out["findings"] if f["id"] == "update.behind"]
    assert len(notes) == 2
    assert all(
        "1 commit past the install's ref" in f["message"] and "only to a newer release" in f["message"] for f in notes
    )
    assert all(f["fix"] == "none" for f in notes), "with no newer release, there is no update to run"
    code, out = doctor()
    assert code == 0


def test_with_a_newer_release_only_the_release_note_points_to_update(here, clone, push, doctor):  # noqa: F811
    later(push)
    doctor("--online")
    git(clone, "merge", "-q", "--ff-only", "origin/main")
    _, out = doctor()
    behind = [f for f in out["findings"] if f["id"] == "update.behind"]
    released = [f for f in out["findings"] if f["id"] == "update.release"]
    assert len(behind) == 2 and all(f["fix"] == "none" for f in behind), behind
    assert len(released) == 2 and all(f["fix"] == "update" for f in released), released
