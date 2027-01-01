"""Unit file for the saved notes in `agentware_lib.ops.metrics.usagecount`.

A note has no mark that says on which computer it was saved, and a learning none that a loop
saved it. So the counter sees it: each command that saves a note is one line, with the
fingerprint of the file that it really wrote.
"""

import json
import argparse
import os
import unittest
from unittest import mock

from tests.unit.ops.test_usagecount import CHAT, MARK, STAGE, CountTestCase

import agentware_lib.ops.metrics.usagecount as usagecount  # noqa: E402


class LoopNoteTest(CountTestCase):

    def learn(self, topic, *more, stage="loop-main", content=None, code=0):
        """`learn` in the stage of a loop, or in none; the lines it left."""
        before = len(self.lines())
        with mock.patch.dict(os.environ, {STAGE: stage} if stage else {}):
            self.run_ok("learn", "--topic", topic, "--summary", "About " + topic,
                        "--tags", "x", "--content", content or topic * 3, *more, code=code)
        return self.events()[before:]

    def written(self):
        """The files that `learn` wrote, by their fingerprint."""
        folder = os.path.join(self.kdir, "learnings")
        return {usagecount._fingerprint(os.path.join(folder, name), self.state()["key"]):
                name for name in os.listdir(folder)}

    def test_each_part_of_a_loop_and_no_chat(self):
        for stage in ("loop-pre", "loop-main", "loop-post"):
            [line] = self.learn("quokka-" + stage, stage=stage)
            self.assertEqual(sorted(line), ["e", "note"])
            self.assertEqual(line["e"], "loop-note")
            self.assertEqual(self.written()[line["note"]], "quokka-%s.md" % stage)
        for stage in (None, "chat", "my-loop-main"):
            [line] = self.learn("wombat-%s" % stage, stage=stage)
            self.assertEqual(line["e"], "note", "but not one of a loop")
            self.assertEqual(self.written()[line["note"]], ("wombat-%s.md" % stage).lower())

    def test_the_name_is_the_one_that_learn_gives_the_file(self):
        for topic, name in (("quokka", "quokka.md"), ("a--b", "a--b.md"),
                            (" c--d ", "c--d.md"),
                            ("  Three Words, IN Capitals ", "three-words-in-capitals.md"),
                            ("Zwei--Striche", "zwei-striche.md"), ("ends-", "ends-.md"),
                            ("under_score", "under-score.md")):
            with self.subTest(topic):
                [line] = self.learn(topic)
                self.assertEqual(self.written().get(line["note"]), name)

    def test_one_that_was_refused(self):
        body = "The quokka sleeps under the third bridge behind the old harbour. " * 3
        self.assertEqual(len(self.learn("quokka", content=body)), 1)
        self.assertEqual(self.learn("quokka", content="Something else.", code=1), [])
        self.assertEqual(self.learn("Quokka", content="Something else.", code=1), [])
        self.assertEqual(self.learn("\u00e4\u00f6", code=1), [])
        self.assertEqual(self.learn("koala", "--source", "nobody-knows", code=1), [])

    def test_a_decision_is_no_learning(self):
        with mock.patch.dict(os.environ, {STAGE: "loop-main"}):
            self.run_ok("decide", "--topic", "quokka", "--summary", "x", "--options", "a",
                        "--choice", "a", "--rationale", "x", "--reversible", "yes")
        [line] = self.events()
        self.assertEqual(line, {"e": "note", "note": usagecount._fingerprint(
            os.path.join(self.kdir, "decisions", "quokka.md"), self.state()["key"])})

    def test_each_command_that_saves_a_note(self):
        """Also one whose file somebody wrote by hand, and one that is said a second time."""
        self.write(os.path.join(self.kdir, "learnings", "hand.md"), "# By hand\n\nText.\n")
        self.run_ok("index", "add", "--id", "learn-hand", "--title", "Hand", "--summary", "s",
                    "--category", "learnings", "--path", "learnings/hand.md", "--tags", "x",
                    "--created", "2026-12-28")
        for _ in range(2):
            self.run_ok("prefer", "capture", "always use tabs", "--global")
        files = self.written()
        self.assertEqual([(line["e"], files[line["note"]]) for line in self.events()], [
            ("note", "hand.md"), ("note", "pref-global-always-use-tabs.md"),
            ("note", "pref-global-always-use-tabs.md")])

    def test_a_command_that_failed_saved_nothing_that_counts(self):
        args = argparse.Namespace(command="learn")
        with mock.patch.object(usagecount.wholefile, "written", return_value={"/x/a.md": "text"}):
            usagecount.ended(args, 1)
            self.assertEqual(self.events(), [])
            usagecount.ended(args, 0)
        self.assertEqual(len(self.events()), 1)

    def test_what_saves_no_note_here_leaves_no_line(self):
        """A pull or a rebuild can bring the notes of somebody else, or of the other PC."""
        self.write(os.path.join(self.kdir, "learnings", "hers.md"),
                   "---\nid: learn-hers\ntitle: Hers\ncategory: learnings\ntags: [x]\n"
                   "created: 2026-12-28\nsummary: s\n---\nText.\n")
        self.run_ok("index", "rebuild")
        self.run_ok("prefer", "list")
        self.run_ok("prefer", "digest")
        self.run_ok("index", "add", "--id", "learn-x", "--title", "X", "--summary", "s",
                    "--category", "learnings", "--path", "learnings/nowhere.md", "--tags", "x",
                    code=1)
        self.assertEqual(self.events(), [])

    def test_no_word_of_the_note_is_in_the_line(self):
        os.environ[CHAT] = "chat-1"
        [line] = self.learn(MARK + " Learned")
        self.assertRegex(line["note"], r"^[0-9a-f]{16}$")
        self.assertNotIn(MARK, json.dumps(self.lines()))


if __name__ == "__main__":
    unittest.main()
