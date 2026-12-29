"""One start, from the typed line to the end of the session, with real processes.

A start decides (`core.config.whichteam`) and writes its record (`core.startrecord`).
Everything in its session finds that record by itself, and both questions, "which team
is meant" and "may this place be used" (`core.mayuse`), have to give one answer: the
same team, or the same refusal. The command line of `agentware` brings a typed team and
the words of a file to the command that they are for. And `memfor` itself opens a
stand-in program, which says what it got; no real chat is opened here.
"""

from tests._paths import REPO_ROOT, link_folder
from tests.unit.core import _whichteam_cases as cases
from tests.unit.core._session_support import Session
from tests.unit.core._whichteam_support import WorldTestCase, bare, startrecord, whichteam

import json
import os
import re
import signal
import subprocess
import sys
import unittest
from unittest import mock

import agentware_lib.ops.startcmd as startcmd  # noqa: E402

#: What PowerShell and a `.cmd` file change or cut off.
#: What Codex is opened with where `memfor setup harness codex` was never typed.
ASKS = r"memfor: Codex will ask before each save\. To stop that:  .*memfor setup harness codex"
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


#: The stand-in for a harness: it says what it got.
GOT = """
import json, os, sys
print(json.dumps({"words": sys.argv[1:], "folder": os.getcwd(), "env": dict(os.environ),
                  "pid": os.getpid()}))
sys.exit(7)
"""
#: What /bin/sh, through which memfor starts, may set for the programs it runs.
OF_THE_SHELL = ("SHLVL", "_", "OLDPWD")


