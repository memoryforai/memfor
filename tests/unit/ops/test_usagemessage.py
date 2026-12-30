"""Owning unit file for `agentware_lib.ops.metrics.usagemessage` (R-MOD-06).

What may leave the PC: every place of a full message is tried with a marked word, and every
number with a wrong one. The days worked out by hand in the files of `usageday` have to pass,
and so does every field that the summary can have.
"""

import ast
import copy
import inspect
import json
import os
import subprocess
import textwrap
import unittest
import uuid
from unittest import mock

from tests.unit.ops._usage_support import UsageHomeTestCase
from tests.unit.ops.test_usagechats import HAIKU, OPUS
from tests.unit.ops.test_usageday import DAY, DayTestCase
from tests.unit.ops.test_usageday_cards import CardDayTestCase
from tests.unit.ops.test_usageday_failures import ActionDayTestCase
from tests.unit.ops.test_usageday_joined import JoinedDayTestCase
from tests.unit.ops.test_usageday_loops import LoopDayTestCase

import agentware_lib.features.installrecord as installrecord  # noqa: E402
import agentware_lib.ops.fleet as fleet  # noqa: E402
import agentware_lib.ops.metrics.usagecards as usagecards  # noqa: E402
import agentware_lib.ops.metrics.usagecount as usagecount  # noqa: E402
import agentware_lib.ops.metrics.usageday as usageday  # noqa: E402
import agentware_lib.ops.metrics.usagefailures as usagefailures  # noqa: E402
import agentware_lib.ops.metrics.usagejoined as usagejoined  # noqa: E402
import agentware_lib.ops.metrics.usagemessage as usagemessage  # noqa: E402
import agentware_lib.ops.metrics.usageplans as usageplans  # noqa: E402

SECRET = "zebrafish"
TOKENS = {"new": 640000, "cached": 9400000, "written": 0}
MINUTES = {"count": 2, "total": 142, "longest": 101}
TRIES = {"tries": 5, "finished": 4}
DONE = {"done": 3, "firstTry": 2, "tokens": TOKENS}
CRASH = {"place": "retrieval.recallcmd:cmd_recall", "error": "KeyError", "count": 1}

TOP = {"schema": 1, "type": "daily", "id": "8fa26415-0fe4-4860-89e3-87a62d6c2603",
       "client": {"version": "0.0.1", "platform": "windows", "architecture": "x64",
                  "harness": ["claude", "codex"]}}

#: Every field that a message can have. test_the_full_message_has_every_field compares it
#: with the form, so no place is forgotten when a marked word is put into each of them.
FULL = dict(
    TOP, day=DAY, complete=True, team="2-5",
    memory={"searches": 12, "chats": 6, "chatsWithSearch": 4, "chatsWithOpenedNote": 3,
            "notesSaved": {"learning": 2, "decision": 1}, "notesReused": 2,
            "emptySearches": 1, "stepNotes": {OPUS: {"opened": TRIES, "none": TRIES}}},
    plans={"made": 1, "minutes": MINUTES, "tasks": 5, "failedChecks": 2,
           "ended": {"finished": 1}, "tasksAddedMidway": 1},
    loops={"started": 2, "ended": {"completed": 1, "hit_max_iterations": 1},
           "minutes": MINUTES, "taskMinutes": MINUTES,
           "partMinutes": {"before": 7, "tasks": 70, "after": 7, "review": 58},
           "emptySteps": 1, "selfRepairs": 1, "reviewRounds": 2, "reviewsIncomplete": 1,
           "reviewFindings": {"correctness": {"medium": 1, "low": 1}}},
    models={OPUS: dict(DONE, failedTries=2), "unknown": {"done": 1, "tokens": "none"}},
    aroundTasks={"tokens": TOKENS, "minutes": 76},
    unfinished={"tokens": TOKENS},
    startText={"chats": {"count": 6, "middle": 53591}, "steps": {"count": 16, "middle": 1}},
    failures={"total": 340, "refused": 1, "repeated": 1,
              "actions": {"command": {"exit-code": 2}, "read": {"missing-file": 1}},
              "after": {"note": 1, "other": 2}, "stoppedBy": {"limit": 1},
              "crashes": [CRASH, {"place": "other", "error": "other", "count": 2}]},
    skills={"used": {"modular-development": 2, "own": 1}, "new": {"proposed": 1},
            "tasksWith": DONE, "tasksWithout": DONE,
            "loopLearnings": 2, "loopLearningsOpened": 1},
    failedLoops=[
        {"outcome": "hit_max_iterations", "part": "tasks", "openTasks": 1, "tries": 1,
         "emptySteps": 0, "tool": "command", "kind": "exit-code", "exitCode": 1,
         "program": "git", "model": HAIKU},
        {"outcome": "stopped", "part": "start", "tries": 0, "emptySteps": 0}],
    failedLoopsLeftOut=3)


