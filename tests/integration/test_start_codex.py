"""The chats of the real Codex: which one may go on, what one leaves behind, and which words
it knows. What a start closes for it: `test_start_harness.py`.
"""

from tests.e2e.fake_model import HELPER, FakeModel
from tests.integration._harness_support import HarnessTestCase
from tests.integration.test_harness_present import LIMIT
from tests.integration.test_start_harness import writing

import json
import os
import re
import shutil
import subprocess
import tomllib
import unittest
from unittest import mock

from _ci_gate import leave_to_start_yml as load_tests  # noqa: F401

import agentware_lib.core.startrecord as startrecord
import agentware_lib.ops.codexopts as codexopts
import agentware_lib.ops.gitlists as gitlists
import agentware_lib.ops.startcmd as startcmd

NT = os.name == "nt"
#: Without a sandbox, on Windows, Codex asks before each command, and nobody can answer.
FREELY = ["--yolo"] if NT else []
#: All names in the shell of Codex on Windows.
PYTHON_ENV = "python -c 'import os; print(*os.environ, sep=chr(10))'"
LEARN = ' learn --topic %s --summary s --tags a --content "a new note"'
#: What each shell sets, and what Codex sets so that no command waits at a pager or writes
#: colours: in a next start nothing of it says whose chat it is.
OF_ITS_OWN = ("PWD", "OLDPWD", "SHLVL", "SHELL", "_", "PAGER", "GH_PAGER", "NO_COLOR",
              "COLORTERM", "LC_ALL", "LC_CTYPE")


class CodexChatTestCase(HarnessTestCase):
    harness = "codex"
    own = ""        # what the person has set, in front of the tables

    def setUp(self):
        super().setUp()
        self.codex = self.folder("ana", ".codex")
        os.environ.pop("CODEX_HOME", None)
        if NT:                  # there it asks Windows for the home folder, no variable
            os.environ["CODEX_HOME"] = self.codex
        self.saving_rules()
        self.agentware = "python '%s/scripts/agentware'" % self.engine if NT else "agentware"

    def stand_in(self, model):
        self.write(self.codex + "/config.toml", self.own + model.codex_toml())
        return {}

    def number(self):
        """The number of the chat that Codex has just had."""
        return re.search(r'"thread_id":\s*"([0-9a-f-]{36})"', self.said).group(1)

    def note(self, topic):
        return os.path.join(self.ops, "learnings", topic + ".md")


