#!/usr/bin/env bash
# Daily-Dev Python policy: decides whether a pip, pip3, pipx, python, python3,
# or uv command line may run, including the versioned names python3.N and
# pip3.N, or names the uv command to use instead. The
# Claude Code shims in dd-python-shims/ and the Codex guard dd-python-guard.sh
# both ask it.
#
# Usage: dd-python-policy.sh <command> [<arg>...]
# Run it from the folder the command runs in. Exit 0 allows the command and
# prints nothing; exit 1 refuses it and prints the suggestion on stderr.
#
# It refuses only inside a uv project: the nearest folder at or above the
# working folder, not past the git top level, that holds uv.lock or
# pyproject.toml, unless that folder belongs to Poetry, PDM, or Pipenv
# (poetry.lock, pdm.lock, Pipfile.lock, or a [tool.poetry] or [tool.pdm]
# table). Everywhere else, and for a command it does not know, it allows.
#
# It uses only shell builtins, because a shim may run it with a PATH that
# holds no other tools.

set -uo pipefail
unset CDPATH

[ $# -ge 1 ] || exit 0
cmd=$1
shift

refuse() {
  local line
  for line in "$@"; do
    printf '%s\n' "$line" >&2
  done
  exit 1
}

# The arguments, quoted so a suggestion can be pasted back as it is.
quoted() {
  (($#)) && printf ' %q' "$@"
}

# True when the folder is a uv project rather than another tool's.
uv_project() {
  local dir=$1 file line
  [ -f "$dir/uv.lock" ] && return 0
  [ -f "$dir/pyproject.toml" ] || return 1
  for file in poetry.lock pdm.lock Pipfile.lock; do
    [ -e "$dir/$file" ] && return 1
  done
  while IFS= read -r line || [ -n "$line" ]; do
    case $line in '[tool.poetry]'* | '[tool.pdm]'*) return 1 ;; esac
  done <"$dir/pyproject.toml"
  return 0
}

# The uv project the working folder belongs to, in $root; false when none.
find_root() {
  local dir
  dir=$(pwd -P 2>/dev/null) || return 1
  while :; do
    if [ -f "$dir/uv.lock" ] || [ -f "$dir/pyproject.toml" ]; then
      uv_project "$dir" || return 1 # the nearest Python project uses another tool
      root=$dir
      return 0
    fi
    [ -e "$dir/.git" ] && return 1 # the repository's top level, with no uv project
    [ -n "$dir" ] && [ "$dir" != / ] || return 1
    dir=${dir%/*}
  done
}

# The physical path of $1, resolving its folder; a missing folder stays as written.
physical() {
  local path=$1 dir name real
  case $path in /*) ;; *) path=$PWD/$path ;; esac
  dir=${path%/*} name=${path##*/}
  [ -n "$dir" ] || dir=/
  real=$(cd "$dir" 2>/dev/null && pwd -P) || real=$dir
  printf '%s/%s' "${real%/}" "$name"
}

# True when the file holds inline script metadata (PEP 723).
has_script_metadata() {
  local line
  [ -f "$1" ] && [ -r "$1" ] || return 1
  while IFS= read -r line || [ -n "$line" ]; do
    [ "$line" = "# /// script" ] && return 0
  done <"$1"
  return 1
}

python_policy() {
  # Find the first argument that is not an interpreter option: a mode (-c, -m,
  # or - for stdin) or a script path. -W, -X, and --check-hash-based-pycs take
  # their value as the next argument.
  local argv=("$@") i=0 n=$# module='' script real rel
  while ((i < n)); do
    case ${argv[i]} in
      -c* | -) exit 0 ;; # a program from the command line or stdin
      -m)
        module=${argv[i + 1]:-}
        break
        ;;
      -m?*)
        module=${argv[i]#-m}
        break
        ;;
      -W | -X | --check-hash-based-pycs) ((i += 2)) ;;
      -*) ((i += 1)) ;;
      *) break ;;
    esac
  done
  if [ -n "$module" ]; then
    [ "$module" = pip ] || exit 0 # a module, which needs no script resolved
    refuse "Use uv to manage this project's packages instead of \`$cmd -m pip\`:" \
      "  uv add <package>       # add a dependency" \
      "  uv remove <package>    # remove a dependency" \
      "  uv sync                # install the locked dependencies"
  fi
  # Options alone, or no arguments: the program comes from stdin, as with -.
  ((i < n)) || exit 0

  script=${argv[i]}
  real=$(physical "$script")
  case $real in
    "$root"/*) ;;
    *) exit 0 ;; # outside the project, such as a skill's or a tool's own script
  esac
  rel=${real#"$root"/}
  case $rel in
    .daily-dev/* | .claude/* | .agents/* | .codex/*) exit 0 ;; # Daily-Dev and the agent harnesses
  esac

  # The suggestion says python, not python3: uv runs its own interpreter for
  # the name python, so `uv run python` works even where python3 on PATH is
  # this shim.
  if has_script_metadata "$script"; then
    refuse "Use \`uv run --script$(quoted "${argv[@]:i}")\` instead of \`$cmd$(quoted "$@")\`; the script declares its own dependencies."
  fi
  refuse "Use \`uv run python$(quoted "$@")\` instead of \`$cmd$(quoted "$@")\`, so the script runs in the project's environment."
}

pip_policy() {
  case ${1:-} in
    install)
      refuse "Use \`uv add <package>\` instead of \`$cmd install\` in this uv project." \
        "  For a one-off run without adding a dependency: uv run --with <package> <command>"
      ;;
    uninstall) refuse "Use \`uv remove <package>\` instead of \`$cmd uninstall\` in this uv project." ;;
    freeze) refuse "Use \`uv export\` instead of \`$cmd freeze\` in this uv project." ;;
    list) refuse "Use \`uv tree\` instead of \`$cmd list\` in this uv project." ;;
    *)
      refuse "Use uv instead of \`$cmd\` in this uv project:" \
        "  uv add <package>       # add a dependency" \
        "  uv remove <package>    # remove a dependency" \
        "  uv sync                # install the locked dependencies"
      ;;
  esac
}

pipx_policy() {
  case ${1:-} in
    install) refuse "Use \`uv tool install <package>\` instead of \`pipx install\`." ;;
    uninstall) refuse "Use \`uv tool uninstall <package>\` instead of \`pipx uninstall\`." ;;
    run) refuse "Use \`uvx <package>\` instead of \`pipx run\`." ;;
    upgrade) refuse "Use \`uv tool upgrade <package>\` instead of \`pipx upgrade\`." ;;
    upgrade-all) refuse "Use \`uv tool upgrade --all\` instead of \`pipx upgrade-all\`." ;;
    inject) refuse "Use \`uv tool install --with <dependency> <package>\` instead of \`pipx inject\`." ;;
    list) refuse "Use \`uv tool list\` instead of \`pipx list\`." ;;
    ensurepath) refuse "Use \`uv tool update-shell\` instead of \`pipx ensurepath\`." ;;
    *)
      refuse "Use uv's tool commands instead of \`pipx\`:" \
        "  uv tool install <package>    # install a command-line tool" \
        "  uvx <package>                # run a tool without installing it" \
        "  uv tool list                 # list the installed tools"
      ;;
  esac
}

uv_policy() {
  # The subcommand comes after uv's global options; these take a value.
  local argv=("$@") i=0 arg
  while ((i < $#)); do
    case ${argv[i]} in
      --directory | --project | --cache-dir | --config-file | --color | --python | -p | --allow-insecure-host) ((i += 2)) ;;
      -*) ((i += 1)) ;;
      *) break ;;
    esac
  done
  [ "${argv[i]:-}" = pip ] || exit 0
  # A tool that builds an environment it owns, such as a hook runner's cache
  # or a test runner's session, names that environment; there is no project
  # to add a dependency to.
  for arg in "$@"; do
    case $arg in
      --project | --project=* | --directory | --directory=* | --target | --target=* | -t | -t?* | --prefix | --prefix=* | --python | --python=* | -p | -p?*) exit 0 ;;
    esac
  done
  refuse "Use uv's project commands instead of \`uv pip\` in this uv project:" \
    "  uv add <package>       # instead of uv pip install" \
    "  uv remove <package>    # instead of uv pip uninstall" \
    "  uv sync                # instead of uv pip sync"
}

case $cmd in
  python | python3 | python3.[0-9] | python3.[0-9][0-9] | pip | pip3 | pip3.[0-9] | pip3.[0-9][0-9] | pipx | uv) ;;
  *) exit 0 ;;
esac
root=''
find_root || exit 0

case $cmd in
  python*) python_policy "$@" ;;
  pip | pip3*) pip_policy "$@" ;;
  pipx) pipx_policy "$@" ;;
  uv) uv_policy "$@" ;;
esac
exit 0
