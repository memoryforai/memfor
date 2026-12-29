"""Tests for per-task model routing and iteration escalation (issue #3).

Sources and drives the real bash libraries (`args.sh`, `routing.sh`,
`markers.sh`, `spawn.sh`, `safety.sh`, `dryrun.sh`, `mainloop.sh`) against
synthetic plans and stubbed runtimes, with `AGENTWARE_*` env vars stripped
and `AGENTWARE_CONFIG_HOME` isolated in a temporary directory.

Runner: python3 -m unittest tests.integration.test_loop_model_routing -v
"""

import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from tests._paths import REPO_ROOT
from tests.integration._loop_model_support import (
    BASH, CLI_PATH, LoopModelCase, _isolated_env, _to_bash_path,
)


@unittest.skipUnless(BASH, "bash is required to test scripts/loop/*.sh")
class LoopModelRoutingTest(LoopModelCase):
    def test_current_task_model_matches_prefix_only(self):
        self._write_plan(
            "# Plan\n\n## Tasks\n\n"
            "- ✅ **1** [model: opus] Already done.\n"
            "  *Verify:* ok.\n"
            "- ⬜ **2** Document the [model: opus] tag syntax.\n"
            "  *Verify:* ok.\n"
        )
        rc, out = self._run_bash(
            'source "$LOOP_LIB_DIR/markers.sh"\n'
            'echo "id=$(current_task_id)"\n'
            'echo "model=[$(current_task_model)]"\n'
        )
        self.assertEqual(rc, 0, out)
        self.assertIn("id=2", out)
        self.assertIn("model=[]", out)

        self._write_plan(
            "# Plan\n\n## Tasks\n\n"
            "- ⬜ **1** [model: haiku] First task.\n"
            "  *Verify:* ok.\n"
            "- ⬜ **2** [model: opus] Second task.\n"
            "  *Verify:* ok.\n"
        )
        rc, out = self._run_bash(
            'source "$LOOP_LIB_DIR/markers.sh"\n'
            'echo "id=$(current_task_id):model=$(current_task_model)"\n'
        )
        self.assertEqual(rc, 0, out)
        self.assertIn("id=1:model=haiku", out)

    def test_current_task_model_accepts_complex_ids_and_reports_malformed(self):
        cases = [
            ("- 🟡 **2.1** [Model: gpt-oss-20b] Local task.\n", "gpt-oss-20b"),
            ("- ⬜ **3** [model: claude opus] Spaced alias.\n", "claude opus"),
            ("- ⬜ **4** [model: claude-opus-5-6[1m]] Nested brackets.\n", "claude-opus-5-6[1m]"),
            ("- ⬜ **5** [model: claude-sonnet-4-6@20260101] At version.\n", "claude-sonnet-4-6@20260101"),
        ]
        for line, expected in cases:
            self._write_plan("# Plan\n\n## Tasks\n\n" + line + "  *Verify:* ok.\n")
            rc, out = self._run_bash(
                'source "$LOOP_LIB_DIR/markers.sh"\n'
                'echo "model=$(current_task_model)"\n'
            )
            self.assertEqual(rc, 0, out)
            self.assertIn("model=" + expected, out)

        for bad_line in (
            "- ⬜ **1** [model: ] Empty id.\n",
            "- ⬜ **1** [model: opus Unclosed bracket.\n",
        ):
            self._write_plan("# Plan\n\n## Tasks\n\n" + bad_line + "  *Verify:* ok.\n")
            rc, out = self._run_bash(
                'source "$LOOP_LIB_DIR/markers.sh"\n'
                'current_task_model\n'
            )
            self.assertNotEqual(rc, 0, out)
            self.assertIn("Error:", out)

    def test_cli_flags_reject_missing_values_and_validate_escalate_after(self):
        for flag in ("--pre-model", "--main-model", "--post-model",
                     "--fallback-model", "--escalate-after"):
            rc, out = self._run_bash(
                'source "$LOOP_LIB_DIR/common.sh"\n'
                'source "$LOOP_LIB_DIR/usage.sh"\n'
                'set -- 261225-test-feat %s --dry-run\n'
                'source "$LOOP_LIB_DIR/args.sh"\n' % flag
            )
            self.assertNotEqual(rc, 0, out)
            self.assertIn("requires a value", out)

            rc, out = self._run_bash(
                'source "$LOOP_LIB_DIR/common.sh"\n'
                'source "$LOOP_LIB_DIR/usage.sh"\n'
                'set -- 261225-test-feat %s\n'
                'source "$LOOP_LIB_DIR/args.sh"\n' % flag
            )
            self.assertNotEqual(rc, 0, out)
            self.assertIn("requires a value", out)

        rc, out = self._run_bash(
            'source "$LOOP_LIB_DIR/common.sh"\n'
            'source "$LOOP_LIB_DIR/usage.sh"\n'
            'set -- 261225-test-feat --pre-model opus --main-model haiku '
            '--post-model sonnet --fallback-model opus --escalate-after 2\n'
            'source "$LOOP_LIB_DIR/args.sh"\n'
            'source "$LOOP_LIB_DIR/routing.sh"\n'
            'echo "pre=$PRE_MODEL main=$MAIN_MODEL post=$POST_MODEL fb=$FALLBACK_MODEL esc=$ESCALATE_AFTER"\n'
        )
        self.assertEqual(rc, 0, out)
        self.assertIn("pre=opus main=haiku post=sonnet fb=opus esc=2", out)

        rc, out = self._run_bash(
            'source "$LOOP_LIB_DIR/common.sh"\n'
            'source "$LOOP_LIB_DIR/usage.sh"\n'
            'source "$LOOP_LIB_DIR/safety.sh"\n'
            'FALLBACK_MODEL=opus; ESCALATE_AFTER=4\n'
            'validate_escalation_args\n'
        )
        self.assertNotEqual(rc, 0, out)
        self.assertIn("4", out)
        self.assertIn("3", out)

    def test_resolve_role_axes_and_validation_handle_codex_local_and_cloud(self):
        self._write_exe("claude", "exit 0\n")
        self._write_exe("codex", "exit 0\n")
        rc, out = self._run_bash(
            'CLI=claude; MODEL=""; PRE_CLI=claude; PRE_MODEL=opus; PRE_LOCAL=""\n'
            'MAIN_CLI=codex; MAIN_MODEL=gpt-oss-20b; MAIN_LOCAL=lmstudio\n'
            'POST_CLI=claude; POST_MODEL=opus; POST_LOCAL=""\n'
            'source "$LOOP_LIB_DIR/markers.sh"\n'
            'source "$LOOP_LIB_DIR/modelspec.sh"\n'
            'source "$LOOP_LIB_DIR/spawn.sh"\n'
            'show_axes() {\n'
            '  local R_CLI R_MODEL R_LOCAL; resolve_role_axes "$1"\n'
            '  echo "$2:$R_CLI:$R_LOCAL:$R_MODEL"\n'
            '}\n'
            'ACTIVE_MAIN_MODEL=""; show_axes main local_default\n'
            'ACTIVE_MAIN_MODEL="haiku"; show_axes main tag_haiku\n'
            'ACTIVE_MAIN_MODEL="opus"; show_axes main fallback_opus\n'
            'ACTIVE_MAIN_MODEL="codex/ollama:qwen2.5"; show_axes main explicit_ollama\n'
            'FALLBACK_MODEL="opus"; DRY_RUN=false; validate_model_routing; echo VALID_OK\n'
        )
        self.assertEqual(rc, 0, out)
        self.assertIn("local_default:codex:lmstudio:gpt-oss-20b", out)
        self.assertIn("tag_haiku:claude::haiku", out)
        self.assertIn("fallback_opus:claude::opus", out)
        self.assertIn("explicit_ollama:codex:ollama:qwen2.5", out)
        self.assertIn("VALID_OK", out)

        rc, out = self._run_bash(
            'CLI=claude; MODEL=""; PRE_CLI=claude; PRE_MODEL=""; PRE_LOCAL=""\n'
            'MAIN_CLI=claude; MAIN_MODEL=""; MAIN_LOCAL=""\n'
            'POST_CLI=claude; POST_MODEL=""; POST_LOCAL=""\n'
            'FALLBACK_MODEL="gpt-oss-20b"; DRY_RUN=true\n'
            'source "$LOOP_LIB_DIR/markers.sh"\n'
            'source "$LOOP_LIB_DIR/modelspec.sh"\n'
            'source "$LOOP_LIB_DIR/spawn.sh"\n'
            'validate_model_routing\n'
        )
        self.assertNotEqual(rc, 0, out)
        self.assertIn("gpt-oss-20b", out)

        # Regression: untagged open tasks must exit 0 under `set -e` in validate_model_routing.
        self._write_plan(
            "# Plan\n\n## Tasks\n\n"
            "- ⬜ **1** First untagged task.\n"
            "  *Verify:* ok.\n"
            "- ⬜ **2** Second untagged task.\n"
            "  *Verify:* ok.\n"
        )
        rc, out = self._run_bash(
            'CLI=claude; MODEL=""; PRE_CLI=claude; PRE_MODEL=""; PRE_LOCAL=""\n'
            'MAIN_CLI=claude; MAIN_MODEL=""; MAIN_LOCAL=""\n'
            'POST_CLI=claude; POST_MODEL=""; POST_LOCAL=""\n'
            'FALLBACK_MODEL=""; DRY_RUN=false\n'
            'source "$LOOP_LIB_DIR/markers.sh"\n'
            'source "$LOOP_LIB_DIR/modelspec.sh"\n'
            'source "$LOOP_LIB_DIR/spawn.sh"\n'
            'validate_model_routing\n'
            'echo UNTAGGED_VALID_OK\n'
        )
        self.assertEqual(rc, 0, out)
        self.assertIn("UNTAGGED_VALID_OK", out)

    def test_unknown_and_alias_models_pass_through_in_dryrun(self):
        self._write_plan(
            "# Plan\n\n## Tasks\n\n"
            "- ⬜ **1** Plain task.\n"
            "  *Verify:* ok.\n"
        )
        bedrock_arn = "arn:aws:bedrock:us-east-1:123456789012:inference-profile/custom-model"
        for model_id in ("fable", "opusplan", "best", "glm-4.6", bedrock_arn):
            rc, out = self._run_bash(
                'source "$LOOP_LIB_DIR/common.sh"\n'
                'source "$LOOP_LIB_DIR/usage.sh"\n'
                'set -- 261225-test-feat --dry-run\n'
                'source "$LOOP_LIB_DIR/args.sh"\n'
                'source "$LOOP_LIB_DIR/routing.sh"\n'
                'INITIALIZED=false; STATE_DIR="$DOCS_DIR/.loop"; FEATURE_UPPER="TEST"\n'
                'PRE_PROMPT="pre"; MAIN_PROMPT="main"; POST_PROMPT="post"\n'
                'source "$LOOP_LIB_DIR/markers.sh"\n'
                'source "$LOOP_LIB_DIR/safety.sh"\n'
                'source "$LOOP_LIB_DIR/modelspec.sh"\n'
                'source "$LOOP_LIB_DIR/spawn.sh"\n'
                'validate_model_routing\n'
                'source "$LOOP_LIB_DIR/dryrun.sh"\n',
                extra_env={"AGENTWARE_MODEL": model_id},
            )
            self.assertEqual(rc, 0, f"{model_id}: {out}")
            self.assertIn("Runtime (main):  claude model=" + model_id, out)
            self.assertIn("--model " + model_id, out)

    def test_escalation_counts_active_task_iterations_with_edits_and_stall_abort_works(self):
        rc, out = self._run_bash(
            'source "$LOOP_LIB_DIR/common.sh"\n'
            'source "$LOOP_LIB_DIR/markers.sh"\n'
            'source "$LOOP_LIB_DIR/safety.sh"\n'
            'LIVE_LOG="' + _to_bash_path(os.path.join(self.tmp, "live.log")) + '"\n'
            'DOCS_DIR="' + _to_bash_path(self.docs) + '"\n'
            'cat > "$DOCS_DIR/plan.md" <<\'EOF\'\n'
            '- ⬜ **1** [model: haiku] Spin with edits.\n'
            'EOF\n'
            'MAIN_CLI=claude; MAIN_MODEL=haiku; ACTIVE_MAIN_MODEL=haiku\n'
            'FALLBACK_MODEL=opus; ESCALATE_AFTER=2; NOPROGRESS_LIMIT=2\n'
            'active_task_id=1; task_iterations=0; task_escalated=false; noprogress_streak=1\n'
            'check_task_escalation\n'
            'echo "t1:iter=$task_iterations:model=$ACTIVE_MAIN_MODEL:esc=$task_escalated:now=$_escalated_now"\n'
            'check_task_escalation\n'
            'echo "t2:iter=$task_iterations:model=$ACTIVE_MAIN_MODEL:esc=$task_escalated:now=$_escalated_now:streak=$noprogress_streak"\n'
            'progress_signature() { echo "unchanged"; }\n'
            'check_no_progress 3 "unchanged"\n'
            'check_no_progress 4 "unchanged"\n'
        )
        self.assertNotEqual(rc, 0)
        self.assertIn("t1:iter=1:model=haiku:esc=false:now=false", out)
        self.assertIn("t2:iter=2:model=opus:esc=true:now=true:streak=0", out)
        self.assertIn("AW_NOPROGRESS_ABORT", out)

    def test_dryrun_respects_plan_tag_and_lets_cli_main_model_override(self):
        self._write_plan(
            "# Plan\n\n## Tasks\n\n"
            "- ⬜ **1** [model: haiku] Cheap task.\n"
            "  *Verify:* ok.\n"
        )
        rc, out = self._run_bash(
            'source "$LOOP_LIB_DIR/common.sh"\n'
            'source "$LOOP_LIB_DIR/usage.sh"\n'
            'set -- 261225-test-feat --fallback-model opus --escalate-after 2 --dry-run\n'
            'source "$LOOP_LIB_DIR/args.sh"\n'
            'source "$LOOP_LIB_DIR/routing.sh"\n'
            'INITIALIZED=false; STATE_DIR="$DOCS_DIR/.loop"; FEATURE_UPPER="TEST"\n'
            'PRE_PROMPT="pre"; MAIN_PROMPT="main"; POST_PROMPT="post"\n'
            'source "$LOOP_LIB_DIR/markers.sh"\n'
            'source "$LOOP_LIB_DIR/modelspec.sh"\n'
            'source "$LOOP_LIB_DIR/spawn.sh"\n'
            'source "$LOOP_LIB_DIR/dryrun.sh"\n'
        )
        self.assertEqual(rc, 0, out)
        self.assertIn("Runtime (main):  claude", out)
        self.assertIn("Fallback model:  opus (escalate after 2 iteration(s))", out)
        self.assertIn("Next task model: haiku (from plan.md)", out)
        self.assertIn("--model haiku", out)

        rc, out = self._run_bash(
            'source "$LOOP_LIB_DIR/common.sh"\n'
            'source "$LOOP_LIB_DIR/usage.sh"\n'
            'set -- 261225-test-feat --main-model sonnet --fallback-model opus --dry-run\n'
            'source "$LOOP_LIB_DIR/args.sh"\n'
            'source "$LOOP_LIB_DIR/routing.sh"\n'
            'INITIALIZED=false; STATE_DIR="$DOCS_DIR/.loop"; FEATURE_UPPER="TEST"\n'
            'PRE_PROMPT="pre"; MAIN_PROMPT="main"; POST_PROMPT="post"\n'
            'source "$LOOP_LIB_DIR/markers.sh"\n'
            'source "$LOOP_LIB_DIR/modelspec.sh"\n'
            'source "$LOOP_LIB_DIR/spawn.sh"\n'
            'source "$LOOP_LIB_DIR/dryrun.sh"\n'
        )
        self.assertEqual(rc, 0, out)
        self.assertIn("--main-model overrides plan.md 'haiku'", out)
        self.assertIn("--model sonnet", out)
        self.assertNotIn("--model haiku", out)

    def test_run_main_loop_per_task_model_escalation_on_edits_and_reset(self):
        repo, docs, state = self._setup_loop_repo(
            "# Plan\n\n## Tasks\n\n"
            "- ⬜ **1** [model: haiku] First task.\n"
            "  *Verify:* ok.\n"
            "- ⬜ **2** [model: sonnet] Second task.\n"
            "  *Verify:* ok.\n"
        )
        invocations = os.path.join(state, "invocations.log")
        self._write_exe("claude", '''
model=""
while [[ $# -gt 0 ]]; do
  if [[ "$1" == "--model" ]]; then model="$2"; shift 2; else shift; fi
done
printf 'claude:%s\\n' "$model" >> "$AW_INVOCATIONS"
count=$(wc -l < "$AW_INVOCATIONS" | tr -d ' ')
if [[ "$count" -lt 3 ]]; then
  echo "edit-$count" >> "$AW_REPO/app.txt"
elif [[ "$count" -eq 3 ]]; then
  sed 's/^- ⬜ \\*\\*1\\*\\*/- ✅ **1**/' "$AW_PLAN" > "$AW_PLAN.tmp" && mv "$AW_PLAN.tmp" "$AW_PLAN"
else
  sed 's/^- ⬜ \\*\\*2\\*\\*/- ✅ **2**/' "$AW_PLAN" > "$AW_PLAN.tmp" && mv "$AW_PLAN.tmp" "$AW_PLAN"
  : > "$STATE_DIR/.done"
fi
''')
        rc, out = self._run_bash(
            'source "$LOOP_LIB_DIR/common.sh"\n'
            'source "$LOOP_LIB_DIR/usage.sh"\n'
            'set -- 261225-test-feat --fallback-model opus --escalate-after 2 --max-iterations 6 --no-stream\n'
            'source "$LOOP_LIB_DIR/args.sh"\n'
            'source "$LOOP_LIB_DIR/routing.sh"\n'
            'source "$LOOP_LIB_DIR/preflight.sh"\n'
            'source "$LOOP_LIB_DIR/prompts.sh"\n'
            'source "$LOOP_LIB_DIR/prompts-post.sh"\n'
            'source "$LOOP_LIB_DIR/markers.sh"\n'
            'source "$LOOP_LIB_DIR/metrics.sh"\n'
            'source "$LOOP_LIB_DIR/outcome.sh"\n'
            'source "$LOOP_LIB_DIR/safety.sh"\n'
            'source "$LOOP_LIB_DIR/modelspec.sh"\n'
            'source "$LOOP_LIB_DIR/spawn.sh"\n'
            'validate_model_routing\n'
            'source "$LOOP_LIB_DIR/mainloop.sh"\n'
            'sleep() { :; }\n'
            'run_main_loop\n',
            cwd=repo,
            extra_env={
                "AW_INVOCATIONS": _to_bash_path(invocations),
                "AW_PLAN": _to_bash_path(os.path.join(docs, "plan.md")),
                "AW_REPO": _to_bash_path(repo),
            },
        )
        self.assertEqual(rc, 0, out)
        with open(invocations, encoding="utf-8") as f:
            recorded = f.read().splitlines()
        self.assertEqual(recorded, ["claude:haiku", "claude:haiku", "claude:opus", "claude:sonnet"])

    def test_run_main_loop_codex_local_escalates_to_cloud_claude_and_cli_beats_tag(self):
        repo, docs, state = self._setup_loop_repo(
            "# Plan\n\n## Tasks\n\n"
            "- ⬜ **1** [model: haiku] Local task overridden by --main-model.\n"
            "  *Verify:* ok.\n"
            "- ⬜ **2** Untagged task returns to local.\n"
            "  *Verify:* ok.\n"
        )
        invocations = os.path.join(state, "invocations.log")
        self._write_exe("codex", '''
model="" local_p=""
while [[ $# -gt 0 ]]; do
  case "$1" in
    --model) model="$2"; shift 2 ;;
    --local-provider) local_p="$2"; shift 2 ;;
    *) shift ;;
  esac
done
printf 'codex:%s:%s\\n' "$local_p" "$model" >> "$AW_INVOCATIONS"
count=$(wc -l < "$AW_INVOCATIONS" | tr -d ' ')
if [[ "$count" -lt 3 ]]; then
  echo "local-try-$count" >> "$AW_REPO/app.txt"
else
  sed 's/^- ⬜ \\*\\*2\\*\\*/- ✅ **2**/' "$AW_PLAN" > "$AW_PLAN.tmp" && mv "$AW_PLAN.tmp" "$AW_PLAN"
  : > "$STATE_DIR/.done"
fi
''')
        self._write_exe("claude", '''
model=""
while [[ $# -gt 0 ]]; do
  if [[ "$1" == "--model" ]]; then model="$2"; shift 2; else shift; fi
done
printf 'claude::%s\\n' "$model" >> "$AW_INVOCATIONS"
sed 's/^- ⬜ \\*\\*1\\*\\*/- ✅ **1**/' "$AW_PLAN" > "$AW_PLAN.tmp" && mv "$AW_PLAN.tmp" "$AW_PLAN"
''')
        rc, out = self._run_bash(
            'source "$LOOP_LIB_DIR/common.sh"\n'
            'source "$LOOP_LIB_DIR/usage.sh"\n'
            'set -- 261225-test-feat --main-model gpt-oss-20b --fallback-model opus --escalate-after 2 --max-iterations 6 --no-stream\n'
            'source "$LOOP_LIB_DIR/args.sh"\n'
            'source "$LOOP_LIB_DIR/routing.sh"\n'
            'source "$LOOP_LIB_DIR/preflight.sh"\n'
            'source "$LOOP_LIB_DIR/prompts.sh"\n'
            'source "$LOOP_LIB_DIR/prompts-post.sh"\n'
            'source "$LOOP_LIB_DIR/markers.sh"\n'
            'source "$LOOP_LIB_DIR/metrics.sh"\n'
            'source "$LOOP_LIB_DIR/outcome.sh"\n'
            'source "$LOOP_LIB_DIR/safety.sh"\n'
            'source "$LOOP_LIB_DIR/modelspec.sh"\n'
            'source "$LOOP_LIB_DIR/spawn.sh"\n'
            'validate_model_routing\n'
            'source "$LOOP_LIB_DIR/mainloop.sh"\n'
            'sleep() { :; }\n'
            'run_main_loop\n',
            cwd=repo,
            extra_env={
                "AGENTWARE_MAIN_CLI": "codex",
                "AGENTWARE_MAIN_LOCAL": "lmstudio",
                "AGENTWARE_PRE_CLI": "claude",
                "AGENTWARE_POST_CLI": "claude",
                "AW_INVOCATIONS": _to_bash_path(invocations),
                "AW_PLAN": _to_bash_path(os.path.join(docs, "plan.md")),
                "AW_REPO": _to_bash_path(repo),
            },
        )
        self.assertEqual(rc, 0, out)
        with open(invocations, encoding="utf-8") as f:
            recorded = f.read().splitlines()
        self.assertEqual(recorded, [
            "codex:lmstudio:gpt-oss-20b",
            "codex:lmstudio:gpt-oss-20b",
            "claude::opus",
            "codex:lmstudio:gpt-oss-20b",
        ])


