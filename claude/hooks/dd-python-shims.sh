#!/usr/bin/env bash
# Daily-Dev Python shims: SessionStart hook. Puts the shims in
# dd-python-shims/ first on PATH for the session's shell commands, so pip,
# pip3, pipx, python, python3, uv, and the versioned names python3.N and
# pip3.N (3.9 to 3.16) pass through dd-python-policy.sh, which
# refuses the commands uv replaces inside a uv project and names the uv
# command to use instead; everywhere else they run unchanged.
#
# The hook writes one export line to the file Claude Code names in
# CLAUDE_ENV_FILE, which it sources before each shell command. It finds the
# shims beside its own path, so a User and a Repository install both work.
#
# Fails open: without uv, CLAUDE_ENV_FILE, or the shims, it exits 0 without
# output.

set -uo pipefail
unset CDPATH

[ -n "${CLAUDE_ENV_FILE:-}" ] || exit 0
command -v uv >/dev/null 2>&1 || exit 0

case ${BASH_SOURCE[0]} in */*) ;; *) exit 0 ;; esac
here=$(cd "${BASH_SOURCE[0]%/*}" 2>/dev/null && pwd -P) || exit 0
shims=$here/dd-python-shims
[ -x "$shims/python3" ] && [ -f "$here/dd-python-policy.sh" ] || exit 0

# shellcheck disable=SC2016 # $PATH expands when Claude Code sources the file
line=$(printf 'export PATH=%q:"$PATH"' "$shims")
grep -qsxF -- "$line" "$CLAUDE_ENV_FILE" && exit 0 # a resumed or compacted session has it already
printf '%s\n' "$line" >>"$CLAUDE_ENV_FILE" 2>/dev/null
exit 0
