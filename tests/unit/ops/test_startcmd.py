"""Owning unit file for `agentware_lib.ops.startcmd` (R-MOD-06).

The teams are real folders and the record is a real file. The harness is a small Python
program that writes down what it got; only where a test asks what WOULD be opened,
nothing is started. `memfor` as a program of its own: `tests/integration/test_start.py`.
"""

from tests._paths import REPO_ROOT
from tests.unit.core import _whichteam_cases as cases
from tests.unit.core._whichteam_support import WorldTestCase, say, startrecord

import contextlib
import io
import json
import os
import re
import shlex
import signal
import subprocess
import sys
import types
import unittest
from unittest import mock

import agentware_lib.core.mayuse as mayuse  # noqa: E402
import agentware_lib.core.saystart as saystart  # noqa: E402
import agentware_lib.core.teamname as teamname  # noqa: E402
import agentware_lib.ops.codexopts as codexopts  # noqa: E402
import agentware_lib.ops.harnessopts as harnessopts  # noqa: E402
import agentware_lib.ops.startcmd as startcmd  # noqa: E402

#: What Codex is opened with where `memfor setup harness codex` was never typed.
ASKS = r"memfor: Codex will ask before each save\. To stop that:  .*memfor setup harness codex"
#: Every command that is reserved, as if it were there: it says what it was given.
STATUS = "tests_unit_ops_test_startcmd_status"
#: Written out here once more: a name that falls out of the list of the program would
#: otherwise fall out of the test, too.
NEVER = """BASH_ENV AGENTWARE_KNOWLEDGE_DIR AGENTWARE_ORG_ROOT AGENTWARE_TEAM
    AGENTWARE_CONFIG_HOME AGENTWARE_USER_HANDLE AGENTWARE_CLI AGENTWARE_INVOKED_FROM
    CLAUDECODE CLAUDE_CODE_SESSION_ID CLAUDE_CODE_CHILD_SESSION CLAUDE_CODE_ENTRYPOINT
    CLAUDE_CODE_EXECPATH CLAUDE_CODE_AGENT CLAUDE_CODE_MESSAGING_SOCKET
    CLAUDE_CODE_MESSAGING_TOKEN CLAUDE_CODE_CHILD_NOTES_DIR CLAUDE_CODE_SESSION_ATTENDED
    CLAUDE_CODE_STARTER_READS_FOLDER_SETTINGS CLAUDE_CODE_PERSONS_COREDUMP_FILTER
    CLAUDE_PID CLAUDE_EFFORT AI_AGENT CLAUDE_PROJECT_DIR CLAUDE_ENV_FILE CODEX_THREAD_ID
    CODEX_CI CODEX_SANDBOX CODEX_SANDBOX_NETWORK_DISABLED CODEX_SESSION_ID
    CODEX_TOOL_CALL_ID CODEX_PERMISSION_PROFILE CODEX_VERSION CODEX_MANAGED_BY_NPM
    CODEX_MANAGED_PACKAGE_ROOT CODEX_APPLY_PATCH_PRESERVE_LINE_ENDINGS CLAUDE_CODE_SIMPLE CLAUDE_CODE_SAFE_MODE""".split()


