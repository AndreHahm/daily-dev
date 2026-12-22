"""doctor and repair: a clean install has no problem, and each broken state is found and, where safe, repaired."""

import json
import shutil

import pytest

from daily_dev.update import state
from tests.doctor.conftest import FULL, ids, point_at_upstream
from tests.fixtures import git, make_repo
from tests.install.conftest import load, save


@pytest.fixture
def here(installed, tmp_path, monkeypatch):
    """Run from a folder outside any repository, so only the User installs apply."""
    folder = tmp_path / "elsewhere"
    folder.mkdir()
    monkeypatch.chdir(folder)
    return installed


def claude_settings(home):
    return home / ".claude" / "settings.json"


def assert_repaired(doctor, repair, fid):
    code, out = doctor()
    assert fid in ids(out), out["findings"]
    assert code == 1
    code, fixed = repair()
    assert fid in [f["id"] for f in fixed["fixed"]], fixed
    code, out = doctor()
    assert ids(out) == [], out["findings"]
    assert code == 0


def test_doctor_writes_nothing(here, doctor):
    shutil.rmtree(here / ".claude" / "skills" / "dd-help")
    ignore = here / ".config" / "git" / "ignore"
    ignore.parent.mkdir(parents=True, exist_ok=True)
    ignore.write_text(".daily-dev/\n", encoding="utf-8")
    before = sorted((str(p), p.stat().st_mtime_ns) for p in here.rglob("*") if p.is_file())
    doctor()
    after = sorted((str(p), p.stat().st_mtime_ns) for p in here.rglob("*") if p.is_file())
    assert [a for a in after if a not in before] == []
    assert [b for b in before if b not in after] == []


def test_a_clean_install_has_no_problem(here, doctor):
    code, out = doctor()
    assert code == 0
    assert ids(out) == []
    assert {t["edition"] for t in out["installs"]} == {"claude", "codex"}
    assert "codex.hookTrust" in ids(out, "note")


def test_the_text_report_lists_findings_and_counts_them(here, run, snapshot):
    result = run("doctor")
    assert result.exit_code == 0
    assert result.stdout == snapshot


def test_a_missing_skill_is_copied_back(here, doctor, repair):
    shutil.rmtree(here / ".claude" / "skills" / "dd-help")
    assert_repaired(doctor, repair, "skills.missing")


def test_a_customized_skill_is_a_note_and_repair_keeps_it(here, doctor, repair):
    skill = here / ".claude" / "skills" / "dd-help" / "SKILL.md"
    skill.write_text(skill.read_text(encoding="utf-8") + "\nmine\n", encoding="utf-8")
    code, out = doctor()
    assert code == 0
    assert "skills.differ" in ids(out, "note")
    repair()
    assert skill.read_text(encoding="utf-8").endswith("mine\n")


def test_the_task_tools_setting_and_skill_permissions_are_put_back(here, doctor, repair):
    data = load(claude_settings(here))
    del data["env"]["CLAUDE_CODE_ENABLE_TODO_TOOLS"]
    data["permissions"]["allow"].remove("Skill(dd-help)")
    save(claude_settings(here), data)
    assert_repaired(doctor, repair, "settings.missing")
    assert "Skill(dd-help)" in load(claude_settings(here))["permissions"]["allow"]


def test_the_codex_plan_tool_is_put_back_and_optional_features_stay_off(here, doctor, repair):
    toml = here / ".codex" / "config.toml"
    text = toml.read_text(encoding="utf-8")
    text = text.replace("enabled = true", "enabled = false", 1)
    text = text.replace("default_mode_request_user_input = true", "default_mode_request_user_input = false")
    toml.write_text(text, encoding="utf-8")
    assert_repaired(doctor, repair, "settings.missing")
    after = toml.read_text(encoding="utf-8")
    assert "default_mode_request_user_input = false" in after
    _, out = doctor()
    assert any("structured user input" in f["message"] and "off" in f["message"] for f in out["findings"])


