"""The start of a loop is counted once, by the REAL agentware.sh.

The counter knows a loop by what the loop has set when it claims its plan: the live log
is there (scripts/loop/preflight.sh), the stage is not yet (phase.sh, mainloop.sh). If
that order changes, no loop would be counted, or every claim inside a step, and no unit
test would notice. So a stand-in agent runs here, and in its step it claims the plan
again, as a real agent might.

The operator's memory and settings are never touched: every AGENTWARE_ variable is taken
away, and HOME, the settings and the memory are temporary folders.

Runner:  python3 -m unittest tests.integration.test_loop_start_counted -v
"""

from tests._paths import REPO_ROOT

import datetime
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest

from tests._fixtures import build_synthetic_kb, run_cli

if os.path.join(REPO_ROOT, "scripts") not in sys.path:
    sys.path.insert(0, os.path.join(REPO_ROOT, "scripts"))

import agentware_lib.ops.metrics.usageloops as usageloops  # noqa: E402

FEATURE = "290101-counted-loop"
PLAN = """\
# Plan: a loop that is counted

## Target packages

- /tmp/aw-counted-loop-target

## Tasks

- \u2b1c **1** Update the knowledge base after building (`R-KB-*`).
  Run `scripts/agentware learn` then `scripts/agentware index validate`.
  *Verify:* `scripts/agentware index validate` exits 0.

- \u2b1c **2** [e2e] Run the end-to-end check.
  *Verify:* `./agentware.sh counted-loop` ends well.

## Acceptance criteria

- [ ] both tasks done

<promise>TASK_COMPLETE</promise>
"""

# In a main step it claims the plan again, finishes one task and writes the worklog.
STAND_IN = r"""#!/usr/bin/env bash
if printf '%s' "$*" | grep -q "find the next task marked"; then
  scripts/agentware plan claim "$FAKE_FEATURE" --actor loop >> "$FAKE_CLAIMS" 2>&1
  echo "exit code $?" >> "$FAKE_CLAIMS"
  sed -i.old '1,/⬜/s/⬜/✅/' "$FAKE_PLAN"
  echo "- did one task" >> "$FAKE_WORKLOG"
fi
echo "<promise>PRE_TASK_COMPLETE</promise>"
echo "<promise>TASK_COMPLETE</promise>"
echo "<promise>POST_COMPLETE</promise>"
"""