class LineTestCase(WorldTestCase):

    def setUp(self):
        super().setUp()
        self.shop = self.folder("code", "shop")
        bin_ = self.folder("bin")
        self.write(os.path.join(bin_, "jq" + (".exe" if os.name == "nt" else "")), "")
        for name in os.listdir(bin_):
            os.chmod(os.path.join(bin_, name), 0o755)
        os.environ["PATH"] = bin_ + os.pathsep + os.environ["PATH"]
        before = os.getcwd()
        self.addCleanup(os.chdir, before)
        os.chdir(os.path.dirname(self.shop))
        self.opened = None
        self.given_to_status = None
        module = types.ModuleType(STATUS)
        module.called = self.status
        patch = mock.patch.dict(sys.modules, {STATUS: module})
        patch.start()
        self.addCleanup(patch.stop)

    def status(self, argv):
        self.given_to_status = list(argv)
        return 3

    def run_line(self, *words, options=None, env=None):
        """(exit code, what was printed). What would be opened is in `self.opened`.
        `options`: instead of the real ones of the harness."""
        self.harness_ends()
        self.opened = None

        def open_(line, variables):
            self.opened = line, variables
            return 0

        said = io.StringIO()
        with contextlib.redirect_stderr(said), contextlib.redirect_stdout(said), \
                mock.patch.object(startcmd, "open_harness", open_), \
                mock.patch.object(harnessopts, "options", options or harnessopts.options), \
                mock.patch.dict(os.environ, env or {}):
            code = startcmd.called(list(words), {"status": STATUS})
        text = said.getvalue()
        for name in say.PROGRAMS:
            text = text.replace(say.program(name), name)
        return code, text

    def harness_ends(self):
        """What the last start has opened is over. Else this program would belong to it,
        and a program of a living session opens no second one."""
        if getattr(self, "opened", None):
            startrecord.forget(self.record())
        self.opened = None

    def opens(self, *words, **how):
        code, said = self.run_line(*words, **how)
        self.assertEqual(code, 0, said)
        self.assertIsNotNone(self.opened, said)
        return said

    def refused(self, *words, want=(), **how):
        """The refusal: 125, on every computer the same end, and no file has changed."""
        self.harness_ends()
        before = self.everything()
        code, said = self.run_line(*words, **how)
        self.assertEqual((code, self.opened), (125, None), said)
        self.assertTrue(said.startswith("memfor: "), said)
        self.assertTrue(said.endswith("Nothing was started.\n"), said)
        self.assertEqual(self.everything(), before, "a refusal writes nothing")
        for text in [want] if isinstance(want, str) else want:
            self.assertIn(text, said)
        return said

    def record(self):
        """The one record that the last start has written."""
        return startrecord.read(self.opened[1][startrecord.VARIABLE])


