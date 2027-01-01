"""Owning unit file for `agentware_lib.ops.metrics.usageday` (R-MOD-06).

What a day adds up to: worked out by hand here, with made-up lines, notes and logs,
and with clocks before and behind UTC.
"""

import argparse
import datetime
import json
import os
import re
import unittest
from unittest import mock

from tests._fixtures import build_synthetic_kb, run_cli
from tests.unit.ops._usage_support import UsageHomeTestCase, usageconsent, usageswitch

import agentware_lib.ops.metrics.usagecount as usagecount  # noqa: E402
import agentware_lib.ops.metrics.usageday as usageday  # noqa: E402
import agentware_lib.ops.metricscmd as metricscmd  # noqa: E402

DAY = "2026-12-29"
KEY = "ab" * 32
ONE, TWO = "1" * 16, "2" * 16
UTC = datetime.timezone.utc


def moment(text):
    """`2026-12-29T10:00:00Z`; without a day it is DAY."""
    text = text if "T" in text else "%sT%s" % (DAY, text)
    text = text if text.endswith("Z") else text + "Z"
    return datetime.datetime.strptime(text, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=UTC)


def stamp(text):
    return moment(text).strftime("%Y-%m-%dT%H:%M:%SZ")


class DayTestCase(UsageHomeTestCase):
    """A memory, both switches on since 1 December, and it is noon on the 30th."""

    def setUp(self):
        super().setUp()
        self.kdir = os.path.join(self.base, "kb")
        os.makedirs(self.kdir)
        self.entries = []
        self.memory = usagecount._fingerprint(self.kdir, KEY)
        self.both_on()
        self.since("2026-12-01T08:00:00Z")
        os.environ["AGENTWARE_USER_HANDLE"] = "me"  # put back by the base class
        self.clock("2026-12-30T12:00:00Z")

    def since(self, when):
        self.write(os.path.join(self.usage, "state.json"), json.dumps(
            {"since": when, "key": KEY, "folder": usageswitch.place(),
             "id": "0f0e1c52-0f43-4f0c-9d55-1f6c1d5a7a11", "memories": {self.memory: {
                 "path": self.kdir, "id": "8fa26415-0fe4-4860-89e3-87a62d6c2603"}}}))

    def clock(self, now, hours=0):
        """What the PC says: the time in UTC, and how far its own clock is before it."""
        zone = datetime.timezone(datetime.timedelta(hours=hours))
        for name, value in (("_now", lambda: moment(now)), ("_ZONE", zone)):
            patch = mock.patch.object(usageday, name, value)
            patch.start()
            self.addCleanup(patch.stop)

    def lines(self, *lines):
        """Each is (time, event, fields); it goes into the file of its day. It is of the
        memory of this test unless its fields name another one, or None for none."""
        for when, event, fields in lines:
            line = dict(dict(t=stamp(when), e=event, memory=self.memory), **fields)
            if line["memory"] is None:
                del line["memory"]
            self.raw(stamp(when)[:10], json.dumps(line))

    def raw(self, day, text):
        os.makedirs(self.usage, exist_ok=True)
        with open(os.path.join(self.usage, day + ".jsonl"), "a", encoding="utf-8",
                  newline="\n") as f:
            f.write(text + "\n")

    def note(self, name, category="learnings", created=DAY, author="me", tags=(),
             folder=None, here=True):
        """A note, and the line of the command that saved it on this PC, unless not `here`."""
        path = "%s/%s.md" % (folder or category, name)
        self.entries.append({
            "id": name, "title": name, "category": category, "created": created, "path": path,
            "summary": name, "tags": list(tags) or ["x"], "author": author, "body": "\n# x\n"})
        build_synthetic_kb(self.kdir, self.entries)
        if here:
            self.saved_here(path, created)

    def saved_here(self, path, day=DAY):
        """The line of the command that saved this note at noon of the PC."""
        noon = datetime.datetime.fromisoformat(day + "T12:00").replace(tzinfo=usageday._ZONE)
        self.lines((noon.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"), "note", {
            "note": usagecount._fingerprint(os.path.join(self.kdir, path), KEY)}))

    def log(self, chat, *times, helper=None):
        """The log of a chat, or of a helper of it: one line for each time."""
        name = os.path.join("subagents", helper + ".jsonl") if helper else "main.jsonl"
        self.write(os.path.join(self.kdir, "logs", "sessions", chat, name), "".join(
            json.dumps({"type": "user", "timestamp": moment(when).strftime(
                "%Y-%m-%dT%H:%M:%S.000Z")}) + "\n" for when in times))

    def made(self, when, plan=ONE, chat="c1"):
        return when, "plan-new", dict(plan=plan, **({"chat": chat} if chat else {}))

    def checked(self, when, passed, plan=ONE):
        return when, "plan-check", {"plan": plan, "passed": passed}

    def day(self, day=DAY):
        return usageday.summary(day, self.kdir)

    def plans(self, day=DAY):
        return self.day(day).get("plans")


