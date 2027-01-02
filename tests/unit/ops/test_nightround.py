"""Owning unit file for `agentware_lib.ops.nightround` (R-MOD-06).

The teams are real folders and each record is a real file. What a visit does is only
written down here; the real ones: `tests/integration/test_night.py`.
"""

from tests._paths import REPO_ROOT
from tests.unit.core import _whichteam_cases as cases
from tests.unit.core._whichteam_support import WorldTestCase, startrecord
from tests.unit.ops.test_tick_schedule import NO_CRON, schedule_host

import argparse
import contextlib
import io
import json
import os
import shutil
import stat
import subprocess
import types
import unittest
from unittest import mock

import agentware_lib.cli as cli  # noqa: E402
import agentware_lib.core.config.mysettings as mysettings  # noqa: E402
import agentware_lib.core.config.whichteam as whichteam  # noqa: E402
import agentware_lib.core.teamid as teamid  # noqa: E402
import agentware_lib.ops.nightround as nightround  # noqa: E402

TEAMS = ["ops", "personal", "client/ui", "work/ui"]


class NightRoundTest(WorldTestCase):

    def setUp(self):
        super().setUp()
        self.flat = self.folder("flat")
        self.write(self.flat + "/learnings/one.md", "a note\n")
        self.visits, self.ends = [], {}

    def visited(self, words, env, **_how):
        """Instead of the program: what it would find, while it would run."""
        with mock.patch.dict(os.environ, env, clear=True):
            record = startrecord.current()
            self.assertFalse(whichteam.nobody_says(), "it has a memory")
            self.assertFalse(nightround.goes_round(), "a visit goes nowhere else")
        self.visits.append((words, env, record))
        name = os.path.basename(env["AGENTWARE_KNOWLEDGE_DIR"])
        return types.SimpleNamespace(returncode=self.ends.get(name, 0),
                                     stdout=b'{"in": "%s"}\r\n' % name.encode(), stderr=b"")

    def go(self, command="dream", format="json", **given):
        """(exit code, what it said, what it said was wrong). Only the night's own call
        goes to visited(): a start record asks `ps` for the processes on macOS and Windows."""
        out, err = io.StringIO(), io.StringIO()
        mine = mock.Mock(wraps=subprocess, run=self.visited,
                         DEVNULL=subprocess.DEVNULL, PIPE=subprocess.PIPE)
        with mock.patch.object(nightround, "subprocess", mine), \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = nightround.go(argparse.Namespace(command=command, format=format, **given))
        return code, out.getvalue(), err.getvalue()

    def test_when_it_goes_round(self):
        self.assertFalse(nightround.goes_round(), "without settings all is as today")
        self.build("memories", "work")
        self.assertTrue(nightround.goes_round(), "a default is for the terminal")
        for name, value in (
                ("MEMFOR_NIGHT_VISIT", "1"), ("MEMFOR_TEAM", "ops"), ("MEMFOR_REPO", "memories"),
                ("AGENTWARE_KNOWLEDGE_DIR", self.flat), ("CLAUDECODE", "1"),
                ("CODEX_THREAD_ID", "1"), ("MEMFOR_START", "/of/a/chat.env"), ("AGENTWARE_ORIGIN", "loop:x")):
            with self.subTest(name=name), mock.patch.dict(os.environ, {name: value}):
                self.assertFalse(nightround.goes_round())
        with mock.patch.dict(os.environ, self.session(cases.ALIVE)):
            self.assertFalse(nightround.goes_round())
        self.settings()
        self.assertFalse(nightround.goes_round(), "nothing to visit")
        self.settings(flat=self.flat)
        self.assertTrue(nightround.goes_round())

    def test_one_record_for_each_team_and_none_for_the_old_kind(self):
        self.build("memories", "work", "client", flat=self.flat, switches=self.home,
                   default={"harness": "codex"})
        with mock.patch.dict(os.environ, MEMFOR_HARNESS="claude"):
            code, said, wrong = self.go(dry_run=True, force=True, steps="a,f")
        self.assertEqual((code, wrong), (0, ""))
        self.assertEqual([(m["memory"], m["code"], m["answer"]["in"])
                          for m in json.loads(said)["memories"]],
                         list(zip(TEAMS, [0] * 4, ("ops", "personal", "ui", "ui")))
                         + [(self.flat, 0, "flat")])
        self.assertEqual({tuple(words[2:]) for words, _env, _record in self.visits},
                         {("dream", "--dry-run", "--force", "--steps", "a,f",
                           "--format", "json")})
        *teams, (_words, env, record) = self.visits
        self.assertIsNone(record)
        self.assertEqual((env["AGENTWARE_KNOWLEDGE_DIR"], env.get("AGENTWARE_CONFIG_HOME")),
                         (self.flat, None))
        self.assertEqual(
            [[record[n] for n in ("KIND", "TEAM", "REPO_NAME", "ME", "HARNESS", "PROGRAM",
                                  "PARENT", "SWITCHES")] for _w, _e, record in teams],
            [["job", team, repo, me, "codex", self.programs["codex"], "", self.home]
             for team, repo, me in (("ops", "work", "a.miller"), ("personal", "memories", "ana"),
                                    ("ui", "client", "ana"), ("ui", "work", "a.miller"))])
        for _words, env, record in self.visits[:-1]:
            self.assertEqual(os.path.realpath(record["ENGINE"]), os.path.realpath(REPO_ROOT))
            self.assertEqual({n: env.get(n) for n in startrecord.handover(record)},
                             startrecord.handover(record))
            self.assertNotIn("MEMFOR_HARNESS", env)
        self.assertEqual(os.listdir(startrecord.starts()), [], "a visit leaves no record")

    def test_a_memory_that_is_gone_stops_no_other(self):
        self.build("memories", "work", "client", flat=os.path.join(self.tmp, "no"))
        os.rename(os.path.join(self.tmp, "client"), os.path.join(self.tmp, "away"))
        self.ends["personal"] = 1
        code, said, wrong = self.go(format="text")
        self.assertEqual([env["MEMFOR_NIGHT_VISIT"] for _words, env, _record in self.visits],
                         ["1"] * 3, "else a fault could start rounds in rounds, without an end")
        self.assertEqual(code, 1, "the first one that is not 0")
        self.assertEqual([line for line in said.splitlines() if line.endswith(":")],
                         [name + ":" for name in TEAMS] + [os.path.join(self.tmp, "no") + ":"])
        self.assertEqual(len(self.visits), 3)
        self.assertIn('"client" is not at', wrong)
        self.assertIn(os.path.join(self.tmp, "no"), wrong)
        self.assertNotIn("AGENTWARE_KNOWLEDGE_DIR", wrong, "nobody has typed that")

    def test_one_memory_answers_as_ever(self):
        """And nobody has set up a harness: the night opens none."""
        self.build("memories", ready=(), default={})
        self.assertEqual(self.go(command="tick"), (0, '{"in": "personal"}\n', ""))
        words, _env, record = self.visits[0]
        self.assertEqual(words[2:], ["tick", "--format", "json"])
        self.assertEqual((record["HARNESS"], record["PROGRAM"]), ("claude", ""))

    def test_no_scheduler_no_line(self):
        """Several teams, no default: nobody is asked for one, and where nothing could run
        the line, both commands write nothing."""
        self.build("work", default={})
        os.environ.update(AGENTWARE_DREAM="1", AGENTWARE_DREAM_SCHEDULE="03:30")
        for command in ("dream", "tick"):
            before = self.everything()
            for platform, found in NO_CRON:
                with self.subTest(command=command, platform=platform), \
                        schedule_host(platform, crontab=found) as ran:
                    code, said, wrong = self.cli(command, "--install-schedule")
                    self.assertEqual((code, said, ran), (2, "", []), wrong)
                    self.assertIn("nothing was scheduled", wrong)
                    self.assertEqual(self.everything(), before)
            with schedule_host("linux", crontab="/usr/bin/crontab") as ran:
                self.assertEqual(self.cli(command, "--install-schedule")[::2], (0, ""))
            self.assertIn(b"agentware %s >> " % command.encode(), ran[1][1])
            self.assertEqual(self.cli(command, "--uninstall-schedule")[::2], (0, ""))
            shutil.rmtree(os.path.join(self.home, ".agentware"))

    def cli(self, *words):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = cli.main(list(words))
        return code, out.getvalue(), err.getvalue()

    def test_the_log_of_the_scheduler(self):
        """Without settings in the memory. With them it is the same for each one."""
        with mock.patch.dict(os.environ, AGENTWARE_KNOWLEDGE_DIR=self.flat):
            self.assertEqual(nightround.log_folder(), os.path.join(self.flat, "logs"))
            self.build("memories")
            there = os.path.join(startrecord.home(), "private", ".night")
            self.assertEqual(nightround.log_folder(), there)
        self.assertEqual(nightround.log_folder(), there)
        os.makedirs(startrecord.home(), exist_ok=True)
        nightround.make_log_folder()
        if os.name != "nt":
            for folder in (os.path.dirname(there), there):
                self.assertEqual(stat.S_IMODE(os.stat(folder).st_mode), 0o700, folder)
        self.assertNotEqual(teamid.folder_name(".night"), ".night", "no team can have it")

    def test_nothing_set_up_at_all(self):
        there = os.path.join(self.home, ".agentware", "logs")
        self.assertEqual(nightround.log_folder(), there)
        nightround.make_log_folder()
        self.assertTrue(os.path.isdir(there))

    def test_the_folders_of_all(self):
        self.assertEqual(nightround.folders(), [])
        self.build("memories", "work", "client", flat=self.flat)
        os.rename(os.path.join(self.tmp, "client"), os.path.join(self.tmp, "away"))
        self.assertEqual([os.path.relpath(f, self.tmp) for f in nightround.folders()], [
            os.path.join("work", "teams", "ops"), os.path.join("memories", "teams", "personal"),
            os.path.join("work", "teams", "ui"), "flat"])
        self.write(mysettings.path(), "{")
        self.assertEqual(nightround.folders(), [], "whoever needs a team hears of it")

    def test_a_step_that_there_is_not(self):
        """Said once, and no memory is visited."""
        self.build("memories", "work")
        with mock.patch.object(nightround, "_visit", side_effect=AssertionError):
            code, said, wrong = self.cli("dream", "--steps", "zz")
        self.assertEqual((code, said, wrong.count("zz")), (2, "", 1), wrong)


if __name__ == "__main__":
    unittest.main()
