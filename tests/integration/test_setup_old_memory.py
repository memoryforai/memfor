"""`memfor setup` beside a memory without teams, and what it says on the day of the change.

Without processes of its own, so that the parity sweep can ask it. The same two
installations in real processes: `test_setup_before.py`.
"""

from tests.integration._setup_before_support import Shapes
from tests.integration.test_setup import NAME
from tests.unit.features._setup_support import SetupTestCase, gitenv, placesetup, shown

import os
import unittest
from unittest import mock

import agentware_lib.core.config.mysettings as mysettings
import agentware_lib.core.config.oldplace as oldplace
import agentware_lib.core.config.whichteam as whichteam
import agentware_lib.core.startrecord as startrecord


class OldMemoryTest(Shapes, SetupTestCase):
    """A memory without teams, alone and beside one with teams (R19)."""

    def test_alone_nothing_is_written(self):
        notes = self.old_notes()
        self.write(self.old_config, "AGENTWARE_KNOWLEDGE_DIR=%s\n" % notes)
        before = self.everything()
        said = self.done("--yes")
        self.assertIn("is of the old kind. It goes on working as today", said)
        self.assertEqual(self.changed(before), [])

    def test_beside_a_team_there_is_no_default(self):
        self.plain(AGENTWARE_KNOWLEDGE_DIR=self.old_notes())
        said = self.done(answers=["y"])
        self.assertIn("memfor is in use on this computer. This is what is there", said)
        self.assertIn(shown("keep the old memory in ~/notes as it is"), said)
        self.assertIn(shown("Commands without --team go on in your old memory, ~/notes"),
                      said)
        data = self.data()
        self.assertEqual(data["flat"], self.notes)
        self.assertNotIn("team_id", data["default"])
        self.assertEqual(whichteam.decide(whichteam.READ).memory, self.notes)
        self.assertEqual(whichteam.decide(whichteam.READ, whichteam.Typed(team="ui")).team, "ui")
        # Also a launcher that names a team only makes it no default.
        os.unlink(self.old_config)
        with mock.patch.dict(os.environ, AGENTWARE_ORG_ROOT=self.root, AGENTWARE_TEAM="ops"):
            self.done("--yes")
        self.assertEqual(self.data(), data)
        said = self.done("default", "--team", "ui")
        self.assertLess(said.index("no longer your old memory"), said.index("a new chat takes"))
        self.assertEqual(whichteam.decide(whichteam.READ).team, "ui")

    def test_a_variable_of_this_terminal_moves_nobody(self):
        """config.env leads to a team, and only a variable leads to the old memory. A
        scheduled line knows no variable: it stays where it was."""
        self.plain()
        self.assertEqual(oldplace.find().folder, os.path.join(self.root, "teams", "ops"))
        for words in ([], ["repo", "work", self.root]):
            with self.subTest(words=words):
                with mock.patch.dict(os.environ, AGENTWARE_KNOWLEDGE_DIR=self.old_notes()):
                    said = self.done(*words, answers=["y"])
                    self.assertNotIn("Commands without --team", said)
                    self.assertEqual(whichteam.decide(whichteam.SAVE).memory, self.notes)
                self.assertIn("Only what names it in AGENTWARE_KNOWLEDGE_DIR", said)
                self.assertEqual(whichteam.decide(whichteam.READ).team, "ops")
                self.assertEqual(self.data()["flat"], self.notes)
            os.unlink(os.path.join(startrecord.home(), "settings.json"))

    def test_setup_repo_beside_it(self):
        self.write(self.old_config, "AGENTWARE_KNOWLEDGE_DIR=%s\n" % self.old_notes())
        said = self.done("repo", "work", self.memory(others=()))
        self.assertIn("go on in your old memory", said)
        self.assertNotIn("name one of them", said)       # such a line saves there, as before
        self.assertEqual(self.data()["flat"], self.notes)
        self.assertNotIn("default", self.data())

    def test_a_second_old_memory_is_named(self):
        self.plain(AGENTWARE_KNOWLEDGE_DIR=self.old_notes())
        more = self.folder("home", "more")
        self.write(more + "/a.md", "a\n")
        os.environ["AGENTWARE_KNOWLEDGE_DIR"] = more
        self.assertIn(shown("~/notes is an old memory too"), self.done("--yes"))

    def test_a_memory_that_is_not_there(self):
        self.write(self.old_config, "AGENTWARE_KNOWLEDGE_DIR=%s/usb\n" % self.home)
        self.assertIn("your memory is not at", self.refused("--yes"))
        self.assertFalse(os.path.exists(mysettings.path()))
        # The same if only our own settings still name it.
        os.unlink(self.old_config)
        mysettings.change(lambda data: data.update(flat=self.home + "/usb"), create=True)
        self.assertIn("your memory is not at", self.refused("--yes"))
        os.unlink(mysettings.path())
        self.plain(AGENTWARE_KNOWLEDGE_DIR=self.home + "/usb")
        self.assertIn(shown("there is no memory at ~/usb any more"), self.done("--yes"))


class DayOfTheChangeTest(Shapes, SetupTestCase):

    def test_a_running_plan_and_an_older_engine_are_named(self):
        self.plain()
        self.write(self.root + "/teams/ops/work/tidy/.loop/live-stream.log", "x\n")
        engine = self.folder("home", "aw")
        self.write(self.home + "/.agentware/dream.cron",
                   "0 3 * * * nice -n 10 %s/scripts/agentware dream\n" % engine)
        said = self.done("--yes")
        self.assertIn(shown("the plan tidy is running in ~/work"), said)
        self.assertIn("git -C %s pull" % placesetup.say.quote(engine), said)

    def test_two_repositories_of_one_name(self):
        self.plain()
        other = os.path.join(self.folder("home", "x"), "work")
        os.rename(self.memory("home2", teams=("own",), server=False), other)
        os.environ["AGENTWARE_ORG_ROOT"] = other
        self.done("--yes")
        self.assertEqual({n: r["folder"] for n, r in self.data()["repositories"].items()},
                         {"work": other, "work-2": self.root})

    def test_the_folder_of_before_after_a_move(self):
        """config.env still names the folder that the repository had."""
        self.plain()
        self.done("--yes")
        new = os.path.join(self.home, NAME)
        gitenv.git(self.home, "clone", "-q", self.hub, new)
        self.done("repo", "work", new)
        self.done("--yes")
        self.assertEqual(list(self.data()["repositories"]), ["work"])

    def test_i_am_not_in_the_list(self):
        self.plain(AGENTWARE_USER_HANDLE="zoe")
        os.environ["USER"] = "zoe"
        before = self.everything()
        code, said = self.setup("--yes")
        self.assertEqual(code, 125)
        self.assertIn("zoe is not in the member list", said)
        self.assertEqual(self.not_ours(before), [])
        self.assertEqual(self.data().get("repositories"), {})

    def test_wall(self):
        for words in (["on"], ["off"], ["off", self.home]):
            before = self.everything()
            said = self.done("wall", *words)
            self.assertIn("Only Windows has this" if os.name != "nt"
                          else "not in this version", said)
            self.assertEqual(self.changed(before), [])
        self.assertIn("It knows: on, off", self.refused("wall", "up"))
        self.assertIn("needs a name", self.refused("wall"))


if __name__ == "__main__":
    unittest.main()
