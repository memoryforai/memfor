"""Owning unit file for `agentware_lib.ops.metrics.usagejoined` (R-MOD-06).

The numbers that need two of the other parts at once, read from made-up logs through the
one walk of `usagechats.chats()` and from made-up lines of the counter.
"""

import datetime
import os
import unittest

from tests.unit.ops._loops_support import A, B, KEY, LoopsTestCase
from tests.unit.ops.test_usagechats import (
    HAIKU, OPUS, answer, moment, prompts, reviews, user)
from tests.unit.ops.test_usagefailures import DAY, NEXT, call, result, said
from tests.unit.ops.test_usagenotes import (
    CREATED, KB, NEW, OLD, SHIPPED, SKILL, NotesTestCase, answered, printed)

import agentware_lib.ops.metrics.usagechats as usagechats  # noqa: E402
import agentware_lib.ops.metrics.usagecount as usagecount  # noqa: E402
import agentware_lib.ops.metrics.usagefailures as usagefailures  # noqa: E402
import agentware_lib.ops.metrics.usagejoined as usagejoined  # noqa: E402
import agentware_lib.ops.metrics.usageloops as usageloops  # noqa: E402
import agentware_lib.ops.metrics.usagenotes as usagenotes  # noqa: E402

SAVED = "08:00:00"
SEARCH = "scripts/agentware recall x"
#: What a chat of a step can do: the command and its answer.
DID = {"opened": ("cat " + KB + OLD, "x"), "main": ("cat " + KB + "MAIN.md", "x"),
       "shown": (SEARCH, answered(OLD)), "searched": (SEARCH, printed()),
       "ls": ("ls", "x"), "skill": ("cat " + SKILL, "x"),
       "own": ("cat /x/skills/secret/SKILL.md", "x")}


def later(day, days):
    return (datetime.date.fromisoformat(day) + datetime.timedelta(days=days)).isoformat()


class LoopNotesTestCase(NotesTestCase):

    def saved(self, *notes, day=DAY, since="2026-12-01T00:00:00"):
        """(saved, opened later) on `day`; each note is (when its line was written, path)."""
        events = [{"e": "loop-note", "t": moment(when), "note": "print of " + path}
                  for when, path in notes]
        events.append({"e": "search", "t": moment(SAVED)})
        found = usagejoined.loop_notes(events, self.read(day=day, since=since),
                                       "print of ".__add__, moment(since), day)
        self.assertEqual(sorted(found), ["loopLearnings", "loopLearningsOpened"])
        return found["loopLearnings"], found["loopLearningsOpened"]

    def opens(self, chat, begun, opened, path=OLD, first="Hello"):
        """A chat that begins at one time and opens a note at another one."""
        self.log(user(first, begun), call("a", opened, command="cat " + KB + path),
                 result("a", opened), chat=chat)