def message(summary=None, **more):
    """A message with the fields of a `summary`."""
    return dict(TOP, **(summary or {"day": DAY, "complete": True}), **more)


def places(value, at=()):
    """The way to each place in a message, itself included."""
    yield at
    inside = (value.items() if isinstance(value, dict)
              else enumerate(value) if isinstance(value, list) else ())
    for name, found in inside:
        yield from places(found, at + (name,))


def at(value, way):
    for name in way:
        value = value[name]
    return value


def with_value(way, value):
    """The full message with another value at the place `way`."""
    changed = copy.deepcopy(FULL)
    if not way:
        return value
    at(changed, way[:-1])[way[-1]] = value
    return changed


class MessageTestCase(unittest.TestCase):

    def passes(self, given, why=None):
        self.assertIs(usagemessage.allowed(given), True, why or given)

    def refuses(self, given, why=None):
        self.assertIs(usagemessage.allowed(given), False, why or given)


class EveryPlaceTest(MessageTestCase):

    def test_the_module_publishes_its_docstring_labels(self):
        for label in ("Owns:", "Does NOT own:", "Layer deps:"):
            self.assertIn(label, usagemessage.__doc__)

    def test_the_full_message_passes_also_when_it_was_text(self):
        self.passes(FULL)
        self.passes(json.loads(json.dumps(FULL)))

    def test_the_full_message_has_every_field(self):
        """Else the tests below would leave a place out."""
        def fields(form, value, way=""):
            if isinstance(form, usagemessage._Fields):
                form = {**form.needed, **form.more}
            if isinstance(form, usagemessage._Table):
                self.assertTrue(value, way)
                return [name for found in value.values()
                        for name in fields(form.form, found, way + ".*")]
            if isinstance(form, usagemessage._List):
                return [name for found in value
                        for name in fields(form.form, found, way + "[]")]
            if isinstance(form, dict):
                return [name for key, found in value.items()
                        for name in [(way, key)] + fields(form[key], found, way + "." + key)]
            return []

        def of_form(form, way=""):
            if isinstance(form, usagemessage._Fields):
                form = {**form.needed, **form.more}
            if isinstance(form, usagemessage._Table):
                return of_form(form.form, way + ".*")
            if isinstance(form, usagemessage._List):
                return of_form(form.form, way + "[]")
            if isinstance(form, dict):
                return [name for key, found in form.items()
                        for name in [(way, key)] + of_form(found, way + "." + key)]
            return []

        self.assertEqual(set(fields(usagemessage._MESSAGE, FULL)),
                         set(of_form(usagemessage._MESSAGE)))
        self.assertGreater(len(of_form(usagemessage._MESSAGE)), 80)

    def test_a_marked_word_as_value(self):
        for way in places(FULL):
            for wrong in (SECRET, [SECRET], {SECRET: 1}, {SECRET: SECRET}, ""):
                self.refuses(with_value(way, wrong), (way, wrong))

    def test_a_marked_word_as_key(self):
        """One more key, and in place of each that is there."""
        for way in places(FULL):
            if not isinstance(at(FULL, way), dict):
                continue
            for value in (1, SECRET, {}, None, 0):
                self.refuses(with_value(way, dict(at(FULL, way), **{SECRET: value})), way)
            for name in at(FULL, way):
                renamed = {SECRET if key == name else key: value
                           for key, value in at(FULL, way).items()}
                self.refuses(with_value(way, renamed), way + (name,))

    def test_a_marked_word_behind_a_right_one(self):
        for way in places(FULL):
            value = at(FULL, way)
            if isinstance(value, str):
                for wrong in (value + SECRET, value + " ", value + "\n", " " + value,
                              value.upper() + ".", value + "\u0661"):
                    self.refuses(with_value(way, wrong), (way, wrong))

    def test_one_more_in_each_list(self):
        for way in places(FULL):
            if isinstance(at(FULL, way), list):
                for wrong in (SECRET, None, 1, {}, [], {SECRET: 1}):
                    self.refuses(with_value(way, at(FULL, way) + [wrong]), (way, wrong))

    def test_numbers(self):
        """Below 0, above every limit, with a comma, and what only looks like one."""
        numbers = [way for way in places(FULL) if type(at(FULL, way)) is int]
        self.assertGreater(len(numbers), 60)
        for way in numbers:
            for wrong in (-1, 10 ** 13, 1.0, 1.5, float("nan"), float("inf"), True, False,
                          None, "1", [1]):
                self.refuses(with_value(way, wrong), (way, wrong))

    def test_what_is_no_message(self):
        for wrong in (None, True, 1, SECRET, [], [FULL], {}, message(schema=True)):
            self.refuses(wrong)

    def test_what_has_to_be_there(self):
        for way in ("schema", "type", "id", "day", "complete", "client"):
            self.refuses({name: value for name, value in FULL.items() if name != way}, way)
        for way in (("client",), ("failures", "crashes", 0), ("failedLoops", 1)):
            for name in at(FULL, way):
                self.refuses(with_value(way, {
                    key: value for key, value in at(FULL, way).items() if key != name}), name)


