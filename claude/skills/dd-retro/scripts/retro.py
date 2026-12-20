#!/usr/bin/env python3
"""List and extract agent sessions for a repository, and keep the retro ledger.

  retro.py sessions --harness claude|codex [--root DIR] [--limit 10] [--since ISO]
                   [--include-noninteractive] [--self]
  retro.py extract --harness claude|codex --out DIR SESSION_FILE [...]
  retro.py ledger-read --file LEDGER [--target PATH]
  retro.py ledger-add --file LEDGER < record.json

`sessions` prints {"total": N, "sessions": [...]}: the interactive sessions
whose recorded working directory is the repository or one of its worktrees,
newest first, at most --limit of them, with "total" counting every match, and
the harness's session store (under $CLAUDE_CONFIG_DIR or $CODEX_HOME when set)
with whether it exists, "compressed_skipped", the compressed rollouts in the
store (any repository) that could not be checked because this Python has no
zstd decoder, and "unreadable", the files in the store that failed to decode.
A session written to within the last two minutes is marked "active". With
--self (the listed harness is the one running this command), "current" names the
session this run is in, and that session is marked "current": the one whose id
the harness exposes ($CLAUDE_CODE_SESSION_ID, or $CODEX_THREAD_ID with a spawned
thread mapped to its root session), or, when it exposes none, the only active
session whose recorded working directory is --root; "current" is null when
none or several qualify. `extract` writes a compact
skeleton per session (USER turns, BRIEF lines that start a subagent, CALL
lines, and FAILED tool results, each shortened) to DIR and prints
{"skeletons": [...], "skipped": [...]}, marking a skeleton with no lines
"unrecognized" and listing each session or subagent file it could not read.
Subagent transcripts (Claude's, and Codex rollouts spawned by another thread)
are extracted with their parent session rather than listed as sessions of their
own; for Codex it also prints the store's "compressed_skipped" and "unreadable",
rollouts that could hold a spawned thread but could not be checked. `ledger-add` validates one JSON record, a
decision or a run record ({"cutoffs": {HARNESS: ISO}}), and appends it with
today's date; `ledger-read` prints {"decisions": [...], "cutoffs": {...}}, the
decision records and, per harness, the newest cutoff a run recorded. The ledger
is created owner-only (file 0600, a new folder 0700), and `ledger-add` refuses a
ledger that is a symlink, not a regular file, or owned by another user.
"""