class ChatTest(CodexChatTestCase):

    def test_a_chat_belongs_to_the_team_in_which_it_began(self):
        """No hook of ours runs in Codex: the first command of memfor notes the chat."""
        self.others()
        model = self.open([("shell", self.agentware + LEARN % "one")], "exec", "--json", "hi",
                          *FREELY)
        self.assertTrue(os.path.isfile(self.note("one")), model.answers())
        number = self.number()
        known = startrecord.chat(number)
        self.assertEqual((known["TEAM_ID"], known["HARNESS"]), ("id-ops", "codex"))
        # It goes on in a later start of this team, and in none of another one.
        one = "shell", "echo this step was done in the first start"
        model = self.open([one, ("shell", self.agentware + LEARN % "two")], "exec", "--json",
                          "resume", number, "go on", *FREELY)
        self.assertEqual(self.number(), number)
        self.assertTrue(os.path.isfile(self.note("two")), model.answers())
        self.assertNotEqual(startrecord.chat(number)["START"], known["START"])
        with self.assertRaises(startrecord.Refused) as caught:
            codexopts.argv(self.record(HARNESS="codex", TEAM="ui", TEAM_ID="id-ui",
                                       MEMORY=self.ui), "", "work", ["resume", number],
                           self.loaded(), "x", {})
        self.assertEqual(caught.exception.situation, "other chat")

    def test_an_old_chat(self):
        """From before memfor. With one memory it goes on. With two nobody knows its team:
        a start refuses it, and if it gets in all the same (`/resume` on the screen of
        Codex) no command of memfor reads or saves for it. H5."""
        with FakeModel() as model:
            self.stand_in(model)
            ran = subprocess.run(self.program + ["exec", "--json", "a marker of before"],
                                 cwd=self.engine, stdin=subprocess.DEVNULL,
                                 stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                 timeout=LIMIT)
        self.said = ran.stdout.decode("utf-8", "replace")
        number = self.number()
        self.open([("shell", self.agentware + LEARN % "one")], "exec", "--json", "resume",
                  number, "hi", *FREELY)
        self.assertTrue(os.path.isfile(self.note("one")), self.said)
        os.remove(os.path.join(startrecord.chats(), number))
        self.others()
        with FakeModel() as model:
            with self.assertRaises(startrecord.Refused) as caught:
                self.open([], "exec", "resume", number, "hi")
            self.assertEqual((caught.exception.situation, model.requests), ("other chat", []))
        done = [("shell", "echo this step was done before")]
        for words in ([FREELY] if NT else [[], ["--yolo"]]):
            with mock.patch.object(codexopts, "_chat_is_ours"):     # the check of the start
                model = self.open(done + [("shell", self.agentware + LEARN % "two"),
                                          ("shell", self.agentware + " recall note")],
                                  "exec", "--json", "resume", number, "hi", *words)
            self.assertIn("a marker of before", json.dumps(model.requests))
            for answer in model.answers()[len(done):]:
                self.assertIn("this chat (%s) belongs to another team." % number, answer)
            self.assertFalse(os.path.exists(self.note("two")))
            self.assertFalse(startrecord.has_file(number))
            done *= 3

    def test_a_sandbox_of_the_person_in_a_chat_that_goes_on(self):
        """`exec resume` and `exec fork` know neither --add-dir nor --sandbox. In front of
        them both have to be accepted, and to count, too: without a project nothing says
        that it is open, and there the same command fails."""
        theirs = ('sandbox_mode = "workspace-write"\nsandbox_workspace_write = '
                  '{exclude_slash_tmp = true, exclude_tmpdir_env_var = true}\n')
        full = 'sandbox_mode = "danger-full-access"\n'
        cases = [("", "work", ["--yolo"], self.shop, True), (full, "work", [], self.shop, True),
                 (full, "plan", [], self.shop, False)]
        if not NT:          # there each command would ask
            cases += [(theirs, "work", [], self.shop, True), (theirs, "work", [], "", False)]
        for own, role, words, project, written in cases:
            self.own = own
            for going_on in ("", "resume", "fork"):
                with self.subTest(own=own, role=role, project=project, going_on=going_on):
                    self.writes(going_on, words, role, project, written)

    def writes(self, going_on, words, role, project, written):
        path, before, steps = os.path.join(self.shop, "new"), [], []
        if going_on:        # begun without the project: Codex keeps what a chat had open
            self.open([], "exec", "--json", "hi", *words, project="")
            before, steps = [going_on, self.number()], [("shell", "echo done before")]
        self.open(steps + [("shell", writing(path))], "exec", "--json", *before, *words, "go",
                  role=role, project=project)
        self.assertEqual(os.path.exists(path), written, self.said)
        if written:
            os.remove(path)

    def test_no_second_copy_of_a_prompt(self):
        """Codex keeps the conversation, memfor only the notes. H2."""
        for project in (self.shop, ""):
            self.open([("shell", self.agentware + LEARN % "one")], "exec", "--json",
                      "a marker-of-this-prompt", *FREELY, project=project)
        found = []
        for folder, _names, files in os.walk(self.tmp):
            for path in (os.path.join(folder, name) for name in files):
                with open(path, "rb") as f:
                    if b"marker-of-this-prompt" in f.read():
                        found.append(path)
        self.assertTrue(found)
        self.assertEqual([p for p in found if not p.startswith(self.codex + os.sep)], [])

    def test_the_marks_of_a_chat(self):
        """What Codex sets in the shells of a chat, and of its helper, does not reach the
        next start. A name that a newer one adds is red here: it belongs into the list of
        startcmd, or into OF_ITS_OWN if each chat sets it anew."""
        ask = PYTHON_ENV if NT else "env"
        model = self.open([("shell", ask), ("spawn_agent", {"message": HELPER}),
                           ("shell", "sleep 8")], "exec", "--json", "hi", *FREELY,
                          helper=[("shell", ask)])
        before = set(self.environ) | set(OF_ITS_OWN) | self.of_a_login()
        for said in (model.answers()[0], model.answers(helper=True)[0]):
            inside = set(re.findall(r"^(\w+)(?:=|\r?$)", said.partition("Output:\n")[2], re.M))
            self.assertIn("CODEX_THREAD_ID", inside)
            new = {name for name in inside - before
                   if name not in startcmd._GONE and name not in gitlists.PLACES
                   and not name.startswith(startcmd._GONE_BEGINNINGS)}
            self.assertEqual(new, set())


    def of_a_login(self):
        """The names that the settings of this computer give to every new shell. On Windows
        each PowerShell makes itself the list of its folders, and nothing else counts."""
        if NT:
            shell = shutil.which("pwsh") or shutil.which("powershell")
            said = subprocess.run([shell, "-NoProfile", "-Command", PYTHON_ENV],
                                  env=self.environ, stdin=subprocess.DEVNULL,
                                  stdout=subprocess.PIPE, timeout=LIMIT).stdout.decode()
            return {"PSMODULEPATH"}.intersection(said.split())
        import pwd
        said = subprocess.run([pwd.getpwuid(os.getuid()).pw_shell, "-lc", "env"],
                              env=self.environ, stdin=subprocess.DEVNULL,
                              stdout=subprocess.PIPE, timeout=LIMIT).stdout.decode()
        return set(re.findall(r"^(\w+)=", said, re.M))


