"""Owning unit file for `agentware_lib.ops.saveanswer` (R-MOD-06).

Each answer comes from a real save and a real send. What the commands print of it
stands in `tests/integration/test_writers_save.py`.
"""

import contextlib
import io
import json
import os
import unittest
from unittest import mock

from tests.unit.ops._gitenv_support import gitenv
from tests.unit.ops._key_forms import FORMS
from tests.unit.ops._send_support import OPS_LIST, SendTestCase, lines

import agentware_lib.core.routing as routing  # noqa: E402
import agentware_lib.core.startrecord as startrecord  # noqa: E402
import agentware_lib.ops.saveanswer as saveanswer  # noqa: E402
import agentware_lib.ops.saver as saver  # noqa: E402
import agentware_lib.ops.savesend as savesend  # noqa: E402

ONE, TWO = "teams/ops/work/one.md", "teams/ops/work/two.md"
KEY = "the key: %s\n" % FORMS["a GitHub token"][0]


class AnswerTestCase(SendTestCase):

    def setUp(self):
        super().setUp()
        self.addCleanup(saver.FAULTS.clear)
        saver.FAULTS.clear()

    def said(self, *files, sending=True):
        """Save and send these files -> all that is printed."""
        self.saved = self.save("ops", *files)
        if self.saved.failed and self.saved.commit is None:
            sending = False  # as after a command
        self.sent = savesend.send(self.repo, "ops", saved=self.saved) if sending else None
        return "\n".join(saveanswer.lines(self.repo, "ops", self.saved, self.sent, files))

    def aside(self, *files):
        return saveanswer.aside(self.saved, self.sent, files)

    def fault(self):
        try:
            raise ZeroDivisionError("a fault")
        except ZeroDivisionError as exc:
            return saver.reason_of(exc)


class LinesTest(AnswerTestCase):

    def test_sent_and_only_saved(self):
        self.put(ONE)
        self.put(TWO)
        self.assertEqual(self.said(ONE, TWO),
                         "memfor: saved and sent: %s and 1 more." % ONE)
        self.put(ONE, "more\n")
        self.assertEqual(self.said(ONE, sending=False), "memfor: saved: %s." % ONE)

    def test_a_file_that_is_left_out_is_not_called_sent(self):
        self.put(ONE)
        self.put(TWO, KEY)
        said = self.said(ONE, TWO)
        self.assertIn("memfor: saved and sent: %s." % ONE, said)
        self.assertIn("memfor: written: %s. Not in git: line 1 looks like a key" % TWO, said)
        self.put(TWO, KEY + "x\n")
        said = self.said(TWO)
        self.assertNotIn("sent", said)

    def test_a_file_of_a_locked_team_is_not_called_sent(self):
        self.first_save()
        self.he({"teams/ops/.memory-lock.json": json.dumps(dict(
            who="ben", computer="ubuntu-1", since="2026-12-26T09:12:00Z", start="",
            why="moving the memory"))})
        self.put(ONE)
        said = self.said(ONE)
        self.assertEqual((self.sent.state, self.there(ONE)), ("sent", None))
        self.assertNotIn("saved and sent", said)
        self.assertIn("ben", said)
        self.assertFalse(self.aside(ONE))

    def test_the_server_is_away(self):
        self.put(ONE)
        os.rename(self.hub, self.hub + ".off")
        said = self.said(ONE)
        self.assertTrue(said.startswith("memfor: saved: %s. Not sent yet: " % ONE), said)

    def test_not_in_git_is_said_with_the_file(self):
        self.first_save()
        self.git("switch", "-q", "-c", "topic")
        self.put(ONE)
        self.assertEqual(self.said(ONE), (
            "memfor: written: %s. Not in git yet: branch topic is open, and this memory is "
            "kept on branch main. The next save there takes it along." % ONE))

    def test_the_shelf_is_the_last_line_until_it_is_empty(self):
        self.first_save()
        self.he({OPS_LIST: lines("his")})
        self.put(OPS_LIST, lines("mine"))
        said = self.said(OPS_LIST).split("\n")
        self.assertIn("memfor: %s: somebody changed the same line." % OPS_LIST, said[0])
        self.assertIn("1 text lies aside", said[-1])
        self.assertNotIn("saved and sent", "\n".join(said))
        self.assertTrue(self.aside(OPS_LIST))
        self.assertEqual(saveanswer.true_of(self.repo, self.saved, self.sent, [OPS_LIST]),
                         "written")
        self.assertFalse(self.aside(ONE))
        self.put(ONE)
        said = self.said(ONE).split("\n")
        self.assertEqual(said[0], "memfor: saved and sent: %s." % ONE)
        self.assertIn("1 text lies aside", said[-1])
        self.assertFalse(self.aside(ONE))

    def test_a_memory_without_a_member_list(self):
        rows = [("no member row", {}), ("notes are back", dict(n=1))]
        self.assertEqual(saveanswer.without_member_row(self.repo, rows), rows[1:])
        self.put("teams/registry.json", "{}")
        self.assertEqual(saveanswer.without_member_row(self.repo, rows), rows)


