#!/usr/bin/env bash
# shellcheck shell=bash
# scripts/loop/args.sh — invocation contract: --help, the feature name, the work
# directory, and every flag default.
#
# Sourced by agentware.sh WITHOUT arguments, which is load-bearing: a bash
# `source` with no argument list shares the caller's positional parameters, so
# `$1` here IS the orchestrator's `$1` and the `shift`s below consume the
# orchestrator's own argv exactly as the pre-split inline block did. Passing
# arguments to the source would REBIND `$@` to those arguments instead and the
# flag loop would silently parse nothing.
#
# This lib runs at SOURCE time (it exits on a bad invocation) rather than
# defining functions, so it must be sourced after usage.sh and before routing.sh.
#
# Sets: FEATURE, KDIR, LOGS_DIR, DOCS_DIR, STATE_DIR, MAX_ITERATIONS, MAX_PROMOTE_RETRIES,
#       AGENT, SKIP_PRE, SKIP_POST, DRY_RUN, VALIDATE, NO_STREAM,
#       EXTRA_{PRE,MAIN,POST}_PROMPT; AW_PYTHON (from hooks/python.sh, for spawn.sh);
#       RUN_RECORD, RUN_CLOUD, RUN_HARNESS (record.sh).

if [[ "$1" == "--help" ]] || [[ "$1" == "-h" ]]; then
  usage
  exit 0
fi

if [[ -z "$1" ]] || [[ "$1" == --* ]]; then
  usage
  exit 1
fi

FEATURE="$1"
shift

# Validate the feature name: alphanumerics, dashes, underscores — with at most
# ONE optional `auto/` prefix for workorders (work/auto/<slug>/, feature 260710).
if [[ ! "$FEATURE" =~ ^(auto/)?[a-zA-Z0-9_-]+$ ]]; then
  echo "Error: invalid feature name '$FEATURE'"
  echo "Feature names may contain only letters, digits, dashes, and underscores ([a-zA-Z0-9_-]), with at most one optional 'auto/' prefix for workorders."
  exit 1
fi

# Python 3 is always required, and checked HERE because the next step already
# needs it: without it the knowledge dir would look unconfigured. The loop's gates
# also run scripts/agentware, and several read "it did not run" as a pass.
# shellcheck source=../hooks/python.sh
source "$LOOP_LIB_DIR/../hooks/python.sh"
if ! aw_find_python; then
  echo "Error: $(aw_python_advice)"
  exit 1
fi

# The options are read first: --team, --repo and --harness say whose memory it is.
MAX_ITERATIONS=100
# Bounded self-heal: how many times the main phase may re-engage the agent to
# promote unpromoted '> LEARNED:' markers before failing loud (zero-knowledge-loss).
MAX_PROMOTE_RETRIES=3
AGENT="agentware-execution"
SKIP_PRE=false
SKIP_POST=false
DRY_RUN=false
VALIDATE=false
NO_STREAM=false
EXTRA_PRE_PROMPT=""
EXTRA_MAIN_PROMPT=""
EXTRA_POST_PROMPT=""
CLI_PRE_MODEL=""
CLI_MAIN_MODEL=""
CLI_POST_MODEL=""
FALLBACK_MODEL=""
ESCALATE_AFTER=2
OPT_TEAM=""
OPT_REPO=""
OPT_HARNESS=""

_require_flag_val() {
  local flag="$1" val="${2:-}"
  if [[ -z "$val" || "$val" == -* ]]; then
    echo "Error: $flag requires a value${val:+ (got '$val')}" >&2
    exit 1
  fi
}

