#!/usr/bin/env python3
"""Snapshot a GitHub pull request, or block until its state changes.

  pr_watch.py snapshot --repo [HOST/]OWNER/REPO --pr N [--since ISO]
  pr_watch.py wait --repo [HOST/]OWNER/REPO --pr N --fingerprint F [--since ISO]
                   [--interval 60] [--max-wait 600] [--deadline EPOCH]
                   [--wake-when-quiet SECONDS]

Both print one JSON object. `wait` adds a "wake" field: "changed" (the
fingerprint differs), "quiet" (quietSeconds reached --wake-when-quiet),
"deadline" (--deadline passed), or "timeout" (--max-wait passed). A failed gh
call exits 1 with the error on stderr; `wait` retries a failed poll twice
before giving up. Requires gh, authenticated for the repository.
"""

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import time
from datetime import datetime, timezone
from urllib.parse import urlparse

PR_FIELDS = (
    "number,url,state,isDraft,headRefOid,headRefName,baseRefName,mergeable,"
    "mergeStateStatus,reviewDecision,statusCheckRollup,reviews,comments"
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

THREADS_QUERY = """
query($owner: String!, $repo: String!, $pr: Int!, $after: String) {
  viewer { login }
  repository(owner: $owner, name: $repo) {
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
    pass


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
        raise GhError(f"gh {' '.join(args[:3])} failed: {proc.stderr.strip()}")
    return json.loads(proc.stdout)


def parse_time(value):
    if not value:
        return None
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    # gh reports an unfinished check's completedAt as year 1; that means no time, not a very old one.
    if parsed.year < 2000:
        return None
    # A time without a zone is taken as UTC, so that it compares with GitHub's times.
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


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
        pull = pull or page_pull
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
    except GhError:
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
    except (GhError, KeyError, TypeError, ValueError):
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
    repo = f"{owner}/{name}"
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
    for r in pr.get("reviews") or []:
        if r.get("state") == "PENDING":
            continue
        author = login(r.get("author"))
        submitted = parse_time(r.get("submittedAt"))
        activity.append(submitted)
        latest_review[author] = {
            "author": author, "state": r.get("state"), "submittedAt": r.get("submittedAt"),
            "onHead": (r.get("commit") or {}).get("oid") == head,
        }
        has_content = (r.get("body") or "").strip() or r.get("state") == "CHANGES_REQUESTED"
        if not is_own_reply(author, r.get("body"), viewer) and has_content and (since_time is None or submitted > since_time):
            new_feedback.append({"kind": "review", "author": author, "at": r.get("submittedAt"),
                                 "state": r.get("state")})

    # A top-level comment keeps its creation time as its key: bots keep editing their summary
    # comments, and such an edit must not bring back a comment already handled.
    comment_keys = []
    for c in pr.get("comments") or []:
        comment_keys.append((login(c.get("author")), c.get("createdAt")))
        created = parse_time(c.get("createdAt"))
        activity.append(created)
        author = login(c.get("author"))
        if not is_own_reply(author, c.get("body"), viewer) and (c.get("body") or "").strip() and (since_time is None or created > since_time):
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
    produced |= {a for a, t in comment_keys if head_time and parse_time(t) and parse_time(t) > head_time}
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
    reviews = sorted(latest_review.values(), key=lambda r: r["author"])
    association = pull.get("authorAssociation")
    cross = pull.get("isCrossRepository")
    author = login(pull.get("author"))

    result = {
        "number": pr["number"],
        "url": pr["url"],
        "state": pr["state"],
        "isDraft": pr["isDraft"],
        "headSha": head,
        "headRef": pr["headRefName"],
        "baseRef": pr["baseRefName"],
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
        "failingChecks": [c for c in checks if c["state"] in FAILING],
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
        "newFeedback": sorted(new_feedback, key=lambda f: f["at"] or ""),
        "lastActivityAt": last_activity.isoformat() if last_activity else None,
        "quietSeconds": int((now - last_activity).total_seconds()) if last_activity else None,
    }
    result["fingerprint"] = fingerprint(result, comment_keys)
    return result


def fingerprint(snap, comment_keys):
    # Built only from PR state, never from --since, so calls with different --since values agree.
    key = {
        "state": snap["state"], "isDraft": snap["isDraft"], "head": snap["headSha"],
        "mergeable": snap["mergeable"], "mergeState": snap["mergeStateStatus"],
        "checks": sorted((c["name"] or "", c["state"], c["url"] or "") for c in snap["checks"]),
        "threads": sorted((t["id"], t["lastAt"] or "") for t in snap["unresolvedThreads"]),
        "reviews": [(r["author"], r["state"], r["submittedAt"]) for r in snap["reviews"]],
        "comments": sorted((a or "", t or "") for a, t in comment_keys),
        "eyes": snap["eyesReactions"],
        "inProgress": None if snap["runsInProgress"] is None else [(r["runId"], r["status"]) for r in snap["runsInProgress"]],
        "awaiting": None if snap["runsAwaitingApproval"] is None else [r["runId"] for r in snap["runsAwaitingApproval"]],
        "failedToStart": None if snap["runsFailedToStart"] is None else [(r["runId"], r["causedByPr"]) for r in snap["runsFailedToStart"]],
    }
    return hashlib.sha256(json.dumps(key, sort_keys=True).encode()).hexdigest()[:16]


def wait(args):
    started = time.time()
    failures = 0
    while True:
        now = time.time()
        if args.deadline and now >= args.deadline:
            wake = "deadline"
        elif now - started >= args.max_wait:
            wake = "timeout"
        else:
            wake = None
        try:
            snap = snapshot(args.repo, args.pr, args.since)
            failures = 0
        except (GhError, KeyError, TypeError, ValueError) as err:
            failures += 1
            if failures > 2:
                raise GhError(str(err)) from err
            time.sleep(args.interval)
            continue
        if snap["fingerprint"] != args.fingerprint:
            wake = "changed"
        elif args.wake_when_quiet is not None and (snap["quietSeconds"] or 0) >= args.wake_when_quiet:
            wake = "quiet"
        if wake:
            snap["wake"] = wake
            return snap
        sleep_for = args.interval
        if args.deadline:
            sleep_for = max(1, min(sleep_for, args.deadline - time.time()))
        time.sleep(sleep_for)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    for cmd in ("snapshot", "wait"):
        p = sub.add_parser(cmd)
        p.add_argument("--repo", required=True, help="[HOST/]OWNER/REPO of the pull request's base repository")
        p.add_argument("--pr", required=True, type=int)
        p.add_argument("--since", help="ISO time; newFeedback lists only feedback after it")
        if cmd == "wait":
            p.add_argument("--fingerprint", required=True)
            p.add_argument("--interval", type=int, default=60)
            p.add_argument("--max-wait", type=int, default=600)
            p.add_argument("--deadline", type=int, help="Unix time at which to wake regardless")
            p.add_argument("--wake-when-quiet", type=int, help="wake once quietSeconds reaches this")
    args = parser.parse_args()
    try:
        # Checked before `wait` starts, whose retries would otherwise spend two intervals on it.
        repo_parts(args.repo)
        result = snapshot(args.repo, args.pr, args.since) if args.command == "snapshot" else wait(args)
    except (GhError, KeyError, TypeError, ValueError) as err:
        print(f"pr_watch: {err}", file=sys.stderr)
        return 1
    json.dump(result, sys.stdout, indent=2)
    print()
    return 0


if __name__ == "__main__":
    sys.exit(main())