class LoopNotesTest(LoopNotesTestCase):

    def test_the_module_publishes_its_docstring_labels(self):
        for label in ("Owns:", "Does NOT own:", "Layer deps:"):
            self.assertIn(label, usagejoined.__doc__)

    def test_nothing_at_all(self):
        self.assertEqual(self.saved(), (0, 0))

    def test_only_the_notes_of_the_day_were_saved_on_it(self):
        notes = (("2026-12-28T23:59:59", OLD), (SAVED, NEW), ("09:00:00", "learnings/x.md"))
        self.assertEqual(self.saved(*notes), (2, 0))
        self.assertEqual(self.saved(*notes, day="2026-12-28"), (1, 0))

    def test_opened_in_a_later_chat(self):
        self.opens("later", "09:00:00", "09:01:00")
        self.assertEqual(self.saved((SAVED, OLD)), (1, 1))

    def test_opened_by_a_chat_that_began_before(self):
        """The one that saved it, or another one: it can know the note from there."""
        self.opens("before", "07:59:59", "09:01:00")
        self.assertEqual(self.saved((SAVED, OLD)), (1, 0))

    def test_opened_in_two_later_chats_counts_once_on_the_first_day(self):
        self.opens("one", "2026-12-28T09:00:00", "2026-12-28T09:01:00")
        self.opens("two", "09:00:00", "09:01:00")
        note = ("2026-12-28T08:00:00", OLD)
        self.assertEqual(self.saved(note, day="2026-12-28"), (1, 1))
        self.assertEqual(self.saved(note), (0, 0))
        self.opens("one", "10:00:00", "10:01:00")
        self.assertEqual(self.saved(note), (0, 1))

    def test_the_chat_that_began_first_need_not_be_the_first_to_open_it(self):
        self.opens("long", "2026-12-28T09:00:00", "09:00:00")
        self.opens("short", "2026-12-28T10:00:00", "2026-12-28T10:01:00")
        self.assertEqual(self.saved(("2026-12-28T08:00:00", OLD)), (0, 0))

    def test_opened_after_the_day(self):
        self.opens("later", "09:00:00", NEXT + "T00:00:00")
        self.assertEqual(self.saved((SAVED, OLD)), (1, 0))
        self.assertEqual(self.saved((SAVED, OLD), day=NEXT), (0, 1))

    def test_a_note_that_no_loop_saved(self):
        self.opens("later", "09:00:00", "09:01:00", path=NEW)
        self.assertEqual(self.saved((SAVED, OLD)), (1, 0))

    def test_a_step_of_a_loop_counts_and_a_review_does_not(self):
        self.opens("later", "09:00:00", "09:01:00", first=reviews()[0])
        self.assertEqual(self.saved((SAVED, OLD)), (1, 0))
        self.opens("later", "09:00:00", "09:01:00", first=prompts()["MAIN_PROMPT"])
        self.assertEqual(self.saved((SAVED, OLD)), (1, 1))

    def test_a_line_is_good_for_35_days(self):
        """As long as the counter keeps it, and not longer if a file was left lying."""
        self.assertEqual(usagecount.KEEP_DAYS, 35)
        self.opens("later", "09:00:00", "09:01:00")
        for days, opened in ((35, 1), (36, 0)):
            when = later(DAY, -days) + "T08:00:00"
            self.assertEqual(self.saved((when, OLD), since="2026-11-01T00:00:00"),
                             (0, opened), days)

    def test_deleted_and_saved_again_is_one_note(self):
        self.opens("later", "08:30:00", "09:01:00")
        self.assertEqual(self.saved((SAVED, OLD), ("08:45:00", OLD)), (1, 1))

    def test_two_notes_in_one_chat(self):
        self.log(user("Hello", "09:00:00"),
                 call("a", "09:01:00", command="cat %s %s" % (KB + OLD, KB + NEW)),
                 result("a", "09:01:01"))
        self.assertEqual(self.saved((SAVED, OLD), (SAVED, NEW)), (2, 2))


class OlderChatsTest(LoopNotesTestCase):
    """Which notes an older chat, that the walk did not read, can have opened first."""

    def asked(self, *notes, oldest="2026-12-28T00:00:00", day=DAY):
        events = [{"e": "loop-note", "t": moment(when), "note": "print of " + path}
                  for when, path in notes]
        since = moment("2026-12-01T00:00:00")
        return usagejoined.to_look_up(events, self.read(day=day), "print of ".__add__,
                                      since, day, moment(oldest))

    def test_a_note_opened_today_whose_line_is_from_before_the_walk(self):
        self.opens("later", "09:00:00", "09:01:00")
        when = "2026-12-27T23:59:59"
        self.assertEqual(self.asked((when, OLD), ("2026-12-02T08:00:00", NEW)),
                         ({"old.md"}, moment(when)))
        self.assertEqual(self.asked(("2026-12-28T00:00:00", OLD)), (set(), None))

    def test_the_time_is_that_of_the_oldest_line(self):
        self.opens("one", "09:00:00", "09:01:00")
        self.opens("two", "09:00:00", "09:02:00", path=NEW)
        self.assertEqual(
            self.asked(("2026-12-20T08:00:00", OLD), ("2026-12-10T08:00:00", NEW)),
            ({"old.md", "new.md"}, moment("2026-12-10T08:00:00")))

    def test_not_if_nothing_was_opened_today_for_the_first_time(self):
        note = ("2026-12-20T08:00:00", OLD)
        self.assertEqual(self.asked(note), (set(), None))
        self.opens("later", "2026-12-28T09:00:00", "2026-12-28T09:01:00")
        self.opens("again", "09:00:00", "09:01:00")
        self.assertEqual(self.asked(note), (set(), None))


