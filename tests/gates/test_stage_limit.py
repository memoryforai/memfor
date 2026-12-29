"""A stage of the profile `start` that hangs names itself, and the others still run.

A job on GitHub that is cut off at its own limit says nothing: neither which stage hung
nor what the later ones would have shown.
"""

import contextlib
import io
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

from tests.gates._ci_workflow_support import REPO_ROOT, cg, sg

#: It starts a program that leaves a file after a while, and then it hangs.
HANGS = """import subprocess, sys, time
subprocess.Popen([sys.executable, "-c",
                  "import sys, time; time.sleep(8); open(sys.argv[1], 'w')", sys.argv[1]])
print("it begins", flush=True)
time.sleep(60)
"""


class LimitTest(unittest.TestCase):

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="agentware-hang-")
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)

    def test_a_stage_that_hangs_is_ended_and_the_next_one_runs(self):
        note = os.path.join(self.tmp, "a")
        rows = [cg._stage("start-" + name, "t", ("python3", "-c", text, note), (cg.START,),
                          "w", limit=4, tail=400)
                for name, text in (("hangs", HANGS), ("next", "print(1)"))]
        out, began = io.StringIO(), time.monotonic()
        with mock.patch.object(cg, "STAGES", rows), contextlib.redirect_stdout(out):
            results, ok = cg.run(cg.START)
        self.assertLess(time.monotonic() - began, 30)
        self.assertEqual([(r["returncode"], r["ok"]) for r in results],
                         [(124, False), (0, True)], out.getvalue())
        self.assertFalse(ok)
        self.assertIn("     | it begins\n     | ended after 4 seconds", out.getvalue())
        time.sleep(max(0, began + 13 - time.monotonic()))
        self.assertFalse(os.path.exists(note), "what it has started went on")

    def test_a_module_that_hangs_says_where(self):
        """The same file with a small limit, on an invented module."""
        os.makedirs(os.path.join(self.tmp, "tests"))
        with open(os.path.join(REPO_ROOT, "tests", "_suite_gate.py"), encoding="utf-8") as f:
            text = re.sub("(?m)^MODULE_SECONDS = .*", "MODULE_SECONDS = 1", f.read())
        for name, text in (("_suite_gate.py", text), ("test_x.py", (
                "import time, unittest\nclass T(unittest.TestCase):\n"
                "    def test_a(self):\n        time.sleep(3)\n"))):
            with open(os.path.join(self.tmp, "tests", name), "w", encoding="utf-8") as f:
                f.write(text)
        done = subprocess.run(
            [sys.executable, "tests/_suite_gate.py", "--module", "tests.test_x"],
            cwd=self.tmp, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        self.assertEqual(done.returncode, 0, done.stdout)
        self.assertRegex(done.stdout, r'test_x\.py", line \d+ in test_a')

    def test_every_stage_of_the_profile_has_the_limit(self):
        self.assertLess(sg.MODULE_SECONDS, cg.STAGE_SECONDS)
        for stage in cg.stages_for(cg.START):
            self.assertEqual((stage["limit"], stage["tail"]), (cg.STAGE_SECONDS, 400))


if __name__ == "__main__":
    unittest.main()
