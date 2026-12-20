#!/usr/bin/env python3
"""Snapshot a GitHub pull request, or block until its state changes.

  pr_watch.py snapshot --repo [HOST/]OWNER/REPO --pr N [--since ISO]
  pr_watch.py claim    --repo [HOST/]OWNER/REPO --pr N [--since ISO]
  pr_watch.py wait     --repo [HOST/]OWNER/REPO --pr N --fingerprint F [--since ISO]
                       [--generation G] [--interval SECONDS] [--max-wait 600]
                       [--deadline EPOCH] [--wake-when-quiet SECONDS]
  pr_watch.py owner    --repo [HOST/]OWNER/REPO --pr N --generation G
  pr_watch.py release  --repo [HOST/]OWNER/REPO --pr N --generation G

`snapshot`, `claim`, and `wait` print one snapshot as a JSON object. `claim`
takes a snapshot and, only when it succeeds, makes this watch the PR's one
owner: it adds "watchPath" and a new "generation" token and stops the previous
owner's waiting process. `wait` adds a "wake" field: "changed" (the fingerprint
differs; a change in top-level comments or review bodies alone waits until they
have been unchanged for COMMENT_SETTLE_SECONDS), "quiet" (quietSeconds reached
--wake-when-quiet), "deadline" (--deadline passed), "timeout" (--max-wait
passed), or, with --generation, "superseded" (another watch owns the PR now)
or "replaced" (a newer `wait` of this same watch carries on); those two print
no snapshot. A `wait` stopped from outside while its watch still owns the PR
exits 1. `owner` prints {"owned": ...} and `release` gives up ownership. A
failed gh call exits 1 with the error on stderr; `wait` retries a failed poll
twice before giving up, and waits out a GitHub rate limit instead.

Owner records and their lock live in <git-common-dir>/daily-dev/watch-pr, so
every worktree of a repository shares them; separate clones do not. Where that
folder is not writable, they fall back to the worktree's .daily-dev/watch-pr,
and `claim` reports "ownerScope": "worktree". A takeover
signals the old waiting process only through a pidfd (Linux), opened before the
process's start time is checked, so the signal cannot reach a process that
reused the PID. Without pidfd support (macOS, older Python or kernel) no signal
is sent: the old waiter checks ownership at least every OWNER_CHECK_SECONDS
and ends then. Requires gh, authenticated for the repository.
"""

import argparse
import hashlib
import json
import os
import re
import secrets
import signal
import subprocess
import sys
import tempfile
import time
from contextlib import contextmanager
from datetime import datetime, timezone
from urllib.parse import urlparse

try:
    import fcntl
except ImportError:  # No flock (Windows): ownership then rests on the generation check alone.
    fcntl = None

PR_FIELDS = (
    "number,url,state,isDraft,headRefOid,headRefName,baseRefName,mergeable,"
    "mergeStateStatus,reviewDecision,statusCheckRollup,reviews,comments,"
    "headRepository,headRepositoryOwner,maintainerCanModify"
)
FAILING = {"FAILURE", "TIMED_OUT", "CANCELLED", "ACTION_REQUIRED", "STARTUP_FAILURE", "ERROR", "STALE"}
PASSING = {"SUCCESS", "NEUTRAL", "SKIPPED"}
# Events whose runs use the default branch's copy of the workflow file, per GitHub's
# "Events that trigger workflows" (GITHUB_REF is the default branch), checked 2026-12-15.
DEFAULT_BRANCH_EVENTS = {"pull_request_target", "workflow_run", "issue_comment", "schedule"}
# Authors whose code the repository trusts on a same-repository PR; anyone else's code (bar the
# viewer's own) is read, never run.
TRUSTED_ASSOCIATIONS = {"OWNER", "MEMBER", "COLLABORATOR"}
# The reply skills put this hidden marker in every reply they post, so the watch can tell its
# own replies from what the PR's author writes under the same account.
OWN_REPLY_MARKER = "<!-- dd-reply -->"
# GitHub can refuse to start a job (over billing or a spending limit, for example) and still
# report it as failed. Only all three signs together mark such a job: runner_id 0, no steps, and
# an annotation with this prefix. The signs come from a report and were not reproduced on a live
# job (2026-12-20); field names follow GitHub's REST docs for workflow jobs and check-run
# annotations, checked 2026-12-20.
NOT_STARTED_PREFIX = "The job was not started because"
# A wake caused only by new top-level comments or review bodies waits until they have been
# unchanged this long, so a burst of bot comments after a push becomes one feedback pass.
COMMENT_SETTLE_SECONDS = 180
# Without --interval, poll this often while CI runs or the PR saw activity within ACTIVE_WINDOW,
# and less often once it is quiet.
ACTIVE_INTERVAL = 150
QUIET_INTERVAL = 420
ACTIVE_WINDOW = 900
# GitHub's guidance for a rate limit without a known reset: wait at least a minute, then back
# off exponentially (REST docs "Rate limits for the REST API", checked 2026-12-20).
RATE_LIMIT_MIN_WAIT = 60
RATE_LIMIT_MAX_WAIT = 3600
RATE_LIMITED = re.compile(r"rate limit|HTTP 429|abuse detection", re.IGNORECASE)
# A waiter with an owner record sleeps at most this long between ownership checks, so a waiter
# replaced without a signal ends within minutes.
OWNER_CHECK_SECONDS = 180
# A branch that more open PRs than this use as their base is long-lived (a develop or release
# branch), not one PR of a stack.
LONG_LIVED_BASE_PRS = 3
PIDFD = hasattr(os, "pidfd_open") and hasattr(signal, "pidfd_send_signal")