@unittest.skipUnless(shutil.which("jq"), "jq (a dependency of agentware.sh) is required")
@unittest.skipUnless(shutil.which("bash"), "bash is required to run agentware.sh")
class CountedLoopTest(unittest.TestCase):

    def setUp(self):
        self.base = os.path.realpath(tempfile.mkdtemp(prefix="aw-counted-loop-"))
        self.addCleanup(shutil.rmtree, self.base, True)
        self.kdir = os.path.join(self.base, "kb")
        os.makedirs(self.kdir)
        build_synthetic_kb(self.kdir)
        run_cli(["index", "migrate-frontmatter"], self.kdir)
        run_cli(["index", "rebuild"], self.kdir)
        self.write("kb/MAIN.md", "# KB\n\n- **Handle**: tester\n")
        self.write("kb/.initialized", "2029-01-01T00:00:00Z tester\n")
        self.plan = self.write("kb/work/%s/plan.md" % FEATURE, PLAN)
        self.write("home/.agentware/config.env", "AGENTWARE_USAGE_GATE=1\n")
        agent = self.write("bin/claude", STAND_IN)
        os.chmod(agent, os.stat(agent).st_mode | stat.S_IEXEC)
        self.say_yes()

    def path(self, name):
        return os.path.join(self.base, *name.split("/"))

    def write(self, name, text):
        os.makedirs(os.path.dirname(self.path(name)), exist_ok=True)
        with open(self.path(name), "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        return self.path(name)

    def environment(self):
        home = self.path("home")
        env = {name: value for name, value in os.environ.items()
               if not name.startswith(("AGENTWARE_", "CLAUDE"))}
        env.update({
            "HOME": home, "USERPROFILE": home,
            "AGENTWARE_CONFIG_HOME": os.path.join(home, ".agentware"),
            "AGENTWARE_KNOWLEDGE_DIR": self.kdir})
        return env

    def say_yes(self):
        """The real command; a yes that only stands in the file is none."""
        subprocess.run(
            [sys.executable, os.path.join(REPO_ROOT, "scripts", "agentware"),
             "config", "--set-usage-metrics", "on"], check=True, env=self.environment(),
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL)

    def loop(self):
        env = self.environment()
        env.update({
            "AGENTWARE_CLI": "claude",
            "AGENTWARE_KB_AUTOCOMMIT": "0", "AGENTWARE_KB_PUSH": "0",
            "AGENTWARE_NO_STREAM": "1",
            # This run changes no package file, whatever lies uncommitted here.
            "AGENTWARE_DISABLE_RELEASE_GATE": "1", "AGENTWARE_DISABLE_TARGET_GATE": "1",
            "AGENTWARE_REVIEW_DIFF_FILES_OVERRIDE": "work/x/plan.md",
            "FAKE_FEATURE": FEATURE, "FAKE_PLAN": self.plan,
            "FAKE_CLAIMS": self.path("claims.txt"),
            "FAKE_WORKLOG": os.path.join(os.path.dirname(self.plan), "worklog.md"),
            "PATH": self.path("bin") + os.pathsep + os.environ.get("PATH", "")})
        done = subprocess.run(
            ["bash", os.path.join(REPO_ROOT, "agentware.sh"), FEATURE], cwd=REPO_ROOT,
            env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace",
            timeout=300)
        return done.returncode, done.stdout

    def lines(self, folder):
        found = []
        for name in sorted(os.listdir(folder)) if os.path.isdir(folder) else []:
            if name.endswith(".jsonl"):
                with open(os.path.join(folder, name), encoding="utf-8") as f:
                    found += [json.loads(line) for line in f]
        return found

    def starts(self):
        return [line for line in self.lines(self.path("home/.agentware/usage"))
                if line["e"] == "loop-start"]

    def ends(self):
        return [line["outcome"] for line in self.lines(os.path.join(self.kdir, "logs"))
                if line.get("event") == "terminal"]

    def runs(self):
        """The outcomes, as the summary of a day works them out."""
        with open(self.path("home/.agentware/usage/state.json"), encoding="utf-8") as f:
            state = json.load(f)

        def moment(text):
            return datetime.datetime.fromisoformat(text.replace("Z", "+00:00"))

        starts = [dict(line, t=moment(line["t"])) for line in self.starts()]
        now = datetime.datetime.now(datetime.timezone.utc)
        return [run.outcome for run in usageloops.runs(
            self.kdir, starts, moment(state["since"]),
            now + datetime.timedelta(seconds=1), state["key"])]

    def test_a_loop_is_one_start_and_one_end_and_a_refused_one_only_an_end(self):
        code, out = self.loop()
        self.assertEqual(code, 0, out)
        with open(self.path("claims.txt"), encoding="utf-8") as f:
            self.assertEqual(f.read().count("exit code 0"), 2,
                             "both steps claimed the plan too, or this proves nothing")
        self.assertEqual(len(self.starts()), 1)
        self.assertEqual(self.ends(), ["completed"])
        self.assertEqual(self.runs(), ["completed"])

        code, out = self.loop()  # the plan is done now, so the loop refuses it
        self.assertEqual(code, 1, out)
        self.assertIn("refusing to start plan", out)
        self.assertEqual(len(self.starts()), 1)
        self.assertEqual(self.ends(), ["completed", "pre_hook_abort"])
        self.assertEqual(self.runs(), ["completed", "pre_hook_abort"])


if __name__ == "__main__":
    unittest.main()
