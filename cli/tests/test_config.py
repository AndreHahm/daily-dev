"""``daily-dev config``: every subcommand runs the resolver and reports what it printed."""

import json
import shutil

import pytest

from tests.fixtures import git, install_user_resolver, make_repo

MCP = "mcpServers.context7.enabled"


@pytest.fixture
def repo(home, tmp_path):
    install_user_resolver(home)
    return make_repo(tmp_path / "repo")


@pytest.fixture
def config(run, repo):
    """Run ``daily-dev config`` against the scratch repository, and return the exit code and the envelope."""

    def call(*args: str, root=repo):
        result = run("config", *args, "--root", str(root), "--json")
        return result.exit_code, json.loads(result.stdout)

    return call


def confirm_team(tmp_path):
    answers = tmp_path / "answers.json"
    answers.write_text(json.dumps({"config.teamWrite": "write"}), encoding="utf-8")
    return ["--answers", str(answers), "--confirm-user-answers"]


def test_get_reports_each_value_and_its_layer(config):
    code, out = config("get", "peerReview.mode", "subagents.claude.model")
    assert code == 0
    assert out["settings"]["peerReview.mode"] == {"value": "auto", "source": "default"}
    assert set(out["settings"]) == {"peerReview.mode", "subagents.claude.model"}


def test_an_unknown_key_is_a_usage_error_with_the_resolvers_message(config):
    code, out = config("get", "no.such.key")
    assert code == 2
    assert out["problems"][0]["code"] == "usage"
    assert "unknown setting no.such.key" in out["problems"][0]["message"]


def test_show_lists_every_setting_with_the_skills_that_read_it(config):
    code, out = config("show")
    assert code == 0
    assert "usedBy" in out["settings"]["artifactRoot"]
    assert len(out["settings"]) > 10


def test_set_writes_the_user_layer_and_reads_the_value_as_json(config, home):
    code, out = config("set", "commands.devServerPort", "3000", "--layer", "user")
    assert code == 0
    assert out["changes"] == [
        {"file": str(home / ".daily-dev" / "config.json"), "key": "commands.devServerPort", "action": "changed"}
    ]
    assert (out["value"], out["source"]) == (3000, "user")
    stored = json.loads((home / ".daily-dev" / "config.json").read_text(encoding="utf-8"))
    assert stored["settings"]["commands"]["devServerPort"] == 3000


def test_set_writes_the_local_layer_of_the_main_checkout(config, repo):
    code, out = config("set", "peerReview.mode", "off", "--layer", "local")
    assert code == 0
    assert out["source"] == "local"
    stored = json.loads((repo / ".daily-dev" / "config.local.json").read_text(encoding="utf-8"))
    assert stored["peerReview"]["mode"] == "off"


def test_a_team_write_is_confirmed_first_and_named_for_commit(config, repo, tmp_path):
    code, out = config("set", "peerReview.mode", "off", "--layer", "team", *confirm_team(tmp_path))
    assert code == 0
    assert out["source"] == "team"
    assert any("Commit" in note and ".daily-dev.json" in note for note in out["notes"])
    assert json.loads((repo / ".daily-dev.json").read_text(encoding="utf-8"))["peerReview"]["mode"] == "off"


def test_an_unanswered_team_write_asks_and_writes_nothing(config, repo):
    code, out = config("set", "peerReview.mode", "off", "--layer", "team")
    assert code == 4
    [question] = out["questions"]
    assert question["id"] == "config.teamWrite"
    assert question["userOnly"] is True
    assert str(repo / ".daily-dev.json") in question["text"]
    assert not (repo / ".daily-dev.json").exists()


def test_yes_cancels_a_team_write_and_an_answers_file_needs_confirmation(config, repo, tmp_path):
    code, out = config("set", "peerReview.mode", "off", "--layer", "team", "--yes")
    assert code == 0
    assert out["notes"] == ["Cancelled; nothing changed."]
    answers = tmp_path / "answers.json"
    answers.write_text(json.dumps({"config.teamWrite": "write"}), encoding="utf-8")
    code, out = config("set", "peerReview.mode", "off", "--layer", "team", "--answers", str(answers))
    assert code == 4
    assert any("--confirm-user-answers" in w for w in out["warnings"])
    assert not (repo / ".daily-dev.json").exists()


