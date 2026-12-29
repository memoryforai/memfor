"""Every lookup of the engine asks the session first: the commands, the hooks, and bash.

A record that is broken, taken away or contradicted ends every command with the refusal
(exit code 125) and never with "there is no memory", because whoever hears that makes a
new one, or finds the next best. `scripts/aw-knowledge-dir` has to say what Python says.
"""

from tests._paths import REPO_ROOT
from tests.integration._twin_support import BASH
from tests.unit.core import _whichteam_cases as cases
from tests.unit.core._session_support import Session
from tests.unit.core._whichteam_support import WorldTestCase, startrecord

import argparse
import contextlib
import io
import json
import os
import subprocess
import sys
import unittest
from unittest import mock

import agentware_lib.cli as cli
import agentware_lib.core.config as config
import agentware_lib.core.paths as paths
import agentware_lib.features.migratecmd as migratecmd

CLI = os.path.join(REPO_ROOT, "scripts", "agentware")
RESOLVER = os.path.join(REPO_ROOT, "scripts", "aw-knowledge-dir").replace("\\", "/")
HOOKS = os.path.join(REPO_ROOT, "scripts", "hooks").replace("\\", "/")
CHAT = "0a1b2c3d-1111-4222-8333-444455556666"
OLD = ("AGENTWARE_KNOWLEDGE_DIR", "AGENTWARE_ORG_ROOT", "AGENTWARE_TEAM")


class LookupTestCase(WorldTestCase):

    def setUp(self):
        super().setUp()
        self.build("memories", "work", "client")
        self.shop = self.folder("shop")

    def memory(self, repository, team):
        return os.path.join(self.tmp, repository, "teams", team)

    def ready(self, memory):
        """What `agentware init` leaves in a memory."""
        self.write(os.path.join(memory, ".initialized"), "x\n")
        self.write(os.path.join(memory, "index.json"), '{"entries": [], "tags": {}}\n')
        return memory

    def run_it(self, words, env=None, give=None):
        done = subprocess.run(words, env=dict(os.environ, **(env or {})), cwd=self.shop,
                              input=give or b"", stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE)
        return (done.returncode, done.stdout.decode("utf-8", "replace"),
                done.stderr.decode("utf-8", "replace"))


# --- bash and Python -------------------------------------------------------------------
class TwinLookupTest(LookupTestCase):
    """R8 for the lookup: `aw-knowledge-dir` and config.resolve_knowledge_dir()."""

    def both(self, want, **env):
        """`want`: the folder, None, or a part of the refusal; and nothing is made."""
        before = self.everything()
        code, out, said = self.run_it([BASH, RESOLVER], env)
        here = os.getcwd()
        os.chdir(self.shop)
        try:
            with mock.patch.dict(os.environ, env):
                theirs = config.resolve_knowledge_dir()
        except startrecord.Refused as refused:
            self.assertEqual((code, out), (125, ""), said)
            self.assertEqual(said.split(), str(refused).split())
            self.assertIn(want, said)
        else:
            self.assertEqual((code, out.strip()),
                             (0, theirs.replace(os.sep, "/")) if theirs else (1, ""), said)
            self.assertEqual(theirs, want)
        finally:
            os.chdir(here)
        self.assertEqual(self.everything(), before)

    def test_a_plain_terminal(self):
        notes = self.folder("odd 'na\"me' $(touch x)" if os.name != "nt" else "odd $(x) 'n'")
        self.write(os.path.join(notes, "learnings", "one.md"), "x")
        self.both(self.memory("memories", "personal"))
        self.both(self.memory("work", "ops"), MEMFOR_TEAM="ops")
        self.both(self.memory("client", "ui"), MEMFOR_REPO="client")
        self.both(notes, **{OLD[0]: notes})
        self.both("no team", MEMFOR_TEAM="opz")
        self.both("there is no memory at", **{OLD[0]: notes + "x"})

    def test_a_session(self):
        inside = self.session(cases.ALIVE)
        self.both(self.memory("work", "ops"), **inside)
        self.both("belongs to ops", **dict(inside, AGENTWARE_TEAM="ui"))
        self.both("lost its start record", MEMFOR_START=inside["MEMFOR_START"] + "x")
        self.both("lost its start record")
        self.both("lost its start record",
                  **{OLD[0]: "", OLD[1]: os.path.join(self.tmp, "work"), OLD[2]: "ui"})
        self.new_terminal()
        ended = self.session(cases.ENDED)
        self.both("a session that has ended", **ended)

    def test_a_chat_without_its_record(self):
        startrecord.note_chat(CHAT, startrecord.read(self.session(cases.ALIVE)["MEMFOR_START"]))
        self.new_terminal()
        self.both(self.memory("memories", "personal"))
        self.both("lost its start record", CLAUDE_CODE_SESSION_ID=CHAT)

    def test_nobody_has_set_up_anything(self):
        os.remove(os.path.join(startrecord.home(), "settings.json"))
        self.both(None)
        notes = self.folder("notes")
        self.both(notes, **{OLD[0]: notes})
        self.both("nothing is set up", MEMFOR_TEAM="ops")

    def test_without_python_the_answer_is_no(self):
        code, out, said = self.run_it([BASH, "-c", 'command() { return 1; }; . "$0"', RESOLVER]
                                      if os.name != "nt" else [BASH, RESOLVER],
                                      {} if os.name != "nt" else {
                                          "AW_PYTHON_MISSING": "1", "AW_PYTHON": ""})
        self.assertEqual((code, out), (125, ""), said)
        self.assertIn("Python 3 does not start here", said)


# --- every command -----------------------------------------------------------------------
#: They ask for no memory: they look at a file that is named, at this engine or at this
#: computer. What is named may still not lie in another memory; that is asked elsewhere.
NO_MEMORY = {
    "attach", "bench swe", "fanout list", "fanout teardown", "plan lint",
    "plan target-dirs", "plan verify-premises", "release preflight", "remediate", "review",
    "scaffold check", "skill list", "skill propose", "skill roster-injectable",
    "skill search", "skill validate", "steering lint", "trust", "trust list", "trust pin",
    "trust rotate", "trust verify", "whereami",
}
#: It makes a file in this engine, so it is not run here.
MAKES_A_FILE = "scaffold new"


def leaves(parser, path=()):
    """(words, parser) for each command that can be typed."""
    below = [a for a in parser._actions if isinstance(a, argparse._SubParsersAction)]
    if parser.get_default("func"):
        yield path, parser
    for action in below:
        seen = set()
        for name, child in action.choices.items():
            if id(child) not in seen:
                seen.add(id(child))
                yield from leaves(child, path + (name,))


def filled(parser, place):
    """The words that this parser cannot do without."""
    out = []
    for action in parser._actions:
        if isinstance(action, argparse._SubParsersAction):
            continue
        needed = action.required if action.option_strings else action.nargs not in ("?", "*")
        if not needed:
            continue
        word = str(action.choices[0] if isinstance(action.choices, (list, tuple))
                   else sorted(action.choices)[0] if action.choices
                   else 1 if action.type in (int, float) else place)
        out += action.option_strings[:1] + [word]
    for group in parser._mutually_exclusive_groups:
        if group.required:
            first = group._group_actions[0]
            out += first.option_strings[:1] + ([] if first.nargs == 0 else [place])
    return out


