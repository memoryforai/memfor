#!/usr/bin/env bash
# shellcheck shell=bash
# scripts/loop/kbsync.sh — commit + push the knowledge base as the LAST step of the
# loop, AFTER the post phase (feature 260625-autocommit-post-phase-fix, Phase 1).
#
# This was previously the tail of run_post_hooks, which executes BEFORE
# `run_phase "post"`; the post phase writes MORE KB files (assessment.md,
# benchmarks/history.jsonl + SCORECARD.md rows, .loop/ state), so committing inside
# run_post_hooks always left an uncommitted tail. Running it here captures the
# assessment + its ledger rows in the SAME commit, on BOTH the post-ran and
# --skip-post paths (C-1/C-2).
#
# Sourced by agentware.sh AFTER hooks.sh (kb_autocommit_enabled / kb_push_enabled).
# Function definitions and one assignment, so sourcing standalone under `set -e`
# exits 0.
#
# A run that has done its work is finished, also when its notes are not on the server
# or not in git yet: the toolkit says why, the next save tries again, and the last line
# of the run says it once more (KB_SYNC_LEFT). No agent and no merge prompt takes part:
# `kb-git push` never stops half-way.
#
# KB commit discipline (feature 260625-kb-git-sync, Task 2.1; default-ON flip
# 260625-kb-autocommit-default, Task 3.1). ON BY DEFAULT — gated on the resolved
# setting (env → config → default ON; operator consent captured at onboarding
# satisfies R-GIT-01, and the per-run env override C-3 is the escape hatch). The
# zero-knowledge-loss gate in run_post_hooks already passed, so nothing commits
# until every LEARNED: marker is promoted and the index is valid. Scope is the KB
# repo ONLY (C-1) — the CLI refuses to stage the project/package. No-ops on a
# non-tracked KB or no upstream (C-2) or a clean tree. logs/ and .loop/ are
# gitignored (C-3/C-4) so transcripts and ephemeral loop state are never staged.
# The commit-message scope tag is the feature name with its leading YYMMDD- date
# stripped.

# What the last line of the run has to add; empty when nothing is left to do.
KB_SYNC_LEFT=""

# plan_stays_here — does git ignore the plan of this run? Then neither its name nor its
# title goes to everybody: not as the message or the tag of a commit, not in the fleet line.
plan_stays_here() {
  git -C "$DOCS_DIR" check-ignore -q plan.md 2>/dev/null
}

# emit_fleet_line — write+STAGE the ONE committed terminal event of this run (R-ORG-06).
#
# The local twin is emit_terminal_metric (outcome.sh), which appends the same
# terminal facts to $METRICS_LOG. That log is gitignored and machine-local, so it
# answers "how did MY runs go" and can never answer the question fleet
# observability exists for — "how is the fleet going" — which needs the event to
# survive into the shared history other clones can read. Hence a SECOND sink that
# is committed, one file per RUN, so the lines of two runs never meet in a merge, also
# those of one person on two computers, and stamped with steering_sha as the causal join key.
#
# Best-effort by construction: an unserved verb, a flat KB or any failure returns 0.
# Telemetry may never be the reason a run fails. `fleet-emit` itself no-ops on a
# non-org knowledge dir, so a single-operator install is byte-identical (R-ORG-04);
# the --help probe is what keeps this a no-op on a build that never ported the verb.
#
# Does NOT commit — the caller commits, so the line rides an EXISTING commit rather
# than making one of its own on the healthy path.
emit_fleet_line() {
  [[ -x scripts/agentware ]] || return 0
  scripts/agentware fleet-emit --help >/dev/null 2>&1 || return 0
  local done_n open_n total promise name="$FEATURE_NAME"
  if plan_stays_here; then name=""; fi
  open_n="$(open_markers 2>/dev/null)" || open_n=""
  done_n=$(grep -cE '^[[:space:]]*-[[:space:]]*✅[[:space:]]*\*\*[0-9]' "$DOCS_DIR/plan.md" 2>/dev/null || true)
  total=$(( ${open_n:-0} + ${done_n:-0} ))
  if [[ -f "$STATE_DIR/.done" ]] || [[ "${open_n:-1}" -eq 0 ]]; then
    promise="signalled"
  else
    promise="pending"
  fi
  scripts/agentware fleet-emit \
    --outcome "$LOOP_OUTCOME" --feature "$name" \
    --ts "$(date -u '+%Y-%m-%dT%H:%M:%SZ')" \
    --iterations-used "${LOOP_ITERATIONS_USED:-0}" --max "${MAX_ITERATIONS:-0}" \
    --tasks-total "${total:-0}" --tasks-done "${done_n:-0}" \
    --promise-status "$promise" >/dev/null 2>&1 || true
}