class WordsTest(MessageTestCase):

    def check(self, way, right, wrong):
        for value in right:
            self.passes(with_value(way, value), (way, value))
        for value in wrong:
            self.refuses(with_value(way, value), (way, value))

    def test_the_first_fields(self):
        self.check(("schema",), (1,), (0, 2, 1.0, True, "1"))
        self.check(("type",), ("daily",), ("install", "failure-report"))
        self.check(("complete",), (True,), (False, 1, "true", None))
        self.check(("day",), ("2028-02-29",), (
            "2026-02-29", "2026-13-01", "20261228", "2026-W01-1", "2026-12-28T00:00:00",
            "2026-1-1", "\u0662026-12-28", None, 20261228))
        self.check(("id",), (str(uuid.uuid4()),), (
            str(uuid.uuid1()), uuid.uuid4().hex, "{%s}" % uuid.uuid4(),
            str(uuid.uuid4()).replace("-", " "), TOP["id"].upper(), None, 1))

    def test_the_size_of_the_team(self):
        self.check(("team",), ("1", "2-5", "6-20", "21+"), ("3", 3, "0", "2 - 5", "21", None))
        without = {name: value for name, value in FULL.items() if name != "team"}
        self.passes(without)  # what belongs to no memory has none

    def test_without_a_memory(self):
        self.passes(message(failures={"crashes": [CRASH]}))

    def test_the_client(self):
        self.check(("client", "version"), (
            "0.0.1", "10.20.300", "0.0.1-7", "main@0a1b2c3", "main@0a1b2c3d4e5f", "changed",
            "unknown"), (
            "v0.0.1", "0.0", "0.0.1.2", "0.0.1-beta", "0.0.1-7-g1234567", "main@", "main@0a1b2c",
            "main@0a1b2c3d4e5f6", "main@zebrafi", "main@0A1B2C3", "\u0660.0.1", None, 1,
            "123456789012.0.1"))
        self.check(("client", "harness"), ([], ["codex"]), (
            "claude", ["cursor"], ["claude", "claude"], ["claude", "codex", "claude"], None))
        self.check(("client", "platform"), ("windows", "mac", "linux", "wsl", "other"),
                   ("Windows", "darwin"))
        self.check(("client", "architecture"), ("x64", "arm64", "other"), ("AMD64",))

    def test_the_client_has_the_words_of_the_installation_record(self):
        for harness in installrecord.HARNESSES:
            self.passes(with_value(("client", "harness"), [harness]))
        for name in installrecord._ARCHITECTURES.values():
            self.passes(with_value(("client", "architecture"), name))
        record = installrecord.build_record({}, None)
        self.passes(dict(message(), client={
            "version": record["packageVersion"], "platform": record["platform"],
            "architecture": record["architecture"], "harness": record["harnessInstalled"]}))

    def test_models_skills_and_programs_that_are_not_ours(self):
        for way in (("models",), ("memory", "stepNotes")):
            row = at(FULL, way)[OPUS]
            self.check(way, ({"other": row}, {"claude-sonnet-5-5": row}),
                       ({"default": row}, {"claude-opus-5-6-" + SECRET: row}))
        self.check(("failedLoops", 0, "model"), ("other", OPUS), ("default", "opus", None))
        self.check(("skills", "used"), ({"onboarding": 1}, {"own": 1}),
                   ({"README.md": 1}, {"memfor:onboarding": 1}))
        self.check(("failedLoops", 0, "program"), usagecards.PROGRAMS + ("other",),
                   ("terraform", None))

    def test_tokens_are_numbers_or_the_word_none(self):
        for way in (("models", OPUS, "tokens"), ("aroundTasks", "tokens"),
                    ("unfinished", "tokens")):
            self.check(way, ("none", {}, {"new": 1}), ("other", None, 5, ["none"], {"all": 1}))

    def test_an_exit_code_is_a_number_or_the_word_other(self):
        self.check(("failedLoops", 0, "exitCode"), (0, 1, 255, "other"),
                   (256, -1, "1", "none", True, 1.0, None))

    def test_at_most_twenty_cards(self):
        card = FULL["failedLoops"][0]
        self.check(("failedLoops",), ([card] * 20, []), ([card] * 21,))

    def test_every_end_of_a_loop(self):
        ends = {"stopped" if word == "unknown" else word for word in fleet.LOOP_OUTCOME_ENUM}
        for word in ends | {"interrupted", "other"}:
            self.passes(with_value(("loops", "ended"), {word: 1}), word)
        self.refuses(with_value(("loops", "ended"), {"unknown": 1}))
        self.check(("failedLoops", 0, "outcome"), ends - {"completed"} | {"interrupted"},
                   ("completed", "unknown"))

    def test_each_number_has_a_limit_of_its_own(self):
        for way, most in ((("memory", "searches"), 10 ** 6),
                          (("loops", "minutes", "total"), 10 ** 6),
                          (("models", OPUS, "tokens", "new"), 10 ** 12),
                          (("startText", "chats", "middle"), 10 ** 7),
                          (("failedLoopsLeftOut",), 10 ** 6)):
            self.check(way, (0, most), (most + 1,))