while [[ $# -gt 0 ]]; do
  case $1 in
    --max-iterations) MAX_ITERATIONS="$2"; shift 2 ;;
    --agent) AGENT="$2"; shift 2 ;;
    --team)           _require_flag_val "$1" "${2:-}"; OPT_TEAM="$2"; shift 2 ;;
    --repo)           _require_flag_val "$1" "${2:-}"; OPT_REPO="$2"; shift 2 ;;
    --harness)        _require_flag_val "$1" "${2:-}"; OPT_HARNESS="$2"; shift 2 ;;
    --skip-pre) SKIP_PRE=true; shift ;;
    --skip-post) SKIP_POST=true; shift ;;
    --pre-model)      _require_flag_val "$1" "${2:-}"; CLI_PRE_MODEL="$2"; shift 2 ;;
    --main-model)     _require_flag_val "$1" "${2:-}"; CLI_MAIN_MODEL="$2"; shift 2 ;;
    --post-model)     _require_flag_val "$1" "${2:-}"; CLI_POST_MODEL="$2"; shift 2 ;;
    --fallback-model) _require_flag_val "$1" "${2:-}"; FALLBACK_MODEL="$2"; shift 2 ;;
    --escalate-after) _require_flag_val "$1" "${2:-}"; ESCALATE_AFTER="$2"; shift 2 ;;
    --dry-run) DRY_RUN=true; shift ;;
    --validate) VALIDATE=true; shift ;;
    --no-stream) NO_STREAM=true; shift ;;
    --pre-prompt) EXTRA_PRE_PROMPT="$2"; shift 2 ;;
    --main-prompt) EXTRA_MAIN_PROMPT="$2"; shift 2 ;;
    --post-prompt) EXTRA_POST_PROMPT="$2"; shift 2 ;;
    *) echo "Unknown option: $1"; exit 1 ;;
  esac
done

if ! [[ "$ESCALATE_AFTER" =~ ^[1-9][0-9]*$ ]]; then
  echo "Error: --escalate-after must be a positive integer (got '$ESCALATE_AFTER')" >&2
  exit 1
fi

# The record of this run, before anything asks for a memory (record.sh). 125 if the run
# may not begin: then nothing is made and nothing is started.
# shellcheck source=record.sh
source "$LOOP_LIB_DIR/record.sh"
begin_run "$OPT_TEAM" "$OPT_REPO" "$OPT_HARNESS"

# Resolve the EXTERNAL knowledge dir up front — feature work artifacts
# (plan/worklog/state) live there, NOT in the orchestrator package, so the
# package stays read-only across projects.
# 125: this session may use none. Then nothing is started, and no other place searched.
aw_kdir_code=0
KDIR="$(scripts/agentware config --knowledge-dir-only 2>/dev/null)" || aw_kdir_code=$?
if [[ $aw_kdir_code -eq 125 ]]; then
  scripts/agentware config --knowledge-dir-only || true
  exit 125
fi
# The settings lead to no memory: each command would refuse, so the run does not begin.
# With a record that was asked already.
if [[ -n "$KDIR" && -z "${RUN_RECORD:-}" ]]; then
  _place="$(scripts/agentware whereami 2>&1 >/dev/null)" || [[ $? -ne 125 ]] || {
    echo "$_place"
    exit 125
  }
fi
# Where the hooks log too: the second line. Empty without a knowledge dir.
LOGS_DIR=""
[[ -z "$KDIR" ]] || LOGS_DIR="$(scripts/aw-knowledge-dir logs 2>/dev/null | sed -n 2p || true)"

# Find the feature's work directory. Preference order:
#   1. <knowledge-dir>/work/<feature>   (the normal location for project work)
#   2. docs/design/<feature>            (in-repo, for developing agentware itself)
if [[ -n "$KDIR" ]] && [[ -d "$KDIR/work/$FEATURE" ]]; then
  DOCS_DIR="$KDIR/work/$FEATURE"
elif [[ -d "docs/design/$FEATURE" ]]; then
  DOCS_DIR="docs/design/$FEATURE"
else
  echo "Error: Could not find a work directory for feature '$FEATURE'"
  if [[ -n "$KDIR" ]]; then
    echo "Searched: $KDIR/work/$FEATURE, docs/design/$FEATURE"
    echo "Create a plan first (the agentware-planner writes to $KDIR/work/$FEATURE/plan.md)."
  else
    echo "Searched: docs/design/$FEATURE"
    echo "The knowledge dir is not configured — run onboarding first (scripts/agentware config)."
  fi
  exit 1
fi
STATE_DIR="$DOCS_DIR/.loop"

# Env opt-out for the live terminal auto-stream (equivalent to --no-stream).
[[ -n "${AGENTWARE_NO_STREAM:-}" ]] && NO_STREAM=true

# TERMINATE ON SUCCESS — load-bearing, not decoration. `source` returns the status
# of its LAST command, and the orchestrator runs under `set -e`, so a lib ending on
# a false `[[ ]] && ...` idiom (the line above, whenever AGENTWARE_NO_STREAM is
# unset — i.e. almost every run) makes `source args.sh` a failed simple command and
# the orchestrator exits 1 having printed NOTHING. Every source-time lib in this
# directory ends with this `:` for that reason.
:
