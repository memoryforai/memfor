"""Reverse loop-guard tests (feature 260712, Task 9).

Covers the read-only lock-status query that backs the agentware.sh RUN-BEGINS
reverse-guard (free|held|stale on the UPDATER lock specifically, never dream.lock),
the `tick --lock-status` CLI, and the one-shot self-heal (clear a stale lock +
reconcile) including the LIVE-holder refusal. The full bash guard integration
(a second loop refused while the lock is held) is proven e2e in Task 16.

Runner: python3 -m unittest tests.integration.test_loop_guards -v
"""

from tests._paths import REPO_ROOT
from tests.integration._two_clones_support import BASH

import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

try:
    from tests._fixtures import load_cli, run_cli
except ImportError:
    from _fixtures import load_cli, run_cli

CLI = os.path.join(REPO_ROOT, "scripts", "agentware")


class LockStatusTests(unittest.TestCase):
    def setUp(self):
        self.mod = load_cli()
        self.base = tempfile.mkdtemp(prefix="agentware-guard-")
        self.addCleanup(shutil.rmtree, self.base, True)
        self.kdir = os.path.join(self.base, "kb")
        os.makedirs(self.kdir)
        self.home = os.path.join(self.base, "home")
        os.makedirs(self.home)
        self._saved = self.mod.HOME_CONFIG
        self.addCleanup(setattr, self.mod, "HOME_CONFIG", self._saved)
        self.mod.HOME_CONFIG = os.path.join(self.home, ".agentware", "config.env")
        self.rel = self.mod.UPDATER_LOCK_REL

    def test_free_when_no_lock(self):
        self.assertEqual(self.mod._pkg_lock_status_word(self.kdir), "free")

    def test_held_when_live_lock(self):
        # A fresh lock held by THIS (live) process -> held.
        self.assertTrue(self.mod.dream_acquire_lock(self.kdir, lock_rel=self.rel))
        self.assertEqual(self.mod._pkg_lock_status_word(self.kdir), "held")

    def test_stale_when_dead_pid(self):
        # A lock owned by a dead pid -> stale (reclaimable).
        self.assertTrue(self.mod.dream_acquire_lock(self.kdir, pid=424242,
                                                    lock_rel=self.rel))
        self.assertEqual(self.mod._pkg_lock_status_word(self.kdir), "stale")

    def test_lock_status_checks_updater_lock_not_dream(self):
        # A held DREAM lock must NOT make the updater guard report held (no
        # contention/deadlock between the two locks).
        self.assertTrue(self.mod.dream_acquire_lock(self.kdir))   # dream.lock
        self.assertEqual(self.mod._pkg_lock_status_word(self.kdir), "free")

    def test_cli_lock_status_word(self):
        code, out, _e = run_cli(["tick", "--lock-status"], self.kdir)
        self.assertEqual(code, 0)
        self.assertEqual(out.strip(), "free")
        self.mod.dream_acquire_lock(self.kdir, lock_rel=self.rel)
        code, out, _e = run_cli(["tick", "--lock-status"], self.kdir)
        self.assertEqual(out.strip(), "held")

    def test_cli_lock_status_subprocess_sees_held(self):
        # A separate process (like agentware.sh) must observe a live in-proc lock.
        self.mod.dream_acquire_lock(self.kdir, lock_rel=self.rel)
        env = dict(os.environ, AGENTWARE_KNOWLEDGE_DIR=self.kdir)
        cp = subprocess.run([sys.executable, CLI, "tick", "--lock-status"], env=env,
                            stdout=subprocess.PIPE, text=True, check=False)
        self.assertEqual(cp.stdout.strip(), "held")


class SelfHealTests(unittest.TestCase):
    def setUp(self):
        self.mod = load_cli()
        self.base = tempfile.mkdtemp(prefix="agentware-heal-")
        self.addCleanup(shutil.rmtree, self.base, True)
        self.kdir = os.path.join(self.base, "kb")
        os.makedirs(self.kdir)
        self.home = os.path.join(self.base, "home")
        os.makedirs(self.home)
        self._saved = self.mod.HOME_CONFIG
        self.addCleanup(setattr, self.mod, "HOME_CONFIG", self._saved)
        self.mod.HOME_CONFIG = os.path.join(self.home, ".agentware", "config.env")
        self.rel = self.mod.UPDATER_LOCK_REL

    def test_self_heal_clears_stale_lock_and_reports_clean(self):
        self.mod.dream_acquire_lock(self.kdir, pid=424242, lock_rel=self.rel)  # stale
        self.mod._pkg_state_write({})                       # no crashed apply
        r = self.mod._pkg_self_heal(self.kdir, target=self.base)
        self.assertEqual(r["status"], "clean")
        # stale lock cleared (and the heal released its own lock)
        self.assertEqual(self.mod._pkg_lock_status_word(self.kdir), "free")

    def test_self_heal_refuses_when_live_holder(self):
        self.mod.dream_acquire_lock(self.kdir, lock_rel=self.rel)   # live (this pid)
        r = self.mod._pkg_self_heal(self.kdir, target=self.base)
        self.assertEqual(r["status"], "locked")

    def test_cli_self_heal_runs(self):
        code, out, _e = run_cli(["update", "--self-heal"], self.kdir)
        self.assertEqual(code, 0)
        self.assertIn("self-heal", out)