class WordsTest(LineTestCase):

    def test_the_cases_of_the_model(self):
        self.build("memories")
        for name, line, code, wants in cases.LINES[28]:
            with self.subTest(case=name):
                run = self.refused if code else self.opens
                said = run(*line[1:])
                for want in wants:
                    self.assertIn(want, said)
                self.type_again(said)

    def type_again(self, said):
        """Every line that memfor suggests is understood."""
        for line in re.findall(r":  (memfor.*)$", said, re.M):
            words = shlex.split(line)[1:]
            self.assertIn(self.run_line(*words)[0], (0, 3), line)

    def test_help_and_version_read_no_file(self):
        self.write(os.path.join(self.home, ".memfor", "settings.json"), "{ rubbish")
        before = self.everything()
        with mock.patch.object(startcmd.mysettings, "load", side_effect=AssertionError):
            for words in (["--help"], ["-h"], ["help"], ["--team", "x", "--help"]):
                self.assertEqual(self.run_line(*words), (0, startcmd.HELP))
            for words in (["--version"], ["version"]):
                code, said = self.run_line(*words)
                self.assertEqual(code, 0)
                self.assertIn(REPO_ROOT, said)
        self.assertIsNone(self.opened)
        self.assertEqual(self.everything(), before)
        for option in startcmd.OPTIONS:
            self.assertIn(option, startcmd.HELP)

    def test_the_last_option_counts(self):
        self.build("memories", "work")
        said = self.opens("--team", "ui", "--harness=codex", "./shop", "--team=ops",
                          "--harness", "claude", "--role=plan")
        self.assertEqual(said, "memfor: shop, Claude Code, team ops (you typed it).\n")
        self.assertEqual((self.record()["TEAM"], self.record()["ROLE"]), ("ops", "plan"))

    def test_an_option_without_a_name(self):
        self.build("memories")
        for words in (["--team"], ["--team="], ["--team", ""], ["--repo", " "],
                      ["--harness", "--role", "plan"], ["--role"], ["--team", "--", "x"]):
            self.refused(*words, want="%s needs a name." % words[0].rstrip("="))
        self.refused("", want="the folder needs a name.")
        self.refused("--role", "boss", want=('there is no role "boss".', "memfor --role work",
                                             "memfor --role plan"))

    def test_an_option_that_is_not_there(self):
        self.build("memories", "work")
        for words, want in (
                (["--te", "ops"], "Did you mean:  memfor --team ops"),
                (["--tem=ops", "./shop"], "Did you mean:  memfor --team=ops ./shop"),
                (["--repo", "work", "--ops"], "Did you mean:  memfor --repo work --team ops"),
                (["./shop", "--model", "opus", "--", "hi you"],
                 "For the harness:  memfor ./shop -- --model opus 'hi you'"),
                (["-c"], "For the harness:  memfor -- -c")):
            self.type_again(self.refused(*words, want=want))

    def test_a_word_that_is_a_folder(self):
        """A slash, a dot or `~`, asked before anything is said about spaces."""
        self.build("memories")
        self.folder("home", "My shop")
        for word, name in (("shop/", "shop"), ("./shop", "shop"), (self.shop, "shop"),
                           ("~/My shop/", "My shop"), ("../code", "code"), ("./shop/../shop", "shop")):
            said = self.opens(word)
            self.assertIn("memfor: %s, " % name, said)
        self.folder("code", "my.app")
        self.assertIn("memfor: my.app, ", self.opens("my.app"), "a dot is enough")
        self.assertIn("memfor: code, ", self.opens("."))
        self.assertIn("no project", self.opens("~"))
        said = self.refused("./shpo", want="there is no folder " + os.path.join(
            os.path.dirname(self.shop), "shpo"))
        self.assertNotIn("first message", said)
        self.assertFalse(os.path.exists("shpo"))
        self.type_again(self.refused("Fix the header.", want="memfor -- 'Fix the header.'"))
        self.type_again(self.refused("./shop", "fix", "it", want=(
            "Open this folder:      memfor ./shop\n", "memfor ./shop -- 'fix it'")))

    def test_a_folder_that_is_also_a_team(self):
        self.build("memories", "work")
        self.assertNotIn("The folder:", self.refused(
            "work/ui", want="The team:  memfor --team work/ui"))
        self.folder("code", "work", "ui")
        self.type_again(self.refused("work/ui", want=(
            "The team:    memfor --team work/ui", "The folder:  memfor ./work/ui")))
        self.folder("code", "ui")
        self.assertEqual(self.opens("./ui"), "memfor: ui, Claude Code, team personal "
                                             "(your default).\n")
        self.type_again(self.refused("ui", want=("The folder:  memfor ./ui",
                                                 "The team:    memfor --team ui")))

    def test_commands(self):
        """The first bare word. What stands around it belongs to the command."""
        code, _ = self.run_line("--team", "ops", "status", "--json", "x")
        self.assertEqual((code, self.given_to_status), (3, ["--team", "ops", "--json", "x"]))
        self.run_line("status", "--help", "--", "y")
        self.assertEqual(self.given_to_status, ["--help", "--", "y"])
        for word in set(teamname.RESERVED) - {"status", "help", "version"}:
            self.refused(word, want="memfor %s comes with a later version." % word)

    def test_a_wrong_word_is_told_also_without_settings(self):
        for text in (None, "{ rubbish"):
            if text:
                self.write(startcmd.mysettings.path(), text)
            self.refused("banana", want='no folder "banana"')
            self.refused("--model", want="memfor -- --model")
        self.refused(want="cannot be read")

    def test_a_setting_is_no_command(self):
        self.build("memories", "work")
        for words, want in (
                (["harness", "codex"], "memfor setup harness codex"),
                (["repo", "home", "../x"], "memfor setup repo home ../x"),
                (["repo"], "memfor setup repo NAME FOLDER"),
                (["harness"], "memfor setup harness claude"),
                (["team", "ops"], "memfor --team ops"),
                (["team", "new"], "agentware team create new"),
                (["project"], "a setting for one project comes with a later version")):
            self.refused(*words, want=want)