class TriesTestCase(LoopsTestCase):
    """One loop of plan A that began at 10:00, with the logs of its chats."""

    def setUp(self):
        super().setUp()
        self.numbers = 0
        self.start("10:00:00")

    def did(self, begun, ended, *did, plan=A, prompt="MAIN_PROMPT", model=OPUS, new=1,
            helper=()):
        """The log of a chat from `begun` to `ended`, and of a helper of it."""
        self.numbers += 1

        def actions(did):
            return [text for number, what in enumerate(did) for text in (
                call("%s-%d" % (what, number), ended, command=DID[what][0]),
                result("%s-%d" % (what, number), ended, DID[what][1]))]

        logs = {"main.jsonl": [user(prompts("/x/work/" + plan)[prompt], begun),
                               answer("a", begun, model, new=new), *actions(did),
                               said(ended)]}
        if helper:
            logs[os.path.join("subagents", "h.jsonl")] = actions(helper)
        for name, lines in logs.items():
            path = self.write(os.path.join(
                self.kdir, "logs", "sessions", "chat-%d" % self.numbers, name),
                "".join(line + "\n" for line in lines))
            os.utime(path, (moment("2027-01-01T00:00:00").timestamp(),) * 2)

    def tried(self, hour, *did, done=0, delta=0, plan=A, **chat):
        """A step of the first half of an hour, and its chat."""
        self.step("%d:30:00" % hour, plan=plan, seconds=1790, done=done, delta=delta)
        self.did("%d:00:15" % hour, "%d:29:55" % hour, *did, plan=plan, **chat)

    def joined(self, what, day=DAY):
        until = moment(day + "T00:00:00") + datetime.timedelta(days=1)
        collector = usagefailures.Collector(usagenotes.looker(
            dict(CREATED, **{"MAIN.md": "2026-12-01"}), SHIPPED))
        chats = usagechats.chats(self.kdir, self.since, until, collector)
        self.loop_runs = usageloops.runs(self.kdir, self.starts, self.since, until, KEY,
                                         chats)
        return what(self.loop_runs, collector.chats, self.since, day)

    def notes(self, day=DAY):
        return self.joined(usagejoined.step_notes, day)

    def skills(self, day=DAY):
        """(tasks, at the first try, their new tokens) with a skill, and without one."""
        found = self.joined(usagejoined.tasks_by_skill, day)
        self.assertEqual(list(found), ["tasksWith", "tasksWithout"])
        return tuple(row and (row["done"], row.get("firstTry", 0), row["tokens"]["new"])
                     for row in found.values())


