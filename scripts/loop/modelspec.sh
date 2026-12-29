#!/usr/bin/env bash
# shellcheck shell=bash
# scripts/loop/modelspec.sh — which program, local provider and model serve ONE model
# name that was given for this run: a flag, a `[model: <id>]` tag in plan.md, or
# --fallback-model.
#
# A model from the CONFIGURATION never passes through the name rules below: it goes to
# its configured runtime unchanged, whatever it is called, because a gateway may serve
# any name.
#
# Before the run a name that cannot be served is refused (validate_model_routing). In a
# run that has started it is reported and the default model is used
# (task_model_or_default): a tag written during the run never stops the loop.
#
# Sourced by agentware.sh before spawn.sh. Function definitions only.

_is_claude_model_name() {
  case "$(printf '%s' "$1" | tr '[:upper:]' '[:lower:]')" in
    haiku|haiku\[*|haiku@*|sonnet|sonnet\[*|sonnet@*|opus|opus\[*|opus@*|claude-*|"claude "*|*anthropic*) return 0 ;;
    *) return 1 ;;
  esac
}

_is_openai_cloud_model_name() {
  case "$(printf '%s' "$1" | tr '[:upper:]' '[:lower:]')" in
    gpt-oss-*) return 1 ;;
    gpt-4*|gpt-5*|o1|o1-*|o3|o3-*|o4|o4-*|codex|codex-*) return 0 ;;
    *) return 1 ;;
  esac
}

_is_local_oss_model_name() {
  case "$(printf '%s' "$1" | tr '[:upper:]' '[:lower:]')" in
    gpt-oss-*) return 0 ;;
    *) return 1 ;;
  esac
}

