#!/usr/bin/env bash
# Tests the hook scripts and presets that Daily-Dev ships, in both editions.
# Usage: scripts/test-dd-hooks.sh   (from anywhere; needs bash, jq, sed)
# Exits non-zero when any check fails.

# Test commands hold literal $VARs (SC2016); ok never fails, so A && ok || fail
# is safe (SC2015); checks read $? right after the command under test (SC2181).
# shellcheck disable=SC2015,SC2016,SC2181

set -uo pipefail

ROOT=$(cd "$(dirname "$0")/.." && pwd)
PASS=0
FAIL=0

ok()   { PASS=$((PASS + 1)); }
fail() { FAIL=$((FAIL + 1)); echo "FAIL: $*"; }

pre_input() { jq -cn --arg c "$1" '{hook_event_name: "PreToolUse", tool_name: "Bash", tool_input: {command: $c}}'; }
post_input() { jq -cn --arg o "$1" '{hook_event_name: "PostToolUse", tool_name: "Bash", tool_input: {command: "x"}, tool_response: {stdout: $o, stderr: "", interrupted: false}}'; }

# --- Secret guard (identical behavior in both editions) ---
for edition in claude codex; do
  guard="$ROOT/$edition/hooks/dd-secret-guard.sh"
  for cmd in 'env' 'printenv' 'set' 'export -p' 'compgen -v' 'echo $GITHUB_TOKEN' 'printf "%s" "${OPENAI_API_KEY}"' \
             'cat /proc/self/environ' 'ps eww' 'curl -H "Authorization: Bearer $API_TOKEN" https://x' \
             'set -e; env' 'cd /tmp && printenv' 'false || export -p' $'ls\nenv'; do
    pre_input "$cmd" | "$guard" >/dev/null 2>&1
    [ $? -eq 2 ] && ok || fail "$edition guard should block: $cmd"
  done
  for cmd in 'git status' 'env | grep PATH' 'printenv HOME' 'echo $HOME' 'ps aux' 'ps -ef' 'curl https://example.com' 'set -e; make' 'npm run env:check'; do
    out=$(pre_input "$cmd" | "$guard" 2>&1)
    [ $? -eq 0 ] && [ -z "$out" ] && ok || fail "$edition guard should allow silently: $cmd"
  done
done

# --- Codex secret scrub (PreToolUse command rewrite) ---
scrub="$ROOT/codex/hooks/dd-secret-scrub.sh"
for cmd in 'git status' 'ls -la' 'make test'; do
  out=$(pre_input "$cmd" | "$scrub" 2>&1)
  [ $? -eq 0 ] && [ -z "$out" ] && ok || fail "codex scrub should leave alone: $cmd"
done
rewrite() { pre_input "$1" | "$scrub" | jq -r '.hookSpecificOutput.updatedInput.command'; }
decision=$(pre_input 'printenv X' | "$scrub" | jq -r '.hookSpecificOutput.permissionDecision')
[ "$decision" = "allow" ] && ok || fail "codex scrub must pair updatedInput with permissionDecision allow"
out=$(DD_X=sk-abcdefghijklmnopqrstuvwxyz0123 bash -c "$(rewrite 'printenv DD_X')")
[ "$out" = "[REDACTED]" ] && ok || fail "codex scrub should redact printenv output, got: $out"
DD_X=sk-abcdefghijklmnopqrstuvwxyz0123 bash -c "$(rewrite 'printenv DD_X; curl -sS http://127.0.0.1:9')" >/dev/null 2>&1
[ $? -ne 0 ] && ok || fail "codex scrub should keep a failing exit status in bash"
twice=$(pre_input "$(rewrite 'printenv X')" | "$scrub")
[ -z "$twice" ] && ok || fail "codex scrub should not rewrite its own rewrite"
literal='curl -s "$HOME" $(echo a) `echo b`'
grep -qF "$literal" <<<"$(rewrite "$literal")" && ok || fail "codex scrub must keep the original command text literal"
out=$(bash -c "$(rewrite $'printenv HOME >/dev/null; printf \'%s\\n\' before \'-----BEGIN RSA PRIVATE KEY-----\' MIIEsecretbody \'-----END RSA PRIVATE KEY-----\' after')")
[ "$out" = $'before\n[REDACTED PRIVATE KEY]\nafter' ] && ok || fail "codex scrub should redact the whole private key block, got: $out"