class ProjectTest(LineTestCase):

    def test_what_is_no_project(self):
        """There a chat would see everything, or nothing but memfor."""
        self.build("memories")
        for folder in ("~", self.tmp, os.path.abspath(os.sep), REPO_ROOT):
            self.assertEqual(self.opens(os.path.join(folder, "")),
                             "memfor: no project, Claude Code.\n")
            self.assertEqual(self.record()["PROJECT"], "")
            self.assertNotIn("AGENTWARE_INVOKED_FROM", self.opened[1])
        os.chdir(self.home)
        self.assertIn("no project", self.opens())
        self.assertIn("shop", self.opens(self.shop))
        self.assertEqual(self.record()["PROJECT"], self.shop)

    def test_the_folder_of_the_terminal(self):
        self.build("memories")
        os.chdir(self.shop)
        self.opens()
        self.assertEqual(self.opened[1]["AGENTWARE_INVOKED_FROM"], self.shop)
        with mock.patch.object(startcmd.mysettings, "real_folder",
                               side_effect=FileNotFoundError(2, "No such file")):
            self.refused(want="cannot be read: No such file")
            with mock.patch.object(startcmd.linkedpath, "here", lambda: None):
                self.refused(want="the folder in which this terminal stands has been removed.")

    def test_a_project_in_another_memory(self):
        self.build("memories", "work")
        self.refused(os.path.join(self.tmp, "work", "teams", "ops"),
                     want="A chat of personal cannot work there.")
        self.opens(os.path.join(self.tmp, "work", "teams", "ops"), "--team", "ops")