import argparse
import errno
import json
import os
import re
import stat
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
FIXES = {"remove", "consolidate", "correct", "check", "pointer", "instruction", "tool"}
HARNESSES = ("claude", "codex")
STORES = {"claude": Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude").expanduser() / "projects",
          "codex": Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex").expanduser() / "sessions"}
try:
    from compression import zstd  # Python 3.14 and later
except ImportError:
    zstd = None
# A truncated compressed file raises EOFError; a corrupt one raises ZstdError.
DECODE_ERRORS = (EOFError, zstd.ZstdError) if zstd else (EOFError,)
# Codex reports a failed command as `exit_code=1`, as `"exit_code": 1` inside JSON, or as
# "Process exited with code 1"; prose that merely mentions an exit code does not match.
FAILED_OUTPUT = re.compile(r'exit_code\\*"?\s*[=:]\s*[1-9]|Process exited with code [1-9]')
# Text the harness injects into a user turn, not something the user wrote.
INJECTED = ("<system-reminder", "<task-notification", "<command-", "<local-command", "Caveat:")
ACTIVE_SECONDS = 120
# The variable each harness sets to its session id in the commands an agent runs (Claude Code 2.1.325 sets
# CLAUDE_CODE_SESSION_ID, the transcript's file name; codex-cli 0.173.0 sets CODEX_THREAD_ID, the rollout's
# session_meta id; both checked 2026-12-20). A child process inherits the other harness's variable, so only
# the listed harness's own variable counts, and only with --self.
SESSION_ID_VARS = {"claude": "CLAUDE_CODE_SESSION_ID", "codex": "CODEX_THREAD_ID"}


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


class Unreadable(Exception):
    """A session file this Python cannot decode; callers skip it and report it."""


def read_jsonl(path, objects_only=True):
    if str(path).endswith(".zst") and zstd is None:
        raise Unreadable("compressed; reading it needs Python 3.14 or later")
    try:
        if str(path).endswith(".zst"):
            handle = zstd.open(path, "rt", encoding="utf-8", errors="replace")
        else:
            handle = open(path, encoding="utf-8", errors="replace")
        with handle:
            for line in handle:
                try:
                    record = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if isinstance(record, dict) or not objects_only:
                    yield record
    except DECODE_ERRORS as err:
        raise Unreadable(f"could not decode: {err}") from None
    except FileNotFoundError:
        # The harness can remove a session file between listing and reading, as Codex does when it
        # replaces a rollout with its compressed copy.
        raise Unreadable("removed while it was being read") from None


def claude_folder(path):
    """The project folder name Claude Code uses for a working directory."""
    return re.sub(r"[^A-Za-z0-9]", "-", str(path))


def claude_sessions(roots):
    # Match on each session's recorded cwd: the folder name replaces every character other than a
    # letter or digit with "-", so different paths can share a folder name or prefix. A resumed or
    # forked session can open with history recorded in another directory, and Claude Code stores it
    # in the folder of the directory it now runs in, so a file in a root's own folder is read until a
    # record's cwd matches; elsewhere the first recorded cwd decides.
    base = STORES["claude"]
    own = {claude_folder(root) for root in roots}
    found, unreadable = [], 0
    for folder in base.iterdir() if base.is_dir() else []:
        for file in folder.glob("*.jsonl"):
            cwd, branch, first, last, entry, seen_cwd = None, None, None, None, None, False
            try:
                for record in read_jsonl(file):
                    stamp = record.get("timestamp")
                    if stamp:
                        first = first or stamp
                        last = stamp
                    if record.get("type") in ("user", "assistant") and not cwd:
                        if under(record.get("cwd"), roots):
                            cwd, branch, entry = record.get("cwd"), record.get("gitBranch"), record.get("entrypoint")
                        elif not seen_cwd and folder.name not in own:
                            break
                        seen_cwd = True
                if cwd and first:
                    # `claude -p` and SDK runs record an "sdk-…" entrypoint.
                    source = "noninteractive" if str(entry or "").startswith("sdk") else "interactive"
                    found.append(session_entry(file, file.stem, cwd, branch, first, last, source))
            except Unreadable:
                unreadable += 1
    return found, {"compressed_skipped": 0, "unreadable": unreadable}


def codex_rollouts():
    """The readable rollouts in the store, and how many compressed ones there is no decoder for."""
    base = STORES["codex"]
    if not base.is_dir():
        return [], 0
    files = list(base.rglob("rollout-*.jsonl"))
    # Codex publishes a compressed or decompressed copy before removing the other, so one session can
    # briefly sit in both forms, or stay so when the removal fails; like Codex, read the plain file then
    # (codex-cli 0.173.0, codex-rs/rollout/src/compression.rs at rust-v0.173.0, checked 2026-12-20).
    plain = {str(file) for file in files}
    compressed = [file for file in base.rglob("rollout-*.jsonl.zst") if str(file)[:-4] not in plain]
    if zstd is None:
        return files, len(compressed)
    return files + compressed, 0


def codex_parent(meta):
    # A rollout spawned by another thread records source.subagent.thread_spawn.parent_thread_id.
    source = meta.get("source")
    spawn = ((source.get("subagent") or {}) if isinstance(source, dict) else {}).get("thread_spawn")
    parent = spawn.get("parent_thread_id") if isinstance(spawn, dict) else None
    return parent if isinstance(parent, str) and parent else None


def codex_meta(file):
    for record in read_jsonl(file):
        return (record.get("payload") or {}) if record.get("type") == "session_meta" else {}
    return {}


def codex_scan(file, roots):
    """(session_meta payload, last timestamp) of a rollout, stopping early when it ran elsewhere."""
    meta, last = None, None
    for record in read_jsonl(file):
        if meta is None:
            # The first record names the working directory; skip other projects' sessions there.
            meta = (record.get("payload") or {}) if record.get("type") == "session_meta" else {}
            if not under(meta.get("cwd"), roots):
                break
        last = record.get("timestamp") or last
    return meta, last


def codex_sessions(roots):
    found, unreadable, by_id = [], 0, {}
    files, compressed = codex_rollouts()
    for file in files:
        try:
            try:
                meta, last = codex_scan(file, roots)
            except Unreadable:
                # A plain rollout removed mid-scan was usually replaced by its compressed copy.
                sibling = Path(f"{file}.zst")
                if str(file).endswith(".zst") or zstd is None or not sibling.exists():
                    raise
                file = sibling
                meta, last = codex_scan(file, roots)
            if not (meta and under(meta.get("cwd"), roots) and not codex_parent(meta)):
                continue
            # `codex exec` runs, often started by another agent, record source "exec"; a subagent
            # the harness started on its own (no parent thread) records a "subagent" source object.
            source = meta.get("source")
            source = "noninteractive" if source == "exec" or isinstance(source, dict) else "interactive"
            entry = session_entry(file, meta.get("id"), meta.get("cwd"), (meta.get("git") or {}).get("branch"),
                                  meta.get("timestamp"), last, source)
        except Unreadable:
            unreadable += 1
            continue
        # List each session id once, even when two rollout files record it: keep the copy that ran
        # longest, then the larger one, so a stale or partial copy never wins.
        known = by_id.get(meta.get("id")) if meta.get("id") else None
        if known is None:
            if meta.get("id"):
                by_id[meta["id"]] = len(found)
            found.append(entry)
        elif (entry["end"] or "", entry["bytes"]) > (found[known]["end"] or "", found[known]["bytes"]):
            found[known] = entry
    return found, {"compressed_skipped": compressed, "unreadable": unreadable}


def session_entry(file, session_id, cwd, branch, start, end, source):
    try:
        info = file.stat()
    except FileNotFoundError:
        raise Unreadable("removed while it was being read") from None
    return {"id": session_id, "file": str(file), "cwd": cwd, "branch": branch, "start": start, "end": end,
            "bytes": info.st_size, "source": source, "active": time.time() - info.st_mtime < ACTIVE_SECONDS}


def current_session(harness, found, start_dir):
    """The id of the session this run is in, and how it was found, or (None, why)."""
    exposed = os.environ.get(SESSION_ID_VARS[harness])
    if exposed:
        if harness == "codex":
            # A spawned thread's id names a rollout that is not listed; walk up to its root session.
            parents = {child: parent for parent, kids in codex_index()[0].items() for _, child, _ in kids}
            seen = set()
            while exposed in parents and exposed not in seen:
                seen.add(exposed)
                exposed = parents[exposed]
        if any(s["id"] == exposed for s in found):
            return exposed, "session id"
        return None, "the exposed session id matches no session listed for this repository"
    start = Path(start_dir).resolve()
    live = [s for s in found if s["active"] and s["cwd"] and Path(s["cwd"]).resolve() == start]
    if len(live) == 1:
        return live[0]["id"], "working directory"
    return None, "several live sessions share this working directory" if live else "no live session in this working directory"


def codex_id(file):
    return codex_meta(file).get("id") or file.stem


def codex_index():
    """Spawned rollouts by parent thread id, plus counts of the store's rollouts that could not be checked."""
    by_parent, unreadable, best = {}, 0, {}
    files, compressed = codex_rollouts()
    for file in files:
        try:
            meta = codex_meta(file)
            info = file.stat()
        except (Unreadable, FileNotFoundError):
            unreadable += 1
            continue
        parent = codex_parent(meta)
        if not parent:
            continue
        entry = (meta.get("timestamp") or "", meta.get("id") or "", file)
        if not meta.get("id"):
            by_parent.setdefault(parent, []).append(entry)
            continue
        # When two rollout files record one spawned thread, keep the larger copy, then the newer one,
        # so a stale or partial copy is never extracted. Size stands in for length here, since reading
        # every rollout to its end would make this index read the whole store.
        rank = (info.st_size, info.st_mtime)
        if meta["id"] not in best or rank > best[meta["id"]][0]:
            best[meta["id"]] = (rank, parent, entry)
    for _, parent, entry in best.values():
        by_parent.setdefault(parent, []).append(entry)
    return by_parent, {"compressed_skipped": compressed, "unreadable": unreadable}


def codex_children(session_id, by_parent):
    """(rollout, its id, parent id) for each rollout spawned from this thread, and from those in turn."""
    children, queue, seen = [], [session_id], {session_id}
    while queue:
        parent = queue.pop(0)
        for _, child_id, file in sorted(by_parent.get(parent, [])):
            if child_id in seen:
                continue
            seen.add(child_id)
            children.append((file, child_id, parent))
            queue.append(child_id)
    return children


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
    """(kind, line) pairs: kind "event" for a line from an event record, "response" for one from a response item."""
    for record in read_jsonl(file):
        item = record.get("payload") or {}
        if record.get("type") == "event_msg" and item.get("type") == "item_completed":
            # An MCP tool call's failure shows only on its completed item, not in the response items.
            call = item.get("item") or {}
            if call.get("type") == "McpToolCall" and (call.get("status") == "failed" or call.get("error")):
                detail = call.get("error") or call.get("result") or ""
                if not isinstance(detail, str):
                    detail = json.dumps(detail, ensure_ascii=False)
                yield "event", f"FAILED: mcp {call.get('server')}.{call.get('tool')}: {shorten(detail, ERROR_LIMIT)}"
            continue
        if record.get("type") != "response_item":
            continue
        part = item.get("type")
        if part == "message" and item.get("role") == "user":
            texts = [c.get("text", "") for c in item.get("content") or [] if isinstance(c, dict)]
            text = " ".join(texts)
            # Codex injects instructions and environment context as user messages; skip those.
            if text and not text.lstrip().startswith(("<environment_context", "<user_instructions", "# AGENTS.md")):
                yield "response", f"USER: {shorten(text, TEXT_LIMIT)}"
        elif part in ("function_call", "custom_tool_call"):
            yield "response", f"CALL {item.get('name')}: {shorten(item.get('arguments') or item.get('input'), CALL_LIMIT)}"
        elif part in ("function_call_output", "custom_tool_call_output"):
            output = item.get("output")
            if not isinstance(output, str):
                output = json.dumps(output, ensure_ascii=False)
            if FAILED_OUTPUT.search(output):
                yield "response", f"FAILED: {shorten(output, ERROR_LIMIT)}"


def inherited_prefix(child, parent):
    """How many of the child's leading entries repeat the parent's history, matching exact duplicates only.

    A parent's event-derived lines may be missing from the child's copy, so they are stepped over
    rather than ending the match."""
    i = j = 0
    while i < len(child) and j < len(parent):
        if child[i] == parent[j]:
            i, j = i + 1, j + 1
        elif parent[j][0] == "event":
            j += 1
        else:
            break
    return i


def extract(harness, out, files):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    written, skipped = [], []
    result = {"skeletons": written, "skipped": skipped}
    if harness == "codex":
        by_parent, counts = codex_index()
        result.update(counts)
    for name in files:
        file = Path(name)
        try:
            if harness == "claude":
                session_id = file.stem
                lines = list(claude_lines(file))
                for part in sorted((file.parent / file.stem / "subagents").glob("*.jsonl")):
                    lines.append(f"--- subagent {part.stem} ---")
                    lines += list(claude_lines(part, True))
            else:
                session_id = codex_id(file)
                full = {session_id: list(codex_lines(file))}
                lines = [line for _, line in full[session_id]]
        except Unreadable as err:
            skipped.append({"file": str(file), "reason": str(err)})
            continue
        if harness == "codex":
            for part, child_id, parent in codex_children(session_id, by_parent):
                try:
                    full[child_id] = list(codex_lines(part))
                except Unreadable as err:
                    skipped.append({"file": str(part), "session": session_id, "reason": str(err)})
                    continue
                # A spawned rollout can open with the history it inherited from its parent; skip the
                # entries that repeat the parent's so they are not counted twice.
                skip = inherited_prefix(full[child_id], full.get(parent, []))
                lines.append(f"--- subagent {child_id or part.stem} ---")
                # The spawned thread's user turns are the parent agent's brief, not the user.
                lines += ["BRIEF:" + line[5:] if line.startswith("USER:") else line for _, line in full[child_id][skip:]]
        target = out / f"{session_id}.skeleton.txt"
        target.write_text("\n".join(lines) + "\n", encoding="utf-8")
        written.append({"session": session_id, "skeleton": str(target), "lines": len(lines),
                        "failed": sum(1 for line in lines if line.startswith("FAILED")), "unrecognized": not lines})
    return result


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
    # The ledger cites sessions and can hold personal data: keep it owner-only, and never write through a
    # link or into a file someone else owns.
    record = {"date": datetime.now(timezone.utc).strftime("%Y-%m-%d"), **record}
    path = Path(path)
    if not path.parent.exists():
        path.parent.mkdir(mode=0o700, parents=True)
    if path.is_symlink():
        raise ValueError(f"{path} is a symlink; refusing to append through it")
    if path.exists() and not path.is_file():
        raise ValueError(f"{path} is not a regular file; refusing to append to it")
    fd = os.open(path, os.O_WRONLY | os.O_APPEND | os.O_CREAT | getattr(os, "O_NOFOLLOW", 0), 0o600)
    with os.fdopen(fd, "a", encoding="utf-8") as handle:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode):
            raise ValueError(f"{path} is not a regular file; refusing to append to it")
        if hasattr(os, "getuid") and info.st_uid != os.getuid():
            raise ValueError(f"{path} belongs to another user; refusing to append to it")
        if stat.S_IMODE(info.st_mode) & 0o077 and hasattr(os, "fchmod"):
            os.fchmod(fd, 0o600)
        handle.write(json.dumps(record, ensure_ascii=False) + "\n")
    return record


