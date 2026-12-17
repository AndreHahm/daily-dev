"""How install asks, refuses, previews, resumes, and bootstraps: questions, conflicts, dry runs, interrupts."""

import json
import shutil

import pytest

from daily_dev.core import files
from daily_dev.core.editions import CLAUDE, CODEX
from daily_dev.ops import clone as clone_op
from daily_dev.ops import self_install
from tests.fixtures import git, install_user_resolver, make_full_clone, make_repo, release
from tests.install.conftest import load, save

ANSWERS = {"repoMode": "clone", "claude.excludeSkills": [], "claude.agentBrowser": "skip", "codex.excludeSkills": []}


def tree(path):
    """Every file under ``path``, apart from git's and the source-tree cache, which a dry run may fill."""
    return {
        str(p): None if p.is_symlink() or p.is_dir() else p.read_bytes()
        for p in sorted(path.rglob("*"))
        if ".git" not in p.parts and "trees" not in p.parts
    }


def test_without_a_terminal_every_open_question_is_listed(home, clone, install):
    code, out = install()
    assert code == 4
    assert [q["id"] for q in out["questions"]] == ["edition", "scope"], "the clone exists, so its mode is known"
    code, out = install(answers={"edition": "claude", "scope": "user"})
    assert code == 4
    ids = [q["id"] for q in out["questions"]]
    assert ids[:3] == ["mcp", "claude.excludeSkills", "claude.autoMode"] and "claude.tripwires" not in ids
    assert not (home / ".claude").exists(), "nothing is written before every question has an answer"


def test_a_follow_up_appears_once_its_answer_is_known(home, clone, install):
    code, out = install(
        "--edition", "claude", "--scope", "user", answers={**ANSWERS, "claude.secretProtection": "hooks-baseline"}
    )
    assert code == 4 and "claude.tripwires" in [q["id"] for q in out["questions"]]


def test_the_other_scope_refuses(home, clone, install):
    code, _ = install("--edition", "claude", "--scope", "user", "--yes", answers=ANSWERS)
    assert code == 0
    root = make_repo(home / "work")
    code, out = install("--edition", "claude", "--scope", "repository", "--root", str(root), "--yes", answers=ANSWERS)
    assert code == 3 and out["problems"][0]["code"] == "scope-conflict"
    assert not (root / ".claude").exists()
    code, _ = install(
        "--edition",
        "codex",
        "--scope",
        "repository",
        "--root",
        str(root),
        "--yes",
        answers={**ANSWERS, "codex.skillsTracked": "keep", "codex.instructions": "AGENTS.md"},
    )
    assert code == 0, "each edition has its own scope"
    code, out = install("--edition", "codex", "--scope", "user", "--yes", answers=ANSWERS)
    assert code == 3 and str(root) in out["problems"][0]["message"]


def test_repository_scope_needs_a_repository(home, clone, install, tmp_path):
    (tmp_path / "plain").mkdir()
    code, out = install("--edition", "claude", "--scope", "repository", "--root", str(tmp_path / "plain"), "--yes")
    assert code == 3 and out["problems"][0]["code"] == "not-a-repository"


def test_a_dry_run_lists_the_changes_and_writes_nothing(home, clone, install):
    install_user_resolver(home)  # a dry run reads the MCP settings through an installed resolver
    save(home / ".claude/settings.json", {"model": "opus"})
    before = tree(home)
    code, out = install("--edition", "all", "--scope", "user", "--yes", "--dry-run", answers=ANSWERS)
    assert code == 0 and out["dryRun"] is True, out["problems"]
    assert tree(home) == before
    planned = {(c["file"], c["key"]) for c in out["changes"]}
    code, real = install("--edition", "all", "--scope", "user", "--yes", answers=ANSWERS)
    assert code == 0
    assert planned == {(c["file"], c["key"]) for c in real["changes"]}, "the dry run plans what the real run does"


def test_a_dry_run_without_the_clone_stops_after_planning_it(home, install, tools):
    shutil.rmtree(home / ".daily-dev" / "repo")
    code, out = install("--edition", "claude", "--scope", "user", "--yes", "--dry-run", answers={"repoMode": "clone"})
    assert code == 0 and out["changes"] == [
        {"file": str(home / ".daily-dev/repo"), "key": "", "action": "added", "value": clone_op.UPSTREAM}
    ]
    assert not (home / ".daily-dev" / "repo").exists()


