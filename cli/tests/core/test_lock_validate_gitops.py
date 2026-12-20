import subprocess
import sys

import pytest

from daily_dev.core import gitops, validate
from daily_dev.core.lock import LockBusy, write_lock
from tests.fixtures import git, make_repo


def test_the_lock_is_exclusive_and_names_the_holder(home):
    holder = subprocess.Popen(
        [
            sys.executable,
            "-c",
            (
                "import time; from daily_dev.core.lock import write_lock\n"
                "with write_lock():\n    print('held', flush=True); time.sleep(30)"
            ),
        ],
        stdout=subprocess.PIPE,
        text=True,
    )
    try:
        assert holder.stdout is not None
        assert holder.stdout.readline().strip() == "held"
        with pytest.raises(LockBusy, match=f"pid {holder.pid}"), write_lock(home):
            pass
    finally:
        holder.kill()
        holder.wait()
    with write_lock(home):
        assert (home / ".daily-dev" / ".lock").exists()


def test_skill_names():
    assert validate.skill_name("dd-alpha", {"dd-alpha"}) == "dd-alpha"
    for bad in ("alpha", "dd-Alpha", "dd-a/../b", "--dd-a"):
        with pytest.raises(validate.InvalidInput):
            validate.skill_name(bad, {bad})
    with pytest.raises(validate.InvalidInput, match="no skill named"):
        validate.skill_name("dd-gone", {"dd-alpha"})


@pytest.mark.parametrize("url", ["https://github.com/o/r.git", "ssh://git@host/o/r", "git@github.com:o/r.git"])
def test_good_remote_urls(url):
    assert validate.remote_url(url) == url


@pytest.mark.parametrize("url", ["file:///tmp/r", "--upload-pack=x", "https://", "git@host", "https://a b", "ext::sh"])
def test_bad_remote_urls(url):
    with pytest.raises(validate.InvalidInput):
        validate.remote_url(url)


def test_branch_names(tmp_path):
    assert validate.branch_name("feat/x", tmp_path) == "feat/x"
    for bad in ("-x", "a..b", "a b", "a~1"):
        with pytest.raises(validate.InvalidInput):
            validate.branch_name(bad, tmp_path)


def test_gitops_against_a_local_remote(home, tmp_path):
    upstream = make_repo(tmp_path / "upstream")
    git(upstream, "branch", "-m", "trunk")
    clone = tmp_path / "clone"
    git(tmp_path, "clone", "-q", str(upstream), str(clone))
    assert gitops.default_branch(clone, "origin") == "trunk"
    assert gitops.default_branch(clone, "nowhere") is None
    assert gitops.head(clone) == gitops.head(upstream)
    (upstream / "new").write_text("x", encoding="utf-8")
    git(upstream, "add", "new")
    git(upstream, "commit", "-q", "-m", "new")
    gitops.fetch(clone, "origin")
    gitops.pull(clone, "origin", "trunk")
    assert gitops.head(clone) == gitops.head(upstream)
    git(clone, "config", "user.email", "t@example.invalid")
    git(clone, "config", "user.name", "T")
    git(clone, "checkout", "-q", "-b", "side")
    gitops.push(clone, "origin", "side")
    assert gitops.head(upstream, "side") == gitops.head(clone)
    (clone / ".gitignore").write_text("ignored\n", encoding="utf-8")
    assert gitops.is_ignored(clone, "ignored")
    assert not gitops.is_ignored(clone, "new")
    assert gitops.ls_files(clone, "new") == ["new"]
    assert gitops.ls_files(clone, "missing") == []
    with pytest.raises(gitops.GitError):
        gitops.head(clone, "no-such-ref")
    assert gitops.toplevel(tmp_path) is None
    assert gitops.main_checkout(clone) == clone


def test_main_checkout_maps_a_linked_worktree_to_the_main_one(tmp_path):
    repo = make_repo(tmp_path / "repo")
    git(repo, "worktree", "add", "-q", "-b", "side", str(tmp_path / "side"))
    side = gitops.toplevel(tmp_path / "side")
    assert side is not None
    assert gitops.main_checkout(side) == repo
    assert gitops.main_checkout(repo) == repo


@pytest.mark.parametrize("bare_name", ["repo.git", "box/.git"])
def test_a_bare_repository_maps_every_worktree_to_itself(tmp_path, bare_name):
    source = make_repo(tmp_path / "source")
    git(source, "branch", "side")
    git(source, "branch", "first")
    bare = tmp_path / bare_name
    bare.parent.mkdir(parents=True, exist_ok=True)
    git(tmp_path, "clone", "-q", "--bare", str(source), str(bare))
    git(bare, "worktree", "add", "-q", str(bare.parent / "a"), "main")
    git(bare, "worktree", "add", "-q", str(bare.parent / "b"), "side")
    # Added last but sorting first by name: no worktree's root may move.
    git(bare, "worktree", "add", "-q", str(bare.parent / "0first"), "first")
    for name in ("a", "b", "0first"):
        root = gitops.toplevel(bare.parent / name)
        assert root is not None
        assert gitops.main_checkout(root) == root


def test_the_lock_never_follows_a_symlink(home, tmp_path):
    victim = tmp_path / "victim"
    victim.write_text("keep", encoding="utf-8")
    (home / ".daily-dev").mkdir()
    (home / ".daily-dev" / ".lock").symlink_to(victim)
    with pytest.raises(OSError), write_lock(home):
        pass
    assert victim.read_text(encoding="utf-8") == "keep"


@pytest.mark.parametrize("url", ["ssh://-oProxyCommand=x/r", "git@-oProxyCommand=x:r", "https:///path"])
def test_hosts_that_look_like_options_are_refused(url):
    with pytest.raises(validate.InvalidInput):
        validate.remote_url(url)
