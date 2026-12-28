"""One start, from the typed line to the end of the session, with real processes.

A start decides (`core.config.whichteam`) and writes its record (`core.startrecord`).
Everything in its session finds that record by itself, and both questions, "which team
is meant" and "may this place be used" (`core.mayuse`), have to give one answer: the
same team, or the same refusal. The command line of `agentware` brings a typed team and
the words of a file to the command that they are for.
"""

from tests._paths import REPO_ROOT, link_folder
from tests.unit.core import _whichteam_cases as cases
from tests.unit.core._session_support import Session
from tests.unit.core._whichteam_support import WorldTestCase, bare, startrecord, whichteam

import json
import os
import re
import subprocess
import sys
import unittest
from unittest import mock

#: What PowerShell and a `.cmd` file change or cut off.
TEXT = 'one "two"\nthree %PATH% & \'four\' ^ | > `five` $HOME\n\u00fcber \u4e2d\\'

#: A command of a session, as one program: it decides, then asks for the place.
COMMAND = """
import json, os
import agentware_lib.core.config.whichteam as whichteam
import agentware_lib.core.startrecord as startrecord
how = json.loads(os.environ["HOW"])
out = {}
try:
    choice = whichteam.decide(how["command"], whichteam.Typed(**how["typed"]))
    out["decide"] = [choice.way, choice.team_id, choice.memory, choice.me, choice.harness]
except startrecord.Refused as refused:
    out["decide"] = refused.situation
try:
    record = startrecord.may_use(how["folder"], how["command"] == "save", typed=how["typed"])
    out["may_use"] = record and ["session", record["TEAM_ID"], record["MEMORY"],
                                 record["ME"], record["HARNESS"]]
except startrecord.Refused as refused:
    out["may_use"] = refused.situation
print(json.dumps(out))
"""


class StartTestCase(WorldTestCase):

    def start(self, line, **more):
        """(the living harness, the variables of its session): what `memfor` will do."""
        choice = self.ask(line)
        harness = Session(self)
        record = startrecord.write(whichteam.for_record(
            choice, **dict({"KIND": "chat", "ROLE": "work"}, **more)), pid=harness.pid)
        return harness, startrecord.handover(record)

    def command(self, session, env, command="save", folder=None, **typed):
        """What both questions answer to a program that this session starts."""
        how = json.dumps({"command": command, "typed": typed, "folder": folder})
        said = session.run(COMMAND, dict(env, HOW=how))
        try:
            return json.loads(said)
        except ValueError:
            raise AssertionError(said) from None

    def both(self, got, want):
        self.assertEqual(got, {"decide": want, "may_use": want})


class OneStartTest(StartTestCase):

    def setUp(self):
        super().setUp()
        self.build("memories", "work", "client")

    def test_a_child_finds_the_record_and_both_questions_agree(self):
        for line, team, me, harness in (
                ("memfor --team ops", "work ops", "a.miller", "claude"),
                ("memfor --team client/ui --harness codex", "client ui", "ana", "codex"),
                ("memfor", "memories personal", "ana", "claude")):
            repository, name = team.split()
            session, env = self.start(line)
            want = ["session", "id-%s-%s" % (repository, name),
                    os.path.join(self.tmp, repository, "teams", name), me, harness]
            for command in ("save", "read", "start"):
                with self.subTest(line=line, command=command):
                    self.both(self.command(session, env, command), want)
            self.both(self.command(session, env, team="%s/%s" % (repository, name)), want)

    def test_a_second_team_is_refused_by_both(self):
        session, env = self.start("memfor --team ops")
        other = os.path.join(self.tmp, "work", "teams", "ui")
        before = self.everything()
        for typed, more, want in (
                ({"team": "personal"}, {}, "locked"), ({"team": "work/ui"}, {}, "locked"),
                ({"team": "nobody"}, {}, "locked"), ({"repo": "client"}, {}, "locked"),
                ({"harness": "codex"}, {}, "locked"),
                ({}, {"MEMFOR_TEAM": "personal"}, "variable inside"),
                ({}, {"MEMFOR_REPO": "client"}, "variable inside"),
                ({}, {"MEMFOR_HARNESS": "codex"}, "variable inside"),
                ({}, {"AGENTWARE_KNOWLEDGE_DIR": other}, "variable inside"),
                ({}, {"AGENTWARE_ORG_ROOT": self.tmp}, "variable inside"),
                ({}, {"AGENTWARE_TEAM": "ui"}, "variable inside"),
                ({}, {"AGENTWARE_CONFIG_HOME": self.tmp}, "variable inside"),
                ({}, {"MEMFOR_START": env["MEMFOR_START"] + "x"}, "lost start")):
            for command in ("save", "read"):
                with self.subTest(typed=typed, more=more, command=command):
                    self.both(self.command(session, dict(env, **more), command, **typed),
                              want)
        self.assertEqual(self.command(session, env, folder=other)["may_use"], "other memory")
        self.assertEqual(self.everything(), before)

    def test_an_ended_start_is_not_trusted(self):
        session, env = self.start("memfor --team ops")
        outside = Session(self)
        self.both(self.command(outside, env), "elsewhere")
        self.both(self.command(outside, env, team="ops"), "elsewhere")
        session.end()
        for command in ("save", "read", "start"):
            self.both(self.command(outside, env, command), "ended")
        got = self.command(outside, env, team="work/ui")
        self.assertEqual(got["decide"][:2], ["team", "id-work-ui"])
        self.assertIsNone(got["may_use"], "a plain terminal now")

    def test_with_one_memory_an_ended_start_is_a_plain_terminal(self):
        self.build("client", default={"harness": "claude"})
        session, env = self.start("memfor")
        outside, only = Session(self), "id-client-ui"
        got = self.command(outside, env)
        self.assertEqual([got["decide"][:2], got["may_use"][:2]], [["session", only]] * 2,
                         "an editor that was opened from another chat")
        session.end()
        got = self.command(outside, dict(env, AGENTWARE_KNOWLEDGE_DIR=self.tmp + "/gone"))
        self.assertEqual((got["decide"][:2], got["may_use"]), (["team", only], None))