THREADS_QUERY = """
query($owner: String!, $repo: String!, $pr: Int!, $after: String) {
  viewer { login }
  repository(owner: $owner, name: $repo) {
    defaultBranchRef { name }
    pullRequest(number: $pr) {
      author { login } authorAssociation isCrossRepository
      reactions(first: 100) { nodes { content user { login } } }
      commits(last: 1) { nodes { commit { oid committedDate checkSuites(first: 100) { nodes { status conclusion createdAt app { slug } checkRuns(first: 20) { nodes { name } } } } } } }
      reviewThreads(first: 100, after: $after) {
        pageInfo { hasNextPage endCursor }
        nodes {
          id isResolved isOutdated path
          comments(last: 100) { nodes { author { __typename login } body createdAt lastEditedAt url } }
        }
      }
    }
  }
}
"""


class GhError(Exception):
    def __init__(self, message, rate_limited=False):
        super().__init__(message)
        self.rate_limited = rate_limited


class Interrupted(Exception):
    """A SIGTERM or a failed ownership check ended the wait; `stop_reason` tells which case it is."""


# Color and forced-terminal settings make gh decorate its output, which breaks --json parsing;
# a credential prompt would hang an unattended poll.
GH_ENV = {k: v for k, v in os.environ.items() if k not in ("CLICOLOR_FORCE", "GH_FORCE_TTY")}
GH_ENV.update({"NO_COLOR": "1", "GIT_TERMINAL_PROMPT": "0"})


def gh(args):
    try:
        proc = subprocess.run(["gh", *args], capture_output=True, text=True, env=GH_ENV)
    except OSError as err:
        raise GhError(f"cannot run gh: {err}") from err
    if proc.returncode != 0:
        raise GhError(f"gh {' '.join(args[:3])} failed: {proc.stderr.strip()}",
                      rate_limited=bool(RATE_LIMITED.search(proc.stderr or "")))
    return json.loads(proc.stdout)


def unless_rate_limited(err):
    """Re-raise a rate-limit error, which a caller must wait out rather than read as unknown data."""
    if isinstance(err, GhError) and err.rate_limited:
        raise err


def parse_time(value):
    if not value:
        return None
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    # gh reports an unfinished check's completedAt as year 1; that means no time, not a very old one.
    if parsed.year < 2000:
        return None
    # A time without a zone is taken as UTC, so that it compares with GitHub's times.
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def safe_time(value):
    """parse_time, but None for a time that cannot be parsed."""
    try:
        return parse_time(value)
    except (TypeError, ValueError):
        return None


def login(actor):
    # REST adds a "[bot]" suffix to app logins and GraphQL does not; compare without it.
    name = (actor or {}).get("login") or ""
    return name[:-5] if name.endswith("[bot]") else name


def normalize_check(item):
    if item.get("__typename") == "StatusContext":
        state = item.get("state") or "PENDING"
        return {
            "name": item.get("context"),
            "workflow": None,
            "state": "PENDING" if state in ("PENDING", "EXPECTED") else state,
            "url": item.get("targetUrl"),
            "startedAt": item.get("createdAt"),
            "completedAt": None,
        }
    status = item.get("status")
    state = item.get("conclusion") if status == "COMPLETED" else "PENDING"
    return {
        "name": item.get("name"),
        "workflow": item.get("workflowName"),
        "state": state or "PENDING",
        "url": item.get("detailsUrl"),
        "startedAt": item.get("startedAt"),
        "completedAt": item.get("completedAt"),
    }


def is_own_reply(author, body, viewer):
    return author == viewer and OWN_REPLY_MARKER in (body or "")


def actions_run_id(url):
    """The workflow run ID in a GitHub Actions run, attempt, or job URL, or None for any other check."""
    match = re.search(r"/actions/runs/(\d+)(?:[/?#]|$)", url or "")
    return match.group(1) if match else None


def fetch_threads(host, owner, repo, number):
    threads, after, viewer, pull = [], None, "", None
    while True:
        args = ["api", "graphql", "--hostname", host, "-F", f"owner={owner}", "-F", f"repo={repo}",
                "-F", f"pr={number}", "-f", f"query={THREADS_QUERY}"]
        if after:
            args += ["-F", f"after={after}"]
        data = gh(args)["data"]
        viewer = data["viewer"]["login"]
        page_pull = data["repository"]["pullRequest"]
        # Everything but the threads comes from the first page, so it describes one moment.
        if pull is None:
            pull = page_pull
            pull["defaultBranch"] = (data["repository"].get("defaultBranchRef") or {}).get("name")
        page = page_pull["reviewThreads"]
        threads += page["nodes"]
        if not page["pageInfo"]["hasNextPage"]:
            nodes = pull["commits"]["nodes"]
            head_commit = nodes[-1]["commit"] if nodes else {}
            return viewer, threads, pull, head_commit
        after = page["pageInfo"]["endCursor"]


def newest_runs(host, repo, head):
    """Newest workflow run on this head per workflow and triggering event, or None when unreadable."""
    try:
        pages = gh(["api", "--hostname", host, "--paginate", "--slurp", f"repos/{repo}/actions/runs?head_sha={head}&per_page=100"])
    except GhError as err:
        unless_rate_limited(err)
        return None
    # A workflow can run once per triggering event; a reopened PR starts a new run of the same one.
    newest = {}
    for run in (r for page in pages for r in page.get("workflow_runs") or []):
        key = (run.get("workflow_id"), run.get("event"))
        if key not in newest or (run.get("created_at") or "") >= (newest[key].get("created_at") or ""):
            newest[key] = run
    return list(newest.values())


