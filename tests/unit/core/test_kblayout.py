"""Owning unit file for `agentware_lib.core.kblayout` (R-MOD-06): where the logs lie.

The names of the layout, its `.gitignore` and the guard for the pointer have their tests
in tests/unit/features/test_setupcmd.py and tests/gates/test_kbtarget_guard.py.
"""

from tests.unit.core import _whichteam_cases as cases
from tests.unit.core._whichteam_support import WorldTestCase, startrecord

import os
import stat
import unittest
from unittest import mock

import agentware_lib.core.kblayout as kblayout
import agentware_lib.core.teamid as teamid

PROMPTS = "logs/prompts.log"


class LogsTest(WorldTestCase):

    def setUp(self):
        super().setUp()
        self.build("memories", "work", "client")
        self.ops = os.path.join(self.tmp, "work", "teams", "ops")
        self.private = os.path.join(startrecord.home(), "private")
        self.mine = os.path.join(self.private, teamid.read(self.ops), "logs")

    def inside(self):
        return mock.patch.dict(os.environ, self.session(cases.ALIVE))

    def test_in_a_session_the_private_files_of_its_team(self):
        before = {p: d for p, d in self.everything().items() if p.startswith(self.ops)}
        with self.inside():
            self.assertEqual(kblayout.logs_dir(self.ops), self.mine)
            self.assertFalse(os.path.exists(self.private), "asking makes nothing")
            path = kblayout.log_file(self.ops, "logs/steering/queue.jsonl")
            self.assertEqual(path, os.path.join(self.mine, "steering", "queue.jsonl"))
            self.assertTrue(os.path.isdir(os.path.dirname(path)))
            self.assertEqual(kblayout.shown_log(self.ops, PROMPTS),
                             os.path.join(self.mine, "prompts.log"))
            if os.name != "nt":
                for folder in (self.private, os.path.dirname(self.mine), self.mine):
                    self.assertEqual(stat.S_IMODE(os.stat(folder).st_mode), 0o700, folder)
        after = {p: d for p, d in self.everything().items() if p.startswith(self.ops)}
        self.assertEqual(after, before)

    def test_another_folder_than_the_memory_of_the_session(self):
        notes = self.folder("notes")
        with self.inside():
            self.assertEqual(kblayout.logs_dir(notes), os.path.join(notes, "logs"))

    def test_without_a_start_below_the_memory(self):
        old = os.path.join(self.ops, "logs")
        self.assertEqual(kblayout.logs_dir(self.ops), old)
        self.assertEqual(kblayout.log_file(self.ops, PROMPTS), os.path.join(old, "prompts.log"))
        self.assertEqual(kblayout.shown_log(self.ops, PROMPTS), PROMPTS)
        self.assertFalse(os.path.exists(self.private))

    def test_whoever_reads_finds_both(self):
        old = os.path.join(self.ops, "logs")
        self.assertEqual(kblayout.logs_dirs(self.ops), [old])
        os.makedirs(self.mine)
        self.assertEqual(kblayout.logs_dirs(self.ops), [old, self.mine])
        self.assertEqual(kblayout.log_files(self.ops, PROMPTS), [
            os.path.join(folder, "prompts.log") for folder in (old, self.mine)])
        with self.inside():
            self.assertEqual(kblayout.logs_dirs(self.ops), [old, self.mine])
        ui = os.path.join(self.tmp, "work", "teams", "ui")
        self.assertEqual(kblayout.logs_dirs(ui), [os.path.join(ui, "logs")])

    def test_the_one_that_was_written_last(self):
        places = [self.write(os.path.join(folder, "report.md"), "x") for folder in
                  (os.path.join(self.ops, "logs"), self.mine)]
        for new, old in (places, places[::-1]):
            os.utime(new, (2000, 2000))
            os.utime(old, (1000, 1000))
            self.assertEqual(kblayout.newest_log(self.ops, "logs/report.md"), new)
            os.remove(old)
            self.assertEqual(kblayout.newest_log(self.ops, "logs/report.md"), new)
            self.write(old, "x")

    def test_an_id_that_leads_out_of_the_private_files(self):
        """A colleague can write anything into a `.team-id`."""
        self.write(os.path.join(startrecord.home(), "logs", "prompts.log"), "x")
        os.makedirs(self.private)
        self.write(os.path.join(self.ops, ".team-id"), "..\n")
        self.assertEqual(kblayout.logs_dirs(self.ops), [os.path.join(self.ops, "logs")])
        for number in ("..", "a/b", "", "con", "x" * 65, "\udce4"):
            self.assertRegex(teamid.folder_name(number), "^[0-9a-f]{20}$")
        self.assertEqual(teamid.folder_name("0a1b"), "0a1b")

    def test_only_a_log_has_a_place_there(self):
        for ask in (kblayout.log_file, kblayout.log_files):
            with self.assertRaises(ValueError):
                ask(self.ops, "learnings/x.md")


if __name__ == "__main__":
    unittest.main()