class StepNotesTest(TriesTestCase):

    def word(self, *did, **more):
        """The one word for a try that did all of this."""
        self.tried(10, *did, done=1, delta=1, **more)
        [(word, count)] = self.notes()[OPUS].items()
        self.assertEqual(count, {"tries": 1, "finished": 1})
        return word

    def test_nothing_happened(self):
        self.assertEqual(self.notes(), {})

    def test_each_of_the_four_words(self):
        for hour, did in enumerate(("opened", "shown", "searched", "ls"), 10):
            self.tried(hour, did, done=hour - 9, delta=1)
        one = {"tries": 1, "finished": 1}
        self.assertEqual(self.notes(), {OPUS: {
            "opened": one, "shown": one, "searched": one, "none": one}})

    def test_a_chat_without_any_action(self):
        self.assertEqual(self.word(), "none")

    def test_the_furthest_one_counts(self):
        self.assertEqual(self.word("ls", "opened", "shown", "searched"), "opened")

    def test_one_search_that_found_something_is_enough(self):
        self.assertEqual(self.word("searched", "shown", "searched"), "shown")

    def test_everybody_gets_main_md_so_it_does_not_count(self):
        self.assertEqual(self.word("main"), "none")

    def test_main_md_beside_a_search(self):
        self.assertEqual(self.word("main", "searched"), "searched")

    def test_a_skill_is_no_note(self):
        self.assertEqual(self.word("skill"), "none")

    def test_what_a_helper_did_counts(self):
        self.assertEqual(self.word("searched", helper=["opened"]), "opened")

    def test_a_step_with_two_chats(self):
        self.did("10:00:10", "10:09:00", "opened")
        self.assertEqual(self.word("searched"), "opened")

    def test_a_step_that_went_on_with_another_model(self):
        self.did("10:00:10", "10:09:00", "opened", model=HAIKU)
        self.step("10:30:00", seconds=1790, done=1, delta=1)
        self.did("10:10:00", "10:29:55", "ls")
        self.assertEqual(self.notes(), {OPUS: {"opened": {"tries": 1, "finished": 1}}})

    def test_a_try_without_a_chat_is_left_out(self):
        self.step("10:30:00", seconds=1790, done=1, delta=1)
        self.tried(11, "shown", done=2, delta=1)
        self.assertEqual(self.notes(), {OPUS: {"shown": {"tries": 1, "finished": 1}}})

    def test_a_failed_try_and_two_models(self):
        self.tried(10, "searched", model=HAIKU)
        self.tried(11, "searched", model=HAIKU, done=1, delta=1)
        self.tried(12, "opened", done=2, delta=1)
        self.assertEqual(self.notes(), {
            HAIKU: {"searched": {"tries": 2, "finished": 1}},
            OPUS: {"opened": {"tries": 1, "finished": 1}}})

    def test_a_try_that_finished_two_tasks_is_one(self):
        self.tried(10, "opened", done=2, delta=2)
        self.assertEqual(self.notes(), {OPUS: {"opened": {"tries": 1, "finished": 1}}})

    def test_a_lost_step_counts_when_the_loop_is_over(self):
        self.did("10:00:15", "10:20:00", "opened")
        self.assertEqual(self.notes(), {})
        self.end("10:20:05", "blocked_on_ambiguity")
        self.assertEqual(self.notes(), {OPUS: {"opened": {"tries": 1}}})

    def test_steps_around_the_tasks_and_empty_ones(self):
        self.did("10:00:15", "10:09:55", "opened", prompt="PRE_PROMPT")
        self.step("10:10:00", part="pre", seconds=590)
        self.tried(11, "ls", done=1, delta=1)
        self.did("12:00:15", "12:29:55", "opened", prompt="PROMOTE_PROMPT")
        self.step("12:30:00", seconds=1790, done=1, heals=1)
        self.step("12:31:00", seconds=5, done=1)
        self.did("13:00:15", "13:09:55", "opened", prompt="POST_PROMPT")
        self.step("13:10:00", part="post", seconds=590, done=1)
        self.end("13:11:00")
        self.assertEqual(self.notes(), {OPUS: {"none": {"tries": 1, "finished": 1}}})

    def test_the_day_is_that_of_the_task_or_of_the_end(self):
        self.tried(23, "opened")
        self.did(NEXT + "T00:00:15", NEXT + "T00:09:55", "shown")
        self.step(NEXT + "T00:10:00", seconds=590, done=1, delta=1)
        self.did(NEXT + "T00:10:15", NEXT + "T00:19:55", "searched")
        self.step(NEXT + "T00:20:00", seconds=590, done=1)
        self.assertEqual(self.notes(), {})
        done = {"opened": {"tries": 1}, "shown": {"tries": 1, "finished": 1}}
        self.assertEqual(self.notes(NEXT), {OPUS: done})
        self.end("2026-12-31T00:00:00")
        self.assertEqual(self.notes(NEXT), {OPUS: done})
        self.assertEqual(self.notes("2026-12-31"), {OPUS: {"searched": {"tries": 1}}})
        self.assertEqual(self.notes("2027-01-01"), {})

    def test_two_chats_that_begin_at_the_same_moment(self):
        """The chats of the steps and those with the actions have only the name of their
        folder in common that is surely another one for each."""
        self.start("10:00:00", B)
        self.tried(10, "opened", done=1, delta=1)
        self.tried(10, "ls", plan=B, model=HAIKU, done=1, delta=1)
        one = {"tries": 1, "finished": 1}
        self.assertEqual(self.notes(), {OPUS: {"opened": one}, HAIKU: {"none": one}})


