"""One run of `./agentware.sh` with the real Claude Code and the real Codex, from the typed
line to its end: it belongs to one memory, and its worker saves there.

Every run here begins in a second engine folder, and the default is another team than the
one it is for: whoever forgets whose run it is saves into the wrong memory. The model is a
stand-in (tests/e2e/fake_model.py). What needs no harness: `test_run_begin.py`.
"""

from tests.e2e.fake_model import FakeModel
from tests.integration._harness_support import HarnessTestCase
from tests.integration._run_support import PLAN, RunTestCase
from tests.unit.core._session_support import Session

import json
import os
import time
import unittest
import uuid

from _ci_gate import leave_to_start_yml as load_tests  # noqa: F401

import agentware_lib.core.config.mysettings as mysettings
import agentware_lib.core.startrecord as startrecord

#: The fields of the two kinds of lines that a run writes about itself, as ever.
USAGE = {"ts", "feature", "stage", "phase", "iteration", "max", "tasks_total",
         "tasks_remaining", "tasks_done_delta", "promise_status", "result", "phase_wall_s",
         "self_heal_count", "gen_ai.operation.name", "gen_ai.system"}
END = {"event", "ts", "feature", "outcome", "iterations_used", "max", "self_heal_count",
       "tasks_total", "tasks_done", "promise_status", "gen_ai.operation.name", "gen_ai.system"}
#: Started by a chat, and it lives on when the chat has ended: the shell between the two
#: goes as soon as the run has begun.
DETACHED = """
import glob, json, os, subprocess, time
before = len(glob.glob(os.environ["STARTS"]))
with open(os.environ["SAID"], "wb") as said:
    subprocess.Popen(json.loads(os.environ["LINE"]), cwd=os.environ["ENGINE"], stdout=said,
                     stdin=subprocess.DEVNULL, stderr=subprocess.STDOUT,
                     start_new_session=os.name != "nt")
until = time.monotonic() + 60
while len(glob.glob(os.environ["STARTS"])) == before and time.monotonic() < until:
    time.sleep(0.05)
"""


class Runs:
    """The same for both programs."""

    def model(self):
        return FakeModel([self.worker()])

    def is_of_ops(self, parent=""):
        """The one run is done, and nothing of it stands anywhere else."""
        self.assertTrue(self.is_done(self.ops), self.steps())
        self.assertEqual(self.of(self.own), self.untouched)
        self.assertEqual(self.of(self.ops + "/logs"), self.logs, "the logs are private")
        run, = self.runs()
        self.assertEqual(
            [run[name] for name in ("TEAM_ID", "HARNESS", "ROLE", "PLAN", "PARENT")],
            ["id-ops", self.harness, "work", PLAN, parent])
        self.assertTrue(os.path.samefile(run["ENGINE"], self.engine))
        self.assertEqual({record["ID"] for _, record in self.steps()}, {run["ID"]})
        self.assertEqual(os.listdir(self.ops + "/fleet"), ["ana.%s.jsonl" % run["ID"]])
        chats = [startrecord.chat(name) for name in os.listdir(startrecord.chats())]
        self.assertEqual({(c["START"], c["TEAM_ID"]) for c in chats}, {(run["ID"], "id-ops")})
        return run

    def test_from_a_plain_terminal_with_every_phase(self):
        """Beside a team whose files are wrong: that stops nobody else (`org lint`)."""
        self.write(self.team("work", "ui", "id-ui", mine=False) + "/fleet/x.jsonl", "{ nope\n")
        self.set_up(self.harness)
        with self.model() as model:
            said = self.run_loop("--team", "ops", env=self.stand_in(model))
        self.assertIn("team ops (you typed it).", said)
        self.assertIn("%s fully complete" % PLAN, said)
        self.is_of_ops()
        self.assertEqual([phase for phase, _ in self.steps()],
                         ["loop-pre"] * 3 + ["loop-main", "loop-post"])
        lines = self.lines_of("id-ops")
        self.assertEqual({frozenset(line) for line in lines if "event" not in line},
                         {frozenset(USAGE)})
        end, = [line for line in lines if line.get("event") == "terminal"]
        self.assertEqual((set(end), end["outcome"], end["tasks_done"]), (END, "completed", 1))

    def test_from_a_chat_that_ends_meanwhile(self):
        """The chat is of ops. Its run is a session of its own."""
        self.set_up(self.harness)
        chat = Session(self)
        above = startrecord.write(self.given(
            ENGINE=self.engine, HARNESS=self.harness, PROGRAM=self.program[0]), pid=chat.pid)
        said, last = os.path.join(self.tmp, "said.txt"), "fully complete"
        with self.model() as model:
            chat.run(DETACHED, dict(
                startrecord.handover(above), **dict(
                    self.stand_in(model), SAID=said, ENGINE=self.engine,
                    STARTS=os.path.join(startrecord.starts(), "*.env"),
                    LINE=json.dumps(self.line("--skip-pre", "--skip-post")))))
            chat.end()
            deadline = time.monotonic() + 180
            while last not in self.read(said) and "Error" not in self.read(said) \
                    and time.monotonic() < deadline:
                time.sleep(0.5)
        self.assertIn(last, self.read(said))
        self.is_of_ops(parent=above["ID"])

    def test_from_an_old_chat_of_another_team(self):
        """It was opened before there were records: only its marks and variables are here."""
        self.set_up("codex" if self.harness == "claude" else "claude", self.harness)
        marks = {"claude": {"CLAUDECODE": "1", "CLAUDE_CODE_SESSION_ID": str(uuid.uuid4())},
                 "codex": {"CODEX_THREAD_ID": str(uuid.uuid4())}}[self.harness]
        with self.model() as model:
            self.run_loop("--skip-pre", "--skip-post", env=dict(
                self.stand_in(model), AGENTWARE_ORG_ROOT=self.work, AGENTWARE_TEAM="ops",
                **marks))
        self.is_of_ops()

    def test_running_run_goes_on(self):
        """R20: begun before there were settings, and somebody types `memfor setup` during
        its one task. It ends in its old memory."""
        self.set_up(self.harness)
        os.rename(mysettings.path(), self.later)
        self.write(self.home + "/.agentware/config.env",
                   "AGENTWARE_ORG_ROOT=%s\nAGENTWARE_TEAM=ops\n" % self.work)
        with self.model() as model:
            self.run_loop("--skip-pre", "--skip-post", env=dict(
                self.stand_in(model), AGENTWARE_CLI=self.harness))
        self.assertTrue(os.path.exists(mysettings.path()))
        self.assertTrue(self.is_done(self.ops))
        self.assertEqual(self.of(self.own), self.untouched)
        self.assertEqual((self.steps(), self.runs()), ([("loop-main", None)], []))