@pytest.mark.parametrize(
    ("key", "value", "layer", "message"),
    [
        ("artifactRoot", "docs", "user", "can only be set in the team layer"),
        (MCP, "true", "local", "can only be set in the team or user layer"),
        ("peerReview.mode", "sometimes", "user", "peerReview.mode"),
    ],
)
def test_the_resolvers_refusals_surface_as_usage_errors(config, key, value, layer, message):
    code, out = config("set", key, value, "--layer", layer)
    assert code == 2
    assert message in out["problems"][0]["message"]
    assert out["changes"] == []


def test_unset_removes_a_value_and_a_missing_one_changes_nothing(config, repo):
    config("set", "peerReview.mode", "off", "--layer", "local")
    code, out = config("unset", "peerReview.mode", "--layer", "local")
    assert code == 0
    assert out["changes"][0]["action"] == "removed"
    assert out["source"] == "default"
    code, out = config("unset", "peerReview.mode", "--layer", "local")
    assert code == 0
    assert out["changes"] == []
    assert out["notes"] == ["peerReview.mode is not set in the local layer; nothing changed."]


def test_a_higher_layer_that_still_overrides_the_new_value_is_named(config):
    config("set", "peerReview.mode", "off", "--layer", "local")
    code, out = config("set", "peerReview.mode", "auto", "--layer", "user")
    assert code == 0
    assert out["source"] == "local"
    assert any("The local layer still overrides it" in note for note in out["notes"])


def test_a_tracked_project_copy_is_refused(config, home, repo):
    shutil.copytree(home / ".daily-dev" / "bin", repo / ".daily-dev" / "bin")
    git(repo, "add", "-f", ".daily-dev/bin/dd-config")
    code, out = config("get", "peerReview.mode")
    assert code == 3
    assert "git tracks a resolver in .daily-dev" in out["problems"][0]["message"]


def test_a_missing_resolver_is_a_problem(config, home):
    shutil.rmtree(home / ".daily-dev" / "bin")
    code, out = config("show")
    assert code == 1
    assert out["problems"][0]["code"] == "resolver-missing"


def test_validate_reports_each_invalid_value_in_any_layer(config, repo):
    assert config("validate")[0] == 0
    (repo / ".daily-dev.json").write_text(json.dumps({"peerReview": {"mode": "sometimes"}}), encoding="utf-8")
    code, out = config("validate")
    assert code == 1
    assert out["problems"][0]["code"] == "invalid-setting"
    assert ".daily-dev.json" in out["problems"][0]["message"]


def test_example_lists_every_setting_with_its_default(config):
    code, out = config("example")
    assert code == 0
    assert out["example"]["peerReview"]["mode"] == "auto"


def test_outside_a_repository_the_user_layer_still_works(run, home, tmp_path, monkeypatch):
    install_user_resolver(home)
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    monkeypatch.chdir(elsewhere)
    result = run("config", "set", "peerReview.mode", "off", "--layer", "user", "--json")
    assert result.exit_code == 0, result.stdout
    assert json.loads(result.stdout)["source"] == "user"
    result = run("config", "set", "peerReview.mode", "off", "--layer", "local", "--json")
    assert result.exit_code == 2
    result = run("config", "get", "peerReview.mode", "--root", str(elsewhere), "--json")
    assert result.exit_code == 3
    assert "not a git repository" in json.loads(result.stdout)["problems"][0]["message"]


def test_the_text_report_shows_values_and_their_layers(run, repo):
    result = run("config", "get", "peerReview.mode", "--root", str(repo))
    assert result.exit_code == 0
    assert result.stdout.strip() == 'peerReview.mode = "auto" (default)'


def test_a_json_help_request_describes_a_config_subcommand(run):
    payload = json.loads(run("config", "set", "--json", "--help").stdout)
    assert payload["help"]["command"] == "daily-dev config set"
    assert "--layer" in [name for option in payload["help"]["options"] for name in option["names"]]


def test_the_text_reports_of_show_validate_and_example(run, repo):
    run("config", "set", "peerReview.mode", "off", "--layer", "local", "--root", str(repo))
    shown = run("config", "show", "--root", str(repo)).stdout
    assert 'peerReview.mode = "off" (local)' in shown
    assert "at the default; --json lists every setting." in shown
    assert run("config", "validate", "--root", str(repo)).stdout.strip() == "Every layer's settings are valid."
    assert json.loads(run("config", "example", "--root", str(repo)).stdout)["peerReview"]["mode"] == "auto"


