#!/usr/bin/env bash
# Daily-Dev compact reminder: SessionStart hook, registered with the matcher
# "compact" so it runs right after Codex compacts the conversation.
# Adds a short reminder to the model's context: compaction can drop the active
# plan, so restore it with update_plan from the summary before continuing.
# Codex keeps no plan state a hook can read, so the reminder is the same every
# time. Fails open: without jq it prints nothing.

set -uo pipefail

command -v jq >/dev/null 2>&1 || exit 0

jq -n '{hookSpecificOutput: {hookEventName: "SessionStart",
  additionalContext: "Daily-Dev reminder: the conversation was just compacted. If you were working through a multi-step workflow, call update_plan to restore its remaining steps from the summary, with the step in progress marked in_progress, then continue with that step."}}'