class StartTest(LineTestCase):

    def test_the_record(self):
        self.build("memories", "work")
        with open(os.path.join(self.folder("code", "shop", ".git"), "HEAD"), "w") as f:
            f.write("ref: refs/heads/main\n")
        said = self.opens("./shop", "--team", "work/ops", "--harness", "codex")
        self.assertRegex(said, "^%s\\n%s\n$" % (re.escape(
            "memfor: shop, Codex, team ops (you typed it)."), ASKS))
        record = self.record()
        want = {"KIND": "chat", "ROLE": "work", "TEAM_ID": "id-work-ops", "TEAM": "ops",
                "REPO_NAME": "work", "ME": "a.miller", "HARNESS": "codex",
                "PROGRAM": self.programs["codex"], "ENGINE": REPO_ROOT, "PROJECT": self.shop,
                "WHY": "typed", "PARENT": "", "PID": str(os.getpid()),
                "MEMORY": os.path.join(self.tmp, "work", "teams", "ops")}
        self.assertEqual({name: record[name] for name in want}, want)
        self.assertEqual(self.opened[0][0], self.programs["codex"])

    def test_a_chat_that_has_lost_its_session_opens_no_other(self):
        """`MEMFOR_START= memfor --team ui`, typed by an agent in a chat of ops, would
        read the notes of ui: inside a session with its record that is refused, too."""
        self.build("memories", "work", "client")
        self.opens("--team", "ops")
        self.opened = None  # and what it has opened goes on
        self.assertIn("lost its start record", self.refused("--team", "ui"))

    def test_why_this_team(self):
        self.build("memories")
        self.assertEqual(self.opens(), "memfor: code, Claude Code.\n", "never the word team")
        self.build("memories", "work")
        self.assertIn("team ui (MEMFOR_TEAM).", self.opens(env={"MEMFOR_TEAM": "ui"}))
        inside = self.session(cases.ALIVE)
        self.assertIn("team ops (same as this session).", self.opens(env=inside))
        self.assertEqual(self.record()["PARENT"],
                         startrecord.read(inside[startrecord.VARIABLE])["ID"])
        self.refused("--team", "personal", env=inside, want=(
            "this session is locked to ops, Claude Code.", "memfor --team personal"))
        os.remove(self.programs["claude"])
        self.refused(env=inside, want="the program is not at")

    def test_a_wrong_name_sets_nothing_up(self):
        self.build("memories", "work")
        ghost = os.path.join(self.tmp, "work", "teams", "persnal")
        for words, env, want in (
                (["--team", "persnal"], {}, "Did you mean:  memfor --team personal"),
                ([], {"MEMFOR_TEAM": "persnal"}, "(MEMFOR_TEAM)"),
                ([], {"AGENTWARE_KNOWLEDGE_DIR": ghost}, "(AGENTWARE_KNOWLEDGE_DIR)"),
                (["--repo", "wrk"], {}, 'no repository "wrk"'),
                (["--harness", "codx"], {}, 'no harness "codx"')):
            self.refused(*words, env=env, want=want)

    def test_what_a_start_needs(self):
        self.refused(want="nothing is set up")
        self.build("memories", ready=("claude",))
        self.refused("--harness", "codex", want="memfor setup harness codex")
        with mock.patch.dict(os.environ, PATH=self.folder("empty")):
            for system, name, want in (
                    ("darwin", "posix", ("brew", "install", "jq")),
                    ("win32", "nt", ("winget", "install", "-e", "--id", "jqlang.jq")),
                    ("linux", "posix", None)):
                with mock.patch.object(sys, "platform", system), \
                        mock.patch.object(os, "name", name):
                    self.assertEqual(startcmd._install_line("jq"), want)
            said = self.refused(want="memfor needs the program jq")
            self.assertEqual("Install it:" in said, startcmd._install_line("jq") is not None)
        with mock.patch.object(startcmd.gitenv, "find_program",
                               lambda name, _env: name == "dnf" or None), \
                mock.patch.object(sys, "platform", "linux"), mock.patch.object(os, "name", "posix"):
            self.assertEqual(startcmd._install_line("jq"),
                             ("sudo", "dnf", "install", "jq"))
        self.registry(os.path.join(self.tmp, "memories"), [("personal", "bo")])
        self.refused(want="you are no longer a member of")

    def test_options_of_the_harness(self):
        """What the module of the options is asked, and what is done with its answer."""
        self.build("memories")
        asked = []

        def options(record, project, role, words):
            asked.append((record["ID"], project, role, words))
            self.write(record.beside(".claude.json"), "{}")
            return harnessopts.Options(["--a", "b c"] + list(words), {
                "NEW": "1", "TAKEN": None, "AGENTWARE_CLI": "x"},
                (record.beside(".claude.json"),), ("memfor: one more line.",))

        said = self.opens("--role", "plan", "./shop", "--", "hi", "--", "-x",
                          options=options, env={"TAKEN": "1"})
        self.assertEqual(asked, [(self.record()["ID"], self.shop, "plan",
                                  ["hi", "--", "-x"])])
        line, env = self.opened
        self.assertEqual(line, [self.programs["claude"], "--a", "b c", "hi", "--", "-x"])
        self.assertEqual((env["NEW"], env["AGENTWARE_CLI"]), ("1", "claude"),
                         "what the start hands over wins")
        self.assertNotIn("TAKEN", env)
        self.assertEqual(said, "memfor: shop, Claude Code.\nmemfor: one more line.\n")

    def test_the_real_options_of_both(self):
        """The start and the module of the options fit together, for each harness."""
        self.build("memories", "work")
        self.opens("--team", "ops", "--role", "plan", "./shop", "--", "hi")
        line = self.opened[0]
        path = self.record().beside(".claude.json")
        self.assertEqual(line[1:], ["--settings", path, "--agent", "agentware-planner", "hi"])
        self.assertTrue(os.path.isfile(path))
        said = self.opens("--team", "ops", "--harness", "codex", "./shop", "--", "exec", "hi")
        line = self.opened[0]
        # On Windows no profile opens the project, so an option does, in front of the words.
        front = ["--add-dir", self.record()["PROJECT"]] if codexopts.WINDOWS else []
        self.assertEqual(line[1:4 + len(front)], front + ["exec", "hi", "-c"])
        self.assertIn("shell_environment_policy.set.AGENTWARE_KNOWLEDGE_DIR=" + json.dumps(
            self.record()["MEMORY"], ensure_ascii=False), line)
        if codexopts.WINDOWS:  # no profile holds there, so none is handed over
            self.assertFalse([w for w in line if "permissions" in w.partition("=")[0]])
            self.assertNotIn(saystart.told("no git"), said)
        else:
            self.assertIn('default_permissions="memfor"', line)
            self.assertIn(saystart.told("no git"), said)
        for role in startcmd.ROLES.values():
            self.assertTrue(os.path.isfile(
                os.path.join(REPO_ROOT, ".claude", "agents", role + ".md")))

    def test_a_word_that_opens_the_lock_is_refused(self):
        """And nothing of that start is left."""
        self.build("memories", "work")
        self.opens()
        self.refused("--", "--settings", "x.json", want="--settings does not go to Claude Code")
        self.refused("--", "--fork-session", want=(
            'to which team the chat of "--fork-session" belongs',
            "memfor -- --resume NUMBER"))
        said = self.refused("--harness", "codex", "--", "resume", "--last",
                            want="to which team the chat of \"resume --last\" belongs")
        self.assertIn("Go on with a chat by its number:  memfor -- resume NUMBER\n", said)

    def test_what_fails_after_the_record_takes_it_back(self):
        self.build("memories")
        self.opens()  # the folders of the records are there from now on

        def refuses(record, *_):
            self.write(record.beside(".claude.json"), "{}")
            raise startrecord.Refused("no name", option="--settings")

        self.refused(options=refuses, want="--settings needs a name.")
        for wrong in (PermissionError(13, "Permission denied"), FileNotFoundError(2, "gone")):
            def options(record, *_, wrong=wrong):
                raise wrong
            self.refused(options=options, want="Claude Code could not be opened: " + wrong.strerror)
        with mock.patch.object(startcmd.startrecord, "write", side_effect=OSError(28, "full")):
            self.refused(want="the record of this start cannot be written: full.")


