"""Owning unit file for `agentware_lib.ops.metrics.usagecount` (R-MOD-06).

Which command writes which line, and what must never happen: a word of the person in
the folder, a wrong count, or a command that ends differently because it was counted.
"""

import contextlib
import errno
import json
import os
import re
import stat
import subprocess
import sys
import time
import types
import unittest
from unittest import mock

from tests._fixtures import build_synthetic_kb, run_cli
from tests.unit.ops._usage_support import (
    SCRIPTS, UsageHomeTestCase, config, usageconsent, usageswitch)

import agentware_lib.core.dates as dates  # noqa: E402
import agentware_lib.core.filelock as filelock  # noqa: E402
import agentware_lib.features.curationcmd  # noqa: E402,F401 - takes a function that crash() replaces
import agentware_lib.features.pkgapply as pkgapply  # noqa: E402
import agentware_lib.ops.metrics.usagecount as usagecount  # noqa: E402

CHAT = "CLAUDE_CODE_SESSION_ID"
LIVE_LOG, STAGE = "AGENTWARE_LIVE_LOG", "AGENTWARE_STAGE"
MARK = "zebrafish"
SEARCH = types.SimpleNamespace(command="recall")


class CountTestCase(UsageHomeTestCase):

    def setUp(self):
        super().setUp()
        self.kdir = os.path.join(self.base, "kb")
        os.makedirs(self.kdir)
        build_synthetic_kb(self.kdir)
        for name in (CHAT, LIVE_LOG, STAGE):  # put back by the base class
            os.environ.pop(name, None)
        os.environ["AGENTWARE_KNOWLEDGE_DIR"] = self.kdir
        self.both_on()

    def run_ok(self, *argv, code=0):
        got, out, err = run_cli(list(argv), self.kdir)
        self.assertEqual(got, code, out + err)
        return out, err

    def new_plan(self, name, *more):
        """`plan new`, then a real target: the stub it seeds fails the check."""
        self.run_ok("plan", "new", name, "--title", name, *more)
        path = os.path.join(self.kdir, "work", name, "plan.md")
        text = re.sub(r"(?m)^- TODO: replace with the absolute.*(\n.*targets)?$",
                      "- ~/somewhere", self.read(path))
        return self.write(path, text)

    def day_files(self):
        if not os.path.isdir(self.usage):
            return []
        return sorted(n for n in os.listdir(self.usage) if n.endswith(".jsonl"))

    def lines(self):
        return [json.loads(line) for name in self.day_files()
                for line in self.read(os.path.join(self.usage, name)).splitlines()]

    def memory(self, kdir=None):
        """What a line says about the memory `kdir`, else about the one of this test."""
        return usagecount._fingerprint(kdir or self.kdir,
                                       usageswitch.saved_state()["key"])

    def events(self):
        """The lines without their time and memory; it has to be the one of this test."""
        lines = self.lines()
        for line in lines:
            del line["t"]
            self.assertEqual(line.pop("memory", None), self.memory())
        return lines

    def crash(self, error, *argv):
        """Run a command in which our own code meets `error`."""
        with mock.patch.object(config, "require_knowledge_dir", side_effect=error):
            with self.assertRaises(type(error)) as caught:
                run_cli(list(argv or ("recall", MARK)), self.kdir)
        self.assertIs(caught.exception, error)


