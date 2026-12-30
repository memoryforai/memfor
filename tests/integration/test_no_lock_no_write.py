"""No lock, no write: every command of memfor, run while another process has the lock.

Two saves at once can each read the old state, and the later one then drops the
earlier one without a word. So every command whose file goes into git first takes the
lock of the memory. Here a second process holds it, for real, and each command of the
parser runs beside it. What git keeps must not change by one byte.

The same line with a free lock does change a file: that is what makes a row a proof.
A command that has no row in `tests/_no_lock_rows.py` fails the first test.

Hermetic: a memory, a home and a copy of the program in a temporary folder. The copy,
because a few commands write into the program's own folder.
"""

from tests._no_lock_rows import (
    FREE, GIT, LOCAL, NOT_RUN, ROWS, STARTS, WAITS, common)
from tests._org_writers import HERMETIC_ENV
from tests._paths import REPO_ROOT

import argparse
import errno
import hashlib
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

SCRIPTS = os.path.join(REPO_ROOT, "scripts")
if SCRIPTS not in sys.path:
    sys.path.insert(0, SCRIPTS)

import agentware_lib.cli as cli  # noqa: E402
from agentware_lib.features import migratecmd  # noqa: E402

#: The program as a person starts it, only that it waits shorter for the lock.
RUN = """
import runpy, sys
sys.path.insert(0, sys.argv[1])
import agentware_lib.knowledge.index.indexlock as indexlock
indexlock.LOCK_WAIT_SECONDS = float(sys.argv[2])
sys.argv = [sys.argv[1] + "/agentware"] + sys.argv[3:]
runpy.run_path(sys.argv[0], run_name="__main__")
"""

#: Another save, that does not end: both locks, until its input is closed.
HOLD = """
import sys
sys.path.insert(0, sys.argv[1])
import agentware_lib.knowledge.index as index
import agentware_lib.ops.team as team
with index._index_lock(sys.argv[2]), team._registry_lock(sys.argv[3]):
    print("held", flush=True)
    sys.stdin.read()
"""

SHORT = 0.2


class Memory:
    """A memory in its own git repository, with the home and the program beside it."""

    def __init__(self, root, program):
        self.home, self.program = root, program
        self.repo = os.path.join(root, "org")
        self.folder = os.path.join(self.repo, "teams", "ui")
        self.env = dict(os.environ, **HERMETIC_ENV)
        self.env.pop("AGENTWARE_KNOWLEDGE_DIR", None)
        self.env.update(
            HOME=root, USERPROFILE=root,
            AGENTWARE_CONFIG_HOME=os.path.join(root, "settings"),
            AGENTWARE_ORG_ROOT=self.repo, AGENTWARE_TEAM="ui",
            AGENTWARE_USER_HANDLE="ana", GIT_TERMINAL_PROMPT="0",
            GIT_EDITOR="true", PATH=os.path.join(root, "bin") + os.pathsep
            + os.environ.get("PATH", ""))

    def path(self, rel):
        return os.path.join(self.folder, *rel.split("/")) if rel else self.folder

    def write(self, rel, text):
        os.makedirs(os.path.dirname(self.path(rel)), exist_ok=True)
        with open(self.path(rel), "w", encoding="utf-8", newline="\n") as fh:
            fh.write(text)

    def git(self, *args, ok=True):
        done = subprocess.run(["git", "-C", self.repo] + list(args), env=self.env,
                              stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT)
        if ok and done.returncode:
            raise AssertionError("git %s: %s" % (args, done.stdout))
        return done.stdout

    def run(self, argv, wait=SHORT):
        argv = [self.path(a[1:]) if a.startswith("@") and a != "@{upstream}" else a
                for a in argv]
        return subprocess.run(
            [sys.executable, "-c", RUN, os.path.join(self.program, "scripts"),
             str(wait)] + argv, cwd=self.program, env=self.env,
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            encoding="utf-8", errors="replace", timeout=300)

    def must(self, argv):
        done = self.run(argv, wait=10)
        if done.returncode:
            raise AssertionError("%s: %s%s" % (argv, done.stdout, done.stderr))

    def kept(self):
        """What git keeps or would keep: every such file, and where the branch stands."""
        names = self.git("ls-files", "-z", "--cached", "--others", "--exclude-standard")
        found = {"HEAD": self.git("rev-parse", "HEAD", ok=False),
                 "staged": self.git("ls-files", "--stage")}
        for name in names.decode("utf-8").split("\0"):
            path = os.path.join(self.repo, name)
            if name and os.path.isfile(path):
                with open(path, "rb") as fh:
                    found[name] = hashlib.sha256(fh.read()).hexdigest()
        return found

    def changed_since(self, before):
        after = self.kept()
        return sorted(k for k in set(before) | set(after)
                      if before.get(k) != after.get(k))


