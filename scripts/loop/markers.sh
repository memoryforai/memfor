#!/usr/bin/env bash
# shellcheck shell=bash
# scripts/loop/markers.sh — plan.md task-marker readers and the zero-knowledge-loss
# check that gate loop completion.
#
# Sourced by agentware.sh; function definitions only, so sourcing standalone under
# `set -e` exits 0. `open_markers` has 10 call sites and is the single ⬜|🟡 grep in
# the tree — see the byte-identity contract on it below.

# Count remaining open task markers (⬜ not-started, 🟡 in-progress) in plan.md.
# CONTRACT: the grep -cE pattern below is the canonical task-marker regex. It MUST
# stay byte-identical to PLAN_TASK_MARKER_RE in scripts/agentware (the linter derives
# its Python form from those same POSIX-ERE bytes). The byte-identity is pinned by the
# contract test in tests/unit/ops/test_plan_lint.py (locates this line by the `⬜|🟡` token).
#
# Without a plan.md, or with an empty one, there is no number: it says nothing and returns 1.
# "0" would mean that everything is done.
open_markers() {
  local n
  [[ -f "$DOCS_DIR/plan.md" && -s "$DOCS_DIR/plan.md" ]] || return 1
  n=$(grep -cE '^[[:space:]]*-[[:space:]]*(⬜|🟡)[[:space:]]*\*\*[0-9]' "$DOCS_DIR/plan.md" 2>/dev/null || true)
  echo "${n:-0}"
}

# require_plan — after every step, and before the run is called done: a run whose plan is
# gone (its folder was moved or deleted, the memory is no longer there, the file is empty)
# has failed. It is never "nothing left to do".
require_plan() {
  [[ ! -f "$DOCS_DIR/plan.md" || ! -s "$DOCS_DIR/plan.md" ]] || return 0
  echo "Error: the plan of this run is gone or empty: $DOCS_DIR/plan.md"
  echo "The run is NOT complete. Put the plan back and run it again."
  LOOP_OUTCOME="unknown"
  notify "stopped, its plan is gone"
  exit 1
}

# snapshot_task_states — print "<task_id> <state>" lines for EVERY plan.md task
# marker, where state ∈ {open(⬜), started(🟡), done(✅)}. Reuses the SAME canonical
# marker shape as open_markers / the linter (a `- <emoji> **<id>**` line) so the id
# set stays consistent. Pure read-only; empty output on an unreadable plan.
snapshot_task_states() {
  grep -E '^[[:space:]]*-[[:space:]]*(⬜|🟡|✅)[[:space:]]*\*\*[0-9]' "$DOCS_DIR/plan.md" 2>/dev/null \
    | sed -E 's/^[[:space:]]*-[[:space:]]*(⬜|🟡|✅)[[:space:]]*\*\*([0-9][0-9.]*)\*\*.*/\2 \1/' \
    | sed -e 's/ ⬜$/ open/' -e 's/ 🟡$/ started/' -e 's/ ✅$/ done/' \
    || true
}

# active_task_line — print the first open (⬜/🟡) task line in plan.md, or empty.
# Uses grep -m1 -E (never grep -cE) so open_markers stays the sole `grep -cE` site.
active_task_line() {
  [[ -f "${DOCS_DIR:-}/plan.md" ]] || return 0
  grep -m1 -E '^[[:space:]]*-[[:space:]]*(⬜|🟡)[[:space:]]*\*\*[0-9]' "$DOCS_DIR/plan.md" 2>/dev/null || true
}

# current_task_id — extract the numeric/phased task id from the first open task line.
current_task_id() {
  local line
  line="$(active_task_line)"
  [[ -n "$line" ]] || return 0
  printf '%s\n' "$line" | sed -E 's/^[[:space:]]*-[[:space:]]*(⬜|🟡)[[:space:]]*\*\*([0-9][0-9.]*)\*\*.*/\2/'
}

# way_to_review_again — what to type after a stop of the review step. Every task is ✅ by
# then, and a run without an open task ends with "nothing to do" before it reviews
# anything. So the last task is opened again: the run does it once more, then reviews.
way_to_review_again() {
  local last
  last="$(snapshot_task_states | sed -n 's/ done$//p' | tail -n 1)"
  if [[ "$last" =~ ^[0-9]+$ ]]; then
    echo "To review again, type: scripts/agentware${RUN_PLACE:-} plan set-status $FEATURE $last todo && ./agentware.sh $FEATURE${RUN_AGAIN:-}"
    echo "That does task $last once more and reviews after it. Without it a new run ends with 'nothing to do'."
  else    # `plan set-status` takes no number like 3.2
    echo "To review again, turn one ✅ in $DOCS_DIR/plan.md back into ⬜, then type: ./agentware.sh $FEATURE${RUN_AGAIN:-}"
  fi
}

