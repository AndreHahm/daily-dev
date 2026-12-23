#!/usr/bin/env python3
"""Offline tests for dd-playbook's scripts/playbook.py and its shipped rules, run against both editions' copies.

Usage: scripts/test-dd-playbook.py   (from anywhere; needs python3 and git, never the network)
Exits non-zero when any test fails.

Each test works in a new git repository in a temporary folder, with git's global and system
configuration turned off, so the user's ignore files and identity play no part.
"""

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

sys.dont_write_bytecode = True
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EDITIONS = [ed for ed in ("claude", "codex") if os.path.isdir(os.path.join(ROOT, ed, "skills", "dd-playbook"))]
WORK = tempfile.mkdtemp(prefix="daily-dev-playbook.", dir=os.environ.get("TMPDIR") or "/tmp")
GIT_ENV = {"GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1", "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t",
           "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t"}
# Names that belong to the workflow the shipped rules were consolidated from, which no shipped file may carry.
SOURCE_NAMES = re.compile(r"\bdlc\b|custom-dlc|dlc-state|\baudit\.md\b|\.temp/|\b(?:Preparation|Operations) (?:stage|phase)\b", re.IGNORECASE)
SKILL = None  # set per edition in main()


def env():
    e = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    e.update(GIT_ENV)
    return e


