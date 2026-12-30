#!/usr/bin/env bash
# tests/clean.sh — run one command where it can reach neither your settings nor
# your notes.
#
#   tests/clean.sh python3 -m unittest tests.unit.ops.test_audit
#   tests/clean.sh --home DIR COMMAND …      keep the home folder (real chats)
#   tests/clean.sh --memory DIR COMMAND …    keep a scratch knowledge dir
#
# The command starts with an EMPTY environment plus PATH, LANG and TERM, a new
# home with a neutral git name, and a temporary folder of its own; both folders
# are gone afterwards. Tests have overwritten the settings of the person who ran
# them, because they inherit variables: what is not inherited cannot do that.
#
# With --home, a sign-in token in DIR/.token becomes CLAUDE_CODE_OAUTH_TOKEN. It
# is never printed and never stands on a command line, where `ps` would show it.
#
# Exit code: the command's own. 2 if nothing was started: a folder that belongs
# to the person (tests/_clean_places.py), or an engine that finds a memory which
# is not the scratch one. Runs in bash 3.2 (macOS) and in Git Bash.
set -u

here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P) || exit 2
root=$(dirname "$here")

stop() { printf 'clean.sh: nothing started, %s\n' "$*" >&2; exit 2; }

home='' memory=''
while [ $# -gt 0 ]; do
  case $1 in
    --home) [ -n "${2:-}" ] || stop "--home needs a folder"; home=$2; shift 2 ;;
    --memory) [ -n "${2:-}" ] || stop "--memory needs a folder"; memory=$2; shift 2 ;;
    --) shift; break ;;
    -*) stop "unknown option $1" ;;
    *) break ;;
  esac
done
[ $# -gt 0 ] || stop "no command. Usage: tests/clean.sh [--home DIR] [--memory DIR] COMMAND …"

# shellcheck source=/dev/null
. "$root/scripts/hooks/python.sh"
aw_find_python || stop "$(aw_python_advice)"

# This one check runs in the caller's environment: it has to see the real settings.
"$AW_PYTHON" -I "$here/_clean_places.py" check "$home" "$memory" || exit 2

work=$(mktemp -d "${TMPDIR:-/tmp}/aw-clean-XXXXXX") || stop "no temporary folder"
work=$(cd "$work" && pwd -P) || exit 2
sweep() { rm -rf "$work" 2>/dev/null || { chmod -R u+rwX "$work"; rm -rf "$work"; } 2>/dev/null; }
trap sweep EXIT
mkdir "$work/tmp" || exit 2

keep() { mkdir -p "$1" && (cd "$1" && pwd -P); }
if [ -n "$home" ]; then home=$(keep "$home") || stop "no home folder"
else home=$work/home; mkdir "$home" || exit 2; fi
if [ -n "$memory" ]; then memory=$(keep "$memory") || stop "no memory folder"; fi
[ -e "$home/.gitconfig" ] ||
  printf '[user]\n\tname = clean test\n\temail = clean@example.invalid\n' > "$home/.gitconfig" ||
  stop "cannot write into the home folder"

# AGENTWARE_TESTS_CLEAN lets tests/_ci_gate.py see that it is in here already.
native() { if aw_is_windows; then cygpath -m "$1"; else printf '%s\n' "$1"; fi; }
vars=("PATH=$PATH" "LANG=${LANG:-C.UTF-8}" "TERM=${TERM:-dumb}" "HOME=$home"
  "USERPROFILE=$(native "$home")" "TMPDIR=$work/tmp" "AGENTWARE_TESTS_CLEAN=$(native "$home")")
if [ -n "$memory" ]; then vars+=("AGENTWARE_KNOWLEDGE_DIR=$(native "$memory")"); fi
if aw_is_windows; then
  mkdir -p "$home/AppData/Roaming" "$home/AppData/Local" || exit 2
  vars+=("APPDATA=$(native "$home/AppData/Roaming")" "LOCALAPPDATA=$(native "$home/AppData/Local")"
    "TEMP=$(native "$work/tmp")" "TMP=$(native "$work/tmp")"
    "SystemRoot=${SYSTEMROOT:-${SystemRoot:-}}" "COMSPEC=${COMSPEC:-${ComSpec:-}}" "PATHEXT=${PATHEXT:-}")
fi

# Ask the engine itself, in the very environment the command will get.
seen=$(env -i "${vars[@]}" "$AW_PYTHON" "$root/scripts/agentware" config --knowledge-dir-only 2>"$work/why")
code=$?
if [ $code -gt 1 ] || { [ -z "$seen" ] && [ -s "$work/why" ]; }; then
  stop "the engine did not say which memory it uses: $(tail -n 1 "$work/why")"
fi
seen=${seen%$'\r'}
"$AW_PYTHON" -I "$here/_clean_places.py" scratch "$seen" "$memory" "$home" || exit 2

if [ -f "$home/.token" ] && [ "$home" != "$work/home" ]; then
  [ -r "$home/.token" ] || stop "cannot read $home/.token"
  # shellcheck disable=SC2016  # the inner shell reads the file, after env -i
  env -i "${vars[@]}" "$BASH" -c \
    'CLAUDE_CODE_OAUTH_TOKEN=$(tr -d "\r\n" < "$HOME/.token"); export CLAUDE_CODE_OAUTH_TOKEN; exec "$@"' clean.sh "$@"
else
  env -i "${vars[@]}" "$@"
fi