def run_entry(run):
    return {"name": run.get("name"), "url": run.get("html_url"), "runId": run.get("id")}


def awaits_approval(run):
    return run.get("conclusion") == "action_required" or run.get("status") in ("action_required", "waiting")


def runs_in_progress(runs):
    """Runs that have not finished and do not wait for approval. A job that waits on other jobs
    need not show a check yet, so finished checks alone do not show that CI is done."""
    if runs is None:
        return None
    return sorted(
        ({**run_entry(r), "status": r.get("status")} for r in runs
         if r.get("status") != "completed" and not awaits_approval(r)),
        key=lambda r: r["name"] or "")


def runs_awaiting_approval(runs):
    """Runs that wait for a maintainer's approval. Such a run has created no check yet,
    so the check list alone can look finished. None (runs unreadable) means unknown, not clear."""
    if runs is None:
        return None
    return sorted(
        (run_entry(r) for r in runs if awaits_approval(r)),
        key=lambda r: r["name"] or "")


def changed_files(host, repo, number):
    """Files the PR changes, or None when they cannot be read in full."""
    try:
        pages = gh(["api", "--hostname", host, "--paginate", "--slurp", f"repos/{repo}/pulls/{number}/files?per_page=100"])
        files = [f["filename"] for page in pages for f in page]
    except (GhError, KeyError, TypeError, ValueError) as err:
        unless_rate_limited(err)
        return None
    # The endpoint lists at most 3000 files, so a list that long may be missing the workflow file.
    if len(files) >= 3000 or not all(isinstance(f, str) for f in files):
        return None
    return set(files)


def runs_failed_to_start(host, repo, number, runs):
    """Runs that ended in startup_failure, each marked with whether the PR caused it.

    Such a run created no jobs, so no check shows it. The PR caused it when it changes the
    run's workflow file, or, when GitHub could not name the file, any workflow file. A run
    for an event in DEFAULT_BRANCH_EVENTS uses the default branch's copy of the workflow,
    so the PR never causes it. causedByPr is None when the PR's files could not be read."""
    failed = [r for r in runs or [] if r.get("conclusion") == "startup_failure"]
    changed = None
    if any(r.get("event") not in DEFAULT_BRANCH_EVENTS for r in failed):
        changed = changed_files(host, repo, number)
    result = []
    for r in failed:
        path = r.get("path") or ""
        if r.get("event") in DEFAULT_BRANCH_EVENTS:
            caused = False
        elif changed is None:
            caused = None
        elif path.startswith(".github/workflows/"):
            caused = path in changed
        else:
            caused = any(f.startswith(".github/workflows/") for f in changed)
        result.append({**run_entry(r), "path": path, "event": r.get("event"), "causedByPr": caused})
    return sorted(result, key=lambda r: r["name"] or r["path"])


def jobs_not_started(host, repo, failing):
    """Failing Actions jobs GitHub refused to start, or None when they could not be read.

    A job counts only when all three signs hold: runner_id is 0, steps is empty, and one of its
    check run's annotations starts with NOT_STARTED_PREFIX. Anything less is left to the usual
    triage."""
    by_run = {}
    for check in failing:
        run = actions_run_id(check["url"])
        if run:
            by_run.setdefault(run, []).append(check)
    result = []
    try:
        for run, checks in by_run.items():
            pages = gh(["api", "--hostname", host, "--paginate", "--slurp",
                        f"repos/{repo}/actions/runs/{run}/jobs?per_page=100"])
            jobs = {(j.get("html_url") or "").split("?")[0]: j for page in pages for j in page.get("jobs") or []}
            for check in checks:
                job = jobs.get((check["url"] or "").split("?")[0]) or {}
                runner = job.get("runner_id")
                if type(runner) is not int or runner != 0 or job.get("steps") != []:
                    continue
                check_run = re.search(r"/check-runs/(\d+)$", job.get("check_run_url") or "")
                if not check_run:
                    continue
                notes = gh(["api", "--hostname", host, "--paginate", "--slurp",
                            f"repos/{repo}/check-runs/{check_run.group(1)}/annotations?per_page=100"])
                message = next((a.get("message") for page in notes for a in page
                                if (a.get("message") or "").startswith(NOT_STARTED_PREFIX)), None)
                if message:
                    result.append({"name": check["name"], "url": check["url"], "runId": int(run),
                                   "jobId": job.get("id"), "message": message})
    except (GhError, AttributeError, KeyError, TypeError, ValueError) as err:
        unless_rate_limited(err)
        return None
    return sorted(result, key=lambda r: r["name"] or "")


