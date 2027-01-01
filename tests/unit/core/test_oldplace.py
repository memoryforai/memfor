"""Owning unit file for `agentware_lib.core.config.oldplace` (R-MOD-06).

The first half holds find() and today's lookup together: both answer for the same
hundreds of settings, and must name the same folder. The second half is about the
repository around a folder. Whether a memory is there: test_placecheck.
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

    def test_without_the_variables_of_this_terminal(self):
        self.write(self.old_config, "%s=/r\n%s=ops\n" % (ROOT, TEAM))
        with mock.patch.dict(os.environ, {DIRECT: "/d", TEAM: "ui"}):
            self.assertEqual(oldplace.without_variables(),
                             (os.path.abspath("/r/teams/ops"), "config.env", False))
        os.remove(self.old_config)
        with mock.patch.dict(os.environ, {DIRECT: "/d"}):
            self.assertIsNone(oldplace.without_variables())

    def test_which_name_leads_to_a_folder_that_is_gone(self):
        """A refusal prints the line that changes this name, and no other."""
        def gone(folder):
            return oldplace.gone(os.path.abspath(folder))
        away = os.path.abspath("/r")
        self.write(self.old_config, "%s=/r\n%s=ops\n" % (ROOT, TEAM))
        for folder in ("/r", "/r/teams/ops"):
            self.assertEqual(gone(folder), (
                "old memory gone", dict(path=away, option="--set-org-root")))
        self.write(self.old_config, "%s=/d\n" % DIRECT)
        flat = ("old memory gone", dict(path=os.path.abspath("/d"), option="--set-knowledge-dir"))
        self.assertEqual(gone("/d"), flat)
        os.remove(self.old_config)
        self.assertEqual(gone("/d"), flat, "only the settings of memfor name it")
        for name, value, folder in ((DIRECT, "/d", "/d"), (ROOT, "/r", "/r/teams/ops")):
            with mock.patch.dict(os.environ, {name: value}):
                self.assertEqual(gone(folder), ("old name wrong", dict(
                    path=os.path.abspath(value), by=name, name=name)))
        there = self.folder("notes")
        with mock.patch.dict(os.environ, {ROOT: there}):
            folder = os.path.join(there, "teams", "ops")
            self.assertEqual(gone(folder)[1]["path"], folder, "the repository is there")

    def test_every_name_also_a_hidden_one(self):
        """The variable hides the file, the direct name hides the repository."""
        self.write(self.old_config, "%s=/one\n%s=/r\n%s=ops\n" % (DIRECT, ROOT, TEAM))
        self.assertEqual(oldplace.every(), [(os.path.abspath("/one"), False),
                                            (os.path.abspath("/r"), True)])
        with mock.patch.dict(os.environ, {DIRECT: "/d", ROOT: "/r"}):
            self.assertEqual(oldplace.every(), [
                (os.path.abspath("/d"), False), (os.path.abspath("/one"), False),
                (os.path.abspath("/r"), True)])
            self.assertIn(oldplace.find().folder, [f for f, _root in oldplace.every()])


class AroundTest(HomeTestCase):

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