class TasksBySkillTest(TriesTestCase):

    def test_nothing_happened(self):
        self.assertEqual(self.skills(), ({}, {}))

    def test_a_skill_in_the_second_of_three_tries(self):
        self.tried(10, "ls", new=1)
        self.tried(11, "skill", new=2, model=HAIKU)
        self.tried(12, "ls", new=4, done=1, delta=1)
        self.tried(13, "opened", new=8, done=2, delta=1)
        self.assertEqual(self.skills(), ((1, 0, 7), (1, 1, 8)))

    def test_a_skill_of_somebody_else_and_one_of_a_helper(self):
        self.tried(10, "own", new=1, done=1, delta=1)
        self.tried(11, "ls", new=2, done=2, delta=1, helper=["skill"])
        self.assertEqual(self.skills(), ((2, 2, 3), {}))

    def test_two_tasks_in_one_step(self):
        self.tried(10, "skill", new=5, done=2, delta=2)
        self.assertEqual(self.skills(), ((2, 2, 5), {}))

    def test_tasks_without_any_chat_are_in_neither_group(self):
        self.step("10:30:00", seconds=1790, done=1, delta=1)
        self.tried(11, "skill", done=2, delta=1)
        self.assertEqual(self.skills(), ((1, 1, 1), {}))

    def test_one_try_with_a_chat_is_enough(self):
        self.tried(10, "skill", new=5)
        self.step("10:32:00", seconds=100, done=1, delta=1)
        self.assertEqual(self.skills(), ((1, 0, 5), {}))

    def test_what_had_no_result_is_no_task(self):
        self.tried(10, "skill")
        self.did("11:00:15", "11:20:00", "skill")
        self.end("11:20:05", "blocked_on_ambiguity")
        self.assertEqual(self.skills(), ({}, {}))

    def test_the_day_is_that_of_the_task(self):
        self.tried(23, "skill", new=5)
        self.did(NEXT + "T00:00:15", NEXT + "T00:09:55", "ls", new=7)
        self.step(NEXT + "T00:10:00", seconds=590, done=1, delta=1)
        self.assertEqual(self.skills(), ({}, {}))
        self.assertEqual(self.skills(NEXT), ((1, 0, 12), {}))
        self.assertEqual(self.skills("2026-12-31"), ({}, {}))

    def test_both_groups_together_are_all_tasks_and_their_tokens(self):
        for hour, did, done, delta in (
                (10, "skill", 0, 0), (11, "ls", 1, 1), (12, "own", 2, 1),
                (13, "opened", 2, 0), (14, "ls", 3, 1), (15, "ls", 4, 1)):
            self.tried(hour, did, new=2 ** hour, model=(OPUS, HAIKU)[hour % 2],
                       done=done, delta=delta)
        groups = self.joined(usagejoined.tasks_by_skill).values()
        models = usageloops.models(self.loop_runs, DAY).values()
        self.assertTrue(all(groups))
        for name in ("done", "firstTry"):
            self.assertEqual(sum(row.get(name, 0) for row in groups),
                             sum(row[name] for row in models))
        for kind in ("new", "cached", "written"):
            self.assertEqual(sum(row["tokens"][kind] for row in groups),
                             sum(row["tokens"].get(kind, 0) for row in models))


if __name__ == "__main__":
    unittest.main()