def test_a_missing_additions_section_is_appended_and_a_changed_one_is_a_note(here, doctor, repair):
    instr = here / ".claude" / "CLAUDE.md"
    text = instr.read_text(encoding="utf-8")
    first = text.index("\n# ", 1) if text.startswith("# ") else text.index("# ")
    instr.write_text(text[first:].lstrip("\n"), encoding="utf-8")
    assert_repaired(doctor, repair, "additions.missing")
    text = instr.read_text(encoding="utf-8")
    instr.write_text(text.replace("\n", "\nmy own line\n", 2), encoding="utf-8")
    code, out = doctor()
    assert code == 0
    assert "additions.changed" in ids(out, "note")


def test_hook_scripts_and_registrations_are_put_back(here, doctor, repair):
    script = here / ".daily-dev" / "hooks" / "claude" / "dd-secret-guard.sh"
    script.chmod(0o644)
    data = load(here / ".codex" / "hooks.json")
    data["hooks"].pop("SessionStart")
    save(here / ".codex" / "hooks.json", data)
    assert_repaired(doctor, repair, "hooks.missing")
    assert script.stat().st_mode & 0o100


def test_a_missing_managed_rule_is_put_back(here, doctor, repair):
    data = load(claude_settings(here))
    rule = data["permissions"]["deny"].pop()
    save(claude_settings(here), data)
    assert_repaired(doctor, repair, "rules.missing")
    assert rule in load(claude_settings(here))["permissions"]["deny"]


def test_an_old_global_gitignore_entry_is_removed_only_with_consent(here, doctor, repair):
    ignore = here / ".config" / "git" / "ignore"
    ignore.parent.mkdir(parents=True, exist_ok=True)
    ignore.write_text("*.log\n.daily-dev/\n*.swp\n", encoding="utf-8")
    code, out = doctor()
    assert code == 1
    [found] = [f for f in out["findings"] if f["id"] == "gitignore.global"]
    assert found["fix"] == "consent"
    repair()
    assert ignore.read_text(encoding="utf-8") == "*.log\n.daily-dev/\n*.swp\n", "repair asks before it removes"
    _, out = repair(answers={found["question"]: "fix"})
    assert "gitignore.global" not in ids(out), out
    assert ignore.read_text(encoding="utf-8") == "*.log\n*.swp\n", "only the .daily-dev/ line goes"
    code, out = doctor()
    assert "gitignore.global" not in ids(out)


def test_no_global_gitignore_is_no_finding(here, doctor):
    _, out = doctor()
    assert "gitignore.global" not in ids(out)
    assert not (here / ".config" / "git" / "ignore").exists(), "doctor never creates the global gitignore"


def test_a_changed_user_copy_of_the_resolver_is_restored(here, doctor, repair):
    schema = here / ".daily-dev" / "bin" / "config.schema.json"
    schema.write_text("{}", encoding="utf-8")
    assert_repaired(doctor, repair, "resolver.user")


def test_mcp_servers_follow_the_user_layer(here, run, doctor, repair, tools):
    result = run("config", "set", "mcpServers.context7.enabled", "true", "--layer", "user", "--json")
    assert result.exit_code == 0, result.stdout
    _, out = doctor()
    assert "mcp.drift" in ids(out)
    repair()
    assert "[mcp_servers.context7]" in (here / ".codex" / "config.toml").read_text(encoding="utf-8")
    # The claude stub records the call but cannot write ~/.claude.json, so only Claude's server still differs.
    assert "mcp add-json -s user context7" in tools.read_text(encoding="utf-8")
    _, out = doctor()
    left = [f for f in out["findings"] if f["id"] == "mcp.drift"]
    assert [c["file"] for f in left for c in f["changes"]] == [str(here / ".claude.json")]


def test_pending_migrations_are_left_to_update(here, doctor, repair):
    config = load(here / ".daily-dev" / "config.json")
    config["codex"]["configVersion"] = 5
    save(here / ".daily-dev" / "config.json", config)
    code, out = doctor()
    assert code == 1
    finding = next(f for f in out["findings"] if f["id"] == "update.migrations")
    assert finding["fix"] == "update"
    code, out = repair()
    assert code == 1
    assert "update.migrations" in ids(out)


