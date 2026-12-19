#!/usr/bin/env python3
"""List and extract agent sessions for a repository, and keep the retro ledger.

  retro.py sessions --harness claude|codex [--root DIR] [--limit 10] [--since ISO]
                   [--include-noninteractive]
  retro.py extract --harness claude|codex --out DIR SESSION_FILE [...]
  retro.py ledger-read --file LEDGER [--target PATH]
  retro.py ledger-add --file LEDGER < record.json

`sessions` prints {"total": N, "sessions": [...]}: the interactive sessions
whose working directory is the repository or one of its worktrees, newest
first, at most --limit of them, with "total" counting every match, and the
harness's session store with whether it exists. A session
written to within the last two minutes is marked "active": it is most likely
the one running this command. `extract` writes a compact
skeleton per session (USER turns, BRIEF lines that start a subagent, CALL
lines, and FAILED tool results, each shortened) to DIR and prints what it wrote,
marking a skeleton with no lines "unrecognized". Claude subagent transcripts are
extracted with their parent session. `ledger-add` validates one JSON record, a
decision or a run record ({"cutoffs": {HARNESS: ISO}}), and appends it with
today's date; `ledger-read` prints {"decisions": [...], "cutoffs": {...}}, the
decision records and, per harness, the newest cutoff a run recorded.
"""

import argparse
import json
import re
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

TEXT_LIMIT = 600
CALL_LIMIT = 300
ERROR_LIMIT = 500
STATES = {"accepted", "rejected", "routed", "routed-skipped", "approved-not-applied"}
REQUIRED = {"target", "kind", "state", "sessions"}
ALLOWED = REQUIRED | {"signal", "reason", "title", "fix"}
FIXES = {"remove", "correct", "check", "pointer", "instruction", "tool"}
HARNESSES = ("claude", "codex")
STORES = {"claude": Path.home() / ".claude" / "projects", "codex": Path.home() / ".codex" / "sessions"}
# Codex reports a failed command as `exit_code=1`, as `"exit_code": 1` inside JSON, or as
# "Process exited with code 1"; prose that merely mentions an exit code does not match.
FAILED_OUTPUT = re.compile(r'exit_code\\*"?\s*[=:]\s*[1-9]|Process exited with code [1-9]')
# Text the harness injects into a user turn, not something the user wrote.
INJECTED = ("<system-reminder", "<task-notification", "<command-", "<local-command", "Caveat:")
ACTIVE_SECONDS = 120


def worktree_roots(root):
    proc = subprocess.run(["git", "-C", root, "worktree", "list", "--porcelain"], capture_output=True, text=True)
    roots = [line[9:] for line in proc.stdout.splitlines() if line.startswith("worktree ")]
    return [Path(r).resolve() for r in roots] or [Path(root).resolve()]


def under(path, roots):
    if not path:
        return False
    p = Path(path)
    return any(p == r or r in p.parents for r in roots)


def shorten(text, limit):
    text = " ".join(str(text).split())
    return text if len(text) <= limit else text[:limit] + " …"


def read_jsonl(path):
    with open(path, encoding="utf-8", errors="replace") as handle:
        for line in handle:
            try:
                yield json.loads(line)
            except json.JSONDecodeError:
                continue


def claude_sessions(roots):
    base = STORES["claude"]
    prefixes = [re.sub(r"[^A-Za-z0-9]", "-", str(r)) for r in roots]
    found = []
    for folder in base.iterdir() if base.is_dir() else []:
        if not any(folder.name == p or folder.name.startswith(p + "-") for p in prefixes):
            continue
        for file in folder.glob("*.jsonl"):
            cwd, branch, first, last, entry = None, None, None, None, None
            for record in read_jsonl(file):
                stamp = record.get("timestamp")
                if stamp:
                    first = first or stamp
                    last = stamp
                if record.get("type") in ("user", "assistant") and not cwd:
                    cwd, branch, entry = record.get("cwd"), record.get("gitBranch"), record.get("entrypoint")
            if under(cwd, roots) and first:
                # `claude -p` and SDK runs record an "sdk-…" entrypoint.
                source = "noninteractive" if str(entry or "").startswith("sdk") else "interactive"
                found.append(session_entry(file, file.stem, cwd, branch, first, last, source))
    return found


