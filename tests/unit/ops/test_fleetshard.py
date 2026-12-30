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

sys.path.insert(0, os.path.join(REPO_ROOT, "scripts"))

import agentware_lib.ops.fleet.fleetshard as fleetshard  # noqa: E402

GIVEN = "261226-3a0c07f00019"
SHAPE = r"[0-9]{6}-[0-9a-f]{12}"


def started(value=None):
    """The environment of a process below this start, or below none."""
    env = {k: v for k, v in os.environ.items() if k != "MEMFOR_START"}
    if value is not None:
        env["MEMFOR_START"] = value
    return mock.patch.dict(os.environ, env, clear=True)


class RunIdTest(unittest.TestCase):

    def test_a_run_has_the_id_of_its_start(self):
        with started(GIVEN):
            self.assertEqual(fleetshard._run_id(), GIVEN)

    def test_without_a_start_each_call_has_its_own(self):
        days = [time.strftime("%y%m%d", time.gmtime())]
        with started():
            made = {fleetshard._run_id() for _ in range(50)}
        days.append(time.strftime("%y%m%d", time.gmtime()))
        self.assertEqual(len(made), 50)
        for run in made:
            self.assertRegex(run, "^%s$" % SHAPE)
            self.assertIn(run[:6], days)

    def test_what_is_no_id_never_becomes_a_name(self):
        for value in ("", "../../x", GIVEN + "/x", GIVEN + "\n", "x" + GIVEN,
                      GIVEN.upper(), GIVEN[:-1], GIVEN + "0"):
            with self.subTest(value=value), started(value):
                run = fleetshard._run_id()
                self.assertNotEqual(run, value)
                self.assertRegex(run, "^%s$" % SHAPE)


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
        with started(start), mock.patch.dict(os.environ, {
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
