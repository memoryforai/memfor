"""Which program serves a model name, and that no tag stops a running loop.

Drives the real `scripts/loop/modelspec.sh`, `spawn.sh` and `mainloop.sh` with stand-ins
for the runtimes.

Runner: python3 -m unittest tests.integration.test_loop_modelspec -v
"""

import os
import shutil
import unittest

from tests.integration._loop_model_support import BASH, LoopModelCase, _to_bash_path


@unittest.skipUnless(BASH, "bash is required to test scripts/loop/*.sh")
class LoopModelSpecTest(LoopModelCase):
    def test_configured_model_keeps_its_configured_runtime(self):
        self._write_plan("# Plan\n\n## Tasks\n\n- ⬜ **1** Plain task.\n  *Verify:* ok.\n")
        # Behind a gateway or an own provider a runtime serves any name, so none of
        # these may switch the program or be refused.
        cases = [
            ("claude", "", "gpt-5.5"), ("claude", "", "gpt-oss-120b"), ("claude", "", "codex-mini"),
            ("codex", "", "claude-sonnet-5-6"), ("codex", "", "gpt-oss-120b"),
            ("codex", "lmstudio", "gpt-5.5"), ("codex", "ollama", "claude-sonnet-5-6"),
        ]
        for cli, local, model in cases:
            rc, out = self._run_bash(
                'CLI=claude; MODEL=""; PRE_CLI=claude; PRE_MODEL=""; PRE_LOCAL=""\n'
                'POST_CLI=claude; POST_MODEL=""; POST_LOCAL=""; DRY_RUN=true\n'
                'source "$LOOP_LIB_DIR/markers.sh"\n'
                'source "$LOOP_LIB_DIR/modelspec.sh"\n'
                'source "$LOOP_LIB_DIR/spawn.sh"\n'
                'validate_model_routing\n'
                'resolve_role_axes main\n'
                'echo "axes:$R_CLI:$R_LOCAL:$R_MODEL"\n',
                extra_env={"MAIN_CLI": cli, "MAIN_LOCAL": local, "MAIN_MODEL": model},
            )
            self.assertEqual(rc, 0, "%s %s: %s" % (cli, model, out))
            self.assertIn("axes:%s:%s:%s\n" % (cli, local, model), out)

    def test_tag_written_during_the_run_never_stops_the_loop(self):
        # Step 1 closes task 1 and writes a tag into task 2, as an agent may do.
        cases = [("[model: haiku", "default"), ("[model: ]", "default"),
                 ("[model: codex:gpt-5.5]", "default"), ("[model: haiku]", "haiku")]
        for tag, expected in cases:
            with self.subTest(tag=tag):
                shutil.rmtree(os.path.join(self.tmp, "repo"), True)
                repo, docs, state = self._setup_loop_repo(
                    "# Plan\n\n## Tasks\n\n- ⬜ **1** First.\n  *Verify:* ok.\n"
                    "- ⬜ **2** Second.\n  *Verify:* ok.\n")
                invocations = os.path.join(state, "invocations.log")
                for leftover in (invocations, os.path.join(state, ".done")):
                    if os.path.exists(leftover):
                        os.remove(leftover)
                self._write_exe("claude", '''
model=default
while [[ $# -gt 0 ]]; do
  if [[ "$1" == "--model" ]]; then model="$2"; shift 2; else shift; fi
done
echo "$model" >> "$AW_INVOCATIONS"
if [[ "$(wc -l < "$AW_INVOCATIONS" | tr -d ' ')" -eq 1 ]]; then
  sed -e 's/^- ⬜ \\*\\*1\\*\\*/- ✅ **1**/' -e "s/^- ⬜ \\*\\*2\\*\\*/- ⬜ **2** $AW_TAG/" "$AW_PLAN" > "$AW_PLAN.tmp"
else
  sed 's/^- ⬜ \\*\\*2\\*\\*/- ✅ **2**/' "$AW_PLAN" > "$AW_PLAN.tmp"
  : > "$STATE_DIR/.done"
fi
mv "$AW_PLAN.tmp" "$AW_PLAN"
''')
                libs = ("routing", "preflight", "prompts", "prompts-post", "markers", "metrics",
                        "outcome", "safety", "modelspec", "spawn")
                rc, out = self._run_bash(
                    'source "$LOOP_LIB_DIR/common.sh"\n'
                    'source "$LOOP_LIB_DIR/usage.sh"\n'
                    'set -- 261225-test-feat --max-iterations 6 --no-stream\n'
                    'source "$LOOP_LIB_DIR/args.sh"\n'
                    + "".join('source "$LOOP_LIB_DIR/%s.sh"\n' % lib for lib in libs)
                    + 'command() { [[ "$2" == codex ]] && return 1; builtin command "$@"; }\n'
                    'validate_model_routing\n'
                    'source "$LOOP_LIB_DIR/mainloop.sh"\n'
                    'sleep() { :; }\n'
                    'run_main_loop\n',
                    cwd=repo,
                    extra_env={
                        "AW_INVOCATIONS": _to_bash_path(invocations),
                        "AW_PLAN": _to_bash_path(os.path.join(docs, "plan.md")),
                        "AW_TAG": tag,
                    },
                )
                self.assertEqual(rc, 0, out)
                with open(invocations, encoding="utf-8") as f:
                    self.assertEqual(f.read().split(), ["default", expected], out)
                self.assertEqual("cannot be used" in out, expected == "default", out)


if __name__ == "__main__":
    unittest.main()
