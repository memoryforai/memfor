"""A chat that is locked to one team writes a note: what is saved and sent with it.

Two teams lie in one repository, and a colleague sends news for both. The save after a
command (`features.aftercommand`) takes along the memory of this chat and nothing of the
other team; the news for the other team come into its folder as git brings them, and this
chat hears nothing of their texts.
"""

from tests.unit.ops._send_support import SendTestCase

import contextlib
import io
import json
import os
import sys
import unittest
from unittest import mock

import agentware_lib.cli as cli
import agentware_lib.core.config.mysettings as mysettings
import agentware_lib.core.startrecord as startrecord
import agentware_lib.core.wholefile as wholefile
import agentware_lib.ops.gitenv as gitenv
import agentware_lib.ops.saveanswer as saveanswer
import agentware_lib.ops.saver as saver

NOTE = """---
id: learn-%s
title: %s
category: learnings
tags: [a]
summary: s
created: 2026-01-01
last_verified: 2026-01-01
---

%s
"""
SECRET = "SECRET"
UI_NOTE = "teams/ui/learnings/theirs.md"


class ChatTestCase(SendTestCase):

    def setUp(self):
        super().setUp()
        for team in ("ops", "ui"):
            self.note(team, ".initialized", "x\n")
        self.put("teams/registry.json", json.dumps({
            "version": 1, "teams": [{"name": "ops"}, {"name": "ui"}],
            "members": [{"team": t, "user": "ana"} for t in ("ops", "ui")]}))
        self.by_hand("the members")
        self.git("push", "-q")
        self.write_settings()
        self.addCleanup(wholefile.begin)
        self.addCleanup(saver.FAULTS.clear)
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(self.folder("shop"))
        program = self.write(os.path.join(self.tmp, "claude"), "")
        self.given = {
            "KIND": "chat", "ROLE": "work", "TEAM_ID": "id-ops", "TEAM": "ops",
            "REPO_NAME": "work", "REPO": self.repo, "MEMORY": self.path("teams/ops"),
            "ME": "ana", "HARNESS": "claude", "PROGRAM": program, "WHY": "typed"}

    def write_settings(self):
        os.makedirs(os.path.dirname(mysettings.path()), exist_ok=True)
        self.write(mysettings.path(), json.dumps({"format": 1, "repositories": {"work": {
            "folder": self.repo, "me": "ana", "teams": {"id-ops": "ops", "id-ui": "ui"}}}}))

    def type(self, *words, chat=True):
        """(exit code, all it says) of one command, in the chat or in a terminal."""
        out = io.StringIO()
        # This program is the harness of the chat as long as the record is there.
        record = startrecord.write(self.given, pid=os.getpid()) if chat else None
        inside = startrecord.handover(record) if chat else {}
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out), \
                mock.patch.object(sys, "stdin", io.StringIO("")), \
                mock.patch.dict(os.environ, inside):
            code = cli.main(list(words))
        if chat:
            self.assertTrue(startrecord.forget(record))
        return code, out.getvalue()

    def learn(self, topic="tea", **how):
        return self.type("learn", "--topic", topic, "--summary", "s", "--tags", "a",
                         "--content", "c", **how)

    def mine(self):
        """The one learning that the server has of my team."""
        return [f for f in gitenv.names(self.hub, "ls-tree", "-r", "-z", "--name-only", "main")
                if f.startswith("teams/ops/learnings/")]


class OwnMemoryTest(ChatTestCase):

    def test_only_the_memory_of_this_chat_goes_along(self):
        self.note("ui", "learnings/open.md", "an open text\n")
        code, said = self.learn()
        self.assertEqual(code, 0, said)
        self.assertRegex(said, r"saved and sent: teams/ops/learnings/")
        self.assertEqual(len(self.mine()), 1)
        self.assertIsNone(self.there("teams/ui/learnings/open.md"))
        self.assertIn("teams/ui/", self.git("status", "--porcelain"))
        self.assertEqual(self.server("log", "-1", "--format=%an"), "ana")

    def test_a_file_of_another_team_that_a_command_has_written(self):
        """No command here can do that. If one ever could, its file stays out of git, and
        the command says so and does not end as if all were well."""
        real = wholefile.written

        def more():
            return dict(real(), **{self.path("teams/ui/list.md"): b"x\n"})

        self.note("ui", "list.md", "x\n")
        with mock.patch.object(wholefile, "written", more):
            code, said = self.learn()
        self.assertEqual(code, 1, said)
        self.assertRegex(said, r"saved and sent: teams/ops/learnings/")
        self.assertIn("left out: teams/ui/list.md: this session may not write into that "
                      "memory. The file is there and not in git.", said)
        self.assertIsNone(self.there("teams/ui/list.md"))

    def test_the_news_of_another_team(self):
        """They come, a chat of that team finds them, and this one hears nothing."""
        self.assertEqual(self.type("--team", "ui", "query", "--category", "learnings",
                                   chat=False)[0], 0)
        self.assertTrue(os.path.exists(self.path("teams/ui/index.json")))
        self.he({UI_NOTE: NOTE % ("theirs", SECRET, SECRET),
                 "teams/ops/learnings/his.md": NOTE % ("his", "for me", "for me")})
        code, said = self.learn()
        self.assertEqual((code, saver.FAULTS), (0, []), said)
        self.assertRegex(said, r"\Amemfor: saved and sent: teams/ops/learnings/[^\n]*\n\Z|"
                               r"\A[^\n]*\nmemfor: saved and sent: teams/ops/learnings/")
        self.assertNotIn(SECRET, said)
        self.assertNotIn("theirs", said)
        self.assertIn(SECRET, self.read(UI_NOTE).decode())
        self.assertIn("for me", self.type("query", "--id", "learn-his")[1])
        self.assertNotIn(SECRET, self.type("query", "--id", "learn-theirs")[1])
        self.assertIn(SECRET, self.type("--team", "ui", "query", "--id", "learn-theirs",
                                        chat=False)[1])

    def test_the_chat_asks_and_not_only_the_person(self):
        """Another chat of the same person can hold a team, so a chat has its number."""
        self.assertEqual(saveanswer.me("ana").start, "")
        record = startrecord.write(self.given, pid=os.getpid())
        with mock.patch.dict(os.environ, startrecord.handover(record)):
            self.assertEqual(saveanswer.me("ana").start, record["ID"])

    def test_status_and_the_typed_words(self):
        self.he({UI_NOTE: NOTE % ("theirs", SECRET, SECRET)})
        for words in (("kb-git", "pull"), ("kb-git", "push"), ("kb-git", "status")):
            with self.subTest(words=words):
                code, said = self.type(*words)
                self.assertEqual((code, saver.FAULTS), (0, []), said)
                self.assertNotIn(SECRET, said)
        self.assertTrue(os.path.exists(self.path(UI_NOTE)))


if __name__ == "__main__":
    unittest.main()