class WholeDayTest(DayTestCase):

    def test_the_module_publishes_its_docstring_labels(self):
        for label in ("Owns:", "Does NOT own:", "Layer deps:"):
            self.assertIn(label, usageday.__doc__)

    def test_a_day_worked_out_by_hand(self):
        crash = {"place": "retrieval.recallcmd:cmd_recall", "error": "KeyError"}
        self.lines(
            ("2026-12-28T23:59:59Z", "search", {"chat": "c9"}),
            ("08:00:00", "search", {"chat": "c1"}),
            ("08:01:00", "search", {"chat": "c1"}),
            ("08:02:00", "search", {"chat": "c2"}),
            ("08:03:00", "search", {}),
            self.made("09:00:00"),
            self.checked("09:04:00", False),
            self.checked("09:08:00", False),
            self.checked("09:12:00", True),
            ("10:00:00", "skill", {"what": "proposed"}),
            ("10:01:00", "skill", {"what": "proposed"}),
            ("10:02:00", "skill", {"what": "approved"}),
            ("11:00:00", "crash", {"place": "other", "error": "other"}),
            ("11:00:01", "crash", crash),
            ("11:00:02", "crash", crash),
            ("2026-12-30T00:00:00Z", "search", {"chat": "c9"}))
        self.log("c1", "08:59:00", "09:04:00", "09:08:00", "09:12:01")
        self.note("a")
        self.note("b")
        self.note("c", "decisions")
        self.assertEqual(self.day(), {
            "day": DAY, "complete": True,
            "memory": {"searches": 4, "chatsWithSearch": 2,
                       "notesSaved": {"learning": 2, "decision": 1}},
            "plans": {"made": 1, "minutes": {"count": 1, "total": 12, "longest": 12},
                      "failedChecks": 2},
            "skills": {"new": {"proposed": 2, "approved": 1}},
            "failures": {"crashes": [dict(crash, count=2),
                                     {"place": "other", "error": "other", "count": 1}]}})

    def test_an_empty_day(self):
        self.assertEqual(self.day(), {"day": DAY, "complete": True})

    def test_nothing_from_before_the_switching_on(self):
        self.since("2026-12-29T09:00:00Z")
        self.lines(("08:59:59", "search", {}), self.made("08:00:00"),
                   ("09:00:00", "search", {}), self.checked("09:30:00", False),
                   self.checked("10:00:00", True))
        self.note("of-the-same-day")
        self.assertEqual(self.day(), {"day": DAY, "complete": True,
                                      "memory": {"searches": 1}})

    def test_a_day_that_nobody_counted_is_not_complete(self):
        self.since("2026-12-29T09:00:00Z")
        self.assertEqual(self.day("2026-12-28"),
                         {"day": "2026-12-28", "complete": False})
        self.since("2026-01-01T09:00:00Z")
        kept = "2026-11-25"  # 35 days before the 30th; the day before it is deleted
        self.assertTrue(self.day(kept)["complete"])
        self.assertFalse(self.day("2026-11-24")["complete"])

    def test_without_a_state_nothing_was_counted_and_nothing_is_made(self):
        self.lines(("08:00:00", "search", {}))
        path = os.path.join(self.usage, "state.json")
        for text in ("{damaged", None):
            if text:
                self.write(path, text)
            else:
                os.remove(path)
            before = sorted(os.listdir(self.usage))
            self.assertEqual(self.day(), {"day": DAY, "complete": False})
            self.assertEqual(sorted(os.listdir(self.usage)), before)