def test_install_clones_and_a_fork_gets_upstream(home, install, tmp_path, monkeypatch):
    shutil.rmtree(home / ".daily-dev" / "repo")
    source = make_full_clone(tmp_path / "upstream-home")
    git(source, "tag", "v0.1.0")
    monkeypatch.setattr(clone_op, "UPSTREAM", str(source))
    monkeypatch.setattr(clone_op, "fork_url", lambda user: str(source))
    code, out = install(
        "--edition",
        "claude",
        "--scope",
        "user",
        "--yes",
        answers={**ANSWERS, "repoMode": "fork", "githubUser": "someone"},
    )
    assert code == 0, out["problems"]
    repo = home / ".daily-dev" / "repo"
    assert git(repo, "remote", "get-url", "upstream") == str(source)
    assert load(home / ".daily-dev/config.json")["repoMode"] == "fork"
    assert "dd-contribute-daily-dev" not in load(home / ".daily-dev/config.json")["claude"]["excludeSkills"]


def test_a_bad_github_user_is_a_usage_problem(home, install):
    shutil.rmtree(home / ".daily-dev" / "repo")
    code, out = install(
        "--edition", "claude", "--scope", "user", "--yes", answers={"repoMode": "fork", "githubUser": "-x;rm"}
    )
    assert code == 2 and "githubUser" in out["problems"][0]["message"]


def test_a_folder_at_the_clone_that_is_not_git_refuses(home, install):
    shutil.rmtree(home / ".daily-dev" / "repo")
    (home / ".daily-dev" / "repo").mkdir(parents=True)
    code, out = install("--edition", "claude", "--scope", "user", "--yes")
    assert code == 3 and "not a git repository" in out["problems"][0]["message"]


def test_maintainers_can_link_the_skills(home, clone, install):
    save(home / ".daily-dev/config.json", {"repoMode": "source"})
    custom = home / ".claude/skills/dd-help"
    shutil.copytree(clone / "claude/skills/dd-help", custom)
    (custom / "SKILL.md").write_text("mine\n", encoding="utf-8")
    shutil.copytree(clone / "claude/skills/dd-config", home / ".claude/skills/dd-config")
    (home / ".claude/skills/dd-consult-oracle").symlink_to("/somewhere/else")
    answers = {**ANSWERS, "claude.skillMode": "link", "claude.customized": "keep"}
    code, out = install("--edition", "claude", "--scope", "user", "--yes", answers=answers)
    assert code == 0, out["problems"]
    assert (custom / "SKILL.md").read_text(encoding="utf-8") == "mine\n" and not custom.is_symlink()
    assert (home / ".claude/skills/dd-config").resolve() == (clone / "claude/skills/dd-config").resolve()
    assert str((home / ".claude/skills/dd-consult-oracle").readlink()) == "/somewhere/else"
    assert "kept existing link: " + str(home / ".claude/skills/dd-consult-oracle") in out["warnings"]
    assert load(home / ".daily-dev/config.json")["claude"]["linkSkills"] is True
    code, again = install("--edition", "claude", "--scope", "user", "--yes", answers=answers)
    assert again["changes"] == []


def test_instruction_sections_merge_by_heading(home, clone, install):
    instr = home / ".claude/CLAUDE.md"
    instr.parent.mkdir(parents=True, exist_ok=True)
    instr.write_text("# My Rules\n\nBe kind.\n\n# Skill Loading\n\nmy own version\n", encoding="utf-8")
    code, out = install("--edition", "claude", "--scope", "user", answers={**ANSWERS, "edition": "claude"})
    asked = [q for q in out["questions"] if q["id"] == "claude.replaceSection.skill-loading"]
    assert code == 4 and asked and "my own version" in asked[0]["text"]
    args = ("--edition", "claude", "--scope", "user", "--yes")
    install(*args, answers={**ANSWERS, "claude.replaceSection.skill-loading": "keep"})
    text = instr.read_text(encoding="utf-8")
    assert "my own version" in text and "# User Input Gates" in text and text.startswith("# My Rules\n\nBe kind.\n")
    code, again = install(*args, answers=ANSWERS)
    assert code == 0 and again["changes"] == [], "the install exists, so a section the user changed stays"
    assert instr.read_text(encoding="utf-8") == text


def test_core_excludesfile_is_where_the_global_entry_goes(home, clone, install, tmp_path, monkeypatch):
    config = tmp_path / "gitconfig"
    config.write_text(f"[core]\n\texcludesfile = {tmp_path / 'my-ignore'}\n", encoding="utf-8")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(config))
    (tmp_path / "my-ignore").write_text("*.log", encoding="utf-8")
    install("--edition", "claude", "--scope", "user", "--yes", answers=ANSWERS)
    assert (tmp_path / "my-ignore").read_text(encoding="utf-8") == "*.log\n.daily-dev/\n"
    assert not (home / ".config/git/ignore").exists()