class EveryCommandTest(LookupTestCase):

    def setUp(self):
        super().setUp()
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(self.shop)

    def command(self, words):
        """(exit code, what it says) of one command in this process."""
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err), \
                mock.patch.object(sys, "stdin", io.StringIO("")):
            try:
                code = cli.main(words)
            except SystemExit as left:
                code = left.code
        return code, out.getvalue() + err.getvalue()

    def each(self):
        for path, parser in leaves(cli.build_parser()):
            yield " ".join(path), parser.get_default("func"), list(path) + filled(
                parser, "x")

    def test_every_writer_refuses_a_wrong_record(self):
        """R9, over the parser's own list, with a record that is gone, one that another
        variable contradicts, and none at all."""
        inside = self.session(cases.ALIVE)
        for team in ("ops", "ui"):
            self.ready(self.memory("work", team))
        writers = migratecmd._kb_writer_funcs()
        wrong = (dict(inside, MEMFOR_START=inside["MEMFOR_START"] + "x"),
                 dict(inside, AGENTWARE_KNOWLEDGE_DIR=self.memory("work", "ui")),
                 {OLD[0]: "", OLD[1]: os.path.join(self.tmp, "work"), OLD[2]: "ui"})
        before, seen = self.everything(), set()
        for name, func, words in self.each():
            if func not in writers:
                continue
            seen.add(func)
            for number, env in enumerate(wrong):
                with self.subTest(command=name, record=number), \
                        mock.patch.dict(os.environ, env):
                    code, said = self.command(words)
                    self.assertEqual(code, 125, (words, said))
                    self.assertIn("memfor: ", said)
                    self.assertIn("Nothing was %s." % (
                        "read" if name.partition(" ")[0] == "prefer" and name.partition(" ")[2]
                        in ("", "digest", "list", "scan-queue", "seed-cursor") else "saved"),
                        said)
        self.assertEqual(seen, writers, "a writing command that the parser does not know")
        self.assertEqual(self.everything(), before)

    def test_no_writer_begins_in_a_team_that_somebody_has_locked(self):
        inside = self.session(cases.ALIVE)
        memory = self.ready(self.memory("work", "ops"))
        self.write(os.path.join(memory, ".memory-lock.json"),
                   '{"who": "a.miller", "computer": "x", "why": "a move", "since": "now"}')
        writers = migratecmd._kb_writer_funcs()
        before = self.everything()
        for name, func, words in self.each():
            if func in writers and name not in ("init", "prefer", "prefer digest", "prefer list",
                                                "prefer scan-queue", "prefer seed-cursor"):
                with self.subTest(command=name), mock.patch.dict(os.environ, inside):
                    code, said = self.command(words)
                    self.assertEqual(code, 125, (words, said))
                    self.assertIn("a move", said)
        self.assertEqual(self.everything(), before)

    def test_every_reader_too(self):
        inside = self.session(cases.ALIVE)
        writers = migratecmd._kb_writer_funcs()
        self.ready(self.memory("work", "ops"))
        before, free = self.everything(), set()
        env = dict(inside, MEMFOR_START=inside["MEMFOR_START"] + "x")
        for name, func, words in self.each():
            if func in writers or name == MAKES_A_FILE:
                continue
            with self.subTest(command=name), mock.patch.dict(os.environ, env):
                code, said = self.command(words)
                if code != 125:
                    free.add(name)
                    self.assertNotIn(self.memory("work", ""), said)
        self.assertEqual(free, NO_MEMORY)
        self.assertEqual(self.everything(), before)