class Base(unittest.TestCase):
    def setUp(self):
        self.repo = tempfile.mkdtemp(dir=WORK)
        self.git("init", "-q")
        self.write("src/api/handler.py", "x = 1\n")
        self.write("README.md", "# r\n")
        self.git("add", "-A")
        self.git("commit", "-qm", "init")
        self.pb = os.path.join(self.repo, ".daily-dev", "playbook")
        self.assets = os.path.join(SKILL, "assets")

    def git(self, *args):
        return subprocess.run(["git", "-C", self.repo, *args], capture_output=True, text=True, env=env(), check=True)

    def write(self, rel, text):
        path = os.path.join(self.repo, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
        return path

    def read(self, rel):
        with open(os.path.join(self.repo, rel), encoding="utf-8") as f:
            return f.read()

    def run_cli(self, *args, ok=True):
        r = subprocess.run([sys.executable, os.path.join(SKILL, "scripts", "playbook.py"), *args, "--playbook", self.pb],
                           capture_output=True, text=True, env=env(), cwd=self.repo)
        if ok:
            self.assertEqual(r.returncode, 0, f"{args}: {r.stderr}{r.stdout}")
        return r

    def json(self, *args, ok=True):
        r = self.run_cli(*args, ok=ok)
        return json.loads(r.stdout) if r.stdout.strip() else {"returncode": r.returncode, "stderr": r.stderr}

    def init(self):
        return self.json("init", "--assets", self.assets)

    def check(self, assets=True):
        r = self.run_cli("check", *(["--assets", self.assets] if assets else []), ok=False)
        self.assertIn(r.returncode, (0, 1), r.stderr)
        return json.loads(r.stdout)

    def messages(self, out, kind="problems"):
        return [p["message"] for p in out[kind]]

    def rule_file(self, rel, body, fm="summary: s\n"):
        return self.write(f".daily-dev/playbook/{rel}", f"---\n{fm}---\n\n# T\n\n{body}")


RULE = "## {id}: Title\n\n**Rule:** Do it.\n\n**Why:** Because.\n\n**Verify:**\n- It is done\n\n"


class ShippedRules(Base):
    def packs(self):
        return sorted(os.listdir(os.path.join(self.assets, "packs")))

    def test_full_install_passes_check(self):
        self.init()
        for pack in self.packs():
            manifest = self.read_asset(f"packs/{pack}/PACK.md")
            args = ["install", "--assets", self.assets, "--pack", pack]
            if "opt-in:" in manifest:
                args += ["--enabled", "yes"]
            modes = re.search(r"(?m)^modes:\s*\[([^\]]*)\]", manifest)
            if modes:
                args += ["--mode", modes.group(1).split(",")[0].strip()]
            self.json(*args)
        self.write("CLAUDE.md", "## Playbook\n\n`.daily-dev/playbook/PLAYBOOK.md`\n\n@.daily-dev/playbook/PLAYBOOK.md\n")
        self.write("AGENTS.md", "## Playbook\n\n`.daily-dev/playbook/PLAYBOOK.md`\n")
        out = self.check()
        self.assertEqual(out["problems"], [])
        self.assertEqual([w for w in out["warnings"] if "budget" not in w["message"]], [])
        self.assertEqual(out["refresh"], [])

    def read_asset(self, rel):
        with open(os.path.join(self.assets, rel), encoding="utf-8") as f:
            return f.read()

    def test_manifests_are_valid(self):
        for pack in self.packs():
            text = self.read_asset(f"packs/{pack}/PACK.md")
            fm = dict(re.findall(r"(?m)^([\w-]+):\s*(.*)$", text.split("---")[1]))
            self.assertTrue(fm.get("summary"), pack)
            self.assertTrue(("stage" in fm) != ("section" in fm), f"{pack}: needs exactly one of stage or section")
            if "stage" in fm:
                self.assertIn(fm["stage"], ("plan", "implement", "test", "review", "ship"), pack)
                self.assertNotIn("opt-in", fm, pack)
            else:
                joins = [j.strip() for j in fm["joins"].strip("[]").split(",")]
                self.assertTrue(set(joins) <= {"plan", "implement", "test", "review", "ship"}, pack)
            if "opt-in" in fm:
                self.assertTrue(os.path.isfile(os.path.join(self.assets, "packs", pack, fm["opt-in"])), pack)
                self.assertRegex(self.read_asset(f"packs/{pack}/{fm['opt-in']}"), r"(?m)\?\s*$", pack)

    def test_no_shipped_file_names_the_source_workflow(self):
        for dirpath, _, files in os.walk(self.assets):
            for f in files:
                path = os.path.join(dirpath, f)
                with open(path, encoding="utf-8") as fh:
                    m = SOURCE_NAMES.search(fh.read())
                self.assertIsNone(m, f"{os.path.relpath(path, self.assets)} names '{m and m.group(0)}'")

    def test_opt_in_question_reaches_the_sections_table(self):
        self.init()
        for pack in self.packs():
            if "opt-in:" in self.read_asset(f"packs/{pack}/PACK.md"):
                row = self.json("install", "--assets", self.assets, "--pack", pack, "--enabled", "undecided")["section"]
                self.assertTrue(row["question"].endswith("?"), pack)
                self.assertEqual(row["enabled"], "undecided")
        self.assertEqual(self.check()["problems"], [])


class Init(Base):
    def test_init_installs_common_and_writes_the_index(self):
        out = self.init()
        self.assertTrue(out["installed"])
        self.assertTrue(all(i["result"] == "installed" for i in out["installed"]))
        text = self.read(".daily-dev/playbook/PLAYBOOK.md")
        self.assertIn("[common/terminology.md](common/terminology.md)", text)
        self.assertRegex(self.read(".daily-dev/playbook/common/terminology.md"), r"(?m)^origin: dd-playbook/common/terminology\.md@[0-9a-f]{12}$")

    def test_init_refuses_an_existing_playbook(self):
        self.init()
        self.assertEqual(self.run_cli("init", "--assets", self.assets, ok=False).returncode, 2)

    def test_commands_need_a_playbook(self):
        self.assertEqual(self.run_cli("index", ok=False).returncode, 2)


class Index(Base):
    def test_stale_table_is_a_problem_until_index_runs(self):
        self.init()
        self.rule_file("implement/api.md", RULE.format(id="API-01") + RULE.format(id="API-03"), "summary: API rules\nlevel: should\n")
        self.assertIn("the rules table is out of date; run index", self.messages(self.check()))
        out = self.json("index")
        self.assertTrue(out["changed"])
        self.assertEqual(out["prefixes"]["API"]["next"], 4)
        row = next(r for r in out["rows"] if r["file"] == "implement/api.md")
        self.assertEqual((row["level"], row["rules"], row["stage"]), ("should", 2, "implement"))
        self.assertEqual(self.check()["problems"], [])
        self.assertEqual(self.check()["prefixes"]["API"]["next"], 4)

    def test_strongest_level_counts_active_rule_overrides(self):
        self.init()
        body = RULE.format(id="X-01") + RULE.format(id="X-02").replace("**Verify:**", "**Level:** must\n\n**Verify:**")
        self.rule_file("review/x.md", body, "summary: s\nlevel: should\n")
        row = next(r for r in self.json("index")["rows"] if r["file"] == "review/x.md")
        self.assertEqual(row["level"], "must")
        retired = body.replace("**Level:** must", "**Level:** must\n\n**Status:** retired")
        self.rule_file("review/x.md", retired, "summary: s\nlevel: should\n")
        row = next(r for r in self.json("index")["rows"] if r["file"] == "review/x.md")
        self.assertEqual((row["level"], row["rules"]), ("should", 1))


class Select(Base):
    def setUp(self):
        super().setUp()
        self.init()

    def paths(self, out):
        return [f["path"] for f in out["files"]]

    def test_applies_to_filters_by_paths(self):
        self.rule_file("implement/api.md", RULE.format(id="API-01"), 'summary: s\napplies-to: ["src/api/**"]\n')
        self.rule_file("implement/web.md", RULE.format(id="WEB-01"), 'summary: s\napplies-to: ["web/*.ts"]\n')
        self.json("index")
        out = self.json("select", "--stage", "implement", "--paths", "src/api/handler.py")
        self.assertIn(".daily-dev/playbook/implement/api.md", self.paths(out))
        self.assertNotIn(".daily-dev/playbook/implement/web.md", self.paths(out))
        self.assertIn({"path": ".daily-dev/playbook/implement/web.md", "reason": "applies-to matches no path in scope"}, out["skipped"])
        everything = self.json("select", "--stage", "implement")
        self.assertIn(".daily-dev/playbook/implement/web.md", self.paths(everything))
        self.assertTrue(any(p.startswith(".daily-dev/playbook/common/") for p in self.paths(out)))

    def test_other_stages_and_retired_files_stay_out(self):
        self.rule_file("review/r.md", RULE.format(id="R-01"))
        self.rule_file("implement/old.md", RULE.format(id="OLD-01"), "summary: s\nstatus: retired\n")
        out = self.json("select", "--stage", "implement")
        self.assertNotIn(".daily-dev/playbook/review/r.md", self.paths(out))
        self.assertIn({"path": ".daily-dev/playbook/implement/old.md", "reason": "retired"}, out["skipped"])

    def test_sections_load_only_when_enabled(self):
        self.json("install", "--assets", self.assets, "--pack", "security-baseline", "--enabled", "yes")
        self.json("install", "--assets", self.assets, "--pack", "property-based-testing", "--enabled", "yes", "--mode", "partial")
        out = self.json("select", "--stage", "review")
        self.assertIn(".daily-dev/playbook/security/security-baseline.md", self.paths(out))
        pbt = next(f for f in out["files"] if f["group"] == "property-based-testing")
        self.assertEqual(pbt["mode"], "partial")
        self.assertEqual(pbt["opt_in"], ".daily-dev/playbook/property-based-testing/property-based-testing.opt-in.md")
        self.json("section", "--name", "security", "--enabled", "no")
        out = self.json("select", "--stage", "review")
        self.assertNotIn(".daily-dev/playbook/security/security-baseline.md", self.paths(out))
        self.assertIn({"section": "security", "enabled": "no"}, out["sections_off"])
        self.assertNotIn("security", [f["group"] for f in self.json("select", "--stage", "ship")["files"]])

    def test_linked_sources_load_for_their_stages(self):
        self.write("CODING_STANDARDS.md", "# Standards\n")
        self.json("link", "--path", "CODING_STANDARDS.md", "--stages", "implement,review", "--summary", "Code rules")
        self.assertIn({"path": "CODING_STANDARDS.md", "group": "linked"}, self.json("select", "--stage", "review")["files"])
        self.assertNotIn("CODING_STANDARDS.md", self.paths(self.json("select", "--stage", "plan")))
        self.json("link", "--path", "CODING_STANDARDS.md", "--remove")
        self.assertNotIn("CODING_STANDARDS.md", self.paths(self.json("select", "--stage", "review")))

    def test_unknown_stage_is_refused(self):
        self.assertEqual(self.run_cli("select", "--stage", "deploy", ok=False).returncode, 2)

    def test_ref_reads_the_playbook_as_the_commit_holds_it(self):
        base_without = self.git("rev-parse", "HEAD").stdout.strip()
        self.rule_file("review/old.md", RULE.format(id="OLD-01"))
        self.json("index")
        os.symlink(os.path.join(self.repo, "README.md"), os.path.join(self.pb, "review", "link.md"))
        self.git("add", "-A")
        self.git("commit", "-qm", "playbook")
        base = self.git("rev-parse", "HEAD").stdout.strip()
        os.remove(os.path.join(self.pb, "review", "old.md"))
        self.rule_file("review/new.md", RULE.format(id="NEW-01"))
        self.json("index")
        out = self.json("select", "--stage", "review", "--ref", "HEAD")
        self.assertEqual(out["ref"], base)
        self.assertIn(".daily-dev/playbook/review/old.md", self.paths(out))
        self.assertNotIn(".daily-dev/playbook/review/new.md", self.paths(out))
        self.assertNotIn(".daily-dev/playbook/review/link.md", self.paths(out))
        self.assertTrue(any(p.startswith(".daily-dev/playbook/common/") for p in self.paths(out)))
        self.assertIn(".daily-dev/playbook/review/new.md", self.paths(self.json("select", "--stage", "review")))
        missing = self.json("select", "--stage", "review", "--ref", base_without)
        self.assertEqual((missing["missing"], missing["files"], missing["ref"]), (True, [], base_without))
        alias = os.path.join(WORK, f"alias-{os.path.basename(self.repo)}")
        os.symlink(self.repo, alias)
        r = subprocess.run([sys.executable, os.path.join(SKILL, "scripts", "playbook.py"), "select", "--stage", "review",
                            "--ref", "HEAD", "--playbook", os.path.join(alias, ".daily-dev", "playbook")],
                           capture_output=True, text=True, env=env(), cwd=alias)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.write("CODING_STANDARDS.md", "# Standards\n")
        self.json("link", "--path", "CODING_STANDARDS.md", "--stages", "review")
        self.git("add", "-A")
        self.git("commit", "-qm", "link")
        os.remove(os.path.join(self.repo, "README.md"))
        os.rename(self.pb, os.path.join(self.repo, "moved"))
        os.symlink(os.path.join(self.repo, "moved"), self.pb)
        out = self.json("select", "--stage", "review", "--ref", "HEAD")
        self.assertIn("CODING_STANDARDS.md", self.paths(out))
        self.assertIn(".daily-dev/playbook/review/new.md", self.paths(out))
        self.git("rm", "-q", "--cached", "CODING_STANDARDS.md")
        self.git("commit", "-qm", "drop standards")
        out = self.json("select", "--stage", "review", "--ref", "HEAD")
        self.assertIn({"path": "CODING_STANDARDS.md", "reason": "not a regular file at the commit"}, out["skipped"])
        r = self.run_cli("select", "--stage", "review", "--ref", "no-such-ref", ok=False)
        self.assertEqual(r.returncode, 2)
        self.assertIn("names no commit", r.stderr)


class Check(Base):
    def setUp(self):
        super().setUp()
        self.init()

    def after_index(self):
        self.json("index")
        return self.check()

    def test_rule_structure_problems(self):
        self.rule_file("implement/a.md", RULE.format(id="A-01") + RULE.format(id="B-01"))
        self.rule_file("review/c.md", RULE.format(id="A-02") + "## C-01: No checks\n\n**Rule:** x\n\n")
        self.rule_file("plan/d.md", "Just prose.\n", "summary: \nlevel: maybe\n")
        msgs = self.messages(self.after_index())
        self.assertIn("mixes ID prefixes A, B; one file has one prefix", msgs)
        self.assertTrue(any("ID prefix A is already used by" in m for m in msgs))
        self.assertIn("C-01: no **Verify:** line", msgs)
        self.assertIn("holds no rule (a `## PREFIX-NN: title` heading)", msgs)
        self.assertIn("frontmatter has no summary", msgs)
        self.assertIn("frontmatter level 'maybe' is not must or should", msgs)

    def test_duplicate_ids_and_missing_why(self):
        self.rule_file("implement/a.md", RULE.format(id="A-01") + RULE.format(id="A-01").replace("**Why:** Because.\n\n", ""))
        out = self.after_index()
        self.assertTrue(any(m.startswith("rule ID A-01 is also used at") for m in self.messages(out)))
        self.assertTrue(any("no **Why:** line" in m for m in self.messages(out, "warnings")))

    def test_unmatched_glob_unknown_and_nested_folders(self):
        self.rule_file("implement/a.md", RULE.format(id="A-01"), 'summary: s\napplies-to: ["nowhere/**"]\n')
        self.rule_file("frontend/b.md", RULE.format(id="B-01"))
        self.rule_file("review/deep/c.md", RULE.format(id="C-01"))
        msgs = self.messages(self.after_index())
        self.assertIn("applies-to glob 'nowhere/**' matches no tracked file", msgs)
        self.assertIn("folder is neither a stage nor a section in the sections table", msgs)
        self.assertIn("rule files sit directly in a stage or section folder, not in subfolders", msgs)

    def test_glob_with_double_star_inside_a_segment_warns(self):
        self.rule_file("implement/a.md", RULE.format(id="A-01"), 'summary: s\napplies-to: ["**.md", "**/*.md"]\n')
        warnings = self.messages(self.after_index(), "warnings")
        self.assertTrue(any("'**.md' has a ** inside a path segment" in m for m in warnings))
        self.assertFalse(any("'**/*.md'" in m for m in warnings))

    def test_ignored_playbook_names_the_source(self):
        self.write(".daily-dev/.gitignore", "/playbook/\n")
        msgs = self.messages(self.check())
        self.assertTrue(any(m.startswith("git ignores the playbook (.daily-dev/.gitignore:1:/playbook/)") for m in msgs), msgs)

    def test_out_of_stage_text_is_a_warning(self):
        self.rule_file("implement/a.md", RULE.format(id="A-01").replace("Do it.", "Always git push when done."))
        out = self.after_index()
        self.assertEqual(out["problems"], [])
        self.assertTrue(any("'git push'" in m for m in self.messages(out, "warnings")))

    def test_pointers(self):
        warnings = self.messages(self.check(), "warnings")
        self.assertIn("missing, so tools that read it never see the playbook pointer", warnings)
        self.write("CLAUDE.md", "See `.daily-dev/playbook/PLAYBOOK.md`.\n")
        warnings = self.messages(self.check(), "warnings")
        self.assertIn("has no `@.daily-dev/playbook/PLAYBOOK.md` import line", warnings)
        self.write("CLAUDE.md", "See `.daily-dev/playbook/PLAYBOOK.md`.\n@.daily-dev/playbook/PLAYBOOK.md\n")
        self.write("AGENTS.md", "See `.daily-dev/playbook/PLAYBOOK.md`.\n")
        self.assertEqual(self.check()["warnings"], [])

    def test_removed_common_file_is_a_problem(self):
        self.git("add", "-A")
        self.git("commit", "-qm", "playbook")
        os.remove(os.path.join(self.pb, "common", "terminology.md"))
        self.json("index")
        removed = "a shipped common rule file was removed; restore it and retire the rules the team disagrees with"
        self.assertIn(removed, self.messages(self.check()))
        self.git("commit", "-qam", "remove")
        self.assertIn(removed, self.messages(self.check()))

    def test_link_outside_the_repository_is_refused(self):
        outside = os.path.join(WORK, "outside.md")
        with open(outside, "w", encoding="utf-8") as f:
            f.write("# x\n")
        self.assertEqual(self.run_cli("link", "--path", outside, "--stages", "review", ok=False).returncode, 2)
        self.assertEqual(self.run_cli("link", "--path", "../outside.md", "--stages", "review", ok=False).returncode, 2)
        self.assertEqual(self.run_cli("link", "--path", "nope.md", "--remove", ok=False).returncode, 2)

    def test_fenced_examples_are_not_rules(self):
        body = RULE.format(id="A-01") + "```markdown\n## A-01: Example\n\ngit push\n```\n"
        self.rule_file("implement/a.md", body)
        out = self.after_index()
        self.assertEqual(out["problems"], [])
        self.assertFalse(any("git push" in m for m in self.messages(out, "warnings")))

    def test_empty_frontmatter_reports_the_missing_summary(self):
        self.write(".daily-dev/playbook/implement/a.md", "---\n---\n\n# T\n\n" + RULE.format(id="A-01"))
        msgs = self.messages(self.after_index())
        self.assertIn("frontmatter has no summary", msgs)
        self.assertFalse(any("not closed" in m for m in msgs))

    def test_bad_sections_table(self):
        text = self.read(".daily-dev/playbook/PLAYBOOK.md").replace(
            "|---|---|---|---|---|---|\n", "|---|---|---|---|---|---|\n| `extra` | deploy | — | yes | — | — |\n", 1)
        self.write(".daily-dev/playbook/PLAYBOOK.md", text)
        msgs = self.messages(self.check())
        self.assertTrue(any("joins unknown stage 'deploy'" in m for m in msgs), msgs)
        self.assertTrue(any("is enabled but .daily-dev/playbook/extra/ does not exist" in m for m in msgs), msgs)

    def test_section_command_validates(self):
        self.assertEqual(self.run_cli("section", "--name", "x", "--joins", "deploy", ok=False).returncode, 2)
        self.assertEqual(self.run_cli("section", "--name", "plan", "--joins", "review", ok=False).returncode, 2)
        self.assertEqual(self.run_cli("section", "--name", "y", ok=False).returncode, 2)
        self.assertEqual(self.run_cli("section", "--name", "z", "--joins", "review", "--enabled", "no", ok=False).returncode, 2)
        row = self.json("section", "--name", "data-migrations", "--joins", "implement,review", "--opt-in", "m.opt-in.md")["section"]
        self.assertEqual(row["opt_in"], "data-migrations/m.opt-in.md")
        self.write(".daily-dev/playbook/data-migrations/m.opt-in.md", "Turn it on?\n")
        os.makedirs(os.path.join(self.pb, "data-migrations"), exist_ok=True)
        self.rule_file("data-migrations/m.md", RULE.format(id="MIG-01"))
        self.json("index")
        self.assertEqual(self.check()["problems"], [])

    def test_link_command_validates(self):
        self.assertEqual(self.run_cli("link", "--path", "missing.md", "--stages", "review", ok=False).returncode, 2)
        self.assertEqual(self.run_cli("link", "--path", "README.md", "--stages", "deploy", ok=False).returncode, 2)
        self.assertEqual(self.run_cli("link", "--path", ".daily-dev/playbook/common/terminology.md", "--stages", "review",
                                      ok=False).returncode, 2)
        self.json("link", "--path", "README.md", "--stages", "plan")
        os.remove(os.path.join(self.repo, "README.md"))
        self.assertIn("linked source README.md does not exist", self.messages(self.check()))


class Refresh(Base):
    def setUp(self):
        super().setUp()
        shipped = os.path.join(WORK, f"assets-{os.path.basename(self.repo)}")
        shutil.copytree(os.path.join(SKILL, "assets"), shipped)
        self.assets = shipped
        self.init()

    def ship_change(self, rel, old, new):
        path = os.path.join(self.assets, rel)
        with open(path, encoding="utf-8") as f:
            text = f.read()
        self.assertIn(old, text)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text.replace(old, new, 1))

    def test_untouched_copy_refreshes_and_edited_copy_gets_a_merge(self):
        self.ship_change("common/terminology.md", "# Terminology", "# Terminology\n\nShipped addition.")
        self.ship_change("common/adaptive-depth.md", "---\n\n#", "---\n\nShipped note.\n\n#")
        adaptive = os.path.join(self.pb, "common", "adaptive-depth.md")
        with open(adaptive, encoding="utf-8") as f:
            text = f.read()
        with open(adaptive, "w", encoding="utf-8") as f:
            f.write(text + "\nTeam note.\n")
        refresh = {r["path"]: r["action"] for r in self.check()["refresh"]}
        self.assertEqual(refresh, {".daily-dev/playbook/common/terminology.md": "refresh",
                                   ".daily-dev/playbook/common/adaptive-depth.md": "merge"})
        out = {i["file"]: i["result"] for i in self.json("install", "--assets", self.assets, "--common", "--refresh")["installed"]}
        self.assertEqual(out["common/terminology.md"], "installed")
        self.assertEqual(out["common/adaptive-depth.md"], "edited")
        self.assertIn("Shipped addition.", self.read(".daily-dev/playbook/common/terminology.md"))
        self.assertIn("Team note.", self.read(".daily-dev/playbook/common/adaptive-depth.md"))
        self.assertEqual([r["path"] for r in self.check()["refresh"]], [".daily-dev/playbook/common/adaptive-depth.md"])

    def test_new_shipped_common_file_is_an_install_item(self):
        with open(os.path.join(self.assets, "common", "new-topic.md"), "w", encoding="utf-8") as f:
            f.write("---\nsummary: s\n---\n\n# New\n\n" + RULE.format(id="NEW-01"))
        out = self.check()
        self.assertEqual(out["problems"], [])
        self.assertIn({"path": ".daily-dev/playbook/common/new-topic.md", "kind": "rules", "source": "common/new-topic.md",
                       "action": "install", "message": "a shipped common rule file this playbook does not have yet"}, out["refresh"])
        self.json("install", "--assets", self.assets, "--common")
        self.assertEqual(self.check()["refresh"], [])

    def test_edited_contract_is_kept_and_reported_as_merge(self):
        text = self.read(".daily-dev/playbook/PLAYBOOK.md").replace("1. Read the files", "1. TEAM EDIT. Read the files", 1)
        self.write(".daily-dev/playbook/PLAYBOOK.md", text)
        self.assertEqual(self.check()["refresh"], [])
        self.ship_change("PLAYBOOK.md", "1. Read the files", "1. Now read the files")
        self.assertEqual([(r["kind"], r["action"]) for r in self.check()["refresh"]], [("contract", "merge")])
        out = self.json("install", "--assets", self.assets, "--common", "--refresh")
        self.assertIn({"file": "PLAYBOOK.md", "result": "contract edited"}, out["installed"])
        self.assertIn("TEAM EDIT", self.read(".daily-dev/playbook/PLAYBOOK.md"))

    def test_pack_refresh_keeps_the_recorded_answer_and_mode(self):
        self.json("install", "--assets", self.assets, "--pack", "property-based-testing", "--enabled", "yes", "--mode", "partial")
        self.ship_change("packs/property-based-testing/property-based-testing.opt-in.md", "**Question:**", "Shipped note.\n\n**Question:**")
        self.assertEqual([r["action"] for r in self.check()["refresh"]], ["refresh"])
        out = self.json("install", "--assets", self.assets, "--pack", "property-based-testing", "--refresh")
        self.assertEqual((out["section"]["enabled"], out["section"]["mode"]), ("yes", "partial"))
        self.assertIn("Shipped note.", self.read(".daily-dev/playbook/property-based-testing/property-based-testing.opt-in.md"))
        self.assertEqual(self.check()["refresh"], [])

    def test_enabled_pack_with_modes_needs_a_mode(self):
        r = self.run_cli("install", "--assets", self.assets, "--pack", "property-based-testing", "--enabled", "yes", ok=False)
        self.assertEqual(r.returncode, 2)
        self.assertIn("pass --mode", r.stderr)
        self.json("install", "--assets", self.assets, "--pack", "property-based-testing", "--enabled", "undecided")

    def test_install_without_refresh_never_overwrites(self):
        self.ship_change("common/terminology.md", "# Terminology", "# Terminology\n\nShipped addition.")
        out = {i["file"]: i["result"] for i in self.json("install", "--assets", self.assets, "--common")["installed"]}
        self.assertEqual(out["common/terminology.md"], "exists")
        self.assertNotIn("Shipped addition.", self.read(".daily-dev/playbook/common/terminology.md"))

    def test_contract_refresh(self):
        self.ship_change("PLAYBOOK.md", "1. Read the files", "1. Now read the files")
        self.assertEqual([r["kind"] for r in self.check()["refresh"]], ["contract"])
        self.json("install", "--assets", self.assets, "--common", "--refresh")
        self.assertIn("1. Now read the files", self.read(".daily-dev/playbook/PLAYBOOK.md"))
        self.assertEqual(self.check()["refresh"], [])


