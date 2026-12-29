"""Owning unit file for `agentware_lib.features.dreamsteps.stepkbpull` (R-MOD-06)."""

import os
import unittest

from tests.unit.features._dreamnight_support import (
    OPS_LIST, NightTestCase, gitenv, lines, mock)

import agentware_lib.ops.savesend as savesend  # noqa: E402
from agentware_lib.features.dreamsteps import stepkbpull  # noqa: E402

UI_LIST = "teams/ui/work/list.md"


class KbPullTest(NightTestCase):

    def step(self, folder=None):
        return stepkbpull._dream_step_kb_pull(folder or self.ops, False)

    def test_the_news_come_and_nothing_is_sent(self):
        mine = self.save("ops", self.note("ops", "one.md"))
        self.assertEqual(mine.state, "here")
        self.he({UI_LIST: lines("his")})
        result = self.step()
        self.assertEqual((result["status"], result["updated"]), ("ok", True))
        self.assertNotEqual(result["from"], result["to"])
        self.assertEqual(self.read(UI_LIST), lines("his"))
        self.assertIsNone(self.there("teams/ops/work/one.md"))
        self.assertEqual(self.step(), {"status": "ok", "from": result["to"],
                                       "to": result["to"], "updated": False})

    def test_a_clash_leaves_one_text_on_the_shelf(self):
        """The night in which two have changed one line: his stands, mine is kept."""
        self.put(OPS_LIST, lines("mine"))
        self.save("ops", OPS_LIST)
        self.he({OPS_LIST: lines("his")})
        result = self.step()
        self.assertEqual(result["status"], "ok", result)
        self.assertEqual(self.read(OPS_LIST), lines("his"))
        kept = self.kept("list.md")
        self.assertEqual(len(kept), 1, kept)
        with open(kept[0], "rb") as f:
            self.assertEqual(f.read(), lines("mine"))
        self.assertIn("list.md", " ".join(result["said"]))
        self.assertFalse(any("\n" in s for s in result["said"]))
        self.step()
        self.assertEqual(len(self.kept("list.md")), 1)

    def test_an_unsaved_text_is_never_written_over(self):
        self.put(OPS_LIST, lines("open"))
        self.he({OPS_LIST: lines("his")})
        self.step()
        texts = [self.read(OPS_LIST)]
        for path in self.kept("list.md"):
            with open(path, "rb") as f:
                texts.append(f.read())
        self.assertIn(lines("open"), texts)

    def test_an_open_rebase_waits_for_the_person(self):
        self.open_rebase()
        result = self.step()
        self.assertEqual(result["status"], "skipped", result)
        self.assertIn("rebase", result["reason"])
        self.assertUntouched(stepkbpull._dream_step_kb_pull, result)

    def test_the_server_is_away(self):
        os.rename(self.hub, self.hub + ".off")
        result = self.step()
        self.assertEqual(result["status"], "skipped")
        self.assertIn("the server could not be read", result["reason"])

    def test_it_does_not_wait_for_ever(self):
        with mock.patch.object(savesend, "pull", wraps=savesend.pull) as pull:
            self.step()
        self.assertEqual(pull.call_args.kwargs["limit"], stepkbpull.DREAM_PULL_TIMEOUT)

    def test_a_fault_of_memfor_is_a_failed_step(self):
        with mock.patch.object(savesend._Send, "_turn",
                               side_effect=ZeroDivisionError("x")):
            result = self.step()
        self.assertEqual(result["status"], "fail")
        self.assertIn("ZeroDivisionError", " ".join(result["said"]))

    def test_nothing_to_receive_from(self):
        self.assertEqual(self.step(self.folder("plain")), {
            "status": "skipped", "reason": "KB is not a git work tree"})
        alone = self.folder("alone")
        gitenv.git(alone, "init", "-q")
        self.assertEqual(self.step(alone), {
            "status": "skipped", "reason": "KB has no upstream"})

    def test_a_plan_does_nothing(self):
        self.he({UI_LIST: lines("his")})
        result = stepkbpull._dream_step_kb_pull(self.ops, True)
        self.assertEqual(result, {"status": "planned",
                                  "would": "kb-git pull (%s)" % self.ops})
        self.assertEqual(self.read(UI_LIST), lines())


if __name__ == "__main__":
    unittest.main()