class MemforTest(StartTestCase):
    """`scripts/memfor` itself. The stand-in is this Python, set up as Codex: its words
    after `--` are the program that says what it got."""

    def setUp(self):
        super().setUp()
        self.shop = self.folder("code", "shop")
        self.folder("code", "shop", ".git")
        self.programs["codex"] = os.path.realpath(sys.executable)
        self.got = self.write(os.path.join(self.tmp, "got.py"), GOT)
        bin_ = self.folder("bin")
        jq = self.write(os.path.join(bin_, "jq" + (".exe" if os.name == "nt" else "")), "")
        os.chmod(jq, 0o755)
        self.path = bin_ + os.pathsep + os.environ["PATH"]

    def memfor(self, *words, code=7, typed=os.name != "nt", **env):
        """(what the stand-in got, or None; what memfor said). `typed`: started as a
        person does it, through sh. On Windows a person starts memfor.cmd, which changes
        words like these (test_start_windows)."""
        ours = os.path.join(REPO_ROOT, "scripts", "memfor")
        first = [ours] if typed else [sys.executable, ours]
        self.outside = dict(os.environ, **dict({"PATH": self.path}, **env))
        done = subprocess.run(first + list(words), env=self.outside, cwd=self.shop,
                              stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, encoding="utf-8")
        self.assertNotIn("Traceback", done.stderr)
        self.assertEqual(done.returncode, code, done.stdout + done.stderr)
        return json.loads(done.stdout) if done.stdout else None, done.stderr

    def test_what_the_harness_gets(self):
        """The environment inside is the one outside without the named list."""
        self.build("memories", "work", harness="codex")
        outer = {"MEMFOR_TEAM": "ui", "MEMFOR_REPO": "work", "GIT_DIR": "/y",
                 "BASH_ENV": "/x", "CLAUDE_CODE_ENTRYPOINT": "cli", "AI_AGENT": "x",
                 "KEPT": "a \u00fc\nb", "PWD": self.shop, "ANTHROPIC_MODEL": "m"}
        words = ["--", self.got, "a b", 'c"d', "\u00fc", "--team", "--", ""]
        got, said = self.memfor("--team", "ops", *words, **outer)
        self.assertRegex(said, "^%s\\n%s\n$" % (re.escape(
            "memfor: shop, Codex, team ops (you typed it)."), ASKS))
        # Before the bare `--` stand the options of Codex, behind the words of the person.
        end = got["words"].index("--")
        self.assertEqual(got["words"][:4] + got["words"][end:], words[2:])
        self.assertIn("shell_environment_policy.set.%s=%s" % (startrecord.VARIABLE, json.dumps(
            got["env"][startrecord.VARIABLE], ensure_ascii=False)), got["words"][4:end])
        self.assertTrue(os.path.samefile(got["folder"], REPO_ROOT))
        record = startrecord.read(got["env"][startrecord.VARIABLE])
        self.assertEqual((record["TEAM"], record["PROJECT"]), ("ops", self.shop))
        want = {k: v for k, v in self.outside.items() if k not in outer or k in (
            "KEPT", "ANTHROPIC_MODEL")}
        want.update(startrecord.handover(record), AGENTWARE_INVOKED_FROM=self.shop,
                    PWD=REPO_ROOT, PATH=os.path.join(REPO_ROOT, "scripts")
                    + os.pathsep + self.path)
        # What the system itself adds to each program is there with and without memfor.
        plain = json.loads(subprocess.run(
            [self.programs["codex"], self.got], env=want, cwd=REPO_ROOT,
            stdout=subprocess.PIPE, encoding="utf-8").stdout)
        for name in OF_THE_SHELL:
            got["env"].pop(name, None)
            plain["env"].pop(name, None)
        self.assertEqual(got["env"], plain["env"])
        if os.name != "nt":
            self.assertEqual(record["PID"], str(got["pid"]), "memfor became the harness")

    def test_claude_code_gets_its_options_and_ordinary_signals(self):
        """Python ignores SIGPIPE, and a program inherits that: `yes | head` would never
        end in the shells of a chat. Only another program than Python can see it."""
        if os.name == "nt":  # no such signal, and a script is no program there
            self.assertTrue(startcmd.WAITS)
            return
        self.build("memories")
        self.write(self.programs["claude"], "#!/bin/sh\nprintf '\"%s\"' \"$*\"\n"
                                            "kill -PIPE $$\nexit 3\n")
        os.chmod(self.programs["claude"], 0o755)
        got, said = self.memfor("--role", "plan", "--", "hi", code=-signal.SIGPIPE)
        self.assertRegex(got, r"^--settings \S+\.claude\.json --agent agentware-planner hi$")
        self.assertEqual(said, "memfor: shop, Claude Code.\n")

    def test_the_status_in_an_editor_that_a_chat_has_opened(self):
        """R17: its terminal keeps the variables of that chat, also after its end."""
        self.build("client", default={"harness": "claude"})
        session, env = self.start("memfor")
        found, _ = self.memfor("status", "--json", code=0, **env)
        self.assertEqual((found["chat"], found["team"], found["closed"]), (True, None, None))
        session.end()
        found, _ = self.memfor("status", "--json", code=0, **env)
        self.assertEqual((found["chat"], found["team"], found["closed"]), (False, None, None))
        self.build("memories", "work")
        session, env = self.start("memfor --team ops")
        _, said = self.memfor("status", code=125, **env)
        self.assertIn("Nothing was read.", said)
        session.end()
        _, said = self.memfor("status", code=125, **env)
        self.assertIn("this terminal was opened by a session that has ended", said)
        found, _ = self.memfor("--team", "work/ui", "status", "--json", code=0)
        self.assertEqual((found["team"], found["why"]), ("ui", "typed"))

    def test_the_folder_of_a_team_and_a_folder_of_its_name(self):
        self.build("memories", "work", harness="codex")
        folder = self.folder("code", "shop", "ui")      # in the git folder of the shop
        got, said = self.memfor("./ui", "--", self.got)
        self.assertRegex(said, "^%s\\n%s\n$" % (re.escape(
            "memfor: ui, Codex, team personal (your default)."), ASKS))
        self.assertEqual(got["env"]["AGENTWARE_INVOKED_FROM"], folder)

    def test_a_program_that_lies_in_the_project_is_not_run(self):
        """Windows looks into the open folder first, a PATH with a dot does it anywhere."""
        self.build("memories", harness="codex")
        mark = os.path.join(self.tmp, "ran")
        for name in ("git", "jq", "claude", "codex"):
            for ending in ("", ".exe", ".cmd", ".bat"):
                text = "@echo x> \"%s\"\r\n" if ending else "#!/bin/sh\necho x > '%s'\n"
                os.chmod(self.write(os.path.join(self.shop, name + ending), text % mark), 0o755)
        planted = os.pathsep.join(["", "."])
        got, _ = self.memfor("--", self.got, typed=False,
                             PATH=planted + os.pathsep + self.path)
        self.assertEqual(got["env"]["AGENTWARE_INVOKED_FROM"], self.shop)
        _, said = self.memfor("--", self.got, typed=False, code=125, PATH=planted)
        self.assertIn("memfor needs the program jq", said, "the one there does not count")
        self.assertFalse(os.path.exists(mark))

    def test_a_wrong_name_sets_nothing_up(self):
        """R12: by option, by a new variable and by the old ones."""
        self.build("memories", "work", harness="codex")
        ghost = os.path.join(self.tmp, "work", "teams", "persnal")
        before = self.everything()
        for words, env in ((["--team", "persnal"], {}), ([], {"MEMFOR_TEAM": "persnal"}),
                           ([], {"AGENTWARE_KNOWLEDGE_DIR": ghost}),
                           ([], {"AGENTWARE_ORG_ROOT": os.path.join(self.tmp, "work"),
                                 "AGENTWARE_TEAM": "persnal"}),
                           (["./shpo"], {}), (["--harness", "codx"], {})):
            got, said = self.memfor(*words, code=125, **env)
            self.assertIsNone(got)
            self.assertIn("Nothing was started.", said)
            self.assertEqual(self.everything(), before, words or env)

    def test_a_program_that_cannot_be_opened(self):
        self.build("memories", harness="codex")
        self.memfor("--", self.got)
        with open(self.programs["claude"], "w", encoding="utf-8") as f:
            f.write("no program")
        before = self.everything()
        _, said = self.memfor("--harness", "claude", code=125)
        self.assertIn("Claude Code could not be opened: ", said)
        self.assertEqual(self.everything(), before, "its record is gone again")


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