class CrashTest(MessageTestCase):

    def crash(self, **changed):
        return with_value(("failures", "crashes"), [dict(CRASH, **changed)])

    def test_places_of_our_source(self):
        for place in (
                "ops.metrics.usagefailures:_note_stop",       # a method
                "ops.metrics.usagenotes:look",                # a function in a function
                "ops.fleet.fleetshard:cmd_fleet_emit",
                "ops.sessionparse:<module>",                  # an __init__.py
                "ops.metrics.usagecards:<lambda>",
                "ops.metrics.usagenotes:<genexpr>",
                "ops.metrics.usagenotes:<setcomp>",
                "other"):
            self.passes(self.crash(place=place), place)
        # The package hands this function on, it does not stand in its file.
        self.refuses(self.crash(place="core.config:_read_config_key"))

    def test_places_that_are_not_ours(self):
        for place in ("ops.metrics.usagecards:" + SECRET, SECRET + ":cards", "json:loads",
                      "ops.metrics.usagecards", "ops.metrics.usagecards:cards:cards",
                      "Ops.Metrics.usagecards:cards", "ops/metrics/usagecards:cards",
                      "..agentware_lib.ops.metrics.usagecards:cards", ":cards", ":", "",
                      "ops.metrics.usagecards:<%s>" % SECRET, None, 1, ["other"]):
            self.refuses(self.crash(place=place), place)

    def test_classes_of_python_and_of_ours(self):
        for error in ("KeyError", "OSError", "UnicodeDecodeError", "JSONDecodeError",
                      "TimeoutExpired", "CalledProcessError", "Error", "error", "gaierror",
                      "HTTPError", "ScaffoldError", "_PkgStateError", "other"):
            self.passes(self.crash(error=error), error)

    def test_classes_nobody_knows(self):
        for error in ("ZebrafishError", "IOError", "len", "keyerror", "KeyError()", "",
                      "json.JSONDecodeError", None, 1, ["KeyError"]):
            self.refuses(self.crash(error=error), error)

    def test_what_the_counter_writes_passes(self):
        """The place and the class of a real error, thrown inside our own code."""
        for wrong, error in ((lambda: usageday._moment("no time"), "ValueError"),
                             (lambda: usagecards.program(5), "AttributeError")):
            try:
                wrong()
            except Exception as exc:  # noqa: BLE001 - whichever it is
                written = usagecount._event(None, 1, exc)
            self.assertEqual(written["error"], error)
            self.assertNotEqual(written["place"], "other")
            self.passes(self.crash(place=written["place"], error=error), written)
        self.assertEqual(usagecount._class_name(subprocess.TimeoutExpired), "TimeoutExpired")

    def test_names_that_an_update_took_away_become_other(self):
        """With the version that sends they are unknown, and the day would be lost."""
        gone = [dict(CRASH, place="retrieval.recallcmd:gone", count=2),
                dict(CRASH, place="gone.away:main", count=1),
                dict(CRASH, error="GoneError", count=4),
                dict(CRASH, count=5)]
        summary = {"day": DAY, "complete": True, "memory": {"searches": 1},
                   "failures": {"total": 1, "crashes": gone}}
        before = copy.deepcopy(summary)
        self.refuses(message(summary))
        known = usagemessage.with_known_names(summary)
        self.passes(message(known))
        self.assertEqual(known, dict(before, failures={"total": 1, "crashes": [
            dict(CRASH, count=5), dict(CRASH, error="other", count=4),
            dict(CRASH, place="other", count=3)]}))
        self.assertEqual(summary, before)

    def test_a_day_without_a_crash_stays_as_it_is(self):
        for summary in ({"day": DAY}, {"day": DAY, "failures": {"total": 1}}):
            self.assertEqual(usagemessage.with_known_names(summary), summary)

    def test_the_source_is_read_only_for_a_crash(self):
        without = message(memory={"searches": 1}, failures={"crashes": [
            dict(CRASH, place="other"), dict(CRASH, place="other", error="other")]})
        with mock.patch.object(usagemessage, "_ours", side_effect=AssertionError):
            self.passes(without)


