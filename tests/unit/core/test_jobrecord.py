"""Owning unit file for `agentware_lib.core.jobrecord` (R-MOD-06).

A child with another memory or another engine gets a record of its own, and only for a
memory that this very process has made. A real child asks here whether it goes through.
"""

from tests.unit.core import _whichteam_cases as cases
from tests.unit.core._session_support import IMPORTS
from tests.unit.core._whichteam_support import WorldTestCase, startrecord

import os
import shutil
import subprocess
import sys
import unittest
from unittest import mock

import agentware_lib.core.jobrecord as jobrecord
import agentware_lib.core.paths as paths

POINTER = "AGENTWARE_KNOWLEDGE_DIR"
CHAT = "0a1b2c3d-1111-4222-8333-444455556666"
WRITE = IMPORTS + """
import agentware_lib.core.startrecord as startrecord
import agentware_lib.core.config as config
try:
    record = startrecord.may_use(config.resolve_knowledge_dir(), True)
    print("plain" if record is None else record["KIND"], config.resolve_knowledge_dir())
except startrecord.Refused as refused:
    print(refused.situation)
"""


class JobTestCase(WorldTestCase):

    def setUp(self):
        super().setUp()
        self.build("memories", "work")
        self.ops = os.path.join(self.tmp, "work", "teams", "ops")
        made = mock.patch.object(jobrecord, "_made", set())
        made.start()
        self.addCleanup(made.stop)

    def inside(self, **more):
        env = dict(self.session(cases.ALIVE), **more)
        patch = mock.patch.dict(os.environ, env)
        patch.start()
        self.addCleanup(patch.stop)
        return startrecord.read(env["MEMFOR_START"])

    def lane(self):
        """A second working folder of the repository."""
        lane = os.path.join(self.tmp, "lane")
        shutil.copytree(os.path.join(self.tmp, "work"), lane)
        return lane

    def child(self, env):
        done = subprocess.run([sys.executable, "-c", WRITE], env=env, encoding="utf-8",
                              stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT)
        return done.stdout.strip()


class ForJobTest(JobTestCase):

    def test_outside_a_session_only_the_pointer_is_set(self):
        notes = self.folder("notes")
        self.assertEqual(jobrecord.for_job({"A": "1"}, notes, "/x"),
                         ({"A": "1", POINTER: notes}, None))
        self.assertEqual(jobrecord.for_job({"A": "1"}), ({"A": "1"}, None))
        self.assertFalse(os.path.exists(startrecord.starts()))

    def test_the_same_memory_and_engine_need_no_record(self):
        above = self.inside()
        env, record = jobrecord.for_job({"A": "1"}, self.ops)
        self.assertIsNone(record)
        self.assertEqual(env, dict(startrecord.handover(above), A="1"))
        env, record = jobrecord.for_job({}, self.ops, self.folder("a", "project"))
        self.assertIsNone(record, "a folder without an engine is no other engine")

    def test_a_memory_that_was_made_here(self):
        above = self.inside(CLAUDE_CODE_SESSION_ID=CHAT)
        lane = self.lane()
        jobrecord.made(lane)
        with jobrecord.job(os.environ, lane) as env:
            memory = os.path.join(lane, "teams", "ops")
            self.assertEqual(env[POINTER], memory)
            self.assertNotIn("CLAUDE_CODE_SESSION_ID", env)
            record = startrecord.read(env["MEMFOR_START"])
            self.assertEqual((record["KIND"], record["PARENT"], record["REPO"], record["ME"],
                              record["TEAM_ID"], record["GIT_PATH"]),
                             ("job", above["ID"], lane, "a.miller", "id-work-ops",
                              above["GIT_PATH"]))
            self.assertEqual(self.child(env), "job " + memory)
            self.assertEqual(self.child(dict(env, AGENTWARE_TEAM="ui")), "variable inside")
        self.assertFalse(os.path.exists(record.path), "it goes with its child")
        self.assertTrue(os.path.exists(above.path))

    def test_no_other_memory(self):
        self.inside()
        lane = self.lane()
        ui = os.path.join(self.tmp, "work", "teams", "ui")
        jobrecord.made(self.folder("empty"))
        for memory in (lane, ui, self.folder("empty"), os.path.join(self.tmp, "memories")):
            with self.assertRaises(startrecord.Refused) as got:
                jobrecord.for_job(os.environ, memory)
            self.assertEqual(got.exception.situation, "other memory")
        self.assertEqual(len(startrecord.records()), 1)

    def test_another_engine(self):
        self.inside()
        engine = os.path.join(self.tmp, "engine")
        self.write(os.path.join(engine, "scripts", "agentware"), "")
        env, record = jobrecord.for_job(os.environ, None, engine)
        self.assertEqual((record["ENGINE"], record["MEMORY"]), (engine, self.ops))
        self.assertEqual(self.child(env), "other engine", "this one is not meant by it")
        with mock.patch.object(paths, "REPO_ROOT", engine):
            with mock.patch.dict(os.environ, env):
                self.assertEqual(startrecord.may_use(self.ops, False)["KIND"], "job")
        jobrecord.forget(record)
        jobrecord.forget(None)
        self.assertEqual(len(startrecord.records()), 1)

    def test_an_ended_start_is_left_behind(self):
        self.build("client", default={"harness": "claude"})
        ended = self.session(cases.ENDED, "client", "ui")
        with mock.patch.dict(os.environ, ended):
            env, record = jobrecord.for_job(os.environ, self.folder("notes"))
        self.assertIsNone(record)
        self.assertNotIn("MEMFOR_START", env, "or the pointer would not count")

    def test_a_broken_session_starts_no_job(self):
        above = self.inside()
        os.remove(above.path)
        with self.assertRaises(startrecord.Refused):
            jobrecord.for_job(os.environ, self.ops)


class MadeTest(JobTestCase):

    def test_below_it_too_and_nothing_beside_it(self):
        lane = self.folder("lane")
        jobrecord.made(lane)
        self.assertTrue(jobrecord.is_made(lane))
        self.assertTrue(jobrecord.is_made(os.path.join(lane, "teams", "ops")))
        self.assertFalse(jobrecord.is_made(lane + "-2"))
        self.assertFalse(jobrecord.is_made(self.tmp))


class ForTestsTest(JobTestCase):

    def test_our_own_tests_belong_to_no_session(self):
        with jobrecord.for_tests({"A": "1", POINTER: "/x"}) as env:
            self.assertEqual(env, {"A": "1", POINTER: "/x"}, "outside nothing changes")
        self.inside(CLAUDE_CODE_SESSION_ID=CHAT, CLAUDECODE="1",
                    AGENTWARE_NESTED_UNITTEST="1")
        with jobrecord.for_tests(os.environ) as env:
            home = env["HOME"]
            self.assertNotEqual(home, self.home)
            left = [n for n in env if n.startswith(("AGENTWARE_", "MEMFOR_", "CLAUDE"))]
            self.assertEqual(left, ["AGENTWARE_NESTED_UNITTEST"])
            self.assertEqual(self.child(env), "plain None")
        self.assertFalse(os.path.exists(home))


if __name__ == "__main__":
    unittest.main()