def stacked_prs(repo, number, base_ref, head_ref, cross, default_branch):
    """Open PRs this PR stacks on (parents) and open PRs stacked on it (dependents).

    A parent's head branch is this PR's base branch; it must live in the base repository, since a
    fork's branch of the same name is no base. Dependents use this PR's head branch as their base,
    which only a head branch in the base repository can be. A long-lived branch makes no stack:
    the default branch, or a branch that more than LONG_LIVED_BASE_PRS open PRs use as their base
    (in git-flow, an open develop-to-main PR would otherwise be every feature PR's parent). Each
    list is None when unreadable."""
    fields = ["--state", "open", "--json", "number,url,headRefName,baseRefName,isCrossRepository", "--limit", "100"]

    def entries(prs):
        return sorted(({"number": p.get("number"), "url": p.get("url"), "headRef": p.get("headRefName"),
                        "baseRef": p.get("baseRefName")} for p in prs if p.get("number") != number),
                      key=lambda p: p["number"] or 0)
    parents = []
    if base_ref != default_branch:
        try:
            parents = entries(p for p in gh(["pr", "list", "-R", repo, "--head", base_ref, *fields])
                              if p.get("isCrossRepository") is False)
            if parents and len(gh(["pr", "list", "-R", repo, "--base", base_ref, "--state", "open", "--json",
                                   "number", "--limit", str(LONG_LIVED_BASE_PRS + 1)])) > LONG_LIVED_BASE_PRS:
                parents = []
        except (GhError, AttributeError, TypeError) as err:
            unless_rate_limited(err)
            parents = None
    if cross is not False:
        return parents, ([] if cross else None)
    if head_ref == default_branch:
        return parents, []
    try:
        dependents = entries(gh(["pr", "list", "-R", repo, "--base", head_ref, *fields]))
    except (GhError, AttributeError, TypeError) as err:
        unless_rate_limited(err)
        dependents = None
    if dependents and len(dependents) > LONG_LIVED_BASE_PRS:
        dependents = []
    return parents, dependents


def is_bot(actor):
    actor = actor or {}
    return actor.get("__typename") == "Bot" or (actor.get("login") or "").endswith("[bot]")


def thread_last(thread):
    """The comment created or edited last, with that time: an edited request is new again.

    A bot's edit does not count, since bots rewrite their own comments and that must not
    reopen a thread already answered; its comments keep their creation time."""
    best, best_at = {}, None
    for c in thread["comments"]["nodes"] or []:
        edited = None if is_bot(c.get("author")) else parse_time(c.get("lastEditedAt"))
        times = [t for t in (parse_time(c.get("createdAt")), edited) if t]
        at = max(times, default=None)
        if at and (best_at is None or at >= best_at):
            best, best_at = c, at
    return best, best_at


def repo_parts(repo):
    parts = repo.split("/")
    if len(parts) not in (2, 3) or not all(parts):
        raise ValueError(f"--repo must be [HOST/]OWNER/REPO, not {repo!r}")
    return parts


