"""Owning unit file for `agentware_lib.core.placecheck` (R-MOD-06).

What the commands and the hooks do with the answer stands in
`tests/integration/test_wrong_place.py`.
"""

from tests._paths import REPO_ROOT, link_folder

import json
import os
import sys
import tempfile
import unittest
from unittest import mock

SCRIPTS = os.path.join(REPO_ROOT, "scripts")
if SCRIPTS not in sys.path:
    sys.path.insert(0, SCRIPTS)

import agentware_lib.core.config as config  # noqa: E402
import agentware_lib.core.config.sessionplace as sessionplace  # noqa: E402
import agentware_lib.core.filelock as filelock  # noqa: E402
import agentware_lib.core.placecheck as placecheck  # noqa: E402

#: What one `recall`, one `index rebuild` and the hooks leave in an empty folder.
LEFT = ("logs/prompts.log", ".cache/bm25-postings.json", ".index.lock", "FEATURES.md",
        "index.json", ".gitignore", "learnings/index.md", "work/p/.loop/state",
        "learnings/.tmp-0a1b2c3d")


class PlaceTestCase(unittest.TestCase):

    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="aw-place-")
        self.addCleanup(tmp.cleanup)
        self.tmp = os.path.realpath(tmp.name)
        self.root = os.path.join(self.tmp, "notes")
        self.settings = os.path.join(self.tmp, "config.env")
        env = {k: v for k, v in os.environ.items() if not k.startswith("AGENTWARE_")}
        for patch in (mock.patch.dict(os.environ, env, clear=True),
                      mock.patch.object(config, "HOME_CONFIG", self.settings),
                      mock.patch.object(config, "CONFIG_PATHS", (self.settings,))):
            patch.start()
            self.addCleanup(patch.stop)
        self.put("teams/ops/MAIN.md")

    def put(self, name, text="x\n"):
        path = os.path.join(self.root, *name.split("/"))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
        return path

    def list_teams(self, *names):
        self.put("teams/registry.json", json.dumps(
            {"teams": [{"name": n} for n in names], "members": []}))

    def set(self, **values):
        with open(self.settings, "w", encoding="utf-8") as f:
            f.write("".join("AGENTWARE_%s=%s\n" % row for row in values.items()))

    def team(self, name):
        self.set(ORG_ROOT=self.root, TEAM=name)
        return placecheck.look()

    def folder(self, *names):
        path = os.path.join(self.root, *names)
        os.makedirs(path, exist_ok=True)
        return path