class PlanTest(DayTestCase):

    def test_breaks_of_more_than_five_minutes_do_not_count(self):
        for pause, minutes in (("09:06:00", 7), ("09:06:01", 2)):
            with self.subTest(pause):
                self.lines(self.made("09:00:00"), self.checked("09:07:00", True))
                self.log("c1", "09:00:00", "09:01:00", pause, "09:07:00")
                self.assertEqual(self.plans()["minutes"]["longest"], minutes)
                os.remove(os.path.join(self.usage, DAY + ".jsonl"))

    def test_the_work_of_helpers_counts(self):
        self.lines(self.made("09:00:00"), self.checked("09:12:00", True))
        self.log("c1", "09:00:00", "09:12:00")
        self.log("c1", "09:04:00", helper="agent-1")
        self.log("c1", "09:08:00", helper=os.path.join("deeper", "agent-2"))
        self.assertEqual(self.plans()["minutes"]["total"], 12)

    def test_a_plan_over_midnight_belongs_to_the_day_it_passed(self):
        self.lines(self.made("2026-12-28T23:58:00Z"),
                   self.checked("2026-12-28T23:59:00Z", False),
                   self.checked("00:02:00", True))
        self.log("c1", "2026-12-28T23:58:00Z", "00:02:00")
        self.assertEqual(self.plans("2026-12-28"), {"made": 1})
        self.assertEqual(self.plans(), {
            "minutes": {"count": 1, "total": 4, "longest": 4}, "failedChecks": 1})
        self.assertIsNone(self.plans("2026-12-30"))

    def test_two_plans_at_once(self):
        self.lines(self.made("09:00:00"), self.made("09:02:00", TWO, "c2"),
                   self.checked("09:03:00", False, TWO), self.checked("09:04:00", False),
                   self.checked("09:05:00", True, TWO), self.checked("09:06:00", False),
                   self.checked("09:10:00", True))
        self.log("c1", "09:00:00", "09:05:00", "09:10:00")
        self.log("c2", "09:02:00", "09:05:00")
        self.assertEqual(self.plans(), {
            "made": 2, "minutes": {"count": 2, "total": 13, "longest": 10},
            "failedChecks": 3})

    def test_a_plan_whose_time_is_not_known_has_no_minutes(self):
        self.lines(self.made("09:00:00"), self.checked("09:03:00", False),
                   self.checked("09:04:00", True))
        without = {"made": 1, "failedChecks": 1}
        self.assertEqual(self.plans(), without, "no log")
        self.log("c1", "09:04:00", helper="agent-1")
        self.assertEqual(self.plans(), without, "only the log of a helper")
        self.log("c1", "09:00:00", "09:02:00")
        os.remove(os.path.join(self.kdir, "logs", "sessions", "c1", "subagents",
                               "agent-1.jsonl"))
        self.assertEqual(self.plans(), without, "the log ends before the plan passed")
        self.log("c1", "09:01:00", "09:05:00")
        self.assertEqual(self.plans(), without, "the log begins after the plan")
        self.log("c1", "09:00:00", "09:05:00")
        self.assertEqual(self.plans()["minutes"]["total"], 4)

    def test_a_plan_made_outside_of_a_chat_has_no_minutes(self):
        self.lines(self.made("09:00:00", chat=None), self.checked("09:04:00", True))
        self.assertEqual(self.plans(), {"made": 1})

    def test_lines_of_a_log_without_a_time_do_no_harm(self):
        self.lines(self.made("09:00:00"), self.checked("09:04:00", True))
        self.log("c1", "09:00:00", "09:04:00")
        path = os.path.join(self.kdir, "logs", "sessions", "c1", "main.jsonl")
        self.write(path, self.read(path) + "\n".join((
            "{broken", "[]", '"text"', "{}", '{"timestamp": 5}', '{"timestamp": "no"}',
            '{"timestamp": "2026-12-29T09:02:00"}', "")))
        self.assertEqual(self.plans()["minutes"]["total"], 4)

    def test_a_check_counts_only_until_the_plan_passed(self):
        self.lines(self.checked("08:00:00", False), self.made("09:00:00"),
                   self.checked("09:01:00", True), self.checked("09:02:00", False),
                   self.checked("09:03:00", True))
        self.assertEqual(self.plans(), {"made": 1})

    def test_checks_of_a_plan_that_did_not_pass_wait_for_that_day(self):
        self.lines(self.made("09:00:00"), self.checked("09:02:00", False))
        self.assertEqual(self.plans(), {"made": 1})

    def test_the_same_plan_made_again_with_force(self):
        self.lines(self.made("09:00:00"), self.checked("09:01:00", False),
                   self.made("09:02:00"), self.checked("09:04:00", True))
        self.log("c1", "09:00:00", "09:04:00", "10:00:00", "10:03:00")
        self.assertEqual(self.plans(), {
            "made": 1, "minutes": {"count": 1, "total": 4, "longest": 4},
            "failedChecks": 1}, "it began at the first one")
        self.lines(self.made("10:00:00"), self.checked("10:01:00", False),
                   self.checked("10:03:00", True))
        self.assertEqual(self.plans(), {
            "made": 1, "minutes": {"count": 2, "total": 7, "longest": 4},
            "failedChecks": 2}, "after it passed, it begins anew")