def snapshot(repo, number, since):
    parts = repo_parts(repo)
    owner, name = parts[-2:]
    pr = gh(["pr", "view", str(number), "-R", repo, "--json", PR_FIELDS])
    # gh api calls go to github.com unless told otherwise, so name the PR's own host.
    host = urlparse(pr.get("url") or "").hostname or (parts[0] if len(parts) == 3 else "github.com")
    repo_arg, repo = repo, f"{owner}/{name}"
    viewer, threads, pull, head_commit = fetch_threads(host, owner, name, number)
    reactions = pull["reactions"]["nodes"]
    head = pr["headRefOid"]
    since_time = parse_time(since)
    activity = []

    # Separate runs of one workflow on the same head (another event, a reopened PR, another branch
    # at the same commit) each list their checks; a re-run lists only its latest attempt. Per
    # workflow and name, keep the check that started last, plus every check from its Actions run,
    # since one run can hold several jobs of the same name. Without a run ID, keep only that check.
    all_checks = [normalize_check(c) for c in pr.get("statusCheckRollup") or []]
    latest_check = {}
    for check in all_checks:
        key = (check["workflow"], check["name"])
        if key not in latest_check or (check["startedAt"] or "") >= (latest_check[key]["startedAt"] or ""):
            latest_check[key] = check
    checks = []
    for check in all_checks:
        newest = latest_check[(check["workflow"], check["name"])]
        run = actions_run_id(check["url"])
        if check is newest or (run is not None and run == actions_run_id(newest["url"])):
            checks.append(check)
    # A running check is activity too, so the PR never counts as quiet while CI runs.
    activity += [parse_time(c["completedAt"]) or parse_time(c["startedAt"]) for c in checks]

    unresolved = []
    for t in threads:
        last, last_at = thread_last(t)
        activity.append(last_at)
        if not t["isResolved"]:
            author = login(last.get("author"))
            unresolved.append({
                "id": t["id"], "path": t["path"], "isOutdated": t["isOutdated"],
                "lastAuthor": author, "lastAt": last_at.isoformat().replace("+00:00", "Z") if last_at else None,
                "lastIsOwnReply": is_own_reply(author, last.get("body"), viewer),
                "url": last.get("url"),
            })

    latest_review = {}
    new_feedback = []
    # When each top-level comment and review was posted; None for a time that is missing or
    # unparseable, which makes `wait` wake at once instead of settling a comment burst.
    feedback_times = []
    for r in pr.get("reviews") or []:
        if r.get("state") == "PENDING":
            continue
        author = login(r.get("author"))
        submitted = safe_time(r.get("submittedAt"))
        feedback_times.append(submitted)
        activity.append(submitted)
        latest_review[author] = {
            "author": author, "state": r.get("state"), "submittedAt": r.get("submittedAt"),
            "onHead": (r.get("commit") or {}).get("oid") == head,
        }
        has_content = (r.get("body") or "").strip() or r.get("state") == "CHANGES_REQUESTED"
        if not is_own_reply(author, r.get("body"), viewer) and has_content and (since_time is None or submitted is None or submitted > since_time):
            new_feedback.append({"kind": "review", "author": author, "at": r.get("submittedAt"),
                                 "state": r.get("state")})

    # A top-level comment keeps its creation time as its key: bots keep editing their summary
    # comments, and such an edit must not bring back a comment already handled.
    comment_keys = []
    for c in pr.get("comments") or []:
        comment_keys.append((login(c.get("author")), c.get("createdAt")))
        created = safe_time(c.get("createdAt"))
        feedback_times.append(created)
        activity.append(created)
        author = login(c.get("author"))
        if not is_own_reply(author, c.get("body"), viewer) and (c.get("body") or "").strip() and (since_time is None or created is None or created > since_time):
            new_feedback.append({"kind": "comment", "author": author, "at": c.get("createdAt"),
                                 "url": c.get("url")})

    for t in unresolved:
        at = parse_time(t["lastAt"])
        if not t["lastIsOwnReply"] and (since_time is None or (at and at > since_time)):
            new_feedback.append({"kind": "thread", "author": t["lastAuthor"], "at": t["lastAt"],
                                 "url": t["url"]})

    # The head commit comes from GraphQL, since `gh pr view --json commits` stops at 100 commits.
    # Read in a separate call, it may belong to another head after a push; then nothing from it counts.
    on_head = head_commit.get("oid") == head
    suites = ((head_commit.get("checkSuites") or {}).get("nodes") or []) if on_head else []
    committed = parse_time(head_commit.get("committedDate")) if on_head else None
    # GitHub creates check suites when the commit is pushed, so the earliest approximates the push,
    # which committedDate can precede by hours.
    pushed = min((parse_time(x.get("createdAt")) for x in suites if x.get("createdAt")), default=None)
    head_time = max((t for t in (committed, pushed) if t), default=None)
    if head_time:
        activity.append(head_time)
    # GitHub creates empty queued suites on push, so only a finished suite shows its app ran.
    finished_suites = [x for x in suites if x.get("status") == "COMPLETED" and (x.get("app") or {}).get("slug")]

    # What each author produced for this head: a review on it, or a comment or thread reply after it.
    produced = {r["author"] for r in latest_review.values() if r["onHead"]}
    produced |= {a for a, t in comment_keys if head_time and safe_time(t) and safe_time(t) > head_time}
    for t in threads:
        for c in t["comments"]["nodes"] or []:
            at = parse_time(c.get("createdAt"))
            if head_time and at and at > head_time:
                produced.add(login(c.get("author")))

    activity = [a for a in activity if a]
    last_activity = max(activity) if activity else None
    now = datetime.now(timezone.utc)
    eyes = sorted({login(r.get("user")) for r in reactions if r.get("content") == "EYES"} - {"", viewer})
    eyes_pending = [e for e in eyes if e not in produced]
    # An app can finish an unrelated check while the review it announced has not started, so
    # its finished suites are evidence to judge, not proof that the review arrived.
    eyes_suites = {}
    for e in eyes_pending:
        mine = [{"conclusion": x.get("conclusion"), "createdAt": x.get("createdAt"),
                 "checks": [c.get("name") for c in (x.get("checkRuns") or {}).get("nodes") or []]}
                for x in finished_suites if x["app"]["slug"] == e]
        if mine:
            eyes_suites[e] = mine
    runs = newest_runs(host, repo, head)
    awaiting = runs_awaiting_approval(runs)
    in_progress = runs_in_progress(runs)
    failed_to_start = None if runs is None else runs_failed_to_start(host, repo, number, runs)
    failing = [c for c in checks if c["state"] in FAILING]
    not_started = jobs_not_started(host, repo, failing) if failing else []
    reviews = sorted(latest_review.values(), key=lambda r: r["author"])
    association = pull.get("authorAssociation")
    cross = pull.get("isCrossRepository")
    author = login(pull.get("author"))
    parents, dependents = stacked_prs(repo_arg, number, pr["baseRefName"], pr["headRefName"], cross,
                                     pull.get("defaultBranch"))
    head_owner = (pr.get("headRepositoryOwner") or {}).get("login")
    head_name = (pr.get("headRepository") or {}).get("name")
    last_feedback = None if not feedback_times or None in feedback_times else max(feedback_times)

    result = {
        "number": pr["number"],
        "url": pr["url"],
        "state": pr["state"],
        "isDraft": pr["isDraft"],
        "headSha": head,
        "headRef": pr["headRefName"],
        "baseRef": pr["baseRefName"],
        "headRepo": f"{head_owner}/{head_name}" if head_owner and head_name else None,
        "maintainerCanModify": pr.get("maintainerCanModify"),
        "mergeable": pr["mergeable"],
        "mergeStateStatus": pr["mergeStateStatus"],
        "reviewDecision": pr.get("reviewDecision"),
        "viewer": viewer,
        "authorAssociation": association,
        "isCrossRepository": cross,
        "author": author,
        # The viewer's own PR is trusted from a fork too; anyone else's only from this repository.
        "authorTrusted": (bool(author) and author == viewer) or (cross is False and association in TRUSTED_ASSOCIATIONS),
        "checks": checks,
        # Unreadable runs (in_progress None) leave this to the checks; runsAwaitingApproval is null then.
        "checksTerminal": all(c["state"] != "PENDING" for c in checks) and not in_progress,
        "runsInProgress": in_progress,
        "failingChecks": failing,
        "jobsNotStarted": not_started,
        "unresolvedThreads": unresolved,
        "reviews": reviews,
        "reviewersNotOnHead": [r["author"] for r in reviews if not r["onHead"] and r["author"] != viewer],
        "eyesReactions": eyes,
        # A reaction shows a reviewer started, not that it is still working; these produced no review,
        # comment, or thread reply for this head.
        "eyesPending": eyes_pending,
        "eyesFinishedSuites": eyes_suites,
        "runsAwaitingApproval": awaiting,
        "runsFailedToStart": failed_to_start,
        "parentPrs": parents,
        "dependentPrs": dependents,
        "newFeedback": sorted(new_feedback, key=lambda f: f["at"] or ""),
        "lastFeedbackAt": last_feedback.isoformat().replace("+00:00", "Z") if last_feedback else None,
        "lastActivityAt": last_activity.isoformat() if last_activity else None,
        "quietSeconds": int((now - last_activity).total_seconds()) if last_activity else None,
    }
    result["fingerprint"] = fingerprint(result, comment_keys)
    return result


