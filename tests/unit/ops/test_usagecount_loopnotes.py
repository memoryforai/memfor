"""Unit file for the learnings of a loop in `agentware_lib.ops.metrics.usagecount`.

A note has no mark that says who saved it, so the counter sees it: `learn` in a step of a
loop is one line, with the fingerprint of the file that `learn` really wrote.
"""

import json
import os
import unittest
from unittest import mock

from tests.unit.ops.test_usagecount import CHAT, MARK, STAGE, CountTestCase

import agentware_lib.features.curationcmd as curationcmd  # noqa: E402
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
            self.assertEqual(self.learn("wombat-%s" % stage, stage=stage), [], stage)

    def test_the_name_is_the_one_that_learn_gives_the_file(self):
        for topic, name in (("quokka", "quokka.md"), ("a--b", "a--b.md"),
                            (" c--d ", "c--d.md"),
                            ("  Three Words, IN Capitals ", "three-words-in-capitals.md"),
                            ("Zwei--Striche", "zwei-striche.md"), ("ends-", "ends-.md"),
                            ("under_score", "under-score.md")):
            with self.subTest(topic):
                [line] = self.learn(topic)
                self.assertEqual(self.written().get(line["note"]), name)

    def test_the_rule_for_a_name_is_the_one_of_learn(self):
        self.assertEqual(usagecount._SLUG.pattern, curationcmd.SLUG_RE.pattern)
        self.assertEqual(usagecount._SLUG.flags, curationcmd.SLUG_RE.flags)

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
        self.assertEqual(self.events(), [])

    def test_no_word_of_the_note_is_in_the_line(self):
        os.environ[CHAT] = "chat-1"
        [line] = self.learn(MARK + " Learned")
        self.assertRegex(line["note"], r"^[0-9a-f]{16}$")
        self.assertNotIn(MARK, json.dumps(self.lines()))


if __name__ == "__main__":
    unittest.main()
