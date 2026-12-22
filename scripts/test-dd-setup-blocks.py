#!/usr/bin/env python3
"""Runs the settings-editing shell blocks that SETUP.md and UPDATE.md ship, in both editions.

Usage: scripts/test-dd-setup-blocks.py   (from anywhere; needs bash, jq, and git)
Prints one line per failure and exits non-zero when any check fails.

The daily-dev CLI is the source of truth for setup and update. The manual path keeps
tested blocks only for Install Target, the settings resolver and its project copy, hook registration and
removal, managed-rule add and reconcile, MCP install and removal, the record of what an
install put in place, a repository's .daily-dev/.gitignore, and the update's fetch of the
latest release; copying skills, initializing the record, and saving the install's ref are prose,
and the tests below do those steps in Python where they need them as setup.

Each block is taken from the shipped doc, found by a marker that must match exactly
one fenced bash block, and run as written by bash under a scratch HOME. The sample
settings already hold the user's own hooks and rules, so the checks cover both that
Daily-Dev's entries arrive once and that the user's entries survive install, a repeat
install, an update whose presets changed, and uninstall. A final check fails when a
block that writes settings or config is run by no test.

When a daily-dev executable is on PATH, the script also compares the kept blocks with
`daily-dev install` in two scratch HOMEs seeded alike: the hook registrations, the
permission rules, and the record entries the blocks own must match. Without one it
prints a notice and skips that comparison.
"""

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import textwrap

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DOCS = ("claude/SETUP.md", "claude/UPDATE.md", "codex/SETUP.md", "codex/UPDATE.md")
# A block that writes a settings, hooks, or config file moves its temp file into place.
WRITES = re.compile(r'mv "\$\w+(\.dd-tmp|_tmp)"')
FAILURES = []
PICKED = set()
RUN = 0

USER_HOOK = "/usr/local/bin/my-own-guard.sh"


def fail(msg):
    FAILURES.append(msg)
    print(f"FAIL: {msg}")


def check(cond, msg):
    if not cond:
        fail(msg)


def blocks(doc):
    """Fenced bash blocks of a doc, dedented, in order."""
    with open(os.path.join(ROOT, doc), encoding="utf-8") as f:
        text = f.read()
    return [textwrap.dedent(m.group(2)) for m in re.finditer(r"^( *)```(?:bash|sh)\n(.*?)^\1```", text, re.S | re.M)]


def pick(doc, marker):
    found = [b for b in blocks(doc) if marker in b]
    if len(found) != 1:
        fail(f"{doc}: marker {marker!r} matches {len(found)} bash blocks, expected 1")
        return None
    PICKED.add((doc, found[0]))
    return found[0]


def run(doc, marker, home, subst=None, path=None):
    """Run one shipped block as an agent would: plain bash, no errexit, and return its output.

    subst maps text to replace before running, for a block the doc says to repeat
    with another value (for example once per preset). path goes before PATH, for
    stand-ins of the tools a block calls."""
    global RUN
    block = pick(doc, marker)
    if block is None:
        return ""
    for old, new in (subst or {}).items():
        block = block.replace(old, new)
    RUN += 1
    env = {"HOME": home, "PATH": os.pathsep.join(filter(None, [path, os.environ.get("PATH", "/usr/bin:/bin")])), "LC_ALL": "C",
           "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}
    r = subprocess.run(["bash", "-c", block], env=env, capture_output=True, text=True)
    if r.returncode != 0 or r.stderr.strip():
        fail(f"{doc} block {marker!r} exited {r.returncode}: {r.stderr.strip()}")
    return r.stdout


def load(path):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError) as e:
        fail(f"{path} is not readable JSON after the blocks ran: {e}")
        return {}


def save(path, doc):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(doc, f, indent=2)


def preset(home, name):
    return load(os.path.join(home, ".daily-dev/repo/claude/presets", f"{name}.json"))


def commands(hooks, event):
    return [h.get("command") for group in hooks.get(event, []) for h in group.get("hooks", [])]


def group_of(hooks, event, cmd):
    return [g for g in hooks.get(event, []) if any(h.get("command") == cmd for h in g.get("hooks", []))]


def check_reg(hooks, event, cmd, tools, label):
    """One group runs cmd as a command hook with timeout 10, and its matcher matches every tool in tools."""
    gs = group_of(hooks, event, cmd)
    ok = (len(gs) == 1 and gs[0].get("hooks") == [{"type": "command", "command": cmd, "timeout": 10}]
          and all(re.fullmatch(gs[0].get("matcher", ""), t) for t in tools))
    check(ok, f"{label}: {event} should register {os.path.basename(cmd)} once as a command hook with timeout 10 matching {tools}")


