"""`memfor setup` beside a memory without teams, and what it says on the day of the change.

Without processes of its own, so that the parity sweep can ask it. The same two
installations in real processes: `test_setup_before.py`.
"""

from tests.integration._setup_before_support import Shapes
from tests.integration.test_setup import NAME
from tests.unit.features._setup_support import SetupTestCase, gitenv, placesetup, shown

import os
import re
import shutil
import unittest
from unittest import mock

import agentware_lib.core.config.mysettings as mysettings
import agentware_lib.core.config.oldplace as oldplace
import agentware_lib.core.orgkeys as orgkeys
import agentware_lib.core.config.whichteam as whichteam
import agentware_lib.core.saystart as saystart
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

    def test_the_lines_to_copy_name_the_team_that_is_meant(self):
        """A person copies them as they stand. The first team of the alphabet would get the
        notes of the one that config.env names."""
        ours = (r"agentware:  --team (\w+)", r"Let it call:  .*--team (\w+) --role work")
        self.plain(AGENTWARE_TEAM="ui")
        said = self.done("--yes")
        self.assertEqual([re.findall(line, said) for line in ours], [["ui"], ["ui"]], said)
        self.assertNotIn("as an example", said)
        os.unlink(mysettings.path())
        self.write(self.old_config, "AGENTWARE_KNOWLEDGE_DIR=%s\n" % self.old_notes())
        with mock.patch.dict(os.environ, AGENTWARE_ORG_ROOT=self.root, AGENTWARE_TEAM="ui"):
            said = self.done("--yes")
        self.assertEqual(re.findall(ours[1], said), ["ops"], said)
        self.assertIn("ops stands there as an example", said, "no line leads to a team")

    def test_a_default_that_nobody_has_chosen(self):
        root = self.memory(teams=("ops", "ui"))
        said = self.done("repo", "work", root)
        self.assertRegex(said, r"setup default --team ops\n +ops stands there as an example")
        self.done("default", "--team", "ui")
        said = self.done("repo", "home", self.memory("home2", teams=("own",)))
        self.assertIn("agentware:  --team ui", said)
        self.assertNotIn("as an example", said)

    def test_a_variable_that_leads_somewhere_else(self):
        """It is gone in the next terminal, and then the team of config.env counts."""
        other = self.memory("home2", teams=("own",))
        self.plain(AGENTWARE_TEAM="ui")
        with mock.patch.dict(os.environ, AGENTWARE_ORG_ROOT=other, AGENTWARE_TEAM="own"):
            said = self.done("repo", "work", self.root)
        self.assertIn("agentware:  --team ui", said)
        self.assertNotIn("setup default", said)
        self.assertNotIn("as an example", said)

    def test_a_copied_team_folder(self):
        """The memory is entered, and then one id stands for two folders: what was done is
        not denied. Where nothing was done, it says that."""
        self.plain()
        self.done("repo", "work", self.root)
        ops = os.path.join(self.root, "teams", "ops")
        shutil.copytree(ops, os.path.join(self.root, "teams", "dev"))
        os.unlink(mysettings.path())
        code, said = self.setup("--yes")
        self.assertEqual(code, 125, said)
        self.assertIn("have the same id", said)
        self.assertIn("work", self.data()["repositories"])
        self.assertIn(saystart.HALF_DONE, said)
        self.assertNotIn("Nothing was changed", said)
        self.assertIn("Nothing was changed.", self.refused("harness", "claude"))

    def test_repositories_that_are_left_out(self):
        """The command goes on without them, so each one says only what is wrong with it."""
        gone, empty = (self.memory(name, teams=(name,)) for name in ("gone", "empty"))
        self.done("repo", "gone", gone)
        self.done("repo", "empty", empty)
        os.rename(gone, gone + "-2")
        os.unlink(os.path.join(empty, *orgkeys.ORG_REGISTRY_REL.split("/")))
        self.plain()
        code, said = self.setup("--yes")
        self.assertEqual(code, 125, said)
        self.assertIn("work", self.data()["repositories"], said)
        for folder in (gone, empty):
            self.assertRegex(said, r"memfor: .*%s\b" % re.escape(shown(folder)))
        self.assertNotIn("Nothing was changed", said)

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
        # The one of config.env is noted, where commands go in the next terminal too. In this
        # one the variable leads to the other before and after.
        os.environ["AGENTWARE_KNOWLEDGE_DIR"] = more
        self.assertIn(shown("~/more is an old memory too"), self.done("--yes"))
        self.assertEqual(whichteam.decide(whichteam.READ).memory, more)
        del os.environ["AGENTWARE_KNOWLEDGE_DIR"]
        self.assertEqual(whichteam.decide(whichteam.READ).memory, self.notes)

    def test_a_memory_that_is_not_there(self):
        self.write(self.old_config, "AGENTWARE_KNOWLEDGE_DIR=%s/usb\n" % self.home)
        # Nobody can tell a drive that is away from a memory that was never begun there.
        said = self.refused("--yes")
        self.assertIn(shown("there is no memory at ~/usb. On a drive that is not connected?"), said)
        self.assertRegex(said, r"If it moved: .* config --set-knowledge-dir NEW-FOLDER\n")
        self.assertRegex(said, r"begin a new one\? .* config --unset-knowledge-dir\n")
        self.assertFalse(os.path.exists(mysettings.path()))
        # The same if only our own settings still name it.
        os.unlink(self.old_config)
        mysettings.change(lambda data: data.update(flat=self.home + "/usb"), create=True)
        self.assertIn("your memory is not at", self.refused("--yes"))
        os.unlink(mysettings.path())
        self.plain(AGENTWARE_KNOWLEDGE_DIR=self.home + "/usb")
        # Beside a team too: config.env leads to the drive, and when it is back the notes of
        # this computer would go on in the team without a word.
        self.assertIn(shown("there is no memory at ~/usb."), self.refused("--yes"))
        self.write(self.old_config, "AGENTWARE_ORG_ROOT=%s\nAGENTWARE_TEAM=ops\n" % self.root)
        with mock.patch.dict(os.environ, AGENTWARE_KNOWLEDGE_DIR=self.home + "/usb"):
            self.assertRegex(self.refused("--yes"), r"begin a new one\? .*:  unset AGENTWARE_KN")
        self.done("--yes")
        with mock.patch.dict(os.environ, AGENTWARE_KNOWLEDGE_DIR=self.home + "/usb"):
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
        # Not one setting: with it the memory that has worked until now would be switched off.
        self.assertFalse(os.path.exists(mysettings.path()), said)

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
