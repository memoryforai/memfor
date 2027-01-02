"""A command in a folder that somebody has removed: `git worktree remove` in another
terminal, a temporary folder that is cleared away. The note is saved all the same, and
what really needs that folder says so in a sentence.

Windows removes no folder in which a program stands. There the same commands run in the
folder that is still there, and have to end in the same way.
"""

from tests.integration._chat_support import ChatTestCase

import os
import tempfile
import unittest

import agentware_lib.core.linkedpath as linkedpath

SAID = "the folder in which this terminal stands has been removed."


class FolderRemovedTest(ChatTestCase):

    def setUp(self):
        super().setUp()
        self.note("ops", "learnings/pot.md", "---\nid: pot\ntitle: pot\n---\na pot\n")

    def stand_in_a_removed_folder(self):
        gone = tempfile.mkdtemp(dir=self.tmp)  # a new one each time: Windows keeps them
        os.chdir(gone)
        try:
            os.rmdir(gone)
        except OSError:
            self.assertEqual(os.name, "nt", "only Windows holds the folder")
        self.removed = linkedpath.here() is None
        self.assertEqual(self.removed, os.name != "nt")

    def typed(self, *words, chat):
        """In a terminal the team stands in the line; the chat has its own."""
        self.stand_in_a_removed_folder()
        return self.type(*(words if chat else ("--team", "ops") + words), chat=chat)

    def test_a_note_is_saved(self):
        for chat in (True, False):
            with self.subTest(chat=chat):
                topic = "in-a-chat" if chat else "in-a-terminal"
                code, said = self.typed("learn", "--topic", topic, "--summary", "s", "--tags", "a",
                                        "--content", "the text", "--force", chat=chat)
                self.assertEqual(code, 0, said)
                with open(self.path("teams/ops/learnings/%s.md" % topic), encoding="utf-8") as f:
                    self.assertIn("the text", f.read())

    def test_what_needs_no_folder_goes_on(self):
        for chat in (True, False):
            for words in (("config", "--knowledge-dir-only"), ("recall", "pot"),
                          ("query", "--tag", "pot"), ("index", "validate"),
                          ("kb-git", "status"), ("whereami", "--dir", self.path("teams/ops"))):
                with self.subTest(words=words, chat=chat):
                    code, said = self.typed(*words, chat=chat)
                    self.assertEqual(code, 0, said)

    def test_what_needs_it_says_so(self):
        for chat in (True, False):
            for words in (("whereami", "--dir", "."), ("whereami",), ("attach", "--path", ".")):
                with self.subTest(words=words, chat=chat):
                    code, said = self.typed(*words, chat=chat)
                    if self.removed:
                        self.assertEqual(code, 125, said)
                        self.assertIn(SAID, said)
                    self.assertNotIn("Traceback", said)


if __name__ == "__main__":
    unittest.main()