class NoteTest(DayTestCase):

    def notes(self, day=DAY):
        return self.day(day).get("memory", {}).get("notesSaved")

    def test_each_kind(self):
        self.note("a")
        self.note("b", "decisions")
        self.note("c", tags=["preference", "x"])
        self.note("d", "decisions", tags=["preference"])
        self.note("e", "references")
        self.note("f", "projects")
        self.assertEqual(self.notes(), {"learning": 1, "decision": 1, "preference": 2,
                                        "other": 2})

    def test_only_notes_of_this_person_and_this_day(self):
        self.note("mine")
        self.note("of-a-colleague", author="you")
        self.note("of-nobody", author=None)
        self.note("of-yesterday", created="2026-12-28")
        self.note("of-tomorrow", created="2026-12-30")
        self.assertEqual(self.notes(), {"learning": 1})

    def test_the_header_decides_and_not_the_index(self):
        self.note("moved")
        self.note("deleted")
        os.remove(os.path.join(self.kdir, "learnings", "deleted.md"))
        path = os.path.join(self.kdir, "learnings", "moved.md")
        self.write(path, self.read(path).replace(DAY, "2026-12-20"))
        self.assertIsNone(self.notes())

    def test_tags_that_are_no_list_are_no_tags(self):
        """As one text, `preference` would be found inside another word."""
        self.note("a")
        read = usageday.frontmatter.read_entry_frontmatter
        for tags in ("no-preference", {"preference": 1}, 7, None):
            with self.subTest(tags=tags), mock.patch.object(
                    usageday.frontmatter, "read_entry_frontmatter",
                    lambda path, tags=tags: dict(read(path), tags=tags)):
                self.assertEqual(self.notes(), {"learning": 1})

    def test_a_skill_is_no_note(self):
        """It is counted under `skills`, and a proposed one lies in the index too."""
        self.note("skill-a", "skills")
        self.note("skill-b", "references", folder="skills-proposed/b")
        self.assertIsNone(self.notes())

    def test_a_person_without_a_handle_is_who_the_memory_names(self):
        del os.environ["AGENTWARE_USER_HANDLE"]
        self.write(os.path.join(self.kdir, "MAIN.md"), "**Handle**: ada\n")
        self.note("hers", author="ada")
        self.note("mine")
        self.assertEqual(self.notes(), {"learning": 1})

    def test_a_missing_index_is_read_from_the_notes_and_not_made(self):
        self.note("a")
        path = os.path.join(self.kdir, "index.json")
        for text in ("{damaged", None):
            if text:
                self.write(path, text)
            else:
                os.remove(path)
            self.assertEqual(self.notes(), {"learning": 1})
            self.assertEqual(os.path.exists(path), bool(text))

    def test_the_day_of_switching_on_is_left_out_by_the_clock_of_the_pc(self):
        self.note("a")
        self.note("b", created="2026-12-30")
        for since, hours, counted in (
                ("2026-12-29T00:00:00Z", 0, (None, {"learning": 1})),
                ("2026-12-28T20:00:00Z", 5.5, (None, {"learning": 1})),
                ("2026-12-29T20:00:00Z", 5.5, (None, None)),
                ("2026-12-29T04:00:00Z", -8, ({"learning": 1}, {"learning": 1}))):
            with self.subTest(since=since, hours=hours):
                self.since(since)
                self.clock("2026-12-31T12:00:00Z", hours)
                self.assertEqual((self.notes(), self.notes("2026-12-30")), counted)


