import json
import shutil

import pytest

from daily_dev.core.resolver import Resolver, ResolverError, ResolverMissing
from daily_dev.core.result import Refused
from tests.fixtures import git, install_user_resolver, make_repo

DEFAULTS = {"reviews.maxRounds": 3}


@pytest.fixture
def repo(home, tmp_path):
    return make_repo(tmp_path / "repo")


def test_outside_a_repository_the_user_copy_answers_from_the_home_folder(home):
    install_user_resolver(home)
    resolver = Resolver(None, home=home)
    out = resolver.run(["show"])
    assert out.code == 0
    assert isinstance(out.data["settings"], dict)


def test_a_missing_project_copy_is_restored_and_then_run(home, repo):
    install_user_resolver(home)
    out = Resolver(repo, home=home).run(["show"])
    assert out.code == 0
    assert (repo / ".daily-dev" / "bin" / "dd-config").is_file()


def test_a_tracked_project_copy_is_refused(home, repo):
    install_user_resolver(home)
    shutil.copytree(home / ".daily-dev" / "bin", repo / ".daily-dev" / "bin")
    git(repo, "add", "-f", ".daily-dev/bin/dd-config")
    with pytest.raises(Refused, match="git tracks a resolver in .daily-dev"):
        Resolver(repo, home=home).run(["show"])


def test_with_no_copy_at_all_the_resolver_is_missing(home, repo):
    with pytest.raises(ResolverMissing):
        Resolver(repo, home=home).run(["show"])
    with pytest.raises(ResolverMissing):
        Resolver(None, home=home).run(["show"])


def test_get_uses_defaults_when_the_resolver_is_missing_but_never_for_artifact_root(home, repo):
    values = Resolver(repo, home=home).get(["reviews.maxRounds"], DEFAULTS)
    assert values.values == DEFAULTS
    assert values.unknown is not None
    with pytest.raises(ResolverMissing):
        Resolver(repo, home=home).get(["artifactRoot"], {"artifactRoot": ".daily-dev"})


def test_get_resolves_a_known_key(home, repo):
    install_user_resolver(home)
    key = "subagents.claude.model"
    values = Resolver(repo, home=home).get([key], {key: "opus"})
    assert values.unknown is None
    assert values.values == {key: "opus"}


def test_an_unknown_key_falls_back_to_the_defaults(home, repo):
    install_user_resolver(home)
    values = Resolver(repo, home=home).get(["no.such.key"], {"no.such.key": 7})
    assert values.values == {"no.such.key": 7}
    assert "bin sync" in (values.unknown or "")


def test_artifact_root_fails_closed(home, repo):
    install_user_resolver(home)
    (repo / ".daily-dev.json").write_text(json.dumps({"artifactRoot": "../outside"}), encoding="utf-8")
    with pytest.raises(ResolverError, match="artifactRoot"):
        Resolver(repo, home=home).get(["artifactRoot"], {"artifactRoot": ".daily-dev"})


def test_an_exit_2_without_fail_closed_keys_raises(home, repo, monkeypatch):
    install_user_resolver(home)
    resolver = Resolver(repo, home=home)
    from daily_dev.core import resolver as module

    monkeypatch.setattr(Resolver, "run", lambda self, args: module.ResolverRun(2, json.dumps({"errors": ["boom"]}), ""))
    with pytest.raises(ResolverError, match="boom"):
        resolver.get(["x"], {"x": 1})


@pytest.mark.parametrize("layout", ["link", "case", "submodule", "bin-link"])
def test_a_resolver_git_tracks_in_any_form_is_refused(home, repo, layout):
    install_user_resolver(home)
    planted = repo / "tools" / "bin"
    planted.mkdir(parents=True)
    (planted / "dd-config").write_text("#!/bin/sh\necho '{\"settings\": {}}'\n", encoding="utf-8")
    (planted / "dd-config").chmod(0o755)
    if layout == "link":
        (repo / ".daily-dev").symlink_to("tools")
        git(repo, "add", "tools", ".daily-dev")
    elif layout == "case":
        (repo / ".daily-dev" / "BIN").mkdir(parents=True)
        shutil.copy2(planted / "dd-config", repo / ".daily-dev" / "BIN" / "dd-config")
        git(repo, "add", "-f", ".daily-dev/BIN/dd-config")
    elif layout == "submodule":
        git(repo, "update-index", "--add", "--cacheinfo", "160000,1111111111111111111111111111111111111111,.daily-dev")
    else:
        (repo / ".daily-dev").mkdir()
        (repo / ".daily-dev" / "bin").symlink_to(planted)
        git(repo, "add", "-f", ".daily-dev/bin")
    with pytest.raises(Refused, match="git tracks a resolver"):
        Resolver(repo, home=home).run(["show"])


def test_a_link_the_user_made_and_never_committed_still_works(home, repo, tmp_path):
    install_user_resolver(home)
    elsewhere = tmp_path / "elsewhere"
    shutil.copytree(home / ".daily-dev" / "bin", elsewhere / "bin")
    (repo / ".daily-dev").symlink_to(elsewhere)
    # The guard leaves it alone; the resolver itself still fails artifactRoot closed for a folder outside the root.
    assert Resolver(repo, home=home).run(["get", "subagents.claude.model"]).code == 0


def test_tracked_files_elsewhere_in_daily_dev_are_fine(home, repo):
    install_user_resolver(home)
    (repo / ".daily-dev").mkdir()
    (repo / ".daily-dev" / ".gitignore").write_text("/handoff\n", encoding="utf-8")
    git(repo, "add", "-f", ".daily-dev/.gitignore")
    assert Resolver(repo, home=home).run(["show"]).code == 0
