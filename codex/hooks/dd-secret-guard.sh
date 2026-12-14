#!/usr/bin/env bash
# Daily-Dev secret guard: PreToolUse hook for shell commands.
# Blocks commands that would print credentials from the environment or from
# process memory. Exit 0 allows the command; exit 2 blocks it, and the message
# on stderr is shown to the agent as the reason.
#
# Covered:
#   1. Full environment dumps: env, printenv, set, export -p, compgen -v/-e,
#      also as one command of a compound command
#   2. echo/printf of secret-looking variables
#   3. Process environment reads: /proc/*/environ, ps with the e flag
#   4. HTTP requests that put a secret variable into a header
#
# Fails open: without jq, or without a command in the input, it allows.

set -uo pipefail

command -v jq >/dev/null 2>&1 || exit 0
COMMAND=$(jq -r '.tool_input.command // empty' 2>/dev/null) || exit 0
[ -z "$COMMAND" ] && exit 0

block() {
  echo "Blocked by Daily-Dev secret guard: $1" >&2
  exit 2
}

# Each command of a compound command (split on ; && || and newlines), so that
# "set -e; env" is caught as well. Pipes stay joined: "env | grep PATH" filters.
SEGMENTS=$(sed -E 's/(&&|\|\||;)/\n/g' <<<"$COMMAND")

# 1. Full environment dumps
if grep -qE '^[[:space:]]*(env|printenv|set)[[:space:]]*$' <<<"$SEGMENTS"; then
  block "a full environment dump exposes credentials. Read specific, non-secret variables by name instead."
fi
if grep -qE '^[[:space:]]*export([[:space:]]+-p)?[[:space:]]*$' <<<"$SEGMENTS"; then
  block "export without arguments lists every exported variable, including secrets."
fi
if grep -qE 'compgen[[:space:]]+-[ve]' <<<"$COMMAND"; then
  block "compgen -v/-e lists every variable, including secrets."
fi

# 2. echo/printf of secret-looking variables
SECRET_VAR='\$\{?[A-Za-z0-9_]*(SECRET|TOKEN|PASSWORD|PASSWD|CREDENTIAL|API_KEY|ACCESS_KEY|PRIVATE_KEY|DATABASE_URL)'
if grep -qE "(echo|printf|cat[[:space:]]*<<<).*${SECRET_VAR}" <<<"$COMMAND"; then
  block "the command would print a secret variable. Pass the variable to the program that needs it without printing it."
fi

# 3. Process environment reads
if grep -qE '/proc/([0-9]+|self|\*)/environ' <<<"$COMMAND"; then
  block "reading /proc/*/environ exposes a process's credentials."
fi
if grep -qE '(^|[;&|[:space:]])ps[[:space:]]+(-?[a-zA-Z]*e[a-zA-Z]*ww|-?[a-zA-Z]*ww[a-zA-Z]*e|auxe)' <<<"$COMMAND"; then
  block "ps with the e flag prints process environments."
fi

# 4. HTTP requests with a secret variable in a header
if grep -qE "(curl|wget|http)[[:space:]].*(-H|--header)[[:space:]=].*${SECRET_VAR}" <<<"$COMMAND"; then
  block "an HTTP request with an inline secret variable puts the secret in the command line. Use a config file or a credential helper."
fi

exit 0