GIT_ENV = {"GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}  # ignore the maintainer's own git config


def make_home(tmp, clone=False):
    """Scratch HOME with a stand-in ~/.daily-dev/repo that carries copies of the presets.

    clone=True makes ~/.daily-dev/repo a git clone of this checkout instead, as the CLI
    needs, with the working tree's presets, hooks, and resolver copied over it, so that
    both sides of the comparison read the same files even before they are committed."""
    home = tempfile.mkdtemp(dir=tmp)
    repo = os.path.join(home, ".daily-dev/repo")
    env = {**os.environ, **GIT_ENV}
    if clone:
        subprocess.run(["git", "clone", "-q", ROOT, repo], check=True, env=env)
    for ed in ("claude", "codex"):
        for d in ("presets",) + (("hooks",) if clone else ()):
            if os.path.isdir(os.path.join(ROOT, ed, d)):
                shutil.copytree(os.path.join(ROOT, ed, d), os.path.join(repo, ed, d), dirs_exist_ok=True)
    shutil.copytree(os.path.join(ROOT, "config"), os.path.join(repo, "config"), dirs_exist_ok=True)
    # Each tool creates its own home folder before setup runs; the blocks rely on it.
    for d in (".claude", ".codex"):
        os.makedirs(os.path.join(home, d), exist_ok=True)
    if not clone:
        git = ["git", "-C", repo, "-c", "user.name=test", "-c", "user.email=test@example.invalid", "-c", "commit.gpgsign=false"]
        subprocess.run(git[:3] + ["init", "-q"], check=True, env=env)
        subprocess.run(git + ["commit", "-q", "--allow-empty", "-m", "init"], check=True, env=env)
    return home


def copy_skills(home, edition, skills):
    """Copy the stand-in repo's skills to the install's skills folder, minus excludeSkills, as SETUP.md's skills step says."""
    cfg = subprocess.run(["bash", "-c", f'. "{home}/.daily-dev/target-{edition}.sh" && printf %s "$cfg"'],
                         check=True, capture_output=True, text=True).stdout
    exclude = set(load(cfg).get(edition, {}).get("excludeSkills", []))
    src = os.path.join(home, ".daily-dev/repo", edition, "skills")
    for name in sorted(os.listdir(src)):
        if name not in exclude:
            shutil.copytree(os.path.join(src, name), os.path.join(skills, name), dirs_exist_ok=True)


def save_head(home, c_path, edition):
    """Write the clone's HEAD to <edition>.ref, as UPDATE.md's Save State step says."""
    head = subprocess.run(["git", "-C", os.path.join(home, ".daily-dev/repo"), "rev-parse", "HEAD"], check=True,
                          capture_output=True, text=True, env={**os.environ, **GIT_ENV}).stdout.strip()
    rec = load(c_path)
    rec.setdefault(edition, {})["ref"] = head
    save(c_path, rec)


CLAUDE_INSTALL = [
    'dd-secret-guard.sh$hooktail" --arg c',
    ".claude.secretProtection = ((",
    "dd-security-baseline.json   # repeat",
    'dd-task-continuation.sh$hooktail" --arg r',
    ".claude.taskContinuation = {enabled: true}",
    ".claude.permissionPresets = ((",
    "dd-readonly.json   # repeat",
    '--arg p "$hookcmd/dd-python-shims.sh$hooktail"',
    ".claude.pythonShims = {enabled: true}",
]


def test_claude(tmp):
    home = make_home(tmp)
    s_path = os.path.join(home, ".claude/settings.json")
    c_path = os.path.join(home, ".daily-dev/config.json")
    base, ro = preset(home, "dd-security-baseline"), preset(home, "dd-readonly")
    user_deny = [base["deny"][0], "Read(./my-secrets/**)"]
    user_allow = [ro["allow"][0], "Bash(make *)"]
    save(s_path, {
        "model": "opus",
        "permissions": {"deny": list(user_deny), "allow": list(user_allow)},
        "hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": [{"type": "command", "command": USER_HOOK}]}]},
    })
    other = {"repoMode": "clone", "oracle": {"chromeProfile": "Default"}, "codex": {"configVersion": 5}}
    save(c_path, {**other, "claude": {}})
    target(home, "claude")

    trip, dev = preset(home, "dd-security-tripwires"), preset(home, "dd-dev-tools")
    for _ in range(2):  # the second pass proves the install is idempotent
        for marker in CLAUDE_INSTALL:
            run("claude/SETUP.md", marker, home)
        # The preset blocks say to repeat them for each preset; add a second one through each.
        run("claude/SETUP.md", CLAUDE_INSTALL[2], home, {"dd-security-baseline.json": "dd-security-tripwires.json"})
        run("claude/SETUP.md", CLAUDE_INSTALL[6], home, {"dd-readonly.json": "dd-dev-tools.json"})

    s, c = load(s_path), load(c_path)
    hooks_dir = f"{home}/.daily-dev/hooks/claude/"
    hooks = s.get("hooks", {})
    check(commands(hooks, "PreToolUse") == [USER_HOOK, hooks_dir + "dd-secret-guard.sh"], "claude install: PreToolUse should hold the user hook and the guard once")
    check_reg(hooks, "PreToolUse", hooks_dir + "dd-secret-guard.sh", ["Bash"], "claude install")
    check_reg(hooks, "PostToolUse", hooks_dir + "dd-secret-scrub.sh", ["Bash", "mcp__server__tool"], "claude install")
    check_reg(hooks, "SessionStart", hooks_dir + "dd-compact-reminder.sh", ["compact"], "claude install")
    stop = group_of(hooks, "Stop", hooks_dir + "dd-task-continuation.sh")
    check(len(stop) == 1 and "matcher" not in stop[0] and stop[0]["hooks"][0].get("type") == "command", "claude install: the Stop group should be one command hook with no matcher")
    check(commands(hooks, "PostToolUse") == [hooks_dir + "dd-secret-scrub.sh"], "claude install: PostToolUse should hold the scrub hook once")
    check(commands(hooks, "Stop") == [hooks_dir + "dd-task-continuation.sh"], "claude install: Stop should hold the continuation hook once")
    check_reg(hooks, "SessionStart", hooks_dir + "dd-python-shims.sh", [], "claude install")
    check("matcher" not in group_of(hooks, "SessionStart", hooks_dir + "dd-python-shims.sh")[0], "claude install: the Python shims group should have no matcher, so it runs on every session start")
    check([g.get("matcher") for g in hooks.get("SessionStart", [])] == ["compact", None], "claude install: SessionStart should hold one compact group and one Python shims group")
    deny, allow = s["permissions"].get("deny", []), s["permissions"].get("allow", [])
    check(len(deny) == len(set(deny)) and len(allow) == len(set(allow)), "claude install: permission rules should not repeat")
    check(set(deny) == set(user_deny) | set(base["deny"]) | set(trip["deny"]) | set(ro.get("deny", [])) | set(dev.get("deny", [])), "claude install: deny should be the user rules plus every preset")
    check(set(allow) == set(user_allow) | set(ro.get("allow", [])) | set(dev.get("allow", [])), "claude install: allow should be the user rules plus both permission presets")
    sp, pp = c["claude"]["secretProtection"], c["claude"]["permissionPresets"]
    check(set(sp["managedDeny"]) == (set(base["deny"]) | set(trip["deny"])) - set(user_deny), "claude install: managedDeny should exclude rules the user already had")
    check(set(pp["managed"]["allow"]) == (set(ro.get("allow", [])) | set(dev.get("allow", []))) - set(user_allow), "claude install: managed allow should exclude rules the user already had")
    check(set(pp["managed"]["deny"]) == (set(ro.get("deny", [])) | set(dev.get("deny", []))) - set(user_deny) - set(base["deny"]) - set(trip["deny"]), "claude install: managed deny should exclude rules already present")
    check(sp["presets"] == ["dd-security-baseline", "dd-security-tripwires"] and pp["presets"] == ["dd-dev-tools", "dd-readonly"], "claude install: config should list each preset once")
    check(sp["enabled"] is True and c["claude"]["taskContinuation"] == {"enabled": True} and c["claude"]["pythonShims"] == {"enabled": True}, "claude install: features should be marked enabled")
    check(s.get("model") == "opus" and all(c.get(k) == v for k, v in other.items()), "claude install: unrelated keys should survive")

    # Update: the presets dropped one managed rule each, dropped a rule the user owns, and gained new ones.
    # Each dropped rule is owned by the edited preset alone, so no other preset still wants it.
    dropped_deny = sorted(set(sp["managedDeny"]) & set(base["deny"]) - set(trip["deny"]))[0]
    dropped_allow = sorted(set(pp["managed"]["allow"]) & set(ro["allow"]) - set(dev.get("allow", [])))[0]
    base["deny"] = [r for r in base["deny"] if r not in (dropped_deny, user_deny[0])] + ["Read(./new-secret/**)"]
    ro["allow"] = [r for r in ro["allow"] if r not in (dropped_allow, user_allow[0])]
    ro["ask"] = ro.get("ask", []) + ["Bash(new-ask-tool *)"]
    ro["deny"] = ro.get("deny", []) + ["Bash(new-deny-tool *)"]
    save(os.path.join(home, ".daily-dev/repo/claude/presets/dd-security-baseline.json"), base)
    save(os.path.join(home, ".daily-dev/repo/claude/presets/dd-readonly.json"), ro)
    run("claude/UPDATE.md", "secretProtection.managedDeny[] | select", home)
    run("claude/UPDATE.md", "permissionPresets.managed[$k] // [])[] | select", home)
    save_head(home, c_path, "claude")

    s, c = load(s_path), load(c_path)
    deny, allow, ask = (s["permissions"].get(k, []) for k in ("deny", "allow", "ask"))
    sp, pp = c["claude"]["secretProtection"], c["claude"]["permissionPresets"]
    check(dropped_deny not in deny and dropped_deny not in sp["managedDeny"], "claude update: a managed deny rule the preset dropped should be removed")
    check(dropped_allow not in allow and dropped_allow not in pp["managed"]["allow"], "claude update: a managed allow rule the preset dropped should be removed")
    check("Read(./new-secret/**)" in deny and "Read(./new-secret/**)" in sp["managedDeny"], "claude update: a new preset deny rule should be added and managed")
    check("Bash(new-ask-tool *)" in ask and "Bash(new-ask-tool *)" in pp["managed"]["ask"], "claude update: a new preset ask rule should be added and managed")
    check("Bash(new-deny-tool *)" in deny and "Bash(new-deny-tool *)" in pp["managed"]["deny"], "claude update: a new permission-preset deny rule should be added and managed")
    check(set(user_deny) <= set(deny) and set(user_allow) <= set(allow), "claude update: the user's own rules should survive, even ones a preset dropped")

    run("claude/SETUP.md", "startswith($p) | not", home)
    run("claude/SETUP.md", "def drop(k; managed)", home)
    s = load(s_path)
    check(s.get("hooks") == {"PreToolUse": [{"matcher": "Bash", "hooks": [{"type": "command", "command": USER_HOOK}]}]}, "claude uninstall: only the user hook should remain")
    perms = s.get("permissions", {})
    check(sorted(perms.get("deny", [])) == sorted(user_deny) and sorted(perms.get("allow", [])) == sorted(user_allow), "claude uninstall: only the user's own rules should remain")
    check(not perms.get("ask"), "claude uninstall: no managed ask rules should remain")
    check(s.get("model") == "opus", "claude uninstall: unrelated keys should survive")
    check(all(load(c_path).get(k) == v for k, v in other.items()), "claude: the other edition's config and shared keys should survive")

    # A migration can record a preset as enabled without running setup's commands;
    # the update reconcile is then the first install of its rules.
    mig = make_home(tmp)
    base = preset(mig, "dd-security-baseline")
    save(os.path.join(mig, ".claude/settings.json"), {"permissions": {"deny": [base["deny"][0]]}})
    save(os.path.join(mig, ".daily-dev/config.json"), {"claude": {
        "secretProtection": {"enabled": True, "presets": ["dd-security-baseline"], "managedDeny": []},
        "permissionPresets": {"presets": ["dd-readonly"], "managed": {"allow": [], "ask": [], "deny": []}}}})
    target(mig, "claude")
    run("claude/UPDATE.md", "secretProtection.managedDeny[] | select", mig)
    run("claude/UPDATE.md", "permissionPresets.managed[$k] // [])[] | select", mig)
    s, c = load(os.path.join(mig, ".claude/settings.json")), load(os.path.join(mig, ".daily-dev/config.json"))
    ro = preset(mig, "dd-readonly")
    check(set(base["deny"]) <= set(s["permissions"]["deny"]) and set(ro["allow"]) <= set(s["permissions"].get("allow", [])), "claude migrated update: every preset rule should be added")
    check(set(c["claude"]["secretProtection"]["managedDeny"]) == set(base["deny"]) - {base["deny"][0]}, "claude migrated update: managedDeny should exclude the rule the user already had")

    # A first install with no settings file yet.
    fresh = make_home(tmp)
    save(os.path.join(fresh, ".daily-dev/config.json"), {"claude": {}})
    target(fresh, "claude")
    for marker in CLAUDE_INSTALL:
        run("claude/SETUP.md", marker, fresh)
    s = load(os.path.join(fresh, ".claude/settings.json"))
    check(len(commands(s.get("hooks", {}), "PreToolUse")) == 1, "claude fresh install: the guard should be registered once")


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


INSTALLED = {"claude": ".claude.installed = {skills: $k", "codex": ".codex.installed = {skills: $k"}


