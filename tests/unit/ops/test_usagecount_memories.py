"""Unit file for the memory of a line in `agentware_lib.ops.metrics.usagecount`.

One PC can have several memories and has one folder with lines. Each line says which one
it belongs to, by a fingerprint, and only `state.json` knows the path. What must never
happen: a line that is lost because nobody could say which memory it was.
"""

import json
import os
import subprocess
import sys
import time
import unittest
from unittest import mock

from tests._fixtures import build_synthetic_kb, run_cli
from tests.unit.ops._usage_support import (
    SCRIPTS, config, link_folder, usageconsent, usageswitch)
from tests.unit.ops import test_usagecount
from tests.unit.ops.test_usagecount import LIVE_LOG, SEARCH, STAGE, CountTestCase

import agentware_lib.ops.metrics.usagecount as usagecount  # noqa: E402

WHERE = ("AGENTWARE_KNOWLEDGE_DIR", "AGENTWARE_ORG_ROOT", "AGENTWARE_TEAM")


class MemoryTestCase(CountTestCase):

    def setUp(self):
        super().setUp()
        self.other = os.path.join(self.base, "other")
        os.makedirs(self.other)
        build_synthetic_kb(self.other)

    def no_memory(self):
        for name in WHERE:  # put back by the base class
            os.environ.pop(name, None)

    def of(self, kdir):
        """The events of the lines that name the memory `kdir`; None: that name none."""
        name = self.memory(kdir) if kdir else None
        return [line["e"] for line in self.lines() if line.get("memory") == name]

    def paths(self):
        return {name: memory["path"] for name, memory
                in usageswitch.saved_state()["memories"].items()}


class EachLineTest(MemoryTestCase):

    def test_every_kind_of_line_names_the_memory_of_its_command(self):
        def everything(kdir):
            self.kdir = kdir
            self.run_ok("recall", "geofence")
            path = self.new_plan("290101-a")
            self.run_ok("plan", "lint", "--path", path)
            self.write(path, test_usagecount.LoopStartTest.READY)
            with mock.patch.dict(os.environ, {
                    LIVE_LOG: kdir + "/work/290101-a/.loop/live-stream.log"}):
                self.run_ok("plan", "claim", "290101-a", "--actor", "loop")
            self.run_ok("skill", "propose", "--slug", "two-steps", "--ref", "r",
                        "--body", "Twice.\n")
            with mock.patch.dict(os.environ, {STAGE: "loop-main"}):
                self.run_ok("learn", "--topic", "quokka", "--summary", "x", "--tags", "x",
                            "--content", "Quokkas sleep under bridges.")
            self.crash(KeyError("x"))

        one, two = self.kdir, self.other
        everything(one)
        everything(two)
        kinds = ["search", "plan-new", "plan-check", "loop-start", "skill",
                 "loop-note", "crash"]
        self.assertEqual((self.of(one), self.of(two), self.of(None)), (kinds, kinds, []))
        self.assertEqual(self.paths(), {self.memory(one): one, self.memory(two): two})
        memories = usageswitch.saved_state()["memories"].values()
        self.assertEqual(len({memory["id"] for memory in memories}), 2)
        for memory in memories:
            self.assertRegex(memory["first"], r"^20\d\d-\d\d-\d\d$")

    def test_a_memory_over_a_link_or_in_capital_letters_is_one(self):
        link = os.path.join(self.base, "a-link")
        link_folder(self.kdir, link)
        spellings = [self.kdir, link, self.kdir + os.sep,
                     os.path.join(self.other, "..", "kb")]
        if os.name == "nt":
            spellings += [self.kdir.upper(), self.kdir.replace("\\", "/")]
        with mock.patch.object(usageswitch, "_write_state",
                               wraps=usageswitch._write_state) as written:
            for spelling in spellings:
                self.assertEqual(run_cli(["recall", "geofence"], spelling)[0], 0)
        self.assertEqual(self.events(), [{"e": "search"}] * len(spellings))
        self.assertEqual(self.paths(), {self.memory(): self.kdir})
        self.assertEqual(written.call_count, 1, "the new memory")

    def test_a_memory_seen_first_over_a_link_is_saved_where_it_really_lies(self):
        """The link may lead somewhere else tomorrow, and the fingerprint would not fit."""
        link = os.path.join(self.base, "a-link")
        link_folder(self.kdir, link)
        self.assertEqual(run_cli(["recall", "geofence"], link)[0], 0)
        self.assertEqual(self.paths(), {self.memory(): self.kdir})

    def test_a_state_of_the_version_before_is_no_proof_and_a_new_yes_begins_anew(self):
        path = os.path.join(self.usage, "state.json")
        self.write(path, json.dumps({"since": "2026-12-01T08:00:00Z", "key": "ab" * 32,
                                     "folder": usageswitch.place(),
                                     "id": "8fa26415-0fe4-4860-89e3-87a62d6c2603"}))
        self.write(os.path.join(self.usage, "2026-12-01.jsonl"),
                   '{"t": "2026-12-01T09:00:00Z", "e": "search"}\n')
        self.run_ok("recall", "geofence")
        self.assertEqual(len(self.lines()), 1, "it knows no memories, so nothing is counted")
        self.assertTrue(usageconsent.to_ask())
        self.assertEqual(usageconsent.switch_on(), "")
        self.run_ok("recall", "geofence")
        self.assertEqual(self.events(), [{"e": "search"}])
        self.assertNotEqual(usageswitch.saved_state()["key"], "ab" * 32)