class TrueOfTest(AnswerTestCase):
    """The word that stands before "memfor itself has failed"."""

    def true(self, answer, sent=None, file=ONE):
        return saveanswer.true_of(self.repo, answer, sent, [file])

    def test_it_is_asked_of_git(self):
        self.first_save()
        self.put(ONE)
        self.assertEqual(self.true(None), "written")
        saved = self.save("ops", ONE)
        self.assertEqual(self.true(saved), "saved")
        sent = savesend.send(self.repo, "ops", saved=saved)
        self.assertEqual(self.true(saved, sent), "saved and sent")
        self.assertEqual(self.true(saved), "saved and sent")

    def test_another_text_there_is_not_mine(self):
        self.first_save()
        self.put(ONE, "old\n")
        self.saves("ops", ONE)
        self.put(ONE, "new\n")
        saved = self.save("ops", ONE)
        self.assertEqual(self.true(saved), "saved")
        saved.wrote = {ONE: b"newer\n"}
        self.assertEqual(self.true(saved), "written")
        saved.wrote = {}  # the save was cut before it had looked at one file
        self.assertEqual(self.true(saved, file=TWO), "written")

    def test_a_removed_note(self):
        self.put(ONE)
        self.saves("ops", ONE)
        os.unlink(self.path(ONE))
        saved = self.save("ops", ONE)
        self.assertEqual(self.true(saved), "saved")

    def test_git_does_not_answer(self):
        self.put(ONE)
        saved = self.save("ops", ONE)
        with mock.patch.object(gitenv, "Clone", side_effect=gitenv.GitError("no")):
            self.assertEqual(self.true(saved), "written")


class FaultsTest(AnswerTestCase):

    def test_the_trace_is_in_the_log(self):
        ops = saveanswer.memory_of(self.repo, "ops")
        self.assertEqual(ops, os.path.join(self.repo, "teams", "ops"))
        self.assertEqual(saveanswer.memory_of(self.repo, None), self.repo)
        log = os.path.join(ops, "logs", "memfor-errors.log")
        self.assertEqual(saveanswer.faults(ops, "written", [ONE]), [])
        self.assertFalse(os.path.exists(log))
        for _ in range(2):
            self.fault()
        self.assertEqual(saveanswer.faults(ops, "saved", [ONE]), [
            "memfor: saved: %s. memfor itself has failed: ZeroDivisionError. The place is "
            "in %s." % (ONE, log)])
        with open(log, encoding="utf-8") as f:
            text = f.read()
        self.assertEqual(text.count("Traceback"), 2)
        self.assertRegex(text, r"^\d{4}-\d\d-\d\dT")
        self.assertEqual(saver.FAULTS, [])
        self.fault()
        self.assertEqual(len(saveanswer.faults(ops, "nothing was sent")), 1)
        with open(log, encoding="utf-8") as f:
            self.assertTrue(f.read().startswith(text))

    def test_no_log_can_be_written(self):
        self.fault()
        self.put("teams/ops/logs", "a file\n")
        errors = io.StringIO()
        with contextlib.redirect_stderr(errors):
            said = saveanswer.faults(saveanswer.memory_of(self.repo, "ops"), "saved", [ONE])
        self.assertIn("a fault", errors.getvalue())
        self.assertIn("The place is in the lines above.", said[0])

    def test_a_fault_inside_the_save_is_one_sentence(self):
        """The save goes on after it and names it as its reason; nobody reads it twice."""
        self.put(ONE)
        with mock.patch.object(saver.savelist, "listed", side_effect=ZeroDivisionError("x")):
            said = self.said(ONE)
        self.assertEqual(said.count("memfor itself has failed"), 1, said)
        self.assertTrue(said.startswith("memfor: written: %s. memfor itself" % ONE), said)


class MeTest(AnswerTestCase):

    def test_who_asks(self):
        with mock.patch.object(routing, "resolve_user_handle", lambda: "ben"):
            self.assertEqual(saveanswer.me().who, "ben")
            self.assertEqual(saveanswer.me("cleo").who, "cleo", "a setup knows it better")
        with mock.patch.object(routing, "resolve_user_handle", lambda: None):
            self.assertEqual(saveanswer.me().who, "ana")
            with mock.patch.dict(os.environ):
                del os.environ["USER"]
                self.assertIsNone(saveanswer.me())
                os.environ["USERNAME"] = "cleo"
                self.assertEqual(saveanswer.me().who, "cleo")
            self.assertEqual(saveanswer.me().start, "")
            with mock.patch.object(startrecord, "current", lambda: {"ID": "s-1"}):
                self.assertEqual(saveanswer.me().start, "s-1", "a chat asks for itself")

    def test_in_a_chat_that_has_no_place_any_more(self):
        """The record of the chat still says who sits there."""
        for situation, record, who in (("id gone", {"ME": "ben", "ID": "1"}, "ben"),
                                       ("id gone", None, None),
                                       ("ended", {"ME": "ben", "ID": "1"}, "ben")):
            with self.subTest(situation=situation, record=record), \
                    mock.patch.object(startrecord, "current", lambda: record), \
                    mock.patch.object(routing, "resolve_user_handle",
                                      side_effect=startrecord.Refused(situation, path="x")):
                if who:
                    self.assertEqual(saveanswer.me().who, who)
                else:
                    self.assertRaises(startrecord.Refused, saveanswer.me)


if __name__ == "__main__":
    unittest.main()