def test_a_home_folder_that_is_a_repository_is_never_read_as_one(run, home, tmp_path, monkeypatch):
    install_user_resolver(home)
    make_repo(home)
    (home / ".daily-dev.json").write_text(json.dumps({"peerReview": {"mode": "off"}}), encoding="utf-8")
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    monkeypatch.chdir(elsewhere)
    out = json.loads(run("config", "get", "peerReview.mode", "--json").stdout)
    assert out["settings"]["peerReview.mode"]["source"] == "default"
    result = run("config", "set", "peerReview.mode", "off", "--layer", "local", "--json")
    assert result.exit_code == 2
    assert "the local layer needs a git repository" in json.loads(result.stdout)["problems"][0]["message"]
    assert not (home / ".daily-dev" / "config.local.json").exists()


def test_an_answers_file_that_is_not_an_object_is_a_usage_error(config, tmp_path):
    answers = tmp_path / "answers.json"
    answers.write_text("[]", encoding="utf-8")
    code, out = config("set", "peerReview.mode", "off", "--layer", "team", "--answers", str(answers))
    assert code == 2
    assert out["problems"][0]["code"] == "usage"


def test_a_cancel_answer_and_the_ignored_answer_warning_reach_the_report(config, repo, tmp_path):
    answers = tmp_path / "answers.json"
    answers.write_text(json.dumps({"config.teamWrite": "cancel"}), encoding="utf-8")
    code, out = config(
        "set", "peerReview.mode", "off", "--layer", "team", "--answers", str(answers), "--confirm-user-answers"
    )
    assert (code, out["notes"]) == (0, ["Cancelled; nothing changed."])
    answers.write_text(json.dumps({"config.teamWrite": "write"}), encoding="utf-8")
    code, out = config("set", "peerReview.mode", "off", "--layer", "team", "--answers", str(answers), "--yes")
    assert code == 0
    assert any("--confirm-user-answers" in w for w in out["warnings"])
    assert not (repo / ".daily-dev.json").exists()


def test_a_team_write_reports_each_resolver_warning_once(config, repo, tmp_path):
    (repo / ".daily-dev.json").write_text(json.dumps({"bogus": 1}), encoding="utf-8")
    code, out = config("set", "peerReview.mode", "off", "--layer", "team", *confirm_team(tmp_path))
    assert code == 0
    bogus = [w for w in out["warnings"] if "bogus" in w]
    assert len(bogus) == 1


def test_an_unusable_fail_closed_value_is_a_problem(config, repo):
    (repo / ".daily-dev.json").write_text(json.dumps({"artifactRoot": "/elsewhere"}), encoding="utf-8")
    code, out = config("get", "artifactRoot")
    assert code == 1
    assert out["problems"][0]["code"] == "setting-error"


def test_a_restored_project_copy_that_git_does_not_ignore_is_a_warning(config, repo):
    # A hand-edited line that re-includes the copy stays: the sync finds /bin/ there and removes no line.
    (repo / ".daily-dev").mkdir(exist_ok=True)
    (repo / ".daily-dev" / ".gitignore").write_text("/bin/\n!/bin/\n", encoding="utf-8")
    code, out = config("get", "peerReview.mode")
    assert code == 0
    assert (repo / ".daily-dev" / "bin" / "dd-config").is_file()
    assert any("git does not ignore" in w for w in out["warnings"])
    (repo / ".git" / "info" / "exclude").write_text(".daily-dev\n", encoding="utf-8")
    shutil.rmtree(repo / ".daily-dev" / "bin")
    code, out = config("get", "peerReview.mode")
    assert (code, out["warnings"]) == (0, [])


def test_a_linked_worktree_writes_the_main_checkouts_local_layer(config, repo, tmp_path):
    worktree = tmp_path / "worktree"
    git(repo, "worktree", "add", "-q", str(worktree))
    code, _ = config("set", "peerReview.mode", "off", "--layer", "local", root=worktree)
    assert code == 0
    assert (repo / ".daily-dev" / "config.local.json").is_file()
    assert config("get", "peerReview.mode")[1]["settings"]["peerReview.mode"]["source"] == "local"


def test_a_value_that_starts_with_a_dash_goes_after_the_separator(run, repo, home):
    result = run(
        "config", "set", "--layer", "user", "--root", str(repo), "--json", "--", "commands.testSingle", "-k {target}"
    )
    assert result.exit_code == 0, result.stdout
    assert json.loads(result.stdout)["value"] == "-k {target}"


