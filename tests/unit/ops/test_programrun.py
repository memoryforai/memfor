"""Tests of `agentware_lib.ops.programrun`: a limit holds, whatever the program has started."""

from tests._paths import REPO_ROOT

import os
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

if os.path.join(REPO_ROOT, "scripts") not in sys.path:
    sys.path.insert(0, os.path.join(REPO_ROOT, "scripts"))

import agentware_lib.core.livingprocs as livingprocs  # noqa: E402
import agentware_lib.ops.programrun as programrun  # noqa: E402

#: It starts another program that keeps the output open, notes when it has begun and, a
#: while later, that nobody has ended it. Then the first one waits, or ends at once.
STARTS_ANOTHER = """import subprocess, sys, time
subprocess.Popen([sys.executable, "-c", '''import sys, time
open(sys.argv[1], "w").close()
time.sleep(float(sys.argv[2]))
open(sys.argv[1] + "-lives", "w").close()''', sys.argv[1], sys.argv[2]])
import os
while not os.path.exists(sys.argv[1]):
    time.sleep(0.02)
print("begun", flush=True)
time.sleep(float(sys.argv[3]))
"""


#: It is killed when the program that it starts has only just been made.
STOPS_THERE = """import subprocess, sys, time
sys.path.insert(0, sys.argv[1])
from agentware_lib.ops import programrun
class Popen(subprocess.Popen):
    def __init__(self, *words, **how):
        super().__init__(*words, **how)
        print(self.pid, flush=True)
        time.sleep(300)
%s
subprocess.Popen = Popen
programrun.answer([sys.executable, "-c", "import time; time.sleep(3)"], None)
"""


class KilledTest(unittest.TestCase):

    def test_a_program_that_was_only_just_made(self):
        """On Windows it stood still for ever, and each save saw a git at work. Elsewhere it
        goes on to its end. `before`: another one has run in the same process."""
        for before in ("", "programrun.answer([sys.executable, '-c', ''], 60)"):
            with self.subTest(before=before):
                ours = subprocess.Popen(
                    [sys.executable, "-c", STOPS_THERE % before, os.path.join(REPO_ROOT, "scripts")],
                    stdin=subprocess.DEVNULL, stdout=subprocess.PIPE)
                pid = int(ours.stdout.readline())
                self.assertIn(pid, livingprocs.processes())
                ours.kill()
                ours.wait()
                ours.stdout.close()
                end = time.monotonic() + 30
                while pid in livingprocs.processes() and time.monotonic() < end:
                    time.sleep(0.2)
                self.assertNotIn(pid, livingprocs.processes())

    def test_our_own_job_ends_something_only_while_a_program_runs(self):
        """Else a harness would end with the `memfor` that has opened it."""
        jobs, both = [], programrun._Job.END_ALL | programrun._Job.MAY_LEAVE

        class Job(programrun._Job):
            def __init__(self, flags):
                self.seen = [flags]
                jobs.append(self)

            def take_us(self):
                self.seen.append("us")
                raise programrun.NotStarted("a job around us forbids it")

            def set(self, flags):
                self.seen.append(flags)
        with mock.patch.object(programrun, "_Job", Job), \
                mock.patch.object(programrun, "_ours", None):
            with programrun._none_outlives_us():
                with self.assertRaises(ValueError), programrun._none_outlives_us():
                    raise ValueError
                self.assertEqual(jobs[0].seen[-1], both)
            self.assertEqual(jobs[0].seen, [Job.MAY_LEAVE, "us", both, both, Job.MAY_LEAVE])
            self.assertEqual(len(jobs), 1)


class AnswerTest(unittest.TestCase):

    def setUp(self):
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        self.folder = os.path.realpath(folder.name)

    def python(self, text, *words, limit=60, **how):
        return programrun.answer([sys.executable, "-c", text, *words], limit, **how)

    def test_what_it_says(self):
        done = self.python(
            "import os, sys; print(os.getcwd(), os.environ['A'], repr(sys.stdin.read()));"
            " sys.stderr.write('no'); sys.exit(7)",
            folder=self.folder, env=dict(os.environ, A="b"))
        self.assertEqual((done.returncode, done.stdout.decode().strip(), done.stderr),
                         (7, "%s b ''" % self.folder, b"no"))

    def test_a_program_that_is_not_there(self):
        with self.assertRaises(programrun.NotStarted) as got:
            programrun.answer([os.path.join(self.folder, "nothing")], 5)
        self.assertRegex(str(got.exception), "^cannot be started: .")

    def test_what_it_leaves_behind_holds_nothing_up(self):
        begun = time.monotonic()
        done = self.python(STARTS_ANOTHER, os.path.join(self.folder, "a"), "20", "0")
        self.assertEqual(done.stdout.split(), [b"begun"])
        self.assertLess(time.monotonic() - begun, 15)

    def test_the_limit_ends_all_of_them(self):
        note, begun = os.path.join(self.folder, "a"), time.monotonic()
        with self.assertRaises(subprocess.TimeoutExpired):
            self.python(STARTS_ANOTHER, note, "8", "60", limit=5)
        self.assertLess(time.monotonic() - begun, 30)
        self.assertTrue(os.path.exists(note), "it had begun")
        time.sleep(max(0, begun + 14 - time.monotonic()))
        self.assertFalse(os.path.exists(note + "-lives"))

    def test_it_cannot_ask(self):
        """No input, and on macOS and Linux no terminal that it could open by itself. On
        Windows the limit alone ends one that waits for a person."""
        done = self.python("import os, sys; print([sys.stdin.read(), "
                           "os.name == 'nt' or os.getsid(0) == os.getpid()])")
        self.assertEqual(done.stdout.strip(), b"['', True]")


if __name__ == "__main__":
    unittest.main()