def test_repair_leaves_an_unrecorded_choice_to_install(here, run, doctor, repair):
    config = load(here / ".daily-dev" / "config.json")
    del config["claude"]["taskContinuation"]  # as a record from before the question existed
    save(here / ".daily-dev" / "config.json", config)
    before = (here / ".daily-dev" / "config.json").read_bytes()
    result = run("repair", "--json")  # no --yes and no answers: any question would exit 4
    out = json.loads(result.stdout)
    assert result.exit_code == 0 and out["questions"] == [], out
    assert (here / ".daily-dev" / "config.json").read_bytes() == before
    result = run("install", "--edition", "claude", "--scope", "user", "--json")
    assert result.exit_code == 4
    assert [q["id"] for q in json.loads(result.stdout)["questions"]] == ["claude.taskContinuation"]


def test_an_interrupted_update_and_pending_merges_point_at_update(here, doctor):
    state.save(here, state.RunState("run-1", "origin", "main", "a" * 40, "h", "now", phase="applying"))
    config = load(here / ".daily-dev" / "config.json")
    folder = here / ".daily-dev" / "merges" / "run-1" / "claude-config" / "dd-help"
    folder.mkdir(parents=True)
    config["claude"]["pendingMerges"] = {"dd-help": {"folder": str(folder), "head": "a" * 40}}
    save(here / ".daily-dev" / "config.json", config)
    code, out = doctor()
    assert code == 1
    assert {"update.interrupted", "merges.pending"} <= set(ids(out))
    assert "merges.orphaned" not in ids(out, "note")


def test_an_orphaned_merge_folder_is_trashed_only_with_consent(here, doctor, repair):
    folder = here / ".daily-dev" / "merges" / "old-run" / "claude-config" / "dd-help"
    folder.mkdir(parents=True)
    (folder / "manifest.json").write_text("{}", encoding="utf-8")
    code, out = doctor()
    assert code == 0
    [orphan] = [f for f in out["findings"] if f["id"] == "merges.orphaned"]
    assert orphan["fix"] == "consent"
    code, out = repair("--yes")
    assert code == 0
    assert folder.exists()
    repair(answers={orphan["question"]: "fix"})
    assert not (here / ".daily-dev" / "merges" / "old-run").exists()


def test_a_consent_question_without_an_answer_stops_before_any_write(here, doctor, repair):
    folder = here / ".claude" / "skills" / "help"
    shutil.copytree(here / ".claude" / "skills" / "dd-help", folder)
    shutil.rmtree(here / ".claude" / "skills" / "dd-config")
    code, out = repair()
    assert code == 4
    [question] = out["questions"]
    assert question["userOnly"] is True
    assert not (here / ".claude" / "skills" / "dd-config").exists()
    code, out = repair(answers={question["id"]: "fix"})
    assert code == 0, out
    assert not folder.exists()
    assert (here / ".claude" / "skills" / "dd-config").is_dir()


def test_a_dry_run_lists_the_fixes_and_writes_nothing(here, repair):
    shutil.rmtree(here / ".claude" / "skills" / "dd-help")
    code, out = repair("--dry-run")
    assert out["dryRun"] is True
    assert "skills.missing" in [f["id"] for f in out["fixed"]]
    assert not (here / ".claude" / "skills" / "dd-help").exists()
    assert code == 0  # nothing would be left


def test_a_clone_remote_that_is_not_upstream_is_a_problem(here, clone, doctor):
    git(clone, "remote", "set-url", "origin", "https://github.com/someone/else.git")
    code, out = doctor()
    assert code == 1
    assert "clone.remote" in ids(out)


def test_an_invalid_setting_is_unset_only_with_consent(here, doctor, repair):
    config = load(here / ".daily-dev" / "config.json")
    config["settings"] = {"peerReview": {"mode": "sometimes"}}
    save(here / ".daily-dev" / "config.json", config)
    code, out = doctor()
    [invalid] = [f for f in out["findings"] if f["id"] == "settings.invalid"]
    assert (code, invalid["fix"]) == (1, "consent")
    code, out = repair(answers={invalid["question"]: "fix"})
    assert code == 0, out
    assert "settings" not in load(here / ".daily-dev" / "config.json")