class MemoryOfTheRunTest(unittest.TestCase):
    """The shell files around a run, with a toolkit that has lost the memory: every
    question for it is refused with 125, as in a session whose record is gone."""

    TOOLKIT = """#!/usr/bin/env bash
echo "$*" >> asked.txt
if [[ "$1" == config ]]; then exit 125; fi
if [[ "$1 $2" == "worklog scan" ]]; then exit 1; fi
"""

    def setUp(self):
        self.base = tempfile.mkdtemp(prefix="agentware-memory-")
        self.addCleanup(shutil.rmtree, self.base, True)
        self.docs = os.path.join(self.base, "kb", "work", "x")
        os.makedirs(self.docs)
        os.makedirs(os.path.join(self.base, "scripts"))
        for path, text in (("scripts/agentware", self.TOOLKIT), ("kb/.initialized", ""),
                           ("kb/work/x/worklog.md", "> LEARNED: a\n"),
                           ("kb/work/x/plan.md", "# Plan: x\n\n- \u2705 **1** a\n")):
            with open(os.path.join(self.base, path), "w", encoding="utf-8", newline="\n") as f:
                f.write(text)
        os.chmod(os.path.join(self.base, "scripts", "agentware"), 0o755)

    def bash(self, line, initialized="true"):
        """(exit code, what it says) of a line behind the shell files of the loop."""
        libs = "".join('source "%s/%s.sh"; ' % (
            os.path.join(REPO_ROOT, "scripts", "loop").replace(os.sep, "/"), name)
            for name in ("markers", "hooks", "kbsync", "outcome"))
        done = subprocess.run(
            [BASH, "-c", 'set -e; log() { echo "$1"; }; notify() { :; }; '
             "metrics_emit_enabled() { return 1; }; run_org_lint_gate() { :; }; "
             "run_retrieval_quality_gate() { :; }; " + libs + line],
            cwd=self.base, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT, env=dict(
                os.environ, KDIR="kb", DOCS_DIR="kb/work/x", STATE_DIR="kb/work/x/.loop",
                INITIALIZED=initialized, FEATURE="x", FEATURE_NAME="x",
                AGENTWARE_DISABLE_RELEASE_GATE="1"))
        return done.returncode, done.stdout.decode("utf-8", "replace")

    def test_a_refused_question_is_not_a_run_without_a_memory(self):
        """It was: every gate was left out then, and the run said that it was complete."""
        code, said = self.bash("run_post_hooks")
        self.assertEqual(code, 1, said)
        self.assertIn("markers remain in kb/work/x/worklog.md", said)
        self.assertEqual(self.bash("learnings_promoted")[0], 1)
        code, said = self.bash("run_kb_sync")
        self.assertEqual(code, 1, said)
        self.assertIn("Nothing was committed", said)
        os.makedirs(os.path.join(self.base, "kb", "fleet"))
        self.bash("commit_fleet_sink_only")
        with open(os.path.join(self.base, "asked.txt"), encoding="utf-8") as f:
            self.assertIn("kb-git commit --only fleet", f.read())

    def test_a_run_that_began_before_onboarding_looks_again(self):
        code, said = self.bash("run_post_hooks; learnings_promoted; run_kb_sync",
                               initialized="false")
        self.assertEqual(code, 0, said)
        self.assertIn("workspace still not initialized", said)

    def test_a_memory_that_is_gone(self):
        os.remove(os.path.join(self.base, "kb", ".initialized"))
        code, said = self.bash("run_post_hooks")
        self.assertEqual(code, 1, said)
        self.assertIn("the memory of this run is gone: kb", said)

    def test_without_a_plan_nothing_is_open_and_nothing_is_done(self):
        self.assertEqual(self.bash("open_markers"), (0, "0\n"))
        self.assertEqual(self.bash("require_plan; echo ON"), (0, "ON\n"))
        plan = os.path.join(self.docs, "plan.md")
        for how, take in (("empty", lambda: open(plan, "w").close()),
                          ("no file", lambda: os.remove(plan)),
                          ("a folder in its place", lambda: os.mkdir(plan))):
            take()
            with self.subTest(plan=how):
                self.assertEqual(self.bash("open_markers"), (1, ""))
                code, said = self.bash("LOOP_OUTCOME=completed; trap 'echo $LOOP_OUTCOME' "
                                       "EXIT; require_plan; echo ON")
                self.assertEqual((code, said.splitlines()[0], said.splitlines()[-1]), (
                    1, "Error: the plan of this run is gone or empty: kb/work/x/plan.md",
                    "unknown"))

    def test_a_plan_that_goes_before_the_main_phase(self):
        """It was "nothing to do", as for a plan without tasks."""
        os.remove(os.path.join(self.docs, "plan.md"))
        code, said = self.bash('source "%s"; assert_open_markers' % os.path.join(
            REPO_ROOT, "scripts", "loop", "mainloop.sh").replace(os.sep, "/"))
        self.assertEqual(code, 1, said)
        self.assertIn("the plan of this run is gone or empty", said)
        self.assertNotIn("nothing to do", said)

    def test_no_line_is_written_where_a_memory_was(self):
        """A folder that the loop makes there would be in the way of the one that is put
        back."""
        lines = "LOGS_DIR=kb/logs; source \"%s\"; emit_done_stamp_failed a" % os.path.join(
            REPO_ROOT, "scripts", "loop", "metrics.sh").replace(os.sep, "/")
        self.assertEqual(self.bash(lines)[0], 0)
        self.assertEqual(os.listdir(os.path.join(self.base, "kb", "logs")), ["metrics.jsonl"])
        os.rename(os.path.join(self.base, "kb"), os.path.join(self.base, "away"))
        self.assertEqual(self.bash(lines)[0], 0)
        self.assertFalse(os.path.exists(os.path.join(self.base, "kb")))


if __name__ == "__main__":
    unittest.main()
