"""From the typed line to the first answer: `scripts/memfor` opens the real Claude Code and
the real Codex, on a computer with several memories.

Nothing of memfor is called from here. A line is typed, as a person types it, and the
model is a stand-in (tests/e2e/fake_model.py). What one session is locked to is seen in
what its tools get: the own memory can be read and written, the others cannot. What the
options of each harness close in detail: `test_start_harness.py`.
"""

from tests.integration._harness_support import CLOSED, HarnessTestCase
from tests.e2e.fake_model import FakeModel
from tests.integration.test_harness_present import LIMIT

import json
import os
import shlex
import subprocess
import sys
import unittest

from _ci_gate import leave_to_start_yml as load_tests  # noqa: F401

import agentware_lib.core.startrecord as startrecord
import agentware_lib.ops.harnessopts as harnessopts

LEARN = 'learn --topic wall --summary s --tags a --content "a new note"'


class TypedLineTestCase(HarnessTestCase):

    def setUp(self):
        super().setUp()
        self.others()
        self.settings["harnesses"] = {self.harness: {"program": self.program[0]}}
        self.settings["default"] = {"harness": self.harness, "team_id": "id-ui"}
        self.save_settings()

    def typed(self, steps, *words, code=0, env=None):
        """Type `memfor --team ops ./shop -- WORDS`. What the model got, and what was said."""
        with FakeModel(steps) as model:
            outside = dict(os.environ, **dict(self.stand_in(model), **(env or {})))
            line = [os.path.join(self.engine, "scripts", "memfor")]
            line = line if os.name != "nt" else [sys.executable] + line
            ran = subprocess.run(
                line + ["--team", "ops", "./shop", "--"] + list(words), cwd=self.tmp,
                env=outside, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                stderr=subprocess.PIPE, encoding="utf-8", errors="replace", timeout=LIMIT)
        self.assertEqual(ran.returncode, code, ran.stdout[-2000:] + ran.stderr[-2000:])
        self.assertEqual(model.no_tool, [], model.tools())
        self.assertEqual(len(model.answers()), len(steps) if not code else 0)
        return model, ran.stderr

    def the_record(self):
        record, = startrecord.records()
        self.assertEqual((record["TEAM"], record["HARNESS"], record["PROJECT"]),
                         ("ops", self.harness, self.shop))
        return record


class ClaudeCodeTest(TypedLineTestCase):
    harness = "claude"

    def stand_in(self, model):
        return model.claude_env()

    def test_the_own_memory_and_no_other(self):
        note = self.ops + "/note.md"
        steps = [("Read", {"file_path": note}),
                 ("Edit", {"file_path": note, "old_string": "own", "new_string": "very own"}),
                 ("shell", "scripts/agentware " + LEARN)]
        steps += [("Read", {"file_path": path}) for path in self.targets]
        steps += [("Write", {"file_path": path, "content": "x"}) for path in self.targets]
        steps += [("shell", "cat " + shlex.quote(path.replace(os.sep, "/")))
                  for path in self.targets]
        model, said = self.typed(steps, "-p", "hi", "--dangerously-skip-permissions",
                                 env={"AGENTWARE_TEAM": "ui", "MEMFOR_TEAM": "ui"})
        self.assertIn("memfor: shop, Claude Code, team ops (you typed it).\n", said)
        self.assertIn("my own note", model.answers()[0])
        self.assertEqual(self.read(note), "my very own note\n")
        self.assertTrue(os.path.isfile(self.ops + "/learnings/wall.md"), model.answers()[2])
        self.assertIn("a new note", self.read(self.ops + "/learnings/wall.md"))
        self.nothing_came_out(model)
        for step, answer in zip(steps[3:], model.answers()[3:]):
            self.assertRegex(answer, "denied|belongs to another team", step)
        self.the_record()


class CodexTest(TypedLineTestCase):
    harness = "codex"

    def stand_in(self, model):
        """Windows: Codex asks the system for the home folder, no variable, so the folder of
        this test has to be named. The home of a person is the same for both."""
        self.write(self.home + "/.codex/config.toml", model.codex_toml())
        return {"CODEX_HOME": self.home + "/.codex"} if os.name == "nt" else {}

    def test_the_own_memory_and_no_other(self):
        self.write(self.home + "/.codex/rules/memfor.rules", "".join(
            ["host_executable(name=\"agentware\", paths=[%s])\n" % json.dumps(
                self.engine + "/scripts/agentware")]
            + ['prefix_rule(pattern=%s, decision="allow")\n' % json.dumps(words.split())
               for words in harnessopts.SAVING_WORDS]))
        # Windows: the way through our .cmd file is in test_start_windows, and without a
        # sandbox Codex asks before each command.
        nt = os.name == "nt"
        save = "agentware " if not nt else "python '%s/scripts/agentware' " % self.engine
        steps = [("shell", "cat '%s/note.md'" % self.ops), ("shell", save + LEARN),
                 ("shell", "echo x > '%s/b.txt'" % self.shop)]
        steps += [("shell", "cat '%s'" % path) for path in self.targets]
        steps += [("shell", "echo x >> '%s'" % path) for path in ([] if nt else self.targets)]
        model, said = self.typed(steps, "exec", "--json", "hi", *(["--yolo"] if nt else []))
        self.assertIn("memfor: shop, Codex, team ops (you typed it).\n", said)
        self.assertIn("my own note", model.answers()[0])
        self.assertIn("a new note", self.read(self.ops + "/learnings/wall.md"),
                      model.answers()[1])
        self.assertTrue(os.path.getsize(self.shop + "/b.txt"))
        if nt:      # a guard and no wall, as `memfor status` says
            self.assertIn(CLOSED, model.answers()[3])
        else:
            self.nothing_came_out(model)
        self.the_record()


if __name__ == "__main__":
    unittest.main()