class SourceTest(UsageHomeTestCase):

    def test_what_stands_in_a_package(self):
        for file, text in (
                ("one/__init__.py", "def f():\n    return lambda: 1\n"),
                ("one/two.py", "class A:\n    async def g(self):\n"
                               "        def h(): return [x for x in ()]\n"),
                ("one/words.txt", "def no(): pass\n"),
                ("damaged.py", "def no(:\n")):
            self.write(os.path.join(self.base, "lib", *file.split("/")), text)
        self.assertEqual(usagemessage._names_in(os.path.join(self.base, "lib")), (
            {"one:<module>", "one:f", "one:<lambda>", "one.two:<module>", "one.two:A",
             "one.two:g", "one.two:h", "one.two:<listcomp>"}, {"A"}))


class SizeTest(MessageTestCase):

    def of_size(self, size):
        """A message whose text has exactly `size` bytes."""
        crashes = [dict(CRASH) for _ in range(395)]
        made = message(failures={"crashes": crashes})
        for crash in crashes:
            missing = size - len(json.dumps(made, sort_keys=True))
            crash["count"] = 10 ** max(0, min(5, missing))
        self.assertEqual(len(json.dumps(made, sort_keys=True)), size)
        return made

    def test_32_kb_and_one_byte_more(self):
        self.passes(self.of_size(32 * 1024))
        self.refuses(self.of_size(32 * 1024 + 1), "one byte more")