class CommandTest(LookupTestCase):
    """`scripts/agentware` itself, as a chat starts it."""

    def setUp(self):
        super().setUp()
        for repository, team in (("work", "ops"), ("work", "ui"), ("memories", "personal")):
            self.ready(self.memory(repository, team))
            self.note(repository, team)

    def agentware(self, words, env=None, session=None):
        if session is None:
            code, out, err = self.run_it([sys.executable, CLI] + words, env)
            return code, out + err
        said = session.run("import subprocess\ndone = subprocess.run(%r, stdin=subprocess."
                           "DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)\n"
                           "print(done.returncode, done.stdout.decode('utf-8', 'replace'))"
                           % ([sys.executable, CLI] + words), env)
        code, _, text = said.partition(" ")
        return int(code), text

    def note(self, repository, team):
        code, said = self.agentware(
            ["--team", "%s/%s" % (repository, team), "learn", "--topic", "marker", "--tags",
             "a", "--summary", "marker of %s" % team, "--content", "text of " + team])
        self.assertEqual(code, 0, said)

    def test_the_note_goes_to_the_team_of_the_session_under_my_name_there(self):
        """R14 too: ME is another name in each repository."""
        for repository, team, me in (("work", "ops", "a.miller"),
                                     ("memories", "personal", "ana")):
            session = Session(self)
            env = self.session(cases.ALIVE, repository, team, pid=session.pid)
            code, said = self.agentware(
                ["learn", "--topic", "inside", "--summary", "s", "--tags", "a",
                 "--content", "c"], env, session)
            self.assertEqual(code, 0, said)
            note = self.read(os.path.join(self.memory(repository, team), "learnings",
                                          "inside.md")).decode()
            self.assertIn("author: %s\n" % me, note)
            self.assertIn("team: %s\n" % team, note)

    def test_the_open_way_around_the_lock(self):
        """In a chat of ops: `AGENTWARE_KNOWLEDGE_DIR= AGENTWARE_TEAM=ui agentware recall
        marker`, with the start's variable taken out, with the chat number or without."""
        chat = Session(self)
        inside = self.session(cases.ALIVE, pid=chat.pid)
        startrecord.note_chat(CHAT, startrecord.read(inside["MEMFOR_START"]))
        code, said = self.agentware(["recall", "marker"], inside, chat)
        self.assertEqual(code, 0, said)
        self.assertIn("marker of ops", said)
        out = {OLD[0]: "", OLD[1]: os.path.join(self.tmp, "work"), OLD[2]: "ui"}
        for env in (out, dict(out, MEMFOR_START=""), dict(out, CLAUDE_CODE_SESSION_ID=CHAT),
                    dict(out, CLAUDECODE="1"), {OLD[0]: self.memory("work", "ui")},
                    {"MEMFOR_TEAM": "ui"}, {"AGENTWARE_ORIGIN": "loop", **out}):
            for words in (["recall", "marker"], ["--team", "ui", "recall", "marker"],
                          ["query", "--category", "learnings"], ["status"]):
                if words == ["status"]:
                    continue
                with self.subTest(env=env, words=words):
                    code, said = self.agentware(words, env, chat)
                    self.assertEqual(code, 125, said)
                    self.assertIn("lost its start record", said)
                    self.assertNotIn("marker of", said)
        chat.end()
        code, said = self.agentware(["recall", "marker"], dict(out, CLAUDE_CODE_SESSION_ID=CHAT))
        self.assertEqual(code, 125, "the number alone says it too: " + said)

    def test_what_stays_open_and_is_only_a_guard(self):
        """A program that the chat has left behind, with no variable of the session: its
        parents have ended, so nothing says any more where it came from."""
        chat = Session(self)
        self.session(cases.ALIVE, pid=chat.pid)
        said = chat.run(
            "import subprocess\nsys.stdout.write(subprocess.run(%r, stdout=subprocess.PIPE, "
            "stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL).stdout.decode())"
            % [sys.executable, CLI, "recall", "marker"],
            {OLD[0]: "", OLD[1]: os.path.join(self.tmp, "work"), OLD[2]: "ui"},
            way="left behind")
        self.assertIn("marker of ui", said)

    def test_an_old_start_goes_on(self):
        """R13: a chat from before the start record, and a run from before."""
        for env in ({"CLAUDECODE": "1", "CLAUDE_CODE_SESSION_ID": CHAT},
                    {"AGENTWARE_ORIGIN": "loop"}):
            code, said = self.agentware(["recall", "marker"], dict(
                env, AGENTWARE_KNOWLEDGE_DIR=self.memory("work", "ui")))
            self.assertEqual(code, 0, said)
            self.assertIn("marker of ui", said)

    def test_our_tests_inside_a_chat_leave_the_memory_alone(self):
        """R16. They make memories of their own, and the record wins: whatever they do,
        no file of the live one changes."""
        chat = Session(self)
        inside = self.session(cases.ALIVE, pid=chat.pid)
        chat_env = dict(inside, CLAUDE_CODE_SESSION_ID=CHAT, PYTHONDONTWRITEBYTECODE="1")
        before = {p: d for p, d in self.everything().items() if "/teams/" in
                  p.replace(os.sep, "/")}
        for module in ("tests.unit.ops.test_kb_git", "tests.unit.features.test_dream",
                       "tests.unit.ops.test_prefercapture", "tests.unit.knowledge.test_curation",
                       "tests.unit.ops.test_plan_authoring", "tests.unit.ops.test_team"):
            chat.run("import subprocess\nsubprocess.run(%r, cwd=%r, stdout=subprocess.DEVNULL,"
                     " stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL)"
                     % ([sys.executable, "-m", "unittest", module], paths.REPO_ROOT), chat_env)
            after = {p: d for p, d in self.everything().items() if "/teams/" in
                     p.replace(os.sep, "/")}
            self.assertEqual(after, before, module)