def test_a_retired_setting_is_left_to_migrate_not_unset(here, doctor):
    schema_file = here / ".daily-dev" / "bin" / "config.schema.json"
    schema = load(schema_file)
    schema["x-retired"] = {"watchPr.oldTimer": {"kind": "remove", "reason": "No longer does anything."}}
    save(schema_file, schema)
    config = load(here / ".daily-dev" / "config.json")
    config["settings"] = {"watchPr": {"oldTimer": 5}}
    save(here / ".daily-dev" / "config.json", config)
    code, out = doctor()
    [retired] = [f for f in out["findings"] if f["id"] == "settings.invalid"]
    assert code == 1
    assert retired["fix"] == "user"
    assert retired.get("question") is None
    assert "watchPr.oldTimer is retired and ignored" in retired["message"]
    assert ".daily-dev/bin/dd-config migrate --layer user" in retired["message"]
    assert "/dd-config to migrate it" in retired["message"]
    assert "by hand" not in retired["message"]


# Repository scope


@pytest.fixture
def repository(home, clone, install, machine, tmp_path, monkeypatch):
    root = make_repo(tmp_path / "project")
    answers = {**FULL, "codex.trust": "add"}
    code, out = install(
        "--edition", "all", "--scope", "repository", "--root", str(root), "--yes", answers=answers, confirm=True
    )
    assert code == 0, out
    point_at_upstream(clone)
    monkeypatch.chdir(root)
    return root


def test_a_clean_repository_install_has_no_problem(repository, doctor):
    code, out = doctor()
    assert code == 0, out["findings"]
    assert {t["scope"] for t in out["installs"]} == {"repository"}


def test_the_project_copy_and_the_exclude_lines_are_put_back(repository, doctor, repair):
    shutil.rmtree(repository / ".daily-dev" / "bin")
    exclude = repository / ".git" / "info" / "exclude"
    exclude.write_text("", encoding="utf-8")
    code, out = doctor()
    assert {"resolver.project", "gitignore.missing"} <= set(ids(out))
    assert not (repository / ".daily-dev" / "bin").exists()  # doctor itself restores nothing
    code, out = repair()
    assert code == 0, out
    assert (repository / ".daily-dev" / "bin" / "dd-config").is_file()


def test_a_missing_line_in_the_folder_gitignore_is_added_back(repository, doctor, repair):
    path = repository / ".daily-dev" / ".gitignore"
    path.write_text("# ours\n/bin/\n/plans-draft/\n", encoding="utf-8")
    code, out = doctor()
    assert code == 1
    [found] = [f for f in out["findings"] if f["id"] == "gitignore.daily-dev"]
    assert found["fix"] == "auto" and "/handoff/" in found["message"]
    code, out = repair()
    assert code == 0, out
    lines = path.read_text(encoding="utf-8").splitlines()
    assert lines[:3] == ["# ours", "/bin/", "/plans-draft/"], "the lines already there stay"
    assert lines.count("/bin/") == 1 and "/handoff/" in lines
    assert git(repository, "check-ignore", "-v", ".daily-dev/handoff/x").startswith(".daily-dev/.gitignore:")
    _, out = doctor()
    assert "gitignore.daily-dev" not in ids(out)