# --- Claude secret scrub (PostToolUse output replacement) ---
scrub="$ROOT/claude/hooks/dd-secret-scrub.sh"
out=$(post_input 'hello world' | "$scrub")
[ -z "$out" ] && ok || fail "claude scrub should print nothing for clean output"
check_redacts() {
  local text=$1 leaked=$2
  local got
  got=$(post_input "$text" | "$scrub" | jq -r '.hookSpecificOutput.updatedToolOutput.stdout')
  if [ -n "$got" ] && [ "$got" != "null" ] && ! grep -qF -- "$leaked" <<<"$got"; then ok; else fail "claude scrub should redact '$leaked', got: $got"; fi
}
check_redacts 'key sk-abcdefghijklmnopqrstuvwxyz0123' 'sk-abcdefghijklmnopqrstuvwxyz0123'
check_redacts 'ghp_abcdefghijklmnopqrstuvwxyz0123456789' 'ghp_abcdefghijklmnopqrstuvwxyz0123456789'
check_redacts 'AKIAABCDEFGHIJKLMNOP' 'AKIAABCDEFGHIJKLMNOP'
check_redacts 'Bearer eyJhbGciOi.eyJzdWIiOi.c2ln' 'eyJzdWIiOi'
check_redacts $'NAME=x\nAPI_KEY=hunter2' 'hunter2'
check_redacts 'export DB_PASSWORD="p w"' 'p w'
check_redacts '{"access_token": "abc.def"}' 'abc.def'
check_redacts $'-----BEGIN OPENSSH PRIVATE KEY-----\nb3BlbnNzaC1rZXk\n-----END OPENSSH PRIVATE KEY-----' 'b3BlbnNzaC1rZXk'
mcp=$(jq -cn '{hook_event_name: "PostToolUse", tool_name: "mcp__s__t", tool_response: [{type: "text", text: "token ghp_abcdefghijklmnopqrstuvwxyz0123456789"}]}' | "$scrub" | jq -r '.hookSpecificOutput.updatedToolOutput[0].text')
[ "$mcp" = "token [REDACTED]" ] && ok || fail "claude scrub should redact MCP output, got: $mcp"
echo 'not json' | "$scrub" >/dev/null 2>&1
[ $? -eq 0 ] && ok || fail "claude scrub should fail open on unreadable input"