# commit_fleet_sink_only — save JUST the fleet line on a FAILURE exit path. Called
# from loop_on_exit (outcome.sh) for the outcomes that exit BEFORE run_kb_sync ever
# runs.
#
# Those are exactly the outcomes fleet observability is FOR. A run that completes
# gets its line for free on the main KB commit; a run that hit the iteration cap or
# failed its post-hook exits first, so without this path the sink would record only
# successes and every aggregate over it would be a survivorship-biased flat line
# that looks healthy. It deliberately does NOT re-run the worklog-scan gate: a
# failed run legitimately has open markers, and blocking its terminal event on the
# gate it just failed is how the failure signal would be lost.
#
# `--only fleet` leaves every other pending KB edit where it is, and nothing is sent:
# the next save takes the commit along. A flat KB has no fleet/ and returns early. If
# the line cannot go into git now, the toolkit says why and the exit code stays.
commit_fleet_sink_only() {
  [[ -x scripts/agentware ]] || return 0
  local kdir="${KDIR:-}"
  if [[ "${INITIALIZED:-false}" != true ]]; then
    kdir="$(scripts/agentware config --knowledge-dir-only 2>/dev/null || true)"
  fi
  [[ -z "$kdir" || ! -f "$kdir/.initialized" ]] && return 0
  emit_fleet_line
  [[ -d "$kdir/fleet" ]] || return 0
  local name="$FEATURE_NAME"
  if plan_stays_here; then name="a plan that git ignores"; fi
  scripts/agentware kb-git commit --only fleet --tag fleet \
    --message "terminal $LOOP_OUTCOME for $name" || true
  FLEET_SINK_COMMITTED=true
}

