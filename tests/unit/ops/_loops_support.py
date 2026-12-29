"""Shared base for the tests of usageloops: a made-up memory with two plans.

Underscore-prefixed so `unittest discover` never collects it. It writes the lines of a
`logs/metrics.jsonl`, and hands over starts and chats the way their owners do.
"""

import datetime
import json
import os

from tests.unit.ops._usage_support import UsageHomeTestCase

import agentware_lib.ops.metrics.usagechats as usagechats  # noqa: E402
import agentware_lib.ops.metrics.usagecount as usagecount  # noqa: E402
import agentware_lib.ops.metrics.usageloops as usageloops  # noqa: E402
import agentware_lib.ops.sessionparse as sessionparse  # noqa: E402

DAY, NEXT = "2026-12-29", "2026-12-30"
KEY = "ab" * 32
A, B = "290101-a", "290101-b"


def moment(text):
    """`2026-12-29T10:00:00`; without a day it is DAY."""
    text = text if "T" in text else "%sT%s" % (DAY, text)
    return datetime.datetime.strptime(text, "%Y-%m-%dT%H:%M:%S").replace(
        tzinfo=datetime.timezone.utc)


def stamp(text):
    return moment(text).strftime("%Y-%m-%dT%H:%M:%SZ")


class LoopsTestCase(UsageHomeTestCase):
    """A memory with two plans, switched on since 1 December."""

    def setUp(self):
        super().setUp()
        self.kdir = os.path.join(self.base, "kb")
        self.log = os.path.join(self.kdir, "logs", "metrics.jsonl")
        self.since = moment("2026-12-01T08:00:00")
        self.starts, self.chats = [], []
        for plan in (A, B):
            self.write(self.plan_path(plan), "# Plan\n")

    def plan_path(self, plan, kdir=None):
        return os.path.join(kdir or self.kdir, "work", plan, "plan.md")

    def start(self, when, plan=A, kdir=None):
        """The line `loop-start` as the summary of a day hands it over."""
        self.starts.append({
            "e": "loop-start", "t": moment(when),
            "plan": usagecount._fingerprint(self.plan_path(plan, kdir), KEY)})

    def raw(self, text):
        os.makedirs(os.path.dirname(self.log), exist_ok=True)
        with open(self.log, "a", encoding="utf-8", newline="\n") as f:
            f.write(text + "\n")

    def empty_log(self):
        """The reader remembers a log by its time and size. A real one only grows, but
        here the next one can be as long as the last and written in the same moment."""
        self.write(self.log, "")
        sessionparse._reset_read_cache()

    def step(self, when, plan=A, part="main", seconds=60, done=0, total=9, delta=0,
             heals=0, **other):
        """The line of a step. `done` and `total` are the tasks of the plan after it."""
        self.raw(json.dumps(dict({
            "ts": stamp(when), "feature": plan, "phase": part, "stage": "loop-" + part,
            "phase_wall_s": seconds, "tasks_total": total,
            "tasks_remaining": total - done, "tasks_done_delta": delta,
            "self_heal_count": heals}, **other)))

    def chat(self, *times, plan=A, part="main", promotes=False, model="m", tokens=None,
             start_text=1):
        """A chat with a line at each of `times`, as usagechats hands it over. `tokens`
        is {model: input}; without it the chat used 1, by `model`."""
        self.chats.append(usagechats.Chat(
            part, promotes, plan if part in ("pre", "main", "post") else None,
            [moment(when) for when in times], model,
            {name: {"new": number, "cached": 10 * number, "written": 1}
             for name, number in (tokens or {model: 1}).items()}, start_text))

    def later(self, seconds):
        """Move the last chat, also by less than a second."""
        chat = self.chats[-1]
        self.chats[-1] = chat._replace(times=[
            at + datetime.timedelta(seconds=seconds) for at in chat.times])

    def end(self, when, outcome="completed", plan=A):
        self.raw(json.dumps({"event": "terminal", "ts": stamp(when), "feature": plan,
                             "outcome": outcome}))

    def found(self, until=NEXT + "T00:00:00"):
        return usageloops.runs(self.kdir, self.starts, self.since, moment(until), KEY,
                               self.chats)

    def runs(self, until=NEXT + "T00:00:00"):
        """(start, end, outcome) of each run, as text."""
        return [tuple(value.strftime("%dT%H:%M:%S") if hasattr(value, "strftime")
                      else value for value in (run.start, run.end, run.outcome))
                for run in self.found(until)]

    def loops(self, day=DAY, until=None):
        midnight = moment(day + "T00:00:00") + datetime.timedelta(days=1)
        return usageloops.loops(
            usageloops.runs(self.kdir, self.starts, self.since,
                            moment(until) if until else midnight, KEY), day)