class CommandLineTest(StartTestCase):
    """`scripts/agentware` itself, as a terminal starts it."""

    def setUp(self):
        super().setUp()
        self.temporary = self.folder("tmp")

    def agentware(self, *words, **env):
        words = [sys.executable, os.path.join(REPO_ROOT, "scripts", "agentware")] + list(words)
        env = dict(os.environ, TMPDIR=self.temporary, TEMP=self.temporary,
                   TMP=self.temporary, **env)
        done = subprocess.run(words, env=env, stdin=subprocess.DEVNULL, encoding="utf-8",
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=self.tmp)
        return done.returncode, done.stdout + done.stderr

    def learn(self, topic, *front, **env):
        return self.agentware(*front, "learn", "--topic", topic, "--summary", "s",
                              "--tags", "a", "--content", "c", **env)

    def memory(self, repository, team):
        return os.path.join(self.tmp, repository, "teams", team)

    def note(self, repository, team, topic):
        return os.path.join(self.memory(repository, team), "learnings", topic + ".md")

    def test_a_typed_team_gets_the_note(self):
        self.build("memories", "work", "client")
        for front, place in ((["--team", "ops"], ("work", "ops")),
                             (["--team", "client/ui"], ("client", "ui")),
                             (["--team", "personal", "--team", "ui", "--repo=work"],
                              ("work", "ui"))):
            code, said = self.learn("typed", *front)
            self.assertEqual(code, 0, said)
            self.assertTrue(os.path.isfile(self.note(*place, "typed")), said)
        self.assertFalse(os.path.exists(self.note("memories", "personal", "typed")))
        code, said = self.agentware("--team", "ops", "config", "--knowledge-dir-only")
        self.assertEqual((code, said.strip()), (0, self.memory("work", "ops")))

    def test_a_save_without_a_team_is_refused_if_there_are_several(self):
        self.build("memories", "work")
        before = self.everything()
        for front, env, want in (
                ([], {}, "you have 3 teams. Say where this goes:"),
                (["--team", "persnal"], {}, "--team personal learn --topic lost"),
                ([], {"MEMFOR_TEAM": "opz"}, "(MEMFOR_TEAM)"),
                (["--team", ""], {}, "--team needs a name.")):
            code, said = self.learn("lost", *front, **env)
            self.assertEqual(code, 125, said)
            self.assertIn(want, said)
            self.assertIn("Nothing was saved.", said)
            self.assertNotIn("Traceback", said)
        for words in (["--te", "ops", "recall", "x"], ["--team"], ["recall", "x", "--form"]):
            code, said = self.agentware(*words)
            self.assertEqual(code, 2, said)
        self.assertEqual(self.everything(), before)
        self.build("client", default={"harness": "claude"})
        code, said = self.learn("alone")
        self.assertEqual(code, 0, said)
        self.assertTrue(os.path.isfile(self.note("client", "ui", "alone")), said)

    def test_a_text_from_a_file_arrives_byte_for_byte(self):
        self.build("memories", "work")
        words = ["--topic", "whole", "--summary", "s", "--tags", "a", "--content", TEXT]
        path = self.write(os.path.join(self.temporary, "memfor-args-1.json"),
                          json.dumps(words, ensure_ascii=False))
        code, said = self.agentware("learn", "--args-file", path)
        self.assertEqual(code, 125, said)
        self.assertTrue(os.path.exists(path), "the line that it names can be typed")
        self.assertIn("--team ops learn --args-file", said)
        code, said = self.agentware("--team", "ops", "learn", "--args-file", path)
        self.assertEqual(code, 0, said)
        self.assertIn(TEXT.encode(), self.read(self.note("work", "ops", "whole")))
        self.assertFalse(os.path.exists(path))
        self.write(path, json.dumps(words)[:-1])
        before = self.everything()
        code, said = self.agentware("--team", "ops", "learn", "--args-file", path)
        self.assertEqual(code, 125, said)
        self.assertIn("cannot be used for --args-file", said)
        self.assertEqual(self.everything(), before, "a broken file is refused and stays")

    def test_recall_inside_a_session(self):
        self.build("memories", "work")
        self.learn("in-ops", "--team", "ops")
        env = self.session(cases.ALIVE)
        code, said = self.agentware("recall", "in ops", "--team", "ops", **env)
        self.assertEqual(code, 0, said)
        self.assertIn("learn-in-ops", said)
        code, said = self.agentware("recall", "in ops", "--team", "ui", **env)
        self.assertEqual(code, 125, said)
        self.assertIn("this session is locked to ops, Claude Code.", said)
        self.assertNotIn("learn-in-ops", said)


