#!/usr/bin/env python3
"""Snapshot a GitHub pull request, or block until its state changes.

  pr_watch.py snapshot --repo OWNER/REPO --pr N [--since ISO]
  pr_watch.py wait --repo OWNER/REPO --pr N --fingerprint F [--since ISO]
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
import subprocess
import sys
import time
from datetime import datetime, timezone

PR_FIELDS = (
    "number,url,state,isDraft,headRefOid,headRefName,baseRefName,mergeable,"
    "mergeStateStatus,reviewDecision,statusCheckRollup,reviews,comments,commits"
)
FAILING = {"FAILURE", "TIMED_OUT", "CANCELLED", "ACTION_REQUIRED", "STARTUP_FAILURE", "ERROR", "STALE"}
PASSING = {"SUCCESS", "NEUTRAL", "SKIPPED"}

THREADS_QUERY = """
query($owner: String!, $repo: String!, $pr: Int!, $after: String) {
  viewer { login }
  repository(owner: $owner, name: $repo) {
    pullRequest(number: $pr) {
      reactions(first: 100) { nodes { content user { login } } }
      reviewThreads(first: 100, after: $after) {
        pageInfo { hasNextPage endCursor }
        nodes {
          id isResolved isOutdated path
          comments(last: 1) { nodes { author { login } createdAt url } }
        }
      }
    }
  }
}
"""


class GhError(Exception):
    pass


def gh(args):
    try:
        proc = subprocess.run(["gh", *args], capture_output=True, text=True)
    except OSError as err:
        raise GhError(f"cannot run gh: {err}") from err
    if proc.returncode != 0:
        raise GhError(f"gh {' '.join(args[:3])} failed: {proc.stderr.strip()}")
    return json.loads(proc.stdout)


def parse_time(value):
    if not value:
        return None
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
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


def fetch_threads(owner, repo, number):
    threads, after, viewer, reactions = [], None, "", []
    while True:
        args = ["api", "graphql", "-F", f"owner={owner}", "-F", f"repo={repo}",
                "-F", f"pr={number}", "-f", f"query={THREADS_QUERY}"]
        if after:
            args += ["-F", f"after={after}"]
        data = gh(args)["data"]
        viewer = data["viewer"]["login"]
        pull = data["repository"]["pullRequest"]
        reactions = pull["reactions"]["nodes"]
        page = pull["reviewThreads"]
        threads += page["nodes"]
        if not page["pageInfo"]["hasNextPage"]:
            return viewer, threads, reactions
        after = page["pageInfo"]["endCursor"]


def snapshot(repo, number, since):
    owner, name = repo.split("/", 1)
    pr = gh(["pr", "view", str(number), "-R", repo, "--json", PR_FIELDS])
    viewer, threads, reactions = fetch_threads(owner, name, number)
    head = pr["headRefOid"]
    since_time = parse_time(since)
    activity = []

    # A workflow that ran again on the same head lists the check once per run; keep the newest.
    latest_check = {}
    for check in (normalize_check(c) for c in pr.get("statusCheckRollup") or []):
        key = (check["workflow"], check["name"])
        if key not in latest_check or (check["startedAt"] or "") >= (latest_check[key]["startedAt"] or ""):
            latest_check[key] = check
    checks = list(latest_check.values())
    # A running check is activity too, so the PR never counts as quiet while CI runs.
    activity += [parse_time(c["completedAt"] or c["startedAt"]) for c in checks]

    unresolved = []
    for t in threads:
        last = (t["comments"]["nodes"] or [{}])[-1]
        activity.append(parse_time(last.get("createdAt")))
        if not t["isResolved"]:
            unresolved.append({
                "id": t["id"], "path": t["path"], "isOutdated": t["isOutdated"],
                "lastAuthor": login(last.get("author")), "lastAt": last.get("createdAt"),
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
        if author != viewer and has_content and (since_time is None or submitted > since_time):
            new_feedback.append({"kind": "review", "author": author, "at": r.get("submittedAt"),
                                 "state": r.get("state")})

    comment_keys = []
    for c in pr.get("comments") or []:
        comment_keys.append((login(c.get("author")), c.get("createdAt")))
        created = parse_time(c.get("createdAt"))
        activity.append(created)
        author = login(c.get("author"))
        if author != viewer and (c.get("body") or "").strip() and (since_time is None or created > since_time):
            new_feedback.append({"kind": "comment", "author": author, "at": c.get("createdAt"),
                                 "url": c.get("url")})

    for t in unresolved:
        at = parse_time(t["lastAt"])
        if t["lastAuthor"] != viewer and (since_time is None or (at and at > since_time)):
            new_feedback.append({"kind": "thread", "author": t["lastAuthor"], "at": t["lastAt"],
                                 "url": t["url"]})

    commits = pr.get("commits") or []
    if commits:
        activity.append(parse_time(commits[-1].get("committedDate")))

    activity = [a for a in activity if a]
    last_activity = max(activity) if activity else None
    now = datetime.now(timezone.utc)
    eyes = sorted({login(r.get("user")) for r in reactions if r.get("content") == "EYES"} - {"", viewer})
    reviews = sorted(latest_review.values(), key=lambda r: r["author"])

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
        "checks": checks,
        "checksTerminal": all(c["state"] != "PENDING" for c in checks),
        "failingChecks": [c for c in checks if c["state"] in FAILING],
        "unresolvedThreads": unresolved,
        "reviews": reviews,
        "reviewersNotOnHead": [r["author"] for r in reviews if not r["onHead"] and r["author"] != viewer],
        "eyesReactions": eyes,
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
        "checks": sorted((c["name"] or "", c["state"]) for c in snap["checks"]),
        "threads": sorted((t["id"], t["lastAt"] or "") for t in snap["unresolvedThreads"]),
        "reviews": [(r["author"], r["state"], r["submittedAt"]) for r in snap["reviews"]],
        "comments": sorted((a or "", t or "") for a, t in comment_keys),
        "eyes": snap["eyesReactions"],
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
        p.add_argument("--repo", required=True, help="OWNER/REPO of the pull request's base repository")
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
        result = snapshot(args.repo, args.pr, args.since) if args.command == "snapshot" else wait(args)
    except (GhError, KeyError, TypeError, ValueError) as err:
        print(f"pr_watch: {err}", file=sys.stderr)
        return 1
    json.dump(result, sys.stdout, indent=2)
    print()
    return 0


if __name__ == "__main__":
    sys.exit(main())