class NoLineIsLostTest(MemoryTestCase):

    def test_a_crash_where_no_memory_is_set_up(self):
        self.no_memory()
        self.assertIsNone(config.resolve_knowledge_dir())
        usagecount.ended(SEARCH, None, KeyError("x"))
        line, = self.lines()
        self.assertEqual(sorted(line), ["e", "error", "place", "t"])
        self.assertEqual(self.paths(), {})

    def test_a_crash_because_of_a_config_env_that_cannot_be_read(self):
        """The real command: it ends with an error for the same reason for which nobody can
        say which memory it was."""
        self.no_memory()
        with open(self.home_config, "ab") as f:
            f.write(b"AGENTWARE_KNOWLEDGE_DIR=/home/\xff/kb\n")
        done = subprocess.run(
            [sys.executable, os.path.join(SCRIPTS, "agentware"), "recall", "x"],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=self.base,
            env=dict(os.environ, AGENTWARE_CONFIG_HOME=self.settings))
        self.assertEqual(done.returncode, 1, done.stderr)
        self.assertIn(b"UnicodeDecodeError", done.stderr)
        line, = self.lines()
        self.assertEqual((line["e"], line["error"]), ("crash", "UnicodeDecodeError"))
        self.assertNotIn("memory", line)

    def test_a_path_that_no_system_takes(self):
        with mock.patch.object(config, "resolve_knowledge_dir", return_value="a\0b"), \
                mock.patch.object(os.path, "realpath", side_effect=ValueError("null")):
            usagecount.ended(SEARCH, None, ValueError("x"))
        self.assertEqual(self.of(None), ["crash"])

    def test_a_state_that_cannot_be_written_now_costs_no_line(self):
        self.state()
        with mock.patch.object(usageswitch, "_write_state", side_effect=PermissionError):
            usagecount.ended(SEARCH, 0)
        self.assertEqual(self.events(), [{"e": "search"}])
        self.assertEqual(self.paths(), {})
        usagecount.ended(SEARCH, 0)
        self.assertEqual(self.events(), [{"e": "search"}] * 2)
        self.assertEqual(self.paths(), {self.memory(): self.kdir}, "the next one adds it")

    def test_two_new_memories_at_the_same_moment(self):
        program = (
            "import os, sys, time, types\n"
            "sys.path.insert(0, sys.argv[1])\n"
            "import agentware_lib.ops.metrics.usageswitch as switch\n"
            "import agentware_lib.ops.metrics.usagecount as count\n"
            "switch.LOCK_SECONDS = 30\n"
            "open(sys.argv[2] + '.' + sys.argv[3], 'w').close()\n"
            "while not os.path.exists(sys.argv[2]): time.sleep(0.001)\n"
            "count.ended(types.SimpleNamespace(command='recall'), 0)\n")
        start, memories = os.path.join(self.base, "start"), [self.kdir, self.other]
        running = [subprocess.Popen(
            [sys.executable, "-c", program, SCRIPTS, start, str(n)], cwd=self.base,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
            env=dict(os.environ, AGENTWARE_CONFIG_HOME=self.settings,
                     AGENTWARE_KNOWLEDGE_DIR=kdir)) for n, kdir in enumerate(memories)]
        until = time.monotonic() + 60
        while not all(os.path.exists("%s.%d" % (start, n)) for n in range(2)):
            self.assertLess(time.monotonic(), until, "the processes did not start")
            time.sleep(0.01)
        self.write(start, "")
        for process in running:
            self.assertEqual(process.communicate(timeout=60), ("", ""))
        self.assertEqual(self.paths(), {self.memory(kdir): kdir for kdir in memories})
        self.assertEqual([self.of(kdir) for kdir in memories], [["search"]] * 2)


class ThePathStaysTest(MemoryTestCase):

    def everywhere(self):
        """The text of every file of the folder, by its name."""
        return {name: self.read(os.path.join(self.usage, name))
                for name in os.listdir(self.usage)}

    def test_only_the_state_has_the_path_and_a_no_deletes_it(self):
        self.run_ok("recall", "geofence")
        self.crash(KeyError(self.kdir))
        home = os.path.basename(self.base)
        self.assertEqual([name for name, text in self.everywhere().items()
                          if home in text], ["state.json"])
        self.write(os.path.join(self.usage, ".tmp-0a1b2c3d"), home)
        self.write(os.path.join(self.usage, "notes.txt"), "mine\n")
        self.assertEqual(usageconsent.switch_off(), "")
        self.assertEqual(self.everywhere(), {"notes.txt": "mine\n"})


if __name__ == "__main__":
    unittest.main()
