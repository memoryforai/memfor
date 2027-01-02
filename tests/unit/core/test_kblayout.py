"""Owning unit file for `agentware_lib.core.kblayout` (R-MOD-06): is a memory one without
teams, the lines that its `.gitignore` needs, and where its logs lie.
"""

from tests.unit.core import _whichteam_cases as cases
from tests.unit.core._whichteam_support import WorldTestCase, startrecord

import os
import shutil
import stat
import tempfile
import unittest
from unittest import mock

import agentware_lib.core.kblayout as kblayout
import agentware_lib.core.teamid as teamid

PROMPTS = "logs/prompts.log"


class LayoutTestCase(unittest.TestCase):

    def setUp(self):
        box = tempfile.TemporaryDirectory(prefix="aw-layout-")
        self.addCleanup(box.cleanup)
        self.folder = box.name

    def put(self, name, data=b""):
        path = os.path.join(self.folder, *name.split("/"))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(data)


class FlatTest(LayoutTestCase):
    """The attack of task 16, round 84: a folder `teams` in the memory of one person."""

    def test_without_a_folder_for_teams(self):
        self.assertTrue(kblayout.flat(self.folder))
        self.put("MAIN.md")
        self.assertTrue(kblayout.flat(self.folder))

    def test_a_folder_of_that_name_makes_no_teams(self):
        for mark in ("MAIN.md", ".initialized"):
            self.put(mark)
            os.makedirs(os.path.join(self.folder, "teams"), exist_ok=True)
            self.assertTrue(kblayout.flat(self.folder))
            self.put("teams/arsenal.md")
            for name in ("players.md", "MAIN.md", "learnings/a.md", "projects/b.md", "work/c.md"):
                self.put("teams/arsenal/" + name)  # round 96: notes about a team
            self.assertTrue(kblayout.flat(self.folder))
            os.unlink(os.path.join(self.folder, mark))
            self.assertFalse(kblayout.flat(self.folder))  # nothing says that it is one

    def test_with_real_teams(self):
        for sign in ("teams/registry.json", "teams/ops/.team-id", "teams/ops/.initialized"):
            self.put("MAIN.md")
            self.put(sign)
            with self.subTest(sign):
                self.assertFalse(kblayout.flat(self.folder))
            shutil.rmtree(os.path.join(self.folder, "teams"))
            os.makedirs(os.path.join(self.folder, "teams", "arsenal"))
            self.assertTrue(kblayout.flat(self.folder))

    def test_an_older_one_in_which_somebody_works_for_a_team(self):
        """Nothing in its folders shows the teams: whoever names one of them does."""
        self.put("MAIN.md")
        self.put("teams/ops/MAIN.md")
        self.assertTrue(kblayout.flat(self.folder))
        self.addCleanup(kblayout._WITH_TEAMS.clear)
        kblayout.has_teams(self.folder + os.sep)
        self.assertFalse(kblayout.flat(self.folder))
        self.assertTrue(kblayout.flat(os.path.join(self.folder, "teams", "ops")))


class GitignoreTest(LayoutTestCase):

    def lines(self):
        with open(os.path.join(self.folder, ".gitignore"), "rb") as f:
            return f.read()

    def test_a_new_one_and_one_that_has_all(self):
        self.assertEqual(kblayout._ensure_kb_gitignore(self.folder), "created")
        before = self.lines()
        self.assertEqual(kblayout._ensure_kb_gitignore(self.folder), "kept")
        self.assertEqual(self.lines(), before)

    def test_a_letter_of_an_old_encoding_stays_as_it_is(self):
        """The attack of task 16, round 84: every command of the night ended there."""
        mine = "# für Entwürfe\r\nlogs/\r\n".encode("cp1252")
        self.put(".gitignore", mine)
        self.assertEqual(kblayout._ensure_kb_gitignore(self.folder), "appended")
        self.assertTrue(self.lines().startswith(mine))
        self.assertIn(b"\n.index.lock\n", self.lines())
        self.assertEqual(kblayout._ensure_kb_gitignore(self.folder), "kept")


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