class EnvironmentTest(LineTestCase):

    def test_outside_minus_the_named_list(self):
        self.build("memories")
        record = startrecord.write(self.mine())
        self.assertEqual(set(NEVER), startcmd._GONE)
        gone = dict.fromkeys(NEVER, "x")
        gone.update(MEMFOR_TEAM="x", MEMFOR_NEW="x", GIT_DIR="/y", GIT_CONFIG_COUNT="1")
        kept = {"PATH": "/bin", "HOME": "/h", "ANTHROPIC_MODEL": "m", "CODEX_HOME": "/c",
                "CLAUDE_CODE_USE_BEDROCK": "1", "CLAUDE_CODE_OAUTH_TOKEN": "t",
                "XDG_CONFIG_HOME": "/x", "GIT_CONFIG_GLOBAL": "/g", "GIT_CONFIG_SYSTEM": "/s",
                "GIT_CONFIG_NOSYSTEM": "1", "AWS_REGION": "r", "AGENTWARE_ORIGIN": "x",
                "GITHUB_TOKEN": "g", "ODD": "a\nb"}
        got = startcmd.environment(record, self.shop, None, dict(kept, PWD="/here", **gone))
        want = dict(kept, **startrecord.handover(record))
        want.update(PATH=os.path.join(REPO_ROOT, "scripts") + os.pathsep + "/bin",
                    AGENTWARE_INVOKED_FROM=self.shop, PWD=REPO_ROOT)
        self.assertEqual(got, want)
        self.assertNotIn("PWD", startcmd.environment(record, "", None, kept))
        if os.name == "nt":
            self.assertNotIn("Git_Dir", startcmd.environment(record, "", None, {"Git_Dir": "x"}))
        # What our .cmd file has set for itself goes, and what the person has set stays.
        name = "NODEFAULTCURRENTDIRECTORYINEXEPATH"
        for value, stays in (("memfor", False), ("1", True)):
            self.assertEqual(name in startcmd.environment(record, "", None, {name: value}), stays)

    def mine(self):
        root = os.path.join(self.tmp, "memories")
        return {"KIND": "chat", "ROLE": "work", "TEAM_ID": "id-memories-personal",
                "TEAM": "personal", "REPO_NAME": "memories", "REPO": root, "ME": "ana",
                "MEMORY": os.path.join(root, "teams", "personal"), "HARNESS": "claude",
                "PROGRAM": self.programs["claude"], "WHY": "only"}

    def test_the_session_can_use_what_it_gets(self):
        self.build("memories", "work")
        self.opens("--team", "ops", env={"MEMFOR_TEAM": "ui", "AGENTWARE_TEAM": "old",
                                         "AGENTWARE_ORG_ROOT": ""})
        with mock.patch.dict(os.environ, self.opened[1], clear=True):
            self.assertEqual(mayuse.may_use(None, True)["TEAM"], "ops")