class PlanLintModelAnnotationTest(unittest.TestCase):
    def test_plan_with_per_task_model_tags_lints_clean_strict_even_when_env_polluted(self):
        from tests.unit.ops._plan_lint_support import GOOD_PLAN

        tmp = tempfile.mkdtemp(prefix="aw-plan-model-lint-")
        cfg_home = os.path.join(tmp, "cfg")
        os.makedirs(cfg_home)
        self.addCleanup(shutil.rmtree, tmp, True)
        tagged = GOOD_PLAN.replace(
            "- ⬜ **1**", "- ⬜ **1** [model: haiku]"
        ).replace(
            "- ⬜ **2**", "- ⬜ **2** [model: claude-opus-5-6[1m]]"
        )
        plan_path = os.path.join(tmp, "plan.md")
        with open(plan_path, "w", encoding="utf-8") as f:
            f.write(tagged)
        with mock.patch.dict(os.environ, {"AGENTWARE_KB_MODE": "team", "AGENTWARE_MAIN_CLI": "codex"}):
            env = _isolated_env(tmp, cfg_home)
        proc = subprocess.run(
            [sys.executable, CLI_PATH, "plan", "lint", "--path", plan_path, "--strict"],
            cwd=REPO_ROOT, env=env,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            text=True, encoding="utf-8", errors="replace",
        )
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)


if __name__ == "__main__":
    unittest.main()
