"""Unit file for the actions, notes and skills in `agentware_lib.ops.metrics.usageday`.

A whole day worked out by hand, from chats as the stop hook copies them. The numbers one by
one: test_usagefailures.py and test_usagenotes.py.
"""

import json
import os
import unittest
from unittest import mock

from tests._fixtures import run_cli
from tests.unit.ops.test_usagechats import answer, reviews, user
from tests.unit.ops.test_usageday import DAY, KEY, DayTestCase, moment
from tests.unit.ops.test_usageday_loops import LoopDayTestCase
from tests.unit.ops.test_usagefailures import FOUND, call, result, stop
from tests.unit.ops.test_usagenotes import printed

import agentware_lib.core.paths as paths  # noqa: E402
import agentware_lib.ops.metrics.usagechats as usagechats  # noqa: E402
import agentware_lib.ops.metrics.usagenotes as usagenotes  # noqa: E402
import agentware_lib.ops.metrics.usageswitch as usageswitch  # noqa: E402

BEFORE, NEXT = "2026-12-28", "2026-12-30"
#: Stands in every command, error, path, note, server, own skill and chat id.
SECRET = "zebrafish"
OLD, NEW = "learnings/old-%s.md" % SECRET, "learnings/new-%s.md" % SECRET
KB = "/home/%s/kb/" % SECRET
NOTHING_FOUND = printed().replace("query='x'", "query='%s'" % SECRET)
BROKEN = "Exit code 2\nerror: %s is broken" % SECRET


class ActionDayTestCase(DayTestCase):
    """The memory of DayTestCase with an old note, one of the day, and chats."""

    def setUp(self):
        super().setUp()
        self.note(OLD[len("learnings/"):-len(".md")], created="2026-12-20")
        self.note(NEW[len("learnings/"):-len(".md")])

    def chat(self, name, *lines, helper=None):
        """A log as the hook copies it: written right after its last line."""
        file = os.path.join("subagents", helper + ".jsonl") if helper else "main.jsonl"
        path = self.write(os.path.join(
            self.kdir, "logs", "sessions", "%s-%s" % (name, SECRET), file),
            "".join(text + "\n" for text in lines))
        written = max(moment(json.loads(text)["timestamp"][:19]) for text in lines)
        os.utime(path, (written.timestamp(),) * 2)

    def a_day(self):
        self.lines(
            ("00:06:00", "search", {"chat": "one"}),
            ("09:01:00", "search", {"chat": "two"}),
            ("11:03:00", "search", {"chat": "three"}),
            ("12:00:00", "skill", {"what": "proposed"}),
            ("12:01:00", "crash", {"place": "other", "error": "KeyError"}))
        make = {"command": "make " + SECRET}
        # Began the evening before and goes on after the day.
        self.chat(
            "one", user("Hello " + SECRET, BEFORE + "T23:50:00"),
            call("a", BEFORE + "T23:55:00", **make),
            result("a", BEFORE + "T23:55:01", BROKEN, True),
            call("b", "00:05:00", **make), result("b", "00:05:01", BROKEN, True),
            call("c", "00:06:00", command="scripts/agentware recall " + SECRET),
            result("c", "00:06:01", "%s\n  %s%s\n  %s%s" % (FOUND, KB, OLD, KB, NEW)),
            call("d", "00:07:00", command="cat %s%s" % (KB, OLD)),
            result("d", "00:07:01", SECRET),
            call("e", "00:08:00", command="cat %s%s" % (KB, NEW)),
            result("e", "00:08:01", SECRET),
            call("f", "00:09:00", "Skill", skill="onboarding"), result("f", "00:09:01"),
            call("g", "00:10:00", "Skill", skill=SECRET), result("g", "00:10:01"),
            call("h", "00:11:00", "Edit", file_path="/%s/x" % SECRET),
            result("h", "00:11:01", "The user doesn't want to take this action", True),
            stop("00:20:00", "rate_limit"),
            call("i", NEXT + "T00:30:00", **make),
            result("i", NEXT + "T00:30:01", BROKEN, True))
        # With a helper.
        self.chat(
            "two", user("Hello", "09:00:00"),
            call("a", "09:01:00", command="scripts/agentware recall " + SECRET),
            result("a", "09:01:01", NOTHING_FOUND),
            call("b", "09:02:00", "mcp__%s__send" % SECRET, to=SECRET),
            result("b", "09:02:01", "InputValidationError: " + SECRET, True),
            call("c", "09:03:00", "WebSearch", query=SECRET), result("c", "09:03:01"))
        self.chat(
            "two", user("Look at " + SECRET, "09:04:00"),
            call("d", "09:05:00", "Read", file_path=KB + OLD), result("d", "09:05:01"),
            call("e", "09:06:00", "Read", file_path="/%s/y" % SECRET),
            result("e", "09:06:01", "File does not exist.", True), helper="agent-1")
        # A review: what it did counts, but not as use of the memory.
        self.chat(
            "three", user(reviews()[0], "11:00:00"),
            call("a", "11:01:00", **make), result("a", "11:01:01", BROKEN, True),
            call("b", "11:02:00", command="cat %s%s" % (KB, OLD)), result("b", "11:02:01"),
            call("c", "11:03:00", command="scripts/agentware recall x"),
            result("c", "11:03:01", NOTHING_FOUND),
            call("d", "11:04:00", "Skill", skill="onboarding"), result("d", "11:04:01"))
        # It never got further than the login.
        self.chat("four", user("Hello", "12:00:00"),
                  stop("12:00:01", "authentication_failed"))

    WORKED_OUT = {
        "day": DAY, "complete": True,
        "memory": {"searches": 3, "chatsWithSearch": 3, "notesSaved": {"learning": 1},
                   "chats": 2, "chatsWithOpenedNote": 1,
                   "notesReused": 2,  # OLD in "one" and in the helper of "two"
                   "emptySearches": 2},
        "skills": {"new": {"proposed": 1}, "used": {"onboarding": 1, "own": 1}},
        "failures": {
            "total": 16,  # 7 of "one", 3 and 2 of "two", 4 of "three"
            "refused": 1, "repeated": 1,
            "actions": {"command": {"exit-code": 2}, "mcp": {"bad-input": 1},
                        "read": {"missing-file": 1}},
            "after": {"note": 1, "web": 1, "none": 1, "other": 1},
            "stoppedBy": {"limit": 1, "login": 1},
            "crashes": [{"place": "other", "error": "KeyError", "count": 1}]}}


