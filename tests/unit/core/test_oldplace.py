"""Owning unit file for `agentware_lib.core.config.oldplace` (R-MOD-06).

The first half holds find() and today's lookup together: both answer for the same
hundreds of settings, and must name the same folder. The second half is about a
mistyped name: a folder with nothing but logs and lists in it is no memory.
"""

from tests.unit.core._settings_support import HomeTestCase, config

import itertools
import os
import unittest
from unittest import mock

import agentware_lib.core.config.oldplace as oldplace

DIRECT, ROOT, TEAM = "AGENTWARE_KNOWLEDGE_DIR", "AGENTWARE_ORG_ROOT", "AGENTWARE_TEAM"


class FindTest(HomeTestCase):

    def test_the_same_folder_as_todays_lookup(self):
        """Every mix of variables, the config.env of the home and that of the engine."""
        words = {DIRECT: ("", "/d"), ROOT: ("", "/r"), TEAM: ("", "ops")}
        files = ("", "%s=/file\n" % DIRECT, "%s=\n%s='/later'\n" % (DIRECT, DIRECT),
                 "# %s=/no\n%s=/froot\n" % (DIRECT, ROOT), "%s=fteam\n" % TEAM,
                 '%s=/froot\n %s = "fteam"\n' % (ROOT, TEAM), "%s=\n%s=x\n" % (TEAM, TEAM))
        second = config.CONFIG_PATHS[1]
        seen = set()
        for one, two in itertools.product(files, files):
            self.write(self.old_config, one)
            self.write(second, two)
            for direct, root, team in itertools.product(*words.values()):
                said = {DIRECT: direct, ROOT: root, TEAM: team}
                with mock.patch.dict(os.environ, said):
                    place, today = oldplace.find(), config.resolve_knowledge_dir()
                self.assertEqual(place and place.folder, today, (one, two, said))
                if place:
                    self.assertEqual(place.is_set, place.by != "config.env")
                seen.add(place and place.by)
        self.assertEqual(seen, {None, DIRECT, ROOT, TEAM, "config.env"})

    def test_the_name_that_says_it(self):
        self.write(self.old_config, "%s=/r\n%s=ops\n" % (ROOT, TEAM))
        want = os.path.abspath("/r/teams/ops")
        self.assertEqual(oldplace.find(), (want, "config.env", False))
        for name, word in ((TEAM, "ops"), (ROOT, "/r")):
            with mock.patch.dict(os.environ, {name: word}):
                self.assertEqual(oldplace.find(), (want, name, True))
        with mock.patch.dict(os.environ,
                             AGENTWARE_CONFIG_HOME=os.path.dirname(self.old_config)):
            self.assertEqual(oldplace.find(), (want, "AGENTWARE_CONFIG_HOME", True))
        os.remove(self.old_config)
        self.assertIsNone(oldplace.find())


class MemoryTest(HomeTestCase):

    def test_what_todays_commands_leave_behind_is_no_note(self):
        folder = self.folder("typo")
        self.assertFalse(oldplace.holds_notes(folder))
        for name in (".gitignore", ".index.lock", "FEATURES.md", "index.json",
                     ".cache/bm25.json", "logs/prompts.log", "learnings/index.md",
                     ".tmp-0a1b2c3d", ".git/config"):
            self.write(os.path.join(folder, *name.split("/")), "x")
            self.assertFalse(oldplace.holds_notes(folder), name)
        self.write(os.path.join(folder, "learnings", "one.md"), "x")
        self.assertTrue(oldplace.holds_notes(folder))
        self.assertFalse(oldplace.holds_notes(os.path.join(self.tmp, "nowhere")))

    def test_the_repository_around_a_team(self):
        root = self.repository("work", teams=["ops"], others=["ui"])
        self.assertEqual(oldplace.repository_around(os.path.join(root, "teams", "typo")),
                         root)
        self.assertEqual(sorted(oldplace.team_names(root)), ["ops", "ui"])
        for flat in (root, os.path.join(self.tmp, "notes"),
                     os.path.join(self.folder("x"), "teams", "ops")):
            self.assertIsNone(oldplace.repository_around(flat), flat)
        self.write(os.path.join(root, "teams", "registry.json"), "{ rubbish")
        self.assertEqual(oldplace.team_names(root), [])


if __name__ == "__main__":
    unittest.main()