# _apply_model_spec <spec> <default-cli> <default-local>
# Resolve CLI + local provider + model ID together; pass unknown IDs through unchanged.
_apply_model_spec() {
  local spec="$1" def_cli="$2" def_local="$3"
  if [[ -z "$spec" ]]; then
    R_CLI="$def_cli"; R_MODEL=""; R_LOCAL="$def_local"; return 0
  fi
  case "$spec" in
    claude/*:*) echo "Error: 'claude' runtime does not support a local provider (spec '$spec')." >&2; return 1 ;;
    claude:*)   R_CLI="claude"; R_LOCAL=""; R_MODEL="${spec#claude:}" ;;
    codex/*:*)
      local rest="${spec#codex/}"
      R_CLI="codex"; R_LOCAL="${rest%%:*}"; R_MODEL="${rest#*:}"
      [[ -n "$R_LOCAL" ]] || { echo "Error: empty local provider in model spec '$spec'." >&2; return 1; } ;;
    codex:*)    R_CLI="codex"; R_LOCAL=""; R_MODEL="${spec#codex:}" ;;
    *)
      if _is_claude_model_name "$spec"; then      R_CLI="claude"; R_LOCAL=""; R_MODEL="$spec"
      elif _is_openai_cloud_model_name "$spec"; then R_CLI="codex";  R_LOCAL=""; R_MODEL="$spec"
      else R_CLI="$def_cli"; R_LOCAL="$def_local"; R_MODEL="$spec"
      fi ;;
  esac
  [[ -n "$R_MODEL" ]] || { echo "Error: empty model name in spec '$spec'." >&2; return 1; }
  if [[ -n "${RUN_HARNESS:-}" && "$R_CLI" != "$RUN_HARNESS" ]]; then
    echo "Error: --harness $RUN_HARNESS holds for the whole run, and '$spec' needs '$R_CLI'." >&2; return 1
  fi
  if [[ "$R_CLI" == codex && -z "$R_LOCAL" ]] && { _is_claude_model_name "$R_MODEL" || _is_local_oss_model_name "$R_MODEL"; }; then
    echo "Error: Codex cloud cannot serve model '$R_MODEL' (spec '$spec')." >&2; return 1
  elif [[ "$R_CLI" == codex && -n "$R_LOCAL" ]] && { _is_claude_model_name "$R_MODEL" || _is_openai_cloud_model_name "$R_MODEL"; }; then
    echo "Error: local provider '$R_LOCAL' cannot serve cloud model '$R_MODEL' (spec '$spec')." >&2; return 1
  elif [[ "$R_CLI" == claude ]] && { _is_openai_cloud_model_name "$R_MODEL" || _is_local_oss_model_name "$R_MODEL"; }; then
    echo "Error: 'claude' runtime cannot serve '$R_MODEL' (belongs to codex / local OSS)." >&2; return 1
  fi
}

# _role_axes <model given for this run> <configured model> <cli> <local>
# Sets R_CLI, R_MODEL and R_LOCAL for one phase.
_role_axes() {
  if [[ -n "$1" ]]; then
    _apply_model_spec "$1" "$3" "$4"
  else
    R_CLI="$3"; R_MODEL="$2"; R_LOCAL="$4"
  fi
}

# task_model_or_default — print the model of the first open task for a loop that is
# already running. Prints nothing, which means the default model, when the task has no
# tag, or when its tag cannot be read or served; the second case is logged.
task_model_or_default() {
  local tag R_CLI R_MODEL R_LOCAL
  if tag="$(current_task_model)"; then
    [[ -n "$tag" ]] || return 0
    if _apply_model_spec "$tag" "$MAIN_CLI" "${MAIN_LOCAL:-}" && command -v "$R_CLI" >/dev/null 2>&1; then
      printf '%s\n' "$tag"
      return 0
    fi
  fi
  log "⚠ Task $(current_task_id): its [model:] tag cannot be used; going on with the default model." >&2
}

_check_resolved_spec() {
  local label="$1" spec="$2" def_cli="$3" def_local="$4" R_CLI R_MODEL R_LOCAL
  _apply_model_spec "$spec" "$def_cli" "$def_local" || { echo "Error: invalid $label '$spec'." >&2; exit 1; }
  if [[ "${DRY_RUN:-false}" != true ]] && ! command -v "$R_CLI" >/dev/null 2>&1; then
    echo "Error: $label '$spec' resolves to '$R_CLI', which is not on PATH." >&2; exit 1
  fi
}

# validate_model_routing — fail at startup on incompatible CLI/model combos, missing binaries,
# invalid escalation thresholds, or unparseable `[model:` tags on open plan.md tasks.
validate_model_routing() {
  if declare -F validate_escalation_args >/dev/null 2>&1; then
    validate_escalation_args
  fi
  local row label m c l r2 line tag_model
  for row in "--pre-model|${CLI_PRE_MODEL:-}|$PRE_CLI|${PRE_LOCAL:-}" \
             "--main-model|${CLI_MAIN_MODEL:-}|$MAIN_CLI|${MAIN_LOCAL:-}" \
             "--post-model|${CLI_POST_MODEL:-}|$POST_CLI|${POST_LOCAL:-}" \
             "--fallback-model|${FALLBACK_MODEL:-}|$MAIN_CLI|${MAIN_LOCAL:-}"; do
    label="${row%%|*}"; r2="${row#*|}"
    m="${r2%%|*}"; r2="${r2#*|}"; c="${r2%%|*}"; l="${r2#*|}"
    [[ -n "$m" ]] || continue
    _check_resolved_spec "$label" "$m" "$c" "$l"
  done
  if [[ -z "${CLI_MAIN_MODEL:-}" && -f "${DOCS_DIR:-}/plan.md" ]]; then
    while IFS= read -r line; do
      tag_model="$(_parse_task_model_tag "$line")" || exit 1
      if [[ -n "$tag_model" ]]; then
        _check_resolved_spec "plan.md task tag" "$tag_model" "$MAIN_CLI" "${MAIN_LOCAL:-}"
      fi
    done < <(grep -E '^[[:space:]]*-[[:space:]]*(⬜|🟡)[[:space:]]*\*\*[0-9]' "$DOCS_DIR/plan.md" 2>/dev/null || true)
  fi
  return 0
}