def fingerprint(snap, comment_keys):
    """Two hashes joined by "-": everything but top-level comments and reviews, then those two.
    `wait` can then tell a change in comments or reviews alone from any other change.

    Built only from PR state, never from --since, so calls with different --since values agree."""
    key = {
        "state": snap["state"], "isDraft": snap["isDraft"], "head": snap["headSha"],
        "mergeable": snap["mergeable"], "mergeState": snap["mergeStateStatus"],
        "checks": sorted((c["name"] or "", c["state"], c["url"] or "") for c in snap["checks"]),
        "threads": sorted((t["id"], t["lastAt"] or "") for t in snap["unresolvedThreads"]),
        "eyes": snap["eyesReactions"],
        "inProgress": None if snap["runsInProgress"] is None else [(r["runId"], r["status"]) for r in snap["runsInProgress"]],
        "awaiting": None if snap["runsAwaitingApproval"] is None else [r["runId"] for r in snap["runsAwaitingApproval"]],
        "failedToStart": None if snap["runsFailedToStart"] is None else [(r["runId"], r["causedByPr"]) for r in snap["runsFailedToStart"]],
        "notStarted": None if snap["jobsNotStarted"] is None else [r["url"] for r in snap["jobsNotStarted"]],
        "parents": None if snap["parentPrs"] is None else [p["number"] for p in snap["parentPrs"]],
        "dependents": None if snap["dependentPrs"] is None else [p["number"] for p in snap["dependentPrs"]],
    }
    feedback = {
        "reviews": [(r["author"], r["state"], r["submittedAt"]) for r in snap["reviews"]],
        "comments": sorted((a or "", t or "") for a, t in comment_keys),
    }
    return f"{digest(key)}-{digest(feedback)}"


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()[:16]


def repo_host(repo):
    """The host for the watch key, named the way `gh -R` resolves it: from --repo, else GH_HOST."""
    parts = repo_parts(repo)
    return parts[0] if len(parts) == 3 else (os.environ.get("GH_HOST") or "github.com")


def watch_path(repo, number):
    """<host>/<owner>/<repo>/<N>, one folder level per part, so neither the same owner/repo#N on
    two hosts nor names that differ only in where a dash falls ever share a state file. Lower
    case, since GitHub treats these names case-insensitively."""
    parts = [repo_host(repo), *repo_parts(repo)[-2:], str(number)]
    if any(p in (".", "..") or "/" in p or "\\" in p for p in parts):
        raise ValueError(f"--repo must name a repository, not {repo!r}")
    return "/".join(parts).lower()


def git_path(flag):
    try:
        proc = subprocess.run(["git", "rev-parse", flag], capture_output=True, text=True)
    except OSError:
        return None
    # Older git prints --git-common-dir relative to the current folder; resolve it.
    return os.path.abspath(proc.stdout.strip()) if proc.returncode == 0 and proc.stdout.strip() else None


def state_dir(args):
    """The owner records folder, chosen the same way by every command.

    daily-dev/watch-pr in the repository's common git folder, which every worktree shares
    (ownerScope "repository"). When that folder cannot be created or its lock file opened, as in
    a sandbox that mounts .git read-only, .daily-dev/watch-pr at the worktree root instead, and
    one watch per PR then holds only within that worktree (ownerScope "worktree")."""
    if args.state_dir:
        args.owner_scope = "custom"
        return args.state_dir
    if getattr(args, "owner_dir", None):
        return args.owner_dir
    args.owner_dir = os.path.join(git_path("--show-toplevel") or os.getcwd(), ".daily-dev", "watch-pr")
    args.owner_scope = "worktree"
    common = git_path("--git-common-dir")
    if common:
        shared = os.path.join(common, "daily-dev", "watch-pr")
        try:
            os.makedirs(shared, exist_ok=True)
            with open(os.path.join(shared, ".owner.lock"), "a"):
                pass
            args.owner_dir, args.owner_scope = shared, "repository"
        except OSError:
            pass
    return args.owner_dir


def owner_path(args):
    path = os.path.join(state_dir(args), *f"{watch_path(args.repo, args.pr)}.owner.json".split("/"))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    return path


@contextmanager
def owner_lock(args):
    """Serialize every read and write of the owner records below the watch state folder."""
    directory = state_dir(args)
    os.makedirs(directory, exist_ok=True)
    with open(os.path.join(directory, ".owner.lock"), "a") as handle:
        if fcntl:
            fcntl.flock(handle, fcntl.LOCK_EX)
        try:
            yield
        finally:
            if fcntl:
                fcntl.flock(handle, fcntl.LOCK_UN)


def read_owner(path):
    """The owner record: {} when there is none, None when it cannot be read (nobody can prove ownership)."""
    try:
        with open(path) as f:
            record = json.load(f)
    except FileNotFoundError:
        return {}
    except (OSError, ValueError):
        return None
    return record if isinstance(record, dict) else None