class Held:
    """`with Held(memory):` another process has the lock of the memory."""

    def __init__(self, memory):
        self.memory = memory

    def __enter__(self):
        self.other = subprocess.Popen(
            [sys.executable, "-c", HOLD, os.path.join(self.memory.program, "scripts"),
             self.memory.folder, self.memory.repo], env=self.memory.env,
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, universal_newlines=True)
        if self.other.stdout.readline().strip() != "held":
            raise AssertionError("the other process got no lock")
        return self.other

    def __exit__(self, *_exc):
        self.other.communicate()


def commands(parser=None, words=()):
    """(words, handler) of everything a person can type, from the parser itself."""
    parser = parser or cli.build_parser()
    handler = parser._defaults.get("func")
    subs = [a for a in parser._actions if isinstance(a, argparse._SubParsersAction)]
    if handler and (not subs or not subs[0].required):
        yield " ".join(words), handler
    for action in subs:
        for word, sub in action.choices.items():
            yield from commands(sub, words + (word,))


def copy_of_the_program(target):
    ignore = shutil.ignore_patterns("__pycache__", "node_modules", "*.pyc")
    for name in ("scripts", ".claude", "catalog", "steering", "templates", "docs",
                 "benchmarks"):
        source = os.path.join(REPO_ROOT, name)
        if os.path.isdir(source):
            shutil.copytree(source, os.path.join(target, name), ignore=ignore)
    for name in ("AGENTS.md", "CLAUDE.md"):
        shutil.copy(os.path.join(REPO_ROOT, name), target)
    # Should a refusal fail to come, no agent starts: only this.
    with open(os.path.join(target, "agentware.sh"), "w", encoding="utf-8",
              newline="\n") as fh:
        fh.write("#!/usr/bin/env bash\nexit 1\n")