# _parse_task_model_tag <task-line> — parse `[model: <id>]` ONLY as a prefix
# immediately after `**<id>**`. Supports spaces, `@` versions, CLI prefixes, and
# balanced inner `[...]` brackets (e.g. `claude-opus-5-6[1m]`). Reports malformed
# prefix tags to stderr and returns 1 so callers never silently fall back.
_parse_task_model_tag() {
  local line="$1" rest body="" val="" ch depth=1 i=0
  rest="$(printf '%s\n' "$line" | sed -E 's/^[[:space:]]*-[[:space:]]*(⬜|🟡)[[:space:]]*\*\*[0-9][0-9.]*\*\*[[:space:]]*//')"
  if [[ ! "$rest" =~ ^\[[[:space:]]*[Mm][Oo][Dd][Ee][Ll][[:space:]]*: ]]; then
    return 0
  fi
  body="${rest#"${BASH_REMATCH[0]}"}"
  while [[ $i -lt ${#body} ]]; do
    ch="${body:$i:1}"
    if [[ "$ch" == "[" ]]; then
      depth=$((depth + 1))
      val="${val}${ch}"
    elif [[ "$ch" == "]" ]]; then
      depth=$((depth - 1))
      if [[ $depth -eq 0 ]]; then
        break
      fi
      val="${val}${ch}"
    else
      val="${val}${ch}"
    fi
    i=$((i + 1))
  done
  if [[ $depth -ne 0 ]]; then
    echo "Error: unclosed [model: tag in task line: $line" >&2
    return 1
  fi
  val="$(printf '%s' "$val" | sed -E 's/^[[:space:]]+//; s/[[:space:]]+$//')"
  local _id_re='^[]a-zA-Z0-9._:/@[ +-]+$'
  if [[ -z "$val" || ! "$val" =~ $_id_re ]]; then
    echo "Error: unparseable [model: tag '$val' in task line: $line" >&2
    return 1
  fi
  printf '%s\n' "$val"
}

# current_task_model — extract optional `[model: <id>]` prefix from the first open task line.
current_task_model() {
  local line
  line="$(active_task_line)"
  [[ -n "$line" ]] || return 0
  _parse_task_model_tag "$line"
}

# Returns 0 if every '> LEARNED:' marker in the worklog is promoted (zero knowledge
# loss), non-zero if unpromoted markers remain. This REUSES the deterministic
# `worklog scan` gate — it does NOT reimplement detection. No-op PASS when the
# toolkit/worklog is absent or the workspace is not yet initialized (init state is
# re-resolved live, since onboarding may have run during the main phase).
#
# NOTE the `-x` guard: it FAILS OPEN by design (an absent toolkit cannot gate), which
# is why plan task 25 makes `chmod +x scripts/agentware` an invariant — a 0644
# entrypoint turns this gate into an unconditional PASS with nothing turning red.
learnings_promoted() {
  [[ -x scripts/agentware ]] || return 0
  local kdir="${KDIR:-}"
  # The memory of a run stays the same. Only one that began before onboarding looks again.
  if [[ "${INITIALIZED:-false}" != true ]]; then
    kdir="$(scripts/agentware config --knowledge-dir-only 2>/dev/null || true)"
  fi
  [[ -n "$kdir" && -f "$kdir/.initialized" ]] || return 0
  # Worklog-presence gate (Task 4, 260710-learning-repair-p1). A loop that
  # ACTUALLY RAN a task this session (LOOP_ITERATIONS_USED >= 1) MUST have left a
  # non-empty worklog (MAIN_PROMPT step 7) — the zero-knowledge-loss scan below
  # has nothing to gate on otherwise, and a silent no-op PASS is how capture
  # collapsed unnoticed. `-s` is false for BOTH a missing and an empty file.
  # Idleness stays valid: with 0 iterations (onboarding-only run) an absent
  # worklog keeps the lenient path.
  if [[ "${LOOP_ITERATIONS_USED:-0}" -ge 1 ]]; then
    if [[ ! -s "$DOCS_DIR/worklog.md" ]]; then
      echo "Error: worklog.md is missing or empty at $DOCS_DIR/worklog.md after ${LOOP_ITERATIONS_USED} main iteration(s) ran — a real run must leave a non-empty worklog (MAIN_PROMPT step 7)." >&2
      return 1
    fi
  else
    [[ -f "$DOCS_DIR/worklog.md" ]] || return 0
  fi
  scripts/agentware worklog scan --path "$DOCS_DIR/worklog.md" >/dev/null 2>&1
}