def codex_sessions(roots):
    base = STORES["codex"]
    found = []
    for file in base.rglob("rollout-*.jsonl") if base.is_dir() else []:
        meta, last = None, None
        for record in read_jsonl(file):
            if meta is None:
                # The first record names the working directory; skip other projects' sessions there.
                meta = (record.get("payload") or {}) if record.get("type") == "session_meta" else {}
                if not under(meta.get("cwd"), roots):
                    break
            last = record.get("timestamp") or last
        if meta and under(meta.get("cwd"), roots):
            # `codex exec` runs, often started by another agent, record source "exec".
            source = "noninteractive" if meta.get("source") == "exec" else "interactive"
            found.append(session_entry(file, meta.get("id"), meta.get("cwd"), (meta.get("git") or {}).get("branch"),
                                       meta.get("timestamp"), last, source))
    return found


def session_entry(file, session_id, cwd, branch, start, end, source):
    stat = file.stat()
    return {"id": session_id, "file": str(file), "cwd": cwd, "branch": branch, "start": start, "end": end,
            "bytes": stat.st_size, "source": source, "active": time.time() - stat.st_mtime < ACTIVE_SECONDS}


def codex_id(file):
    for record in read_jsonl(file):
        if record.get("type") == "session_meta":
            return (record.get("payload") or {}).get("id") or file.stem
        break
    return file.stem


def claude_lines(file, subagent=False):
    # In a subagent transcript, the user turn is the parent agent's brief, not the user.
    label = "BRIEF" if subagent else "USER"
    for record in read_jsonl(file):
        kind = record.get("type")
        if kind not in ("user", "assistant"):
            continue
        injected = record.get("isMeta") or record.get("isCompactSummary")
        content = (record.get("message") or {}).get("content")
        if isinstance(content, str):
            content = [{"type": "text", "text": content}]
        for item in content or []:
            part = item.get("type")
            if part == "text" and kind == "user":
                text = item.get("text", "")
                if not injected and not text.lstrip().startswith(INJECTED):
                    yield f"{label}: {shorten(text, TEXT_LIMIT)}"
            elif part == "tool_use":
                yield f"CALL {item.get('name')}: {shorten(json.dumps(item.get('input'), ensure_ascii=False), CALL_LIMIT)}"
            elif part == "tool_result" and item.get("is_error"):
                yield f"FAILED: {shorten(item.get('content'), ERROR_LIMIT)}"


def codex_lines(file):
    for record in read_jsonl(file):
        if record.get("type") != "response_item":
            continue
        item = record.get("payload") or {}
        part = item.get("type")
        if part == "message" and item.get("role") == "user":
            texts = [c.get("text", "") for c in item.get("content") or [] if isinstance(c, dict)]
            text = " ".join(texts)
            # Codex injects instructions and environment context as user messages; skip those.
            if text and not text.lstrip().startswith(("<environment_context", "<user_instructions", "# AGENTS.md")):
                yield f"USER: {shorten(text, TEXT_LIMIT)}"
        elif part in ("function_call", "custom_tool_call"):
            yield f"CALL {item.get('name')}: {shorten(item.get('arguments') or item.get('input'), CALL_LIMIT)}"
        elif part in ("function_call_output", "custom_tool_call_output"):
            output = item.get("output")
            if not isinstance(output, str):
                output = json.dumps(output, ensure_ascii=False)
            if FAILED_OUTPUT.search(output):
                yield f"FAILED: {shorten(output, ERROR_LIMIT)}"


def extract(harness, out, files):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    written = []
    for name in files:
        file = Path(name)
        parts = [file]
        if harness == "claude":
            parts += sorted((file.parent / file.stem / "subagents").glob("*.jsonl"))
        lines = []
        for part in parts:
            if part != file:
                lines.append(f"--- subagent {part.stem} ---")
            lines += list(claude_lines(part, part != file) if harness == "claude" else codex_lines(part))
        session_id = file.stem if harness == "claude" else codex_id(file)
        target = out / f"{session_id}.skeleton.txt"
        target.write_text("\n".join(lines) + "\n", encoding="utf-8")
        written.append({"session": session_id, "skeleton": str(target), "lines": len(lines),
                        "failed": sum(1 for line in lines if line.startswith("FAILED")), "unrecognized": not lines})
    return written


def run_record(record):
    cutoffs = record["cutoffs"]
    if record.keys() != {"cutoffs"} or not isinstance(cutoffs, dict) or not cutoffs:
        raise ValueError('a run record is {"cutoffs": {HARNESS: ISO time}} and nothing else')
    for harness, stamp in cutoffs.items():
        if harness not in HARNESSES:
            raise ValueError(f"cutoff harness must be one of {list(HARNESSES)}")
        try:
            when = datetime.fromisoformat(str(stamp).replace("Z", "+00:00"))
        except ValueError:
            raise ValueError(f"cutoff for {harness} is not an ISO time: {stamp!r}") from None
        if when.tzinfo is None:
            raise ValueError(f"cutoff for {harness} needs a time zone: {stamp!r}")
    return record


