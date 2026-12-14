#!/usr/bin/env bash
# Daily-Dev task continuation: Stop hook.
# When the agent ends its turn while the session's task list still has pending
# or in-progress tasks, blocks the stop once (exit 2) and tells the agent to
# continue with the next task. This backs up the "Then use the TaskList tool
# and proceed to any remaining task" line that Daily-Dev child skills end with.
#
# Reads the task files Claude Code keeps in <config dir>/tasks/<session_id>/,
# one JSON file per task. That layout is not a documented interface, so the hook
# fails open: if anything is missing or unexpected, it lets the turn end. It
# never blocks twice in a row (stop_hook_active), so it cannot loop.

set -uo pipefail

command -v jq >/dev/null 2>&1 || exit 0
INPUT=$(cat)

[ "$(jq -r '.stop_hook_active // false' <<<"$INPUT" 2>/dev/null)" = "false" ] || exit 0
SESSION=$(jq -r '.session_id // empty' <<<"$INPUT" 2>/dev/null) || exit 0
[[ "$SESSION" =~ ^[A-Za-z0-9_-]+$ ]] || exit 0

DIR="${CLAUDE_CONFIG_DIR:-$HOME/.claude}/tasks/$SESSION"
compgen -G "$DIR/*.json" >/dev/null || exit 0

OPEN=$(jq -cs '[.[] | objects | select(.status == "pending" or .status == "in_progress") | (.subject // "untitled" | tostring)]' "$DIR"/*.json 2>/dev/null) || exit 0
COUNT=$(jq 'length' <<<"$OPEN" 2>/dev/null) || exit 0
[ "${COUNT:-0}" -gt 0 ] || exit 0

LIST=$(jq -r '.[0:5] | map("- " + .) | join("\n")' <<<"$OPEN" 2>/dev/null) || exit 0
[ "$COUNT" -gt 5 ] && LIST="$LIST
- and $((COUNT - 5)) more"

cat >&2 <<EOF
Daily-Dev task continuation: $COUNT task(s) in this session are still open:
$LIST
Use the TaskList tool and proceed to the next open task. If a task no longer applies, mark it deleted with TaskUpdate; if it needs the user's decision, ask the user. Then end the turn.
EOF
exit 2