def write_owner(path, record):
    fd, tmp = tempfile.mkstemp(prefix=".owner.", dir=os.path.dirname(path))
    try:
        with os.fdopen(fd, "w") as f:
            json.dump(record, f)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def process_identity(pid):
    """What tells this process apart from a later one that reuses its PID: its start time, from
    /proc on Linux or `ps -o lstart=` elsewhere (macOS). None when it cannot be read."""
    try:
        with open(f"/proc/{pid}/stat") as f:
            # Field 22 (starttime); fields after the parenthesized command name start at field 3.
            return "proc:" + f.read().rsplit(")", 1)[1].split()[19]
    except (OSError, IndexError):
        pass
    try:
        # A fixed locale and zone keep the start time's text the same for every caller.
        proc = subprocess.run(["ps", "-p", str(pid), "-o", "lstart="], capture_output=True, text=True,
                              env={**os.environ, "LC_ALL": "C", "TZ": "UTC0"})
    except OSError:
        return None
    out = proc.stdout.strip()
    return "ps:" + out if proc.returncode == 0 and out else None


def stop_waiter(pid, identity):
    """Stop a recorded waiting process, but only while that PID still has the recorded identity.

    The pidfd is opened before the identity check, so the signal goes to the process that was
    checked even if the PID is reused right after. Without pidfd support no signal is sent; the
    old waiter then ends at its next ownership check."""
    if not PIDFD or not isinstance(pid, int) or isinstance(pid, bool) or pid <= 0 or pid == os.getpid() or not identity:
        return
    try:
        fd = os.pidfd_open(pid)
    except OSError:
        return
    try:
        if process_identity(pid) == identity:
            signal.pidfd_send_signal(fd, signal.SIGTERM)
    except OSError:
        pass
    finally:
        os.close(fd)


def owns(args, waiter=None):
    record = read_owner(owner_path(args))
    if not record or record.get("generation") != args.generation:
        return False
    return waiter is None or record.get("waiterPid") == waiter


def claim(args):
    """Take a snapshot, then make this watch the PR's owner. A failed snapshot raises first, so
    it leaves the current owner untouched."""
    snap = snapshot(args.repo, args.pr, args.since)
    path = owner_path(args)
    generation = secrets.token_hex(8)
    with owner_lock(args):
        previous = read_owner(path) or {}
        write_owner(path, {"generation": generation, "claimedAt": utc_now(), "waiterPid": None, "waiterIdentity": None})
    stop_waiter(previous.get("waiterPid"), previous.get("waiterIdentity"))
    snap.update({"watchPath": watch_path(args.repo, args.pr), "generation": generation,
                 "tookOver": bool(previous.get("generation")), "ownerScope": args.owner_scope})
    return snap


def owner(args):
    with owner_lock(args):
        return {"owned": owns(args), "watchPath": watch_path(args.repo, args.pr)}


def release(args):
    with owner_lock(args):
        owned = owns(args)
        if owned:
            os.unlink(owner_path(args))
    return {"released": owned, "watchPath": watch_path(args.repo, args.pr)}


def utc_now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def on_sigterm(signum, frame):
    # Only raise here: taking the lock inside the handler could deadlock against the main code.
    raise Interrupted()


def stop_reason(args):
    """Why a wait was interrupted: "superseded" (another generation, or no readable owner record),
    "replaced" (a newer waiter of this generation), or None (this waiter still owns the PR)."""
    with owner_lock(args):
        record = read_owner(owner_path(args))
    if not record or record.get("generation") != args.generation:
        return "superseded"
    if record.get("waiterPid") != os.getpid():
        return "replaced"
    return None


def register_waiter(args):
    """Record this process as the watch's one waiter, and stop any earlier waiter of the same watch."""
    path = owner_path(args)
    with owner_lock(args):
        record = read_owner(path)
        if not record or record.get("generation") != args.generation:
            raise Interrupted()
        previous = (record.get("waiterPid"), record.get("waiterIdentity"))
        record.update({"waiterPid": os.getpid(), "waiterIdentity": process_identity(os.getpid())})
        write_owner(path, record)
    stop_waiter(*previous)


def unregister_waiter(args):
    path = owner_path(args)
    try:
        with owner_lock(args):
            record = read_owner(path)
            if record and record.get("generation") == args.generation and record.get("waiterPid") == os.getpid():
                record.update({"waiterPid": None, "waiterIdentity": None})
                write_owner(path, record)
    except OSError:
        pass


def check_owner(args):
    if args.generation:
        with owner_lock(args):
            if not owns(args, waiter=os.getpid()):
                raise Interrupted()


def nap(args, seconds):
    """Sleep, checking ownership at least every OWNER_CHECK_SECONDS while the watch has an owner record."""
    end = time.time() + seconds
    while True:
        left = end - time.time()
        if left <= 0:
            return
        time.sleep(min(left, OWNER_CHECK_SECONDS) if args.generation else left)
        check_owner(args)


def only_feedback_changed(old, new):
    """True when the fingerprints differ only in their comments-and-reviews half."""
    old_parts, new_parts = old.split("-"), new.split("-")
    return (len(old_parts) == 2 and len(new_parts) == 2
            and old_parts[0] == new_parts[0] and old_parts[1] != new_parts[1])


def settle_left(snap, now):
    """Seconds until the newest comment or review is COMMENT_SETTLE_SECONDS old; 0 when its time is unknown."""
    last = safe_time(snap.get("lastFeedbackAt"))
    if last is None:
        return 0
    return max(0, min(COMMENT_SETTLE_SECONDS, COMMENT_SETTLE_SECONDS - (now - last.timestamp())))


def poll_interval(args, snap):
    if args.interval:
        return args.interval
    if snap is None:
        return ACTIVE_INTERVAL
    quiet = snap.get("quietSeconds")
    active = not snap.get("checksTerminal") or quiet is None or quiet < ACTIVE_WINDOW
    return ACTIVE_INTERVAL if active else QUIET_INTERVAL


