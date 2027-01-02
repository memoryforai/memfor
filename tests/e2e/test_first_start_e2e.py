"""An empty computer, up to the first saved note and further, as somebody goes who has never
heard of memfor.

The person clones the repository as README.md says, types the lines of docs/GUIDE.md and
those that memfor prints, and answers what is asked. The programs are the real Claude Code
and the real Codex, each alone on the PATH, with a stand-in model; nothing but 127.0.0.1
can be reached. `_stranger_support` looks at each word that memfor says on the way: every
line can be typed where the person stands, and with one memory nobody reads "team", "flat",
"repository" or "handle".

First there is one memory, up to a run that is done. Then a second team: two chats at the
same moment, the refusal inside a session, the way back.
"""

from tests.e2e._stranger_support import (ENGINE, NT, Stranger, copy_of_this, guide,
                                         lines_of, pty)
from tests.e2e.fake_model import FakeModel
from tests.integration._harness_support import real_program
from tests.integration.test_harness_present import LIMIT
from tests._paths import REPO_ROOT

import json
import os
import re
import sys
import tempfile
import unittest

from _ci_gate import leave_to_start_yml as load_tests  # noqa: F401

FIRST_PART = "From the clone to the second chat"
NOTES = "memfor-notes/personal"
MINE = NOTES + "/teams/personal"
PLAN = "261231-hours"
#: What the chat of a planner writes, and what the worker of each phase of a run does.
WORKS = r"""
import os, subprocess, sys
what, memory, plan = sys.argv[1:]
folder = os.path.join(memory, "work", plan)
def write(name, text, how="w"):
    with open(os.path.join(folder, name), how, encoding="utf-8", newline="\n") as f:
        f.write(text)
if what == "plan":
    write("plan.md", '''# Plan: the opening hours

> Status: draft

## Goal

The opening hours stand in hours.txt.

## Target packages

- ~/shop

## Tasks

- \u2b1c **1** [e2e] Write them, and save a note with `learn`.
  *Verify:* `test -s hours.txt`

## Acceptance criteria

- [ ] hours.txt says when the shop is open.

<promise>TASK_COMPLETE</promise>
''')
    print("the plan is written")
elif os.environ.get("AGENTWARE_STAGE") == "loop-main":
    with open(os.path.expanduser("~/shop/hours.txt"), "w") as f:
        f.write("9 to 18\n")
    subprocess.run([sys.executable, "scripts/agentware", "learn", "--topic", "hours",
                    "--summary", "where the hours are", "--tags", "shop", "--content",
                    "The hours are in hours.txt."], check=True)
    write("worklog.md", "- the hours are written\n", "a")
    with open(os.path.join(folder, "plan.md"), encoding="utf-8") as f:
        text = f.read()
    write("plan.md", text.replace("\u2b1c", "\u2705"))
"""