class WholeDayTest(ActionDayTestCase):

    def test_a_day_worked_out_by_hand(self):
        self.a_day()
        self.assertEqual(self.day(), self.WORKED_OUT)

    def test_a_finished_day_stays_the_same(self):
        """Ten days later, when every chat went on and another one began."""
        self.a_day()
        self.clock("2027-01-08T12:00:00Z")
        root = os.path.join(self.kdir, "logs", "sessions")
        late = "2027-01-07T10:00:0"
        more = [call("y", late + "0", command="cat %s%s" % (KB, OLD)),
                result("y", late + "1"),
                call("z", late + "2", command="make " + SECRET),
                result("z", late + "3", BROKEN, True), stop(late + "4", "overloaded")]
        for name in ("one", "two", "three", "four"):
            old = self.read(os.path.join(root, "%s-%s" % (name, SECRET), "main.jsonl"))
            self.chat(name, *old.splitlines(), *more)
        self.chat("five", user("Hello", late + "0"), *more)
        self.assertEqual(self.day(), self.WORKED_OUT)
        self.assertEqual(self.day("2027-01-07")["failures"]["total"], 10)

    def test_what_did_not_happen_is_left_out(self):
        self.chat("one", user("Hello"), call("a", "10:00:00", command="ls"),
                  result("a", "10:00:01"))
        self.assertEqual(self.day(), {
            "day": DAY, "complete": True,
            "memory": {"notesSaved": {"learning": 1}, "chats": 1},
            "failures": {"total": 1}})

    def test_nothing_from_before_the_switching_on(self):
        self.a_day()
        self.since("2026-12-29T09:02:30Z")
        report = self.day()
        self.assertEqual(report["failures"], {
            "total": 7, "actions": {"command": {"exit-code": 1}, "read": {"missing-file": 1}},
            "after": {"other": 1, "none": 1}, "stoppedBy": {"login": 1},
            "crashes": self.WORKED_OUT["failures"]["crashes"]})
        self.assertEqual(report["memory"], {
            "searches": 1, "chatsWithSearch": 1, "chats": 1, "notesReused": 1,
            "emptySearches": 1})
        self.assertEqual(report["skills"], {"new": {"proposed": 1}})

    def test_today_only_what_was_until_now(self):
        self.a_day()
        self.clock("2026-12-29T09:02:30Z")
        report = self.day()
        self.assertEqual(report["failures"]["total"], 9)
        self.assertEqual(report["failures"]["after"], {"note": 1, "none": 1})


class BesideALoopTest(ActionDayTestCase, LoopDayTestCase):
    """The day of ActionDayTestCase, with the loops of LoopDayTestCase."""

    def test_logs_that_are_read_twice_count_once(self):
        """A loop from days before is still open, so its older logs are read as well."""
        self.a_day()
        self.start("2026-12-26T12:00:00Z")
        for day in ("2026-12-27", BEFORE, DAY):
            self.step(day + "T11:00:00")
        with mock.patch.object(usagechats, "chats", wraps=usagechats.chats) as read:
            report = self.day()
        self.assertEqual(read.call_count, 2)
        for part in ("failures", "memory", "skills"):
            self.assertEqual(report[part], self.WORKED_OUT[part])