class NoLockNoWriteTest(unittest.TestCase):
    maxDiff = None

    @classmethod
    def setUpClass(cls):
        cls.root = os.path.realpath(tempfile.mkdtemp(prefix="aw_nolock_"))
        cls.addClassCleanup(shutil.rmtree, cls.root, True)
        cls.program = os.path.join(cls.root, "program")
        copy_of_the_program(cls.program)
        home = os.path.join(cls.root, "common")
        for folder in ("org", "settings", "bin"):
            os.makedirs(os.path.join(home, folder))
        with open(os.path.join(home, ".gitconfig"), "w", encoding="utf-8") as fh:
            fh.write("[user]\n\tname = ana\n\temail = ana@example.invalid\n"
                     "[init]\n\tdefaultBranch = main\n[core]\n\tautocrlf = false\n")
        for name, text in (("claude", "#!/bin/sh\nexit 1\n"),
                           ("claude.cmd", "@exit /b 1\n")):
            with open(os.path.join(home, "bin", name), "w", encoding="utf-8",
                      newline="\n") as fh:
                fh.write(text)
            os.chmod(os.path.join(home, "bin", name), 0o755)
        memory = Memory(home, cls.program)
        memory.git("init", "-q")
        memory.must(["team", "create", "--name", "ui", "--handle", "ana"])
        memory.must(["migrate", "--apply"])
        common(memory)
        cls.common = memory

    def own_memory(self, row, name, schema=None):
        """A copy of the common memory for this row alone, prepared by its setup."""
        home = os.path.join(self.root, name)
        shutil.copytree(self.common.home, home, symlinks=True)
        self.addCleanup(shutil.rmtree, home, True)
        memory = Memory(home, self.program)
        if schema:
            memory.write(".schema", schema)
        if row.setup:
            row.setup(memory)
        return memory

    def refused(self, row, done):
        if row.kind == WAITS:
            self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
            self.assertIn("news of the others wait", done.stderr)
            self.assertIn("somebody is writing", done.stderr)
            return
        self.assertEqual(done.returncode, 125, done.stdout + done.stderr)
        self.assertIn("memfor: another save is at work in ", done.stderr)
        self.assertIn("\n      Nothing was saved. Type the same line again.\n",
                      done.stderr)

    def test_every_command_has_its_row_and_every_row_its_command(self):
        typed = dict(commands())
        self.assertEqual(set(typed), {row.command for row in ROWS} | set(NOT_RUN))
        for row in ROWS:
            self.assertIn(row.kind, (GIT, LOCAL, WAITS, STARTS, FREE))
            self.assertEqual(bool(row.why), row.kind == FREE, row.command)

    def test_every_writer_of_the_table_has_a_row_that_is_refused(self):
        handlers = {}
        for words, handler in commands():
            handlers.setdefault(handler.__name__, set()).add(words)
        refused = {row.command for row in ROWS if row.kind != FREE}
        for _module, name in migratecmd._KB_WRITER_TARGETS:
            with self.subTest(handler=name):
                self.assertTrue(handlers[name] & refused, handlers[name])

    def test_while_another_process_has_the_lock_nothing_changes(self):
        for number, row in enumerate(ROWS):
            with self.subTest(command=" ".join(row.argv)):
                memory = (self.own_memory(row, "held-%d" % number) if row.setup
                          else self.common)
                before = memory.kept()
                with Held(memory):
                    done = memory.run(row.argv)
                self.assertEqual(memory.changed_since(before), [],
                                 done.stdout + done.stderr)
                if row.kind != FREE:
                    self.refused(row, done)
                else:
                    self.assertNotIn("Traceback", done.stderr)

    def test_the_same_line_with_a_free_lock_does_write(self):
        for number, row in enumerate(ROWS):
            if row.kind not in (GIT, LOCAL, WAITS):
                continue
            with self.subTest(command=" ".join(row.argv)):
                memory = self.own_memory(row, "free-%d" % number)
                before = memory.kept()
                done = memory.run(row.argv, wait=10)
                said = done.stdout + done.stderr
                self.assertNotEqual(done.returncode, 125, said)
                self.assertNotIn("Traceback", said)
                changed = memory.changed_since(before)
                self.assertEqual(bool(changed), row.kind != LOCAL, (changed, said))

    def test_a_refused_command_does_not_raise_the_number_of_the_memory(self):
        """An older memory is brought up to date by the first command that writes."""
        writers = {name for _module, name in migratecmd._KB_WRITER_TARGETS}
        handlers = {words: handler.__name__ for words, handler in commands()}
        older = self.own_memory(ROWS[0], "older", "0\n")
        for number, row in enumerate(ROWS):
            if row.kind == FREE or handlers[row.command] not in writers:
                continue
            with self.subTest(command=" ".join(row.argv)):
                memory = (self.own_memory(row, "older-%d" % number, "0\n")
                          if row.setup else older)
                # A setup that itself typed a command has raised it.
                memory.write(".schema", "0\n")
                before = memory.kept()
                with Held(memory):
                    done = memory.run(row.argv)
                self.refused(row, done)
                self.assertEqual(memory.changed_since(before), [])
                with open(memory.path(".schema"), encoding="utf-8") as fh:
                    self.assertEqual(fh.read(), "0\n")

    def test_a_save_waits_for_the_one_before_it(self):
        memory = self.own_memory(ROWS[0], "waits")
        with Held(memory) as other:
            save = subprocess.Popen(
                [sys.executable, os.path.join(self.program, "scripts", "agentware")]
                + list(ROWS[0].argv), cwd=self.program, env=memory.env,
                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT)
            time.sleep(1.5)
            self.assertIsNone(save.poll(), "it did not wait")
            other.stdin.close()
            other.wait()
            said = save.communicate(timeout=60)[0]
            other.stdin = None
        self.assertEqual(save.returncode, 0, said)

    def test_a_killed_save_leaves_no_lock_behind(self):
        memory = self.own_memory(ROWS[0], "killed")
        with Held(memory) as other:
            other.kill()
            other.wait()
            done = memory.run(ROWS[0].argv, wait=5)
        self.assertEqual(done.returncode, 0, done.stdout + done.stderr)

    def test_the_wait_ends_after_ten_seconds(self):
        memory = self.own_memory(ROWS[0], "ten")
        with Held(memory):
            start = time.monotonic()
            done = subprocess.run(
                [sys.executable, os.path.join(self.program, "scripts", "agentware")]
                + list(ROWS[0].argv), cwd=self.program, env=memory.env,
                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                stderr=subprocess.PIPE, encoding="utf-8", timeout=120)
            waited = time.monotonic() - start
        self.refused(ROWS[0], done)
        self.assertIn("within 10 seconds", done.stderr)
        self.assertGreaterEqual(waited, 10)

    def test_a_drive_without_locks_is_refused(self):
        memory = self.own_memory(ROWS[0], "without")
        before = memory.kept()
        no_locks = RUN.replace("indexlock.LOCK_WAIT_SECONDS", """
def flock(_fd, _operation):
    raise OSError(%d, "no locks here")
indexlock._fcntl.flock = flock
indexlock.LOCK_WAIT_SECONDS""" % errno.ENOLCK, 1)
        done = subprocess.run(
            [sys.executable, "-c", no_locks, os.path.join(self.program, "scripts"),
             "10"] + list(ROWS[0].argv), cwd=self.program, env=memory.env,
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            encoding="utf-8", timeout=120)
        self.assertEqual(done.returncode, 125, done.stdout + done.stderr)
        self.assertIn("files cannot be locked in ", done.stderr)
        self.assertIn("Nothing was saved.", done.stderr)
        self.assertEqual(memory.changed_since(before), [])


if __name__ == "__main__":
    unittest.main()
