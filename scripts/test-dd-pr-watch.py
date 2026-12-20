#!/usr/bin/env python3
"""Offline tests for dd-watch-pr's scripts/pr_watch.py, run against both editions' copies.

Usage: scripts/test-dd-pr-watch.py   (from anywhere; needs python3 and ps, never the network)
Exits non-zero when any test fails.

A fake gh, written to a temporary folder at start and put first on PATH, answers each call
from JSON files that each test writes; no real gh or GitHub account is used.
"""

import importlib.util
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from datetime import datetime, timedelta, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
COPIES = [os.path.join(ROOT, ed, "skills", "dd-watch-pr", "scripts", "pr_watch.py") for ed in ("claude", "codex")]

FAKE_GH = r'''"""Fake gh for pr_watch.py tests. FAKE_GH_DIR holds pr.json, graphql.json, runs.json, jobs.json,
annotations.json, files.json, parents.json, dependents.json, and rate_limit.json. A fail.txt there
makes the next call other than rate_limit print its content to stderr and exit 1, once."""
import json, os, sys
d = os.environ["FAKE_GH_DIR"]
args = sys.argv[1:]
with open(os.path.join(d, "calls.log"), "a") as log:
    log.write(" ".join(args) + "\n")
fail = os.path.join(d, "fail.txt")
if os.path.exists(fail) and not (len(args) > 1 and args[-1] == "rate_limit"):
    sys.stderr.write(open(fail).read()); os.unlink(fail); sys.exit(1)
def out(name, default="[]"):
    p = os.path.join(d, name)
    sys.stdout.write(open(p).read() if os.path.exists(p) else default); sys.exit(0)
if args[:2] == ["pr", "view"]: out("pr.json")
if args[:2] == ["pr", "list"]:
    if "--head" in args: out("parents.json")
    branch = args[args.index("--base") + 1]
    out(f"base-{branch}.json" if os.path.exists(os.path.join(d, f"base-{branch}.json")) else "dependents.json")
if args[:2] == ["api", "graphql"]: out("graphql.json")
path = args[-1]
if path == "rate_limit": out("rate_limit.json", "{}")
if "actions/runs?head_sha" in path: out("runs.json", "[]")
if "/jobs" in path: out("jobs.json", "[]")
if "/annotations" in path: out("annotations.json", "[]")
if "/files" in path: out("files.json", "[]")
sys.stderr.write("unexpected " + " ".join(args)); sys.exit(1)
'''

WORK = tempfile.mkdtemp(prefix="daily-dev-pr-watch.", dir=os.environ.get("TMPDIR") or "/tmp")
os.makedirs(os.path.join(WORK, "bin"))
with open(os.path.join(WORK, "bin", "gh"), "w") as f:
    f.write("#!" + sys.executable + "\n" + FAKE_GH)
os.chmod(os.path.join(WORK, "bin", "gh"), 0o755)
# pr_watch copies the environment at import, so the fake gh must be on PATH first.
os.environ["PATH"] = os.path.join(WORK, "bin") + os.pathsep + os.environ["PATH"]
os.environ["FAKE_GH_DIR"] = WORK
SCRIPT = None
pw = None