# --- Claude task continuation (Stop) ---
cont="$ROOT/claude/hooks/dd-task-continuation.sh"
CFG=$(mktemp -d "${TMPDIR:-/tmp}/daily-dev-hooks.XXXXXX") && [ -d "$CFG" ] || { echo "FAIL: cannot create a temporary folder"; exit 1; }
trap 'rm -rf "$CFG"' EXIT
task() { mkdir -p "$CFG/tasks/$1"; jq -cn --arg id "$2" --arg s "$3" '{id: $id, subject: ("task " + $id), status: $s, blocks: [], blockedBy: []}' > "$CFG/tasks/$1/$2.json"; }
stop_input() { jq -cn --arg sid "$1" --argjson active "$2" '{hook_event_name: "Stop", session_id: $sid, stop_hook_active: $active}'; }
stop_run() { stop_input "$1" "$2" | CLAUDE_CONFIG_DIR="$CFG" "$cont" 2>&1; }
task done-session 1 completed
task open-session 1 completed
task open-session 2 pending
task open-session 3 in_progress
out=$(stop_run open-session false); rc=$?
[ $rc -eq 2 ] && grep -q '2 task(s)' <<<"$out" && grep -q 'task 2' <<<"$out" && ok || fail "continuation should block with the open tasks listed, got rc=$rc: $out"
out=$(stop_run open-session true)
[ $? -eq 0 ] && [ -z "$out" ] && ok || fail "continuation must not block twice in a row (stop_hook_active)"
out=$(stop_run done-session false)
[ $? -eq 0 ] && [ -z "$out" ] && ok || fail "continuation should allow the stop when every task is done"
out=$(stop_run no-such-session false)
[ $? -eq 0 ] && [ -z "$out" ] && ok || fail "continuation should allow the stop without a task folder"
out=$(stop_run '../open-session' false)
[ $? -eq 0 ] && [ -z "$out" ] && ok || fail "continuation should ignore a session id with path characters"
mkdir -p "$CFG/tasks/bad-session"; echo 'not json' > "$CFG/tasks/bad-session/1.json"
task odd-session 1 pending; jq '.subject = 42' "$CFG/tasks/odd-session/1.json" > "$CFG/x" && mv "$CFG/x" "$CFG/tasks/odd-session/1.json"
out=$(stop_run odd-session false); rc=$?
[ $rc -eq 2 ] && grep -q -- '- 42' <<<"$out" && ok || fail "continuation should list a non-string subject, got rc=$rc: $out"
out=$(stop_run bad-session false)
[ $? -eq 0 ] && [ -z "$out" ] && ok || fail "continuation should fail open on unreadable task files"

# --- Compact reminders (SessionStart, matcher compact) ---
remind="$ROOT/claude/hooks/dd-compact-reminder.sh"
start_input() { jq -cn --arg sid "$1" '{hook_event_name: "SessionStart", source: "compact", session_id: $sid}'; }
out=$(start_input open-session | CLAUDE_CONFIG_DIR="$CFG" "$remind" | jq -r '.hookSpecificOutput.additionalContext')
grep -q '2 open task' <<<"$out" && grep -q 'pending: task 2' <<<"$out" && grep -q 'in-progress: task 3' <<<"$out" && ok || fail "claude compact reminder should list the open tasks, got: $out"
out=$(start_input done-session | CLAUDE_CONFIG_DIR="$CFG" "$remind")
[ -z "$out" ] && ok || fail "claude compact reminder should stay silent when every task is done"
out=$(start_input '../open-session' | CLAUDE_CONFIG_DIR="$CFG" "$remind")
[ -z "$out" ] && ok || fail "claude compact reminder should ignore a session id with path characters"
out=$(start_input bad-session | CLAUDE_CONFIG_DIR="$CFG" "$remind")
[ $? -eq 0 ] && [ -z "$out" ] && ok || fail "claude compact reminder should fail open on unreadable task files"
out=$(start_input any | "$ROOT/codex/hooks/dd-compact-reminder.sh" | jq -r '.hookSpecificOutput | .hookEventName + " " + .additionalContext')
grep -q '^SessionStart .*update_plan' <<<"$out" && ok || fail "codex compact reminder should emit SessionStart context about update_plan, got: $out"

# --- Presets ---
for preset in "$ROOT"/claude/presets/*.json; do
  name=$(basename "$preset" .json)
  if jq -e '(.name | type == "string") and ([.allow, .ask, .deny] | map(select(. != null)) | length > 0 and all(type == "array" and length == (unique | length)))' "$preset" >/dev/null; then ok; else fail "$name: needs a name and duplicate-free allow/ask/deny arrays"; fi
  [ "$(jq -r .name "$preset")" = "$name" ] && ok || fail "$name: name must match the file name"
  # Claude Code never matches Write(path) rules; Edit(path) covers every file-writing tool.
  if jq -e '[(.allow // [])[], (.ask // [])[], (.deny // [])[] | select(startswith("Write("))] | length == 0' "$preset" >/dev/null; then ok; else fail "$name: use Edit(path), not Write(path)"; fi
done

echo "passed: $PASS, failed: $FAIL"
[ "$FAIL" -eq 0 ]