class CasesTest(StartTestCase):
    """The cases of the reference model that need a record or a place."""

    def spoil(self, what, inside):
        """(the place that the command asks for, the variables of its session)."""
        teams = os.path.join(self.tmp, "work", "teams")
        path = inside["MEMFOR_START"]
        text = self.read(path)
        if what == "half":
            text = text.replace(b"END=1\n", b"")
        elif what == "engine":
            other = b"ENGINE=" + os.fsencode(self.folder("engine2"))
            text = re.sub(rb"(?m)^ENGINE=.*$", lambda _: other, text)
        elif what == "folder":
            ops = os.path.join(teams, "ops")
            text = text.replace(os.fsencode(ops), os.fsencode(os.path.join(teams, "ui")))
        elif what == "outside":
            return os.path.join(teams, "ops", "learnings", "..", "..", "ui", "x.md")
        elif what == "link":
            place = os.path.join(teams, "ops", "learnings", "shortcut")
            link_folder(os.path.join(teams, "ui", "learnings"), place)
            return os.path.join(place, "x.md")
        elif what in ("rename", "replaced"):
            os.rename(os.path.join(teams, "ops"), os.path.join(teams, "platform"))
            if what == "replaced":
                self.team(os.path.join(self.tmp, "work"), "ops", "id-new-ops")
        with open(path, "wb") as f:  # as the person themselves could do it
            f.write(text)
        return None

    def test_the_cases_of_the_model_inside_a_session(self):
        for name, state, line, what, want in cases.INSIDE:
            with self.subTest(case=name):
                self.tearDown()
                self.doCleanups()
                self.setUp()
                self.world("several")
                record = self.session(state)["MEMFOR_START"]
                env, place = {"MEMFOR_START": record}, None
                if isinstance(what, dict):
                    env.update((k, v.replace("{record}", record).replace("{tmp}", self.tmp))
                               for k, v in what.items())
                else:
                    place = self.spoil(what, env)
                before = self.everything()
                with self.assertRaises(startrecord.Refused) as got:
                    self.whole(line, env, place)
                said = bare(got.exception)
                self.assertEqual(got.exception.code, 125)
                self.assertEqual(self.everything(), before, "a refusal writes nothing")
                for text in want + ["Nothing was "]:
                    self.assertIn(text, said)

    def whole(self, line, env, place):
        """A whole command: it decides, and then it asks for the place."""
        choice = self.ask(line, env)
        with mock.patch.dict(os.environ, env):
            return startrecord.may_use(place or choice.memory, "learn" in line)

    def test_without_a_fault_the_same_commands_go(self):
        self.world("several")
        env = {"MEMFOR_START": self.session(cases.ALIVE)["MEMFOR_START"]}
        for line in ("memfor", "agentware learn x"):
            self.assertEqual(self.whole(line, env, None)["TEAM_ID"], "id-work-ops")


if __name__ == "__main__":
    unittest.main()
