"""Tests of `agentware_lib.features.placesetup`: the words of `memfor setup`, its one
question, and what stands on the computer afterwards."""

from tests.unit.core._session_support import Session
from tests.unit.features._setup_support import SetupTestCase, placesetup, shown

import os
import sys
import unittest
from unittest import mock

import agentware_lib.core.config.mysettings as mysettings
import agentware_lib.core.config.whichteam as whichteam
import agentware_lib.core.paths as paths
import agentware_lib.core.startrecord as startrecord
import agentware_lib.core.typedline as typedline
import agentware_lib.ops.memorymake as memorymake
import agentware_lib.ops.startcmd as startcmd


class EmptyComputerTest(SetupTestCase):

    def test_one_question_and_there_is_a_memory(self):
        said = self.done(answers=["y"])
        self.assertIn(shown("I make your memory in ~/memfor/personal, your name in it is "
                            "ana, with Claude Code. OK?"), said)
        self.assertEqual(said.count("OK?"), 1)
        self.assertIn(shown("your memory is ~/memfor/personal."), said)
        self.assertIn("your memory exists only on this computer", said)
        self.assertNotIn("team", said)
        data = self.data()
        (id_, name), = data["repositories"]["personal"]["teams"].items()
        self.assertEqual(name, "personal")
        self.assertEqual(data["repositories"]["personal"]["folder"], self.place)
        self.assertEqual(data["repositories"]["personal"]["me"], "ana")
        self.assertEqual(data["default"], {"team_id": id_, "harness": "claude"})
        self.assertFalse(memorymake.being_made(self.place))
        choice = whichteam.decide(whichteam.START)
        self.assertEqual((choice.team_id, choice.harness), (id_, "claude"))

    def test_yes_asks_nothing_and_the_second_time_changes_nothing(self):
        self.assertNotIn("OK?", self.done("--yes"))
        before = self.everything()
        for words in (["--yes"], [], ["repo", "personal"]):
            with self.subTest(words=words):
                self.done(*words)
                self.assertEqual(self.changed(before), [])
                self.assertNotIn("repository", self.said)

    def test_without_jq_nothing_is_made(self):
        """No chat could be opened, so `setup` must not end as if all were well."""
        real = startcmd.gitenv.find_program
        with mock.patch.object(startcmd.gitenv, "find_program",
                               lambda name, env: None if name == "jq" else real(name, env)):
            self.assertIn("needs the program jq", self.refused("--yes"))
            self.assertIn("Nothing was changed.", self.said)

    def test_no_writes_nothing_and_says_how_to_enter_a_memory(self):
        for answer in (["n"], [], ["what?", "", "maybe"]):
            with self.subTest(answer=answer):
                said = self.refused(answers=answer)
                self.assertIn("git clone ADDRESS FOLDER", said)
                self.assertIn("setup repo NAME FOLDER --me ana", said)

    def test_without_a_terminal_it_prints_the_line_that_does_it(self):
        self.assertIn("setup --yes --me ana", self.refused())

    def test_another_name(self):
        self.done("--yes", "--me", "A. Miller")
        self.assertEqual(self.data()["repositories"]["personal"]["me"], "A.-Miller")
        self.assertIn("needs a letter", self.refused("--yes", "--me", "..."))

    def test_nobody_knows_who_i_am(self):
        with mock.patch("getpass.getuser", side_effect=KeyError("x")):
            self.assertIn("setup --me HANDLE", self.refused("--yes"))

    def test_a_folder_with_something_in_it_is_not_touched(self):
        self.write(self.place + "/a.txt", "mine\n")
        self.assertIn("setup repo NAME", self.refused("--yes"))

    def test_the_engine_lies_in_the_place(self):
        self.folder("home", "memfor", ".git")
        self.done("--yes")
        self.assertEqual(self.data()["repositories"]["personal"]["folder"],
                         os.path.join(self.home, "memfor-notes", "personal"))

    def test_an_engine_that_came_without_git(self):
        with mock.patch.object(paths, "REPO_ROOT", self.folder("home", "memfor", "engine")):
            self.assertIn("memfor-notes", self.refused(answers=["n"]))

    def test_a_folder_that_was_only_begun(self):
        """git refuses the person's own setting after the folder is there."""
        path = os.path.join(self.home, ".gitconfig")
        before = self.read(path).decode("utf-8")
        self.write(path, before + "[init]\n\tdefaultBranch = my notes\n")
        said = self.half("--yes")
        self.assertTrue(os.path.isdir(self.place + "/.git"))
        self.assertIn("personal has been begun, and there is no memory in it yet", said)
        self.assertIn("type the same line again", said)
        self.assertNotIn("Nothing was changed", said)
        self.write(path, before)
        self.done("--yes")
        self.assertTrue(os.path.isfile(self.place + "/teams/personal/.initialized"))

    def test_no_git_and_an_old_one(self):
        with mock.patch.object(placesetup.gitenv, "find_git", return_value=None):
            self.assertIn("git is not on the PATH", self.refused("--yes"))
        with mock.patch.object(placesetup.gitenv, "too_old", return_value="too old"):
            self.assertIn("too old", self.refused("--yes"))

    def test_a_computer_without_a_harness(self):
        os.unlink(self.program("claude"))
        self.assertIn("neither Claude Code nor Codex", self.refused("--yes"))