class TableTest(CountTestCase):

    def test_the_module_publishes_its_docstring_labels(self):
        for label in ("Owns:", "Does NOT own:", "Layer deps:"):
            self.assertIn(label, usagecount.__doc__)

    def test_a_search_is_one_line_with_time_and_chat(self):
        os.environ[CHAT] = "0f0e1c52-0f43-4f0c-9d55-1f6c1d5a7a11"
        self.run_ok("recall", "geofence")
        os.environ.pop(CHAT)
        self.run_ok("query", "--tag", "geofence")
        first, second = self.lines()
        self.assertRegex(first.pop("t"), r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$")
        self.assertEqual(first, {"e": "search", "memory": self.memory(),
                                 "chat": "0f0e1c52-0f43-4f0c-9d55-1f6c1d5a7a11"})
        self.assertEqual(sorted(second), ["e", "memory", "t"])
        self.assertEqual(self.day_files(), [second["t"][:10] + ".jsonl"])

    def test_a_chat_that_is_no_id_is_left_out(self):
        for value in ("a b", "x" * 65, "C:\\Users\\" + MARK, "\u00e4"):
            os.environ[CHAT] = value
            usagecount.ended(SEARCH, 0)
        self.assertEqual(self.events(), [{"e": "search"}] * 4)

    def test_what_is_no_search_or_failed_writes_nothing(self):
        self.run_ok("recall", "x", "--as-of", "no-day", code=1)
        for command in (["recall", "x"], ["query", "--id", "x"]):
            code, _out, _err = run_cli(command, os.path.join(self.base, "no-memory"))
            self.assertEqual(code, 1, command)
        self.run_ok("index", "validate")
        self.run_ok("prefer", "list")
        with self.assertRaises(SystemExit):
            run_cli(["recall", "--no-such-option"], self.kdir)
        self.assertEqual(self.lines(), [])

    def test_a_plan_made_and_checked_has_one_fingerprint(self):
        os.environ[CHAT] = "chat-1"
        path = self.new_plan("290101-" + MARK)
        spellings = [path, os.path.relpath(path, self.kdir),
                     os.path.join(os.path.dirname(path), "..", os.path.basename(
                         os.path.dirname(path)), "plan.md")]
        if os.name == "nt":
            spellings += [path.replace("\\", "/"), path.upper()]
        before = os.getcwd()
        os.chdir(self.kdir)
        try:
            for spelling in spellings:
                self.run_ok("plan", "lint", "--path", spelling)
        finally:
            os.chdir(before)
        made, *checks = self.events()
        self.assertRegex(made["plan"], r"^[0-9a-f]{16}$")
        self.assertEqual(made, {"e": "plan-new", "plan": made["plan"],
                                "chat": "chat-1"})
        self.assertEqual(checks, [{"e": "plan-check", "plan": made["plan"],
                                   "passed": True}] * len(spellings))

    def test_two_plans_and_two_keys_have_different_fingerprints(self):
        path = self.new_plan("290101-one")
        self.new_plan("290101-two")
        one, two = [line["plan"] for line in self.lines()]
        self.assertNotEqual(one, two)
        usageconsent.switch_off()
        usageconsent.switch_on()
        self.run_ok("plan", "lint", "--path", path)
        self.assertNotIn(self.lines()[0]["plan"], (one, two))

    def test_a_failed_check_is_written_as_failed(self):
        path = self.write(os.path.join(self.kdir, "work", "x", "plan.md"), "# Plan\n")
        self.run_ok("plan", "lint", "--path", path, code=1)
        self.assertEqual([line["passed"] for line in self.lines()], [False])

    def test_what_is_no_new_plan_and_no_check(self):
        self.run_ok("plan", "new", "290101-a", "--title", "A")
        path = os.path.join(self.kdir, "work", "290101-a", "plan.md")
        self.run_ok("plan", "new", "290101-a", "--title", "A", code=1)  # is there
        self.run_ok("plan", "lint", "--readiness", "--path", path, code=1)
        self.run_ok("plan", "lint", "--path", path + ".gone", code=1)
        self.run_ok("plan", "lint", "--path", os.path.dirname(path), code=1)
        self.run_ok("plan", "target-dirs", "--path", path)
        self.run_ok("plan", "new", "290101-b", "--title", "B", "--auto",
                    "--generated-by", "a-test", "--trigger", "a-test")
        self.assertEqual([line["e"] for line in self.lines()], ["plan-new"])

    def test_a_skill_counts_when_it_is_new_and_when_it_is_approved(self):
        propose = ["skill", "propose", "--slug", MARK + "-steps", "--body",
                   "Check the %s twice.\n" % MARK]
        self.run_ok(*(propose + ["--ref", "one", "--dry-run"]))
        self.assertEqual(self.lines(), [])
        self.run_ok(*(propose + ["--ref", "one"]))
        self.run_ok(*(propose + ["--ref", "two", "--dry-run"]))
        self.run_ok(*(propose + ["--ref", "two"]))
        self.run_ok(*(propose + ["--ref", "two"]))
        self.run_ok("skill", "propose", "--slug", "Not A Slug", "--ref", "x", code=1)
        self.run_ok("skill", "promote", MARK + "-steps", code=1)  # nobody reviewed
        self.run_ok("skill", "promote", MARK + "-steps", "--reviewed-by", "tester")
        self.run_ok("skill", "proposals")
        self.assertEqual(self.events(), [{"e": "skill", "what": "proposed"},
                                         {"e": "skill", "what": "approved"}])

    def test_no_word_of_the_person_is_ever_written(self):
        os.environ[CHAT] = "chat-1"
        self.run_ok("recall", MARK)
        self.run_ok("query", "--tag", MARK)
        self.run_ok("plan", "lint", "--path", self.new_plan(MARK, "--author", MARK))
        self.run_ok("skill", "propose", "--slug", MARK, "--ref", MARK, "--body", MARK)
        self.run_ok("skill", "promote", MARK, "--reviewed-by", MARK)
        self.crash(KeyError(MARK))
        self.crash(FileNotFoundError(errno.ENOENT, MARK, os.path.join("C:", MARK)))
        self.crash(type(MARK, (Exception,), {})(MARK))
        self.assertEqual([line["e"] for line in self.lines()],
                         ["search"] * 2 + ["plan-new", "plan-check"] + ["skill"] * 2
                         + ["crash"] * 3)
        for name in os.listdir(self.usage):
            text = self.read(os.path.join(self.usage, name))
            if name == "state.json":  # the only place that knows where a memory lies
                state = json.loads(text)
                self.assertEqual([memory.pop("path") for memory in
                                  state["memories"].values()], [self.kdir])
                text = json.dumps(state)
            text = (name + text).lower().encode()
            for word in (MARK, self.kdir, os.path.basename(self.base)):
                self.assertNotIn(word.lower().encode(), text, name)

    def test_the_trial_after_an_update_is_no_search_of_a_person(self):
        environment = {"AGENTWARE_CONFIG_HOME": self.settings}
        before = usageswitch.saved_state()
        cli = pkgapply.paths.cli_argv(os.path.join(SCRIPTS, "agentware"))
        with mock.patch.dict(os.environ, environment):
            rc, detail = pkgapply._pkg_run_bounded(
                cli + ["recall", "smoke canary liveness probe", "--format", "json"],
                os.path.dirname(SCRIPTS), self.kdir, 120)
            self.assertEqual(rc, 0, detail)
            self.assertEqual(self.day_files(), [])
            self.assertEqual(usageswitch.saved_state(), before,
                             "and it is no no of a person: the day of the update counts")
            subprocess.run(cli + ["recall", "geofence"], check=True,
                           stdout=subprocess.DEVNULL,
                           env=dict(os.environ, AGENTWARE_KNOWLEDGE_DIR=self.kdir))
            self.assertEqual(self.events(), [{"e": "search"}],
                             "the same command of a person counts, so this means something")
            os.environ[usageswitch.CHOICE_KEY] = "no"
            self.assertEqual(pkgapply._pkg_run_bounded(
                cli + ["index", "validate"], os.path.dirname(SCRIPTS), self.kdir, 120)[0], 0)
        self.assertEqual(len(self.lines()), 1)
        self.assertNotEqual(usageswitch.saved_state()["memories"][self.memory()]["off"], [],
                            "a trial never hides the no of a person")


class LoopStartTest(CountTestCase):
    """`plan claim` counts only when the loop itself claims the plan."""

    PLAN = "290101-" + MARK
    READY = ("# Plan\n\n## Target packages\n\n- ~/somewhere\n\n## Tasks\n\n"
             "- \u2b1c **1** Build it.\n  *Verify:* `true` exits 0.\n\n"
             "## Acceptance criteria\n\n- [ ] it is built\n")

    def setUp(self):
        super().setUp()
        self.fingerprint = self.ready_plan(self.PLAN)

    def ready_plan(self, name):
        """A plan that a loop may start; its fingerprint."""
        self.write(self.new_plan(name), self.READY)
        return self.lines()[-1]["plan"]

    def claim(self, live_log=None, stage=None, plan=PLAN, code=0):
        """The events of one claim, made with what the loop has set at that moment."""
        before = len(self.events())
        found = {LIVE_LOG: live_log, STAGE: stage}
        with mock.patch.dict(os.environ, {k: v for k, v in found.items() if v}):
            self.run_ok("plan", "claim", plan, "--actor", "loop", code=code)
        return self.events()[before:]

    def live_log(self, plan=PLAN):
        return "%s/work/%s/.loop/live-stream.log" % (self.kdir, plan)

    def test_the_loop_claims_its_plan(self):
        start = {"e": "loop-start", "plan": self.fingerprint}
        self.assertEqual(self.claim(self.live_log()), [start])
        self.assertEqual(self.claim(self.live_log().replace("/", "\\")), [start],
                         "the way Python on Windows sees the path")
        self.assertEqual(self.claim("/c/other/" + self.live_log().partition("/work/")[2]),
                         [start], "Git Bash writes the beginning differently")

    def test_a_plan_of_the_auto_folder(self):
        name = "auto/" + MARK
        fingerprint = self.ready_plan(name)
        self.assertEqual(self.claim(self.live_log(name), plan=name),
                         [{"e": "loop-start", "plan": fingerprint}])

    def test_a_claim_typed_by_hand(self):
        self.assertEqual(self.claim(), [])

    def test_the_live_log_of_another_plan(self):
        for other in ("290101-other", "x" + self.PLAN, self.PLAN + "x"):
            self.assertEqual(self.claim(self.live_log(other)), [], other)
        self.assertEqual(self.claim(self.live_log() + ".old"), [])

    def test_a_claim_inside_a_step(self):
        for stage in ("loop-pre", "loop-main", "loop-post"):
            self.assertEqual(self.claim(self.live_log(), stage), [], stage)

    def test_a_claim_that_is_refused(self):
        path = self.new_plan("290101-not-ready")
        self.assertIn("TODO", self.read(path))
        self.assertEqual(self.claim(self.live_log("290101-not-ready"), code=1,
                                    plan="290101-not-ready"), [])
        self.run_ok("plan", "set-state", self.PLAN, "cancelled", "--actor", "operator",
                    "--reason", "x")
        self.assertEqual(self.claim(self.live_log(), code=1), [])


class CrashTest(CountTestCase):

    def test_a_crash_gives_place_and_class(self):
        self.crash(KeyError("x"))
        self.crash(json.JSONDecodeError("x", "y", 0), "plan", "new", "a", "--title", "A")
        self.assertEqual(self.events(), [
            {"e": "crash", "place": "retrieval.recallcmd:cmd_recall",
             "error": "KeyError"},
            {"e": "crash", "place": "ops.planauthor.plannew:cmd_plan_new",
             "error": "JSONDecodeError"}])

    def test_a_class_of_somebody_else_is_other(self):
        ours = type("OurError", (Exception,), {"__module__": "agentware_lib.core.x"})
        theirs = type("TheirError", (Exception,), {"__module__": "agentware_library"})
        for kind in (ours, theirs):
            self.crash(kind("x"))
        self.assertEqual([line["error"] for line in self.lines()],
                         ["OurError", "other"])

    def test_the_classes_of_python_are_known_before_3_10_too(self):
        kinds = (KeyError, json.JSONDecodeError, subprocess.CalledProcessError,
                 re.error, UnicodeDecodeError)
        with mock.patch.object(sys, "stdlib_module_names", None, create=True):
            names = [usagecount._class_name(kind) for kind in kinds]
            self.assertEqual(usagecount._class_name(unittest.SkipTest), "other",
                             "a module that is not in the short list")
        self.assertEqual(names, [kind.__name__ for kind in kinds])

    def test_what_is_no_crash(self):
        no_lock = type("NoLock", (Exception,), {})
        with mock.patch.object(filelock, "NoLock", no_lock, create=True):
            for error in (SystemExit(3), KeyboardInterrupt(), BrokenPipeError(),
                          OSError(errno.EINVAL, "Invalid argument"), no_lock()):
                self.crash(error)
        self.assertEqual(self.lines(), [])
        self.crash(OSError(errno.EINVAL, "Invalid argument", "a?.md"))
        self.crash(OSError(errno.ENOSPC, "No space left on device"))
        self.assertEqual([line["error"] for line in self.lines()], ["OSError"] * 2)

    def test_traceback_and_exit_code_of_a_crash_stay(self):
        program = (
            "import sys\n"
            "sys.path.insert(0, sys.argv[1])\n"
            "import agentware_lib.cli as cli\n"
            "import agentware_lib.core.config as config\n"
            "def broken():\n"
            "    raise KeyError('the reason')\n"
            "config.require_knowledge_dir = broken\n"
            "sys.exit(cli.main(['recall', 'x']))\n")
        seen = []
        for gate in ("0", "1"):
            done = subprocess.run(
                [sys.executable, "-c", program, SCRIPTS], stdout=subprocess.PIPE,
                stderr=subprocess.PIPE, text=True, cwd=self.base,
                env=dict(os.environ, AGENTWARE_CONFIG_HOME=self.settings,
                         **{usageswitch.GATE_KEY: gate}))
            seen.append((done.returncode, done.stdout, done.stderr))
            self.assertEqual(len(self.lines()), int(gate))
        self.assertEqual(seen[0], seen[1])
        self.assertEqual(seen[1][0], 1)
        self.assertIn("KeyError: 'the reason'", seen[1][2])
        self.assertNotIn("usagecount", seen[1][2])


class NeverInTheWayTest(CountTestCase):

    def test_as_shipped_and_without_a_yes_nothing_is_written(self):
        self.assertEqual(usageconsent.switch_off(), "")
        for text in ("", usageswitch.CHOICE_KEY + "=yes\n",
                     usageswitch.GATE_KEY + "=1\n",
                     "%s=1\n%s=yes\n" % (usageswitch.GATE_KEY, usageswitch.CHOICE_KEY),
                     "%s=1\n%s=no\n" % (usageswitch.GATE_KEY, usageswitch.CHOICE_KEY)):
            self.write(self.home_config, text)
            self.run_ok("recall", "geofence")
            self.crash(KeyError("x"))
            self.assertFalse(os.path.exists(self.usage), text)

    def test_with_the_main_switch_off_it_looks_at_nothing_else(self):
        self.write(self.home_config, usageswitch.CHOICE_KEY + "=yes\n")
        with mock.patch.object(usagecount, "_event", side_effect=AssertionError), \
                mock.patch.object(usageswitch, "choice", side_effect=AssertionError):
            usagecount.ended(SEARCH, 0)

    def same_as_uncounted(self):
        """The answer of a search equals the one with the main switch off."""
        counted = run_cli(["recall", "geofence"], self.kdir)
        with mock.patch.dict(os.environ, {usageswitch.GATE_KEY: "0"}):
            self.assertEqual(run_cli(["recall", "geofence"], self.kdir), counted)
        self.assertEqual(counted[0], 0)

    def test_a_folder_that_cannot_be_written(self):
        usageconsent.switch_off()
        self.write(self.home_config, "%s=1\n%s=yes\n" % (
            usageswitch.GATE_KEY, usageswitch.CHOICE_KEY))
        self.write(self.usage, "a file where the folder should be")
        self.same_as_uncounted()
        self.assertEqual(self.read(self.usage), "a file where the folder should be")

    def test_a_disk_that_is_full(self):
        self.state()
        with mock.patch.object(usagecount.os, "write",
                               side_effect=OSError(errno.ENOSPC, "full")):
            self.same_as_uncounted()

    def test_a_damaged_state_counts_nothing_and_no_event_makes_a_new_one(self):
        self.write(os.path.join(self.usage, "state.json"), "{")
        self.same_as_uncounted()
        self.assertEqual(self.day_files(), [])
        self.assertIsNone(usageswitch.saved_state())

    def test_a_held_lock_drops_the_line_after_a_short_wait(self):
        self.state()
        self.assertEqual(usageswitch.LOCK_SECONDS, 0.2)
        with usageswitch.held() as ours:
            self.assertTrue(ours)
            begin = time.monotonic()
            usagecount.ended(SEARCH, 0)
            waited = time.monotonic() - begin
            self.same_as_uncounted()
        self.assertGreaterEqual(waited, 0.2)
        self.assertLess(waited, 5)
        self.assertEqual(self.lines(), [])

    def test_strange_arguments_raise_nothing_and_print_nothing(self):
        for args in (None, types.SimpleNamespace(), types.SimpleNamespace(command=[]),
                     types.SimpleNamespace(command="plan", plan_command="new"),
                     types.SimpleNamespace(command="plan", plan_command="lint",
                                           path=None)):
            usagecount.ended(args, 0)
        self.assertEqual(self.lines(), [])

    def test_an_error_inside_the_counter_stays_there(self):
        for error in (RuntimeError("x"), RecursionError(), MemoryError()):
            with mock.patch.object(usagecount, "_event", side_effect=error):
                self.same_as_uncounted()

    def test_switched_off_while_it_waited(self):
        self.state()
        really = usageswitch.held

        def held():
            self.write(self.home_config, usageswitch.GATE_KEY + "=1\n")
            return really()

        with mock.patch.object(usageswitch, "held", held):
            usagecount.ended(SEARCH, 0)
        self.assertEqual(self.lines(), [])


class FileTest(CountTestCase):

    def at(self, moment):
        return mock.patch.object(dates, "utc_now_iso", return_value=moment)

    def test_a_line_lies_in_the_file_of_its_day_in_utc(self):
        for moment in ("2026-12-29T23:59:59Z", "2026-12-30T00:00:00Z"):
            with self.at(moment):
                usagecount.ended(SEARCH, 0)
        self.assertEqual(self.day_files(), ["2026-12-29.jsonl", "2026-12-30.jsonl"])
        with open(os.path.join(self.usage, "2026-12-30.jsonl"), "rb") as f:
            self.assertEqual(f.read(), (
                '{"t": "2026-12-30T00:00:00Z", "e": "search", "memory": "%s"}\n'
                % self.memory()).encode())

    def test_the_file_is_for_this_person_only(self):
        asked = {}
        really = os.open

        def watch(path, flags, mode=0o777, **kwargs):
            asked[os.path.basename(path)] = mode
            return really(path, flags, mode, **kwargs)

        with mock.patch.object(os, "open", watch), self.at("2026-12-29T10:00:00Z"):
            usagecount.ended(SEARCH, 0)
        self.assertEqual(asked["2026-12-29.jsonl"], 0o600)
        if os.name != "nt":
            path = os.path.join(self.usage, "2026-12-29.jsonl")
            self.assertEqual(os.stat(path).st_mode & 0o777, 0o600)

    def test_files_older_than_35_days_go_at_the_first_line_of_a_day(self):
        self.state()
        names = ["2026-11-23.jsonl", "2026-11-24.jsonl", "2026-12-28.jsonl"]
        for name in names + ["notes.txt"]:
            self.write(os.path.join(self.usage, name), "{}\n")
        with self.at("2026-12-29T10:00:00Z"):
            usagecount.ended(SEARCH, 0)
            self.assertEqual(self.day_files(), names[1:] + ["2026-12-29.jsonl"])
            self.write(os.path.join(self.usage, names[0]), "{}\n")
            usagecount.ended(SEARCH, 0)
        self.assertIn(names[0], self.day_files(), "only the first line of a day looks")
        self.assertTrue(os.path.exists(os.path.join(self.usage, "notes.txt")))

    def test_one_command_while_the_clock_is_ahead_deletes_nothing(self):
        self.state()
        names = ["2026-12-28.jsonl", "2026-12-29.jsonl"]
        for name in names:
            self.write(os.path.join(self.usage, name), "{}\n")
        with self.at("2027-02-08T10:00:00Z"):
            usagecount.ended(SEARCH, 0)
        self.assertEqual(self.day_files(), names + ["2027-02-08.jsonl"])
        with self.at("2027-02-09T10:00:00Z"):  # it was right after all
            usagecount.ended(SEARCH, 0)
        self.assertEqual(self.day_files(), ["2027-02-08.jsonl", "2027-02-09.jsonl"])

    def test_an_old_file_that_cannot_be_deleted_costs_no_line(self):
        self.state()
        for name in ("2026-01-01.jsonl", "2026-12-28.jsonl"):
            self.write(os.path.join(self.usage, name), "{}\n")
        with mock.patch.object(usagecount.os, "remove", side_effect=PermissionError) as gone, \
                self.at("2026-12-29T10:00:00Z"):
            usagecount.ended(SEARCH, 0)
        self.assertEqual(gone.call_count, 1)
        self.assertIn("2026-12-29.jsonl", self.day_files())

    def test_a_file_stops_at_one_megabyte(self):
        self.state()
        self.assertEqual(usagecount.DAY_BYTES, 1024 * 1024)
        path = os.path.join(self.usage, "2026-12-29.jsonl")
        for size, grows in ((usagecount.DAY_BYTES - 1, True),
                            (usagecount.DAY_BYTES, False)):
            self.write(path, "x" * (size - 1) + "\n")
            with self.at("2026-12-29T10:00:00Z"):
                self.same_size_or_more(path, size, grows)

    def same_size_or_more(self, path, size, grows):
        usagecount.ended(SEARCH, 0)
        self.assertEqual(os.path.getsize(path) > size, grows)

    def test_it_never_writes_through_a_link(self):
        self.state()
        theirs = self.write(os.path.join(self.base, "outside.txt"), "theirs\n")
        path = os.path.join(self.usage, "2026-12-29.jsonl")
        really = os.lstat
        link = types.SimpleNamespace(st_mode=stat.S_IFLNK | 0o777, st_size=0)
        try:
            os.symlink(theirs, path)
            seen = contextlib.nullcontext()
        except OSError:  # Windows without the right to make links: a stand-in
            theirs = self.write(path, "theirs\n")
            seen = mock.patch.object(usagecount.os, "lstat", lambda name: (
                link if name == path else really(name)))
        with seen, self.at("2026-12-29T10:00:00Z"):
            usagecount.ended(SEARCH, 0)
        self.assertEqual(self.read(theirs), "theirs\n")

    def test_a_folder_with_the_name_of_a_day_is_left_alone(self):
        self.state()
        path = os.path.join(self.usage, "2026-12-29.jsonl")
        os.makedirs(path)
        with self.at("2026-12-29T10:00:00Z"):
            usagecount.ended(SEARCH, 0)
        self.assertEqual(os.listdir(path), [])

    def test_six_processes_lose_no_line(self):
        program = (
            "import sys, types\n"
            "sys.path.insert(0, sys.argv[1])\n"
            "import agentware_lib.ops.metrics.usageswitch as switch\n"
            "import agentware_lib.ops.metrics.usagecount as count\n"
            "switch.LOCK_SECONDS = 30\n"
            "for n in range(100):\n"
            "    count.ended(types.SimpleNamespace(command='recall'), 0)\n")
        running = [subprocess.Popen(
            [sys.executable, "-c", program, SCRIPTS], cwd=self.base,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
            env=dict(os.environ, AGENTWARE_CONFIG_HOME=self.settings,
                     **{CHAT: "chat-%d" % number})) for number in range(6)]
        for process in running:
            self.assertEqual(process.communicate(timeout=300), ("", ""))
        chats = [line["chat"] for line in self.lines()]
        self.assertEqual({chat: chats.count(chat) for chat in chats},
                         {"chat-%d" % number: 100 for number in range(6)})


if __name__ == "__main__":
    unittest.main()
