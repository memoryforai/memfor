#!/usr/bin/env bash
# shellcheck shell=bash
# scripts/loop/record.sh — the start record of ONE run: whose memory it is, and which
# program opens for a step.
#
# A run belongs to one memory from its start to its end, and all that it starts carries
# the record. What is decided, and how a harness is opened, stands in
# scripts/agentware_lib/ops/runstart.py; this file is only the way there.
#
# Without ~/.memfor/settings.json, and in a memory of the old kind, a run has no record.
# RUN_RECORD is empty then, and every line of the loop is the one of before.
#
#   RUN_RECORD    the number of the record
#   RUN_CLOUD     the harness of the record; it does what no weak model shall do
#   RUN_HARNESS   the harness that somebody has typed (--harness): it holds for every phase
#   RUN_PLACE     the typed --team and --repo once more, for a line that the loop prints:
#                 without them it would work in another memory than this run
#   RUN_AGAIN     the same and the typed --harness, for a line that starts the run again
#
# Sourced by args.sh, which begins the run. Definitions only, so sourcing standalone
# under `set -e` exits 0.

RUN_RECORD="" RUN_CLOUD="" RUN_HARNESS="" RUN_PLACE="" RUN_AGAIN=""

#: -I: no variable and no file of a project may change what runs here.
RUN_PYTHON='import sys; sys.path.insert(0, sys.argv.pop(1)); import agentware_lib.ops.runstart as run; sys.exit(run.called(sys.argv[1:]))'

# run_start WORD … — ask runstart.py. On Windows it says that this is Git Bash, as
# hooks/python.sh does: a line that a refusal suggests then fits here.
run_start() {
  local shell=(-X utf8)
  if aw_is_windows; then shell+=(-X memfor=bash); fi
  "$AW_PYTHON" -I "${shell[@]}" -c "$RUN_PYTHON" "$LOOP_LIB_DIR/.." "$@"
}

# begin_run <team> <repo> <harness> — decide, and take over what is decided. A refusal
# ends the loop before it has made anything.
begin_run() {
  local number said code=0
  # On Windows Python needs the number that Windows gives this process.
  number="$(cat "/proc/$$/winpid" 2>/dev/null || echo "$$")"
  said="$(run_start begin "$number" "$FEATURE" "$1" "$2" "$3")" || code=$?
  [[ $code -eq 0 ]] || exit "$code"
  eval "$said"
  [[ -z "$1" ]] || RUN_PLACE+=" --team $(printf %q "$1")"
  [[ -z "$2" ]] || RUN_PLACE+=" --repo $(printf %q "$2")"
  RUN_AGAIN="$RUN_PLACE"
  [[ -z "$3" ]] || RUN_AGAIN+=" --harness $(printf %q "$3")"
  # Until outcome.sh sets the trap of a run that has begun.
  if [[ -n "$RUN_RECORD" ]]; then trap forget_run EXIT; fi
}

# run_finds <folder> — a program that only the settings know lies there.
run_finds() {
  local folder="$1"
  if aw_is_windows; then folder="$(cygpath -u "$folder")"; fi
  PATH="$PATH:$folder"
}

# forget_run — this run has not begun (a dry run, a wrong option): no record stays.
forget_run() { run_start forget || true; }

# run_door <open|show> — set `door`, the words before the line of a harness: with them it
# opens under the record. Without a record there are none.
run_door() {
  door=()
  [[ -z "$RUN_RECORD" ]] || door=("$AW_PYTHON" -I -X utf8 -c "$RUN_PYTHON" "$LOOP_LIB_DIR/.." "$1" "$AGENT")
}

# check_run <phase> <output of the step> — end the run if the step was refused, or if
# Claude Code ran without our hook: nothing could be saved in it.
check_run() {
  local said code=0
  said="$(run_start check "$1" 2>&1)" || code=$?
  [[ $code -ne 0 ]] || return 0
  if [[ "$2" != *"${said%%$'\n'*}"* ]]; then
    echo "The last lines of this step:"
    printf '%s\n' "$2" | tail -n 8
  fi
  printf '%s\n' "$said"
  [[ "$1" != pre ]] || LOOP_OUTCOME="pre_hook_abort"
  notify "stopped, see the reason in the terminal"
  exit "$code"
}