class ClaudeCodeTest(Runs, RunTestCase):
    harness = "claude"

    def stand_in(self, model):
        return model.claude_env()

    def test_hooks_switched_off(self):
        """H6. In the file of the person it is seen before the start; wherever else it
        stands, the first call shows it. Nothing can be saved then, so no task is done."""
        del self.settings["repositories"]["home"]       # with one memory nothing forces them on
        self.settings["default"] = {}
        self.set_up("claude")
        off = json.dumps({"disableAllHooks": True})
        path = self.write(self.home + "/.claude/settings.json", off)
        with self.model() as model:
            said = self.run_loop(env=self.stand_in(model), code=125)
            self.assertIn("did not run in Claude Code. No task was started.\n", said)
            self.nothing_began(self.ops)
            self.assertEqual(model.requests, [])
            os.remove(path)
            self.write(self.engine + "/.claude/settings.json", off)
            said = self.run_loop(env=self.stand_in(model), code=125)
            self.assertIn("did not run in Claude Code. No task was started.\n", said)
            self.assertEqual([phase for phase, _ in self.steps()], ["loop-pre"])
            said = self.run_loop("--skip-pre", env=self.stand_in(model), code=125)
            self.assertIn("The run ends after this step. No note of it was saved.\n", said)
            self.assertEqual([phase for phase, _ in self.steps()], ["loop-pre", "loop-main"])

    def test_a_task_for_the_other_program(self):
        """`[model: codex:…]` in the plan. That step has a record of its own in the same
        run: under the one of Claude Code its save would be refused."""
        other = type("Codex", (HarnessTestCase,), {"harness": "codex"})
        other.setUpClass()
        self.set_up("claude")
        self.settings["harnesses"]["codex"] = {"program": other.program[0]}
        self.save_settings()
        plan = "%s/work/%s/plan.md" % (self.ops, PLAN)
        self.write(plan, self.read(plan).replace("**1** ", "**1** [model: codex:gpt-5.4] "))
        with FakeModel([self.worker("codex")]) as model:
            self.write(self.home + "/.codex/config.toml", model.codex_toml())
            self.run_loop("--team", "ops", "--skip-pre", "--skip-post", env={
                "CODEX_HOME": self.home + "/.codex"})
        self.assertTrue(self.is_done(self.ops))
        (_, step), = self.steps()
        run, = [one for one in self.runs() if not one["PARENT"]]
        self.assertEqual((run["HARNESS"], step["HARNESS"], step["PARENT"], step["PLAN"]),
                         ("claude", "codex", run["ID"], PLAN))


class CodexTest(Runs, RunTestCase):
    harness = "codex"

    def stand_in(self, model):
        self.write(self.home + "/.codex/config.toml", model.codex_toml())
        return {"CODEX_HOME": self.home + "/.codex"} if os.name == "nt" else {}


if __name__ == "__main__":
    unittest.main()