class LookTest(PlaceTestCase):

    def test_nothing_is_set(self):
        self.assertIsNone(placecheck.look())
        self.assertEqual(placecheck.line(), "")

    def test_a_team_that_is_there(self):
        self.assertIsNone(self.team("ops"))

    def test_a_name_without_a_folder(self):
        wrong = self.team("typo")
        self.assertEqual((wrong.team, wrong.root, wrong.key, wrong.by_env),
                         ("typo", self.root, "AGENTWARE_TEAM", False))
        self.assertFalse(os.path.exists(wrong.folder))
        os.environ["AGENTWARE_TEAM"] = "tipo"
        wrong = placecheck.look()
        self.assertEqual((wrong.team, wrong.by_env), ("tipo", True))

    def test_what_a_look_leaves_behind_is_no_team(self):
        for name in LEFT:
            self.put("teams/typo/" + name)
        self.folder("teams", "typo", "learnings")
        self.assertEqual(self.team("typo").team, "typo")

    def test_a_note_without_a_row_goes_on(self):
        self.list_teams("ops")
        for name in ("learnings/a.md", "learnings/logs/keep.md", ".team-id", "work/x/plan.md"):
            path = self.put("teams/old/" + name)
            self.assertIsNone(self.team("old"), name)
            os.unlink(path)
            self.assertIsNotNone(self.team("old"), name)

    def test_a_folder_that_leads_away_is_something(self):
        """Whatever lies there: somebody has made it here."""
        link_folder(self.folder("empty"), os.path.join(self.folder("teams", "old"), "x"))
        self.assertTrue(placecheck.holds_something(os.path.join(self.root, "teams", "old")))

    def test_an_empty_folder_with_a_row_goes_on(self):
        self.folder("teams", "fresh")
        self.assertIsNotNone(self.team("fresh"))
        self.list_teams("ops", "fresh")
        self.assertIsNone(self.team("fresh"))

    def test_a_team_that_was_renamed_by_hand(self):
        """The attack of task 16, round 37: a look under the old name made its folder
        anew, and from then on the notes went into it.
        """
        self.list_teams("ops", "old")
        self.folder("teams", "old", "learnings")
        self.assertIsNone(self.team("old"))
        self.put("teams/new/.team-id", "0" * 32 + "\n")
        self.assertEqual(self.team("old").team, "old")
        self.assertIsNone(self.team("ops"), "a team with notes goes on")
        self.list_teams("ops", "old", "new")
        self.assertIsNone(self.team("old"), "both are listed: it is a fresh one")

    def test_a_row_without_a_folder_is_no_team_here(self):
        self.list_teams("ops", "ui")
        self.assertEqual(self.team("ui").team, "ui")
        self.assertEqual(placecheck.teams_here(self.root), ["ops"])

    def test_a_member_list_that_cannot_be_read_sends_nobody_away(self):
        self.folder("teams", "fresh")
        for text in ("{", "[]", '{"teams": 3}'):
            self.put("teams/registry.json", text)
            self.assertIsNone(self.team("fresh"), text)

    def test_a_folder_that_is_named_directly(self):
        self.set(KNOWLEDGE_DIR=os.path.join(self.root, "teams", "typo"))
        wrong = placecheck.look()
        self.assertEqual((wrong.team, wrong.root, wrong.key),
                         ("typo", self.root, "AGENTWARE_KNOWLEDGE_DIR"))
        gone = os.path.join(self.tmp, "gone")
        self.set(KNOWLEDGE_DIR=gone)
        wrong = placecheck.look()
        self.assertEqual((wrong.team, wrong.missing), (None, gone))

    def test_a_flat_folder_that_is_there_goes_on(self):
        """An empty one too: somebody has just made it, and there is no list of names."""
        self.set(KNOWLEDGE_DIR=self.folder("flat"))
        self.assertIsNone(placecheck.look())

    def test_the_whole_memory_is_missing(self):
        gone = os.path.join(self.tmp, "gone")
        self.set(ORG_ROOT=gone, TEAM="ops")
        wrong = placecheck.look()
        self.assertEqual((wrong.team, wrong.missing, wrong.key),
                         (None, gone, "AGENTWARE_ORG_ROOT"))

    def test_a_name_that_is_a_path(self):
        self.assertEqual(self.team("../x").team, "../x")

    @mock.patch.object(placecheck.os, "walk", side_effect=PermissionError)
    def test_what_cannot_be_read_is_not_called_empty(self, _walk):
        self.assertTrue(placecheck.holds_something(self.folder("teams", "shut")))


class StillThereTest(PlaceTestCase):
    """Asked by a writer that has waited for its lock."""

    def setUp(self):
        super().setUp()
        self.addCleanup(placecheck._FOUND.clear)
        self.list_teams("ops", "ui")
        self.put("teams/ui/.team-id", "id-ui\n")
        self.old = os.path.join(self.root, "teams", "ui")

    def rename(self):
        """What git leaves: the lists that are made here."""
        self.put("teams/ux/.team-id", "id-ui\n")
        self.put("teams/ui/index.json")
        os.unlink(os.path.join(self.old, ".team-id"))
        self.list_teams("ops", "ux")

    def test_the_team_has_left_meanwhile(self):
        self.assertIsNone(self.team("ui"))
        placecheck.still_there(self.old)
        self.rename()
        with self.assertRaises(placecheck.Gone) as caught:
            placecheck.still_there(self.old)
        wrong = caught.exception.wrong
        self.assertEqual((wrong.team, wrong.key, wrong.by_env), ("ui", "AGENTWARE_TEAM", False))
        self.assertIsInstance(caught.exception, filelock.NoLock)

    def test_a_folder_that_look_has_not_found_is_no_matter_of_this(self):
        """Whoever makes a team writes into an empty folder."""
        placecheck.still_there(os.path.join(self.root, "teams", "fresh"))


class LineTest(PlaceTestCase):

    def test_one_line_names_the_setting_and_the_teams(self):
        self.team("typo")
        said = placecheck.line()
        self.assertNotIn("\n", said)
        self.assertTrue(said.startswith("AGENTWARE_STATUS: NO_MEMORY"), said)
        for word in ("'typo'", "teams: ops", "AGENTWARE_TEAM in " + self.settings,
                     "do not run onboarding"):
            self.assertIn(word, said)
        os.environ["AGENTWARE_KNOWLEDGE_DIR"] = os.path.join(self.tmp, "gone")
        said = placecheck.line()
        self.assertIn("gone' does not exist", said)
        self.assertIn("the variable AGENTWARE_KNOWLEDGE_DIR", said)


if __name__ == "__main__":
    unittest.main()
