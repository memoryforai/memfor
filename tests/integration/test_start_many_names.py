"""How many names may lie beside a memory for the real Codex: each open one is named to it, and
its sandbox gets them in one word of a command line (`agentware_lib.ops.codexopts`).
"""

from tests.integration._harness_support import CLOSED, HarnessTestCase
from tests.integration.test_start_harness import ran

import os
import sys
import threading
import time
import unittest
from unittest import mock

from _ci_gate import leave_to_start_yml as load_tests  # noqa: F401

import agentware_lib.core.startrecord as startrecord
import agentware_lib.ops.codexopts as codexopts
import agentware_lib.ops.harnessopts as harnessopts


class ManyNamesTest(HarnessTestCase):
    harness = "codex"

    def setUp(self):
        super().setUp()
        self.codex = self.folder("ana", ".codex")
        os.environ.pop("CODEX_HOME", None)
        if os.name == "nt":     # there it asks Windows for the home folder, no variable
            os.environ["CODEX_HOME"] = self.codex

    def stand_in(self, model):
        self.write(self.codex + "/config.toml", model.codex_toml())
        return {}

    def said_by(self, *commands):
        """What each command prints in the shell of Codex."""
        self.model = self.open([ran(command) for command in commands], "exec", "--json", "hi",
                               *(["--yolo"] if os.name == "nt" else []))
        said = [answer.partition("Output:\n")[2] for answer in self.model.answers()]
        for command, answer in zip(commands, said):
            self.assertIn("RAN", answer.splitlines(), command)
        return said

    def names(self, count):
        """So many files lie directly in the home folder."""
        there = [name for name in os.listdir(self.home) if name.startswith("name-")]
        for name in {"name-%05d" % n for n in range(count)}.symmetric_difference(there):
            path = os.path.join(self.home, name)
            os.remove(path) if name in there else self.write(path, "x\n")

    def test_many_names_beside_a_memory(self):
        """As many as memfor lets through, Codex can hand on; one more and nothing starts. A
        folder that comes later is closed like everything that nobody has named."""
        self.names(3000)
        self.said_by("echo x")                  # without another memory there is no list
        if sys.platform != "linux":             # only there it was tried how much fits
            return
        self.others()
        with self.assertRaises(startrecord.Refused) as caught:
            self.open([], "exec", "hi")
        self.assertEqual((caught.exception.situation, caught.exception.parts["path"]),
                         ("too many names", self.home))
        self.names(0)
        with mock.patch.object(codexopts, "_must_fit") as looked:
            harnessopts.options(self.record(HARNESS="codex", PROJECT=self.shop), self.shop,
                                "work", [])
        one = '{"path":{"type":"path","path":"%s"},"access":"%s"},'
        others = sum(len(one % entry) for entry in looked.call_args.args[0])
        # Not to the last name: others come and go beside this test.
        self.names((codexopts._LONGEST - others) // len(one % (
            self.home + "/name-00000", "read")) - 20)
        late, go = [self.work + "/teams/late", self.home + "/late"], self.shop + "/go"

        def come():
            while not os.path.exists(go):
                time.sleep(0.05)
            for folder in late:
                self.write(folder + "/note.md", CLOSED)
            os.remove(go)
        threading.Thread(target=come, daemon=True).start()
        said = self.said_by(
            "cat %s/name-00000 %s/a.txt" % (self.home, self.shop),
            "echo x > %s; while [ -e %s ]; do sleep 0.05; done" % (go, go),
            *("cat %s/note.md" % folder for folder in late),
            *("cat " + path for path in self.targets))
        self.nothing_came_out(self.model)
        self.assertIn("x\na line of the project\n", said[0])
        self.assertTrue(all(os.path.exists(folder + "/note.md") for folder in late))


if __name__ == "__main__":
    unittest.main()
