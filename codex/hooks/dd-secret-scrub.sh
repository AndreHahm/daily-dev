#!/usr/bin/env bash
# Daily-Dev secret scrub: PreToolUse hook for shell commands.
# Rewrites commands likely to print credentials so that their output, including
# stderr, passes through a redactor; known token formats and KEY=value lines
# with secret-looking names become [REDACTED]. The command still runs.
#
# Codex accepts updatedInput only with permissionDecision "allow". The rewritten
# command still runs inside Codex's sandbox; Codex does not document whether
# "allow" also skips an approval prompt. Exit status is kept in shells with
# pipefail (bash, zsh). Leaves every other command untouched (exit 0, no
# output). Fails open: without jq, or without a command in the input, it does
# nothing.

set -uo pipefail

command -v jq >/dev/null 2>&1 || exit 0
INPUT=$(cat)
COMMAND=$(jq -r '.tool_input.command // empty' <<<"$INPUT" 2>/dev/null) || exit 0
[ -z "$COMMAND" ] && exit 0

# Already scrubbed (the hook can see its own rewrite on a retry).
grep -qF '# dd-secret-scrub' <<<"$COMMAND" && exit 0

is_sensitive() {
  grep -qE '(^|[^[:alnum:]_-])(env|printenv)([^[:alnum:]_-]|$)' <<<"$1" && return 0
  grep -qE '(^|[^[:alnum:]_-])export[[:space:]]+-p' <<<"$1" && return 0
  grep -qE '(cat|less|more|head|tail|grep|bat)[[:space:]].*\.env([^[:alnum:]_-]|$)' <<<"$1" && return 0
  grep -qE '(^|[^[:alnum:]_-])(curl|wget)([^[:alnum:]_-]|$)' <<<"$1" && return 0
  grep -qE '/\.(aws|ssh|netrc|npmrc|pypirc|git-credentials|docker/config\.json|kube)|/\.config/(gcloud|gh)' <<<"$1" && return 0
  grep -qE '(echo|printf)[[:space:]].*\$\{?[A-Za-z0-9_]*(SECRET|TOKEN|KEY|PASSWORD|CREDENTIAL)' <<<"$1" && return 0
  return 1
}

is_sensitive "$COMMAND" || exit 0

# Redaction rules, applied by sed -E to the command's combined output.
REDACT="s/sk-[A-Za-z0-9_-]{20,}/[REDACTED]/g;\
s/gh[pousr]_[A-Za-z0-9]{36,}/[REDACTED]/g;\
s/github_pat_[A-Za-z0-9_]{60,}/[REDACTED]/g;\
s/glpat-[A-Za-z0-9_-]{20,}/[REDACTED]/g;\
s/(AKIA|ASIA)[A-Z0-9]{16}/[REDACTED]/g;\
s/xox[abposr]-[A-Za-z0-9-]+/[REDACTED]/g;\
s/eyJ[A-Za-z0-9_-]+\\.eyJ[A-Za-z0-9_-]+(\\.[A-Za-z0-9_-]+)?/[REDACTED]/g;\
s/SG\\.[A-Za-z0-9_-]{20,}\\.[A-Za-z0-9_-]{20,}/[REDACTED]/g;\
s/(sk|rk)_live_[A-Za-z0-9]+/[REDACTED]/g;\
/-----BEGIN [A-Z ]*PRIVATE KEY-----/,/-----END [A-Z ]*PRIVATE KEY-----/{s/.*-----BEGIN [A-Z ]*PRIVATE KEY-----.*/[REDACTED PRIVATE KEY]/p;d;};\
s/^([[:space:]]*(export[[:space:]]+)?[A-Za-z0-9_]*(SECRET|TOKEN|KEY|PASSWORD|PASSWD|CREDENTIAL)[A-Za-z0-9_]*[[:space:]]*[=:][[:space:]]*).+$/\\1[REDACTED]/"

# The inner subshell keeps pipes, redirects, heredocs and multi-line commands
# intact; 2>&1 also scrubs error output. pipefail keeps the command's exit
# status, and the outer subshell stops it from leaking into the agent's shell.
# The marker comment lets the hook recognize its own rewrite.
REWRITTEN="( (set -o pipefail) 2>/dev/null && set -o pipefail; ( ${COMMAND}
) 2>&1 | sed -E '${REDACT}' ) # dd-secret-scrub"

jq -n --arg cmd "$REWRITTEN" --argjson input "$INPUT" \
  '{hookSpecificOutput: {hookEventName: "PreToolUse",
    permissionDecision: "allow",
    updatedInput: ($input.tool_input + {command: $cmd})}}'
