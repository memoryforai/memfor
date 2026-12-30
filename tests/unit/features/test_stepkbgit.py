"""Owning unit file for `agentware_lib.features.dreamsteps.stepkbgit` (R-MOD-06)."""

import os
import unittest

from tests.unit.features._dreamnight_support import NightTestCase, gitenv, mock

import agentware_lib.ops.savesend as savesend  # noqa: E402
from agentware_lib.features.dreamsteps import stepkbgit  # noqa: E402

ONE = "teams/ops/work/one.md"


class KbGitTest(NightTestCase):

    def step(self, folder=None):
        return stepkbgit._dream_step_kb_git(folder or self.ops, False)

    def test_what_the_night_has_written_is_saved_and_sent(self):
        self.put(ONE)
        result = self.step()
        self.assertEqual((result["status"], result["committed"], result["pushed"]),
                         ("ok", True, True), result)
        self.assertEqual(result["sha"], self.git("rev-parse", "HEAD")[:9])
        self.assertEqual(self.there(ONE), b"n\n")
        self.assertIn("dream", self.log()[0])

    def test_nothing_new(self):
        self.assertEqual(self.step(), {"status": "ok", "committed": False, "sha": "-",
                                       "pushed": False})

    def test_what_was_written_without_a_network_goes_too(self):
        """Review of pull request 1: with nothing new to commit it waited on, unsaid."""
        self.put(ONE)
        os.rename(self.hub, self.hub + ".off")
        self.step()
        os.rename(self.hub + ".off", self.hub)
        result = self.step()
        self.assertEqual((result["status"], result["committed"], result["pushed"]),
                         ("ok", False, True), result)
        self.assertEqual(self.there(ONE), b"n\n")

    def test_what_is_not_sent_is_not_called_sent(self):
        self.put(ONE)
        os.rename(self.hub, self.hub + ".off")
        result = self.step()
        self.assertEqual((result["status"], result["committed"], result["pushed"]),
                         ("ok", True, False), result)
        self.assertIn("the server could not be read", result["reason"])
        self.assertIn("not sent yet", " ".join(result["said"]))

    def test_sending_is_switched_off(self):
        os.environ["AGENTWARE_KB_PUSH"] = "0"
        self.put(ONE)
        result = self.step()
        self.assertEqual((result["committed"], result["pushed"], result["push_skipped"]),
                         (True, False, "AGENTWARE_KB_PUSH=0"))
        self.assertIsNone(self.there(ONE))

    def test_saving_is_switched_off(self):
        os.environ["AGENTWARE_KB_AUTOCOMMIT"] = "0"
        self.put(ONE)
        before = self.count()
        self.assertEqual(self.step(), {"status": "skipped",
                                       "reason": "kb autocommit OFF"})
        self.assertEqual(self.count(), before)

    def test_an_open_rebase_waits_for_the_person(self):
        self.open_rebase()
        self.put(ONE)
        result = self.step()
        self.assertEqual(result["status"], "skipped", result)
        self.assertIn("rebase", result["reason"])
        self.assertUntouched(stepkbgit._dream_step_kb_git, result)

    def test_it_does_not_wait_for_ever(self):
        self.put(ONE)
        with mock.patch.object(savesend, "send", wraps=savesend.send) as send:
            self.step()
        self.assertEqual(send.call_args.kwargs["limit"], stepkbgit.DREAM_PULL_TIMEOUT)

    def test_a_fault_of_memfor_is_a_failed_step(self):
        self.put(ONE)
        with mock.patch.object(savesend._Send, "_ready",
                               side_effect=ZeroDivisionError("x")):
            result = self.step()
        self.assertEqual((result["status"], result["committed"], result["pushed"]),
                         ("fail", True, False), result)

    def test_a_memory_without_a_server(self):
        alone = self.folder("alone")
        gitenv.git(alone, "init", "-q", "-b", "main")
        self.write(os.path.join(alone, "MAIN.md"), "n\n")
        result = self.step(alone)
        self.assertEqual((result["status"], result["committed"], result["pushed"]),
                         ("ok", True, False), result)

    def test_no_git_and_a_plan(self):
        self.assertEqual(self.step(self.folder("plain")), {
            "status": "skipped", "reason": "KB not a git work tree"})
        self.assertEqual(stepkbgit._dream_step_kb_git(self.ops, True), {
            "status": "planned", "would": "kb-git commit (+ optional push)"})


if __name__ == "__main__":
    unittest.main()