class CompleteTest(DayTestCase):

    def complete(self, day=DAY):
        return self.day(day)["complete"]

    def test_a_day_is_over_when_it_is_over_in_utc_and_on_the_pc(self):
        for hours, now, over in (
                (0, "2026-12-29T23:59:59Z", False), (0, "2026-12-30T00:00:00Z", True),
                (5.5, "2026-12-29T20:00:00Z", False),  # 01:30 on the 30th there
                (5.5, "2026-12-30T00:00:00Z", True),
                (-8, "2026-12-30T07:59:59Z", False),  # 23:59:59 on the 29th there
                (-8, "2026-12-30T08:00:00Z", True)):
            with self.subTest(hours=hours, now=now):
                self.clock(now, hours)
                self.assertEqual(self.complete(), over)

    def test_a_note_at_night_counts_for_the_day_of_its_header(self):
        self.note("at-half-past-one", created="2026-12-30")
        self.clock("2026-12-29T20:00:00Z", 5.5)
        self.assertEqual(self.day(), {"day": DAY, "complete": False})
        self.assertEqual(self.day("2026-12-30")["memory"],
                         {"notesSaved": {"learning": 1}})

    def test_a_day_with_a_no_is_never_complete_in_its_memory(self):
        other = os.path.join(self.base, "other")
        os.makedirs(other)
        with usageswitch.held() as ours:
            self.assertTrue(ours)
            usageswitch.add_memory(
                usageswitch.current_state(), usagecount._fingerprint(other, KEY), other,
                "2026-12-26")
        days = ("2026-12-27", "2026-12-28", DAY)

        def complete():
            return [[usageday.summary(day, kdir)["complete"] for day in days]
                    for kdir in (self.kdir, other, None)]

        everything = [True, True, True]
        self.assertEqual(complete(), [everything] * 3)
        usageswitch.add_pause(self.memory, {"2026-12-28"})
        self.assertEqual(complete(), [[True, False, True], everything, everything])
        usageswitch.add_pause(None, {DAY})  # no memory was found for that command
        self.assertEqual(complete(), [[True, False, True], everything, [True, True, False]])

    def test_a_damaged_line_costs_only_itself(self):
        good = {"t": DAY + "T08:00:00Z", "e": "search", "memory": self.memory}
        self.raw(DAY, json.dumps(good))
        for text in ("{broken", "[]", "5", "", "\u00e4", json.dumps({"e": "search"}),
                     json.dumps(dict(good, t="2026-12-28T08:00:00Z")),
                     json.dumps(dict(good, t=5)), json.dumps(dict(good, chat=["c"])),
                     json.dumps(dict(good, memory=None)),
                     json.dumps(dict(good, memory="C:\\secret")),
                     json.dumps(dict(good, e="something")),
                     json.dumps(dict(good, e=["search"])),
                     json.dumps(dict(good, e="plan-new")),
                     json.dumps(dict(good, e="plan-new", plan="C:\\secret")),
                     json.dumps(dict(good, e="plan-check", plan=ONE)),
                     json.dumps(dict(good, e="plan-check", plan=ONE, passed=1)),
                     json.dumps(dict(good, e="loop-start")),
                     json.dumps(dict(good, e="loop-start", plan="C:\\secret")),
                     json.dumps(dict(good, e="loop-note")),
                     json.dumps(dict(good, e="loop-note", note="C:\\secret")),
                     json.dumps(dict(good, e="skill", what="my-skill")),
                     json.dumps(dict(good, e="crash", place="a b", error="KeyError")),
                     json.dumps(dict(good, e="crash", place="a:b", error="C:\\x"))):
            with self.subTest(text):
                self.assertTrue(self.complete())
                self.raw(DAY, text)
                self.assertEqual(self.day(), {"day": DAY, "complete": False,
                                              "memory": {"searches": 1}})
                self.write(os.path.join(self.usage, DAY + ".jsonl"),
                           json.dumps(good) + "\n")

    def test_the_start_and_the_learning_of_a_loop_are_known_lines(self):
        self.lines(("08:00:00", "loop-start", {"plan": ONE}),
                   ("08:01:00", "loop-note", {"note": TWO}))
        self.assertTrue(self.complete())

    def test_a_damaged_line_of_another_day_does_not_matter(self):
        self.raw("2026-12-28", "{broken")
        self.assertTrue(self.complete())

    def test_a_full_file(self):
        line = json.dumps({"t": DAY + "T08:00:00Z", "e": "search"}) + "\n"
        text = line * (usagecount.DAY_BYTES // len(line) - 1)
        path = os.path.join(self.usage, DAY + ".jsonl")
        for size, complete in ((usagecount.DAY_BYTES - 1, True),
                               (usagecount.DAY_BYTES, False)):
            self.write(path, text + line.rstrip().ljust(size - len(text) - 1) + "\n")
            self.assertEqual(os.path.getsize(path), size)
            self.assertEqual(self.complete(), complete)

    def test_a_file_that_cannot_be_read(self):
        self.lines(("08:00:00", "search", {}))
        really = open

        def closed(path, *more, **options):
            if str(path).endswith(".jsonl"):
                raise PermissionError(13, "busy")
            return really(path, *more, **options)

        with mock.patch.object(usageday, "open", closed, create=True):
            self.assertEqual(self.day(), {"day": DAY, "complete": False})


class CommandTest(DayTestCase):

    def metrics(self, *more, code=0, kdir=None):
        got, out, err = run_cli(["metrics", *more], kdir or self.kdir)
        self.assertEqual(got, code, out + err)
        return out, err

    def test_the_summary_as_json_and_as_text(self):
        self.lines(("08:00:00", "search", {"chat": "c1"}),
                   ("11:00:00", "crash", {"place": "cli:main", "error": "KeyError"}))
        self.note("a")
        out, err = self.metrics("--summary", "--day", DAY, "--format", "json")
        self.assertEqual((json.loads(out), err), (self.day(), ""))
        out, _err = self.metrics("--summary", "--day", DAY)
        for words in (DAY, "searches: 1", "learning: 1", "cli:main KeyError: 1"):
            self.assertIn(words, out)
        self.assertNotIn("not complete", out)

    def test_without_a_day_it_is_today_in_utc(self):
        self.clock("2026-12-29T20:00:00Z", 5.5)
        out, _err = self.metrics("--summary", "--format", "json")
        self.assertEqual(json.loads(out), {"day": DAY, "complete": False})
        out, _err = self.metrics("--summary")
        self.assertIn("not complete", out)
        self.assertIn("nothing", out)

    def test_a_wrong_day_ends_with_1(self):
        for day in ("yesterday", "2026-02-30", "20261229", ""):
            out, err = self.metrics("--summary", "--day", day, code=1)
            self.assertEqual(out, "")
            self.assertIn("--day must be YYYY-MM-DD", err)

    def test_a_day_without_summary_ends_with_1(self):
        out, err = self.metrics("--day", DAY, code=1)
        self.assertEqual(out, "")
        self.assertIn("--summary", err)

    def test_switched_off_it_says_so_and_reads_nothing(self):
        gate, choice, emit = (usageswitch.GATE_KEY, usageswitch.CHOICE_KEY,
                              usageswitch.EMIT_KEY)
        empty = os.path.join(self.base, "empty")
        os.makedirs(empty)
        for settings, words in ((choice + "=yes\n", "in this version"),
                                (gate + "=1\n", "--set-usage-metrics on"),
                                (gate + "=1\n" + choice + "=no\n",
                                 "--set-usage-metrics on"),
                                (gate + "=1\n" + choice + "=yes\n" + emit + "=0\n",
                                 emit + "=0")):
            with self.subTest(settings), mock.patch.object(
                    usageday, "summary", side_effect=AssertionError):
                self.both_on()
                self.write(self.home_config, settings)
                for more in ((), ("--format", "json"), ("--day", "no-day")):
                    out, err = self.metrics("--summary", *more, kdir=empty)
                    self.assertEqual((out.count("\n"), err), (1, ""))
                    self.assertEqual(os.listdir(empty), [])
                    self.assertIn("Nothing is counted", out)
                    self.assertIn(words, out)

    def test_help_names_the_options_only_while_the_main_switch_is_on(self):
        def text():
            commands = argparse.ArgumentParser().add_subparsers()
            metricscmd.register_metrics(commands, argparse.ArgumentParser(add_help=False))
            return commands.choices["metrics"].format_help()

        self.assertIn("--summary", text())
        self.assertIn("--day", text())
        os.remove(self.home_config)
        self.assertNotIn("--summary", text())
        self.assertNotIn("--day", text())

    def test_switched_off_it_makes_no_folder(self):
        usageconsent.switch_off()
        self.metrics("--summary")
        self.assertFalse(os.path.exists(self.usage))

    def test_without_a_memory_it_ends_with_125(self):
        """As every command that needs one: nothing is read, and no folder is made."""
        nowhere = os.path.join(self.base, "nowhere")
        out, err = self.metrics("--summary", code=125, kdir=nowhere)
        self.assertEqual(out, "")
        self.assertIn("your memory is not at", err)
        self.assertFalse(os.path.exists(nowhere))

    def test_chats_fingerprints_and_the_key_are_never_shown(self):
        self.lines(("08:00:00", "search", {"chat": "chat-7f"}),
                   self.made("09:00:00", chat="chat-7f"),
                   self.checked("09:01:00", False), self.checked("09:02:00", True))
        self.log("chat-7f", "09:00:00", "09:02:00")
        self.note("zebrafish")
        for more in ((), ("--format", "json")):
            out, _err = self.metrics("--summary", "--day", DAY, *more)
            self.assertIn("failedChecks", out)
            for secret in ("chat-7f", ONE, KEY, "8fa26415", self.memory, "zebrafish",
                           self.base):
                self.assertNotIn(secret, out)

    def test_what_the_counter_writes_is_what_the_summary_reads(self):
        """Every row of the table once, through the real commands and the real clock."""
        for name, value in (("_now", lambda: datetime.datetime.now(UTC)),
                            ("_ZONE", None)):
            patch = mock.patch.object(usageday, name, value)
            patch.start()
            self.addCleanup(patch.stop)
        os.environ["CLAUDE_CODE_SESSION_ID"] = "c1"
        self.note("a", created="2026-12-01")

        def run(*argv, code=0):
            got, out, err = run_cli(list(argv), self.kdir)
            self.assertEqual(got, code, out + err)

        run("recall", "x")
        run("query", "--tag", "x")
        run("plan", "new", "290101-a", "--title", "A")
        path = os.path.join(self.kdir, "work", "290101-a", "plan.md")
        run("plan", "lint", "--path", path, code=1)  # its target is not filled in
        self.write(path, re.sub(r"(?m)^- TODO: replace with the absolute.*(\n.*targets)?$",
                                "- ~/somewhere", self.read(path)))
        run("plan", "lint", "--path", path)
        run("skill", "propose", "--slug", "two-steps", "--ref", "r", "--body", "Twice.\n")
        run("skill", "promote", "two-steps", "--reviewed-by", "tester")
        with mock.patch("agentware_lib.core.config.require_knowledge_dir",
                        side_effect=KeyError("x")), self.assertRaises(KeyError):
            run_cli(["recall", "x"], self.kdir)
        report = usageday.summary(usageday.today(), self.kdir)
        crash = report["failures"]["crashes"]
        self.assertEqual([(c["error"], c["count"]) for c in crash], [("KeyError", 1)])
        self.assertEqual(report["memory"], {"searches": 2, "chatsWithSearch": 1})
        self.assertEqual(report["plans"], {"made": 1, "failedChecks": 1})
        self.assertEqual(report["skills"], {"new": {"proposed": 1, "approved": 1}})


if __name__ == "__main__":
    unittest.main()