@pytest.mark.parametrize("layer", ["user", "local", "team"])
def test_set_dry_run_writes_no_layer_file_and_lists_the_change(config, home, repo, tmp_path, layer):
    files = {
        "user": home / ".daily-dev" / "config.json",
        "local": repo / ".daily-dev" / "config.local.json",
        "team": repo / ".daily-dev.json",
    }
    extra = confirm_team(tmp_path) if layer == "team" else []
    code, out = config("set", "peerReview.mode", "off", "--layer", layer, "--dry-run", *extra)
    assert code == 0, out
    assert out["dryRun"] is True
    assert out["changes"] == [{"file": str(files[layer]), "key": "peerReview.mode", "action": "changed"}]
    assert (out["value"], out["source"]) == ("off", layer), "the value in effect after the write"
    assert not any(path.exists() for path in files.values())


def test_a_team_dry_run_still_asks_first(config, repo):
    code, out = config("set", "peerReview.mode", "off", "--layer", "team", "--dry-run")
    assert code == 4 and out["questions"][0]["id"] == "config.teamWrite"
    assert not (repo / ".daily-dev.json").exists()


def test_set_dry_run_still_refuses_an_invalid_value_or_key(config, home):
    code, out = config("set", "peerReview.mode", "sometimes", "--layer", "user", "--dry-run")
    assert code == 2 and "peerReview.mode" in out["problems"][0]["message"]
    code, out = config("set", "no.such.key", "1", "--layer", "user", "--dry-run")
    assert code == 2 and "unknown setting" in out["problems"][0]["message"]
    assert not (home / ".daily-dev" / "config.json").exists()


def test_unset_dry_run_leaves_the_layer_file_as_it_is(config, home):
    code, _ = config("set", "commands.devServerPort", "3000", "--layer", "user")
    assert code == 0
    path = home / ".daily-dev" / "config.json"
    before = path.read_bytes()
    code, out = config("unset", "commands.devServerPort", "--layer", "user", "--dry-run")
    assert code == 0, out
    assert out["changes"] == [{"file": str(path), "key": "commands.devServerPort", "action": "removed"}]
    assert out["source"] == "default" and path.read_bytes() == before
    code, out = config("unset", "peerReview.mode", "--layer", "user", "--dry-run")
    assert code == 0 and out["changes"] == [] and path.read_bytes() == before


def test_a_dry_run_checks_artifact_root_against_the_real_repository(config, repo, tmp_path):
    (repo / "notes").write_text("a file, not a folder\n", encoding="utf-8")
    code, out = config("set", "artifactRoot", "notes", "--layer", "team", "--dry-run", *confirm_team(tmp_path))
    assert code == 2 and "names a file, not a folder" in out["problems"][0]["message"], out
    (repo / "docs").mkdir()
    code, out = config("set", "artifactRoot", "docs", "--layer", "team", "--dry-run", *confirm_team(tmp_path))
    assert code == 0, out
    assert (out["value"], out["source"]) == ("docs", "team")
    assert not (repo / ".daily-dev.json").exists()


def test_a_dry_run_never_restores_the_project_copy(config, repo):
    code, out = config("set", "peerReview.mode", "off", "--layer", "local", "--dry-run")
    assert code == 0, out
    assert not (repo / ".daily-dev").exists(), "neither the project copy nor the local layer"


def test_a_dry_run_names_a_copy_from_before_its_flag(config, repo):
    folder = repo / ".daily-dev" / "bin"
    folder.mkdir(parents=True)
    old = folder / "dd-config"
    old.write_text(
        "#!/bin/sh\necho 'dd-config: usage: dd-config set KEY VALUE --layer LAYER' >&2\nexit 1\n", encoding="utf-8"
    )
    old.chmod(0o755)
    code, out = config("set", "peerReview.mode", "off", "--layer", "local", "--dry-run")
    assert code == 2 and "predates its --dry-run flag" in out["problems"][0]["message"], out
    assert "bin sync" in out["problems"][0]["message"]


def test_a_team_dry_run_asks_and_writes_nothing_in_the_repository(config, repo, tmp_path):
    code, out = config("set", "peerReview.mode", "off", "--layer", "team", "--dry-run")
    assert code == 4 and out["questions"][0]["id"] == "config.teamWrite", out
    assert not (repo / ".daily-dev").exists(), "the question's read restores no project copy"
    code, out = config("set", "peerReview.mode", "off", "--layer", "team", "--dry-run", *confirm_team(tmp_path))
    assert code == 0 and (out["value"], out["source"]) == ("off", "team"), out
    assert not (repo / ".daily-dev").exists() and not (repo / ".daily-dev.json").exists()