@pytest.mark.parametrize("where", ["root", "exclude"])
def test_an_old_folder_line_in_the_repository_is_removed_only_with_consent(repository, doctor, repair, where):
    path = repository / ".gitignore" if where == "root" else repository / ".git" / "info" / "exclude"
    before = path.read_text(encoding="utf-8") if path.exists() else ""
    path.write_text(before + "build/\n/.daily-dev/\n", encoding="utf-8")
    plan = repository / ".daily-dev" / "plans" / "p.md"
    plan.parent.mkdir(parents=True, exist_ok=True)
    plan.write_text("plan\n", encoding="utf-8")
    assert git(repository, "check-ignore", "-v", ".daily-dev/plans/p.md").endswith(
        "/.daily-dev/\t.daily-dev/plans/p.md"
    )
    code, out = doctor()
    assert code == 1
    [found] = [f for f in out["findings"] if f["id"] == "gitignore.repository"]
    assert found["fix"] == "consent" and str(path) in found["message"]
    repair()
    assert "/.daily-dev/" in path.read_text(encoding="utf-8").splitlines(), "repair asks before it removes"
    _, out = repair(answers={found["question"]: "fix"})
    assert "gitignore.repository" not in ids(out), out
    assert path.read_text(encoding="utf-8") == before + "build/\n", "only the .daily-dev line goes"
    assert ".daily-dev/plans/p.md" in git(repository, "status", "--porcelain", "--untracked-files=all")
    assert git(repository, "check-ignore", "-v", ".daily-dev/handoff/x").startswith(".daily-dev/.gitignore:")


def test_a_missing_folder_gitignore_is_written(repository, doctor, repair):
    (repository / ".daily-dev" / ".gitignore").unlink()
    _, out = doctor()
    assert "gitignore.daily-dev" in ids(out) or "gitignore.missing" in ids(out)
    repair()
    assert "/handoff/" in (repository / ".daily-dev" / ".gitignore").read_text(encoding="utf-8").splitlines()
    _, out = doctor()
    assert not {"gitignore.daily-dev", "gitignore.missing"} & set(ids(out)), out["findings"]


def test_an_untrusted_codex_project_needs_the_user(repository, home, doctor, repair):
    toml = home / ".codex" / "config.toml"
    toml.write_text("", encoding="utf-8")
    code, out = doctor()
    assert code == 1
    [trust] = [f for f in out["findings"] if f["id"] == "codex.trust"]
    assert trust["fix"] == "user"
    _, out = repair()
    assert "codex.trust" in ids(out)


def test_a_tracked_handoff_is_untracked_with_consent(repository, doctor, repair):
    handoff = repository / ".daily-dev" / "handoff" / "notes.md"
    handoff.parent.mkdir(parents=True, exist_ok=True)
    handoff.write_text("private\n", encoding="utf-8")
    git(repository, "add", "-f", ".daily-dev/handoff/notes.md")
    code, out = doctor()
    assert code == 1
    [tracked] = [f for f in out["findings"] if f["id"] == "tracked.personal"]
    assert tracked["fix"] == "consent"
    _, out = repair(answers={tracked["question"]: "fix"})
    assert "tracked.personal" not in ids(out)
    assert git(repository, "ls-files", ".daily-dev/handoff") == ""
    assert handoff.is_file()
    assert "/handoff/" in (repository / ".daily-dev" / ".gitignore").read_text(encoding="utf-8").splitlines()
    root_ignore = repository / ".gitignore"
    assert not root_ignore.exists() or ".daily-dev" not in root_ignore.read_text(encoding="utf-8")


def test_a_tracked_resolver_is_reported_and_untracked_with_consent(repository, doctor, repair):
    git(repository, "add", "-f", ".daily-dev/bin/dd-config")
    code, out = doctor()
    assert code == 1
    [tracked] = [f for f in out["findings"] if f["id"] == "tracked.resolver"]
    _, out = repair(answers={tracked["question"]: "fix"})
    assert "tracked.resolver" not in ids(out), out["findings"]
    assert git(repository, "ls-files", ".daily-dev/bin") == ""


def test_a_record_whose_root_is_gone_is_dropped_with_consent(repository, home, doctor, repair, tmp_path, monkeypatch):
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    monkeypatch.chdir(elsewhere)
    shutil.move(repository, tmp_path / "moved")
    code, out = doctor()
    assert code == 1
    gone = [f for f in out["findings"] if f["id"] == "record.gone"]
    assert len(gone) == 2
    answers = {f["question"]: "fix" for f in gone}
    _, out = repair(answers=answers)
    assert not list((home / ".daily-dev" / "projects").glob("*.json"))


