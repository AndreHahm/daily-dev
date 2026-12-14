#!/usr/bin/env bash
# Daily-Dev compact reminder: SessionStart hook, registered with the matcher
# "compact" so it runs right after Claude Code compacts the conversation.
# When the session's task list still has pending or in-progress tasks, adds
# them to the model's context, so the next step after compaction is to
# continue the task list rather than to treat the summary as the whole job.
#
# Reads the task files Claude Code keeps in <config dir>/tasks/<session_id>/,
# one JSON file per task. That layout is not a documented interface, so the
# hook fails open: if anything is missing or unexpected, it prints nothing.

set -uo pipefail

command -v jq >/dev/null 2>&1 || exit 0
INPUT=$(cat)

SESSION=$(jq -r '.session_id // empty' <<<"$INPUT" 2>/dev/null) || exit 0
[[ "$SESSION" =~ ^[A-Za-z0-9_-]+$ ]] || exit 0

DIR="${CLAUDE_CONFIG_DIR:-$HOME/.claude}/tasks/$SESSION"
compgen -G "$DIR/*.json" >/dev/null || exit 0

OPEN=$(jq -cs '[.[] | objects | select(.status == "pending" or .status == "in_progress") | ((.status | sub("_"; "-")) + ": " + (.subject // "untitled" | tostring))]' "$DIR"/*.json 2>/dev/null) || exit 0
COUNT=$(jq 'length' <<<"$OPEN" 2>/dev/null) || exit 0
[ "${COUNT:-0}" -gt 0 ] || exit 0

jq -n --argjson open "$OPEN" --argjson count "$COUNT" '{hookSpecificOutput: {hookEventName: "SessionStart",
  additionalContext: ("Daily-Dev: the conversation was just compacted. The session task list still has \($count) open task(s), which the TaskList tool shows in full:\n" + ($open[0:10] | map("- " + .) | join("\n")))}}' 2>/dev/null || exit 0
