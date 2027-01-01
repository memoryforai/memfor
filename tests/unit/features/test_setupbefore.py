"""Owning unit file for `agentware_lib.features.setupbefore` (R-MOD-06).

Whether something may be entered at all, asked without writing. Whole setups, each kind of
older memory and each step at which one can end: `tests/integration/test_setup_halfway.py`.
"""

from tests.unit.features._setup_support import SetupTestCase

import os
import types
import unittest

import agentware_lib.features.setupbefore as setupbefore
import agentware_lib.features.setupfound as setupfound
from agentware_lib.core.saysetup import Stop


class BeforeTest(SetupTestCase):

    def setUp(self):
        super().setUp()
        self.work = self.memory(teams=("ops", "ui"), server=False)
        self.before(AGENTWARE_ORG_ROOT=self.work, AGENTWARE_TEAM="ops")

    def before(self, data=None, **names):
        if names:
            self.write(self.old_config, "".join("%s=%s\n" % row for row in names.items()))
        self.now = setupbefore.Before(data or {}, setupfound.look())
        return self.now

    def entry(self, folder, *teams):
        return types.SimpleNamespace(folder=folder, me="ana", teams=dict.fromkeys(teams, "id"))

    def stops(self, *entries):
        with self.assertRaises(Stop) as got:
            self.now.may_enter(list(entries))
        self.assertIn("Nothing was changed.", str(got.exception))
        return got.exception.situation

    def test_the_memory_of_today_is_among_them(self):
        other, mine = self.entry(self.folder("other"), "own"), self.entry(self.work, "ops", "ui")
        self.now.may_enter([other, mine])
        self.assertEqual(self.now.in_order([other, mine]), [mine, other])
        self.assertFalse(self.now.would_lead_away([other, mine]))
        self.assertEqual(self.stops(other), "today's memory")
        self.assertEqual(self.stops(), "today's memory")
        self.assertTrue(self.now.would_lead_away([other]))
        self.assertTrue(self.now.would_lead_away([]))

    def test_the_team_of_today(self):
        self.assertEqual(self.stops(self.entry(self.work, "ui")), "today's team")
        os.rename(self.work + "/teams/ops", self.work + "/teams/.ops")
        self.assertEqual(self.stops(self.entry(self.work, "ui")), "today's team gone")

    def test_from_the_first_entry_on_the_settings_decide(self):
        for data in ({"repositories": {"x": {}}}, {"flat": "/x"}):
            self.before(data).may_enter([])
            self.assertFalse(self.now.would_lead_away([]))

    def test_no_memory_lies_there(self):
        for folder in (os.path.join(self.home, "usb"), self.folder("empty")):
            self.before(AGENTWARE_KNOWLEDGE_DIR=folder)
            self.assertEqual(self.stops(), "memory not there")
            self.before(AGENTWARE_ORG_ROOT=folder, AGENTWARE_TEAM="ops")
            self.assertEqual(self.stops(self.entry(self.work, "ops")), "memory not there")

    def test_nothing_of_before(self):
        os.unlink(self.old_config)
        self.before().may_enter([])
        self.now.may_enter([self.entry(self.work, "ops")])

    def test_which_old_memory_is_noted(self):
        """The one of config.env, also if a variable of this terminal names another one."""
        notes, more = self.folder("home", "notes"), self.folder("home", "more")
        for folder in (notes, more):
            self.write(folder + "/a.md", "a\n")
        os.environ["AGENTWARE_KNOWLEDGE_DIR"] = more
        now = self.before(AGENTWARE_KNOWLEDGE_DIR=notes)
        self.assertEqual((now.flat, now.more), (notes, [more]))


if __name__ == "__main__":
    unittest.main()
