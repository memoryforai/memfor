"""The places of the engine that start a program with another memory or another engine on
purpose, called inside a session: the child gets a record of its own (`core.jobrecord`) and
goes through, and our own test suite gets none of the session. Without that each of them
would be refused, and a lane, an update or a gate would end red without a fault.
"""

import os
import shlex
import shutil
import subprocess
import sys
import unittest
from unittest import mock

from tests.integration._twin_support import BASH
from tests.unit.core import _whichteam_cases as cases
from tests.unit.core._session_support import IMPORTS
from tests.unit.core._whichteam_support import WorldTestCase, startrecord

import agentware_lib.core.jobrecord as jobrecord
import agentware_lib.features.fanout as fanout
import agentware_lib.features.graphdag.graphlane as graphlane
import agentware_lib.features.pkgapply as pkgapply
import agentware_lib.ops.audit as audit
import agentware_lib.ops.reviewremediate as reviewremediate
import agentware_lib.retrieval.ledger as ledger
import agentware_lib.retrieval.regressiongate.abgate as abgate

ASKS = IMPORTS + """
import agentware_lib.core.config as config
import agentware_lib.core.startrecord as startrecord
try:
    record = startrecord.may_use(config.resolve_knowledge_dir(), True)
    print("plain" if record is None else record["KIND"], config.resolve_knowledge_dir())
except startrecord.Refused as refused:
    print("refused", refused.situation)
"""


class PlacesTest(WorldTestCase):

    def setUp(self):
        super().setUp()
        self.build("memories", "work")
        self.ops = os.path.join(self.tmp, "work", "teams", "ops")
        made = mock.patch.object(jobrecord, "_made", set())
        made.start()
        self.addCleanup(made.stop)
        inside = mock.patch.dict(os.environ, self.session(cases.ALIVE))
        inside.start()
        self.addCleanup(inside.stop)
        self.engine = os.path.join(self.tmp, "engine")
        self.write(os.path.join(self.engine, "scripts", "agentware"), "")
        self.lane = os.path.join(self.tmp, "lane")
        shutil.copytree(os.path.join(self.tmp, "work"), self.lane)
        self.asks = [sys.executable.replace("\\", "/"), "-c", ASKS]

    def tearDown(self):
        self.assertEqual(len(startrecord.records()), 1, "the record of a job goes with it")
        super().tearDown()

    def given(self, module, start):
        """The variables that the child of start() gets; it is not started. Only `module`
        gets the stand-in: whether the session lives is asked of a real `ps` on a Mac and
        in Git Bash."""
        seen = []

        def run(*_args, env=None, **_more):
            record = startrecord.read(env["MEMFOR_START"]) if "MEMFOR_START" in env else None
            seen.append((env, record))
            return subprocess.CompletedProcess((), 0, "{}", "")
        stand_in = mock.Mock(wraps=subprocess, PIPE=subprocess.PIPE,
                             TimeoutExpired=subprocess.TimeoutExpired)
        stand_in.run = run
        with mock.patch.object(module, "subprocess", stand_in):
            start()
        self.assertEqual(len(seen), 1)
        return seen[0]

    # --- another memory
    def test_the_gate_of_a_lane(self):
        gate = shlex.join(self.asks)
        with self.assertRaises(startrecord.Refused) as got:
            fanout._run_gate(gate, self.tmp, self.lane)
        self.assertEqual(got.exception.situation, "other memory", "nobody has made it here")
        jobrecord.made(self.lane)
        code, said = fanout._run_gate(gate, self.tmp, self.lane)
        self.assertEqual((code, said.split(None, 1)), (0, [
            "job", os.path.join(self.lane, "teams", "ops") + "\n"]))

    def test_the_line_of_a_gate_arrives_as_it_was_written(self):
        """bash.exe makes one backslash of two in its command line; a path has them."""
        jobrecord.made(self.lane)
        text = r"""\\server\share C:\\x\y a\\\\b "q" $HOME * %PATH% ü"""
        code, said = fanout._run_gate("printf '%%s|' '%s'; echo \"${%s-gone}\"" % (
            text, fanout._GATE_LINE), self.tmp, self.lane)
        self.assertEqual((code, said), (0, text + "|gone\n"))
        self.assertEqual(fanout._run_gate("exit 7", self.tmp, self.lane)[0], 7)

    def test_the_way_of_a_gate_on_windows(self):
        """Asked on every system, with the bash that is here."""
        with mock.patch.dict(os.environ, {fanout._GATE_LINE: r"""printf '%s' 'a\\b "c"'; exit 3"""}):
            done = subprocess.run([BASH, "-c", fanout._RUN_GATE_LINE], stdout=subprocess.PIPE)
        self.assertEqual((done.returncode, done.stdout), (3, rb'a\\b "c"'))
        self.assertNotIn("\\", fanout._RUN_GATE_LINE)

    def test_the_loop_of_a_lane_outlives_this_command(self):
        jobrecord.made(self.lane)
        with mock.patch.object(graphlane, "_graph_spawn", lambda _argv, _cwd, env: env):
            env = graphlane._graph_drive_lane(
                {"feature": "pot", "kb_path": self.lane, "worktree": self.tmp})
        record = startrecord.read(env["MEMFOR_START"])
        self.assertEqual((record["KIND"], record["REPO"]), ("job", self.lane))
        self.assertTrue(startrecord.forget(record))

    # --- another engine
    def test_an_update_tries_the_new_engine(self):
        head = os.path.join(self.engine, "scripts", "agentware")
        for module, start in (
                (pkgapply, lambda: pkgapply._pkg_migrate_after_apply(self.engine, self.ops)),
                (abgate, lambda: abgate._ab_head_recall(
                    head, self.ops, "bm25", 5, "2026-01-01", "gold.json"))):
            _env, record = self.given(module, start)
            self.assertEqual((record["KIND"], record["ENGINE"], record["MEMORY"]),
                             ("job", self.engine, self.ops))

    def test_the_smoke_test_of_an_update(self):
        code, said = pkgapply._pkg_run_bounded(self.asks, self.engine, self.ops, 60)
        self.assertEqual((code, said), (0, "refused other engine"),
                         "its record is for the new engine, and this is the old one")

    # --- the same memory and engine
    def test_the_benchmark_of_an_audit(self):
        self.write(os.path.join(self.ops, "benchmarks", "recall-gold.json"), "[]")
        env, record = self.given(audit, lambda: audit._audit_gate_check(self.ops))
        self.assertEqual((record["KIND"], env["AGENTWARE_KNOWLEDGE_DIR"]), ("chat", self.ops))

    # --- our own tests
    def test_our_own_tests_get_nothing_of_the_session(self):
        for module, start in (
                (audit, audit._audit_tests_check),
                (ledger, ledger._record_test_passrate_detail)):
            with self.subTest(module=module.__name__), \
                    mock.patch.dict(os.environ, AGENTWARE_NESTED_UNITTEST=""):
                env, record = self.given(module, start)
                self.assertIsNone(record)
                self.assertNotEqual(env["HOME"], self.home)
                self.assertNotIn("AGENTWARE_KNOWLEDGE_DIR", env)
        seen = []
        with mock.patch.object(reviewremediate, "_review_subprocess_rc",
                               lambda cmd, *_a, env=None, **_k: seen.append((cmd, env)) or 0):
            reviewremediate._review_run_gate_chain(["tests/unit/core/test_say.py"])
        env = next(env for cmd, env in seen if "unittest" in cmd)
        self.assertNotIn("MEMFOR_START", env)


if __name__ == "__main__":
    unittest.main()