def rate_limit_delay(host, attempt):
    """Seconds to wait after a rate-limit error: until the exhausted limit resets, as GET /rate_limit
    reports it (that call does not count against the primary limit), or else at least a minute,
    doubling with each further error."""
    try:
        resources = gh(["api", "--hostname", host, "rate_limit"]).get("resources") or {}
        resets = [r["reset"] for k, r in resources.items()
                  if k in ("core", "graphql") and isinstance(r, dict) and r.get("remaining") == 0
                  and isinstance(r.get("reset"), (int, float))]
    except (GhError, AttributeError, KeyError, TypeError, ValueError):
        resets = []
    if resets:
        return max(1, min(RATE_LIMIT_MAX_WAIT, max(resets) - time.time() + 5))
    return min(RATE_LIMIT_MAX_WAIT, RATE_LIMIT_MIN_WAIT * 2 ** max(0, attempt - 1))


def wait(args):
    if not args.generation:
        return wait_loop(args)
    signal.signal(signal.SIGTERM, on_sigterm)
    try:
        register_waiter(args)
        return wait_loop(args)
    except Interrupted:
        signal.signal(signal.SIGTERM, signal.SIG_IGN)
        # Read before unregistering, which would clear this waiter's PID from the record.
        reason = stop_reason(args)
        if reason is None:
            raise GhError("terminated while this watch still owns the PR") from None
        return {"wake": reason, "watchPath": watch_path(args.repo, args.pr)}
    finally:
        signal.signal(signal.SIGTERM, signal.SIG_IGN)
        unregister_waiter(args)


def wait_loop(args):
    started = time.time()
    failures = 0
    limited = 0
    snap = None
    while True:
        check_owner(args)
        now = time.time()
        if args.deadline and now >= args.deadline:
            wake = "deadline"
        elif now - started >= args.max_wait:
            wake = "timeout"
        else:
            wake = None
        try:
            snap = snapshot(args.repo, args.pr, args.since)
            failures = limited = 0
        except GhError as err:
            if not err.rate_limited:
                failures += 1
                if failures > 2:
                    raise
                nap(args, poll_interval(args, snap))
                continue
            # A rate limit is waited out, not counted as a failure, until the deadline.
            limited += 1
            delay = rate_limit_delay(repo_host(args.repo), limited)
            if args.deadline and time.time() + delay >= args.deadline:
                raise GhError(f"{err} (rate limited past the deadline)") from err
            nap(args, delay)
            continue
        except (KeyError, TypeError, ValueError) as err:
            failures += 1
            if failures > 2:
                raise GhError(str(err)) from err
            nap(args, poll_interval(args, snap))
            continue
        now = time.time()
        settling = 0
        if snap["fingerprint"] != args.fingerprint:
            if only_feedback_changed(args.fingerprint, snap["fingerprint"]):
                settling = settle_left(snap, now)
            if not settling:
                wake = "changed"
        elif args.wake_when_quiet is not None and (snap["quietSeconds"] or 0) >= args.wake_when_quiet:
            wake = "quiet"
        if wake:
            check_owner(args)
            snap["wake"] = wake
            return snap
        sleep_for = poll_interval(args, snap)
        if settling:
            sleep_for = min(sleep_for, settling + 1)
        if args.wake_when_quiet is not None and snap["quietSeconds"] is not None:
            sleep_for = min(sleep_for, max(1, args.wake_when_quiet - snap["quietSeconds"]))
        sleep_for = min(sleep_for, max(1, args.max_wait - (now - started)))
        if args.deadline:
            sleep_for = min(sleep_for, args.deadline - now)
        nap(args, max(1, sleep_for))


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    for cmd in ("snapshot", "claim", "wait", "owner", "release"):
        p = sub.add_parser(cmd)
        p.add_argument("--repo", required=True, help="[HOST/]OWNER/REPO of the pull request's base repository")
        p.add_argument("--pr", required=True, type=int)
        if cmd in ("snapshot", "claim", "wait"):
            p.add_argument("--since", help="ISO time; newFeedback lists only feedback after it")
        if cmd != "snapshot":
            p.add_argument("--state-dir", help="owner records folder (default: daily-dev/watch-pr in the git common folder)")
        if cmd in ("owner", "release"):
            p.add_argument("--generation", required=True, help="the generation `claim` printed")
        if cmd == "wait":
            p.add_argument("--fingerprint", required=True)
            p.add_argument("--generation", help="the generation `claim` printed; wake as superseded once another watch owns the PR")
            p.add_argument("--interval", type=int, help="fixed poll interval in seconds (default: adaptive)")
            p.add_argument("--max-wait", type=int, default=600)
            p.add_argument("--deadline", type=int, help="Unix time at which to wake regardless")
            p.add_argument("--wake-when-quiet", type=int, help="wake once quietSeconds reaches this")
    args = parser.parse_args()
    commands = {"snapshot": lambda a: snapshot(a.repo, a.pr, a.since), "claim": claim, "wait": wait,
                "owner": owner, "release": release}
    try:
        # Checked before `wait` starts, whose retries would otherwise spend two intervals on it.
        repo_parts(args.repo)
        result = commands[args.command](args)
    except (GhError, KeyError, TypeError, ValueError, OSError) as err:
        print(f"pr_watch: {err}", file=sys.stderr)
        return 1
    json.dump(result, sys.stdout, indent=2)
    print()
    return 0


if __name__ == "__main__":
    sys.exit(main())