INSTALL_RECORD = {
    "repoMode": "fork",
    "oracle": {"chatgptUrl": "https://chatgpt.com/g/x"},
    "cli": {"buildTree": "a" * 40, "buildRef": "b" * 40},
    "claude": {"ref": "c" * 40, "autoMode": "add", "excludeSkills": ["dd-x"], "configVersion": 12},
    "codex": {"ref": "d" * 40, "secretProtection": "enable", "configVersion": 7},
}


def write_install_record(home) -> dict:
    path = home / ".daily-dev" / "config.json"
    path.write_text(json.dumps(INSTALL_RECORD, indent=2) + "\n", encoding="utf-8")
    return INSTALL_RECORD


def test_a_user_layer_write_leaves_the_install_records_as_they_are(config, home):
    write_install_record(home)
    code, out = config("set", "commands.devServerPort", "3000", "--layer", "user")
    assert code == 0, out
    stored = json.loads((home / ".daily-dev" / "config.json").read_text(encoding="utf-8"))
    assert stored.pop("settings") == {"commands": {"devServerPort": 3000}}
    assert stored == INSTALL_RECORD, "repoMode, cli, claude, and codex stay as install wrote them"
    code, out = config("unset", "commands.devServerPort", "--layer", "user")
    assert code == 0, out
    stored = json.loads((home / ".daily-dev" / "config.json").read_text(encoding="utf-8"))
    stored.pop("settings", None)
    assert stored == INSTALL_RECORD


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("claude.autoMode", "skip"),
        ("codex.secretProtection", "skip"),
        ("repoMode", "clone"),
        ("cli.buildRef", "x"),
        ("oracle.chatgptUrl", "x"),
        ("oracle", "x"),
    ],
)
@pytest.mark.parametrize("dry_run", [False, True])
def test_an_install_choice_is_refused_with_a_pointer_to_reconfigure(config, home, key, value, dry_run):
    write_install_record(home)
    before = (home / ".daily-dev" / "config.json").read_bytes()
    flags = ["--dry-run"] if dry_run else []
    for argv in (["set", key, value], ["unset", key]):
        code, out = config(*argv, "--layer", "user", *flags)
        assert code == 2 and out["problems"][0]["code"] == "usage", out
        message = out["problems"][0]["message"]
        assert message.startswith(f"unknown setting {key}") and "daily-dev install --reconfigure" in message
        assert out["changes"] == []
    assert (home / ".daily-dev" / "config.json").read_bytes() == before


@pytest.mark.parametrize("key", ["no.such.key", "claudeish.autoMode", "repoModes", "oracleish.x"])
def test_an_unknown_setting_that_is_no_install_choice_gets_no_pointer(config, home, key):
    write_install_record(home)
    before = (home / ".daily-dev" / "config.json").read_bytes()
    for argv in (["set", key, "x", "--layer", "user"], ["get", key]):
        code, out = config(*argv)
        message = out["problems"][0]["message"]
        assert code == 2 and message.startswith(f"unknown setting {key}"), out
        assert "--reconfigure" not in message
        if argv[0] == "get":
            assert "bin sync" in message, "the resolver's own hint stays for a key that is no install choice"
    assert (home / ".daily-dev" / "config.json").read_bytes() == before


@pytest.mark.parametrize("key", ["claude.autoMode", "oracle.chatgptUrl", "repoMode"])
def test_get_of_an_install_choice_points_to_reconfigure(config, home, key):
    write_install_record(home)
    code, out = config("get", "peerReview.mode", key)
    assert code == 2 and out["problems"][0]["code"] == "usage", out
    message = out["problems"][0]["message"]
    assert (
        message == f"unknown setting {key}; install choices change through daily-dev install --reconfigure, not config"
    )
    assert "bin sync" not in message, "only the pointer, not the resolver's refresh hint"


def test_a_setting_that_starts_like_an_install_record_key_gets_no_pointer(config, home):
    write_install_record(home)
    code, out = config("get", "oracleEscalation")
    assert code == 0 and "oracleEscalation" in out["settings"], out
    code, out = config("set", "oracleEscalation", "sometimes", "--layer", "user")
    assert code == 2 and "--reconfigure" not in out["problems"][0]["message"], out