class FirstStart:
    harness = ""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.program = real_program(cls.harness)[0]

    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="aw-first-", ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.tmp = os.path.realpath(tmp.name)
        self.address = copy_of_this(os.path.join(self.tmp, "memfor.git"))
        self.cleo = Stranger(self, self.harness, self.program)
        self.cleo.sign_in()
        self.here = {"~"}
        self.untyped = set(lines_of(guide(FIRST_PART)))

    # --- the lines of the documents
    def cloned(self):
        """The first line of the Quickstart in README.md; its address is this clone.
        -> the second one, which makes the memory. There are no others."""
        with open(os.path.join(REPO_ROOT, "README.md"), encoding="utf-8") as f:
            block = re.search(r"## Quickstart\n+```bash\n(.*?)```", f.read(), re.S).group(1)
        clone, setup = [row for row in block.splitlines() if row and row[0] != "#"]
        self.assertRegex(clone, r"^git clone https://\S+/memfor\.git && cd memfor$")
        self.cleo.types(re.sub(r"https://\S+", lambda m: self.address, clone))
        return "cd ~/memfor && " + setup

    def from_the_guide(self, end, **parts):
        """The one line of the guide that ends so, with the person's words in its gaps."""
        line, = {line for line in lines_of(guide(FIRST_PART)) if line.endswith(end)}
        self.untyped.discard(line)
        for gap, word in parts.items():
            self.assertIn(gap, line)
            line = line.replace(gap, word)
        return line

    # --- chats
    def agentware(self, words):
        """What a chat types to save or to look for something, as our rules tell it."""
        name = {"claude": "scripts/agentware ", "codex": "agentware "}[self.harness]
        if NT and self.harness == "codex":  # the way through our .cmd: test_start_windows
            name = "python '%s/scripts/agentware' " % self.cleo.path(ENGINE)
        return "shell", name + words

    def learn(self, topic, text):
        self.untyped.discard("agentware learn")     # the guide names the words of a chat
        return self.agentware('learn --topic %s --summary "about %s" --tags shop --content '
                              '"%s"' % (topic, topic, text))

    def message(self, free=False):
        """The words for one message without the full screen of the program. `free`: nobody
        sits there who could say yes to a command that needs it."""
        if self.harness == "claude":
            return ' -- -p "hello"' + " --dangerously-skip-permissions" * free
        return ' -- exec "hello"' + " --yolo" * (free or NT)

    def chat(self, line, *steps, free=False):
        """One chat with one message -> (what memfor says, what the model got)."""
        with FakeModel(steps) as model:
            said = self.cleo.types(line + self.message(free), "~/shop", model=model)
        return said, self.got(model, len(steps))

    def got(self, model, n):
        self.assertEqual(model.no_tool, [], model.tools())
        self.assertEqual(len(model.answers()), n, model.answers())
        return model.answers()

    def first_chat(self, line, topic, text):
        """In a terminal, with the full screen, as a person opens it. The program asks once
        whether the folder of memfor is to be trusted."""
        with FakeModel([self.learn(topic, text)]) as model:
            def talk(terminal):
                terminal.waits_for("Trust this folder?")
                if self.harness == "claude":
                    terminal.types("\x1b[B")
                    terminal.waits_for("\u276fYes, I trust this folder")
                terminal.types("\r")
                terminal.waits_for({"claude": "notes go to your memory",
                                    "codex": "Ask Codex to do anything"}[self.harness])
                terminal.says("remember that: " + text)
                terminal.until(lambda: model.answers(), "an answer of the tool")
                terminal.waits_for("ok")
                terminal.says({"claude": "/exit", "codex": "/quit"}[self.harness])

            self.cleo.in_a_terminal(line, talk, "~/shop", model=model)
        return self.got(model, 1)

    # --- what is there afterwards
    def in_git(self):
        """The notes that are in git, by their topic."""
        names = self.cleo.types("git -C ~/%s ls-tree -r --name-only HEAD" % NOTES)
        return sorted(re.findall(r"teams/(\w+)/learnings/(\w+)\.md", names))

    def set_up(self, line=None):
        """`setup` as a person does it, in a terminal where the system has one."""
        line = line or self.from_the_guide(" setup")

        def talk(terminal):
            terminal.waits_for("your name in it is cleo, with %s. OK?" % (
                {"claude": "Claude Code", "codex": "Codex"}[self.harness]))
            terminal.waits_for("Type y or n:")
            terminal.types("y\n")

        with FakeModel() as model:
            if pty:
                return self.cleo.in_a_terminal(line, talk, model=model)
            asked = self.cleo.types(line, code=125, model=model)
            return self.cleo.types(asked.the_line("--yes"), model=model)

    # --- the tests
    def test_from_the_clone_to_a_run_that_is_done(self):
        cleo = self.cleo
        setup = self.cloned()
        before = cleo.files(but=("memfor",))
        # Before anything: each way in names the same line, and writes nothing.
        start = self.from_the_guide("/scripts/memfor")
        for line in (start, start + " status"):
            said = cleo.types(line, code=125)
            self.assertIn("nothing is set up on this computer yet", said)
            self.assertTrue(said.to_type()[0].endswith(
                "/scripts/memfor%s setup" % (".cmd" * NT)), said)
        self.assertEqual(cleo.files(but=("memfor",)), before)

        said = self.set_up(setup)
        self.assertIn("your memory is ~%s%s." % (os.sep, NOTES.replace("/", os.sep)), said)
        cleo.types("mkdir ~/shop")
        if pty:
            self.first_chat(start, "opening", "The shop opens at nine.")
        else:
            cleo.trusts("~/memfor")
            self.chat(start, self.learn("opening", "The shop opens at nine."))
        self.assertEqual(self.in_git(), [("personal", "opening")])
        said = cleo.types("scripts/agentware index rebuild", ENGINE)
        self.assertIn("(1 entries)", said)
        said, answers = self.chat(start, self.learn("closing", "The shop closes at six."))
        self.assertIn("memfor: saved: ", answers[0])
        self.assertEqual(self.in_git(), [("personal", "closing"), ("personal", "opening")])
        said, answers = self.chat(start, self.agentware('recall "shop hours about"'))
        for topic in ("opening", "closing"):
            self.assertIn("learn-" + topic, answers[0])
        said = cleo.types(self.from_the_guide(" status"), "~/shop")
        self.assertIn(cleo.path(MINE), said)
        self.assertIn("exists only on this computer", said)

        self.a_run(start)
        self.assertEqual(len(self.in_git()), 3)
        # A second copy, and `setup` once more: it changes nothing.
        cleo.types("mkdir ~/backup")
        line = self.from_the_guide("ADDRESS-OR-FOLDER", **{"ADDRESS-OR-FOLDER": "~/backup"})
        copy = cleo.path("~/backup").replace(os.sep, "/")   # as git writes it, everywhere
        said = cleo.types(line)
        self.assertIn("your memory is on %s too" % (copy if NT else "~/backup"), said)
        self.assertIn("(%s)" % copy, cleo.types(start + " status"))
        files = cleo.files(but=(".memfor", "memfor"))
        cleo.types(self.from_the_guide(" setup"))
        self.assertEqual(cleo.files(but=(".memfor", "memfor")), files)
        self.assertEqual(self.untyped - self.of_the_table(), set(), "lines of the guide "
                         "that nobody has tried")

    def of_the_table(self):
        """The rows for people who want something else; the second part types some."""
        table = "".join(row for row in guide(FIRST_PART).splitlines(True) if row[0] == "|")
        return set(lines_of(table))

    def a_run(self, start):
        """A chat writes a plan with one task, and `./agentware.sh` does it."""
        works = os.path.join(self.tmp, "works.py")
        with open(works, "w", encoding="utf-8") as f:
            f.write(WORKS)
        call = "& " * (NT and self.harness == "codex")
        plan, work = (("shell", call + " ".join("'%s'" % word.replace(os.sep, "/") for word in (
            sys.executable, works, what, self.cleo.path(MINE), PLAN))) for what in (
                "plan", "work"))
        new = self.agentware("plan new %s --title hours" % PLAN)
        # A leading chat of Codex may write no file, so there another one fills the plan in.
        role = {"claude": " --role plan", "codex": ""}[self.harness]
        _, answers = self.chat(start + role, new, plan, free=True)
        self.assertIn("PLAN created", answers[0])
        self.assertIn("the plan is written", answers[1])
        with FakeModel([work]) as model:
            said = self.cleo.types("./agentware.sh %s" % PLAN, ENGINE, model=model)
        self.assertIn("%s fully complete" % PLAN, said)
        with open(self.cleo.path("%s/work/%s/plan.md" % (MINE, PLAN)), encoding="utf-8") as f:
            self.assertIn("> Status: done", f.read())
        self.assertIn("The hours are in hours.txt.", self.note("personal", "hours"))

    def note(self, team, topic):
        path = self.cleo.path("%s/teams/%s/learnings/%s.md" % (NOTES, team, topic))
        with open(path, encoding="utf-8") as f:
            return f.read()

    def test_a_second_team_and_the_way_back(self):
        """Without a terminal at first, so `setup` prints its line without a question."""
        cleo = self.cleo
        self.cloned()
        start = self.from_the_guide("/scripts/memfor")
        with FakeModel() as model:
            said = cleo.types(start + " setup", code=125, model=model)
            cleo.types(said.the_line("--yes"), model=model)
        cleo.trusts("~/memfor")
        cleo.types("mkdir ~/shop")
        cleo.first_part = False
        # Nobody knows how a team is made, so the person types what seems right.
        said = cleo.types(start + " team ui", code=125)
        cleo.types(said.the_line("team create ui"))
        self.two_chats(start)
        self.closed_inside(start)
        self.way_back(start)

    def two_chats(self, start):
        """Both teams at the same moment: each note goes to its own."""
        lines = {team: "%s --team %s" % (start, team) + self.message()
                 for team in ("personal", "ui")}
        with FakeModel([self.learn("colour", "Everything is blue.")]) as model:
            chats = {team: self.cleo.begins(line, "~/shop", model)
                     for team, line in lines.items()}
            for team, chat in chats.items():
                said = self.cleo.ends(lines[team], chat)
                self.assertIn("team %s (you typed it)" % team, said)
        self.assertEqual(self.in_git(), [("personal", "colour"), ("ui", "colour")])

    def closed_inside(self, start):
        """A chat of ui asks for the other team. The line that it gets opens one, outside."""
        other = self.cleo.path(NOTES + "/teams/personal/learnings/colour.md")
        memfor = self.cleo.path("~/memfor/scripts/memfor").replace(os.sep, "/")
        if NT:
            memfor = "python " + memfor
        steps = [("shell", memfor + " --team personal"), ("shell", "cat '%s'" % other),
                 ("shell", memfor + " status")]
        _, answers = self.chat(start + " --team ui", *steps, free=self.harness == "claude")
        self.assertIn("this session is locked to ui", answers[0])
        status = " ".join(answers[2].split())
        if NT and self.harness == "codex":  # nothing holds a command back, and it says so
            self.assertIn("by a guard only: Codex has no sandbox here", status)
            self.assertIn("Everything is blue", answers[1])
        else:
            self.assertIn("by a wall" if self.harness == "codex" else "by a guard only", status)
            self.assertNotIn("Everything is blue", answers[1])
        line = self.cleo.reads(steps[0][1], answers[0].encode(), 125, 125).the_line(
            "--team personal")
        said, _ = self.chat(line)
        self.assertIn("team personal (you typed it)", said)

    def way_back(self, start):
        """As the guide says. Then nothing is set up, no note is gone, and `setup` leads
        into the same memory again."""
        text = guide("You have used memfor before")
        for name in ("~/.memfor/settings.json", "~/.codex/rules/memfor.rules"):
            self.assertIn("`%s`" % name, text)
        cleo, notes = self.cleo, self.in_git()
        cleo.types("mv ~/.memfor/settings.json ~/.memfor/settings.json.old")
        cleo.types("rm -f ~/.codex/rules/memfor.rules")
        said = cleo.types(start, code=125)
        said = cleo.types(said.to_type()[0], code=125)
        with FakeModel() as model:
            line = said.the_line("setup repo")
            self.assertIn(" NAME ", line, "a gap: the person fills in what it is called")
            said = cleo.types(line.replace(" NAME ", " personal "), model=model)
            cleo.types(said.the_line("setup default"))
            said = cleo.types(said.to_type()[-1] + " --yes", model=model)
        self.assertEqual(self.in_git(), notes)
        said, answers = self.chat(start, self.learn("again", "It goes on."))
        self.assertIn("memfor: saved: ", answers[0])


class ClaudeCodeTest(FirstStart, unittest.TestCase):
    harness = "claude"


class CodexTest(FirstStart, unittest.TestCase):
    harness = "codex"


if __name__ == "__main__":
    unittest.main()
