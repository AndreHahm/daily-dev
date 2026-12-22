#!/usr/bin/env bash
# Daily-Dev Python guard: PreToolUse hook for shell commands. Refuses the
# pip, pip3, pipx, python, python3, and uv commands (and the versioned names
# python3.N and pip3.N) that uv replaces inside a
# uv project, and names the uv command to use instead; dd-python-policy.sh
# beside this file decides, from the folder each command runs in. Exit 0
# allows the command; exit 2 blocks it, and the message on stderr is shown to
# the agent as the reason.
#
# The guard reads the command text only: it splits it into words and commands
# the way the shell quotes them (single and double quotes, backslashes, and
# the separators ; & | ( ) and newline), drops redirections, and checks each
# command by its first word after any VAR=value assignments. A literal
# `cd <folder>` moves the folder later commands run in. It cannot see a pip
# call inside a script the command runs, and it expands only a leading ~.
#
# Fails open: without jq, uv, a command, or the policy script, after a cd it
# cannot follow, for a python command with a $ or ` in an argument, or for a
# command longer than 16384 characters, it allows.

set -uo pipefail
unset CDPATH
export LC_ALL=C # byte indexing, so the tokenizer stays linear in the command length

command -v jq >/dev/null 2>&1 || exit 0
INPUT=$(cat)
COMMAND=$(jq -r '.tool_input.command // empty' <<<"$INPUT" 2>/dev/null) || exit 0
[ -n "$COMMAND" ] || exit 0
((${#COMMAND} <= 16384)) || exit 0
[[ $COMMAND =~ (^|[^A-Za-z0-9_.-])(pip(3(\.[0-9]+)?)?|pipx|python(3(\.[0-9]+)?)?|uv)([^A-Za-z0-9_.-]|$) ]] || exit 0
command -v uv >/dev/null 2>&1 || exit 0

CWD=$(jq -r '.cwd // empty' <<<"$INPUT" 2>/dev/null) || CWD=
[ -n "$CWD" ] && [ -d "$CWD" ] || CWD=$PWD

case ${BASH_SOURCE[0]} in */*) here=${BASH_SOURCE[0]%/*} ;; *) here=. ;; esac
policy=$here/dd-python-policy.sh
[ -f "$policy" ] || exit 0

# Ask the policy about one command, given as its words; block on a refusal.
check() {
  local argv=("$@") i=0 name word args=() skip=0 reason
  while ((i < ${#argv[@]})) && [[ ${argv[i]} =~ ^[A-Za-z_][A-Za-z0-9_]*= ]]; do
    ((i += 1)) # a leading VAR=value assignment
  done
  name=${argv[i]:-}
  [ -n "$CWD" ] || return 0 # after a cd the guard could not follow
  for word in "${argv[@]:i+1}"; do
    if ((skip)); then
      skip=0
      continue
    fi
    # shellcheck disable=SC2088 # the command text holds a literal ~, which the shell would expand
    case $word in
      [0-9]*[\<\>]* | [\<\>]* | '&>'*)
        # A redirection; on its own, its target is the next word.
        [[ $word =~ ^[0-9]*(\<\<\<|\<\<-?|\<\>|\<|\>\>|\>\||\>|\>\&|\<\&|\&\>|\&\>\>)$ ]] && skip=1
        continue
        ;;
      '~') word=$HOME ;;
      '~/'*) word=$HOME/${word#'~/'} ;;
    esac
    args+=("$word")
  done
  if [ "$name" = cd ]; then
    case ${#args[@]}:${args[0]:-} in
      1:-* | *'$'* | *'`'*) CWD='' ;;
      0:) CWD=$HOME ;;
      1:/*) CWD=$(cd "${args[0]}" 2>/dev/null && pwd -P) || CWD='' ;;
      1:*) CWD=$(cd "$CWD" 2>/dev/null && cd "${args[0]}" 2>/dev/null && pwd -P) || CWD='' ;;
      *) CWD='' ;;
    esac
    return 0
  fi
  case $name in
    pip | pip3 | pip3.[0-9] | pip3.[0-9][0-9] | pipx | uv) ;;
    python | python3 | python3.[0-9] | python3.[0-9][0-9])
      for word in "${args[@]}"; do
        case $word in *'$'* | *'`'*) return 0 ;; esac # a path the guard cannot resolve
      done
      ;;
    *) return 0 ;;
  esac
  reason=$(cd "$CWD" && bash "$policy" "$name" "${args[@]}" 2>&1 >/dev/null)
  if [ $? -eq 1 ]; then
    printf 'Blocked by Daily-Dev Python guard: %s\n' "$reason" >&2
    exit 2
  fi
}

# Split the command text into words and commands, honoring quotes.
backslash=$'\\'
words=() word='' inword=0 quote=''
for ((k = 0; k < ${#COMMAND}; k++)); do
  c=${COMMAND:k:1}
  if [ "$quote" = "'" ]; then
    if [ "$c" = "'" ]; then quote=''; else word+=$c; fi
    continue
  fi
  if [ "$quote" = '"' ]; then
    if [ "$c" = '"' ]; then
      quote=''
    elif [ "$c" = "$backslash" ] && [[ ${COMMAND:k+1:1} == [\"\$\`\\] ]]; then
      ((k += 1))
      word+=${COMMAND:k:1}
    else
      word+=$c
    fi
    continue
  fi
  case $c in
    "'" | '"') quote=$c inword=1 ;;
    "$backslash")
      ((k += 1))
      [ "${COMMAND:k:1}" = $'\n' ] || { word+=${COMMAND:k:1} inword=1; }
      ;;
    ' ' | $'\t')
      ((inword)) && words+=("$word")
      word='' inword=0
      ;;
    ';' | '&' | '|' | '(' | ')' | $'\n')
      ((inword)) && words+=("$word")
      word='' inword=0
      ((${#words[@]})) && check "${words[@]}"
      words=()
      ;;
    *) word+=$c inword=1 ;;
  esac
done
((inword)) && words+=("$word")
((${#words[@]})) && check "${words[@]}"
exit 0
