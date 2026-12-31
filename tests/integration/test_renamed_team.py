"""A colleague gives the team another name on the server while a note is being written.

No command of memfor does that, but a person can do it by hand. Whenever the new name
arrives, the note is on the server only in the folder with the id of its team, or nothing
was written, and what is said is so. In a chat that is locked to the team, and in a terminal.
"""

import os
import sys
import unittest
from unittest import mock

from tests.integration._chat_support import ChatTestCase

import agentware_lib.core.config as config  # noqa: E402
import agentware_lib.core.config.sessionplace as sessionplace  # noqa: E402
import agentware_lib.core.placecheck as placecheck  # noqa: E402
import agentware_lib.features.aftercommand as aftercommand  # noqa: E402
import agentware_lib.features.curationcmd as curationcmd  # noqa: E402
import agentware_lib.knowledge.index.indexlock as indexlock  # noqa: E402
import agentware_lib.ops.gitenv as gitenv  # noqa: E402

RENAMED = "memfor: the folder teams/ops is teams/kitchen now, somebody has renamed it."


class RenamedTeamTest(ChatTestCase):

    def setUp(self):
        super().setUp()
        self.addCleanup(placecheck._FOUND.clear)
        # On a busy computer the place that was found a moment ago is asked for anew.
        patch = mock.patch.object(sessionplace, "KEEP_SECONDS", 0)
        patch.start()
        self.addCleanup(patch.stop)
        code, said = self.type("--team", "ops", "learn", "--topic", "oven", "--summary",
                               "the oven is lit at five", "--tags", "a", "--content", "c",
                               chat=False)
        self.assertEqual(code, 0, said)

    def he_renames(self):
        gitenv.git(self.his, "pull", "-q", "--ff-only")
        gitenv.git(self.his, "mv", "teams/ops", "teams/kitchen")
        path = os.path.join(self.his, "teams", "registry.json")
        with open(path, encoding="utf-8") as f:
            text = f.read().replace('"ops"', '"kitchen"')
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
        gitenv.git(self.his, "commit", "-q", "-a", "-m", "ops is kitchen now")
        gitenv.git(self.his, "push", "-q")

    def it_arrives(self):
        self.he_renames()
        self.git("pull", "-q", "--no-rebase", "--no-edit")

    def learn_when(self, module, name, chat):
        """Right before this function of the engine the new name arrives, once."""
        real, done = getattr(module, name), []

        def first(*words, **more):
            if not done:
                done.append(self.it_arrives())
            return real(*words, **more)
        with mock.patch.object(module, name, first):
            return self.typed(chat)

    def typed(self, chat):
        words = () if chat else ("--team", "ops")
        return self.type(*words, "learn", "--topic", "tea", "--summary", "s", "--tags", "a",
                         "--content", "c", chat=chat)

    def on_the_server(self):
        return [f for f in gitenv.names(self.hub, "ls-tree", "-r", "-z", "--name-only", "main")
                if f.endswith("learnings/tea.md")]

    def assertOnlyThere(self, code, said):
        self.assertEqual((code, self.on_the_server()), (0, ["teams/kitchen/learnings/tea.md"]),
                         said)
        self.assertIn("memfor: saved and sent: teams/kitchen/learnings/tea.md", said)
        self.assertIn(RENAMED, said)
        for word in ("Nothing was saved", "itself has failed", "teams/ops/learnings/tea.md."):
            self.assertNotIn(word, said)
        self.assertFalse(os.path.exists(self.path("teams/ops/learnings/tea.md")))

    def test_while_the_command_waits_for_its_turn(self):
        for chat, word in ((False, "Type the command once more"), (True, "Close this chat")):
            with self.subTest(chat=chat):
                code, said = self.learn_when(indexlock, "_acquire_flock", chat)
                self.assertEqual((code, self.on_the_server()), (125, []), said)
                self.assertIn(word, said)
                self.assertIn("Nothing was saved.", said)
                self.assertFalse(os.path.exists(self.path("teams/ops/learnings/tea.md")))
            self.tearDown()
            self.doCleanups()
            self.setUp()

    def test_between_the_writing_and_the_save(self):
        self.assertOnlyThere(*self.learn_when(aftercommand, "after", False))

    def test_between_the_writing_and_the_save_in_a_chat(self):
        self.assertOnlyThere(*self.learn_when(aftercommand, "after", True))

    def test_in_the_middle_of_the_command_in_a_chat(self):
        """`git pull`, typed by hand, waits for no lock of ours. `learn` asks nothing more
        after that, so it ends as if the name had come behind it."""
        self.assertOnlyThere(*self.learn_when(curationcmd, "_render_learning", True))

    def test_a_command_that_asks_for_its_memory_once_more(self):
        """It has written a note, and is refused then: no word of "Nothing was saved"."""
        real = curationcmd._emit_curation_entry

        def asks(*words, **more):
            config.resolve_knowledge_dir()
            return real(*words, **more)
        with mock.patch.object(curationcmd, "_emit_curation_entry", asks):
            code, said = self.learn_when(curationcmd, "_render_learning", True)
        self.assertEqual((code, self.on_the_server()),
                         (1, ["teams/kitchen/learnings/tea.md"]), said)
        self.assertIn(RENAMED, said)
        self.assertIn("Close this chat", said)
        self.assertIn("The rest of this command was not done.", said)
        self.assertNotIn("Nothing was", said)

    def test_the_save_itself_brings_it(self):
        self.he_renames()
        self.assertOnlyThere(*self.typed(False))

    def test_the_save_itself_brings_it_in_a_chat(self):
        self.he_renames()
        self.assertOnlyThere(*self.typed(True))


if __name__ == "__main__":
    unittest.main()