class DayPasses:
    """A day worked out by hand in one of the files of usageday. Its own bases are below."""

    def test_the_day_passes(self):
        self.a_day()
        day = self.day()
        self.assertIs(usagemessage.allowed(message(day)), True, day)


class LoopDayTest(DayPasses, LoopDayTestCase):
    pass


class ActionDayTest(DayPasses, ActionDayTestCase):
    pass


class JoinedDayTest(DayPasses, JoinedDayTestCase):
    pass


class CardDayTest(DayPasses, CardDayTestCase):
    pass


class EveryFieldTest(CardDayTestCase):
    """A new number of the summary must not be forgotten in the form: then no day at all
    would be sent, and nobody would be told."""

    def kept(self):
        """The summary with the fields that are 0 or empty, which it leaves out."""
        with mock.patch.object(usageday, "_happened", lambda **fields: fields):
            day = self.day()
        if day["plans"]["minutes"] == []:
            day["plans"]["minutes"] = {}
        return day

    def test_every_field_of_the_summary(self):
        empty = self.kept()
        for name in ("memory", "plans", "loops", "skills", "failures"):
            self.assertGreater(len(empty[name]), 5, name)
        self.assertIs(usagemessage.allowed(message(empty)), True, empty)
        self.a_day()
        full = self.kept()
        self.assertTrue(full["models"] and full["failedLoops"] and full["failures"]["crashes"])
        self.assertIs(usagemessage.allowed(message(full)), True, full)

    def test_a_new_number_would_be_noticed(self):
        loops = usageday.usageloops.loops
        with mock.patch.object(usageday.usageloops, "loops",
                               lambda *given: dict(loops(*given), newOne=0)):
            self.assertIs(usagemessage.allowed(message(self.kept())), False)


class EveryWordTest(MessageTestCase):
    """The words that stand inside a function of a sibling and in no list of it."""

    def words(self, function):
        """The words a function can return, those it only compares with left out."""
        tree = ast.parse(textwrap.dedent(inspect.getsource(function)))
        compared = {id(node) for compare in ast.walk(tree)
                    if isinstance(compare, ast.Compare) for node in ast.walk(compare)}
        found = {node.value for back in ast.walk(tree) if isinstance(back, ast.Return)
                 for node in ast.walk(back) if isinstance(node, ast.Constant)
                 and isinstance(node.value, str) and id(node) not in compared}
        self.assertGreater(len(found), 2)
        return found

    def test_all_of_them_are_in_the_form(self):
        for way, found, value in (
                (("plans", "ended"), self.words(usageplans._without_loop)
                 | {"stopped", "finished"}, 1),
                (("failures", "after"), self.words(usagefailures._after), 1),
                (("memory", "stepNotes", OPUS), self.words(usagejoined._furthest), TRIES),
                (("failures", "stoppedBy"), set(usagefailures.STOPS.values()) | {"other"}, 1),
                (("failures", "actions"), set(usagefailures._TOOLS.values())
                 | {"mcp", "other"}, {"other": 1}),
                (("failures", "actions", "read"),
                 {kind for kind, _begins, _example in usagefailures.KINDS} | {"other"}, 1),
                (("memory", "notesSaved"), {"learning", "decision", "preference", "other"}, 1)):
            for word in found:
                self.passes(with_value(way, {word: value}), (way, word))


class NoMemoryTest(UsageHomeTestCase):

    def test_a_crash_before_a_memory_is_set_up(self):
        """The real summary of what belongs to no memory."""
        case = DayTestCase()
        case.setUp()
        self.addCleanup(case.doCleanups)
        case.lines(("10:00:00", "crash", {"place": "cli:main", "error": "KeyError",
                                          "memory": None}))
        day = usageday.summary(DAY, None)
        self.assertEqual(day["failures"]["crashes"][0]["count"], 1)
        self.assertIs(usagemessage.allowed(message(day)), True, day)


if __name__ == "__main__":
    unittest.main()