class ChildTest(LineTestCase):
    """The way of Windows, with real programs; it goes on every system."""

    def test_its_folder_variables_and_code(self):
        out = os.path.join(self.tmp, "out")
        code = ("import json, os, sys\n"
                "json.dump([os.getcwd(), os.environ['X'], sys.argv[1:]], open(%r, 'w'))\n"
                "sys.exit(7)" % out)
        got = startcmd.open_child([sys.executable, "-c", code, "a b", 'c"d'], self.shop,
                                  dict(os.environ, X="1"))
        self.assertEqual(got, 7)
        self.assertEqual(json.loads(self.read(out)), [self.shop, "1", ["a b", 'c"d']])
        with self.assertRaises(OSError):
            startcmd.open_child([os.path.join(self.tmp, "none")], self.shop, None)

    def test_codes_that_no_program_can_pass_on(self):
        for ended, want in ((0, 0), (125, 125), (-9, 137), (0xC000013A, -1073741510)):
            child = mock.Mock(**{"wait.return_value": ended})
            with mock.patch.object(subprocess, "Popen", return_value=child):
                self.assertEqual(startcmd.open_child(["x"], self.shop, {}), want)

    def test_ctrl_c_is_for_the_harness(self):
        """memfor gets it too, goes on waiting, and the harness is not made deaf."""
        before = signal.getsignal(signal.SIGINT)
        seen = []

        def popen(*_, **__):
            signal.raise_signal(signal.SIGINT)
            seen.append(signal.getsignal(signal.SIGINT))
            return mock.Mock(**{"wait.return_value": 0})

        with mock.patch.object(subprocess, "Popen", popen):
            self.assertEqual(startcmd.open_child(["x"], self.shop, {}), 0)
        self.assertNotIn(seen[0], (signal.SIG_IGN, before), "an ignored one is inherited")
        self.assertIs(signal.getsignal(signal.SIGINT), before)

    def test_which_way(self):
        self.assertEqual(startcmd.WAITS, os.name == "nt")
        with mock.patch.object(startcmd, "WAITS", True), \
                mock.patch.object(startcmd, "open_child", return_value=5) as child:
            self.assertEqual(startcmd.open_harness(["x"], {"A": "1"}), 5)
        child.assert_called_once_with(["x"], REPO_ROOT, {"A": "1"})


if __name__ == "__main__":
    unittest.main()