def load(path):
    spec = importlib.util.spec_from_file_location("pr_watch", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def iso(dt): return dt.strftime("%Y-%m-%dT%H:%M:%SZ")
NOW = datetime.now(timezone.utc)
OLD = iso(NOW - timedelta(hours=2))
HEAD = "a" * 40

def pr_json(comments=None, checks=None, cross=False):
    return {"number": 7, "url": "https://github.com/o/r/pull/7", "state": "OPEN", "isDraft": False,
            "headRefOid": HEAD, "headRefName": "feature", "baseRefName": "base-branch", "mergeable": "MERGEABLE",
            "mergeStateStatus": "CLEAN", "reviewDecision": None, "statusCheckRollup": checks or [],
            "reviews": [], "comments": comments or [],
            "headRepository": {"name": "r"}, "headRepositoryOwner": {"login": "o"}, "maintainerCanModify": False}

def graphql(threads=None, cross=False, default="main"):
    return {"data": {"viewer": {"login": "me"}, "repository": {"defaultBranchRef": {"name": default}, "pullRequest": {
        "author": {"login": "me"}, "authorAssociation": "OWNER", "isCrossRepository": cross,
        "reactions": {"nodes": []},
        "commits": {"nodes": [{"commit": {"oid": HEAD, "committedDate": OLD, "checkSuites": {"nodes": []}}}]},
        "reviewThreads": {"pageInfo": {"hasNextPage": False, "endCursor": None}, "nodes": threads or []}}}}}

def failing_check(job="11"):
    return {"__typename": "CheckRun", "name": "build", "workflowName": "ci", "status": "COMPLETED",
            "conclusion": "FAILURE", "detailsUrl": f"https://github.com/o/r/actions/runs/99/job/{job}",
            "startedAt": OLD, "completedAt": OLD}


class Base(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="prw-", dir=WORK)
        os.environ["FAKE_GH_DIR"] = self.dir
        pw.GH_ENV["FAKE_GH_DIR"] = self.dir
        os.environ.pop("GH_HOST", None)
        self.write("pr.json", pr_json()); self.write("graphql.json", graphql())

    def write(self, name, value):
        with open(os.path.join(self.dir, name), "w") as f:
            f.write(value if isinstance(value, str) else json.dumps(value))

    def args(self, **kw):
        base = dict(repo="o/r", pr=7, since=None, state_dir=os.path.join(self.dir, "state"), generation=None,
                    fingerprint="x-y", interval=1, max_wait=5, deadline=None, wake_when_quiet=None)
        base.update(kw); return type("A", (), base)()


class Snapshot(Base):
    def test_basic_fields(self):
        snap = pw.snapshot("o/r", 7, None)
        self.assertEqual(snap["headRepo"], "o/r")
        self.assertEqual(snap["parentPrs"], []); self.assertEqual(snap["dependentPrs"], [])
        self.assertEqual(snap["jobsNotStarted"], [])
        self.assertRegex(snap["fingerprint"], r"^[0-9a-f]{16}-[0-9a-f]{16}$")

    def test_comment_changes_only_feedback_half(self):
        a = pw.snapshot("o/r", 7, None)["fingerprint"]
        self.write("pr.json", pr_json(comments=[{"author": {"login": "bot[bot]"}, "body": "hi", "createdAt": iso(NOW)}]))
        snap = pw.snapshot("o/r", 7, None)
        self.assertTrue(pw.only_feedback_changed(a, snap["fingerprint"]))
        self.assertEqual(snap["lastFeedbackAt"], iso(NOW))

    def test_thread_change_is_not_feedback_only(self):
        a = pw.snapshot("o/r", 7, None)["fingerprint"]
        self.write("graphql.json", graphql(threads=[{"id": "T", "isResolved": False, "isOutdated": False, "path": "x",
            "comments": {"nodes": [{"author": {"__typename": "User", "login": "rev"}, "body": "fix", "createdAt": iso(NOW),
                                    "lastEditedAt": None, "url": "u"}]}}]))
        self.assertFalse(pw.only_feedback_changed(a, pw.snapshot("o/r", 7, None)["fingerprint"]))

    def test_missing_or_bad_comment_time(self):
        self.write("pr.json", pr_json(comments=[{"author": {"login": "x"}, "body": "hi", "createdAt": "garbage"}]))
        snap = pw.snapshot("o/r", 7, OLD)
        self.assertIsNone(snap["lastFeedbackAt"])
        self.assertEqual(len(snap["newFeedback"]), 1)  # an unknown time counts as new
        self.assertEqual(pw.settle_left(snap, time.time()), 0)

    def test_stack_parents_filter_forks_and_dependents(self):
        self.write("parents.json", [{"number": 5, "url": "u5", "headRefName": "base-branch", "baseRefName": "main", "isCrossRepository": False},
                                    {"number": 6, "url": "u6", "headRefName": "base-branch", "baseRefName": "main", "isCrossRepository": True}])
        self.write("dependents.json", [{"number": 8, "url": "u8", "headRefName": "next", "baseRefName": "feature", "isCrossRepository": False}])
        snap = pw.snapshot("o/r", 7, None)
        self.assertEqual([p["number"] for p in snap["parentPrs"]], [5])
        self.assertEqual([p["number"] for p in snap["dependentPrs"]], [8])

    def test_long_lived_branches_make_no_stack(self):
        parent = [{"number": 5, "url": "u5", "headRefName": "base-branch", "baseRefName": "main", "isCrossRepository": False}]
        many = [{"number": n, "url": f"u{n}", "headRefName": f"f{n}", "baseRefName": "x", "isCrossRepository": False} for n in range(10, 15)]
        self.write("parents.json", parent)
        # The base is the default branch: no parent.
        self.write("graphql.json", graphql(default="base-branch"))
        self.assertEqual(pw.snapshot("o/r", 7, None)["parentPrs"], [])
        # The head is the default branch: no dependents.
        self.write("graphql.json", graphql(default="feature"))
        self.write("dependents.json", many[:1])
        self.assertEqual(pw.snapshot("o/r", 7, None)["dependentPrs"], [])
        # git-flow: the base is the base of more than a few open PRs, so its open PR is no parent.
        self.write("graphql.json", graphql())
        self.write("base-base-branch.json", many)
        self.assertEqual(pw.snapshot("o/r", 7, None)["parentPrs"], [])
        self.write("base-base-branch.json", many[:2])
        self.assertEqual([p["number"] for p in pw.snapshot("o/r", 7, None)["parentPrs"]], [5])
        # This PR's head is the base of more than a few open PRs: a long-lived branch, no dependents.
        self.write("dependents.json", many)
        self.assertEqual(pw.snapshot("o/r", 7, None)["dependentPrs"], [])

    def test_fork_pr_has_no_dependents_query(self):
        self.write("graphql.json", graphql(cross=True))
        self.write("dependents.json", [{"number": 8, "url": "u8", "headRefName": "x", "baseRefName": "feature", "isCrossRepository": False}])
        self.assertEqual(pw.snapshot("o/r", 7, None)["dependentPrs"], [])


class NotStarted(Base):
    def setup_job(self, runner_id=0, steps=(), message="The job was not started because recent account payments have failed"):
        self.write("pr.json", pr_json(checks=[failing_check()]))
        self.write("jobs.json", [{"jobs": [{"id": 11, "html_url": "https://github.com/o/r/actions/runs/99/job/11",
            "check_run_url": "https://api.github.com/repos/o/r/check-runs/11", "runner_id": runner_id, "steps": list(steps)}]}])
        self.write("annotations.json", [[{"message": message}]])

    def test_all_three_signs(self):
        self.setup_job()
        snap = pw.snapshot("o/r", 7, None)
        self.assertEqual([j["jobId"] for j in snap["jobsNotStarted"]], [11])

    def test_any_sign_missing(self):
        for kw in ({"runner_id": None}, {"runner_id": 5}, {"steps": [{"name": "s"}]}, {"message": "Process completed with exit code 1."}):
            self.setup_job(**kw)
            self.assertEqual(pw.snapshot("o/r", 7, None)["jobsNotStarted"], [], kw)

    def test_unreadable_is_null(self):
        self.setup_job(); self.write("jobs.json", "not json")
        self.assertIsNone(pw.snapshot("o/r", 7, None)["jobsNotStarted"])


class Wait(Base):
    def test_comment_burst_settles(self):
        base = pw.snapshot("o/r", 7, None)["fingerprint"]
        self.write("pr.json", pr_json(comments=[{"author": {"login": "bot"}, "body": "hi", "createdAt": iso(datetime.now(timezone.utc))}]))
        orig = pw.COMMENT_SETTLE_SECONDS
        pw.COMMENT_SETTLE_SECONDS = 3
        try:
            t = time.time()
            snap = pw.wait(self.args(fingerprint=base, max_wait=30))
        finally:
            pw.COMMENT_SETTLE_SECONDS = orig
        self.assertEqual(snap["wake"], "changed")
        self.assertGreaterEqual(time.time() - t, 0.5)

    def test_comment_burst_times_out_while_settling(self):
        base = pw.snapshot("o/r", 7, None)["fingerprint"]
        self.write("pr.json", pr_json(comments=[{"author": {"login": "bot"}, "body": "hi", "createdAt": iso(datetime.now(timezone.utc))}]))
        snap = pw.wait(self.args(fingerprint=base, max_wait=2))
        self.assertEqual(snap["wake"], "timeout")

    def test_legacy_fingerprint_wakes_at_once(self):
        snap = pw.wait(self.args(fingerprint="0123456789abcdef", max_wait=30))
        self.assertEqual(snap["wake"], "changed")

    def test_old_comment_wakes_at_once(self):
        base = pw.snapshot("o/r", 7, None)["fingerprint"]
        self.write("pr.json", pr_json(comments=[{"author": {"login": "bot"}, "body": "hi", "createdAt": OLD}]))
        self.assertEqual(pw.wait(self.args(fingerprint=base, max_wait=30))["wake"], "changed")

    def test_rate_limit_is_waited_out(self):
        base = pw.snapshot("o/r", 7, None)["fingerprint"]
        delays = []
        orig = pw.rate_limit_delay
        pw.rate_limit_delay = lambda host, attempt: delays.append(attempt) or 0.1
        try:
            # More rate-limit errors in a row than the two retries ordinary errors get.
            seq = iter(["gh: API rate limit exceeded (HTTP 403)"] * 4)
            real = pw.snapshot
            def flaky(*a):
                msg = next(seq, None)
                if msg: raise pw.GhError(msg, rate_limited=True)
                return real(*a)
            pw.snapshot = flaky
            snap = pw.wait(self.args(fingerprint=base, max_wait=2))
        finally:
            pw.rate_limit_delay = orig; pw.snapshot = real
        self.assertEqual(delays, [1, 2, 3, 4]); self.assertEqual(snap["wake"], "timeout")

    def test_gh_stderr_marks_rate_limit(self):
        self.write("fail.txt", "GraphQL: API rate limit exceeded for user ID 1.")
        with self.assertRaises(pw.GhError) as cm:
            pw.gh(["pr", "view", "7"])
        self.assertTrue(cm.exception.rate_limited)
        self.write("fail.txt", "HTTP 404: Not Found")
        with self.assertRaises(pw.GhError) as cm:
            pw.gh(["pr", "view", "7"])
        self.assertFalse(cm.exception.rate_limited)

    def test_rate_limit_delay_uses_reset(self):
        reset = int(time.time()) + 100
        self.write("rate_limit.json", {"resources": {"core": {"remaining": 0, "reset": reset}, "graphql": {"remaining": 10, "reset": reset + 999}}})
        self.assertTrue(95 <= pw.rate_limit_delay("github.com", 1) <= 106)
        self.write("rate_limit.json", {"resources": {"core": {"remaining": 5, "reset": reset}}})
        self.assertEqual(pw.rate_limit_delay("github.com", 1), 60)
        self.assertEqual(pw.rate_limit_delay("github.com", 3), 240)

    def test_adaptive_interval(self):
        a = self.args(interval=None)
        self.assertEqual(pw.poll_interval(a, {"checksTerminal": False, "quietSeconds": 5000}), pw.ACTIVE_INTERVAL)
        self.assertEqual(pw.poll_interval(a, {"checksTerminal": True, "quietSeconds": 100}), pw.ACTIVE_INTERVAL)
        self.assertEqual(pw.poll_interval(a, {"checksTerminal": True, "quietSeconds": 5000}), pw.QUIET_INTERVAL)
        self.assertEqual(pw.poll_interval(self.args(interval=60), {"checksTerminal": True, "quietSeconds": 5000}), 60)


class Ownership(Base):
    def run_cli(self, *argv, background=False):
        cmd = [sys.executable, SCRIPT, *argv, "--repo", "o/r", "--pr", "7", "--state-dir", os.path.join(self.dir, "state")]
        if background:
            return subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        proc = subprocess.run(cmd, capture_output=True, text=True)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        return json.loads(proc.stdout)

    def test_key(self):
        self.assertEqual(pw.watch_path("o/R", 7), "github.com/o/r/7")
        self.assertEqual(pw.watch_path("GHE.example.com/o/r", 7), "ghe.example.com/o/r/7")
        # Names that differ only in where a dash falls must not share a file.
        self.assertNotEqual(pw.watch_path("a-b/c", 7), pw.watch_path("a/b-c", 7))
        with self.assertRaises(ValueError):
            pw.watch_path("../x", 7)
        os.environ["GH_HOST"] = "ghe.example.com"
        self.assertEqual(pw.watch_path("o/r", 7), "ghe.example.com/o/r/7")

    def test_identity(self):
        self.assertIsNotNone(pw.process_identity(os.getpid()))
        self.assertIsNone(pw.process_identity(2 ** 22 + 12345))

    def test_failed_first_snapshot_keeps_owner(self):
        first = self.run_cli("claim")
        self.write("fail.txt", "HTTP 502")
        proc = subprocess.run([sys.executable, SCRIPT, "claim", "--repo", "o/r", "--pr", "7", "--state-dir", os.path.join(self.dir, "state")],
                              capture_output=True, text=True)
        self.assertEqual(proc.returncode, 1)
        self.assertTrue(self.run_cli("owner", "--generation", first["generation"])["owned"])

    def test_takeover_stops_waiter_and_old_watch_is_superseded(self):
        first = self.run_cli("claim")
        self.assertFalse(first["tookOver"])
        waiter = self.run_cli("wait", "--fingerprint", first["fingerprint"], "--generation", first["generation"],
                              "--interval", "1", "--max-wait", "60", background=True)
        path = os.path.join(self.dir, "state", "github.com", "o", "r", "7.owner.json")
        for _ in range(50):
            if json.load(open(path)).get("waiterPid") == waiter.pid: break
            time.sleep(0.1)
        second = self.run_cli("claim")
        self.assertTrue(second["tookOver"])
        out, err = waiter.communicate(timeout=10)
        self.assertEqual(waiter.returncode, 0, err)
        self.assertEqual(json.loads(out)["wake"], "superseded")
        self.assertFalse(self.run_cli("owner", "--generation", first["generation"])["owned"])
        self.assertTrue(self.run_cli("owner", "--generation", second["generation"])["owned"])
        # A stale generation wakes as superseded at once, without polling.
        self.assertEqual(self.run_cli("wait", "--fingerprint", "x-y", "--generation", first["generation"])["wake"], "superseded")
        self.assertFalse(self.run_cli("release", "--generation", first["generation"])["released"])
        self.assertTrue(self.run_cli("release", "--generation", second["generation"])["released"])
        self.assertFalse(os.path.exists(path))

    def test_pid_reuse_guard(self):
        if not pw.PIDFD:
            self.skipTest("no pidfd support here")
        sleeper = subprocess.Popen(["sleep", "30"])
        try:
            first = self.run_cli("claim")
            path = os.path.join(self.dir, "state", "github.com", "o", "r", "7.owner.json")
            rec = json.load(open(path)); rec.update(waiterPid=sleeper.pid, waiterIdentity="proc:1")  # wrong identity
            json.dump(rec, open(path, "w"))
            self.run_cli("claim")
            time.sleep(0.3)
            self.assertIsNone(sleeper.poll(), "a PID with another identity must not be signalled")
            rec = json.load(open(path)); rec.update(waiterPid=sleeper.pid, waiterIdentity=pw.process_identity(sleeper.pid))
            json.dump(rec, open(path, "w"))
            self.run_cli("claim")
            sleeper.wait(timeout=5)
            self.assertEqual(sleeper.returncode, -signal.SIGTERM)
        finally:
            if sleeper.poll() is None: sleeper.kill()

    def test_second_waiter_of_same_watch_replaces_first(self):
        first = self.run_cli("claim")
        argv = ("wait", "--fingerprint", first["fingerprint"], "--generation", first["generation"], "--interval", "1", "--max-wait", "60")
        w1 = self.run_cli(*argv, background=True)
        path = os.path.join(self.dir, "state", "github.com", "o", "r", "7.owner.json")
        for _ in range(50):
            if json.load(open(path)).get("waiterPid") == w1.pid: break
            time.sleep(0.1)
        w2 = self.run_cli(*argv, background=True)
        out, _ = w1.communicate(timeout=10)
        self.assertEqual(json.loads(out)["wake"], "replaced")
        for _ in range(50):
            if json.load(open(path)).get("waiterPid") == w2.pid: break
            time.sleep(0.1)
        # Stopped from outside while it still owns the PR: exit non-zero, never a wake.
        w2.terminate()
        _, err = w2.communicate(timeout=10)
        self.assertEqual(w2.returncode, 1)
        self.assertIn("terminated", err)

    def test_replaced_without_signal_ends_at_next_check(self):
        # Without pidfd support no signal is sent; the old waiter sees the new owner on its own.
        first = self.run_cli("claim")
        waiter = self.run_cli("wait", "--fingerprint", first["fingerprint"], "--generation", first["generation"],
                              "--interval", "1", "--max-wait", "60", background=True)
        path = os.path.join(self.dir, "state", "github.com", "o", "r", "7.owner.json")
        for _ in range(50):
            if json.load(open(path)).get("waiterPid") == waiter.pid: break
            time.sleep(0.1)
        with open(path, "w") as f:
            json.dump({"generation": "other", "waiterPid": None, "waiterIdentity": None}, f)
        out, _ = waiter.communicate(timeout=10)
        self.assertEqual(json.loads(out)["wake"], "superseded")

    def test_no_pidfd_sends_no_signal(self):
        sleeper = subprocess.Popen(["sleep", "30"])
        saved = pw.PIDFD
        pw.PIDFD = False
        try:
            pw.stop_waiter(sleeper.pid, pw.process_identity(sleeper.pid))
            time.sleep(0.3)
            self.assertIsNone(sleeper.poll())
        finally:
            pw.PIDFD = saved
            sleeper.kill(); sleeper.wait()

    def test_long_sleep_checks_ownership(self):
        args = self.args(generation="mine")
        os.makedirs(os.path.dirname(pw.owner_path(args)), exist_ok=True)
        with open(pw.owner_path(args), "w") as f:
            json.dump({"generation": "other"}, f)
        saved = pw.OWNER_CHECK_SECONDS
        pw.OWNER_CHECK_SECONDS = 0.2
        try:
            started = time.time()
            with self.assertRaises(pw.Interrupted):
                pw.nap(args, 60)
            self.assertLess(time.time() - started, 5)
        finally:
            pw.OWNER_CHECK_SECONDS = saved

    def test_owner_records_shared_by_worktrees(self):
        repo = os.path.join(self.dir, "repo")
        env = {**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}
        def git(*a, cwd=repo):
            subprocess.run(["git", *a], cwd=cwd, env=env, check=True, capture_output=True)
        os.makedirs(repo)
        git("init", "-q")
        git("-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "-q", "--allow-empty", "-m", "init")
        git("worktree", "add", "-q", "-b", "other", os.path.join(self.dir, "tree"))
        dirs = []
        for where in (repo, os.path.join(self.dir, "tree"), os.path.join(repo, "sub")):
            os.makedirs(where, exist_ok=True)
            here = os.getcwd()
            os.chdir(where)
            try:
                dirs.append(pw.state_dir(self.args(state_dir=None)))
            finally:
                os.chdir(here)
        self.assertEqual(len(set(dirs)), 1, dirs)
        self.assertTrue(os.path.isabs(dirs[0]))
        self.assertEqual(os.path.realpath(dirs[0]), os.path.realpath(os.path.join(repo, ".git", "daily-dev", "watch-pr")))

    def test_read_only_git_folder_falls_back_to_worktree(self):
        if os.geteuid() == 0:
            self.skipTest("root ignores folder permissions")
        repo = os.path.join(self.dir, "ro")
        env = {**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}
        os.makedirs(repo)
        subprocess.run(["git", "init", "-q"], cwd=repo, env=env, check=True)
        git_dir = os.path.join(repo, ".git")
        os.chmod(git_dir, 0o555)  # as a sandbox that mounts .git read-only
        try:
            def cli(*argv):
                proc = subprocess.run([sys.executable, SCRIPT, *argv, "--repo", "o/r", "--pr", "7"],
                                      cwd=repo, capture_output=True, text=True)
                self.assertEqual(proc.returncode, 0, proc.stderr)
                return json.loads(proc.stdout)
            first = cli("claim")
            self.assertEqual(first["ownerScope"], "worktree")
            self.assertTrue(os.path.exists(os.path.join(repo, ".daily-dev", "watch-pr", "github.com", "o", "r", "7.owner.json")))
            self.assertFalse(os.path.exists(os.path.join(git_dir, "daily-dev")))
            self.assertTrue(cli("owner", "--generation", first["generation"])["owned"])
            self.assertEqual(cli("wait", "--fingerprint", "x-y", "--generation", "stale")["wake"], "superseded")
            second = cli("claim")
            self.assertTrue(second["tookOver"])
            self.assertFalse(cli("owner", "--generation", first["generation"])["owned"])
            self.assertTrue(cli("release", "--generation", second["generation"])["released"])
        finally:
            os.chmod(git_dir, 0o755)

    def test_writable_git_folder_is_shared(self):
        repo = os.path.join(self.dir, "rw")
        os.makedirs(repo)
        subprocess.run(["git", "init", "-q"], cwd=repo, check=True,
                       env={**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"})
        proc = subprocess.run([sys.executable, SCRIPT, "claim", "--repo", "o/r", "--pr", "7"], cwd=repo,
                              capture_output=True, text=True)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(json.loads(proc.stdout)["ownerScope"], "repository")
        self.assertTrue(os.path.exists(os.path.join(repo, ".git", "daily-dev", "watch-pr", "github.com", "o", "r", "7.owner.json")))

    def test_unreadable_owner_record_is_not_owned(self):
        first = self.run_cli("claim")
        with open(os.path.join(self.dir, "state", "github.com", "o", "r", "7.owner.json"), "w") as f: f.write("{broken")
        self.assertFalse(self.run_cli("owner", "--generation", first["generation"])["owned"])
        self.assertTrue(self.run_cli("claim")["generation"])


class Cli(Base):
    def test_snapshot_cli_and_old_flags(self):
        proc = subprocess.run([sys.executable, SCRIPT, "snapshot", "--repo", "o/r", "--pr", "7"], capture_output=True, text=True)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        fp = json.loads(proc.stdout)["fingerprint"]
        proc = subprocess.run([sys.executable, SCRIPT, "wait", "--repo", "o/r", "--pr", "7", "--fingerprint", fp,
                               "--interval", "1", "--max-wait", "2", "--wake-when-quiet", "60"], capture_output=True, text=True)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(json.loads(proc.stdout)["wake"], "quiet")


def main():
    global SCRIPT, pw
    failed = False
    try:
        for copy in COPIES:
            SCRIPT, pw = copy, load(copy)
            print(f"== {os.path.relpath(copy, ROOT)}", flush=True)
            suite = unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__])
            result = unittest.TextTestRunner(verbosity=1, warnings="ignore").run(suite)
            failed |= not result.wasSuccessful()
    finally:
        shutil.rmtree(WORK, ignore_errors=True)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