def test_all_checks_every_install_and_both_scopes_are_a_problem(
    repository, home, install, doctor, tmp_path, monkeypatch
):
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    monkeypatch.chdir(elsewhere)
    code, out = doctor()
    assert ids(out) == ["install.none"]
    code, out = doctor("--all")
    assert code == 0, out["findings"]
    assert len(out["installs"]) == 2
    config = load(home / ".daily-dev" / "config.json")
    config["claude"] = {"ref": "1" * 40, "configVersion": 12}
    save(home / ".daily-dev" / "config.json", config)
    code, out = doctor("--all")
    assert "scope.both" in ids(out)


def test_a_linked_worktree_notes_where_claude_loads_hooks(repository, doctor, tmp_path, monkeypatch):
    worktree = tmp_path / "worktree"
    git(repository, "worktree", "add", "-q", str(worktree))
    monkeypatch.chdir(worktree)
    _, out = doctor()
    assert "scope.cwd" in ids(out, "note")
    assert json.dumps(out)  # the envelope serializes


def test_an_unreadable_settings_file_needs_the_user_and_skips_its_install(here, doctor):
    claude_settings(here).write_text("{not json", encoding="utf-8")
    code, out = doctor()
    assert code == 1
    bad = [f for f in out["findings"] if f["id"] == "settings.unreadable"]
    assert bad and all(f["fix"] == "user" for f in bad)  # in User scope both settings kinds are this one file
    assert "settings.missing" not in ids(out)


def test_the_status_line_and_the_cli_on_path_are_notes(here, doctor, tmp_path, monkeypatch):
    data = load(claude_settings(here))
    data.pop("statusLine")
    save(claude_settings(here), data)
    which = shutil.which
    monkeypatch.setattr(shutil, "which", lambda name, *a, **k: None if name == "daily-dev" else which(name, *a, **k))
    code, out = doctor()
    assert code == 0
    assert {"settings.statusLine", "cli.path"} <= set(ids(out, "note"))


def test_two_records_for_one_root_are_a_collision(repository, home, doctor):
    [record] = (home / ".daily-dev" / "projects").glob("*.json")
    shutil.copy2(record, record.with_name("copy.json"))
    code, out = doctor()
    assert code == 1
    assert "record.collision" in ids(out)


def test_a_dead_skill_link_in_link_mode_is_relinked(
    home, clone, install, machine, doctor, repair, tmp_path, monkeypatch
):
    save(home / ".daily-dev" / "config.json", {"repoMode": "source"})  # link mode is for maintainers
    answers = {**FULL, "repoMode": "source", "claude.skillMode": "link", "claude.customized": "keep"}
    code, out = install("--edition", "claude", "--scope", "user", "--yes", answers=answers)
    assert code == 0, out
    point_at_upstream(clone)
    monkeypatch.chdir(tmp_path)
    link = home / ".claude" / "skills" / "dd-help"
    assert link.is_symlink()
    link.unlink()
    assert_repaired(doctor, repair, "skills.missing")
    assert link.is_symlink() and link.resolve() == (clone / "claude" / "skills" / "dd-help").resolve()


def test_a_link_mode_install_behind_the_clone_points_to_update(
    home, clone, install, machine, doctor, tmp_path, monkeypatch
):
    save(home / ".daily-dev" / "config.json", {"repoMode": "source"})
    answers = {**FULL, "repoMode": "source", "claude.skillMode": "link", "claude.customized": "keep"}
    code, out = install("--edition", "claude", "--scope", "user", "--yes", answers=answers)
    assert code == 0, out
    point_at_upstream(clone)
    monkeypatch.chdir(tmp_path)
    (clone / "NEWS").write_text("ahead\n", encoding="utf-8")
    git(clone, "add", "NEWS")
    git(clone, "commit", "-q", "-m", "ahead")
    _, out = doctor()
    [behind] = [f for f in out["findings"] if f["id"] == "update.behind"]
    assert behind["fix"] == "update", "a link-mode install follows the clone's HEAD"


# Regressions: what once crashed doctor or misled repair


