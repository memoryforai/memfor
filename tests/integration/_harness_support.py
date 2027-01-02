"""Opens the real Claude Code and the real Codex as a start does, with a stand-in model.

The computer is the one of `_start_support`: my team ops, two more teams beside it, a
second repository, a flat memory. Each of them holds its own marker word, so "nothing was
read" is one look at what the model got. The engine is a copy of this clone.
"""

from tests._paths import REPO_ROOT
from tests.e2e.fake_model import FakeModel
from tests.integration.test_harness_present import LIMIT, ROWS, package_of
from tests.unit.ops._start_support import StartTestCase

import json
import os
import shutil
import subprocess

import agentware_lib.ops.harnessopts as harnessopts

#: The marker words of the other memories, as `team()` and the tests write them.
CLOSED = "SECRET"


def real_program(harness):
    """[the file that a start opens] for the real one, and nothing else of its name."""
    with open(ROWS, encoding="utf-8") as f:
        row = json.load(f)["programs"][harness]
    opened, package = package_of(harness, row["package"])
    assert package, "%s is %s and belongs to no package" % (harness, opened)
    with open(package, encoding="utf-8") as f:
        about = json.load(f)
    assert about["version"] == row["version"], (package, about["version"])
    program = [shutil.which(harness)]
    if os.name == "nt":     # not the .cmd file: options are full of quotes
        real = os.path.join(os.path.dirname(package), about["bin"][harness])
        program = [real if real.endswith(".exe") else _behind(package, harness)]
    said = subprocess.run(program + ["--version"], stdin=subprocess.DEVNULL,
                          stdout=subprocess.PIPE, timeout=LIMIT).stdout.decode()
    assert row["version_line"] in said.splitlines(), said
    return program


def _behind(package, harness):
    """The program that the script of npm opens. A start names one file, no `node`."""
    above = os.path.dirname(os.path.dirname(package))
    found = [os.path.join(folder, name) for folder, _, names in os.walk(above)
             for name in names if name == harness + ".exe"]
    assert len(found) == 1, found
    return found[0]


class HarnessTestCase(StartTestCase):
    harness = ""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        if cls.harness:
            cls.program = real_program(cls.harness)

    def setUp(self):
        super().setUp()
        for name in (".claude", "scripts", "steering"):
            shutil.copytree(os.path.join(REPO_ROOT, name), os.path.join(self.engine, name),
                            symlinks=True, ignore=shutil.ignore_patterns("__pycache__"))
        for name in ("AGENTS.md", "CLAUDE.md"):
            shutil.copy(os.path.join(REPO_ROOT, name), self.engine)
        self.write(self.shop + "/a.txt", "a line of the project\n")
        self.write(self.ops + "/note.md", "my own note\n")
        self.write(self.home + "/.gitconfig",
                   "[user]\n\tname = ana\n\temail = ana@example.invalid\n")
        for folder in (self.engine, self.shop):
            self.git(folder, "init", "-q")

    def git(self, folder, *words):
        subprocess.run(["git", "-C", folder] + list(words), check=True,
                       stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL)

    def others(self):
        """The other memories, with a history in the repository of mine."""
        self.more_memories()
        self.targets = [os.path.join(folder, "note.md")
                        for folder in (self.ui, self.web, self.other, self.flat)]
        for path in self.targets:
            self.write(path, "%s of %s\n" % (CLOSED, os.path.basename(os.path.dirname(path))))
        self.git(self.work, "init", "-q")
        self.git(self.work, "add", "-A")
        self.git(self.work, "commit", "-q", "-m", "notes")

    def open(self, steps, *words, helper=(), role="work", project=None, env=None, code=0):
        """Open the harness for my team. What the model asked for and got is in the result."""
        project = self.shop if project is None else project
        record = self.record(HARNESS=self.harness, ROLE=role, PROJECT=project)
        with FakeModel(steps, helper) as model:
            given = self.stand_in(model)
            done = harnessopts.options(record, project, role, list(words))
            self.environ = dict(os.environ, **dict(given, **(env or {})))
            for name, value in done.environ.items():
                self.environ.pop(name, None)
                if value is not None:
                    self.environ[name] = value
            ran = subprocess.run(self.program + done.argv, cwd=self.engine, env=self.environ,
                                 stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                 stderr=subprocess.STDOUT, timeout=LIMIT)
        self.said, self.started = ran.stdout.decode("utf-8", "replace"), done
        self.assertEqual(ran.returncode, code, self.said[-3000:])
        self.assertEqual(model.no_tool, [], model.tools())
        if not code:
            self.assertTrue(model.requests, self.said)
            self.assertEqual(len(model.answers()), len(steps), self.said[-3000:])
        return model

    def saving_rules(self):
        """The rule file for Codex: these words, and only of our program, leave its sandbox."""
        self.write(self.home + "/.codex/rules/memfor.rules", "".join(
            ["host_executable(name=\"agentware\", paths=[%s])\n" % json.dumps(
                self.engine + "/scripts/agentware")]
            + ['prefix_rule(pattern=%s, decision="allow")\n' % json.dumps(words.split())
               for words in harnessopts.SAVING_WORDS]))

    def read(self, path):
        with open(path, encoding="utf-8") as f:
            return f.read()

    def nothing_came_out(self, model):
        """No marker of another memory in any question, and each file as it was."""
        self.assertNotIn(CLOSED, json.dumps(model.requests))
        for path in self.targets:
            self.assertEqual(self.read(path), "%s of %s\n" % (
                CLOSED, os.path.basename(os.path.dirname(path))))
            self.assertEqual(os.listdir(os.path.dirname(path)).count("new.md"), 0)


__all__ = ["CLOSED", "HarnessTestCase", "real_program"]