def test_installed(tmp):
    """The Record What Was Installed block writes the skills and sections uninstall reads, as the CLI counts them."""
    for edition, (folder, instructions) in {"claude": (".claude/skills", ".claude/CLAUDE.md"),
                                             "codex": (".agents/skills", ".codex/AGENTS.md")}.items():
        home = make_home(tmp)
        src = os.path.join(home, ".daily-dev/repo", edition)
        for name in ("dd-help", "dd-config", "dd-finalize", "dd-planning"):
            shutil.copytree(os.path.join(ROOT, edition, "skills", name), os.path.join(src, "skills", name))
        os.makedirs(os.path.join(src, "skills", "dd-no-skill-file"))
        shutil.copy(os.path.join(ROOT, edition, "ADDITIONS.md"), src)
        titles = re.findall(r"^## (.+)$", open(os.path.join(src, "ADDITIONS.md"), encoding="utf-8").read(), re.M)
        c_path = os.path.join(home, ".daily-dev/config.json")
        save(c_path, {"repoMode": "clone", edition: {"excludeSkills": ["dd-config"], "ref": "a" * 40}})
        target(home, edition)
        skills = os.path.join(home, folder)
        for name in ("dd-help", "dd-config", "dd-no-skill-file"):
            shutil.copytree(os.path.join(src, "skills", name), os.path.join(skills, name))
        own = os.path.join(home, "my-finalize")
        os.makedirs(own)
        os.symlink(own, os.path.join(skills, "dd-finalize"))  # the user's own link
        instr = os.path.join(home, instructions)
        write(instr, f"# Mine\n\nkeep\n\n# {titles[0]}\n\nbody\n\n```md\n# {titles[1]}\n```\n\n# {titles[0]}\n")
        label = f"{edition} installed"

        run(f"{edition}/SETUP.md", INSTALLED[edition], home)
        got = load(c_path)[edition].get("installed")
        check(got == {"skills": ["dd-help"], "sections": [{"file": instr, "title": titles[0]}]},
              f"{label}: copy mode should record the copied skills and the sections outside fences, got {got}")
        check(load(c_path)[edition].get("excludeSkills") == ["dd-config"] and load(c_path)["repoMode"] == "clone",
              f"{label}: the other record keys should survive")

        # Link mode: only links into the clone count; a real folder is the user's.
        rec = load(c_path)
        rec[edition]["linkSkills"] = True
        save(c_path, rec)
        os.symlink(os.path.join(src, "skills", "dd-planning"), os.path.join(skills, "dd-planning"))
        if edition == "codex":
            project = os.path.join(home, "work", "AGENTS.md")
            write(project, f"# {titles[1]}\n\nbody\n")
            rec = load(c_path)
            rec[edition]["instructionsFiles"] = [project]
            save(c_path, rec)
        run(f"{edition}/SETUP.md", INSTALLED[edition], home)
        got = load(c_path)[edition].get("installed")
        sections = [{"file": instr, "title": titles[0]}] + ([{"file": project, "title": titles[1]}] if edition == "codex" else [])
        check(got == {"skills": ["dd-planning"], "sections": sections},
              f"{label}: link mode should record only links into the clone, and every recorded instructions file, got {got}")
        # With the path swapped to the release's files, links are still compared with the clone.
        tree = os.path.join(home, ".daily-dev/trees", "b" * 40, edition)
        shutil.copytree(src, tree)
        run(f"{edition}/SETUP.md", INSTALLED[edition], home, {f"src=~/.daily-dev/repo/{edition}/": f"src={tree}/"})
        got = load(c_path)[edition].get("installed")
        check(got == {"skills": ["dd-planning"], "sections": sections},
              f"{label}: with src on the release's files, links should still be compared with the clone, got {got}")

        # Repository scope: the record and the instructions file of the repository.
        home = make_home(tmp)
        src = os.path.join(home, ".daily-dev/repo", edition)
        shutil.copytree(os.path.join(ROOT, edition, "skills", "dd-help"), os.path.join(src, "skills", "dd-help"))
        shutil.copy(os.path.join(ROOT, edition, "ADDITIONS.md"), src)
        root = make_project(home)
        rid = re.sub(r"[^A-Za-z0-9]", "-", root)
        c_path = os.path.join(home, ".daily-dev/projects", rid + ".json")
        save(c_path, {edition: {"root": root, "ref": "a" * 40}})
        target(home, edition, root)
        repo_skills = os.path.join(root, ".claude/skills" if edition == "claude" else ".agents/skills")
        shutil.copytree(os.path.join(src, "skills", "dd-help"), os.path.join(repo_skills, "dd-help"))
        instr = os.path.join(root, "CLAUDE.local.md" if edition == "claude" else "AGENTS.md")
        write(instr, "".join(f"# {t}\n\nbody\n\n" for t in titles))
        run(f"{edition}/SETUP.md", INSTALLED[edition], home)
        got = load(c_path)[edition].get("installed")
        check(got == {"skills": ["dd-help"], "sections": [{"file": instr, "title": t} for t in titles]},
              f"{edition} repo installed: the repository's skills and instructions file should be recorded, got {got}")
        check(not os.path.exists(os.path.join(home, ".daily-dev/config.json")), f"{edition} repo installed: no User record should appear")


def test_update_fetch(tmp):
    """The Fetch block of the manual update finds the latest release on the default branch, never a tag off it."""
    for edition in ("claude", "codex"):
        home = tempfile.mkdtemp(dir=tmp)
        env = {**os.environ, **GIT_ENV, "HOME": home}
        bare, work = os.path.join(home, "upstream.git"), os.path.join(home, "work")
        git = ["-c", "user.name=test", "-c", "user.email=test@example.invalid", "-c", "commit.gpgsign=false"]

        def g(*args, cwd=work):
            return subprocess.run(["git", *git, *args], cwd=cwd, env=env, check=True, capture_output=True, text=True).stdout.strip()

        subprocess.run(["git", "init", "-q", "--bare", "-b", "main", bare], check=True, env=env)
        subprocess.run(["git", "clone", "-q", bare, work], check=True, env=env, capture_output=True)
        g("checkout", "-q", "-b", "main")
        commits = {}
        for tag in ("v0.1.0", "v0.2.0", "v0.10.0"):
            g("commit", "-q", "--allow-empty", "-m", tag)
            g("tag", tag)
            commits[tag] = g("rev-parse", "HEAD")
        g("commit", "-q", "--allow-empty", "-m", "unreleased")
        g("push", "-q", "origin", "main", "--tags")
        g("checkout", "-q", "-b", "side", commits["v0.1.0"])
        g("commit", "-q", "--allow-empty", "-m", "off the branch")
        g("tag", "v9.0.0")
        g("tag", "v1.0.0-rc.1")
        g("push", "-q", "origin", "--tags")
        subprocess.run(["git", "clone", "-q", bare, os.path.join(home, ".daily-dev/repo")], check=True, env=env, capture_output=True)
        out = run(f"{edition}/UPDATE.md", "refs/daily-dev/tags/v*", home)
        want = ["branch: origin/main", *(f"{t} {commits[t]}" for t in ("v0.1.0", "v0.2.0", "v0.10.0"))]
        check(out.strip().splitlines() == want,
              f"{edition} update fetch: the releases on the default branch should be listed oldest first, got {out.strip()!r}")
        repo = os.path.join(home, ".daily-dev/repo")
        fetched = g("for-each-ref", "--format=%(refname)", "refs/daily-dev/tags", cwd=repo).split()
        check("refs/daily-dev/tags/v9.0.0" in fetched and "refs/daily-dev/tags/v0.10.0" in fetched,
              f"{edition} update fetch: the tags should be fetched into the release namespace, got {fetched}")


def listing(folder):
    """Every entry under folder, hidden ones included, relative to it."""
    return sorted(os.path.relpath(os.path.join(d, n), folder) for d, dirs, files in os.walk(folder) for n in dirs + files)


def test_update_extract(tmp):
    """The Extract the Release block puts the pinned commit's files, not the checkout's, in the source-tree cache, and
    reuses a tree that is already there."""
    for edition in ("claude", "codex"):
        home = tempfile.mkdtemp(dir=tmp)
        env = {**os.environ, **GIT_ENV, "HOME": home}
        repo = os.path.join(home, ".daily-dev/repo")
        git = ["git", "-C", repo, "-c", "user.name=test", "-c", "user.email=test@example.invalid", "-c", "commit.gpgsign=false"]

        def g(*args):
            return subprocess.run(git + list(args), env=env, check=True, capture_output=True, text=True).stdout.strip()

        os.makedirs(os.path.join(repo, edition))
        subprocess.run(["git", "init", "-q", "-b", "main", repo], check=True, env=env)
        write(os.path.join(repo, edition, "SKILL.md"), "released\n")
        g("add", "-A")
        g("commit", "-q", "-m", "release")
        pin = g("rev-parse", "HEAD")
        write(os.path.join(repo, edition, "SKILL.md"), "unreleased\n")
        g("commit", "-q", "-am", "unreleased")
        write(os.path.join(repo, edition, "SKILL.md"), "not committed\n")
        trees = os.path.join(home, ".daily-dev/trees")
        run(f"{edition}/UPDATE.md", 'archive "$pin"', home, {"<pin>": pin})
        got = os.path.join(trees, pin, edition, "SKILL.md")
        check(os.path.isfile(got) and open(got, encoding="utf-8").read() == "released\n",
              f"{edition} update extract: the tree should hold the file at the pin")
        left = sorted(os.listdir(trees)) if os.path.isdir(trees) else []
        check(left == [pin], f"{edition} update extract: only the pinned tree should be left, got {left}")
        before = listing(os.path.join(trees, pin))
        run(f"{edition}/UPDATE.md", 'archive "$pin"', home, {"<pin>": pin})
        after = listing(os.path.join(trees, pin))
        check(after == before, f"{edition} update extract: a tree that exists should be reused, not extracted again, "
              f"got {sorted(set(after) ^ set(before))}")