class BothProgramsTest(SetupTestCase):
    programs = ("claude", "codex")

    def test_it_asks_which_one(self):
        said = self.done(answers=["3", "2", "y"])
        self.assertIn("with Codex. OK?", said)
        self.assertEqual(self.data()["default"]["harness"], "codex")
        self.assertEqual(list(self.data()["harnesses"]), ["codex"])

    def test_no_answer(self):
        self.refused(answers=[])

    def test_the_typed_one(self):
        self.done("--yes", "--harness", "codex")
        self.assertEqual(self.data()["default"]["harness"], "codex")
        self.done("--yes", "--harness=claude")   # one more; the default stays
        self.assertEqual(self.data()["default"]["harness"], "codex")
        self.assertEqual(sorted(self.data()["harnesses"]), ["claude", "codex"])

    def test_yes_alone_takes_the_first(self):
        self.done("--yes")
        self.assertEqual(self.data()["default"]["harness"], "claude")

    def test_one_that_is_not_there_or_not_known(self):
        os.unlink(self.program("codex"))
        self.assertIn("Codex is not on the PATH",
                      self.refused("--yes", "--harness", "codex"))
        said = self.refused("--yes", "--harness", "codx")
        self.assertIn("--harness codex", said)
        self.assertIn("Nothing was changed.", said)


class WordsTest(SetupTestCase):

    def test_help_needs_nothing(self):
        for words in (["--help"], ["repo", "-h"], ["help"]):
            code, said = self.setup(*words)
            self.assertEqual((code, said), (0, placesetup.saysetup.HELP))

    def test_wrong_words_change_nothing(self):
        for words, part in (
                (["rep"], "It knows: repo, default"),
                (["repo"], "needs a name"),
                (["repo", "a", "b", "c"], '"c" is one too many'),
                (["repo", "work"], 'no repository "work"'),
                (["--address", "x"], "no option --address"),
                (["repo", "a", "b", "--yes"], "no option --yes"),
                (["--me"], "--me needs a name"), (["--me", "--yes"], "--me needs a name"),
                (["--ye"], "no option --ye"),
                (["default"], "say what the default is"),
                (["repo", "a/b", self.home], "no memory in")):
            with self.subTest(words=words):
                self.assertIn(part, self.refused(*words))

    def test_a_name_that_no_repository_can_have(self):
        root = self.memory()
        for name in ("a/b", ".work", "-", "a\nb", "NAME"):
            with self.subTest(name=name):
                self.assertIn("cannot be called" if name != "-" else "no option",
                              self.refused("repo", name, root))

    def test_not_in_a_chat(self):
        self.done("--yes")
        choice = whichteam.decide(whichteam.START)
        record = startrecord.write(whichteam.for_record(
            choice, KIND="chat", ROLE="work", PROJECT=""), pid=os.getpid())
        with mock.patch.dict(os.environ, startrecord.handover(record)):
            for words in ([], ["--yes"], ["default", "--harness", "claude"]):
                # As a chat calls it. A terminal elsewhere does not know this name.
                with self.subTest(words=words), mock.patch.object(
                        sys, "argv", ["scripts/memfor", "setup"]):
                    said = self.refused(*words)
                    self.assertIn("only a person sets memfor up", said)
                    self.assertIn(typedline.program("memfor") + " setup", said)
            if os.name != "nt":     # nothing to switch, so nobody has to be a person
                self.assertIn("Only Windows has this", self.done("wall", "off"))
            else:
                self.assertIn("only a person sets memfor up", self.refused("wall", "off"))

    def test_two_at_once(self):
        os.makedirs(mysettings.home())
        with mock.patch.object(placesetup, "_LOCK_SECONDS", 0), placesetup._alone():
            code, said = self.setup("--yes")
        self.assertEqual(code, 125)
        self.assertIn("another setup of memfor is at work", said)
        self.assertFalse(os.path.exists(self.place))


