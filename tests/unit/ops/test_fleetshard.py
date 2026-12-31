"""Owning unit file for `agentware_lib.ops.fleet.fleetshard` (R-MOD-06).

The file of one run: its name, who may choose it, and that a report reads old files and
new ones. How the line gets into git at the end of a run, also with the loop of an older
engine, stands in `tests/integration/test_two_clones.py` (`LoopTest`).
"""

import argparse
import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

from tests._paths import REPO_ROOT
from tests.unit.core._record_support import ComputerTestCase

sys.path.insert(0, os.path.join(REPO_ROOT, "scripts"))

import agentware_lib.core.startrecord as startrecord  # noqa: E402
import agentware_lib.ops.fleet.fleetshard as fleetshard  # noqa: E402

GIVEN = "261226-3a0c07f00019"


class RunIdTest(ComputerTestCase):

    def test_a_run_has_the_id_of_its_record(self):
        record = startrecord.write(self.given(KIND="run", PLAN="pot"))
        os.environ[startrecord.VARIABLE] = record.path
        self.assertEqual(fleetshard._run_id(), record["ID"])
        self.assertRegex(record["ID"], "^%s$" % startrecord.ID_SHAPE)

    def test_without_a_record_each_call_has_its_own(self):
        """Nor does a wrong one stop the line, and its name becomes no name of a file."""
        broken = startrecord.write(self.given())
        self.write(broken.path, "ID=../../x\n")
        days = [time.strftime("%y%m%d", time.gmtime())]
        for value in ("", "../../x", GIVEN, broken.path, broken.path + ".gone"):
            os.environ[startrecord.VARIABLE] = value
            with self.subTest(value=value):
                made = {fleetshard._run_id() for _ in range(50)}
                days.append(time.strftime("%y%m%d", time.gmtime()))
                self.assertEqual(len(made), 50)
                for run in made:
                    self.assertRegex(run, "^%s$" % startrecord.ID_SHAPE)
                    self.assertNotIn(run, (GIVEN, broken["ID"]))
                    self.assertIn(run[:6], days)


class NameTest(unittest.TestCase):

    def test_the_name_of_the_file(self):
        for handle, first in (("ana", "ana"), ("a.miller", "a.miller"),
                              ("../ana b", "..ana-b"), ("", "unknown"),
                              (None, "unknown"), ("!!!", "unknown")):
            with self.subTest(handle=handle):
                self.assertEqual(
                    fleetshard.fleet_shard_path("memory", handle, GIVEN),
                    os.path.join("memory", "fleet", "%s.%s.jsonl" % (first, GIVEN)))

    def test_the_person_in_a_name(self):
        for name, handle in (("ana.jsonl", "ana"), ("a.miller.jsonl", "a.miller"),
                             ("ana.%s.jsonl" % GIVEN, "ana"),
                             ("a.miller.%s.jsonl" % GIVEN, "a.miller"),
                             ("ana.261226-short.jsonl", "ana.261226-short")):
            with self.subTest(name=name):
                self.assertEqual(fleetshard._handle_of(name), handle)


class SinkTest(unittest.TestCase):
    """A real memory with one team, `ops`."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="aw-fleet-")
        self.addCleanup(tmp.cleanup)
        self.root = os.path.realpath(tmp.name)
        self.team = os.path.join(self.root, "teams", "ops")
        self.sink = os.path.join(self.team, "fleet")
        os.makedirs(self.team)
        with open(os.path.join(self.team, "MAIN.md"), "w", encoding="utf-8") as f:
            f.write("x\n")
        subprocess.run(["git", "init", "-q", self.root], check=True)

    def emit(self, start=None, handle="ana", outcome="completed"):
        """`fleet-emit` below this start -> its answer."""
        args = argparse.Namespace(outcome=outcome, feature="pot", format="json",
                                  ts="2026-12-26T10:00:00Z")
        said = io.StringIO()
        given = mock.patch.object(fleetshard, "_run_id", return_value=start) if start \
            else contextlib.nullcontext()
        with given, mock.patch.dict(os.environ, {
                "AGENTWARE_KNOWLEDGE_DIR": self.team, "AGENTWARE_USER_HANDLE": handle}), \
                contextlib.redirect_stdout(said):
            self.assertEqual(fleetshard.cmd_fleet_emit(args), 0)
        return json.loads(said.getvalue())

    def lines(self, name):
        with open(os.path.join(self.sink, name), encoding="utf-8") as f:
            return [json.loads(line)["outcome"] for line in f]

    def test_each_call_without_a_start_is_a_run_and_staged(self):
        paths = {self.emit()["path"] for _ in range(3)}
        self.assertEqual({os.path.basename(p) for p in paths}, set(os.listdir(self.sink)))
        self.assertEqual(len(paths), 3)
        staged = subprocess.run(
            ["git", "-C", self.root, "diff", "--cached", "--name-only"],
            stdout=subprocess.PIPE, text=True, check=True).stdout.split()
        self.assertEqual(sorted(staged), sorted(
            "teams/ops/fleet/" + os.path.basename(p) for p in paths))

    def test_one_start_has_one_file_for_each_person(self):
        self.emit(GIVEN)
        self.emit(GIVEN, outcome="post_hook_failure")
        self.emit(GIVEN, handle="ben")
        self.assertEqual(sorted(os.listdir(self.sink)),
                         ["ana.%s.jsonl" % GIVEN, "ben.%s.jsonl" % GIVEN])
        self.assertEqual(self.lines("ana.%s.jsonl" % GIVEN),
                         ["completed", "post_hook_failure"])

    def test_a_report_reads_old_files_and_new_ones(self):
        """A line without a person has the one in the name of its file."""
        self.emit(GIVEN)
        for name, line in (("ana.jsonl", {"outcome": "sync_failed"}),
                           ("ben.%s.jsonl" % GIVEN, {"outcome": "unknown"}),
                           ("notes.md", {"outcome": "no line of a run"})):
            with open(os.path.join(self.sink, name), "w", encoding="utf-8") as f:
                f.write(json.dumps(line) + "\nnot a line of json\n")
        self.assertEqual(
            sorted((e["handle"], e["team"], e["outcome"])
                   for e in fleetshard.fleet_read_all(self.root)),
            [("ana", "ops", "completed"), ("ana", "ops", "sync_failed"),
             ("ben", "ops", "unknown")])


if __name__ == "__main__":
    unittest.main()