class WordsAndSettingsTest(CodexChatTestCase):

    def test_every_option_that_takes_a_word(self):
        """One that is missing in codexopts makes its word a subcommand, and a chat of
        another team behind it is not seen."""
        found, several = set(), set()
        for command in ([], ["exec"], ["resume"], ["fork"], ["agents"], ["review"],
                        ["exec", "resume"], ["exec", "fork"], ["exec", "review"]):
            said = subprocess.run(self.program + command + ["--help"], cwd=self.engine,
                                  stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                  timeout=LIMIT, check=True).stdout.decode()
            for short, long, more in re.findall(
                    r"^ +(?:(-\w), +)?(--[\w-]+) <[^>]+>(\.\.\.)?", said, re.M):
                (several if more else found).update(filter(None, (short, long)))
        self.assertIn("--sandbox", found)
        self.assertEqual(found - codexopts.WITH_VALUE - set(codexopts.IMAGES), set())
        self.assertEqual(several, set(codexopts.IMAGES))

    def test_codex_reads_its_settings_as_python_does(self):
        """For a Python before 3.11, which has no reader for TOML."""
        path = self.write(self.codex + "/config.toml", """
developer_instructions = \"\"\"
Be "kind" \\u00fc
\"\"\"
sandbox_mode = "read-only"
[shell_environment_policy]
include_only = ["PATH"]
[windows]
sandbox = "unelevated"
[mcp_servers.notes]
command = "agentware"
args = ["mcp"]
""")
        before = sorted(os.listdir(os.path.dirname(path)))
        said = codexopts._read_with_codex(path, self.program[0])
        with open(path, "rb") as f:
            want = tomllib.load(f)
        for key in ("developer_instructions", "sandbox_mode"):
            self.assertEqual(said[key], want[key])
        for key, name in (("shell_environment_policy", "include_only"),
                          ("windows", "sandbox")):
            self.assertEqual(said[key][name], want[key][name])
        for name in ("command", "args"):
            self.assertEqual(said["mcp_servers"]["notes"][name],
                             want["mcp_servers"]["notes"][name])
        self.assertEqual(sorted(os.listdir(os.path.dirname(path))), before)
        self.write(path, "sandbox_mode = ")
        with self.assertRaises(ValueError):
            codexopts._read_with_codex(path, self.program[0])


if __name__ == "__main__":
    unittest.main()