def ledger_read(path, target):
    records = list(read_jsonl(path, objects_only=False)) if Path(path).exists() else []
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
    p.add_argument("--self", action="store_true",
                   help="the listed harness is the one running this command: identify the current session")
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
            found, counts = (claude_sessions if args.harness == "claude" else codex_sessions)(roots)
            current, current_by = current_session(args.harness, found, args.root) if args.self else (None, None)
            for s in found:
                s["current"] = current is not None and s["id"] == current
            if not args.include_noninteractive:
                found = [s for s in found if s["source"] == "interactive"]
            if args.since:
                found = [s for s in found if (s["end"] or "") > args.since]
            found.sort(key=lambda s: s["end"] or "", reverse=True)
            store = STORES[args.harness]
            result = {"store": str(store), "store_exists": store.is_dir(), "total": len(found), **counts,
                      "current": current, "current_by": current_by, "sessions": found[: args.limit]}
        elif args.command == "extract":
            result = extract(args.harness, args.out, args.files)
        elif args.command == "ledger-read":
            result = ledger_read(args.file, args.target)
        else:
            result = ledger_add(args.file, json.load(sys.stdin))
    except OSError as err:
        # Only a ledger write that the sandbox or permissions block is reported as not writable from here.
        unwritable = isinstance(err, PermissionError) or err.errno == errno.EROFS
        prefix = "not writable from here: " if args.command == "ledger-add" and unwritable else ""
        print(f"retro: {prefix}{err}", file=sys.stderr)
        return 1
    except ValueError as err:
        print(f"retro: {err}", file=sys.stderr)
        return 1
    json.dump(result, sys.stdout, indent=2, ensure_ascii=False)
    print()
    return 0


if __name__ == "__main__":
    sys.exit(main())
