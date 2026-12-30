#!/usr/bin/env bash
# shellcheck shell=bash
# scripts/hooks/place.sh — does the knowledge dir that the settings name exist at all?
#
# Sourced by common.sh, behind python.sh; never executed directly. A wrong team name
# makes nothing: a hook that wrote its log there would make the folder, and the next
# command would take it for a memory. The answer is agentware_lib.core.placecheck's;
# only the two cases that are plain without it are answered here, because this runs at
# every tool call.

# aw_place_line DIR — one line that says what is wrong with DIR; nothing if all is well.
aw_place_line() {
  local _above="${1%/*}" _line=""
  if [ -f "$1/MAIN.md" ] || [ -f "$1/.initialized" ]; then return 0; fi
  if [ -d "$1" ] && [ "${_above##*/}" != teams ]; then return 0; fi
  if aw_find_python; then
    _line="$("$AW_PYTHON" -c 'import sys
sys.path.insert(0, sys.argv[1])
import agentware_lib.core.placecheck as placecheck
sys.stdout.buffer.write(placecheck.line().encode("utf-8", "replace"))' \
      "$(dirname "${BASH_SOURCE[0]}")/.." 2>/dev/null)" || _line=""
  fi
  if [ -z "$_line" ] && [ ! -d "$1" ]; then
    _line="AGENTWARE_STATUS: NO_MEMORY — '$1' does not exist. It may have moved or be on a drive that is not connected. Nothing is logged in this session. Tell the operator this first, and do not run onboarding."
  fi
  printf '%s' "$_line"
}
