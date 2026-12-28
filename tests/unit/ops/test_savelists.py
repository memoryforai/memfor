"""Owning unit file for `agentware_lib.ops.savelists` (R-MOD-06)."""

import json
import os
import unittest
from unittest import mock

from tests.unit.ops._saver_support import SaverTestCase

import agentware_lib.knowledge.index.indexrebuild as indexrebuild  # noqa: E402
import agentware_lib.ops.kbpull as kbpull  # noqa: E402
import agentware_lib.ops.savelists as savelists  # noqa: E402

ENTRY = """---
id: learn-%s
title: %s
category: learnings
tags: [x]
status: active
created: 2026-12-01
updated: 2026-12-01
summary: s
---
text
"""


class ChangedTest(SaverTestCase):

    def changed(self, *names):
        before = self.git("rev-parse", "HEAD")
        for name in names:
            self.put(name, "new\n")
        self.by_hand()
        return savelists.changed(self.clone, before, self.git("rev-parse", "HEAD"))

    def test_only_folders_whose_entries_differ(self):
        self.assertEqual(self.changed("README.md", "teams/ops/list.md",
                                      "teams/ops/work/p/plan.md"), {})
        self.assertEqual(self.changed("teams/ops/learnings/a.md", "teams/ui/skills/s/SKILL.md",
                                      "teams/ui/learnings/b.md"),
                         {"teams/ops/": False, "teams/ui/": True})


class RenewTest(SaverTestCase):

    def test_a_note_that_came_is_in_the_index(self):
        self.note("ops", "learnings/a.md", ENTRY % ("a", "a"))
        with mock.patch.object(kbpull, "_skill_reconcile_after_pull") as skills:
            self.assertEqual(savelists.renew(self.clone, {"teams/ops/": False}), [])
            skills.assert_not_called()
            self.assertEqual(savelists.renew(self.clone, {"teams/ops/": True}), [])
            skills.assert_called_once_with(self.slashes(self.path("teams/ops")))
        with open(self.path("teams/ops/index.json"), encoding="utf-8") as f:
            self.assertEqual([e["id"] for e in json.load(f)["entries"]], ["learn-a"])

    def test_a_folder_that_has_gone(self):
        self.assertEqual(savelists.renew(self.clone, {"teams/old/": True}), [])
        self.assertFalse(os.path.exists(self.path("teams/old")))

    def test_whatever_fails_is_named_and_the_next_folder_is_done(self):
        done = []

        def rebuild(folder):
            done.append(os.path.basename(folder))
            if folder.endswith("ops"):
                raise OSError(28, "No space left on device")
            return {}, {}, ["b.md: no title"]

        with mock.patch.object(indexrebuild, "rebuild_kb", rebuild):
            notes = savelists.renew(self.clone, {"teams/ui/": True, "teams/ops/": False})
        self.assertEqual(done, ["ops", "ui"])
        self.assertEqual([(s, p["path"]) for s, p in notes],
                         [("lists fail", "teams/ops/"), ("lists fail", "teams/ui/")])
        self.assertIn("no title", self.told(mock.Mock(notes=notes)))


if __name__ == "__main__":
    unittest.main()
