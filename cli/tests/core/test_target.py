import json
import re
import shlex
import subprocess

import pytest

from daily_dev.core import editions, target
from daily_dev.core.editions import Scope
from daily_dev.core.result import Refused
from tests.fixtures import REPO, git, make_repo


def shell_target(edition: str, home, root=None, env=None) -> dict[str, str]:
    """Run the Install Target block from the edition's SETUP.md as shipped and read the file it writes."""
    text = (REPO / edition / "SETUP.md").read_text(encoding="utf-8")
    section = text[text.index("### Install Target") :]
    block = re.search(r"```bash\n(.*?)```", section, re.DOTALL)
    assert block is not None
    script = block.group(1)
    if root is not None:
        first = script.splitlines()[0]
        script = script.replace(first, f"scope=repository; root={shlex.quote(str(root))}", 1)
    subprocess.run(
        ["bash", "-c", script],
        env={"HOME": str(home), "PATH": "/usr/bin:/bin", **(env or {})},
        check=True,
        capture_output=True,
    )
    out = subprocess.run(
        [
            "bash",
            "-c",
            f'. "$1"; for v in {" ".join(VARS[edition])}; do printf "%s=%s\\n" "$v" "${{!v}}"; done',
            "-",
            str(home / ".daily-dev" / f"target-{edition}.sh"),
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    return dict(line.split("=", 1) for line in out.stdout.splitlines())


VARS = {
    "claude": ["scope", "root", "cfg", "ex", "skills", "s", "sl", "hooks", "hookcmd", "hooktail", "instr"],
    "codex": ["scope", "root", "cfg", "ex", "skills", "toml", "h", "hooks", "hookcmd", "hooktail", "instr"],
}


def python_target(t: target.InstallTarget) -> dict[str, str]:
    out = {
        "scope": str(t.scope),
        "root": str(t.root) if t.root else "",
        "cfg": str(t.record),
        "ex": str(t.exclude) if t.exclude else "",
        "skills": str(t.skills),
        "hooks": str(t.hooks),
        "hookcmd": t.hook_prefix,
        "hooktail": t.hook_tail,
        "instr": str(t.instructions),
    }
    out.update({kind: str(t.settings(kind)) for kind in t.edition.settings})
    return out


@pytest.mark.parametrize("edition", ["claude", "codex"])
def test_user_scope_matches_the_shell_block(home, edition):
    resolved = target.resolve(editions.EDITIONS[edition], Scope.user, home=home)
    assert python_target(resolved) == shell_target(edition, home)


@pytest.mark.parametrize("edition", ["claude", "codex"])
@pytest.mark.parametrize("name", ["repo", "my repo", "rëpo"])
def test_repository_scope_matches_the_shell_block(home, tmp_path, edition, name):
    root = make_repo(tmp_path / name)
    (root / "sub").mkdir()
    resolved = target.resolve(editions.EDITIONS[edition], Scope.repository, root / "sub", home=home)
    assert resolved.root == root
    assert python_target(resolved) == shell_target(edition, home, root / "sub")


@pytest.mark.parametrize("edition", ["claude", "codex"])
def test_a_linked_worktree_matches_the_shell_block(home, tmp_path, edition):
    root = make_repo(tmp_path / "main")
    git(root, "worktree", "add", "-q", str(tmp_path / "linked"), "-b", "side")
    resolved = target.resolve(editions.EDITIONS[edition], Scope.repository, tmp_path / "linked", home=home)
    assert resolved.root == tmp_path / "linked"
    assert resolved.exclude == root / ".git" / "info" / "exclude"
    assert python_target(resolved) == shell_target(edition, home, tmp_path / "linked")


@pytest.mark.parametrize(
    ("edition", "instructions", "expected"),
    [
        ("claude", "NOTES.md", "{root}/NOTES.md"),
        ("codex", "~/.codex/AGENTS.md", "{home}/.codex/AGENTS.md"),
        ("codex", "/abs/AGENTS.md", "/abs/AGENTS.md"),
    ],
)
def test_recorded_instructions_match_the_shell_block(home, tmp_path, edition, instructions, expected):
    root = make_repo(tmp_path / "repo")
    record = home / ".daily-dev" / "projects" / f"{target.record_id(str(root))}.json"
    record.parent.mkdir(parents=True)
    record.write_text(json.dumps({edition: {"root": str(root), "instructions": instructions}}), encoding="utf-8")
    resolved = target.resolve(editions.EDITIONS[edition], Scope.repository, root, home=home)
    assert str(resolved.instructions) == expected.format(root=root, home=home)
    assert python_target(resolved) == shell_target(edition, home, root)


CONFIG_HOMES = [
    # (edition, variable, the user-scope paths that follow it, the ones that stay in the home folder)
    (
        "claude",
        "CLAUDE_CONFIG_DIR",
        {"skills": "skills", "s": "settings.json", "sl": "settings.json", "instr": "CLAUDE.md"},
        {},
    ),
    (
        "codex",
        "CODEX_HOME",
        {"toml": "config.toml", "h": "hooks.json", "instr": "AGENTS.md"},
        {"skills": ".agents/skills"},
    ),
]


@pytest.mark.parametrize(("edition", "var", "moved", "kept"), CONFIG_HOMES)
def test_user_scope_follows_the_config_home_variable(home, tmp_path, monkeypatch, edition, var, moved, kept):
    folder = tmp_path / "elsewhere"
    monkeypatch.setenv(var, str(folder))
    resolved = target.resolve(editions.EDITIONS[edition], Scope.user, home=home)
    got = python_target(resolved)
    assert {k: got[k] for k in moved} == {k: str(folder / v) for k, v in moved.items()}
    assert {k: got[k] for k in kept} == {k: str(home / v) for k, v in kept.items()}
    # Daily-Dev's own files stay in ~/.daily-dev, so the hooks registered by absolute path stay valid.
    assert got["cfg"] == str(home / ".daily-dev" / "config.json")
    assert got["hooks"] == got["hookcmd"] == str(home / ".daily-dev" / "hooks" / edition)
    assert got == shell_target(edition, home, env={var: str(folder)})


@pytest.mark.parametrize(("edition", "var", "moved", "kept"), CONFIG_HOMES)
def test_an_empty_config_home_variable_counts_as_unset(home, monkeypatch, edition, var, moved, kept):
    monkeypatch.setenv(var, "")
    resolved = target.resolve(editions.EDITIONS[edition], Scope.user, home=home)
    folder = home / editions.EDITIONS[edition].config_folder
    assert {k: python_target(resolved)[k] for k in moved} == {k: str(folder / v) for k, v in moved.items()}
    assert python_target(resolved) == shell_target(edition, home, env={var: ""})


@pytest.mark.parametrize(("edition", "var", "moved", "kept"), CONFIG_HOMES)
def test_a_relative_config_home_counts_from_the_working_directory(
    home, tmp_path, monkeypatch, edition, var, moved, kept
):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv(var, "rel")
    resolved = target.resolve(editions.EDITIONS[edition], Scope.user, home=home)
    assert resolved.config_home == tmp_path / "rel"
    assert python_target(resolved) == shell_target(edition, home, env={var: "rel"})


@pytest.mark.parametrize(("edition", "var", "moved", "kept"), CONFIG_HOMES)
def test_repository_scope_ignores_the_config_home_variable(home, tmp_path, monkeypatch, edition, var, moved, kept):
    root = make_repo(tmp_path / "repo")
    before = python_target(target.resolve(editions.EDITIONS[edition], Scope.repository, root, home=home))
    monkeypatch.setenv(var, str(tmp_path / "elsewhere"))
    after = target.resolve(editions.EDITIONS[edition], Scope.repository, root, home=home)
    assert python_target(after) == before
    assert before == shell_target(edition, home, root, env={var: str(tmp_path / "elsewhere")})


def test_the_global_agents_md_follows_codex_home(home, tmp_path, monkeypatch):
    root = make_repo(tmp_path / "repo")
    record = home / ".daily-dev" / "projects" / f"{target.record_id(str(root))}.json"
    record.parent.mkdir(parents=True)
    record.write_text(
        json.dumps({"codex": {"root": str(root), "instructions": "~/.codex/AGENTS.md"}}), encoding="utf-8"
    )
    monkeypatch.setenv("CODEX_HOME", str(tmp_path / "ch"))
    resolved = target.resolve(editions.CODEX, Scope.repository, root, home=home)
    assert resolved.instructions == tmp_path / "ch" / "AGENTS.md"
    assert resolved.user_settings("toml") == tmp_path / "ch" / "config.toml"  # where Codex keeps the trust
    assert python_target(resolved) == shell_target("codex", home, root, env={"CODEX_HOME": str(tmp_path / "ch")})


def test_record_id_replaces_every_other_byte():
    assert target.record_id("/a b/ë1") == "-a-b---1"


def test_repository_scope_needs_a_repository(home, tmp_path):
    with pytest.raises(Refused, match="not a git repository"):
        target.resolve(editions.CLAUDE, Scope.repository, tmp_path, home=home)


def test_records_are_found_by_root_not_by_name(home, tmp_path):
    root = make_repo(tmp_path / "repo")
    projects = home / ".daily-dev" / "projects"
    projects.mkdir(parents=True)
    other = projects / "renamed.json"
    other.write_text(json.dumps({"codex": {"root": str(root)}}), encoding="utf-8")
    assert target.resolve(editions.CLAUDE, Scope.repository, root, home=home).record == other


def test_a_name_collision_gets_a_new_record(home, tmp_path):
    root = make_repo(tmp_path / "a-b")
    projects = home / ".daily-dev" / "projects"
    projects.mkdir(parents=True)
    taken = projects / f"{target.record_id(str(root))}.json"
    taken.write_text(json.dumps({"claude": {"root": str(tmp_path / "a b")}}), encoding="utf-8")
    resolved = target.resolve(editions.CLAUDE, Scope.repository, root, home=home)
    assert resolved.collision == taken
    assert resolved.record != taken
    assert re.fullmatch(rf"{re.escape(taken.stem)}-[0-9a-f]{{8}}\.json", resolved.record.name)


def write_install(home, path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf-8")


def test_installs_lists_user_then_repository_installs(home, tmp_path):
    write_install(
        home,
        home / ".daily-dev" / "config.json",
        {"claude": {"ref": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"}, "codex": {}},
    )
    write_install(home, home / ".daily-dev" / "projects" / "r.json", {"codex": {"root": "/r", "instructions": "X.md"}})
    found = [(t.edition.name, str(t.scope), t.root) for t in target.installs(home)]
    assert found == [("claude", "user", None), ("codex", "repository", target.Path("/r"))]


def test_active_finds_the_main_checkouts_install_from_a_linked_worktree(home, tmp_path):
    root = make_repo(tmp_path / "main")
    git(root, "worktree", "add", "-q", str(tmp_path / "linked"), "-b", "side")
    write_install(home, home / ".daily-dev" / "projects" / "m.json", {"claude": {"root": str(root)}})
    write_install(
        home, home / ".daily-dev" / "config.json", {"claude": {"ref": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"}}
    )
    found = target.active(editions.CLAUDE, tmp_path / "linked", home=home)
    assert found is not None
    assert found.root == root
    elsewhere = target.active(editions.CLAUDE, tmp_path, home=home)
    assert elsewhere is not None
    assert elsewhere.scope is Scope.user
    assert target.active(editions.CODEX, tmp_path, home=home) is None


def test_scope_conflicts(home, tmp_path):
    assert target.scope_conflicts(editions.CLAUDE, Scope.repository, {"dd-alpha"}, home=home) == []
    (home / ".claude" / "skills" / "dd-alpha").mkdir(parents=True)
    assert (
        "holds Daily-Dev skills (dd-alpha)"
        in target.scope_conflicts(editions.CLAUDE, Scope.repository, {"dd-alpha"}, home=home)[0]
    )
    write_install(
        home, home / ".daily-dev" / "config.json", {"claude": {"ref": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"}}
    )
    assert (
        "User-scope Claude Code install"
        in target.scope_conflicts(editions.CLAUDE, Scope.repository, set(), home=home)[0]
    )
    write_install(home, home / ".daily-dev" / "projects" / "r.json", {"claude": {"root": "/r"}})
    assert target.scope_conflicts(editions.CODEX, Scope.user, set(), home=home) == []
    assert "/r" in target.scope_conflicts(editions.CLAUDE, Scope.user, set(), home=home)[0]


def test_hook_commands_per_scope(home, tmp_path):
    user = target.resolve(editions.CLAUDE, Scope.user, home=home)
    assert user.hook_command("dd-x.sh") == f"{home}/.daily-dev/hooks/claude/dd-x.sh"
    repo = target.resolve(editions.CODEX, Scope.repository, make_repo(tmp_path / "r"), home=home)
    assert repo.hook_command("dd-x.sh") == (
        'f="$(git rev-parse --show-toplevel 2>/dev/null)"/.codex/hooks/dd-x.sh; [ ! -x "$f" ] || exec "$f"'
    )
    assert repo.to_json()["settings"] == {
        "toml": f"{repo.root}/.codex/config.toml",
        "h": f"{repo.root}/.codex/hooks.json",
    }


def test_selected_editions():
    assert [e.name for e in editions.selected("all")] == ["claude", "codex"]
    assert [e.name for e in editions.selected("codex")] == ["codex"]
    assert editions.CLAUDE.features() == ("secretProtection", "taskContinuation", "pythonShims")


def test_a_record_without_a_root_yet_belongs_to_the_repository(home, tmp_path):
    root = make_repo(tmp_path / "repo")
    hint = home / ".daily-dev" / "projects" / f"{target.record_id(str(root))}.json"
    write_install(home, hint, {"claude": {"excludeSkills": ["dd-x"]}})
    resolved = target.resolve(editions.CLAUDE, Scope.repository, root, home=home)
    assert resolved.record == hint
    assert resolved.collision is None


def test_record_ids_work_on_bytes_that_are_not_utf8():
    import os

    assert target.record_id(os.fsdecode(b"/caf\xe9")) == "-caf-"


def test_editions_and_targets_can_be_hashed(home):
    assert len({editions.CLAUDE, editions.CODEX, editions.CLAUDE}) == 2
    assert hash(target.resolve(editions.CODEX, Scope.user, home=home))


def test_shown_names_a_path_from_the_home_folder(home, tmp_path):
    assert target.shown(home / ".codex" / "config.toml", home) == "~/.codex/config.toml"
    assert target.shown(tmp_path / "ch" / "config.toml", home) == str(tmp_path / "ch" / "config.toml")


def test_the_trust_and_global_instructions_options_name_the_config_home(home, tmp_path, monkeypatch):
    from daily_dev.ops import questions
    from daily_dev.ops.base import Context, Workspace
    from tests.fixtures import make_full_clone

    make_full_clone(home)

    def described(t):
        ctx = Context(Workspace(home, dry_run=True), t, home / ".daily-dev" / "repo", {}, "clone")
        return json.dumps([[o.description for o in q.options] for q in questions.for_edition(ctx)])

    root = make_repo(tmp_path / "repo")
    repo = target.resolve(editions.CODEX, Scope.repository, root, home=home)
    user = target.resolve(editions.CODEX, Scope.user, home=home)
    assert "~/.codex/config.toml" in described(repo) and "~/.codex/AGENTS.md, for every project" in described(user)
    monkeypatch.setenv("CODEX_HOME", str(tmp_path / "ch"))
    assert f"{tmp_path}/ch/config.toml" in described(repo)
    assert f"{tmp_path}/ch/AGENTS.md, for every project" in described(user)