class Globs(unittest.TestCase):
    def test_glob_semantics(self):
        sys.path.insert(0, os.path.join(SKILL, "scripts"))
        try:
            import playbook
        finally:
            sys.path.pop(0)
        m = playbook.glob_matches
        self.assertTrue(m("src/**", "src/a/b.py"))
        self.assertTrue(m("src/**/*.py", "src/b.py"))
        self.assertTrue(m("**/*.py", "a/b/c.py"))
        self.assertFalse(m("src/*.py", "src/a/b.py"))
        self.assertTrue(m("src/api", "src/api/handler.py"))
        self.assertTrue(m("./src/*.py", "src/b.py"))
        self.assertTrue(m("src/[!x]*.py", "src/b.py"))
        self.assertFalse(m("src/[!b]*.py", "src/b.py"))
        del sys.modules["playbook"]


def main():
    global SKILL
    if not EDITIONS:
        print("no dd-playbook skill found", file=sys.stderr)
        return 1
    ok = True
    try:
        for ed in EDITIONS:
            SKILL = os.path.join(ROOT, ed, "skills", "dd-playbook")
            print(f"== {ed}")
            suite = unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__])
            ok = unittest.TextTestRunner(verbosity=1).run(suite).wasSuccessful() and ok
    finally:
        shutil.rmtree(WORK, ignore_errors=True)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