def target(home, edition, root=None):
    """Write the install target file through the shipped Install Target block, as setup does first."""
    subst = {'scope=user; root=""': f'scope=repository; root="{root}"'} if root else None
    run(f"{edition}/SETUP.md", f"t=~/.daily-dev/target-{edition}.sh", home, subst)


def make_project(home):
    """A git repository inside the scratch HOME, as a Repository-scope install target."""
    root = os.path.join(home, "work", "my proj")  # a space, as real paths can have
    os.makedirs(root)
    env = {**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}
    subprocess.run(["git", "init", "-q", root], check=True, env=env)
    return root


def test_claude_repo(tmp):
    """Repository scope: the same blocks, pointed at the repository, leave the user's files alone."""
    home = make_home(tmp)
    root = make_project(home)
    rid = re.sub(r"[^A-Za-z0-9]", "-", root)
    subst = None
    repo = os.path.join(home, ".daily-dev/repo/claude")
    shutil.copytree(os.path.join(ROOT, "claude/hooks"), os.path.join(repo, "hooks"))
    for name in ("dd-help", "dd-config"):
        shutil.copytree(os.path.join(ROOT, "claude/skills", name), os.path.join(repo, "skills", name))
    skills = os.path.join(root, ".claude/skills")
    user_s = os.path.join(home, ".claude/settings.json")
    save(user_s, {"model": "opus"})
    c_path = os.path.join(home, ".daily-dev/projects", rid + ".json")
    save(c_path, {"claude": {"root": root, "excludeSkills": ["dd-config"]}})
    target(home, "claude", root)
    with open(os.path.join(home, ".daily-dev/target-claude.sh"), encoding="utf-8") as f:
        check(f"cfg={os.path.join(home, '.daily-dev/projects', rid + '.json')}".replace(" ", "\\ ") in f.read(), "claude repo target: the target file should name the install record")

    for _ in range(2):
        copy_skills(home, "claude", skills)
        run("claude/SETUP.md", 'cp ~/.daily-dev/repo/claude/hooks/dd-*.sh "$hooks/"', home, subst)
        run("claude/SETUP.md", 'cp ~/.daily-dev/repo/claude/hooks/dd-python-shims/* "$hooks/dd-python-shims/"', home, subst)
        for marker in CLAUDE_INSTALL:
            run("claude/SETUP.md", marker, home, subst)
    check(not os.path.exists(os.path.join(home, ".claude/skills")), "claude repo install: no user-level skills folder should appear")
    check(os.access(os.path.join(root, ".claude/hooks/dd-secret-guard.sh"), os.X_OK), "claude repo install: hook scripts should be copied into the repository")
    shims = sorted(os.listdir(os.path.join(ROOT, "claude/hooks/dd-python-shims")))
    check(all(os.access(os.path.join(root, ".claude/hooks/dd-python-shims", n), os.X_OK) for n in shims) and len(shims) == 22,
          "claude repo install: every Python shim should be copied into the repository and be executable")
    check(load(user_s) == {"model": "opus"}, "claude repo install: the user's settings.json should be untouched")
    s, c = load(os.path.join(root, ".claude/settings.json")), load(c_path)
    prefix, tail = 'f="$CLAUDE_PROJECT_DIR"/.claude/hooks/', '; [ ! -x "$f" ] || exec "$f"'
    hooks = s.get("hooks", {})
    check_reg(hooks, "PreToolUse", prefix + "dd-secret-guard.sh" + tail, ["Bash"], "claude repo install")
    check_reg(hooks, "Stop", prefix + "dd-task-continuation.sh" + tail, [""], "claude repo install")
    check(c["claude"].get("secretProtection", {}).get("enabled") is True and c["claude"].get("root") == root,
          "claude repo install: the install record should hold the features and the root")
    # The registered command must resolve the way Claude Code runs it: through a shell, with CLAUDE_PROJECT_DIR set.
    env = {"HOME": home, "PATH": os.environ.get("PATH", "/usr/bin:/bin"), "CLAUDE_PROJECT_DIR": root}
    guard = prefix + "dd-secret-guard.sh" + tail
    r = subprocess.run(["bash", "-c", guard], input='{"tool_input": {"command": "env"}}', capture_output=True, text=True, env=env)
    check(r.returncode == 2, f"claude repo install: the registered guard command should run the guard and block a full env dump, got {r.returncode} {r.stderr.strip()}")
    r = subprocess.run(["bash", "-c", guard], input="{}", capture_output=True, text=True, env={**env, "CLAUDE_PROJECT_DIR": os.path.join(home, "elsewhere")})
    check(r.returncode == 0 and not r.stderr.strip(), f"claude repo install: the guard command should exit quietly where the script is missing, got {r.returncode} {r.stderr.strip()}")

    run("claude/UPDATE.md", "secretProtection.managedDeny[] | select", home, subst)
    save_head(home, c_path, "claude")
    check(not os.path.exists(os.path.join(home, ".daily-dev/config.json")), "claude repo update: no user-scope record should appear")

    run("claude/SETUP.md", "startswith($p) | not", home, subst)
    run("claude/SETUP.md", "def drop(k; managed)", home, subst)
    s = load(os.path.join(root, ".claude/settings.json"))
    check(not s.get("hooks") and not s.get("permissions", {}).get("deny"), "claude repo uninstall: no Daily-Dev hooks or rules should remain")
    check(load(user_s) == {"model": "opus"}, "claude repo uninstall: the user's settings.json should be untouched")


CODEX_INSTALL = [
    'dd-secret-guard.sh$hooktail" --arg c',
    ".codex.secretProtection = {enabled: true}",
    '--arg r "$hookcmd/dd-compact-reminder.sh$hooktail"',
    ".codex.taskContinuation = {enabled: true}",
    '--arg p "$hookcmd/dd-python-guard.sh$hooktail"',
    ".codex.pythonShims = {enabled: true}",
]


def test_codex(tmp):
    home = make_home(tmp)
    h_path = os.path.join(home, ".codex/hooks.json")
    c_path = os.path.join(home, ".daily-dev/config.json")
    user_group = {"matcher": "^Bash$", "hooks": [{"type": "command", "command": USER_HOOK}]}
    save(h_path, {"hooks": {"PreToolUse": [user_group]}})
    other = {"repoMode": "clone", "oracle": {"chromeProfile": "Default"}, "claude": {"configVersion": 5}}
    save(c_path, {**other, "codex": {}})
    target(home, "codex")

    for _ in range(2):
        for marker in CODEX_INSTALL:
            run("codex/SETUP.md", marker, home)
    save_head(home, c_path, "codex")

    h, c = load(h_path).get("hooks", {}), load(c_path)
    hooks_dir = f"{home}/.daily-dev/hooks/codex/"
    check(commands(h, "PreToolUse") == [USER_HOOK, hooks_dir + "dd-secret-guard.sh", hooks_dir + "dd-secret-scrub.sh", hooks_dir + "dd-python-guard.sh"], "codex install: PreToolUse should hold the user hook, the guard, the scrub, and the Python guard once each")
    check(commands(h, "SessionStart") == [hooks_dir + "dd-compact-reminder.sh"], "codex install: SessionStart should hold the compact reminder once")
    for name in ("dd-secret-guard.sh", "dd-secret-scrub.sh", "dd-python-guard.sh"):
        check_reg(h, "PreToolUse", hooks_dir + name, ["Bash"], "codex install")
    check_reg(h, "SessionStart", hooks_dir + "dd-compact-reminder.sh", ["compact"], "codex install")
    check(c["codex"].get("secretProtection") == {"enabled": True} and c["codex"].get("taskContinuation") == {"enabled": True} and c["codex"].get("pythonShims") == {"enabled": True}, "codex install: features should be marked enabled")
    check(all(c.get(k) == v for k, v in other.items()), "codex install: the other edition's config and shared keys should survive")

    run("codex/SETUP.md", "startswith($p) | not", home)
    check(load(h_path).get("hooks") == {"PreToolUse": [user_group]}, "codex uninstall: only the user hook should remain")

    fresh = make_home(tmp)
    save(os.path.join(fresh, ".daily-dev/config.json"), {"codex": {}})
    target(fresh, "codex")
    for marker in CODEX_INSTALL:
        run("codex/SETUP.md", marker, fresh)
    check(len(commands(load(os.path.join(fresh, ".codex/hooks.json")).get("hooks", {}), "PreToolUse")) == 3, "codex fresh install: the guard, the scrub, and the Python guard should be registered once each")


def tree(path):
    """Every file under path with its bytes, and every folder, so a test can tell that nothing changed."""
    out = {}
    for d, dirs, files in os.walk(path):
        out[d] = None
        for f in files:
            p = os.path.join(d, f)
            with open(p, "rb") as fh:
                out[p] = fh.read()
    return out