def ledger_add(path, record):
    if not isinstance(record, dict):
        raise ValueError("the record must be a JSON object")
    if "cutoffs" in record:
        return append_record(path, run_record(record))
    missing = REQUIRED - record.keys()
    extra = record.keys() - ALLOWED
    if missing or extra:
        raise ValueError(f"missing fields {sorted(missing)}, unknown fields {sorted(extra)}")
    if record["state"] not in STATES:
        raise ValueError(f"state must be one of {sorted(STATES)}")
    if not isinstance(record["sessions"], list):
        raise ValueError("sessions must be a list of session ids")
    if record["state"] in ("accepted", "routed") and not record.get("signal"):
        raise ValueError("accepted and routed records need a signal")
    if record["state"] not in ("accepted", "routed") and not record.get("reason"):
        raise ValueError("this state needs a reason")
    if "fix" in record and record["fix"] not in FIXES:
        raise ValueError(f"fix must be one of {sorted(FIXES)}")
    return append_record(path, record)


def append_record(path, record):
    record = {"date": datetime.now(timezone.utc).strftime("%Y-%m-%d"), **record}
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a", encoding="utf-8") as handle:
        handle.write(json.dumps(record, ensure_ascii=False) + "\n")
    return record


def ledger_read(path, target):
    records = list(read_jsonl(path)) if Path(path).exists() else []
    for record in records:
        if not isinstance(record, dict):
            print(f"{path}: skipping a line that is not a JSON object: {record!r}", file=sys.stderr)
    records = [r for r in records if isinstance(r, dict)]
    cutoffs = {}
    for record in records:
        if "cutoffs" not in record:
            continue
        if not isinstance(record["cutoffs"], dict):
            print(f"{path}: skipping a run record whose cutoffs is not an object: {record['cutoffs']!r}", file=sys.stderr)
            continue
        for harness, stamp in record["cutoffs"].items():
            # Compare as times, so a run over an older span never moves a cutoff back.
            try:
                when = datetime.fromisoformat(str(stamp).replace("Z", "+00:00"))
            except ValueError:
                when = None
            if when is None or when.tzinfo is None:
                print(f"{path}: skipping the {harness} cutoff {stamp!r}, which is not an ISO time with a time zone",
                      file=sys.stderr)
                continue
            if harness not in cutoffs or when > cutoffs[harness][0]:
                cutoffs[harness] = (when, stamp)
    decisions = [r for r in records if "cutoffs" not in r and (not target or r.get("target") == target)]
    return {"decisions": decisions, "cutoffs": {h: stamp for h, (_, stamp) in cutoffs.items()}}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("sessions")
    p.add_argument("--harness", choices=HARNESSES, required=True)
    p.add_argument("--root", default=".")
    p.add_argument("--limit", type=int, default=10)
    p.add_argument("--since", help="ISO time; only sessions that ended after it")
    p.add_argument("--include-noninteractive", action="store_true",
                   help="also list `claude -p`, SDK, and `codex exec` runs")
    p = sub.add_parser("extract")
    p.add_argument("--harness", choices=HARNESSES, required=True)
    p.add_argument("--out", required=True)
    p.add_argument("files", nargs="+")
    p = sub.add_parser("ledger-read")
    p.add_argument("--file", required=True)
    p.add_argument("--target")
    p = sub.add_parser("ledger-add")
    p.add_argument("--file", required=True)
    args = parser.parse_args()
    try:
        if args.command == "sessions":
            roots = worktree_roots(args.root)
            found = (claude_sessions if args.harness == "claude" else codex_sessions)(roots)
            if not args.include_noninteractive:
                found = [s for s in found if s["source"] == "interactive"]
            if args.since:
                found = [s for s in found if (s["end"] or "") > args.since]
            found.sort(key=lambda s: s["end"] or "", reverse=True)
            store = STORES[args.harness]
            result = {"store": str(store), "store_exists": store.is_dir(), "total": len(found),
                      "sessions": found[: args.limit]}
        elif args.command == "extract":
            result = extract(args.harness, args.out, args.files)
        elif args.command == "ledger-read":
            result = ledger_read(args.file, args.target)
        else:
            result = ledger_add(args.file, json.load(sys.stdin))
    except (OSError, ValueError) as err:
        print(f"retro: {err}", file=sys.stderr)
        return 1
    json.dump(result, sys.stdout, indent=2, ensure_ascii=False)
    print()
    return 0


if __name__ == "__main__":
    sys.exit(main())