# --- the hooks ----------------------------------------------------------------------------
class HookTest(LookupTestCase):

    def hook(self, name, env, **event):
        event = dict({"session_id": CHAT, "prompt": "marker", "tool_name": "Bash",
                      "tool_input": {"command": "agentware recall x"},
                      "transcript_path": self.write(os.path.join(self.shop, "t.jsonl"),
                                                    "{}\n"), "cwd": self.shop}, **event)
        code, out, said = self.run_it([BASH, HOOKS + "/" + name], env,
                                      json.dumps(event).encode())
        self.assertEqual(code, 0, said)
        return out

    @staticmethod
    def repo_local():
        """The logs of somebody who has no memory yet."""
        return [(at, os.path.getsize(os.path.join(at, name))) for at, _, names in os.walk(
            os.path.join(REPO_ROOT, ".agentware-logs")) for name in sorted(names)]

    def test_after_a_refusal_no_hook_writes_anything_anywhere(self):
        inside = self.session(cases.ALIVE)
        self.write(os.path.join(self.shop, "t.jsonl"), "{}\n")
        engine = self.repo_local()
        before = self.everything()
        for env in (dict(inside, AGENTWARE_KNOWLEDGE_DIR=self.memory("work", "ui")),
                    dict(inside, MEMFOR_START=inside["MEMFOR_START"] + "x"), {}):
            for name in ("log-prompt.sh", "log-tool.sh", "log-stop.sh", "log-subagent.sh",
                         "retrieval-state.sh", "session-start.sh"):
                with self.subTest(hook=name, env=env):
                    said = self.hook(name, env)
                    self.assertEqual(self.everything(), before)
                    if name == "session-start.sh":
                        self.assertIn("AGENTWARE_STATUS: refused", said)
                        self.assertIn("memfor: ", said)
                        self.assertNotIn("FIRST_RUN", said)
            with self.subTest(hook="codex-stream.py", env=env):
                code, out, said = self.run_it(
                    [sys.executable, os.path.join(HOOKS, "codex-stream.py")], env,
                    b'{"type": "item.completed", "item": {"type": "command_execution"}}\n')
                self.assertEqual(code, 0, said)
                self.assertEqual(self.everything(), before)
        self.assertEqual(self.repo_local(), engine)

    def test_a_loop_does_not_begin_after_a_refusal(self):
        code, out, said = self.run_it(
            [BASH, "-c", 'cd "$1"; LOOP_LIB_DIR=$1/scripts/loop; usage() { :; }; set -- x; '
             '. scripts/loop/args.sh; echo ran', "loop", REPO_ROOT.replace("\\", "/")],
            {"MEMFOR_TEAM": "opz"})
        self.assertEqual(code, 125, out + said)
        self.assertIn("memfor: ", said)
        self.assertNotIn("ran", out)


if __name__ == "__main__":
    unittest.main()