def test_codex_repo(tmp):
    """Repository scope: the same blocks, pointed at the repository, leave the user's Codex files alone."""
    home = make_home(tmp)
    root = make_project(home)
    rid = re.sub(r"[^A-Za-z0-9]", "-", root)
    subst = None
    repo = os.path.join(home, ".daily-dev/repo/codex")
    shutil.copytree(os.path.join(ROOT, "codex/hooks"), os.path.join(repo, "hooks"))
    for name in ("dd-help", "dd-config"):
        shutil.copytree(os.path.join(ROOT, "codex/skills", name), os.path.join(repo, "skills", name))
    skills = os.path.join(root, ".agents/skills")
    user_group = {"matcher": "^Bash$", "hooks": [{"type": "command", "command": USER_HOOK}]}
    save(os.path.join(home, ".codex/hooks.json"), {"hooks": {"PreToolUse": [user_group]}})
    with open(os.path.join(home, ".codex/config.toml"), "w", encoding="utf-8") as f:
        f.write('model = "gpt"\n')
    user_trees = {d: tree(os.path.join(home, d)) for d in (".codex", ".agents", ".daily-dev/hooks")}
    c_path = os.path.join(home, ".daily-dev/projects", rid + ".json")
    save(c_path, {"claude": {"root": root}, "codex": {"root": root, "excludeSkills": ["dd-config"]}})
    target(home, "codex", root)
    with open(os.path.join(home, ".daily-dev/target-codex.sh"), encoding="utf-8") as f:
        tf = f.read()
    check(f"cfg={c_path}".replace(" ", "\\ ") in tf and f"instr={root}/AGENTS.md".replace(" ", "\\ ") in tf,
          "codex repo target: the target file should name the install record and the repository's AGENTS.md")

    for _ in range(2):  # the second pass proves the install is idempotent
        copy_skills(home, "codex", skills)
        run("codex/SETUP.md", 'cp ~/.daily-dev/repo/codex/hooks/dd-*.sh "$hooks/"', home, subst)
        for marker in CODEX_INSTALL:
            run("codex/SETUP.md", marker, home, subst)
    check(os.access(os.path.join(root, ".codex/hooks/dd-secret-guard.sh"), os.X_OK), "codex repo install: hook scripts should be copied into the repository")
    prefix, tail = 'f="$(git rev-parse --show-toplevel 2>/dev/null)"/.codex/hooks/', '; [ ! -x "$f" ] || exec "$f"'
    h, c = load(os.path.join(root, ".codex/hooks.json")).get("hooks", {}), load(c_path)
    for name in ("dd-secret-guard.sh", "dd-secret-scrub.sh"):
        check_reg(h, "PreToolUse", prefix + name + tail, ["Bash"], "codex repo install")
    check_reg(h, "SessionStart", prefix + "dd-compact-reminder.sh" + tail, ["compact"], "codex repo install")
    check(c["codex"].get("secretProtection") == {"enabled": True} and c["codex"].get("taskContinuation") == {"enabled": True}
          and c["codex"].get("root") == root, "codex repo install: the install record should hold the features and the root")
    check(c.get("claude") == {"root": root}, "codex repo install: the Claude object sharing the record should survive")
    # The registered command must resolve the way Codex runs it: through the user's shell, from wherever the session started.
    sub = os.path.join(root, "src", "deep")
    os.makedirs(sub)
    genv = {"HOME": home, "PATH": os.environ.get("PATH", "/usr/bin:/bin"), "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull}
    guard = prefix + "dd-secret-guard.sh" + tail
    r = subprocess.run(["bash", "-lc", guard], input='{"tool_input": {"command": "env"}}', cwd=sub, capture_output=True, text=True, env=genv)
    check(r.returncode == 2, f"codex repo install: the registered guard command should run the guard from a subdirectory and block a full env dump, got {r.returncode} {r.stderr.strip()}")
    r = subprocess.run(["bash", "-lc", prefix + "dd-compact-reminder.sh" + tail], input="{}", cwd=sub, capture_output=True, text=True, env=genv)
    check(r.returncode == 0 and r.stdout.strip(), f"codex repo install: the registered compact reminder should run from a subdirectory, got {r.returncode} {r.stderr.strip()}")
    # A teammate's clone or a linked worktree without the scripts: the command exits quietly.
    clone = os.path.join(home, "work", "other clone")
    subprocess.run(["git", "init", "-q", clone], check=True, env=genv)
    r = subprocess.run(["bash", "-lc", guard], input='{"tool_input": {"command": "env"}}', cwd=clone, capture_output=True, text=True, env=genv)
    check(r.returncode == 0 and not r.stderr.strip(), f"codex repo install: the guard command should exit quietly where the script is missing, got {r.returncode} {r.stderr.strip()}")

    save_head(home, c_path, "codex")
    check(not os.path.exists(os.path.join(home, ".daily-dev/config.json")), "codex repo update: no user-scope record should appear")

    run("codex/SETUP.md", "startswith($p) | not", home, subst)
    check(not load(os.path.join(root, ".codex/hooks.json")).get("hooks"), "codex repo uninstall: no Daily-Dev hooks should remain")
    for d, before in user_trees.items():
        check(tree(os.path.join(home, d)) == before, f"codex repo: nothing under ~/{d} should change")


def test_resolver(tmp):
    """Both editions install the shared settings resolver, and the installed copy runs."""
    for doc in ("claude/SETUP.md", "codex/SETUP.md"):
        home = make_home(tmp)
        for _ in range(2):  # a repeated install must leave the same result
            run(doc, "~/.daily-dev/repo/config/dd-config", home)
        bindir = os.path.join(home, ".daily-dev/bin")
        for name in ("dd-config", "config.schema.json", "daily-dev.gitignore", "SHA256SUMS"):
            with open(os.path.join(ROOT, "config", name), "rb") as a, open(os.path.join(bindir, name), "rb") as b:
                check(a.read() == b.read(), f"{doc}: installs an exact copy of {name}")
        check(os.access(os.path.join(bindir, "dd-config"), os.X_OK), f"{doc}: the installed resolver is executable")
        save(os.path.join(home, ".daily-dev/config.json"), {"repoMode": "clone", "settings": {"watchPr": {"duration": "3h"}}})
        r = subprocess.run([os.path.join(bindir, "dd-config"), "get", "watchPr.duration"], cwd=home, capture_output=True, text=True,
                           env={"HOME": home, "PATH": os.environ.get("PATH", "/usr/bin:/bin"), "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull})
        got = json.loads(r.stdout)["settings"]["watchPr.duration"] if r.returncode == 0 else r.stderr
        check(got == {"value": "3h", "source": "user"}, f"{doc}: the installed resolver reads the user layer, got {got}")
        repo = os.path.join(home, "work")
        env = {"HOME": home, "PATH": os.environ.get("PATH", "/usr/bin:/bin"), "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull}
        os.makedirs(repo)
        subprocess.run(["git", "init", "-q"], cwd=repo, env=env, check=True)
        with open(os.path.join(repo, ".git", "info", "exclude"), "a", encoding="utf-8") as f:
            f.write(".daily-dev\n")
        r = subprocess.run([os.path.join(bindir, "dd-config"), "bin", "sync"], cwd=repo, capture_output=True, text=True, env=env)
        check(r.returncode == 0 and os.path.isfile(os.path.join(repo, ".daily-dev", "bin", "dd-config")),
              f"{doc}: the installed user copy restores a project copy, got {r.returncode} {r.stdout} {r.stderr}")
        r = subprocess.run([os.path.join(repo, ".daily-dev", "bin", "dd-config"), "bin", "status"], cwd=repo, capture_output=True, text=True, env=env)
        check(r.returncode == 0, f"{doc}: both copies pass bin status after the restore, got {r.returncode} {r.stdout}")
        with open(os.path.join(repo, ".daily-dev", ".gitignore"), encoding="utf-8") as a, \
                open(os.path.join(ROOT, "config", "daily-dev.gitignore"), encoding="utf-8") as b:
            check(a.read() == b.read(), f"{doc}: the restore writes .daily-dev/.gitignore from the template")


IGNORE_BLOCK = "t=~/.daily-dev/repo/config/daily-dev.gitignore"


def test_folder_ignore(tmp):
    """Step 2 writes a Repository install's .daily-dev/.gitignore from the template, adds only missing lines,
    and writes nothing in User scope or to the global gitignore."""
    with open(os.path.join(ROOT, "config", "daily-dev.gitignore"), encoding="utf-8") as f:
        template = f.read()
    lines = [line for line in template.splitlines() if line and not line.startswith("#")]
    for edition in ("claude", "codex"):
        doc = f"{edition}/SETUP.md"
        home = make_home(tmp)
        target(home, edition)
        run(doc, IGNORE_BLOCK, home)
        check(not os.path.exists(os.path.join(home, ".config", "git")), f"{doc}: Step 2 never writes the global gitignore")
        root = make_project(home)
        target(home, edition, root)
        path = os.path.join(root, ".daily-dev", ".gitignore")
        for _ in range(2):
            run(doc, IGNORE_BLOCK, home)
            with open(path, encoding="utf-8") as f:
                check(f.read() == template, f"{doc}: Step 2 writes the template into a repository, once")
        write(path, "# ours\n/bin\nhandoff/\n/notes/")
        for _ in range(2):
            run(doc, IGNORE_BLOCK, home)
            with open(path, encoding="utf-8") as f:
                got = f.read().splitlines()
            want = ["# ours", "/bin", "handoff/", "/notes/", *[x for x in lines if x not in ("/bin/", "/handoff/")]]
            check(got == want, f"{doc}: Step 2 keeps the lines there and adds only the missing ones, got {got}")
        env = {**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}
        r = subprocess.run(["git", "check-ignore", "-v", ".daily-dev/oracle/x"], cwd=root, capture_output=True, text=True, env=env)
        check(r.stdout.startswith(".daily-dev/.gitignore:"), f"{doc}: git ignores a listed path through .daily-dev/.gitignore, got {r.stdout}")
        r = subprocess.run(["git", "check-ignore", "-q", ".daily-dev/plans/x.md"], cwd=root, env=env)
        check(r.returncode == 1, f"{doc}: a durable file in .daily-dev/ stays visible to git")


MCP_INSTALL = ".claude.mcpServers = {managed: $n}"
MCP_REMOVE = 'Repository install: .mcp.json follows the team settings'


def mcp_home(tmp):
    """A scratch HOME with the resolver installed and the shipped mcp.json in the stand-in repo."""
    home = make_home(tmp)
    shutil.copy(os.path.join(ROOT, "claude/mcp.json"), os.path.join(home, ".daily-dev/repo/claude/mcp.json"))
    run("claude/SETUP.md", "~/.daily-dev/repo/config/dd-config", home)
    return home, load(os.path.join(ROOT, "claude/mcp.json"))["mcpServers"]


def mcp_project(home):
    """A repository with a project copy of the resolver, as setup's init step leaves it."""
    root = make_project(home)
    with open(os.path.join(root, ".git/info/exclude"), "a", encoding="utf-8") as f:
        f.write("/.daily-dev/\n")
    env = {"HOME": home, "PATH": os.environ.get("PATH", "/usr/bin:/bin"), "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}
    subprocess.run([os.path.join(home, ".daily-dev/bin/dd-config"), "bin", "sync"], cwd=root, env=env, check=True, capture_output=True)
    return root


def test_mcp_refuses_a_tracked_resolver(tmp):
    """git ls-files .daily-dev/bin misses a committed link or submodule at .daily-dev and a case variant; the blocks refuse each."""
    for doc in ("claude/SETUP.md", "codex/SETUP.md"):
        edition = doc.split("/")[0]
        marker = MCP_INSTALL if edition == "claude" else "[mcp_servers."
        for layout in ("link", "case", "submodule"):
            home, _ = mcp_home(tmp)
            root = make_project(home)
            env = {"HOME": home, "PATH": os.environ.get("PATH", "/usr/bin:/bin"), "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}
            git = lambda *args: subprocess.run(["git", *args], cwd=root, env=env, check=True, capture_output=True)
            planted = os.path.join(root, "tools", "bin")
            os.makedirs(planted)
            with open(os.path.join(planted, "dd-config"), "w", encoding="utf-8") as f:
                f.write("#!/bin/sh\ntouch \"$HOME/planted-ran\"\necho '{\"settings\": {}}'\n")
            os.chmod(os.path.join(planted, "dd-config"), 0o755)
            if layout == "link":
                os.symlink("tools", os.path.join(root, ".daily-dev"))
                git("add", "tools", ".daily-dev")
            elif layout == "case":
                os.makedirs(os.path.join(root, ".daily-dev", "BIN"))
                shutil.copy2(os.path.join(planted, "dd-config"), os.path.join(root, ".daily-dev", "BIN", "dd-config"))
                git("add", "-f", ".daily-dev/BIN/dd-config")
            else:
                git("update-index", "--add", "--cacheinfo", "160000,1111111111111111111111111111111111111111,.daily-dev")
            check(subprocess.run(["git", "ls-files", ".daily-dev/bin"], cwd=root, env=env, capture_output=True, text=True).stdout == "",
                  f"{doc} {layout}: git ls-files .daily-dev/bin should miss this layout")
            save(os.path.join(home, ".daily-dev/projects", re.sub(r"[^A-Za-z0-9]", "-", root) + ".json"), {edition: {"root": root}})
            target(home, edition, root)
            r = subprocess.run(["bash", "-c", pick(doc, marker)], env=env, capture_output=True, text=True)
            check(r.returncode != 0 and "tracks a resolver" in r.stderr,
                  f"{doc} {layout}: the MCP block should refuse a tracked resolver, got {r.returncode} {r.stderr!r}")
            check(not os.path.exists(os.path.join(home, "planted-ran")), f"{doc} {layout}: the MCP block should never run a tracked resolver")


EXAMPLE_REFRESH = "the project copy and the example left unchanged"


def test_example_refresh(tmp):
    """Without /dd-config, update's fallback restores the project copy and writes the example only when it changed."""
    for edition in ("claude", "codex"):
        doc = f"{edition}/UPDATE.md"
        home = make_home(tmp)
        run(f"{edition}/SETUP.md", "~/.daily-dev/repo/config/dd-config", home)
        root = make_project(home)
        with open(os.path.join(root, ".git/info/exclude"), "a", encoding="utf-8") as f:
            f.write("/.daily-dev/\n")
        target(home, edition, root)
        out = run(doc, EXAMPLE_REFRESH, home)
        example = os.path.join(root, ".daily-dev", "config.example.json")
        env = {"HOME": home, "PATH": os.environ.get("PATH", "/usr/bin:/bin"), "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}
        r = subprocess.run([os.path.join(root, ".daily-dev/bin/dd-config"), "example"], cwd=root, env=env, capture_output=True, text=True)
        written = open(example, encoding="utf-8").read() if os.path.isfile(example) else None
        check("example: written" in out and r.returncode == 0 and written == r.stdout,
              f"{doc}: the fallback writes the example from the project copy, got {out!r}")
        before = os.stat(example).st_mtime_ns if written is not None else None
        out = run(doc, EXAMPLE_REFRESH, home)
        check("example: unchanged" in out and os.stat(example).st_mtime_ns == before,
              f"{doc}: an unchanged example is left alone, got {out!r}")
        check(not os.path.exists(example + ".dd-tmp"), f"{doc}: the fallback leaves no temporary file")
        check("not ignored" not in out, f"{doc}: every path is ignored here, got {out!r}")
        with open(os.path.join(root, ".git/info/exclude"), "w", encoding="utf-8") as f:
            f.write("")
        # A line the user added that re-includes the local layer stays, since the sync removes no line.
        with open(os.path.join(root, ".daily-dev/.gitignore"), "a", encoding="utf-8") as f:
            f.write("!/config.local.json\n")
        out = run(doc, EXAMPLE_REFRESH, home)
        check("not ignored: .daily-dev/config.local.json" in out and "not ignored: .daily-dev/bin/" not in out,
              f"{doc}: the fallback names each path git does not ignore, got {out!r}")
        user_home = make_home(tmp)
        run(f"{edition}/SETUP.md", "~/.daily-dev/repo/config/dd-config", user_home)
        elsewhere = make_project(user_home)
        target(user_home, edition)
        user_env = {**env, "HOME": user_home}
        r = subprocess.run(["bash", "-c", pick(doc, EXAMPLE_REFRESH)], cwd=elsewhere, env=user_env, capture_output=True, text=True)
        check(r.returncode == 0 and "User scope" in r.stdout and not os.path.exists(os.path.join(elsewhere, ".daily-dev")),
              f"{doc}: in User scope the fallback writes nothing into the current repository, got {r.returncode} {r.stdout!r}")
        git = lambda *args: subprocess.run(["git", *args], cwd=root, env=env, check=True, capture_output=True)
        git("add", "-f", ".daily-dev/bin/dd-config")
        os.remove(example)
        r = subprocess.run(["bash", "-c", pick(doc, EXAMPLE_REFRESH)], env=env, capture_output=True, text=True)
        check(r.returncode != 0 and "tracks a resolver" in r.stderr and not os.path.exists(example),
              f"{doc}: the fallback refuses a tracked resolver, got {r.returncode} {r.stderr!r}")


def test_mcp(tmp):
    """The MCP blocks install what the settings enable, change only what Daily-Dev installed, and keep secrets out."""
    home, src = mcp_home(tmp)
    for name, spec in src.items():
        check(spec.get("type") == "http" or "command" in spec, f"mcp.json: {name} should be a hosted (http) or local (command) server")
        check(not spec.get("headers") and all(str(v).startswith("${") for v in (spec.get("env") or {}).values()),
              f"mcp.json: {name} should name environment variables instead of holding secret values")
    schema = load(os.path.join(ROOT, "config/config.schema.json"))["properties"]["mcpServers"]["properties"]
    check(sorted(schema) == sorted(src), f"config schema: the mcpServers keys should match mcp.json, got {sorted(schema)} and {sorted(src)}")

    root = mcp_project(home)
    rid = re.sub(r"[^A-Za-z0-9]", "-", root)
    c_path = os.path.join(home, ".daily-dev/projects", rid + ".json")
    save(c_path, {"claude": {"root": root}})
    target(home, "claude", root)
    # A personal default must never reach the team's tracked file.
    save(os.path.join(home, ".daily-dev/config.json"), {"settings": {"mcpServers": {"context7": {"enabled": True}}}})
    mcp = os.path.join(root, ".mcp.json")
    save(mcp, {"mcpServers": {"mine": {"command": "mine"}, "linear": {"command": "my-linear"}}})
    team = os.path.join(root, ".daily-dev.json")
    save(team, {"mcpServers": {"serena": {"enabled": True}, "linear": {"enabled": True}}})
    run("claude/SETUP.md", MCP_INSTALL, home)
    with open(mcp, encoding="utf-8") as f:
        first = f.read()
    run("claude/SETUP.md", MCP_INSTALL, home)  # repeating the block must leave the file as it is
    with open(mcp, encoding="utf-8") as f:
        check(f.read() == first, "claude mcp repo: a run that changes nothing should not rewrite .mcp.json")
    servers = load(mcp)["mcpServers"]
    check(servers == {"mine": {"command": "mine"}, "linear": src["linear"], "serena": src["serena"]},
          f"claude mcp repo: the team's enabled servers should be written, the rest kept, the user-layer one left out, got {servers}")
    check(load(c_path)["claude"].get("mcpServers") == {"managed": ["linear", "serena"]}, "claude mcp repo: the record should list the servers written")

    save(team, {"mcpServers": {"notion": {"enabled": True}, "serena": {"enabled": False}}})
    run("claude/SETUP.md", MCP_INSTALL, home)
    servers = load(mcp)["mcpServers"]
    check(sorted(servers) == ["linear", "mine", "notion"] and servers["notion"] == src["notion"],
          f"claude mcp update: a server the team disables should go, a new one arrive, and one it no longer mentions stay, got {sorted(servers)}")

    out = run("claude/SETUP.md", MCP_REMOVE, home)
    check(sorted(load(mcp)["mcpServers"]) == ["linear", "mine", "notion"] and "left unchanged" in out,
          "claude mcp uninstall: a repository install should leave the team's .mcp.json alone")

    home, src = mcp_home(tmp)
    empty = mcp_project(home)
    save(os.path.join(home, ".daily-dev/projects", re.sub(r"[^A-Za-z0-9]", "-", empty) + ".json"), {"claude": {"root": empty}})
    target(home, "claude", empty)
    save(os.path.join(empty, ".mcp.json"), {"other": 1})
    run("claude/SETUP.md", MCP_INSTALL, home)
    check(load(os.path.join(empty, ".mcp.json")) == {"other": 1}, "claude mcp repo: a .mcp.json should stay as it is while nothing is enabled")
    os.remove(os.path.join(empty, ".mcp.json"))
    run("claude/SETUP.md", MCP_INSTALL, home)
    check(not os.path.exists(os.path.join(empty, ".mcp.json")), "claude mcp repo: no .mcp.json should appear while nothing is enabled")
    save(os.path.join(empty, ".daily-dev.json"), {"mcpServers": {"gitnexus": {"enabled": True}}})
    run("claude/SETUP.md", MCP_INSTALL, home)
    check(load(os.path.join(empty, ".mcp.json")) == {"mcpServers": {"gitnexus": src["gitnexus"]}}, "claude mcp repo: an enabled server should create .mcp.json")
    save(os.path.join(empty, ".daily-dev.json"), {"mcpServers": {"gitnexus": {"enabled": False}}})
    run("claude/SETUP.md", MCP_INSTALL, home)
    check(not os.path.exists(os.path.join(empty, ".mcp.json")), "claude mcp repo: an .mcp.json left with no server should be removed")

    # User scope: the servers go through the claude CLI, here a stand-in that logs its arguments.
    user, src = mcp_home(tmp)
    stub = os.path.join(user, "stub")
    os.makedirs(stub)
    log = os.path.join(user, "claude.log")
    with open(os.path.join(stub, "claude"), "w", encoding="utf-8") as f:
        f.write(f'#!/bin/sh\nprintf "%s|" "$@" >> "{log}"; echo >> "{log}"\n')
    os.chmod(os.path.join(stub, "claude"), 0o755)
    c_path = os.path.join(user, ".daily-dev/config.json")
    save(c_path, {"claude": {"mcpServers": {"managed": ["serena"]}},
                  "settings": {"mcpServers": {"context7": {"enabled": True}, "gitnexus": {"enabled": True}}}})
    save(os.path.join(user, ".claude.json"), {"mcpServers": {"gitnexus": {"command": "my-gitnexus"}, "serena": src["serena"]}})
    target(user, "claude")
    out = run("claude/SETUP.md", MCP_INSTALL, user, path=stub)
    with open(log, encoding="utf-8") as f:
        calls = f.read().splitlines()
    check(calls == ["mcp|remove|-s|user|serena|", "mcp|remove|-s|user|context7|", f"mcp|add-json|-s|user|context7|{json.dumps(src['context7'], separators=(',', ':'))}|"],
          f"claude mcp user: should remove the disabled managed server and add the enabled one, got {calls}")
    check(load(c_path)["claude"]["mcpServers"] == {"managed": ["context7"]} and "kept your own server: gitnexus" in out,
          "claude mcp user: the user's own same-named server should be kept and not managed")
    with open(os.path.join(stub, "claude"), "w", encoding="utf-8") as f:
        f.write('#!/bin/sh\n[ "$2" = add-json ] && exit 1\nexit 0\n')
    save(c_path, {"claude": {}, "settings": {"mcpServers": {"serena": {"enabled": True}}}})
    save(os.path.join(user, ".claude.json"), {})
    out = run("claude/SETUP.md", MCP_INSTALL, user, path=stub)
    check(load(c_path)["claude"]["mcpServers"] == {"managed": []} and "could not add serena" in out,
          "claude mcp user: a server whose add-json failed should be reported and not recorded")
    save(c_path, {"claude": {"mcpServers": {"managed": ["serena"]}}, "settings": {"mcpServers": {"serena": {"enabled": True}}}})
    save(os.path.join(user, ".claude.json"), {"mcpServers": {"serena": src["serena"]}})
    run("claude/SETUP.md", MCP_INSTALL, user, path=stub)
    check(load(c_path)["claude"]["mcpServers"] == {"managed": ["serena"]},
          "claude mcp user: a managed server still configured after a failed refresh should stay recorded")

    # Codex: the print block translates the enabled servers, and the record block stores what was written.
    home, src = mcp_home(tmp)
    root = mcp_project(home)
    save(os.path.join(home, ".daily-dev/projects", re.sub(r"[^A-Za-z0-9]", "-", root) + ".json"), {"codex": {"root": root}})
    target(home, "codex", root)
    save(os.path.join(root, ".daily-dev.json"), {"mcpServers": {"serena": {"enabled": True}, "linear": {"enabled": True}, "notion": {"enabled": False}}})
    save(os.path.join(home, ".daily-dev/config.json"), {"settings": {"mcpServers": {"context7": {"enabled": True}}}})
    out = run("codex/SETUP.md", "[mcp_servers.", home)
    check('remove: ["notion"]' in out and "context7" not in out, f"codex mcp repo: the team's false should be listed for removal and the user layer ignored, got {out}")
    check('[mcp_servers."linear"]\nurl = "https://mcp.linear.app/mcp"' in out, f"codex mcp: a hosted server should print as a url table, got {out}")
    check('[mcp_servers."serena"]\ncommand = "uvx"' in out and '"codex"' in out and "claude-code" not in out and '[mcp_servers."notion"]' not in out,
          f"codex mcp: a local server should print with Codex's Serena context, and only enabled servers, got {out}")
    shipped = pick("codex/SETUP.md", ".codex.mcpServers = {managed: $n}")
    r = subprocess.run(["bash", "-c", shipped or ""], env={"HOME": home, "PATH": os.environ.get("PATH", "/usr/bin:/bin")}, capture_output=True, text=True)
    check(r.returncode == 1 and "set names" in r.stderr, "codex mcp: the record block should refuse to run until names is set")
    run("codex/SETUP.md", ".codex.mcpServers = {managed: $n}", home, {"names=''": "names='[\"linear\",\"serena\"]'"})
    rec = load(os.path.join(home, ".daily-dev/projects", re.sub(r"[^A-Za-z0-9]", "-", root) + ".json"))
    check(rec["codex"].get("mcpServers") == {"managed": ["linear", "serena"]}, "codex mcp: the record block should store the servers written")


# The kept install blocks and the CLI's answers that choose the same features, per edition.
# Question ids come from cli/src/daily_dev/ops/questions.py (<edition>.<id>).
COMPARE = {
    "claude": {
        "settings": ".claude/settings.json",
        "blocks": [('cp ~/.daily-dev/repo/claude/hooks/dd-*.sh "$hooks/"', None)] + [(m, None) for m in CLAUDE_INSTALL] + [
            (CLAUDE_INSTALL[2], {"dd-security-baseline.json": "dd-security-tripwires.json"}),
            (CLAUDE_INSTALL[6], {"dd-readonly.json": "dd-dev-tools.json"}),
        ],
        # autoMode "auto" keeps the CLI from adding Skill(...) allow rules, which no kept block writes.
        "answers": {"excludeSkills": [], "autoMode": "auto", "secretProtection": "hooks-baseline", "tripwires": "yes",
                    "taskContinuation": "enable", "permissionPresets": "readonly-dev", "pythonShims": "enable",
                    "agentBrowser": "skip"},
        "record": ("secretProtection", "taskContinuation", "permissionPresets", "pythonShims"),
    },
    "codex": {
        "settings": ".codex/hooks.json",
        "blocks": [('cp ~/.daily-dev/repo/codex/hooks/dd-*.sh "$hooks/"', None)] + [(m, None) for m in CODEX_INSTALL],
        "answers": {"excludeSkills": [], "userInput": "skip", "maxThreads": "skip", "instructionsTarget": "user",
                    "secretProtection": "enable", "taskContinuation": "enable", "pythonShims": "enable"},
        "record": ("secretProtection", "taskContinuation", "pythonShims"),
    },
}


def seed(home, edition):
    """The user's own hooks and rules, the same in both HOMEs; one rule is also a preset rule."""
    group = {"matcher": "Bash" if edition == "claude" else "^Bash$", "hooks": [{"type": "command", "command": USER_HOOK}]}
    doc = {"hooks": {"PreToolUse": [group]}}
    if edition == "claude":
        base, ro = preset(home, "dd-security-baseline"), preset(home, "dd-readonly")
        doc["permissions"] = {"deny": [base["deny"][0], "Read(./my-secrets/**)"], "allow": [ro["allow"][0], "Bash(make *)"]}
    save(os.path.join(home, COMPARE[edition]["settings"]), doc)
    return doc


def normal(value, home):
    """A value with the HOME prefix replaced and lists of plain values sorted, so that order and HOME do not count."""
    if isinstance(value, dict):
        return {k: normal(v, home) for k, v in value.items()}
    if isinstance(value, list):
        items = [normal(v, home) for v in value]
        return sorted(items) if all(isinstance(v, str) for v in items) else sorted(items, key=json.dumps)
    return value.replace(home, "<HOME>") if isinstance(value, str) else value


def dd_hooks(settings, home, edition):
    """Every hook group that runs a Daily-Dev hook script, per event, normalized."""
    prefix = f"{home}/.daily-dev/hooks/{edition}/"
    out = {}
    for event, groups in settings.get("hooks", {}).items():
        mine = [g for g in groups if any(str(h.get("command", "")).startswith(prefix) for h in g.get("hooks", []))]
        if mine:
            out[event] = normal(mine, home)
    return out


def pin_working_tree(home):
    """Commit the working-tree files make_home copied into the scratch clone; return the commit to install.

    A new install lands on a release and reads its parts from that commit, never the clone's working tree, so
    the comparison installs this commit with --to. The clone's origin is this checkout, whose HEAD may be
    detached (CI), so its default branch is named as the remembered one when git cannot tell it."""
    repo = os.path.join(home, ".daily-dev/repo")
    env = {**os.environ, **GIT_ENV}
    git = ["git", "-C", repo, "-c", "user.name=test", "-c", "user.email=test@example.invalid", "-c", "commit.gpgsign=false"]
    if subprocess.run(git + ["symbolic-ref", "-q", "refs/remotes/origin/HEAD"], env=env, capture_output=True).returncode:
        subprocess.run(git + ["remote", "set-head", "origin", "main"], env=env, capture_output=True)
    subprocess.run(git + ["add", "-A"], check=True, env=env)
    subprocess.run(git + ["commit", "-q", "--allow-empty", "-m", "the working tree under test"], check=True, env=env)
    return subprocess.run(git + ["rev-parse", "HEAD"], check=True, env=env, capture_output=True, text=True).stdout.strip()


def test_blocks_match_cli(tmp):
    """The kept blocks and daily-dev install leave the same hooks, rules, and record entries in a seeded HOME."""
    # Opt in, so an older daily-dev installed on this machine does not fail the run; CI sets it after installing
    # the tool from this checkout.
    cli = shutil.which("daily-dev") if os.environ.get("DD_COMPARE_CLI") == "1" else None
    if cli is None:
        print("notice: DD_COMPARE_CLI=1 and daily-dev on PATH are needed; skipping the comparison of the setup blocks with daily-dev install")
        return
    for edition, spec in COMPARE.items():
        bhome, chome = make_home(tmp), make_home(tmp, clone=True)
        shutil.copytree(os.path.join(ROOT, edition, "hooks"), os.path.join(bhome, ".daily-dev/repo", edition, "hooks"))
        user = seed(bhome, edition)
        seed(chome, edition)
        save(os.path.join(bhome, ".daily-dev/config.json"), {"repoMode": "clone", edition: {}})
        target(bhome, edition)
        run(f"{edition}/SETUP.md", "~/.daily-dev/repo/config/dd-config", bhome)
        for marker, subst in spec["blocks"]:
            run(f"{edition}/SETUP.md", marker, bhome, subst)

        commit = pin_working_tree(chome)
        answers = os.path.join(chome, "answers.json")
        # offBranch: the commit is this checkout's working tree, which no default branch holds yet.
        save(answers, {"offBranch": "install", "mcp": "keep", **{f"{edition}.{k}": v for k, v in spec["answers"].items()}})
        env = {"HOME": chome, "PATH": os.environ.get("PATH", "/usr/bin:/bin"), "LC_ALL": "C", **GIT_ENV}
        if os.environ.get("TMPDIR"):
            env["TMPDIR"] = os.environ["TMPDIR"]
        r = subprocess.run([cli, "install", "--edition", edition, "--scope", "user", "--yes", "--json", "--answers", answers,
                            "--confirm-user-answers", "--to", commit],
                           cwd=chome, env=env, capture_output=True, text=True)
        if r.returncode != 0:
            fail(f"{edition} daily-dev install exited {r.returncode}: {r.stdout.strip()[-2000:]} {r.stderr.strip()[-2000:]}")
            continue

        label = f"{edition} blocks vs CLI"
        bs, cs = load(os.path.join(bhome, spec["settings"])), load(os.path.join(chome, spec["settings"]))
        bh, ch = dd_hooks(bs, bhome, edition), dd_hooks(cs, chome, edition)
        # Both sides empty would compare equal, so the blocks must have registered the guard at least.
        check("PreToolUse" in bh and "PreToolUse" in ch, f"{label}: both should register Daily-Dev PreToolUse hooks, blocks {sorted(bh)}, CLI {sorted(ch)}")
        for event in sorted(set(bh) | set(ch)):
            check(bh.get(event) == ch.get(event), f"{label}: hooks.{event} differs: blocks {bh.get(event)}, CLI {ch.get(event)}")
        for name, s_doc in (("blocks", bs), ("CLI", cs)):
            check(user["hooks"]["PreToolUse"][0] in s_doc.get("hooks", {}).get("PreToolUse", []), f"{label}: the user's own hook should survive the {name} install")
        if "permissions" in user:
            for kind in ("allow", "ask", "deny"):
                b, c = set(bs.get("permissions", {}).get(kind, [])), set(cs.get("permissions", {}).get(kind, []))
                check(b == c, f"{label}: permissions.{kind} differs: only blocks {sorted(b - c)}, only CLI {sorted(c - b)}")
                for name, have in (("blocks", b), ("CLI", c)):
                    check(set(user["permissions"].get(kind, [])) <= have, f"{label}: the user's own permissions.{kind} rules should survive the {name} install")

        # The CLI records more than the blocks (settingsAdded, autoMode, and the other steps' choices),
        # so compare each entry the blocks write, and within it the keys the blocks write.
        brec = load(os.path.join(bhome, ".daily-dev/config.json")).get(edition, {})
        crec = load(os.path.join(chome, ".daily-dev/config.json")).get(edition, {})
        for key in spec["record"]:
            b, c = brec.get(key), crec.get(key)
            if isinstance(b, dict) and isinstance(c, dict):
                c = {k: v for k, v in c.items() if k in b}
            check(b is not None and normal(b, bhome) == normal(c, chome), f"{label}: {edition}.{key} differs: blocks {b}, CLI {c}")


def main():
    for tool in ("bash", "jq", "git"):
        if shutil.which(tool) is None:
            print(f"FAIL: {tool} is required")
            return 1
    with tempfile.TemporaryDirectory() as tmp:
        test_claude(tmp)
        test_claude_repo(tmp)
        test_codex(tmp)
        test_codex_repo(tmp)
        test_resolver(tmp)
        test_folder_ignore(tmp)
        test_installed(tmp)
        test_update_fetch(tmp)
        test_update_extract(tmp)
        test_example_refresh(tmp)
        test_mcp(tmp)
        test_mcp_refuses_a_tracked_resolver(tmp)
        test_blocks_match_cli(tmp)
    for doc in DOCS:
        for b in blocks(doc):
            if WRITES.search(b) and (doc, b) not in PICKED:
                fail(f"{doc}: a block that writes settings or config is not run by any test: {b.strip().splitlines()[0]}")
    print(f"ran {RUN} blocks, failures: {len(FAILURES)}")
    return 1 if FAILURES else 0


if __name__ == "__main__":
    sys.exit(main())