run_kb_sync() {
  if [[ ! -x scripts/agentware ]]; then
    return 0
  fi

  # The memory of a run stays the same. One that began before onboarding looks again.
  local kdir="${KDIR:-}"
  if [[ "${INITIALIZED:-false}" != true ]]; then
    kdir="$(scripts/agentware config --knowledge-dir-only 2>/dev/null || true)"
  fi
  if [[ -z "$kdir" ]] || [[ ! -f "$kdir/.initialized" ]]; then
    return 0
  fi

  if kb_autocommit_enabled; then
    # Promote-before-commit (feature 260625-autocommit-post-phase-fix, Task 1.2).
    # The post phase (run AFTER run_post_hooks' gate) may have appended new
    # `> LEARNED:` markers to the worklog (e.g. the self-assessment's findings).
    # Re-run the zero-knowledge-loss gate HERE so any post-phase marker is caught
    # and promoted before it gets committed. Fast no-op PASS when the worklog is
    # clean — it delegates to the same `worklog scan` detector as run_post_hooks.
    log "[kb-sync] scripts/agentware worklog scan (re-check — promote-before-commit)"
    if ! scripts/agentware worklog scan --path "$DOCS_DIR/worklog.md"; then
      echo "Error: [kb-sync] unpromoted '> LEARNED:' / '> DECISION:' markers remain in $DOCS_DIR/worklog.md"
      echo "(added after the post-hook gate — likely by the post phase)."
      echo "Promote each via: scripts/agentware learn ... (LEARNED) or scripts/agentware decide ... (DECISION)."
      echo "Nothing was committed — zero knowledge loss is enforced before the KB commit."
      exit 1
    fi

    local kb_tag="${FEATURE#[0-9][0-9][0-9][0-9][0-9][0-9]-}" private=""
    if plan_stays_here; then private=1 kb_tag="kb"; fi

    # Meaningful commit subject (feature 260625-autocommit-message-fix, Task 1.1).
    # Instead of the generic "sync <dirs> (N files)" boilerplate, describe WHAT
    # feature was worked on using the plan's one-line title. Deterministic — read
    # a file, no LLM/network (preserves the moat). Robust fallback (C-2): if no
    # plan title is available, omit --message so the CLI builds its
    # changed-knowledge-entry / dir-list summary, and keep the default `chore`.
    local kb_msg_args=()
    local plan_title=""
    if [[ -f "$DOCS_DIR/plan.md" && -z "$private" ]]; then
      # First "# Plan: <title>" line (any leading #'s); strip the marker, trim
      # surrounding whitespace, and truncate so the subject stays one sane line.
      plan_title="$(sed -n 's/^#*[[:space:]]*Plan:[[:space:]]*//p' "$DOCS_DIR/plan.md" | head -1)"
      plan_title="$(printf '%s' "$plan_title" | tr -d '\r' | sed -e 's/^[[:space:]]*//' -e 's/[[:space:]]*$//')"
      if [[ ${#plan_title} -gt 72 ]]; then
        plan_title="$(printf '%s' "${plan_title:0:69}" | sed -e 's/[[:space:]]*$//')..."
      fi
    fi
    if [[ -n "$plan_title" ]]; then
      kb_msg_args=(--type feat --message "$plan_title")
    fi

    # Committed fleet sink (R-ORG-06): write+STAGE the terminal event HERE, before
    # the commit, so it rides the SAME commit. NOT in the EXIT trap — that fires
    # after the push and would leave the tree permanently dirty. Mark it committed
    # so the trap's failure-path fallback cannot emit a second line for this run.
    emit_fleet_line
    FLEET_SINK_COMMITTED=true

    log "[kb-sync] scripts/agentware kb-git commit (KB autocommit, tag: $kb_tag)"
    # bash 3.2 of the Mac takes an empty list for an unset one under `set -u`.
    if ! scripts/agentware kb-git commit --tag "$kb_tag" \
        ${kb_msg_args[@]+"${kb_msg_args[@]}"}; then
      # One file that stays out never stops the others, so what is in git is sent.
      KB_SYNC_LEFT="not all of its notes are in git yet"
      log "[kb-sync] $KB_SYNC_LEFT, see the reason above. The next save tries again."
    fi

    # Push is gated on AGENTWARE_KB_PUSH alone (feature 260630-kb-push-flag, Task 3):
    # commit-on/push-off commits locally without publishing. A KB without git or
    # without a server is a graceful no-op inside the CLI (C-4).
    if kb_push_enabled; then
      log "[kb-sync] scripts/agentware kb-git push (send the notes, bring the news)"
      kb_sync_push
    else
      log "[kb-sync] KB push disabled (AGENTWARE_KB_PUSH=0) — committed locally, NOT pushed; send it with: scripts/agentware kb-git push"
    fi
  else
    log "[kb-sync] KB autocommit disabled (resolved AGENTWARE_KB_AUTOCOMMIT=0 — config opt-out or per-run env override) — leaving the KB uncommitted/unpushed."
  fi
}

# kb_sync_push — send what is in git here and bring the news of the others. "Not sent"
# and "laid aside" are lines in the log, never a failed run: always returns 0. What the
# toolkit says to a person (stderr) goes straight to the log; its last line says whether
# all of it is on the server.
kb_sync_push() {
  local said rc=0
  said="$(scripts/agentware kb-git push)" || rc=$?
  if [[ -n "$said" ]]; then printf '%s\n' "$said"; fi
  if [[ $rc -ne 0 || "$said" == *"(not sent;"* ]]; then
    KB_SYNC_LEFT="${KB_SYNC_LEFT:+$KB_SYNC_LEFT, }not sent yet"
    log "[kb-sync] not sent yet, see the reason above. The next save tries again."
  fi
}
