"""Real processes for the tests of `core.livingprocs`, `core.startrecord` and `core.mayuse`.

A Session is a small program that stands for the harness: it lives until the test
ends it, and starts other programs when it is told to. So "a child of the session",
"a program that it left behind" and "a session that has ended" are real ones on every
system, not made-up tables.
"""

from tests._paths import REPO_ROOT

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

SCRIPTS = os.path.join(REPO_ROOT, "scripts")
if SCRIPTS not in sys.path:
    sys.path.insert(0, SCRIPTS)

#: Reads one line {"code", "env", "way"} after the other and answers with the output.
#: The way "left behind": a program between the two has ended before the code runs, so
#: that the code has no parent of this session any more, like a shell in tmux.
HARNESS = r"""
import json, os, subprocess, sys, tempfile, time
def run(words, env):
    return subprocess.run(words, env=env, stdin=subprocess.DEVNULL,
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
print("ready", flush=True)
for line in sys.stdin:
    ask = json.loads(line)
    env = dict(os.environ, **ask["env"])
    if ask["way"] == "child":
        said = run([sys.executable, "-c", ask["code"]], env).stdout
    else:
        folder = tempfile.mkdtemp()
        out, done = os.path.join(folder, "out"), os.path.join(folder, "done")
        code = ("import os, sys, time, traceback\n"
                "time.sleep(0.5)\n"
                "sys.stdout = sys.stderr = open(%r, 'w', encoding='utf-8')\n"
                "try:\n    exec(%r)\nexcept BaseException:\n    traceback.print_exc()\n"
                "sys.stdout.close()\n"
                "open(%r, 'w').close()\n" % (out, ask["code"], done))
        between = ("import subprocess, sys; subprocess.Popen([sys.executable, '-c', %r], "
                   "stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, "
                   "stderr=subprocess.DEVNULL, start_new_session=True)" % code)
        run([sys.executable, "-c", between], env)
        if ask["way"] == "later":
            said = json.dumps([out, done]).encode()
        else:
            while not os.path.exists(done):
                time.sleep(0.02)
            said = open(out, "rb").read()
    print(json.dumps(said.decode("utf-8", "replace")), flush=True)
"""

#: In front of every piece of code that a session runs.
IMPORTS = ("import sys; sys.path.insert(0, %r)\n"
           "import agentware_lib.core.livingprocs as livingprocs\n" % SCRIPTS)


class Session:
    """A living stand-in for the harness."""

    def __init__(self, test):
        self.process = subprocess.Popen(
            [sys.executable, "-c", HARNESS], stdin=subprocess.PIPE,
            stdout=subprocess.PIPE, encoding="utf-8")
        self.pid = self.process.pid
        test.addCleanup(self.end)
        self.process.stdout.readline()

    def run(self, code, env=None, way="child"):
        """What `code` prints as a program of this session."""
        self.process.stdin.write(json.dumps(
            {"code": IMPORTS + code, "env": env or {}, "way": way}) + "\n")
        self.process.stdin.flush()
        return json.loads(self.process.stdout.readline()).strip()

    def end(self):
        if self.process.returncode is None:
            self.process.kill()
            self.process.wait()
        self.process.stdin.close()
        self.process.stdout.close()


class HomeTestCase(unittest.TestCase):
    """A home folder of its own, and none of the variables of a session."""

    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="aw-start-"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.home = self.folder("ana")
        clean = {k: v for k, v in os.environ.items()
                 if not k.startswith(("MEMFOR_", "AGENTWARE_"))
                 and k not in ("CLAUDE_CODE_SESSION_ID", "CODEX_THREAD_ID")}
        clean.update(HOME=self.home, USERPROFILE=self.home)
        patch = mock.patch.dict(os.environ, clean, clear=True)
        patch.start()
        self.addCleanup(patch.stop)

    def folder(self, *names):
        path = os.path.join(self.tmp, *names)
        os.makedirs(path, exist_ok=True)
        return path

    def write(self, path, text):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="") as f:
            f.write(text)
        return path


def in_own_process_list(code):
    """What `code` prints in a Linux sandbox with a process list of its own.

    bubblewrap is what Codex and Claude Code use. Ubuntu 24.04 lets an ordinary user
    make such a list with bubblewrap only, not with `unshare`.
    """
    words = ["bwrap", "--dev-bind", "/", "/", "--unshare-pid", "--proc", "/proc",
             sys.executable, "-c", IMPORTS + code]
    done = subprocess.run(words, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                          stderr=subprocess.STDOUT, encoding="utf-8")
    if done.returncode:
        raise AssertionError("no sandbox (this test needs bubblewrap): " + done.stdout)
    return done.stdout.strip()