class WhichNotesTest(ActionDayTestCase):

    def reused(self, begun, created):
        """Does a note count as an older one in a chat that began at `begun`?"""
        self.entries = []
        self.note("x", created=created)
        self.chat("one", user("Hello", begun),
                  call("a", begun, command="cat learnings/x.md"), result("a", begun))
        return self.day()["memory"].get("notesReused", 0)

    def test_the_day_of_a_chat_is_that_of_the_clock_of_the_pc(self):
        for hours, begun, created, reused in (
                (0, "02:00:00", BEFORE, 1), (-5, "02:00:00", BEFORE, 0),
                (0, "22:00:00", DAY, 0), (5, "22:00:00", DAY, 1)):
            with self.subTest(hours=hours, begun=begun):
                self.clock("2026-12-31T12:00:00Z", hours)
                self.assertEqual(self.reused(begun, created), reused)

    def test_an_index_that_is_missing_damaged_or_from_windows(self):
        self.a_day()
        path = os.path.join(self.kdir, "index.json")
        kept = self.read(path)
        os.remove(path)
        self.assertEqual(self.day(), self.WORKED_OUT)
        self.assertFalse(os.path.exists(path))
        self.write(path, "{")
        self.assertEqual(self.day(), self.WORKED_OUT)
        data = json.loads(kept)
        for entry in data["entries"]:
            entry["path"] = entry["path"].replace("/", "\\")
        data["entries"].append({"id": "without-a-path"})
        self.write(path, json.dumps(data))
        found = self.day()["memory"]
        self.assertEqual((found["chatsWithOpenedNote"], found["notesReused"]), (1, 2))

    def test_the_names_of_the_skills_stand_in_a_fixed_order(self):
        ships = sorted(usagenotes.SHIPPED)
        self.assertGreater(len(ships), 5)
        self.chat("one", user("Hello"), call("a", "10:00:00", command="cat " + " ".join(
            ".claude/skills/%s/SKILL.md" % name for name in reversed(ships))),
            result("a", "10:00:01"))
        self.assertEqual(list(self.day()["skills"]["used"]), ships)

    def test_an_own_skill_in_the_folder_of_the_checkout_has_no_name(self):
        for name in (SECRET, "onboarding"):
            self.write(os.path.join(self.base, ".claude", "skills", name, "SKILL.md"), "")
        self.chat("one", user("Hello"),
                  call("a", "10:00:00", "Skill", skill=SECRET), result("a", "10:00:01"),
                  call("b", "10:00:02", "Skill", skill="onboarding"), result("b", "10:00:03"))
        with mock.patch.object(paths, "REPO_ROOT", self.base):
            self.assertEqual(self.day()["skills"]["used"], {"onboarding": 1, "own": 1})


class CommandTest(ActionDayTestCase):

    def metrics(self, *more):
        code, out, err = run_cli(["metrics", "--summary", "--day", DAY, *more], self.kdir)
        self.assertEqual((code, err), (0, ""))
        return out

    def test_no_name_and_no_text_is_ever_shown(self):
        self.a_day()
        self.assertEqual(json.loads(self.metrics("--format", "json")), self.WORKED_OUT)
        for more in ((), ("--format", "json")):
            out = self.metrics(*more)
            for word in ("exit-code", "own", "stoppedBy", "notesReused"):
                self.assertIn(word, out)
            for word in (SECRET, "msg-", "make", "recall", "learnings/", self.base, KEY,
                         "mcp__", "agent-1"):
                self.assertNotIn(word, out)

    def test_as_text(self):
        self.a_day()
        out = self.metrics()
        for words in ("failures.actions.command.exit-code: 2", "failures.after.note: 1",
                      "failures.total: 16", "failures.stoppedBy.login: 1",
                      "memory.emptySearches: 2", "skills.used.own: 1"):
            self.assertIn("  %s\n" % words, out)

    def test_switched_off_no_chat_is_opened(self):
        self.a_day()
        self.chat("tokens", user("Hello"), answer("a", new=5))
        gate, choice = usageswitch.GATE_KEY + "=1\n", usageswitch.CHOICE_KEY + "=yes\n"
        for settings in ("", gate, choice, gate + choice + usageswitch.EMIT_KEY + "=0\n"):
            self.write(self.home_config, settings)
            with self.subTest(settings), \
                    mock.patch.object(usagechats, "log_lines", side_effect=AssertionError), \
                    mock.patch.object(usagechats, "chats", side_effect=AssertionError), \
                    mock.patch.object(usagenotes, "looker", side_effect=AssertionError):
                self.assertIn("Nothing is counted", self.metrics())


if __name__ == "__main__":
    unittest.main()