class AgainTest(SetupTestCase):

    def test_what_is_missing_is_shown_first(self):
        root = self.memory(teams=("ops", "ui"))
        self.done("repo", "work", root)
        os.unlink(os.path.join(root, "teams", "ui", ".initialized"))
        self.git(root, "config", "core.symlinks", "true")
        said = self.refused(answers=["n"])
        self.assertIn(shown("note in ~/work that ui needs no onboarding any more"), said)
        self.assertIn("core.symlinks", said)
        self.assertIn("set up Claude Code", said)
        self.done(answers=["y"])
        self.assertTrue(os.path.exists(os.path.join(root, "teams", "ui", ".initialized")))
        self.assertEqual(self.git(root, "config", "core.symlinks"), "false")
        self.assertIn("claude", self.data()["harnesses"])

    def test_a_repository_that_is_gone_stops_only_itself(self):
        self.done("repo", "work", self.memory())
        self.done("repo", "home", self.memory("home2", teams=("own",)))
        self.done("--yes")
        os.rename(self.home + "/work", self.home + "/elsewhere")
        code, said = self.setup("--yes")
        self.assertEqual(code, 125)
        self.assertIn('the repository "work" is not at', said)
        self.assertIn('repository "home"', said)
        self.assertNotIn("team", said.split('"home"')[1])


class DefaultTest(SetupTestCase):

    def setUp(self):
        super().setUp()
        self.done("repo", "work", self.memory(teams=("ops", "ui")))

    def test_a_team(self):
        self.assertNotIn("default", self.data())
        said = self.done("default", "--team", "ui")
        self.assertIn("a new chat takes ui, if you say nothing else", said)
        self.assertEqual(whichteam.decide(whichteam.READ).team, "ui")
        before = self.everything()
        self.done("default", "--team", "ui")
        self.assertEqual(self.changed(before), [])

    def test_a_harness(self):
        self.assertIn("setup harness codex", self.refused("default", "--harness", "codex"))
        self.done("--yes")
        said = self.done("default", "--harness", "claude", "--team", "ops")
        self.assertIn("a new chat takes ops, Claude Code,", said)

    def test_no_such_team(self):
        said = self.refused("default", "--team", "opz")
        self.assertIn("setup default --team ops", said)

    def test_open_sessions_are_counted(self):
        self.done("--yes")
        choice = whichteam.decide(whichteam.START, whichteam.Typed(team="ops"))
        startrecord.write(whichteam.for_record(
            choice, KIND="chat", ROLE="work", PROJECT=""), pid=Session(self).pid)
        self.assertIn("1 open session stays as it is", self.done("default", "--team", "ui"))


if __name__ == "__main__":
    unittest.main()
