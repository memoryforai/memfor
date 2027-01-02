#!/bin/bash
# scripts/hooks/gate.sh — the hook of one start in Claude Code.
#
#   gate.sh EVENT open|locked RECORD
#
# The settings file of a start names it (ops/harnessopts.py), never
# .claude/settings.json: a chat that memfor did not open has no gate. It stores no
# prompt and no text. What it decides stands in scripts/agentware_lib/ops/gate.py.
#
# `locked`: another memory was there when the chat was opened. Only then does it stop
# anything if it cannot do its work. A person with one memory is never stopped by it.

AW_GATE_DIR="$(cd "${BASH_SOURCE[0]%/*}" && pwd)"
# shellcheck source=python.sh
. "$AW_GATE_DIR/python.sh"

if aw_find_python; then
  # -I: no variable and no file of a project may change what runs here.
  exec "$AW_PYTHON" -I -X utf8 -c \
    'import sys; sys.path.insert(0, sys.argv.pop(1)); import agentware_lib.ops.gate as gate; sys.exit(gate.called(sys.argv[1:]))' \
    "$AW_GATE_DIR/.." "$@"
fi
aw_python_advice >&2
# 2 is the code with which Claude Code stops a prompt or a tool and shows the reason.
if [ "${2:-}" = locked ]; then exit 2; fi
exit 0
