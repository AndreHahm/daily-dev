#!/usr/bin/env python3
"""Tests for config/dd-config, the Daily-Dev settings resolver.

Usage: scripts/test-dd-config.py   (from anywhere; needs git)
Prints one line per failure and exits non-zero when any check fails.

Each case builds a scratch HOME and a scratch git repository, writes the layer files
it needs, and runs the resolver as a skill would, from inside the repository.
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RESOLVER = os.path.join(ROOT, "config", "dd-config")
FAILURES = []
PASSED = 0


def check(cond, msg):
    global PASSED
    if cond:
        PASSED += 1
    else:
        FAILURES.append(msg)
        print(f"FAIL: {msg}")


class Sandbox:
    def __init__(self, repo=True):
        self.base = tempfile.mkdtemp(prefix="dd-config-test.")
        self.home = os.path.join(self.base, "home")
        self.repo = os.path.join(self.base, "repo")
        os.makedirs(os.path.join(self.home, ".daily-dev"))
        os.makedirs(self.repo)
        if repo:
            self.git("init", "-q")
            with open(os.path.join(self.repo, ".git", "info", "exclude"), "a", encoding="utf-8") as f:
                f.write(".daily-dev\n")

    def git(self, *args):
        subprocess.run(["git", *args], cwd=self.repo, env=self.env(), check=True, capture_output=True)

    def git_out(self, *args):
        return subprocess.run(["git", *args], cwd=self.repo, env=self.env(), capture_output=True, text=True).stdout

    def env(self):
        return {"HOME": self.home, "PATH": os.environ.get("PATH", "/usr/bin:/bin"), "LC_ALL": "C",
                "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull}

    def write(self, rel, data, raw=False):
        path = os.path.join(self.base, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(data if raw else json.dumps(data))
        return path

    def user(self, settings, **extra):
        return self.write("home/.daily-dev/config.json", {"repoMode": "clone", **extra, "settings": settings})

    def team(self, data):
        return self.write("repo/.daily-dev.json", data)

    def local(self, data):
        return self.write("repo/.daily-dev/config.local.json", data)

    def run(self, *args, resolver=RESOLVER):
        r = subprocess.run([sys.executable, resolver, *args], cwd=self.repo, env=self.env(),
                           capture_output=True, text=True)
        try:
            out = json.loads(r.stdout) if r.stdout.strip() else None
        except ValueError:
            out = None
        return r.returncode, out, r.stderr

    def get(self, key):
        code, out, err = self.run("get", key)
        return code, (out or {}).get("settings", {}).get(key, {}), out or {}, err

    def read(self, rel):
        with open(os.path.join(self.base, rel), encoding="utf-8") as f:
            return json.load(f)

    def close(self):
        shutil.rmtree(self.base, ignore_errors=True)


def case(fn):
    box = Sandbox(repo=getattr(fn, "repo", True))
    try:
        fn(box)
    except Exception as err:  # a crash in one case should not hide the others
        check(False, f"{fn.__name__} raised {type(err).__name__}: {err}")
    finally:
        box.close()


def defaults(box):
    code, s, out, _ = box.get("subagents.claude.model")
    check(code == 0 and s == {"value": "opus", "source": "default"}, f"no files: default opus, got {code} {s}")
    check(out.get("warnings") == [] and out.get("errors") == [], f"no files: no warnings, got {out}")


def layer_order(box):
    box.user({"watchPr": {"duration": "3h"}})
    check(box.get("watchPr.duration")[1] == {"value": "3h", "source": "user"}, "user layer applies over the default")
    box.team({"watchPr": {"duration": "4h"}})
    check(box.get("watchPr.duration")[1] == {"value": "4h", "source": "team"}, "team layer wins over user")
    box.local({"watchPr": {"duration": "5h"}})
    check(box.get("watchPr.duration")[1] == {"value": "5h", "source": "local"}, "local layer wins over team")


def independent_keys(box):
    box.user({"ship": {"defaultAction": "pr"}})
    box.team({"ship": {"versionBump": "never"}})
    code, out, _ = box.run("get", "ship.defaultAction", "ship.versionBump")
    s = out["settings"]
    check(s["ship.defaultAction"]["source"] == "user" and s["ship.versionBump"]["source"] == "team",
          f"keys in one object resolve per key, got {s}")


def invalid_falls_through(box):
    box.user({"watchPr": {"duration": "3h"}})
    box.team({"watchPr": {"duration": "three hours"}})
    code, s, out, _ = box.get("watchPr.duration")
    check(code == 0 and s == {"value": "3h", "source": "user"}, f"an invalid team value falls through, got {s}")
    check(any("watchPr.duration" in w and "ignored" in w for w in out["warnings"]), "an invalid value is warned about")


def types(box):
    box.local({"watchPr": {"quietSeconds": "300", "autoUpdateDescription": 0}, "commands": {"devServerPort": True},
               "aiReviewers": ["coderabbitai", "bad login"], "subagents": {"claude": {"effort": "huge"}}})
    for key, want in [("watchPr.quietSeconds", 300), ("watchPr.autoUpdateDescription", True),
                      ("commands.devServerPort", None), ("aiReviewers", None), ("subagents.claude.effort", None)]:
        s = box.get(key)[1]
        check(s == {"value": want, "source": "default"}, f"wrong type for {key} falls back to the default, got {s}")
    box.local({"commands": {"testSingle": "pytest {target}", "devServerPort": 3000}, "subagents": {"claude": {"effort": "high"}}})
    check(box.get("commands.testSingle")[1]["value"] == "pytest {target}", "a valid placeholder command is kept")
    check(box.get("commands.devServerPort")[1]["value"] == 3000, "a valid port is kept")
    check(box.get("subagents.claude.effort")[1]["value"] == "high", "a valid enum is kept")
    box.local({"commands": {"testSingle": "pytest"}})
    check(box.get("commands.testSingle")[1]["source"] == "default", "testSingle without {target} is rejected")


def null_handling(box):
    box.user({"commands": {"test": "make test"}, "subagents": {"claude": {"model": "sonnet"}}})
    box.local({"commands": {"test": None}, "subagents": {"claude": {"model": None}}})
    check(box.get("commands.test")[1] == {"value": None, "source": "local"},
          "null in a higher layer unsets a key whose default is null")
    check(box.get("subagents.claude.model")[1] == {"value": "sonnet", "source": "user"},
          "null is invalid for a key with a real default and falls through")
    box.local({"subagents": {"claude": {"model": "inherit"}}})
    check(box.get("subagents.claude.model")[1] == {"value": "inherit", "source": "local"}, "inherit is a valid model")


def comments_and_unknown(box):
    box.team({"$schema": "x", "//": "note", "watchPr": {"//duration": "note", "duration": "1h", "durration": "2h"}, "bogus": 1})
    code, s, out, _ = box.get("watchPr.duration")
    check(s == {"value": "1h", "source": "team"}, f"comment keys are ignored, got {s}")
    w = " ".join(out["warnings"])
    check("watchPr.durration" in w and "bogus" in w and "//" not in w, f"unknown keys warn, comments do not: {out['warnings']}")
    code, _, err = box.run("get", "watchPr.durration")
    check(code == 1 and "unknown setting" in err, "asking for an unknown key is a usage error")


def unknown_suggests(box):
    code, _, err = box.run("get", "watchPr.durration", "zzzzzz")
    check(code == 1 and "watchPr.durration (did you mean watchPr.duration" in err and "zzzzzz;" in err,
          f"get suggests the nearest key for a typo and nothing for a key far from any, got {code} {err}")
    for args in (["set", "ship.defaultActon", "pr", "--layer", "user"], ["unset", "ship.defaultActon", "--layer", "user"]):
        code, _, err = box.run(*args)
        check(code == 1 and "unknown setting ship.defaultActon (did you mean ship.defaultAction" in err,
              f"{args[0]} suggests the nearest key for a typo, got {code} {err}")


def unreadable_layer(box):
    box.user({"watchPr": {"duration": "3h"}})
    box.write("repo/.daily-dev.json", "{not json", raw=True)
    code, s, out, _ = box.get("watchPr.duration")
    check(code == 0 and s["source"] == "user", f"an unreadable team file is skipped for ordinary keys, got {s}")
    check(any("cannot read" in w for w in out["warnings"]), "an unreadable file is warned about")
    code, s, out, _ = box.get("artifactRoot")
    check(code == 2 and s["source"] == "error" and out["errors"], f"artifactRoot fails closed when the team file is unreadable, got {code} {s}")


def artifact_root(box):
    os.makedirs(os.path.join(box.repo, "docs"))
    box.team({"artifactRoot": "docs/daily-dev"})
    code, s, _, _ = box.get("artifactRoot")
    check(code == 0 and s == {"value": "docs/daily-dev", "source": "team"}, f"a usable root is honored, even before it exists, got {s}")
    outside = os.path.join(box.base, "elsewhere")
    os.makedirs(outside)
    os.symlink(outside, os.path.join(box.repo, "escape"))
    for bad in ["../x", "/tmp/x", "~/x", ".", "", ".git/x", ".git", "escape/x", "docs/../..", 7, None]:
        box.team({"artifactRoot": bad})
        code, s, out, _ = box.get("artifactRoot")
        check(code == 2 and s["source"] == "error" and out["errors"], f"artifactRoot {bad!r} fails closed, got {code} {s}")
    box.team({})
    box.local({"artifactRoot": "mine"})
    box.user({"artifactRoot": "theirs"})
    code, s, out, _ = box.get("artifactRoot")
    check(code == 0 and s == {"value": ".daily-dev", "source": "default"}, f"artifactRoot outside the team layer is ignored, got {s}")
    check(sum("can only be set in the team layer" in w for w in out["warnings"]) == 2, f"each ignored layer warns, got {out['warnings']}")


def no_repo(box):
    box.user({"watchPr": {"duration": "3h"}})
    code, s, out, _ = box.get("watchPr.duration")
    check(code == 0 and s == {"value": "3h", "source": "user"}, f"outside a repository the user layer applies, got {s}")
    s = box.get("artifactRoot")[1]
    check(s == {"value": ".daily-dev", "source": "default"}, f"outside a repository artifactRoot is the default, got {s}")
    code, _, err = box.run("set", "watchPr.duration", "1h", "--layer", "team")
    check(code == 1 and "git repository" in err, "writing the team layer outside a repository is refused")


no_repo.repo = False


def set_and_unset(box):
    box.user({"ship": {"versionBump": "never"}}, oracle={"chromeProfile": "Default"})
    code, out, _ = box.run("set", "ship.defaultAction", "pr", "--layer", "user")
    cfg = box.read("home/.daily-dev/config.json")
    check(code == 0 and out["changed"], "set on the user layer succeeds")
    check(cfg["settings"]["ship"] == {"versionBump": "never", "defaultAction": "pr"} and cfg["oracle"] == {"chromeProfile": "Default"}
          and cfg["repoMode"] == "clone", f"set keeps the other settings and install state, got {cfg}")
    code, _, _ = box.run("set", "watchPr.quietSeconds", "600", "--layer", "team")
    team = box.read("repo/.daily-dev.json")
    check(team.get("watchPr") == {"quietSeconds": 600} and team.get("$schema", "").endswith("config.schema.json"),
          f"set parses JSON values and a new team file names the schema, got {team}")
    box.run("set", "commands.test", "npm test", "--layer", "local")
    check(box.read("repo/.daily-dev/config.local.json") == {"commands": {"test": "npm test"}}, "set keeps a plain string and creates .daily-dev/")
    for args, why in [(["set", "watchPr.duration", "soon", "--layer", "user"], "an invalid value"),
                      (["set", "artifactRoot", "docs", "--layer", "local"], "artifactRoot outside the team layer"),
                      (["set", "artifactRoot", "../out", "--layer", "team"], "an unusable artifactRoot"),
                      (["set", "nope", "1", "--layer", "user"], "an unknown key"),
                      (["set", "ship.defaultAction", "pr", "--layer", "global"], "an unknown layer"),
                      (["set", "ship.defaultAction", "--layer", "user"], "a missing value")]:
        code, _, err = box.run(*args)
        check(code == 1 and err.startswith("dd-config:"), f"set refuses {why}, got {code} {err}")
    check(box.read("repo/.daily-dev.json") == team, "a refused set leaves the file alone")
    code, out, _ = box.run("unset", "ship.defaultAction", "--layer", "user")
    code2, out2, _ = box.run("unset", "ship.versionBump", "--layer", "user")
    cfg = box.read("home/.daily-dev/config.json")
    check(out["changed"] and out2["changed"] and "settings" not in cfg and cfg["oracle"], f"unset prunes empty objects and keeps install state, got {cfg}")
    code, out, _ = box.run("unset", "ship.defaultAction", "--layer", "user")
    check(code == 0 and out["changed"] is False, "unset of a missing key reports no change")
    box.write("repo/.daily-dev.json", "{broken", raw=True)
    code, _, err = box.run("set", "watchPr.duration", "1h", "--layer", "team")
    check(code == 1 and "fix or remove" in err, "set refuses to overwrite an unreadable file")


def dry_run(box):
    box.user({"ship": {"versionBump": "never"}})
    before = {rel: open(os.path.join(box.base, rel), "rb").read() for rel in ["home/.daily-dev/config.json"]}
    code, out, _ = box.run("set", "ship.versionBump", "ask", "--layer", "user", "--dry-run")
    check(code == 0 and out["dryRun"] and out["changed"] and out["settings"]["ship.versionBump"] == {"value": "ask", "source": "user"},
          f"a dry-run set resolves the key as the write would leave it, got {code} {out}")
    code, out, _ = box.run("unset", "ship.versionBump", "--layer", "user", "--dry-run")
    check(code == 0 and out["changed"] and out["settings"]["ship.versionBump"]["source"] == "default",
          f"a dry-run unset resolves the key without the layer's value, got {code} {out}")
    code, out, _ = box.run("unset", "ship.defaultAction", "--layer", "user", "--dry-run")
    check(code == 0 and out["changed"] is False, f"a dry-run unset of a missing key reports no change, got {out}")
    code, out, _ = box.run("set", "commands.test", "npm test", "--layer", "local", "--dry-run")
    check(code == 0 and out["path"].endswith("config.local.json"), f"a dry run names the file it would write, got {out}")
    os.makedirs(os.path.join(box.repo, "docs"))
    with open(os.path.join(box.repo, "notes"), "w", encoding="utf-8") as f:
        f.write("a file\n")
    code, out, _ = box.run("set", "artifactRoot", "docs/daily-dev", "--layer", "team", "--dry-run")
    check(code == 0 and out["settings"]["artifactRoot"] == {"value": "docs/daily-dev", "source": "team"},
          f"a dry run accepts a usable artifactRoot, got {code} {out}")
    for args, why in [(["set", "artifactRoot", "notes", "--layer", "team", "--dry-run"], "an artifactRoot that names a file in the real repository"),
                      (["set", "artifactRoot", "../out", "--layer", "team", "--dry-run"], "an unusable artifactRoot"),
                      (["set", "artifactRoot", "docs", "--layer", "local", "--dry-run"], "artifactRoot outside the team layer"),
                      (["set", "watchPr.duration", "soon", "--layer", "user", "--dry-run"], "an invalid value"),
                      (["unset", "nope", "--layer", "user", "--dry-run"], "an unknown key"),
                      (["set", "ship.defaultAction", "pr", "--layer", "global", "--dry-run"], "an unknown layer"),
                      (["set", "ship.defaultAction", "pr", "--dry-run", "--layer", "user"], "the flag anywhere but last")]:
        code, _, err = box.run(*args)
        check(code == 1 and err.startswith("dd-config:"), f"a dry run refuses {why}, got {code} {err}")
    code, out, _ = box.run("set", "commands.test", "--dry-run", "--layer", "local")
    check(code == 0 and "dryRun" not in out and box.read("repo/.daily-dev/config.local.json") == {"commands": {"test": "--dry-run"}},
          f"a value that reads --dry-run is a value, got {code} {out}")
    after = {rel: open(os.path.join(box.base, rel), "rb").read() for rel in before}
    check(after == before, "a dry run writes no layer file")
    check(not os.path.exists(os.path.join(box.repo, ".daily-dev.json")), "a dry run creates no team file")


def example_is_valid(box):
    code, out, _ = box.run("example")
    check(code == 0 and out["watchPr"]["duration"] == "2h" and "//duration" in out["watchPr"], "example lists defaults with comments")
    data = {k: v for k, v in out.items() if k not in ("artifactRoot", "mcpServers")}  # keys the local layer may not set
    box.local(data)
    code, out2, _ = box.run("validate")
    check(code == 0 and out2 == {"problems": []}, f"the example, minus the keys the local layer may not set, is a valid local file, got {out2}")
    box.local({"mcpServers": {"serena": {"enabled": True}}})
    code, out3, _ = box.run("validate")
    check(code == 1 and any("mcpServers.serena.enabled can only be set in the team or user layer" in p for p in out3["problems"]),
          f"the local layer may not enable an MCP server, got {out3}")


def show_all(box):
    with open(os.path.join(ROOT, "config", "config.schema.json"), encoding="utf-8") as f:
        schema = f.read()
    code, out, _ = box.run("show")
    check(code == 0 and len(out["settings"]) > 30 and all(f'"{k.rsplit(".", 1)[-1]}"' in schema for k in out["settings"]),
          "show lists every key")


def validate_reports(box):
    box.team({"watchPr": {"duration": "x"}})
    code, out, _ = box.run("validate")
    check(code == 1 and out["problems"], "validate exits 1 and lists problems")


def validate_every_layer(box):
    box.local({"watchPr": {"duration": "4h"}})
    box.team({"watchPr": {"duration": "bad"}})
    box.user({"watchPr": {"duration": "also bad"}, "artifactRoot": "x"})
    code, out, _ = box.run("validate")
    text = " ".join(out["problems"])
    check(code == 1 and '"bad"' in text and '"also bad"' in text and "artifactRoot" in text,
          f"validate reports values a valid higher layer overrides, got {out}")


def worktree_shares_local(box):
    box.git("-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-q", "--allow-empty", "-m", "init")
    box.local({"watchPr": {"duration": "4h"}})
    wt = os.path.join(box.base, "wt")
    box.git("worktree", "add", "-q", wt)
    r = subprocess.run([sys.executable, RESOLVER, "get", "watchPr.duration"], cwd=wt, env=box.env(), capture_output=True, text=True)
    s = json.loads(r.stdout)["settings"]["watchPr.duration"]
    check(s == {"value": "4h", "source": "local"}, f"a linked worktree reads the main checkout's local layer, got {s}")
    with open(os.path.join(wt, ".daily-dev.json"), "w", encoding="utf-8") as f:
        json.dump({"watchPr": {"reviewerGraceSeconds": 60}}, f)
    r = subprocess.run([sys.executable, RESOLVER, "get", "watchPr.reviewerGraceSeconds"], cwd=wt, env=box.env(), capture_output=True, text=True)
    check(json.loads(r.stdout)["settings"]["watchPr.reviewerGraceSeconds"]["source"] == "team", "the team file is the worktree's own")


def bare_worktrees_keep_own_local(box):
    box.git("-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-q", "--allow-empty", "-m", "init")
    for branch in ("side", "first"):
        box.git("branch", branch)
    for name in ("bare.git", os.path.join("box", ".git")):
        bare = os.path.join(box.base, name)
        holder = os.path.dirname(bare)
        rel = os.path.relpath(holder, box.base)
        os.makedirs(holder, exist_ok=True)
        subprocess.run(["git", "clone", "-q", "--bare", box.repo, bare], env=box.env(), check=True, capture_output=True)
        # A worktree whose name sorts first, added last, must not move any worktree's root.
        for wt, branch in (("a", "master"), ("b", "side"), ("0first", "first")):
            subprocess.run(["git", "-C", bare, "worktree", "add", "-q", os.path.join(holder, wt), branch],
                           env=box.env(), check=True, capture_output=True)
        # A local layer in the folder that holds the bare repository belongs to no worktree.
        box.write(os.path.join(rel, ".daily-dev", "config.local.json"), {"watchPr": {"duration": "7h"}})
        box.write(os.path.join(rel, "a", ".daily-dev", "config.local.json"), {"watchPr": {"duration": "5h"}})
        got = {}
        for wt in ("a", "b", "0first"):
            r = subprocess.run([sys.executable, RESOLVER, "get", "watchPr.duration"], cwd=os.path.join(holder, wt),
                               env=box.env(), capture_output=True, text=True)
            got[wt] = json.loads(r.stdout)["settings"]["watchPr.duration"]
        check(got == {"a": {"value": "5h", "source": "local"}, "b": {"value": "2h", "source": "default"},
                      "0first": {"value": "2h", "source": "default"}},
              f"each worktree of a bare repository reads only its own local layer ({name}), got {got}")


def failures_exit_2(box):
    bindir = os.path.join(box.base, "bare")
    os.makedirs(bindir)
    shutil.copy(RESOLVER, bindir)
    code, out, _ = box.run("get", "watchPr.duration", resolver=os.path.join(bindir, "dd-config"))
    check(code == 2 and out and "schema" in out["errors"][0], f"a missing schema is exit 2 with a message, got {code} {out}")
    box.team({"artifactRoot": "a\u0000b"})
    code, s, out, _ = box.get("artifactRoot")
    check(code == 2 and s.get("source") == "error", f"a NUL byte in artifactRoot fails closed, got {code} {out}")


def artifact_root_git_dirs(box):
    os.symlink(os.path.join(box.repo, ".git"), os.path.join(box.repo, "gitlink"))
    for bad in [".GIT/x", "vendor/lib/.git/x", "gitlink/objects"]:
        box.team({"artifactRoot": bad})
        code, s, _, _ = box.get("artifactRoot")
        check(code == 2 and s["source"] == "error", f"artifactRoot {bad!r} fails closed, got {code} {s}")


def integral_floats(box):
    box.team({"watchPr": {"quietSeconds": 600.0}})
    check(box.get("watchPr.quietSeconds")[1] == {"value": 600, "source": "team"}, "600.0 counts as the integer 600")
    box.team({"watchPr": {"quietSeconds": 600.5}})
    check(box.get("watchPr.quietSeconds")[1]["source"] == "default", "600.5 is not an integer")


def set_details(box):
    box.run("set", "commands.test", "true", "--layer", "local")
    check(box.read("repo/.daily-dev/config.local.json") == {"commands": {"test": "true"}}, "set keeps `true` a string for a string key")
    box.run("set", "branches.confirmName", "false", "--layer", "local")
    check(box.read("repo/.daily-dev/config.local.json")["branches"] == {"confirmName": False}, "set reads `false` as a boolean for a boolean key")
    box.run("set", "commands.devServer", "npm run dev -- --name Müller", "--layer", "local")
    with open(os.path.join(box.repo, ".daily-dev", "config.local.json"), encoding="utf-8") as f:
        check("Müller" in f.read(), "set writes non-ASCII text as is")
    real = os.path.join(box.base, "dotfiles", "config.json")
    os.makedirs(os.path.dirname(real))
    with open(real, "w", encoding="utf-8") as f:
        json.dump({"repoMode": "clone"}, f)
    os.chmod(real, 0o600)
    link = os.path.join(box.home, ".daily-dev", "config.json")
    os.symlink(real, link)
    code, _, err = box.run("set", "ship.defaultAction", "pr", "--layer", "user")
    check(code == 0 and os.path.islink(link) and box.read("dotfiles/config.json")["settings"] == {"ship": {"defaultAction": "pr"}},
          f"set writes through a symlinked layer file, got {code} {err}")
    check(oct(os.stat(real).st_mode & 0o777) == oct(0o600), "set keeps the file mode")
    check(not [f for f in os.listdir(os.path.dirname(real)) if f.endswith(".dd-tmp")], "set leaves no temp file behind")
    box.team({"watchPr": "x"})
    code, _, err = box.run("set", "watchPr.duration", "1h", "--layer", "team")
    check(code == 1 and "not an object" in err and box.read("repo/.daily-dev.json") == {"watchPr": "x"}, "set refuses to replace a scalar parent")
    box.team({"watchPr": {"duration": "1h"}})
    box.run("unset", "watchPr.duration", "--layer", "team")
    check(box.read("repo/.daily-dev.json") == {}, "unset prunes empty objects in the team file")


def user_settings_not_object(box):
    box.user(None)
    code, s, out, _ = box.get("watchPr.duration")
    check(code == 0 and s["source"] == "default" and any("not a JSON object" in w for w in out["warnings"]), f"settings: null warns, got {out}")


def install_copy(box, schema=None, script=None):
    bindir = os.path.join(box.repo, ".daily-dev", "bin")
    os.makedirs(bindir, exist_ok=True)
    with open(os.path.join(ROOT, "config", "config.schema.json"), encoding="utf-8") as f:
        data = json.load(f)
    if schema:
        schema(data)
    with open(os.path.join(bindir, "config.schema.json"), "w", encoding="utf-8") as f:
        json.dump(data, f)
    with open(os.path.join(ROOT, "config", "dd-config"), encoding="utf-8") as f:
        source = f.read()
    with open(os.path.join(bindir, "dd-config"), "w", encoding="utf-8") as f:
        f.write(script if script is not None else source)
    return bindir


def bad_schema_default(box):
    def evil(d):
        d["properties"]["artifactRoot"]["default"] = "../../outside"
    bindir = install_copy(box, schema=evil)
    code, out, _ = box.run("get", "artifactRoot", resolver=os.path.join(bindir, "dd-config"))
    s = (out or {}).get("settings", {}).get("artifactRoot", {})
    check(code == 2 and s.get("source") == "error", f"an unusable artifactRoot default fails closed, got {code} {out}")


def git_unavailable(box):
    box.team({"artifactRoot": "docs/dd"})
    env = dict(box.env(), PATH="/nonexistent")
    r = subprocess.run([sys.executable, RESOLVER, "get", "artifactRoot", "watchPr.duration"], cwd=box.repo, env=env,
                       capture_output=True, text=True)
    out = json.loads(r.stdout)
    check(r.returncode == 2 and out["settings"]["artifactRoot"]["source"] == "error"
          and out["settings"]["watchPr.duration"]["source"] == "default", f"without git, artifactRoot fails closed, got {r.returncode} {out}")
    env = dict(box.env(), GIT_DIR="/nonexistent")
    r = subprocess.run([sys.executable, RESOLVER, "get", "artifactRoot"], cwd=box.repo, env=env, capture_output=True, text=True)
    check(r.returncode == 2, f"with git failing next to a team file, artifactRoot fails closed, got {r.returncode} {r.stdout}")


def odd_files(box):
    os.makedirs(os.path.join(box.repo, ".daily-dev.json"))
    code, s, _, _ = box.get("artifactRoot")
    check(code == 2 and s["source"] == "error", f"a .daily-dev.json folder is unreadable and fails closed, got {code} {s}")
    os.rmdir(os.path.join(box.repo, ".daily-dev.json"))
    with open(os.path.join(box.repo, "notes.txt"), "w", encoding="utf-8") as f:
        f.write("x")
    box.team({"artifactRoot": "notes.txt"})
    code, s, _, _ = box.get("artifactRoot")
    check(code == 2 and s["source"] == "error", f"artifactRoot naming a file fails closed, got {code} {s}")


def set_null(box):
    code, _, err = box.run("set", "subagents.claude.model", "null", "--layer", "user")
    check(code == 1 and "unset" in err and "inherit" in err, f"null for a key that rejects it is refused, got {code} {err}")
    code, _, _ = box.run("set", "commands.test", "null", "--layer", "user")
    check(code == 0 and box.read("home/.daily-dev/config.json")["settings"]["commands"] == {"test": None}, "null is fine where the default is null")


def user_bin(box):
    """A user copy installed as setup does: the resolver, its schema, and SHA256SUMS."""
    folder = os.path.join(box.home, ".daily-dev", "bin")
    os.makedirs(folder, exist_ok=True)
    for name in ("dd-config", "config.schema.json", "daily-dev.gitignore", "SHA256SUMS"):
        shutil.copy(os.path.join(ROOT, "config", name), folder)
    return folder


def bin_sync_restores(box):
    user = user_bin(box)
    project = os.path.join(box.repo, ".daily-dev", "bin")
    code, out, err = box.run("bin", "sync", resolver=os.path.join(user, "dd-config"))
    check(code == 0 and out and out["changed"] and out["to"] == project and not out["warnings"],
          f"the user copy restores the project copy, got {code} {out} {err}")
    for name in ("dd-config", "config.schema.json", "daily-dev.gitignore", "SHA256SUMS"):
        check(os.path.isfile(os.path.join(project, name)), f"bin sync writes {name}")
    check(os.access(os.path.join(project, "dd-config"), os.X_OK), "the restored resolver is executable")
    code, out, _ = box.run("bin", "status", resolver=os.path.join(project, "dd-config"))
    check(code == 0 and out and out["inSync"] and not out["problems"], f"both copies match after a sync, got {code} {out}")
    code, out, _ = box.run("bin", "sync", resolver=os.path.join(user, "dd-config"))
    check(code == 0 and out and not out["changed"], f"a second sync changes nothing, got {code} {out}")
    os.makedirs(os.path.join(box.repo, "sub"))
    r = subprocess.run([sys.executable, os.path.join(project, "dd-config"), "get", "watchPr.duration"],
                       cwd=os.path.join(box.repo, "sub"), env=box.env(), capture_output=True, text=True)
    check(r.returncode == 0 and json.loads(r.stdout)["settings"]["watchPr.duration"]["value"] == "2h",
          "the project copy resolves from a subdirectory")


def bin_sync_from_project(box):
    user = user_bin(box)
    box.run("bin", "sync", resolver=os.path.join(user, "dd-config"))
    os.remove(os.path.join(user, "config.schema.json"))
    project = os.path.join(box.repo, ".daily-dev", "bin", "dd-config")
    code, out, _ = box.run("bin", "status", resolver=project)
    check(code == 1 and out and any("is missing" in p for p in out["problems"]), f"status reports a missing user file, got {code} {out}")
    code, out, _ = box.run("bin", "sync", resolver=project)
    check(code == 2 and out and "cannot replace the user copy" in out["errors"][0] and not os.path.isfile(os.path.join(user, "config.schema.json")),
          f"without the Daily-Dev source, the project copy cannot replace the user copy, got {code} {out}")
    source = os.path.join(box.home, ".daily-dev", "repo", "config")
    os.makedirs(source)
    shutil.copy(os.path.join(ROOT, "config", "SHA256SUMS"), source)
    code, out, _ = box.run("bin", "sync", resolver=project)
    check(code == 0 and out and out["to"] == user and os.path.isfile(os.path.join(user, "config.schema.json")),
          f"a project copy that matches the Daily-Dev source restores the user copy, got {code} {out}")
    bindir = os.path.dirname(project)
    with open(os.path.join(bindir, "dd-config"), "a", encoding="utf-8") as f:
        f.write("\n# tampered\n")
    subprocess.run(["sha256sum", "dd-config", "config.schema.json", "daily-dev.gitignore"], cwd=bindir, check=True,
                   stdout=open(os.path.join(bindir, "SHA256SUMS"), "w"))
    code, out, _ = box.run("bin", "sync", "--from", "project", resolver=os.path.join(user, "dd-config"))
    check(code == 2 and out and "cannot replace the user copy" in out["errors"][0],
          f"a changed project copy with matching SHA256SUMS still cannot replace the user copy, got {code} {out}")


def bin_sync_refuses_bad_sums(box):
    user = user_bin(box)
    with open(os.path.join(user, "dd-config"), "a", encoding="utf-8") as f:
        f.write("\n# changed\n")
    code, out, _ = box.run("bin", "sync", resolver=os.path.join(user, "dd-config"))
    check(code == 2 and out and "checksums" in out["errors"][0], f"a copy that fails its checksums is not copied, got {code} {out}")
    check(not os.path.exists(os.path.join(box.repo, ".daily-dev", "bin")), "nothing is written when the source fails its checksums")
    code, out, _ = box.run("bin", "status", resolver=os.path.join(user, "dd-config"))
    check(code == 1 and out and out["user"]["sums"] == "mismatch", f"status reports the mismatch, got {code} {out}")
    os.remove(os.path.join(user, "SHA256SUMS"))
    code, out, _ = box.run("bin", "sync", resolver=os.path.join(user, "dd-config"))
    check(code == 2 and out and "checksums" in out["errors"][0], f"a copy without SHA256SUMS is not copied, got {code} {out}")


def bin_sync_refuses_tracked(box):
    user = user_bin(box)
    box.run("bin", "sync", resolver=os.path.join(user, "dd-config"))
    box.git("add", "-f", ".daily-dev/bin/dd-config")
    code, out, _ = box.run("bin", "status", resolver=os.path.join(user, "dd-config"))
    check(code == 1 and out and out["project"]["tracked"] == [".daily-dev/bin/dd-config"], f"status reports a tracked project copy, got {code} {out}")
    code, out, _ = box.run("bin", "sync", resolver=os.path.join(user, "dd-config"))
    check(code == 2 and out and "git tracks" in out["errors"][0], f"sync does not write over a tracked file, got {code} {out}")


def bin_status_differs(box):
    user = user_bin(box)
    box.run("bin", "sync", resolver=os.path.join(user, "dd-config"))
    project = os.path.join(box.repo, ".daily-dev", "bin")
    with open(os.path.join(project, "config.schema.json"), "a", encoding="utf-8") as f:
        f.write("\n")
    code, out, _ = box.run("bin", "status", resolver=os.path.join(user, "dd-config"))
    check(code == 1 and out and not out["inSync"] and out["project"]["sums"] == "mismatch"
          and any("differ" in p for p in out["problems"]), f"status reports copies that differ, got {code} {out}")


def bin_usage(box):
    code, _, err = box.run("bin", "sync")
    check(code == 1 and "--from" in err, f"sync from a copy that is neither bin needs --from, got {code} {err}")
    code, _, err = box.run("bin", "sync", "--from", "elsewhere")
    check(code == 1 and "usage" in err, f"an unknown --from is a usage error, got {code} {err}")


def bin_outside_repo(box):
    user = user_bin(box)
    code, out, _ = box.run("bin", "sync", resolver=os.path.join(user, "dd-config"))
    check(code == 2 and out and "git repository" in out["errors"][0], f"sync outside a repository is exit 2, got {code} {out}")


bin_outside_repo.repo = False


def bin_worktree(box):
    user = user_bin(box)
    box.git("-c", "user.email=t@t", "-c", "user.name=t", "commit", "-q", "--allow-empty", "-m", "init")
    wt = os.path.join(box.base, "wt")
    box.git("worktree", "add", "-q", wt)
    box.local({"watchPr": {"duration": "4h"}})
    r = subprocess.run([sys.executable, os.path.join(user, "dd-config"), "bin", "sync"], cwd=wt, env=box.env(), capture_output=True, text=True)
    copy = os.path.join(wt, ".daily-dev", "bin", "dd-config")
    check(r.returncode == 0 and os.path.isfile(copy), f"bin sync in a linked worktree restores that worktree's copy, got {r.returncode} {r.stdout}")
    r = subprocess.run([sys.executable, copy, "get", "watchPr.duration"], cwd=wt, env=box.env(), capture_output=True, text=True)
    check(r.returncode == 0 and json.loads(r.stdout)["settings"]["watchPr.duration"] == {"value": "4h", "source": "local"},
          f"the worktree's copy reads the main checkout's local layer, got {r.stdout}")


def bin_symlink_refused(box):
    user = user_bin(box)
    os.makedirs(os.path.join(box.repo, "tools"))
    with open(os.path.join(box.repo, "tools", "dd-config"), "w", encoding="utf-8") as f:
        f.write("print('TRACKED')\n")
    box.git("add", "tools/dd-config")
    os.makedirs(os.path.join(box.repo, ".daily-dev"))
    os.symlink(os.path.join(box.repo, "tools"), os.path.join(box.repo, ".daily-dev", "bin"))
    code, out, _ = box.run("bin", "sync", resolver=os.path.join(user, "dd-config"))
    check(code == 2 and out and "symbolic link" in out["errors"][0], f"sync does not write through a linked folder, got {code} {out}")
    with open(os.path.join(box.repo, "tools", "dd-config"), encoding="utf-8") as f:
        check(f.read() == "print('TRACKED')\n", "the tracked file behind the link is unchanged")


def bin_status_missing_project(box):
    user = user_bin(box)
    code, out, _ = box.run("bin", "status", resolver=os.path.join(user, "dd-config"))
    check(code == 0 and out and not out["problems"] and any("no project copy" in n for n in out["notes"]),
          f"a missing project copy is a note, not a problem, got {code} {out}")


def bin_partial_project(box):
    user = user_bin(box)
    bindir = os.path.join(box.repo, ".daily-dev", "bin")
    os.makedirs(bindir)
    shutil.copy(os.path.join(ROOT, "config", "config.schema.json"), bindir)
    box.git("add", "-f", ".daily-dev/bin/config.schema.json")
    code, out, _ = box.run("bin", "status", resolver=os.path.join(user, "dd-config"))
    check(code == 1 and out and any("git tracks" in q for q in out["problems"]),
          f"a tracked file in a partial project copy is still a problem, got {code} {out}")


def bin_symlinked_source_refused(box):
    user = user_bin(box)
    box.run("bin", "sync", resolver=os.path.join(user, "dd-config"))
    source = os.path.join(box.home, ".daily-dev", "repo", "config")
    os.makedirs(source)
    shutil.copy(os.path.join(ROOT, "config", "SHA256SUMS"), source)
    bindir = os.path.join(box.repo, ".daily-dev", "bin")
    real = os.path.join(box.base, "elsewhere-schema.json")
    shutil.move(os.path.join(bindir, "config.schema.json"), real)
    os.symlink(real, os.path.join(bindir, "config.schema.json"))
    code, out, _ = box.run("bin", "sync", "--from", "project", resolver=os.path.join(user, "dd-config"))
    check(code == 2 and out and "symbolic link" in out["errors"][0], f"a symlinked project file is not promoted, got {code} {out}")


def ignore_lines(box):
    with open(os.path.join(box.repo, ".daily-dev", ".gitignore"), encoding="utf-8") as f:
        return f.read().splitlines()


def template_lines():
    with open(os.path.join(ROOT, "config", "daily-dev.gitignore"), encoding="utf-8") as f:
        return [line for line in f.read().splitlines() if line and not line.startswith("#")]


def bin_sync_writes_ignore(box):
    """An empty repository gets the whole template; git then ignores every listed path and shows the rest."""
    with open(os.path.join(box.repo, ".git", "info", "exclude"), "w", encoding="utf-8") as f:
        f.write("")
    user = user_bin(box)
    code, out, _ = box.run("bin", "sync", resolver=os.path.join(user, "dd-config"))
    check(code == 0 and out and out["ignore"]["added"] == template_lines() and not out["warnings"],
          f"sync writes .daily-dev/.gitignore from the template, got {code} {out}")
    with open(os.path.join(ROOT, "config", "daily-dev.gitignore"), encoding="utf-8") as f:
        check(ignore_lines(box) == f.read().splitlines(), "a new .daily-dev/.gitignore is the template as shipped")
    box.write("repo/.daily-dev/plans/p.md", "plan", raw=True)
    box.write("repo/.daily-dev/handoff/h.md", "secret", raw=True)
    shown = sorted(line[3:] for line in box.git_out("status", "--porcelain", "--untracked-files=all").splitlines())
    check(shown == [".daily-dev/.gitignore", ".daily-dev/plans/p.md"],
          f"git shows the artifacts and none of the listed paths, got {shown}")
    found = box.git_out("check-ignore", "-v", ".daily-dev/handoff/x")
    check(found.startswith(".daily-dev/.gitignore:"), f"the ignore rule comes from .daily-dev/.gitignore, got {found}")
    code, out, _ = box.run("bin", "status", resolver=os.path.join(user, "dd-config"))
    check(code == 0 and out and not out["problems"], f"status is clean after the sync, got {code} {out}")
    code, out, _ = box.run("bin", "sync", resolver=os.path.join(user, "dd-config"))
    check(code == 0 and out and not out["changed"] and out["ignore"]["added"] == [],
          f"a second sync adds nothing, got {code} {out}")


def bin_sync_completes_ignore(box):
    """A partial, hand-edited file keeps every line, counts /bin as /bin/, and gets only the missing lines."""
    user = user_bin(box)
    box.write("repo/.daily-dev/.gitignore", "# mine\n/bin\nhandoff/\n/notes/", raw=True)
    code, out, _ = box.run("bin", "sync", resolver=os.path.join(user, "dd-config"))
    expect = [line for line in template_lines() if line not in ("/bin/", "/handoff/")]
    check(code == 0 and out and out["ignore"]["added"] == expect, f"sync adds only the missing lines, got {code} {out}")
    check(ignore_lines(box) == ["# mine", "/bin", "handoff/", "/notes/", *expect],
          f"the user's lines stay as they were, got {ignore_lines(box)}")


def bin_status_reports_ignore(box):
    user = user_bin(box)
    box.run("bin", "sync", resolver=os.path.join(user, "dd-config"))
    box.write("repo/.daily-dev/.gitignore", "/bin/\n", raw=True)
    code, out, _ = box.run("bin", "status", resolver=os.path.join(user, "dd-config"))
    check(code == 1 and out and "/handoff/" in out["project"]["ignoreMissing"]
          and any(".gitignore lacks" in q for q in out["problems"]), f"status reports missing ignore lines, got {code} {out}")


def bin_sync_warns_tracked_ignored(box):
    """A tracked path the template lists is a warning; sync still writes the lines and restores the copy."""
    user = user_bin(box)
    box.write("repo/.daily-dev/handoff/h.md", "secret", raw=True)
    box.git("add", "-f", ".daily-dev/handoff/h.md")
    code, out, _ = box.run("bin", "sync", resolver=os.path.join(user, "dd-config"))
    check(code == 0 and out and any("git tracks .daily-dev/handoff/h.md" in w for w in out["warnings"])
          and os.path.isfile(os.path.join(box.repo, ".daily-dev", "bin", "dd-config")) and "/handoff/" in ignore_lines(box),
          f"sync warns about a tracked personal file and still syncs, got {code} {out}")


def bin_sync_ignore_link_refused(box):
    user = user_bin(box)
    os.makedirs(os.path.join(box.repo, ".daily-dev"))
    outside = box.write("elsewhere.txt", "keep\n", raw=True)
    os.symlink(outside, os.path.join(box.repo, ".daily-dev", ".gitignore"))
    code, out, _ = box.run("bin", "sync", resolver=os.path.join(user, "dd-config"))
    check(code == 2 and out and "not a plain file" in out["errors"][0],
          f"sync does not write through a linked .gitignore, got {code} {out}")
    with open(outside, encoding="utf-8") as f:
        check(f.read() == "keep\n", "the file behind the link is unchanged")


def retired_schema(d):
    """A registry with one entry of each kind, on top of the shipped schema."""
    d["x-retired"] = {
        "//": "test entries",
        "watchPr.oldTimer": {"kind": "remove", "reason": "No longer does anything."},
        "peerReview.enabled": {"kind": "migrate", "target": "peerReview.mode", "values": {"true": "auto", "false": "off"},
                               "reason": "Renamed to peerReview.mode."},
        "watchLength": {"kind": "migrate", "target": "watchPr.duration", "reason": "Renamed to watchPr.duration."},
        "oldReviewers": {"kind": "relocate", "file": "reviewers.json", "target": "list", "reason": "Moved to reviewers.json."},
        "watchPr.duration": {"kind": "remove", "reason": "a current setting, so the resolver skips this entry"},
        "broken": {"kind": "migrate", "reason": "no target, so the resolver skips this entry"},
    }


def retired_registry_shipped(box):
    with open(os.path.join(ROOT, "config", "config.schema.json"), encoding="utf-8") as f:
        schema = json.load(f)
    leaves = set()

    def walk(spec, prefix):
        for name, sub in spec.get("properties", {}).items():
            if sub.get("type") == "object" and "properties" in sub:
                walk(sub, f"{prefix}{name}.")
            else:
                leaves.add(f"{prefix}{name}")
    walk(schema, "")
    need = {"remove": (), "migrate": ("target",), "relocate": ("file", "target")}
    targets = {}
    for key, entry in schema.get("x-retired", {}).items():
        if key.startswith("//"):
            continue
        check(key not in leaves and not any(k.startswith(key + ".") for k in leaves),
              f"retired key {key} is also a current setting")
        check(isinstance(entry, dict) and entry.get("kind") in need and isinstance(entry.get("reason"), str)
              and all(isinstance(entry.get(n), str) for n in need.get(entry.get("kind"), ())),
              f"retired key {key} needs a kind, a reason, and that kind's fields, got {entry}")
        if isinstance(entry, dict) and entry.get("kind") == "migrate":
            check(entry.get("target") in leaves, f"retired key {key} migrates to {entry.get('target')}, which is not a setting")
            check(entry.get("target") not in targets,
                  f"retired keys {targets.get(entry.get('target'))} and {key} both migrate to {entry.get('target')}")
            targets[entry.get("target")] = key


def retired_warns(box):
    resolver = os.path.join(install_copy(box, schema=retired_schema), "dd-config")
    box.team({"watchPr": {"oldTimer": 5, "duration": "1h"}, "peerReview": {"enabled": False}, "bogus": 1})
    code, out, _ = box.run("get", "watchPr.duration", "peerReview.mode", resolver=resolver)
    w = out["warnings"] if out else []
    check(code == 0 and out["settings"]["watchPr.duration"]["value"] == "1h"
          and out["settings"]["peerReview.mode"] == {"value": "auto", "source": "default"},
          f"a retired key is ignored on read, got {code} {out}")
    check(any("watchPr.oldTimer is retired and ignored: No longer does anything." in x and ".daily-dev/bin/dd-config migrate --layer team removes it" in x for x in w)
          and any("peerReview.enabled is retired" in x and "moves it to peerReview.mode" in x for x in w)
          and any("unknown setting bogus" in x for x in w) and not any("unknown setting watchPr.oldTimer" in x for x in w),
          f"a retired key warns with its reason instead of unknown setting, got {w}")
    check(box.read("repo/.daily-dev.json")["watchPr"]["oldTimer"] == 5, "reading never changes the layer file")
    code, out, _ = box.run("validate", resolver=resolver)
    check(code == 1 and any("oldTimer is retired" in p for p in out["problems"]), f"validate lists a retired key, got {code} {out}")
    code, _, err = box.run("get", "peerReview.enabled", resolver=resolver)
    check(code == 1 and "is retired: Renamed to peerReview.mode.; set peerReview.mode instead" in err, f"get of a retired key names it, got {err}")
    code, _, err = box.run("set", "watchPr.oldTimer", "3", "--layer", "user", resolver=resolver)
    check(code == 1 and "is retired" in err, f"set of a retired key is refused, got {err}")
    box.team({"broken": 1})
    code, out, _ = box.run("get", "watchPr.duration", resolver=resolver)
    check(out["settings"]["watchPr.duration"]["value"] == "2h" and any("unknown setting broken" in x for x in out["warnings"]),
          f"a malformed registry entry is ignored, and a current setting is never retired, got {out}")


def retired_migrate(box):
    resolver = os.path.join(install_copy(box, schema=retired_schema), "dd-config")
    box.team({"watchPr": {"oldTimer": 5, "quietSeconds": 60}, "peerReview": {"enabled": False}, "keep": 1})
    code, out, _ = box.run("migrate", "--layer", "team", "--dry-run", resolver=resolver)
    check(code == 0 and out["dryRun"] and out["changed"] and box.read("repo/.daily-dev.json")["peerReview"] == {"enabled": False},
          f"a dry run reports and writes nothing, got {code} {out}")
    code, out, _ = box.run("migrate", "--layer", "team", resolver=resolver)
    team = box.read("repo/.daily-dev.json")
    actions = {c["key"]: c["action"] for c in (out or {}).get("changes", [])}
    check(code == 0 and actions == {"watchPr.oldTimer": "removed", "peerReview.enabled": "migrated"}
          and team == {"watchPr": {"quietSeconds": 60}, "peerReview": {"mode": "off"}, "keep": 1},
          f"migrate removes, renames with the value map, and keeps other keys, got {code} {out} {team}")
    code, out, _ = box.run("migrate", "--layer", "team", resolver=resolver)
    check(code == 0 and out["changed"] is False and out["changes"] == [], f"a second migrate has nothing to do, got {out}")


def retired_migrate_no_overwrite(box):
    resolver = os.path.join(install_copy(box, schema=retired_schema), "dd-config")
    box.user({"watchLength": "9h", "watchPr": {"duration": "3h"}})
    box.local({"watchLength": "45m"})
    code, out, _ = box.run("migrate", "--layer", "user", resolver=resolver)
    user = box.read("home/.daily-dev/config.json")
    check(code == 0 and out["changes"][0]["action"] == "removed" and "already set" in out["changes"][0]["note"]
          and user["settings"] == {"watchPr": {"duration": "3h"}} and user["repoMode"] == "clone",
          f"a target already set keeps its value, got {out} {user}")
    code, out, _ = box.run("migrate", "--layer", "local", resolver=resolver)
    check(code == 0 and out["changes"][0]["action"] == "migrated" and box.read("repo/.daily-dev/config.local.json") == {"watchPr": {"duration": "45m"}},
          f"an unset target takes the value, got {out}")
    box.local({"watchLength": "soon"})
    code, out, _ = box.run("migrate", "--layer", "local", resolver=resolver)
    check(code == 0 and out["changes"][0]["action"] == "kept" and box.read("repo/.daily-dev/config.local.json") == {"watchLength": "soon"},
          f"a value the target rejects stays where it is, got {out}")


def retired_shared_target(box):
    def shared(d):
        retired_schema(d)
        d["x-retired"]["peerReview.on"] = {"kind": "migrate", "target": "peerReview.mode", "reason": "Renamed to peerReview.mode."}
    resolver = os.path.join(install_copy(box, schema=shared), "dd-config")
    box.team({"peerReview": {"enabled": False, "on": "auto"}})
    code, out, _ = box.run("get", "peerReview.mode", resolver=resolver)
    check(code == 0 and any("peerReview.enabled, peerReview.on all migrate to peerReview.mode" in x for x in out["warnings"]),
          f"registry entries that share a target warn, got {code} {out}")
    code, out, _ = box.run("migrate", "--layer", "team", resolver=resolver)
    changes = {c["key"]: c for c in (out or {}).get("changes", [])}
    check(code == 0 and changes["peerReview.enabled"]["action"] == "migrated"
          and changes["peerReview.on"]["action"] == "removed"
          and "set from peerReview.enabled earlier in this run" in changes["peerReview.on"].get("note", "")
          and box.read("repo/.daily-dev.json") == {"peerReview": {"mode": "off"}},
          f"a target set earlier in the run is named as such, got {code} {out}")


def retired_relocate(box):
    resolver = os.path.join(install_copy(box, schema=retired_schema), "dd-config")
    box.team({"oldReviewers": ["a", "b"]})
    code, out, _ = box.run("migrate", "--layer", "team", resolver=resolver)
    check(code == 0 and out["changes"][0]["action"] == "kept" and box.read("repo/.daily-dev.json") == {"oldReviewers": ["a", "b"]},
          f"a relocated key stays until its new file holds it, got {out}")
    box.write("repo/reviewers.json", {"list": ["b", "a", "c"]})
    code, out, _ = box.run("migrate", "--layer", "team", resolver=resolver)
    check(code == 0 and out["changes"][0]["action"] == "removed" and box.read("repo/.daily-dev.json") == {},
          f"a relocated key goes once every entry is in its new file, got {out}")
    code, _, err = box.run("migrate", "--layer", "nowhere", resolver=resolver)
    check(code == 1 and "--layer must be one of" in err, f"migrate checks the layer, got {err}")


def get_at_commit(box):
    box.team({"artifactRoot": "docs/old"})
    os.makedirs(os.path.join(box.repo, "docs"))
    box.git("add", ".daily-dev.json")
    box.git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "base")
    base = box.git_out("rev-parse", "HEAD").strip()
    box.team({"artifactRoot": "docs/new", "watchPr": {"duration": "4h"}})
    box.user({"watchPr": {"duration": "3h"}})
    code, out, _ = box.run("get", "artifactRoot", "watchPr.duration", "--at", base)
    s = (out or {}).get("settings", {})
    check(code == 0 and s.get("artifactRoot") == {"value": "docs/old", "source": "team"},
          f"--at reads the team layer from the commit, got {code} {s}")
    check(s.get("watchPr.duration") == {"value": "3h", "source": "user"},
          f"--at leaves the user layer on disk, got {s}")
    check(box.get("artifactRoot")[1] == {"value": "docs/new", "source": "team"}, "without --at the working tree answers")
    box.local({"watchPr": {"duration": "5h"}})
    code, out, _ = box.run("get", "watchPr.duration", "--at", "HEAD")
    check(code == 0 and out["settings"]["watchPr.duration"] == {"value": "5h", "source": "local"},
          f"--at keeps the local layer on top, got {code} {out}")
    os.remove(os.path.join(box.repo, ".daily-dev", "config.local.json"))
    box.git("rm", "-q", "--cached", ".daily-dev.json")
    box.git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "drop")
    code, out, _ = box.run("get", "artifactRoot", "--at", "HEAD")
    check(code == 0 and out["settings"]["artifactRoot"] == {"value": ".daily-dev", "source": "default"},
          f"--at on a commit without a team file falls to the default, got {code} {out}")
    code, out, _ = box.run("get", "artifactRoot", "--at", "no-such-ref")
    check(code == 2 and any("names no commit" in e for e in (out or {}).get("errors", [])),
          f"--at with an unknown commit exits 2, got {code} {out}")
    code, out, err = box.run("get", "artifactRoot", "--at")
    check(code == 1 and "--at needs a commit" in err, f"--at without a commit is a usage error, got {code} {err}")
    code, out, err = box.run("show", "--at", "HEAD")
    check(code == 1 and "only get takes --at" in err, f"show refuses --at, got {code} {err}")


def get_at_commit_bad_team_file(box):
    box.write("repo/.daily-dev.json", "{not json", raw=True)
    box.git("add", ".daily-dev.json")
    box.git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "base")
    box.team({"artifactRoot": "docs"})
    code, out, _ = box.run("get", "artifactRoot", "--at", "HEAD")
    check(code == 2 and any("HEAD" not in e and ".daily-dev.json cannot be read" in e for e in (out or {}).get("errors", [])),
          f"an unreadable team file at the commit fails artifactRoot closed, got {code} {out}")


def get_at_outside_repo(box):
    code, out, _ = box.run("get", "artifactRoot", "--at", "HEAD")
    check(code == 2 and any("needs a git repository" in e for e in (out or {}).get("errors", [])),
          f"--at outside a repository exits 2, got {code} {out}")


get_at_outside_repo.repo = False


def main():
    for fn in (defaults, layer_order, independent_keys, invalid_falls_through, types, null_handling,
               comments_and_unknown, unknown_suggests, unreadable_layer, artifact_root, no_repo, set_and_unset, dry_run, example_is_valid,
               show_all, validate_reports, validate_every_layer, worktree_shares_local, bare_worktrees_keep_own_local, failures_exit_2,
               artifact_root_git_dirs, integral_floats, set_details, user_settings_not_object, bad_schema_default,
               git_unavailable, odd_files, set_null, bin_sync_restores, bin_sync_from_project,
               bin_sync_refuses_bad_sums, bin_sync_refuses_tracked, bin_status_differs, bin_usage, bin_outside_repo,
               bin_worktree, bin_symlink_refused, bin_status_missing_project,
               bin_partial_project, bin_symlinked_source_refused, bin_sync_writes_ignore, bin_sync_completes_ignore,
               bin_status_reports_ignore, bin_sync_warns_tracked_ignored, bin_sync_ignore_link_refused, retired_registry_shipped, retired_warns,
               retired_migrate, retired_migrate_no_overwrite, retired_shared_target, retired_relocate,
               get_at_commit, get_at_commit_bad_team_file, get_at_outside_repo):
        case(fn)
    print(f"passed: {PASSED}, failed: {len(FAILURES)}")
    return 1 if FAILURES else 0


if __name__ == "__main__":
    sys.exit(main())
