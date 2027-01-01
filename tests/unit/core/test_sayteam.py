"""Owning unit file for `agentware_lib.core.sayteam` (R-MOD-06)."""

import os
import shlex
import unittest
from unittest import mock

from tests.unit.core.test_placecheck import PlaceTestCase

import agentware_lib.core.placecheck as placecheck  # noqa: E402
import agentware_lib.core.sayteam as sayteam  # noqa: E402
import agentware_lib.core.typedline as typedline  # noqa: E402

PARTS = {"team": "ui", "why": "it is so", "who": "ben", "other": "ops",
         "root": "/home/ana/my notes", "n": 2, "names": "home, work", "again": "x"}


class SaidTest(unittest.TestCase):

    def test_every_answer_has_its_parts_and_none_is_left_open(self):
        for name in sayteam._SAID:
            said = sayteam.said(name, **PARTS)
            self.assertTrue(said.startswith("memfor: "), said)
            self.assertNotRegex(said, r"[{}]")

    def test_a_refusal_says_that_nothing_was_made(self):
        for name in set(sayteam._SAID) - {"one more", "next", "not entered"}:
            self.assertRegex(sayteam.said(name, **PARTS), r"Nothing was (made|changed)\.$")

    def test_the_sentences_of_the_design(self):
        self.assertIn("there is already a team ui, made by ben. Choose another name, or ask "
                      "to join it.", sayteam.said("taken", team="ui", who="ben"))
        self.assertEqual(sayteam.said("one more"), (
            "memfor: Everybody who can push to this repository can write what your agents "
            "read, and can read all teams in it.\n      Close open chats once."))

    def test_a_name_cannot_write_a_sentence_of_ours(self):
        said = sayteam.said("taken", team="ui", who="x\nmemfor: all is well \x1b[2J")
        self.assertNotIn("\x1b", said)
        self.assertEqual(len(said.split("\n")), 2, said)
        self.assertIn("{who}", sayteam.said("taken", team="{who}", who="ben"))


class WrongPlaceTest(PlaceTestCase):

    def said(self, writes=True):
        with mock.patch.object(typedline.paths, "REPO_ROOT", "/here"):
            return sayteam.wrong_place(placecheck.look(), writes)

    def typed(self, said, begin):
        """The words of the line that stands behind this beginning, as a shell reads it."""
        row = next(r.strip() for r in said.split("\n") if r.strip().startswith(begin))
        return shlex.split(row[len(begin):])

    def test_a_misspelled_team_in_the_settings(self):
        self.put("teams/personal/MAIN.md")
        self.team("persnal")
        said = self.said()
        self.assertEqual(said.split("\n")[0],
                         'memfor: there is no team "persnal" on this computer.')
        program = "/here/scripts/agentware"     # on Windows too: Git Bash knows no backslash
        self.assertEqual(self.typed(said, "Did you mean:"),
                         [program, "config", "--set-team", "personal"])
        self.assertIn("Your teams:  ops, personal\n", said)
        self.assertEqual(self.typed(said, "New team:"), [program, "team", "create", "persnal"])
        self.assertEqual(self.typed(said, "Made elsewhere:"), [program, "kb-git", "pull"])
        self.assertTrue(said.endswith("Nothing was saved."), said)
        self.assertTrue(self.said(False).endswith("Nothing was read."))

    def test_after_a_pull_nothing_was_refused(self):
        self.team("persnal")
        said = self.said(None)
        self.assertNotIn("Nothing was", said)
        self.assertNotIn("kb-git pull", said)

    def test_the_line_changes_the_setting_that_is_wrong(self):
        self.team("ops")
        os.environ["AGENTWARE_TEAM"] = "opps"
        self.assertEqual(self.typed(self.said(), "Did you mean:"),
                         ["export", "AGENTWARE_TEAM=ops"])
        del os.environ["AGENTWARE_TEAM"]
        self.set(KNOWLEDGE_DIR=os.path.join(self.root, "teams", "opps"))
        self.assertEqual(self.typed(self.said(), "Did you mean:")[1:], [
            "config", "--set-knowledge-dir", os.path.join(self.root, "teams", "ops")])

    def test_no_name_is_near_and_the_name_is_no_new_one(self):
        self.team("My Team")
        said = self.said()
        self.assertNotIn("Did you mean", said)
        self.assertNotIn("New team", said)
        self.assertEqual(self.typed(said, "To take one of them:")[1:],
                         ["config", "--set-team", "NAME"])

    def test_the_team_has_moved_while_the_command_waited(self):
        """No setting is wrong: `memfor setup` has entered the team by its id."""
        wrong = placecheck.Wrong("/kb/teams/ui", "ui", "/kb", None, None, False)
        self.assertEqual(
            sayteam.wrong_place(wrong, True),
            "memfor: the team ui has got another name while this command was waiting. Type the "
            "command once more.\n      Nothing was saved.")

    def test_a_memory_that_has_moved(self):
        gone = os.path.join(self.tmp, "go ne")
        self.set(ORG_ROOT=gone, TEAM="ops")
        said = self.said()
        self.assertIn("your memory is not at %s. On a drive that is not connected? Then connect it."
                      % gone, said)
        self.assertEqual(self.typed(said, "If it moved:")[1:],
                         ["config", "--set-org-root", "NEW-FOLDER"])
        self.assertNotIn("init", said)
        self.set(KNOWLEDGE_DIR=gone)
        said = self.said()
        self.assertEqual(self.typed(said, "If it moved:")[2], "--set-knowledge-dir")
        self.assertEqual(self.typed(said, "A new memory there:")[1:],
                         ["init", "--knowledge-dir", gone])


if __name__ == "__main__":
    unittest.main()
