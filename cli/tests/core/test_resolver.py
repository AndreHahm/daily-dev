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
    with pytest.raises(Refused, match="git tracks .daily-dev/bin/dd-config"):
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


@pytest.mark.parametrize("link", [".daily-dev", ".daily-dev/bin", ".daily-dev/bin/dd-config"])
def test_a_project_copy_behind_a_link_is_refused(home, repo, link):
    install_user_resolver(home)
    planted = repo / "tools" / "bin"
    planted.mkdir(parents=True)
    (planted / "dd-config").write_text("#!/bin/sh\necho '{\"settings\": {}}'\n", encoding="utf-8")
    (planted / "dd-config").chmod(0o755)
    git(repo, "add", "tools")
    path = repo / link
    path.parent.mkdir(parents=True, exist_ok=True)
    target = {
        ".daily-dev": repo / "tools",
        ".daily-dev/bin": planted,
        ".daily-dev/bin/dd-config": planted / "dd-config",
    }
    path.symlink_to(target[link])
    with pytest.raises(Refused, match="symbolic link"):
        Resolver(repo, home=home).run(["show"])