def test_a_corrupt_shared_config_is_a_finding_not_a_crash(here, clone, doctor):
    (clone / "cli").mkdir()
    (clone / "cli" / "README.md").write_text("cli\n", encoding="utf-8")
    git(clone, "add", "cli")
    git(clone, "commit", "-q", "-m", "cli")
    (here / ".daily-dev" / "config.json").write_text("{broken", encoding="utf-8")
    code, out = doctor()
    assert code == 1
    assert "config.unreadable" in ids(out)
    assert "doctor.error" not in ids(out), out["findings"]


def test_a_broken_codex_user_config_is_a_finding_for_a_repository_install(repository, home, doctor):
    (home / ".codex" / "config.toml").write_text("[]\n", encoding="utf-8")
    code, out = doctor()
    assert code == 1
    assert "settings.unreadable" in ids(out)
    assert "doctor.error" not in ids(out), out["findings"]


def test_a_root_that_is_no_longer_a_repository_is_a_finding(repository, doctor, tmp_path):
    shutil.move(repository / ".git", tmp_path / "saved-git")
    code, out = doctor("--all")
    assert code == 1
    assert "record.notRepository" in ids(out)
    assert "doctor.error" not in ids(out), out["findings"]


def test_tracked_personal_files_with_quoted_names_are_untracked(repository, doctor, repair):
    folder = repository / ".daily-dev"
    (folder / "handoff").mkdir(parents=True, exist_ok=True)
    (folder / "handoff" / "notizen-ü.md").write_text("private\n", encoding="utf-8")
    (folder / "config.local.json").write_text("{}\n", encoding="utf-8")
    git(repository, "add", "-f", ".daily-dev/handoff/notizen-ü.md", ".daily-dev/config.local.json")
    code, out = doctor()
    assert code == 1
    [tracked] = [f for f in out["findings"] if f["id"] == "tracked.personal"]
    code, out = repair(answers={tracked["question"]: "fix"})
    assert "tracked.personal" not in ids(out), out
    assert git(repository, "ls-files", ".daily-dev") == ""
    assert "gitignore.daily-dev" not in ids(out)


def test_an_answers_file_needs_confirmation_for_a_consent_question(here, run, tmp_path):
    folder = here / ".daily-dev" / "merges" / "old-run" / "claude-config" / "dd-help"
    folder.mkdir(parents=True)
    (folder / "manifest.json").write_text("{}", encoding="utf-8")
    result = json.loads(run("doctor", "--json").stdout)
    [orphan] = [f for f in result["findings"] if f["id"] == "merges.orphaned"]
    answers = tmp_path / "unconfirmed.json"
    answers.write_text(json.dumps({orphan["question"]: "fix"}), encoding="utf-8")
    result = run("repair", "--json", "--answers", str(answers))
    out = json.loads(result.stdout)
    assert result.exit_code == 4
    assert any("--confirm-user-answers" in w for w in out["warnings"])
    assert folder.exists()


def test_question_ids_tell_apart_targets_that_read_alike():
    from daily_dev.doctor.checks import _slug

    assert _slug("/x/My_Proj") != _slug("/x/my-proj")
    assert _slug("/x/my-proj") == _slug("/x/my-proj")


def test_only_real_merge_folders_count_as_orphans(here, doctor, tmp_path):
    merges = here / ".daily-dev" / "merges"
    mine = tmp_path / "my-data"
    (mine / "install" / "skill").mkdir(parents=True)
    (mine / "install" / "skill" / "manifest.json").write_text("{}", encoding="utf-8")
    merges.mkdir(parents=True)
    (merges / "linked-run").symlink_to(mine)
    (merges / "notes" / "a" / "b").mkdir(parents=True)  # no manifest.json: not a merge
    mixed = merges / "run-2" / "claude-config"
    (mixed / "dd-help").mkdir(parents=True)
    (mixed / "dd-help" / "manifest.json").write_text("{}", encoding="utf-8")
    (merges / "run-2" / "README.txt").write_text("mine\n", encoding="utf-8")
    _, out = doctor()
    orphans = [f["message"].split(" holds")[0] for f in out["findings"] if f["id"] == "merges.orphaned"]
    assert orphans == [str(mixed / "dd-help")]
