#!/usr/bin/env python3
"""Offline tests for dd-retro's scripts/retro.py, run against both editions' copies.

Usage: scripts/test-dd-retro.py   (from anywhere; needs python3 and git, never the network)
Exits non-zero when any test fails.

Every run points CLAUDE_CONFIG_DIR and CODEX_HOME at fake session stores in a temporary folder and
sets the harness session-id variables only in the environment of the command it runs, so no login,
real harness home, or live session is used.
"""

import importlib.util
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import time
import unittest

sys.dont_write_bytecode = True  # loading a copy must leave no __pycache__ in the skill folder
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
COPIES = [os.path.join(ROOT, ed, "skills", "dd-retro", "scripts", "retro.py") for ed in ("claude", "codex")]
WORK = tempfile.mkdtemp(prefix="daily-dev-retro.", dir=os.environ.get("TMPDIR") or "/tmp")
ID_VARS = ("CLAUDE_CODE_SESSION_ID", "CODEX_THREAD_ID", "CODEX_SESSION_ID")
RECORD = json.dumps({"target": "AGENTS.md", "kind": "k", "state": "rejected", "sessions": ["a"], "reason": "r"})
SCRIPT = None


def load(path):
    spec = importlib.util.spec_from_file_location("retro_under_test", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class Base(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(dir=WORK)
        self.claude_home = os.path.join(self.dir, "claude-home")
        self.codex_home = os.path.join(self.dir, "codex-home")
        os.makedirs(os.path.join(self.claude_home, "projects", "p"))
        os.makedirs(os.path.join(self.codex_home, "sessions", "2026", "12", "20"))

    def run_cli(self, *args, env=None, stdin=None, cwd=None):
        e = {k: v for k, v in os.environ.items() if k not in ID_VARS}
        e.update({"CLAUDE_CONFIG_DIR": self.claude_home, "CODEX_HOME": self.codex_home, "GIT_CONFIG_GLOBAL": os.devnull})
        e.update(env or {})
        return subprocess.run([sys.executable, SCRIPT, *args], input=stdin, capture_output=True, text=True, env=e, cwd=cwd)


class Ledger(Base):
    def setUp(self):
        super().setUp()
        self.ledger = os.path.join(self.dir, "wt", ".daily-dev", "retro-ledger.jsonl")
        self.old_umask = os.umask(0o022)

    def tearDown(self):
        os.umask(self.old_umask)

    def add(self, path=None):
        return self.run_cli("ledger-add", "--file", path or self.ledger, stdin=RECORD)

    def lines(self):
        with open(self.ledger) as f:
            return f.read().splitlines()

    def test_created_owner_only(self):
        proc = self.add()
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(stat.S_IMODE(os.stat(self.ledger).st_mode), 0o600)
        self.assertEqual(stat.S_IMODE(os.stat(os.path.dirname(self.ledger)).st_mode), 0o700)

    def test_existing_file_is_tightened_and_appended(self):
        self.add()
        os.chmod(self.ledger, 0o644)
        proc = self.add()
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(len(self.lines()), 2)
        self.assertEqual(stat.S_IMODE(os.stat(self.ledger).st_mode), 0o600)
        proc = self.run_cli("ledger-read", "--file", self.ledger)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(len(json.loads(proc.stdout)["decisions"]), 2)

    def test_symlink_refused(self):
        self.add()
        target = os.path.join(self.dir, "elsewhere.jsonl")
        open(target, "w").close()
        link = os.path.join(os.path.dirname(self.ledger), "linked.jsonl")
        os.symlink(target, link)
        proc = self.add(link)
        self.assertEqual(proc.returncode, 1)
        self.assertIn("symlink", proc.stderr)
        self.assertEqual(os.path.getsize(target), 0)

    def test_dangling_symlink_refused(self):
        self.add()
        missing = os.path.join(self.dir, "nowhere.jsonl")
        link = os.path.join(os.path.dirname(self.ledger), "dangling.jsonl")
        os.symlink(missing, link)
        self.assertEqual(self.add(link).returncode, 1)
        self.assertFalse(os.path.exists(missing))

    def test_non_regular_file_refused(self):
        self.add()
        folder = os.path.join(os.path.dirname(self.ledger), "folder.jsonl")
        os.mkdir(folder)
        self.assertEqual(self.add(folder).returncode, 1)
        fifo = os.path.join(os.path.dirname(self.ledger), "fifo.jsonl")
        os.mkfifo(fifo)
        proc = subprocess.run([sys.executable, SCRIPT, "ledger-add", "--file", fifo], input=RECORD,
                              capture_output=True, text=True, timeout=10)
        self.assertEqual(proc.returncode, 1)
        self.assertIn("not a regular file", proc.stderr)

    def test_other_owner_refused(self):
        self.add()
        module = load(SCRIPT)
        real = os.getuid
        os.getuid = lambda: real() + 1
        try:
            with self.assertRaisesRegex(ValueError, "another user"):
                module.append_record(self.ledger, {"x": 1})
        finally:
            os.getuid = real
        self.assertEqual(len(self.lines()), 1)

    @unittest.skipIf(hasattr(os, "geteuid") and os.geteuid() == 0, "root can write a read-only folder")
    def test_unwritable_reported(self):
        locked = os.path.join(self.dir, "locked")
        os.mkdir(locked, 0o500)
        try:
            proc = self.add(os.path.join(locked, ".daily-dev", "retro-ledger.jsonl"))
        finally:
            os.chmod(locked, 0o700)
        self.assertEqual(proc.returncode, 1)
        self.assertIn("not writable from here", proc.stderr)

    @unittest.skipIf(hasattr(os, "geteuid") and os.geteuid() == 0, "root can read an unreadable file")
    def test_read_error_is_not_called_unwritable(self):
        self.add()
        os.chmod(self.ledger, 0)
        try:
            proc = self.run_cli("ledger-read", "--file", self.ledger)
        finally:
            os.chmod(self.ledger, 0o600)
        self.assertEqual(proc.returncode, 1)
        self.assertTrue(proc.stderr.startswith("retro: "), proc.stderr)
        self.assertNotIn("not writable from here", proc.stderr)


class CurrentSession(Base):
    def setUp(self):
        super().setUp()
        self.repo = os.path.join(self.dir, "repo")
        subprocess.run(["git", "init", "-q", self.repo], check=True, env={**os.environ, "GIT_CONFIG_GLOBAL": os.devnull})
        os.mkdir(os.path.join(self.repo, "sub"))

    def claude_session(self, sid, cwd, age):
        path = os.path.join(self.claude_home, "projects", "p", f"{sid}.jsonl")
        with open(path, "w") as f:
            f.write(json.dumps({"type": "user", "cwd": cwd, "timestamp": "2026-12-20T10:00:00Z", "entrypoint": "cli",
                                "message": {"content": "hi"}}) + "\n")
        when = time.time() - age
        os.utime(path, (when, when))

    def rollout(self, rid, parent=None):
        source = {"subagent": {"thread_spawn": {"parent_thread_id": parent}}} if parent else "cli"
        meta = {"id": rid, "cwd": self.repo, "timestamp": "2026-12-20T10:00:00Z", "source": source}
        path = os.path.join(self.codex_home, "sessions", "2026", "12", "20", f"rollout-2026-12-20T10-00-00-{rid}.jsonl")
        with open(path, "w") as f:
            f.write(json.dumps({"type": "session_meta", "timestamp": "2026-12-20T10:00:00Z", "payload": meta}) + "\n")

    def sessions(self, harness="claude", env=None, self_flag=True, cwd=None):
        args = ["sessions", "--harness", harness, "--root", self.repo] + (["--self"] if self_flag else [])
        proc = self.run_cli(*args, env=env, cwd=cwd)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        return json.loads(proc.stdout)

    def marked(self, out):
        return [s["id"] for s in out["sessions"] if s["current"]]

    def three_claude_sessions(self):
        self.claude_session("aaa", self.repo, 10)
        self.claude_session("bbb", os.path.join(self.repo, "sub"), 10)
        self.claude_session("old", self.repo, 3600)

    def test_session_id_wins_over_directory(self):
        self.three_claude_sessions()
        out = self.sessions(env={"CLAUDE_CODE_SESSION_ID": "bbb"})
        self.assertEqual((out["current"], out["current_by"]), ("bbb", "session id"))
        self.assertEqual(self.marked(out), ["bbb"])

    def test_directory_fallback_with_one_live_session(self):
        self.three_claude_sessions()
        out = self.sessions()
        self.assertEqual((out["current"], out["current_by"]), ("aaa", "working directory"))

    def test_directory_fallback_uses_root_not_cwd(self):
        self.three_claude_sessions()
        out = self.sessions(cwd=os.path.join(self.repo, "sub"))
        self.assertEqual((out["current"], out["current_by"]), ("aaa", "working directory"))

    def test_two_live_sessions_in_one_directory_give_none(self):
        self.three_claude_sessions()
        self.claude_session("ccc", self.repo, 5)
        out = self.sessions()
        self.assertIsNone(out["current"])
        self.assertEqual(self.marked(out), [])

    def test_unknown_id_gives_none_without_fallback(self):
        self.three_claude_sessions()
        self.assertIsNone(self.sessions(env={"CLAUDE_CODE_SESSION_ID": "zzz"})["current"])

    def test_without_self_nothing_is_current(self):
        self.three_claude_sessions()
        out = self.sessions(env={"CLAUDE_CODE_SESSION_ID": "bbb"}, self_flag=False)
        self.assertIsNone(out["current"])
        self.assertEqual(self.marked(out), [])

    def test_other_harness_variable_is_ignored(self):
        self.three_claude_sessions()
        # Only Claude Code's own variable names a Claude session; Codex's falls through to the directory rule.
        self.assertEqual(self.sessions(env={"CODEX_THREAD_ID": "bbb"})["current_by"], "working directory")

    def test_codex_spawned_thread_maps_to_root(self):
        self.rollout("root1")
        self.rollout("child1", "root1")
        self.rollout("grand1", "child1")
        out = self.sessions("codex", env={"CODEX_THREAD_ID": "grand1"})
        self.assertEqual(out["current"], "root1")
        self.assertEqual([s["id"] for s in out["sessions"]], ["root1"])

    def test_session_without_id_is_never_current(self):
        path = os.path.join(self.codex_home, "sessions", "2026", "12", "20", "rollout-2026-12-20T10-00-00-noid.jsonl")
        with open(path, "w") as f:
            f.write(json.dumps({"type": "session_meta", "timestamp": "2026-12-20T10:00:00Z",
                                "payload": {"cwd": self.repo, "timestamp": "2026-12-20T10:00:00Z", "source": "cli"}}) + "\n")
        self.rollout("r1")
        self.rollout("r2")
        out = self.sessions("codex")
        self.assertIsNone(out["current"])
        self.assertEqual(len(out["sessions"]), 3)
        self.assertEqual(self.marked(out), [])

    def test_codex_plain_and_compressed_pair_lists_one_session(self):
        # Codex publishes one form before removing the other, so both can sit side by side.
        self.rollout("pair1")
        plain = os.path.join(self.codex_home, "sessions", "2026", "12", "20", "rollout-2026-12-20T10-00-00-pair1.jsonl")
        shutil.copy(plain, plain + ".zst")  # never decoded: the plain sibling is read instead
        copy = os.path.join(self.codex_home, "sessions", "2026", "12", "19")
        os.makedirs(copy)
        shutil.copy(plain, copy)
        out = self.sessions("codex")
        self.assertEqual([s["id"] for s in out["sessions"]], ["pair1"])
        self.assertTrue(out["sessions"][0]["file"].endswith(".jsonl"))
        self.assertEqual((out["compressed_skipped"], out["unreadable"]), (0, 0))

    def resumed_claude_session(self, folder, sid):
        # A resumed session opens with history recorded in another directory, then runs in the repo.
        path = os.path.join(self.claude_home, "projects", folder, f"{sid}.jsonl")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as f:
            for cwd in (os.path.join(self.dir, "elsewhere"), self.repo):
                f.write(json.dumps({"type": "user", "cwd": cwd, "timestamp": "2026-12-20T10:00:00Z",
                                    "entrypoint": "cli", "message": {"content": "hi"}}) + "\n")

    def test_claude_resumed_session_in_repo_folder_is_listed(self):
        folder = "".join(c if c.isalnum() else "-" for c in os.path.realpath(self.repo))
        self.resumed_claude_session(folder, "resumed")
        self.resumed_claude_session("other", "elsewhere")
        out = self.sessions(self_flag=False)
        self.assertEqual([s["id"] for s in out["sessions"]], ["resumed"])
        self.assertEqual(out["sessions"][0]["cwd"], self.repo)

    def test_codex_duplicate_keeps_longest_copy(self):
        # Which copy the store lists first depends on the filesystem, so try the longer copy in each place.
        for rid, longer_day in (("dup1", "19"), ("dup2", "20")):
            with self.subTest(longer_in=longer_day):
                self.rollout(rid)
                name = f"rollout-2026-12-20T10-00-00-{rid}.jsonl"
                plain = os.path.join(self.codex_home, "sessions", "2026", "12", "20", name)
                other = os.path.join(self.codex_home, "sessions", "2026", "12", "19", name)
                os.makedirs(os.path.dirname(other), exist_ok=True)
                shutil.copy(plain, other)
                longer = os.path.join(self.codex_home, "sessions", "2026", "12", longer_day, name)
                with open(longer, "a") as f:
                    f.write(json.dumps({"type": "event_msg", "timestamp": "2026-12-20T11:00:00Z", "payload": {}}) + "\n")
                out = self.sessions("codex", self_flag=False)
                self.assertIn((rid, longer, "2026-12-20T11:00:00Z"),
                              [(s["id"], s["file"], s["end"]) for s in out["sessions"]])
                self.assertEqual([s["id"] for s in out["sessions"]].count(rid), 1)

    def test_codex_spawned_duplicate_extracts_largest_copy(self):
        # Which copy the store lists first depends on the filesystem, so try the longer copy in each place.
        for root, child, longer_day in (("par1", "kid1", "19"), ("par2", "kid2", "20")):
            with self.subTest(longer_in=longer_day):
                self.rollout(root)
                self.rollout(child, parent=root)
                name = f"rollout-2026-12-20T10-00-00-{child}.jsonl"
                other = os.path.join(self.codex_home, "sessions", "2026", "12", "19", name)
                os.makedirs(os.path.dirname(other), exist_ok=True)
                shutil.copy(os.path.join(self.codex_home, "sessions", "2026", "12", "20", name), other)
                with open(os.path.join(self.codex_home, "sessions", "2026", "12", longer_day, name), "a") as f:
                    f.write(json.dumps({"type": "response_item", "timestamp": "2026-12-20T11:00:00Z",
                                        "payload": {"type": "message", "role": "user",
                                                    "content": [{"type": "input_text", "text": "later brief"}]}}) + "\n")
                out = os.path.join(self.dir, f"out-{root}")
                session = os.path.join(self.codex_home, "sessions", "2026", "12", "20",
                                       f"rollout-2026-12-20T10-00-00-{root}.jsonl")
                proc = self.run_cli("extract", "--harness", "codex", "--out", out, session)
                self.assertEqual(proc.returncode, 0, proc.stderr)
                with open(os.path.join(out, f"{root}.skeleton.txt")) as f:
                    text = f.read()
                self.assertEqual(text.count(f"--- subagent {child} ---"), 1)
                self.assertIn("BRIEF: later brief", text)

    def test_file_removed_while_reading_is_unreadable(self):
        retro = load(SCRIPT)
        with self.assertRaises(retro.Unreadable):
            list(retro.read_jsonl(os.path.join(self.dir, "gone.jsonl")))
        with self.assertRaises(retro.Unreadable):
            retro.session_entry(retro.Path(self.dir, "gone.jsonl"), "x", None, None, None, None, "interactive")

    def test_codex_session_id(self):
        self.rollout("root1")
        out = self.sessions("codex", env={"CODEX_THREAD_ID": "root1", "CLAUDE_CODE_SESSION_ID": "root1"})
        self.assertEqual((out["current"], out["current_by"]), ("root1", "session id"))


def main():
    global SCRIPT
    failed = False
    try:
        for copy in COPIES:
            SCRIPT = copy
            print(f"== {os.path.relpath(copy, ROOT)}", flush=True)
            suite = unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__])
            result = unittest.TextTestRunner(verbosity=1, warnings="ignore").run(suite)
            failed |= not result.wasSuccessful()
    finally:
        shutil.rmtree(WORK, ignore_errors=True)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
