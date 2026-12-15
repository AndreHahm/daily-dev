#!/usr/bin/env python3
"""Runs the settings-editing shell blocks that SETUP.md and UPDATE.md ship, in both editions.

Usage: scripts/test-dd-setup-blocks.py   (from anywhere; needs bash, jq, and git)
Prints one line per failure and exits non-zero when any check fails.

Each block is taken from the shipped doc, found by a marker that must match exactly
one fenced bash block, and run as written by bash under a scratch HOME. The sample
settings already hold the user's own hooks and rules, so the checks cover both that
Daily-Dev's entries arrive once and that the user's entries survive install, a repeat
install, an update whose presets changed, and uninstall.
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


def run(doc, marker, home, subst=None):
    """Run one shipped block as an agent would: plain bash, no errexit.

    subst maps text to replace before running, for a block the doc says to repeat
    with another value (for example once per preset)."""
    global RUN
    block = pick(doc, marker)
    if block is None:
        return
    for old, new in (subst or {}).items():
        block = block.replace(old, new)
    RUN += 1
    env = {"HOME": home, "PATH": os.environ.get("PATH", "/usr/bin:/bin"), "LC_ALL": "C"}
    r = subprocess.run(["bash", "-c", block], env=env, capture_output=True, text=True)
    if r.returncode != 0 or r.stderr.strip():
        fail(f"{doc} block {marker!r} exited {r.returncode}: {r.stderr.strip()}")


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


def make_home(tmp):
    """Scratch HOME with a stand-in ~/.daily-dev/repo that carries copies of the presets."""
    home = tempfile.mkdtemp(dir=tmp)
    repo = os.path.join(home, ".daily-dev/repo")
    for ed in ("claude", "codex"):
        if os.path.isdir(os.path.join(ROOT, ed, "presets")):
            shutil.copytree(os.path.join(ROOT, ed, "presets"), os.path.join(repo, ed, "presets"))
    shutil.copytree(os.path.join(ROOT, "config"), os.path.join(repo, "config"))
    # Each tool creates its own home folder before setup runs; the blocks rely on it.
    for d in (".claude", ".codex"):
        os.makedirs(os.path.join(home, d), exist_ok=True)
    git = ["git", "-C", repo, "-c", "user.name=test", "-c", "user.email=test@example.invalid", "-c", "commit.gpgsign=false"]
    env = {**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}  # ignore the maintainer's own git config
    subprocess.run(git[:3] + ["init", "-q"], check=True, env=env)
    subprocess.run(git + ["commit", "-q", "--allow-empty", "-m", "init"], check=True, env=env)
    return home


CLAUDE_INSTALL = [
    'dd-secret-guard.sh" --arg c',
    ".claude.secretProtection = ((",
    "dd-security-baseline.json   # repeat",
    'dd-task-continuation.sh" --arg r',
    ".claude.taskContinuation = {enabled: true}",
    ".claude.permissionPresets = ((",
    "dd-readonly.json   # repeat",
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
    check([g.get("matcher") for g in hooks.get("SessionStart", [])] == ["compact"], "claude install: SessionStart should hold one compact group")
    deny, allow = s["permissions"].get("deny", []), s["permissions"].get("allow", [])
    check(len(deny) == len(set(deny)) and len(allow) == len(set(allow)), "claude install: permission rules should not repeat")
    check(set(deny) == set(user_deny) | set(base["deny"]) | set(trip["deny"]) | set(ro.get("deny", [])) | set(dev.get("deny", [])), "claude install: deny should be the user rules plus every preset")
    check(set(allow) == set(user_allow) | set(ro.get("allow", [])) | set(dev.get("allow", [])), "claude install: allow should be the user rules plus both permission presets")
    sp, pp = c["claude"]["secretProtection"], c["claude"]["permissionPresets"]
    check(set(sp["managedDeny"]) == (set(base["deny"]) | set(trip["deny"])) - set(user_deny), "claude install: managedDeny should exclude rules the user already had")
    check(set(pp["managed"]["allow"]) == (set(ro.get("allow", [])) | set(dev.get("allow", []))) - set(user_allow), "claude install: managed allow should exclude rules the user already had")
    check(set(pp["managed"]["deny"]) == (set(ro.get("deny", [])) | set(dev.get("deny", []))) - set(user_deny) - set(base["deny"]) - set(trip["deny"]), "claude install: managed deny should exclude rules already present")
    check(sp["presets"] == ["dd-security-baseline", "dd-security-tripwires"] and pp["presets"] == ["dd-dev-tools", "dd-readonly"], "claude install: config should list each preset once")
    check(sp["enabled"] is True and c["claude"]["taskContinuation"] == {"enabled": True}, "claude install: features should be marked enabled")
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
    run("claude/UPDATE.md", "lastUpdateHead = $head", home)

    s, c = load(s_path), load(c_path)
    deny, allow, ask = (s["permissions"].get(k, []) for k in ("deny", "allow", "ask"))
    sp, pp = c["claude"]["secretProtection"], c["claude"]["permissionPresets"]
    check(dropped_deny not in deny and dropped_deny not in sp["managedDeny"], "claude update: a managed deny rule the preset dropped should be removed")
    check(dropped_allow not in allow and dropped_allow not in pp["managed"]["allow"], "claude update: a managed allow rule the preset dropped should be removed")
    check("Read(./new-secret/**)" in deny and "Read(./new-secret/**)" in sp["managedDeny"], "claude update: a new preset deny rule should be added and managed")
    check("Bash(new-ask-tool *)" in ask and "Bash(new-ask-tool *)" in pp["managed"]["ask"], "claude update: a new preset ask rule should be added and managed")
    check("Bash(new-deny-tool *)" in deny and "Bash(new-deny-tool *)" in pp["managed"]["deny"], "claude update: a new permission-preset deny rule should be added and managed")
    check(set(user_deny) <= set(deny) and set(user_allow) <= set(allow), "claude update: the user's own rules should survive, even ones a preset dropped")
    check(re.fullmatch(r"[0-9a-f]{40}", c["claude"].get("lastUpdateHead", "")) is not None, "claude update: lastUpdateHead should be a commit hash")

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
    run("claude/UPDATE.md", "secretProtection.managedDeny[] | select", mig)
    run("claude/UPDATE.md", "permissionPresets.managed[$k] // [])[] | select", mig)
    s, c = load(os.path.join(mig, ".claude/settings.json")), load(os.path.join(mig, ".daily-dev/config.json"))
    ro = preset(mig, "dd-readonly")
    check(set(base["deny"]) <= set(s["permissions"]["deny"]) and set(ro["allow"]) <= set(s["permissions"].get("allow", [])), "claude migrated update: every preset rule should be added")
    check(set(c["claude"]["secretProtection"]["managedDeny"]) == set(base["deny"]) - {base["deny"][0]}, "claude migrated update: managedDeny should exclude the rule the user already had")

    # A first install with no settings file yet.
    fresh = make_home(tmp)
    save(os.path.join(fresh, ".daily-dev/config.json"), {"claude": {}})
    for marker in CLAUDE_INSTALL:
        run("claude/SETUP.md", marker, fresh)
    s = load(os.path.join(fresh, ".claude/settings.json"))
    check(len(commands(s.get("hooks", {}), "PreToolUse")) == 1, "claude fresh install: the guard should be registered once")


CODEX_INSTALL = [
    'dd-secret-guard.sh" --arg c',
    ".codex.secretProtection = {enabled: true}",
    "hooks/codex/dd-compact-reminder.sh",
    ".codex.taskContinuation = {enabled: true}",
]


def test_codex(tmp):
    home = make_home(tmp)
    h_path = os.path.join(home, ".codex/hooks.json")
    c_path = os.path.join(home, ".daily-dev/config.json")
    user_group = {"matcher": "^Bash$", "hooks": [{"type": "command", "command": USER_HOOK}]}
    save(h_path, {"hooks": {"PreToolUse": [user_group]}})
    other = {"repoMode": "clone", "oracle": {"chromeProfile": "Default"}, "claude": {"configVersion": 5}}
    save(c_path, {**other, "codex": {}})

    for _ in range(2):
        for marker in CODEX_INSTALL:
            run("codex/SETUP.md", marker, home)
    run("codex/UPDATE.md", "lastUpdateHead = $head", home)

    h, c = load(h_path).get("hooks", {}), load(c_path)
    hooks_dir = f"{home}/.daily-dev/hooks/codex/"
    check(commands(h, "PreToolUse") == [USER_HOOK, hooks_dir + "dd-secret-guard.sh", hooks_dir + "dd-secret-scrub.sh"], "codex install: PreToolUse should hold the user hook, the guard, and the scrub once each")
    check(commands(h, "SessionStart") == [hooks_dir + "dd-compact-reminder.sh"], "codex install: SessionStart should hold the compact reminder once")
    for name in ("dd-secret-guard.sh", "dd-secret-scrub.sh"):
        check_reg(h, "PreToolUse", hooks_dir + name, ["Bash"], "codex install")
    check_reg(h, "SessionStart", hooks_dir + "dd-compact-reminder.sh", ["compact"], "codex install")
    check(c["codex"].get("secretProtection") == {"enabled": True} and c["codex"].get("taskContinuation") == {"enabled": True}, "codex install: features should be marked enabled")
    check(all(c.get(k) == v for k, v in other.items()), "codex install: the other edition's config and shared keys should survive")
    check(re.fullmatch(r"[0-9a-f]{40}", c["codex"].get("lastUpdateHead", "")) is not None, "codex update: lastUpdateHead should be a commit hash")

    run("codex/SETUP.md", "startswith($p) | not", home)
    check(load(h_path).get("hooks") == {"PreToolUse": [user_group]}, "codex uninstall: only the user hook should remain")

    fresh = make_home(tmp)
    save(os.path.join(fresh, ".daily-dev/config.json"), {"codex": {}})
    for marker in CODEX_INSTALL:
        run("codex/SETUP.md", marker, fresh)
    check(len(commands(load(os.path.join(fresh, ".codex/hooks.json")).get("hooks", {}), "PreToolUse")) == 2, "codex fresh install: guard and scrub should be registered once each")


def test_resolver(tmp):
    """Both editions install the shared settings resolver, and the installed copy runs."""
    for doc in ("claude/SETUP.md", "codex/SETUP.md"):
        home = make_home(tmp)
        for _ in range(2):  # a repeated install must leave the same result
            run(doc, "~/.daily-dev/repo/config/dd-config", home)
        bindir = os.path.join(home, ".daily-dev/bin")
        for name in ("dd-config", "config.schema.json", "SHA256SUMS"):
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


def main():
    for tool in ("bash", "jq", "git"):
        if shutil.which(tool) is None:
            print(f"FAIL: {tool} is required")
            return 1
    with tempfile.TemporaryDirectory() as tmp:
        test_claude(tmp)
        test_codex(tmp)
        test_resolver(tmp)
    for doc in DOCS:
        for b in blocks(doc):
            if WRITES.search(b) and (doc, b) not in PICKED:
                fail(f"{doc}: a block that writes settings or config is not run by any test: {b.strip().splitlines()[0]}")
    print(f"ran {RUN} blocks, failures: {len(FAILURES)}")
    return 1 if FAILURES else 0


if __name__ == "__main__":
    sys.exit(main())