def test_the_global_entry_is_added_once(home, clone, install):
    ignore = home / ".config/git/ignore"
    ignore.parent.mkdir(parents=True)
    ignore.write_text("*.log\n.daily-dev/\n", encoding="utf-8")
    code, out = install("--edition", "claude", "--scope", "user", "--yes", answers=ANSWERS)
    assert code == 0, out["problems"]
    assert ignore.read_text(encoding="utf-8") == "*.log\n.daily-dev/\n"
    assert str(ignore) not in {c["file"] for c in out["changes"]}


def test_the_global_entry_follows_xdg_config_home(home, clone, install, tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg"))
    code, out = install("--edition", "claude", "--scope", "user", "--yes", answers=ANSWERS)
    assert code == 0, out["problems"]
    assert (tmp_path / "xdg/git/ignore").read_text(encoding="utf-8") == ".daily-dev/\n"
    assert not (home / ".config/git/ignore").exists()


def test_repository_scope_leaves_the_global_entry_and_writes_the_shared_mode(home, clone, install):
    root = make_repo(home / "work")
    answers = {**ANSWERS, "codex.skillsTracked": "keep", "codex.instructions": "AGENTS.md"}
    code, out = install("--edition", "codex", "--scope", "repository", "--root", str(root), "--yes", answers=answers)
    assert code == 0, out["problems"]
    assert not (home / ".config/git/ignore").exists()
    (record,) = (home / ".daily-dev/projects").glob("*.json")
    rec = load(record)
    assert set(rec) == {"codex"}, "a Repository record holds only the edition objects"
    assert rec["codex"]["root"] == str(root) and rec["codex"]["skillsTracked"] is False
    assert (
        rec["codex"]["excludeSkills"] == ["dd-contribute-daily-dev"]
        and rec["codex"]["configVersion"] == CODEX.config_version
    )
    assert len(rec["codex"]["ref"]) == 40
    assert load(home / ".daily-dev/config.json") == {"repoMode": "clone"}


def test_user_records_hold_each_editions_choices_and_the_shared_mode(home, clone, install):
    answers = {**ANSWERS, "claude.excludeSkills": ["dd-config"], "codex.excludeSkills": ["dd-config"]}
    code, out = install("--edition", "all", "--scope", "user", "--yes", answers=answers)
    assert code == 0, out["problems"]
    rec = load(home / ".daily-dev/config.json")
    assert rec["repoMode"] == "clone"
    head = git(clone, "rev-parse", "HEAD")
    for edition, version, folder in (
        ("claude", CLAUDE.config_version, ".claude/skills"),
        ("codex", CODEX.config_version, ".agents/skills"),
    ):
        obj = rec[edition]
        assert obj["excludeSkills"] == ["dd-config", "dd-contribute-daily-dev"]
        assert obj["configVersion"] == version and obj["ref"] == head
        assert "linkSkills" not in obj and "root" not in obj
        assert (home / folder / "dd-help/SKILL.md").is_file() and not (home / folder / "dd-config").exists()


def test_copy_mode_keeps_a_link_in_the_skills_folder(home, clone, install, tmp_path):
    (tmp_path / "mine").mkdir()
    link = home / ".claude/skills/dd-help"
    link.parent.mkdir(parents=True)
    link.symlink_to(tmp_path / "mine")
    code, out = install("--edition", "claude", "--scope", "user", "--yes", answers=ANSWERS)
    assert code == 0, out["problems"]
    assert link.is_symlink() and list((tmp_path / "mine").iterdir()) == []
    assert f"kept existing link: {link}" in out["warnings"]
    assert (home / ".claude/skills/dd-config/SKILL.md").is_file()


def test_oracle_is_offered_on_macos(home, clone, install, monkeypatch):
    monkeypatch.setattr("daily_dev.ops.questions.sys.platform", "darwin")
    code, out = install(
        "--edition",
        "claude",
        "--scope",
        "user",
        "--yes",
        answers={**ANSWERS, "oracle": "setup", "oracleProfile": "Profile 2"},
    )
    assert code == 0, out["problems"]
    assert load(home / ".daily-dev/config.json")["oracle"] == {
        "chatgptUrl": "https://chatgpt.com/",
        "chromeProfile": "Profile 2",
    }


def test_the_cli_reinstalls_itself_only_with_the_user(home, clone, install, tools):
    (clone / "cli").mkdir()
    (clone / "cli" / "pyproject.toml").write_text("[project]\nname = 'daily-dev'\n", encoding="utf-8")
    git(clone, "add", "cli")
    git(clone, "commit", "-q", "-m", "cli")
    release(clone, "v0.1.1")
    args = ("--edition", "claude", "--scope", "user", "--yes")
    code, out = install(*args, answers=ANSWERS)
    assert code == 0 and "tool install" not in tools.read_text(encoding="utf-8")
    code, out = install(*args, answers={**ANSWERS, "selfInstall": "install"}, confirm=True)
    assert code == 0, out["problems"]
    # The install exists now, so the CLI is built from the source tree of the commit it records.
    head = git(clone, "rev-parse", "HEAD")
    built = home / ".daily-dev/trees" / head / "cli"
    assert f"tool install --reinstall --constraints {built}/constraints.txt {built}" in tools.read_text(
        encoding="utf-8"
    )
    cli = load(home / ".daily-dev/config.json")["cli"]
    assert cli["buildTree"] == git(clone, "rev-parse", "HEAD:cli") and cli["buildRef"] == head
    code, out = install(*args, answers={**ANSWERS, "selfInstall": "install"}, confirm=True)
    assert code == 4 or out["changes"] == [], "a matching build tree asks nothing and changes nothing"


@pytest.mark.parametrize(("version", "asked"), [("0.1.1", False), ("0.1.2", False), ("0.1.0", True), (None, True)])
def test_a_cli_with_no_build_ref_is_judged_by_its_version(home, clone, install, monkeypatch, version, asked):
    (clone / "cli").mkdir()
    (clone / "cli" / "pyproject.toml").write_text("[project]\nname = 'daily-dev'\n", encoding="utf-8")
    git(clone, "add", "cli")
    git(clone, "commit", "-q", "-m", "cli")
    release(clone, "v0.1.1")
    monkeypatch.setattr(self_install, "installed_version", lambda: version)
    _, out = install("--edition", "claude", "--scope", "user", answers=ANSWERS)
    assert ("selfInstall" in {q["id"] for q in out.get("questions", [])}) is asked, out


@pytest.mark.parametrize("fail_at", range(1, 40, 3))
def test_an_interrupted_install_claims_what_it_wrote_and_resumes(home, clone, install, monkeypatch, fail_at):
    """Each write is an apply boundary; whatever was written by then is recorded as Daily-Dev's."""
    answers = {
        **ANSWERS,
        "claude.secretProtection": "hooks-baseline",
        "claude.tripwires": "yes",
        "claude.permissionPresets": "readonly-dev",
    }
    save(home / ".claude/settings.json", {"permissions": {"deny": ["Read(./mine/**)"], "allow": ["Bash(make *)"]}})
    real, count = files.atomic_write, {"n": 0}

    def flaky(*args, **kwargs):
        count["n"] += 1
        if count["n"] == fail_at:
            raise OSError("disk full")
        return real(*args, **kwargs)

    monkeypatch.setattr(files, "atomic_write", flaky)
    code, out = install("--edition", "claude", "--scope", "user", "--yes", answers=answers)
    if count["n"] >= fail_at:
        assert code == 1 and "run install again" in out["problems"][0]["message"]
        settings = load(home / ".claude/settings.json")
        rec = (load(home / ".daily-dev/config.json") if (home / ".daily-dev/config.json").exists() else {}).get(
            "claude", {}
        )
        claimed = set(rec.get("secretProtection", {}).get("managedDeny", []))
        for kind, rules in rec.get("permissionPresets", {}).get("managed", {}).items():
            claimed |= {f"{kind}:{r}" for r in rules} | set(rules)
        for kind in ("allow", "ask", "deny"):
            for rule in settings.get("permissions", {}).get(kind, []):
                if rule not in ("Read(./mine/**)", "Bash(make *)") and not rule.startswith("Skill("):
                    assert rule in claimed, f"{rule} was written without being recorded first"
        assert "ref" not in rec, "an interrupted install is not marked complete"
    monkeypatch.setattr(files, "atomic_write", real)
    code, out = install("--edition", "claude", "--scope", "user", "--yes", answers=answers)
    assert code == 0, out["problems"]
    rec = load(home / ".daily-dev/config.json")["claude"]
    deny = load(home / ".claude/settings.json")["permissions"]["deny"]
    assert "Read(./mine/**)" in deny and "Read(./mine/**)" not in rec["secretProtection"]["managedDeny"]
    assert rec["ref"]


def test_the_lock_refuses_a_second_writer(home, clone, install):
    from daily_dev.core.lock import write_lock

    with write_lock(home):
        code, out = install("--edition", "claude", "--scope", "user", "--yes", answers=ANSWERS)
    assert code == 3 and out["problems"][0]["code"] == "lock-busy"


def test_text_output_lists_changes_and_next_steps(home, clone, run, tools, tmp_path):
    path = tmp_path / "a.json"
    path.write_text(json.dumps(ANSWERS), encoding="utf-8")
    result = run("install", "--edition", "claude", "--scope", "user", "--yes", "--answers", str(path))
    assert result.exit_code == 0
    assert "Applied" in result.stdout and "/dd-planning" in result.stdout
