"""Owning unit file for `agentware_lib.features.dreamsteps.stepindexrebuild` (R-MOD-06)."""

import os
import unittest

from tests.unit.features._dreamnight_support import NightTestCase, mock

from agentware_lib.features.dreamsteps import stepindexrebuild  # noqa: E402

ENTRY = ("---\nid: learn-a\ntitle: a\ncategory: learnings\ntags: [x]\nstatus: active\n"
         "created: 2026-12-01\nupdated: 2026-12-01\nsummary: s\n---\ntext\n")


class IndexRebuildTest(NightTestCase):

    def step(self):
        return stepindexrebuild._dream_step_index_rebuild(self.ops, False)

    def test_a_new_note_is_in_the_lists_and_the_second_time_nothing_changes(self):
        self.note("ops", "learnings/a.md", ENTRY)
        result = self.step()
        self.assertEqual((result["status"], result["entries"], result["index_changed"]),
                         ("ok", 1, True), result)
        self.assertFalse(self.step()["index_changed"])

    def test_no_list_is_made_from_half_a_rebase(self):
        self.note("ops", "learnings/a.md", ENTRY)
        self.open_rebase()
        result = self.step()
        self.assertEqual(result["status"], "skipped", result)
        self.assertIn("rebase", result["reason"])
        self.assertFalse(os.path.exists(self.path("teams/ops/index.json")))
        self.assertUntouched(stepindexrebuild._dream_step_index_rebuild, result)

    def test_what_the_lists_cannot_be_made_from_is_an_error(self):
        with mock.patch.object(stepindexrebuild.index, "rebuild_kb",
                               return_value=(None, {}, ["two notes have one id"])):
            self.assertEqual(self.step(), {"status": "error",
                                           "errors": ["two notes have one id"]})

    def test_a_plan_does_nothing(self):
        result = stepindexrebuild._dream_step_index_rebuild(self.ops, True)
        self.assertEqual(result["status"], "planned")
        self.assertFalse(os.path.exists(self.path("teams/ops/index.json")))


if __name__ == "__main__":
    unittest.main()
