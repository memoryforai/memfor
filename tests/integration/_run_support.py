"""A run of `./agentware.sh` on a computer with several memories, for test_run_*.py.

The computer is the one of `_harness_support`: my team ops in the repository work. The
default is another one, own in the repository home, so a run that forgets whose it is
ends there. The engine is a copy of this clone, in a folder with a space.
"""

from tests._paths import REPO_ROOT
from tests.integration._harness_support import HarnessTestCase
from tests.integration._two_clones_support import BASH
from tests.integration.test_harness_present import LIMIT

import json
import os
import shutil
import subprocess
import sys

import agentware_lib.core.config.mysettings as mysettings
import agentware_lib.core.startrecord as startrecord

PLAN = "261201-pot"
#: What a worker does in one step: it writes down that it ran, and in the main phase a note,
#: the worklog and the mark in the plan. It also asks for a note of the other team.
WORK = """
import os, subprocess, sys
plan, ran = sys.argv[1:]
later = os.path.expanduser("~/.memfor/settings.json.later")  # not named to the shell
def agentware(*words):
    return subprocess.run([sys.executable, "scripts/agentware", *words],
                          stdout=subprocess.PIPE, encoding="utf-8")
stage, refused = os.environ["AGENTWARE_STAGE"], 0
if os.path.exists(later):       # somebody types `memfor setup` now
    os.rename(later, later[:-len(".later")])
elif stage == "loop-main":
    refused = agentware("recall", "kettle", "--team", "own").returncode
with open(ran, "a", encoding="utf-8") as f:
    f.write("%s %s %s\\n" % (stage, refused, os.environ.get("MEMFOR_START", "")))
if stage != "loop-main":
    sys.exit()
memory = agentware("config", "--knowledge-dir-only").stdout.strip()
done = agentware("learn", "--topic", "kettle", "--summary", "s", "--tags", "a", "--content",
                 "the pot is hot")
folder = os.path.join(memory, "work", plan)
with open(folder + "/worklog.md", "a", encoding="utf-8") as f:
    f.write("The note is saved.\\n")
with open(folder + "/plan.md", encoding="utf-8") as f:
    text = f.read()
with open(folder + "/plan.md", "w", encoding="utf-8", newline="\\n") as f:
    f.write(text.replace("\\u2b1c", "\\u2705", 1))
sys.exit(done.returncode)
"""
#: The least that `plan lint --strict` accepts.
PLAN_MD = """# Plan: pot

Status: ready

## Goal

A hot pot.

## Target packages

- %s

## Tasks

- \u2b1c **1** [e2e] Boil it, and save a note with `learn`.
  *Verify:* it is hot.

## Acceptance criteria

- [ ] hot

<promise>TASK_COMPLETE</promise>
"""


class RunTestCase(HarnessTestCase):
    """`self.run_loop(…)` types one line; what the model got is in its answer."""

    def setUp(self):
        super().setUp()
        engine = os.path.join(self.tmp, "engine 2")
        os.rename(self.engine, engine)
        self.engine = engine
        shutil.copy(os.path.join(REPO_ROOT, "agentware.sh"), engine)
        self.work_py = self.write(os.path.join(self.tmp, "work.py"), WORK)
        self.ran = os.path.join(self.tmp, "ran.txt")
        self.later = mysettings.path() + ".later"
        self.own = self.team("home", "own", "id-own")
        self.settings["harnesses"] = {}
        self.settings["default"] = {"team_id": "id-own"}
        for folder in (self.ops, self.own):
            self.ready(folder)
        self.untouched, self.logs = self.of(self.own), self.of(self.ops + "/logs")

    def registry(self, root, rows):
        self.write(root + "/teams/registry.json", json.dumps({
            "version": 1, "members": rows,
            "teams": [{"name": name} for name in sorted({row["team"] for row in rows})]}))

    def set_up(self, *harnesses):
        """These programs are set up, the first one is the default."""
        for name in harnesses:
            self.settings["harnesses"][name] = {"program": self.program_of(name)}
        self.settings["default"]["harness"] = harnesses[0]
        self.save_settings()

    def program_of(self, name):
        return self.program[0] if name == self.harness else self.write(
            os.path.join(self.tmp, "bin", name), "")

    def ready(self, memory):
        """A memory with a plan of one open task."""
        self.write(memory + "/.initialized", "\n")
        self.write("%s/work/%s/plan.md" % (memory, PLAN), PLAN_MD % self.shop)
        env = {k: v for k, v in os.environ.items() if not k.startswith("AGENTWARE_")}
        for words in (("migrate", "--apply"), ("index", "rebuild")):
            subprocess.run([sys.executable, os.path.join(REPO_ROOT, "scripts", "agentware"),
                            *words], env=dict(env, AGENTWARE_KNOWLEDGE_DIR=memory),
                           stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, check=False)

    def of(self, top):
        """{file: its text} below this folder."""
        return {path: self.read(path) for folder, _, names in os.walk(top)
                for path in (os.path.join(folder, name) for name in names)}

    def worker(self, harness=None):
        """The one step of the stand-in model."""
        call = "& " if os.name == "nt" and (harness or self.harness) == "codex" else ""
        words = [path.replace(os.sep, "/") for path in (sys.executable, self.work_py)] + [
            PLAN, self.ran.replace(os.sep, "/")]
        return "shell", call + " ".join("'%s'" % word for word in words)

    def steps(self):
        """[(phase, the record)] of every step in which the worker ran. The other team was
        closed to it, if the run has a record."""
        lines = self.read(self.ran).splitlines() if os.path.exists(self.ran) else []
        out = []
        for phase, refused, path in (line.split(" ", 2) for line in lines):
            self.assertEqual(refused, "125" if path and phase == "loop-main" else "0")
            out.append((phase, startrecord.read(path) if path else None))
        return out

    def line(self, *options):
        return [BASH, "./agentware.sh", PLAN, "--no-stream"] + list(options)

    def run_loop(self, *options, env=None, code=0, start=subprocess.run):
        """All that the loop says. `env`: over that of this test."""
        ran = start(self.line(*options), cwd=self.engine, env=dict(os.environ, **(env or {})),
                    stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT, timeout=3 * LIMIT)
        said = ran.stdout.decode("utf-8", "replace").replace("\r\n", "\n")
        self.assertEqual(ran.returncode, code, said[-5000:])
        return said

    def runs(self):
        return [r for r in startrecord.records() if r["KIND"] == "run"]

    def nothing_began(self, memory):
        """No record of a run, no folder of a run, no worker."""
        self.assertEqual(self.runs(), [])
        self.assertFalse(os.path.exists("%s/work/%s/.loop" % (memory, PLAN)))
        self.assertEqual(self.steps(), [])

    def is_done(self, memory):
        """The worker has closed the task of this memory and saved its one note there."""
        note = memory + "/learnings/kettle.md"
        plan = self.read("%s/work/%s/plan.md" % (memory, PLAN))
        return "\u2705 **1**" in plan and os.path.exists(note) \
            and "the pot is hot" in self.read(note)

    def lines_of(self, number):
        """The lines about runs in the private log of a team."""
        path = self.private(number) + "/logs/metrics.jsonl"
        with open(path, encoding="utf-8") as f:
            return [json.loads(line) for line in f]


__all__ = ["PLAN", "RunTestCase"]
