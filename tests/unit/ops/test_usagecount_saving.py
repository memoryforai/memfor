"""Unit file for the place where `agentware_lib.ops.metrics.usagecount` meets the save.

A command that writes a note is followed by a save. The count comes first: what a save
brings from the teammates is not what this command did. And an error is counted wherever
on its way it ends a command, a refusal nowhere.
"""

import os
import subprocess
import unittest
from unittest import mock

from tests._fixtures import run_cli
from tests.unit.ops.test_usagecount import (
    MARK, STAGE, CountTestCase, config, usageconsent, usageswitch)

import agentware_lib.core.filelock as filelock  # noqa: E402
import agentware_lib.core.placecheck as placecheck  # noqa: E402
import agentware_lib.features.aftercommand as aftercommand  # noqa: E402
import agentware_lib.knowledge.proposals as proposals  # noqa: E402
import agentware_lib.ops.gitenv as gitenv  # noqa: E402
import agentware_lib.ops.saveanswer as saveanswer  # noqa: E402
import agentware_lib.ops.savelists as savelists  # noqa: E402
import agentware_lib.ops.saver as saver  # noqa: E402
import agentware_lib.ops.savesend as savesend  # noqa: E402

LEARN = ("learn", "--topic", "quokka", "--summary", "About it", "--tags", "x", "--content",
         "It sleeps under the third bridge.")


class SavingTest(CountTestCase):

    def saved(self, does=lambda: None, code=None):
        """The save after a command: `does()` in its place, which ends with `code`."""
        self.seen = []

        def after(func, own, begun=None):
            self.seen.append((func.__name__, own, self.events()))
            does()
            return own if code is None else code
        return mock.patch.object(aftercommand, "after", side_effect=after)

    def git(self, *argv):
        return subprocess.run(["git", *argv], cwd=self.kdir, check=True, text=True,
                              encoding="utf-8", stdout=subprocess.PIPE).stdout

    def test_a_note_is_counted_once_and_before_its_save(self):
        with self.saved(), mock.patch.dict(os.environ, {STAGE: "loop-main"}):
            self.run_ok(*LEARN)
        [(name, own, before)] = self.seen
        self.assertEqual((name, own), ("cmd_learn", 0))
        self.assertEqual([line["e"] for line in before], ["loop-note"])
        self.assertEqual(self.events(), before)

    def test_what_a_save_brings_is_not_counted_as_ours(self):
        """A teammate has proposed the same skill: ours is a new one all the same."""
        def theirs():
            with open(proposals.proposal_ledger_path(self.kdir, "warm-cup"), "a",
                      encoding="utf-8") as f:
                f.write("{}\n")
        with self.saved(theirs):
            self.run_ok("skill", "propose", "--slug", "warm-cup", "--ref", "cups", "--body",
                        "Warm the cup")
        self.assertEqual(self.events(), [{"e": "skill", "what": "proposed"}])

    def test_a_note_that_was_laid_aside_is_still_one_that_the_loop_wrote(self):
        with self.saved(code=1), mock.patch.dict(os.environ, {STAGE: "loop-main"}):
            self.run_ok(*LEARN, code=1)
        self.assertEqual([line["e"] for line in self.events()], ["loop-note"])

    def test_the_real_save_and_the_count_do_not_disturb_each_other(self):
        """The same words, exit code and notes, whether it is counted or not."""
        self.git("init", "-q")
        self.git("config", "user.name", "tester")
        self.git("config", "user.email", "tester@example.invalid")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "start")
        seen = []
        for counted, topic in ((False, "quokka-off"), (True, "quokka-on")):
            if counted:
                self.both_on()
            else:
                usageconsent.switch_off()
            with mock.patch.dict(os.environ, {STAGE: "loop-main"}):
                code, out, err = run_cli([topic if word == "quokka" else word
                                          for word in LEARN] + ["--force"], self.kdir)
            self.assertIn(topic, self.git("show", "HEAD:learnings/%s.md" % topic))
            again = run_cli(["learn", "--topic", topic, "--summary", "x", "--tags", "x",
                             "--content", "Another text."], self.kdir)
            self.assertEqual(again[0], 1, "a name that is taken is refused")
            seen.append([code] + [text.replace(topic, "T") for text in (out, err, *again[1:])])
            self.assertEqual(len(self.events()), int(counted))
        self.assertEqual(seen[0], seen[1])
        self.assertEqual(seen[0][0], 0)


class FaultTest(CountTestCase):
    """A fault of memfor in the save ends no command: the note is written all the same."""

    def learned(self, topic):
        answer = run_cli([topic if word == "quokka" else word for word in LEARN] + ["--force"],
                         self.kdir)
        return [str(part).replace(topic, "T") for part in answer]

    def places(self):
        return ((saver, "save"), (savesend, "send"), (saveanswer, "lines"),
                (aftercommand, "_by_team"), (savelists, "renew"))

    def test_it_is_counted_wherever_it_is_caught_and_changes_nothing(self):
        seen = {}
        for counted in (False, True):
            if counted:
                self.both_on()
            else:
                usageconsent.switch_off()
            for number, (module, name) in enumerate(self.places()):
                with mock.patch.object(module, name, side_effect=ZeroDivisionError(MARK)):
                    seen[counted, name] = self.learned("quokka-%d-%d" % (counted, number))
        for _module, name in self.places():
            self.assertEqual(seen[True, name], seen[False, name], name)
            self.assertEqual(seen[True, name][0], "0", name)
        events = self.events()
        self.assertEqual([line["e"] for line in events], ["note", "crash"] * 5)
        self.assertEqual({line["error"] for line in events[1::2]}, {"ZeroDivisionError"})
        self.assertNotIn(MARK, str(self.lines()))

    def test_what_git_or_the_disk_says_no_to_is_no_fault_of_memfor(self):
        for error in (gitenv.GitError("no"), gitenv.NotYet("not in git", reason="x"),
                      gitenv.Busy("held"), OSError(28, "full")):
            with mock.patch.object(saver, "save", side_effect=error):
                self.assertEqual(self.learned("quokka-%s" % type(error).__name__.lower())[0], "0")
        self.assertEqual([line["e"] for line in self.events()], ["note"] * 4)


class RefusedTest(CountTestCase):

    def test_somebody_else_is_saving(self):
        busy = filelock.NoLock("held", self.kdir, seconds=10)
        for place in ((config, "require_knowledge_dir"), (aftercommand, "before")):
            with mock.patch.object(*place, side_effect=busy):
                code, _out, err = run_cli(["recall", "x"], self.kdir)
            self.assertEqual(code, 125, err)
            self.assertNotIn("Traceback", err)
        self.assertEqual(self.lines(), [])

    def test_an_error_before_the_command_begins(self):
        for place in ((placecheck, "look"), (aftercommand, "before")):
            with mock.patch.object(*place, side_effect=KeyError("x")), \
                    self.assertRaises(KeyError):
                run_cli(["recall", "x"], self.kdir)
        self.assertEqual([line["e"] for line in self.lines()], ["crash"] * 2)

    def test_a_command_that_ctrl_c_ended_is_seen_too(self):
        """It is no crash. But under a no its day is never sent, also if it was broken off."""
        self.run_ok("recall", "x")
        with mock.patch.dict(os.environ, {usageswitch.CHOICE_KEY: "no"}):
            self.crash(KeyboardInterrupt())
        self.assertEqual([line["e"] for line in self.events()], ["search"])
        [memory] = usageswitch.saved_state()["memories"].values()
        self.assertTrue(memory["off"])


if __name__ == "__main__":
    unittest.main()
