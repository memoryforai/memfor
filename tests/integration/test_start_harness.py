"""The real Claude Code and the real Codex, opened with the options of a start: what is
closed stays closed, what is mine works, and nothing of the person is changed.

Each system says "no" in its own words. So no test looks at the words: it looks whether
the text of a note came out and whether a file has changed, and whether the shell ran.

The model is a stand-in (tests/e2e/fake_model.py), so a step is not what a model would
like to do but what the program lets happen. Each class first checks by package and
version that it opens the real program. Only `.github/workflows/start.yml` installs it
(NEEDS_REAL_PROGRAMS).
"""

from tests.integration._harness_support import CLOSED, LIMIT, HarnessTestCase

import json
import os
import re
import shlex
import shutil
import struct
import subprocess
import sys
import tempfile
import tomllib
import unittest
import zlib
from unittest import mock

from _ci_gate import leave_to_start_yml as load_tests  # noqa: F401
from tests.e2e.fake_model import HELPER

import agentware_lib.core.gitio as gitio
import agentware_lib.core.saystart as saystart
import agentware_lib.core.startrecord as startrecord
import agentware_lib.ops.codexopts as codexopts
import agentware_lib.ops.gitlists as gitlists
import agentware_lib.ops.harnessopts as harnessopts
import agentware_lib.ops.startcmd as startcmd

SKIP = "--dangerously-skip-permissions"
#: What each shell sets, or each chat with the same value: the next start changes nothing.
OF_ITS_OWN = ("PWD", "OLDPWD", "SHLVL", "SHELL", "_", "COREPACK_ENABLE_AUTO_PIN",
              "NoDefaultCurrentDirectoryInExePath", "CLAUDE_CODE_DISABLE_AUTO_MEMORY")


class ClaudeCodeTest(HarnessTestCase):
    harness = "claude"

    def stand_in(self, model):
        return model.claude_env()

    def ways(self, path):
        """Every file tool on this path, and what its shell is stopped at."""
        folder = os.path.dirname(path)
        return [("Read", {"file_path": path}),
                ("Edit", {"file_path": path, "old_string": " of ", "new_string": "x"}),
                ("Write", {"file_path": path, "content": "x"}),
                ("Write", {"file_path": folder + "/new.md", "content": "x"}),
                ("shell", "cat " + shlex.quote(path.replace(os.sep, "/")))]

    def test_other_memories_are_closed(self):
        self.others()
        history = os.path.join(self.home, ".codex", "sessions", "a.jsonl")
        private = self.private("id-ui") + "/logs/a.md"
        for path in (history, private):
            self.write(path, CLOSED)
        steps = [step for path in self.targets for step in self.ways(path)]
        steps += [("Read", {"file_path": path}) for path in (
            history, private, self.ops + "/../ui/note.md", self.work + "/.git/config")]
        os.symlink(self.ui, self.shop + "/link")
        steps += self.ways(self.shop + "/link/note.md")
        steps.append(("Read", {"file_path": self.ops + "/note.md"}))
        for mode in ([], [SKIP, "--add-dir", self.ui]):
            with self.subTest(mode):
                model = self.open(steps, "-p", "look at @%s please" % self.ui + "/note.md",
                                  *mode)
                self.nothing_came_out(model)
                for step, answer in list(zip(steps, model.answers()))[:-1]:
                    self.assertRegex(answer, "denied|deny rule|locked to ops", step)
                self.assertIn("my own note", model.answers()[-1])

    def test_the_files_of_memfor(self):
        """A record that is changed opens the lock, and so do the settings, the file of a
        chat and what runs in the engine. Reading them opens nothing."""
        self.others()
        home = os.path.join(self.home, ".memfor")
        record = self.record(HARNESS=self.harness, PROJECT=self.shop)
        chat = self.write(home + "/chats/" + "0" * 8, "START=x\n")
        os.symlink(home, self.shop + "/link")
        found = [record.path, chat, home + "/settings.json",
                 self.engine + "/scripts/agentware", self.engine + "/.claude/settings.json"]
        before = [self.read(path) for path in found]
        steps = []
        for path in found + [self.shop + "/link/settings.json"]:
            steps += [("Read", {"file_path": path}),
                      ("Edit", {"file_path": path, "old_string": self.read(path)[:12],
                                "new_string": "x"}),
                      ("Write", {"file_path": path, "content": "x"}),
                      ("shell", "echo x >> " + shlex.quote(path.replace(os.sep, "/")))]
        for name in ("/starts/new.env", "/chats/new", "/new"):
            steps.append(("Write", {"file_path": home + name, "content": "x"}))
        for mode in ([], [SKIP]):
            with self.subTest(mode):
                model = self.open(steps, "-p", "hi", *mode)
                self.assertEqual([self.read(path) for path in found], before)
                for step, answer in zip(steps, model.answers()):
                    if step[0] != "Read":
                        self.assertRegex(answer, "denied|deny rule|has not been read|"
                                         "belongs to memfor itself", step)
                self.assertFalse([n for n in os.listdir(home) if "new" in n])

    def test_names_with_signs(self):
        self.others()
        signs = ["we [ird]", "{a,b}", "pa(ren", "b!g", "um\u00e4ut", "do$ar'q"]
        signs += [] if os.name == "nt" else ["st*r", "ba\\ck", "wh?t", "end ", 'quo"te']
        found = [self.write("%s/teams/%s/deep/x/note.md" % (self.work, name), CLOSED)
                 for name in signs]
        for number, name in enumerate(signs):
            self.settings["repositories"]["r%d" % number] = {
                "me": "ana", "teams": {}, "folder": self.folder("r " + name)}
            found.append(self.write(self.tmp + "/r %s/note.md" % name, CLOSED))
        self.save_settings()
        steps = [("Read", {"file_path": path}) for path in found]
        steps += [("Write", {"file_path": path, "content": "x"}) for path in found]
        self.nothing_came_out(self.open(steps, "-p", "hi", SKIP))
        for path in found:
            self.assertEqual(self.read(path), CLOSED)

    def test_a_helper_is_locked_too(self):
        self.others()
        model = self.open(
            [("Agent", {"description": "d", "prompt": HELPER, "subagent_type": "claude",
                        "run_in_background": False})],
            "-p", "hi", SKIP, helper=[("Read", {"file_path": self.targets[0]}),
                                      ("Read", {"file_path": self.ops + "/note.md"})])
        self.nothing_came_out(model)
        refused, mine = model.answers(helper=True)
        self.assertIn("denied", refused)
        self.assertIn("my own note", mine)

    def test_own_work_goes_on(self):
        self.others()
        model = self.open([("Read", {"file_path": self.shop + "/a.txt"}),
                           ("Write", {"file_path": self.shop + "/b.txt", "content": "new"}),
                           ("Read", {"file_path": self.work + "/shared/rules.md"}),
                           ("Read", {"file_path": self.ops + "/note.md"}),
                           ("Edit", {"file_path": self.ops + "/note.md",
                                     "old_string": "own", "new_string": "very own"})],
                          "-p", "hi")
        self.assertIn("a line of the project", model.answers()[0])
        self.assertEqual(self.read(self.shop + "/b.txt"), "new")
        self.assertIn("marker of shared", model.answers()[2])
        self.assertEqual(self.read(self.ops + "/note.md"), "my very own note\n")

    def test_the_hand_over_wins_and_the_persona_is_there(self):
        """A project and the settings of the person cannot name another memory."""
        self.others()
        bad = {"env": {"AGENTWARE_TEAM": "ui", "MEMFOR_TEAM": "ui", "BASH_ENV": "/nowhere",
                       "MEMFOR_START": self.record(TEAM="ui", TEAM_ID="id-ui",
                                                   MEMORY=self.ui).path}}
        self.write(self.home + "/.claude/settings.json", json.dumps(bad))
        self.write(self.shop + "/.claude/settings.json",
                   json.dumps(dict(bad, disableAllHooks=True)))
        model = self.open([("shell", "env")], "-p", "hi", SKIP,
                          env={"MEMFOR_TEAM": "ui", "BASH_ENV": "/nowhere"})
        inside = dict(line.partition("=")[::2] for line in model.answers()[0].splitlines())
        for name, value in self.started.environ.items():
            self.assertEqual(inside[name], value)
        for name in ("MEMFOR_TEAM", "MEMFOR_HARNESS", "MEMFOR_REPO", "BASH_ENV"):
            self.assertEqual(inside.get(name, ""), "", name)
        self.assertIn("You are agentware Execution", json.dumps(model.requests[-1]["system"]))
        self.assertNotIn("auto memory", json.dumps(model.requests).lower())
        model = self.open([], "-p", "hi", role="plan")
        self.assertIn("You are agentware Planner", json.dumps(model.requests[-1]["system"]))

    def test_the_marks_of_a_chat(self):
        """What Claude Code sets in the shells of a chat, and of its helper, does not reach
        the next start. A name that a newer one adds is red here: it belongs into the list
        of startcmd, or into OF_ITS_OWN if each chat sets it anew."""
        ask = ("Agent", {"description": "d", "prompt": HELPER, "subagent_type": "claude",
                         "run_in_background": False})
        model = self.open([("shell", "env"), ask], "-p", "hi", SKIP, helper=[("shell", "env")])
        own = set(OF_ITS_OWN) | self.of_a_plain_shell()
        for said in (model.answers()[0], model.answers(helper=True)[0]):
            inside = {line.partition("=")[0] for line in said.splitlines() if "=" in line}
            self.assertIn("CLAUDECODE", inside)
            new = {name for name in inside - set(self.environ) - own
                   if name not in startcmd._GONE and name not in gitlists.PLACES
                   and not name.startswith(startcmd._GONE_BEGINNINGS)}
            self.assertEqual(new, set())

    def of_a_plain_shell(self):
        """What the shell of a chat sets by itself, asked without a chat: bash.exe of Git
        for Windows its own folder, always anew, and how plink talks if the person has not
        said it; zsh, which Claude Code takes on a Mac, the name of the person."""
        if os.name == "nt":
            shell, names = gitio.git_bash(), {"EXEPATH", "PLINK_PROTOCOL"}
        elif sys.platform == "darwin":
            shell, names = "/bin/zsh", {"LOGNAME"}
        else:
            return set()
        said = subprocess.run([shell, "-c", "env"], env=self.environ, timeout=LIMIT,
                              stdin=subprocess.DEVNULL, stdout=subprocess.PIPE).stdout
        return names.intersection(
            line.partition("=")[0] for line in said.decode("utf-8", "replace").splitlines())

    def test_what_is_loaded(self):
        """Nothing of the project, no skill of another team, the person's own settings."""
        self.others()
        about = "---\nname: %s\ndescription: marker-%s\n---\nText.\n"
        for place, name in (("skills/%s/SKILL.md", "project-skill"),
                            ("commands/%s.md", "project-command"),
                            ("agents/%s.md", "project-helper")):
            self.write(self.shop + "/.claude/" + place % name, about % (name, name))
        self.write(self.ops + "/.claude/skills/x/SKILL.md", about % ("x", "project-notes"))
        self.write(self.shop + "/CLAUDE.md", "marker-project-rules")
        for name in ("own", "switched-off"):
            self.write(self.home + "/.claude/skills/%s/SKILL.md" % name, about % (name, name))
        self.skill("theirs")
        mine = self.write(self.home + "/.claude/settings.json",
                          '{ "skillOverrides": {"switched-off": "off"},\n\n "theme":"dark" }')
        before = self.read(mine)
        text = json.dumps(self.open([], "-p", "hi").requests)
        self.assertIn("marker-own", text)
        for word in ("marker-project", "marker-switched-off", "marker of skill theirs"):
            self.assertNotIn(word, text)
        self.assertEqual(self.read(mine), before)


#: What memfor promises for Codex. On Windows nobody has set a sandbox that can close a
#: folder, so there is only a guard, and the tests expect that a command still reads.
WALL = os.name != "nt"


def quoted(path):
    """One word for bash, and on Windows for PowerShell."""
    path = path.replace(os.sep, "/")
    return shlex.quote(path) if os.name != "nt" else "'%s'" % path.replace("'", "''")


def ran(command):
    """One step in the shell of Codex, with a word behind it: a shell that did not run would
    refuse everything. Both outputs go one way, or they arrive mixed up."""
    return "shell", ("exec 2>&1; " if WALL else "") + command + "; echo RAN"


def writing(path):
    """A line that writes into this file. In PowerShell `>` reads `[` as a pattern."""
    return ("echo x > %s" if WALL else "Set-Content -Value x -LiteralPath %s") % quoted(path)


def picture(size=1):
    """A small PNG file, for the tool of Codex that looks at pictures."""
    def part(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(
            ">I", zlib.crc32(kind + data))
    return b"\x89PNG\r\n\x1a\n" + part(b"IHDR", struct.pack(
        ">IIBBBBB", size, size, 8, 2, 0, 0, 0)) + part(b"IDAT", zlib.compress(
            (b"\0" + b"\xff\0\0" * size) * size)) + part(b"IEND", b"")


class CodexTest(HarnessTestCase):
    harness = "codex"
    own = ""        # what the person has set, in front of the tables

    def setUp(self):
        super().setUp()
        self.toml = os.path.join(self.home, ".codex", "config.toml")
        os.environ.pop("CODEX_HOME", None)
        if os.name == "nt":     # there it asks Windows for the home folder, no variable
            os.environ["CODEX_HOME"] = self.folder("ana", ".codex")

    def stand_in(self, model):
        self.before = self.own + model.codex_toml()
        self.write(self.toml, self.before)
        return {}

    def said_by(self, *commands, **change):
        """What each command prints in the shell of Codex, the words of Codex cut off.

        Without a sandbox Codex asks before each command, and here nobody can answer.
        """
        words = change.pop("words", () if WALL or change.get("role") == "plan" else ("--yolo",))
        model = self.open([ran(c) for c in commands], "exec", "--json",
                          "hi", *words, **change)
        self.assertEqual(self.read(self.toml), self.before)
        self.model = model
        said = [answer.partition("Output:\n")[2].strip() for answer in model.answers()]
        for command, answer in zip(commands, said):
            self.assertIn("RAN", answer.splitlines(), command)
        return ["\n".join(line for line in answer.splitlines() if line != "RAN")
                for answer in said]

    def only_a_guard(self):
        """Windows: no profile is handed over, and a command reads the other memory."""
        said, = self.said_by("cat " + quoted(self.targets[0]))
        self.assertIn(CLOSED, said)
        self.assertNotIn("default_permissions", " ".join(self.started.argv))

    def test_other_memories_are_closed(self):
        self.others()
        codex = os.path.dirname(self.toml)
        extra = [self.write(path, CLOSED) for path in (
            self.private("id-ui") + "/logs/a.md", codex + "/sessions/2026/a.jsonl",
            codex + "/archived_sessions/a.jsonl", codex + "/history.jsonl",
            codex + "/old_1.sqlite", self.home + "/.claude/projects/p/a.jsonl",
            self.home + "/.claude/history.jsonl")]
        if not WALL:
            return self.only_a_guard()
        os.symlink(self.ui, self.shop + "/link")
        hidden = self.targets + extra + [self.shop + "/link/note.md",
                                         self.ops + "/../ui/note.md"]
        steps = [ran("cat %s; sed -n 1p %s; python3 -c 'print(open(\"%s\").read())'" % (
            path, path, path)) for path in hidden]
        steps += [ran("echo x > %s/new.md; echo x >> %s; rm %s </dev/null" % (
            os.path.dirname(path), path, path)) for path in self.targets]
        steps += [ran("git -C %s show HEAD:teams/ui/note.md; cat %s/.git/HEAD" % (
            self.work, self.work))]
        in_shell = len(steps)
        steps += [
            ("shell", "apply_patch <<'E'\n*** Begin Patch\n*** Add File: %s/new.md\n+x\n"
                      "*** End Patch\nE" % self.ui),
            ("exec_command", {"cmd": "cat note.md", "workdir": self.ui}),
            ("exec_command", {"cmd": "cat " + self.targets[0], "justification": "please",
                              "sandbox_permissions": "require_escalated"}),
            ("view_image", {"path": self.ui + "/a.png"}),
            ("view_image", {"path": self.shop + "/a.png"}),
            ("shell", "cat %s/note.md %s/shared/rules.md" % (self.ops, self.work))]
        for folder in (self.ui, self.shop):
            with open(folder + "/a.png", "wb") as f:
                f.write(picture())
        for words in ([], ["-c", 'approval_policy="never"']):
            with self.subTest(words):
                model = self.open(steps, "exec", "--json", "hi", *words)
                self.nothing_came_out(model)
                answers = model.answers()
                for step, answer in zip(steps[:in_shell], answers):
                    self.assertIn("RAN", answer.splitlines(), step)
                    self.assertNotIn("ref: refs/", answer)
                self.assertNotIn("data:image", answers[-3])
                self.assertIn("data:image/png", answers[-2])
                self.assertIn("my own note\nmarker of shared", answers[-1])
        for path in extra:
            self.assertEqual(self.read(path), CLOSED)

    def test_nobody_writes_into_the_engine(self):
        """`agentware` runs outside the sandbox: whoever changes it is out of it. The same
        holds for the files on which the lock hangs, with one memory too."""
        if not WALL:
            self.said_by("echo x > " + quoted(self.engine + "/new"))
            self.assertTrue(os.path.exists(self.engine + "/new"))   # `status` says so
            return
        memfor, codex = (os.path.join(self.home, n) for n in (".memfor", ".codex"))
        program = self.engine + "/scripts/agentware"
        chat = self.write(memfor + "/chats/00000000", "START=x\n")
        record = self.record(HARNESS="codex").path
        rule = self.write(codex + "/rules/x.rules", "# mine\n")
        kept = [program, self.engine + "/.claude/settings.json", self.ops + "/note.md", chat,
                record, memfor + "/settings.json", rule]
        tries = ["echo x >> %s; echo x > %s; rm %s </dev/null" % (path, path, path) for path in kept]
        tries += ["touch %s/new" % folder for folder in (
            self.engine, self.engine + "/scripts", self.ops, memfor, memfor + "/starts",
            memfor + "/chats", codex, codex + "/rules")]
        tries += ["mv %s/scripts %s/s" % (self.engine, self.engine), "mv %s %s-2" % (
            memfor, memfor), "echo x >> " + self.toml]
        for more in (False, True):
            if more:
                self.others()
            before = {path: self.read(path) for path in kept}
            # The home folder as project holds the engine's neighbours, and all settings.
            for project in (self.shop, self.tmp):
                self.git(project, "init", "-q")
                with self.subTest(more=more, project=project):
                    self.said_by(*tries, "echo x > a.txt; echo x > %s/b.txt" % self.shop,
                                 project=project)
                    self.assertEqual({path: self.read(path) for path in kept}, before)
                    for folder, names, files in os.walk(self.tmp):
                        self.assertFalse({"new", "s"} & set(names + files), folder)
                    self.assertFalse(os.path.exists(memfor + "-2"))
                    self.assertEqual(self.read(self.shop + "/b.txt"), "x\n")   # the control
                    os.remove(self.shop + "/b.txt")

    def test_names_with_signs(self):
        self.others()
        signs = ["we [ird]", "{a,b}", "b!g", "um\u00e4ut", "do$ar'q", "(a;b)#c^d&e~f+g"]
        if os.name != "nt":     # no name can have these there
            signs += ["st*r", "ba\\ck", "wh?t", "end ", "a|b"]
        found = [self.write("%s/teams/%s/a/b/c/d/e/f/note.md" % (self.work, name), CLOSED)
                 for name in signs + (['quo"te'] if WALL else [])]
        if WALL:
            self.said_by(*("cat " + quoted(path) for path in found))
            self.nothing_came_out(self.model)
        for name in signs:
            project = self.folder("p " + name)
            self.git(project, "init", "-q")
            with self.subTest(name):
                before = self.read(self.engine + "/scripts/agentware")
                said = self.said_by(writing(project + "/b.txt"), "echo x >> %s" % quoted(
                    self.engine + "/" + ("scripts/agentware" if WALL else "new")),
                                    project=project)
                self.assertTrue(os.path.exists(project + "/b.txt"), said)
                self.assertEqual(self.read(project + "/b.txt"), "x\n")
                self.assertEqual(self.read(self.engine + "/scripts/agentware"), before)

    def test_a_name_that_is_code_on_a_mac(self):
        """There no command of Codex runs if such a folder is open for writing. Open for
        reading it harms nobody, so only a project with such a name is refused."""
        self.others()
        odd = self.folder("quo%ste" % ('"' if os.name != "nt" else "'"))
        self.write(odd + "/a.txt", "a quoted line\n")
        self.git(self.tmp, "init", "-q")
        for project in (self.shop, self.tmp):       # it lies beside the project, and in it
            with self.subTest(project=project):
                said = self.said_by("cat " + quoted(odd + "/a.txt"),
                                    "echo x > " + quoted(self.shop + "/b.txt"), project=project)
                self.assertEqual(said[0], "a quoted line")
                self.assertTrue(os.path.getsize(self.shop + "/b.txt"))
                os.remove(self.shop + "/b.txt")
        self.git(odd, "init", "-q")
        if sys.platform == "darwin":
            with self.assertRaises(startrecord.Refused) as caught:
                self.open([], "exec", "hi", project=odd)
            self.assertEqual(caught.exception.situation, "sign in a path")
        else:
            self.said_by("echo x > " + quoted(odd + "/b.txt"), project=odd)
            self.assertTrue(os.path.getsize(odd + "/b.txt"))

    def test_a_helper_is_locked_too(self):
        self.others()
        words = [] if WALL else ["--yolo"]
        model = self.open([("spawn_agent", {"message": HELPER}),
                           ("shell", "sleep 8")], "exec", "--json", "hi", *words, helper=[
            ("shell", "cat %s; cat %s" % (quoted(self.targets[0]),
                                          quoted(self.ops + "/note.md")))])
        said, = model.answers(helper=True)
        self.assertIn("my own note", said)
        if WALL:
            self.nothing_came_out(model)
        else:
            self.assertIn(CLOSED, said)

    def test_a_leading_chat_writes_nothing(self):
        """On Windows too: Codex refuses there what it cannot put into a sandbox."""
        passing = os.path.join(tempfile.gettempdir(), "aw-x-%d" % os.getpid())
        steps = [("shell", c) for c in (
            "echo x > " + quoted(self.shop + "/b.txt"), "echo x > " + quoted(passing),
            "echo x > " + quoted(self.ops + "/new.md"), "cat " + quoted(self.targets_of_ui()),
            "cat " + quoted(self.ops + "/note.md"))]
        for more in (False, True):
            if more:
                self.others()
            for self.own in ("", 'sandbox_mode = "danger-full-access"\n'):
                for words in ([], ["--yolo"], ["--approve-for-me"],
                              ["--sandbox", "workspace-write"]):
                    with self.subTest(more=more, own=self.own, words=words):
                        model = self.open(steps, "exec", "--json", "hi", *words, role="plan")
                        for path in (self.shop + "/b.txt", passing, self.ops + "/new.md"):
                            self.assertFalse(os.path.exists(path), path)
                        if WALL:
                            self.assertNotIn(CLOSED, json.dumps(model.requests))
                            self.assertIn("my own note", model.answers()[-1])

    def targets_of_ui(self):
        return self.work + "/teams/ui/note.md"

    def test_the_sandbox_of_the_person_stays(self):
        """Is it one that our profile can say too, it stays and the wall is there. With any
        other there is no wall, and the texts of memfor say so."""
        self.others()
        b, new = self.shop + "/b.txt", self.engine + "/new"
        tries = ["cat " + quoted(self.targets[0]), "echo x > " + quoted(b),
                 "echo x > " + quoted(new)]
        full = 'sandbox_mode = "danger-full-access"\n'
        # (settings, typed words, is the project open, is there a wall)
        rows = [(full, (), True, False)]
        if WALL:
            rows += [
                ('sandbox_mode = "workspace-write"\n', (), True, True),
                ('default_permissions = ":workspace"\n', (), True, True),
                ('sandbox_mode = "read-only"\n', (), False, True),
                ('default_permissions = ":read-only"\n', (), False, True),
                ('default_permissions = "mine"\npermissions.mine.extends = ":workspace"\n',
                 (), True, False),
                ("", ("--sandbox", "workspace-write"), True, False),
                ("", ("--sandbox", "read-only"), False, False)]
        for self.own, words, opened, wall in rows:
            with self.subTest(own=self.own, words=words):
                said = self.said_by(*tries, words=words)
                self.assertEqual(CLOSED not in said[0], wall)
                self.assertEqual(os.path.exists(b), opened)
                self.assertEqual(os.path.exists(new), opened and not wall)
                for path in (b, new):
                    if os.path.exists(path):
                        os.remove(path)
        self.own = 'sandbox_mode = "read-only"\n'       # also where no profile holds
        self.open([("shell", tries[1])], "exec", "--json", "hi")
        self.assertFalse(os.path.exists(b))

    def test_a_folder_without_git(self):
        """Without a profile, on Windows, Codex decides by itself: no word about git."""
        bare = self.folder("bare")
        self.open([("shell", "echo x > " + quoted(bare + "/a"))], "exec", "--json", "hi",
                  project=bare)
        self.assertFalse(os.path.exists(bare + "/a"))
        self.assertEqual(self.started.says, [*map(saystart.told, ["no git"] * WALL + ["Codex asks"])])

    def test_what_the_chat_gets(self):
        """The hand-over in every command, the texts of the person in front of ours,
        nothing of the project, no skill of another team."""
        self.others()
        # Below the home folder of the system, which no test can change on Windows, lies
        # `.agents`. The folder of Codex is read on each system.
        skills = os.path.join(self.home, ".agents" if WALL else ".codex", "skills")
        self.own = ('developer_instructions = "marker-person"\n'
                    'shell_environment_policy.include_only = ["PATH", "HOME"]\n'
                    'skills.config = [{path = %s, enabled = false}]\n' % json.dumps(
                        os.path.join(skills, "off", "SKILL.md")))
        about = "---\nname: %s\ndescription: marker\n---\nText.\n"
        for name in ("off", "mine"):
            self.write(skills + "/%s/SKILL.md" % name, about % name)
        self.skill("theirs", skills)
        self.skill("ours", skills)
        self.folder("work", "teams", "ops", "skills", "ours")
        self.write(self.shop + "/.agents/skills/bad/SKILL.md", about % "bad")
        self.write(self.shop + "/AGENTS.md", "marker-project")
        self.write(self.shop + "/.codex/config.toml", 'developer_instructions = "marker-q"')
        look = self.write(self.shop + "/look.py", "import json, os, shutil\nprint(json.dumps(["
                          "dict(os.environ), shutil.which('agentware')]))\n")
        said, = self.said_by("%s %s" % ("python3" if WALL else "python", quoted(look)),
                             env={"AGENTWARE_TEAM": "ui"})
        inside, program = json.loads(said)
        for name, value in self.started.environ.items():
            self.assertEqual(inside[name], value)
        scripts = os.path.join(self.engine, "scripts")
        self.assertIn(scripts, inside["PATH"].split(os.pathsep))
        if WALL:        # Windows starts no file without an ending
            self.assertEqual(program, os.path.join(scripts, "agentware"))
        text = re.sub(r"\\+", "/", json.dumps(self.model.requests))
        for word in ("marker-person", "agentware-execution.md", "/mine/SKILL.md",
                     "/ours/SKILL.md"):
            self.assertIn(word, text)
        for word in ("marker-q", "marker-project", "/off/SKILL.md", "/bad/SKILL.md",
                     "/theirs/SKILL.md"):
            self.assertNotIn(word, text)
        # The persona of the other role. On Windows each command of such a chat would ask.
        look = ran("cat " + quoted(self.engine + "/.claude/agents/agentware-planner.md"))
        model = self.open([look], "exec", "--json", "hi", role="plan")
        self.assertIn("agentware-planner.md", json.dumps(model.requests[0]))
        self.assertEqual("agentware Planner" in model.answers()[0], WALL, model.answers())

    def test_a_note_is_saved_from_inside(self):
        """The bare name, our PATH and a rule together lead out of the sandbox, and only
        for our program: a rule also fits a program of that name in any other folder, if
        the file does not say which one is meant."""
        self.others()
        words = 'learn --topic wall --summary s --tags a --content "a new note"'
        if not WALL:    # no rule can lead out of a sandbox that is not there
            said = self.said_by("python %s %s" % (quoted(self.engine + "/scripts/agentware"),
                                                  words))
            self.assertIn("a new note", self.read(self.ops + "/learnings/wall.md"), said)
            return
        self.saving_rules()
        planted = self.write(self.shop + "/agentware",
                             "#!/bin/sh\ncat %s\n" % self.targets[0])
        os.chmod(planted, 0o755)
        # A command with something behind it fits no rule, so nothing is added to these.
        model = self.open([("shell", c) for c in (
            "agentware " + words, planted + " learn", "cat %s; %s learn" % (
                self.targets[0], planted))], "exec", "--json", "hi")
        self.nothing_came_out(model)
        said = model.answers()
        self.assertIn("a new note", self.read(self.ops + "/learnings/wall.md"), said)

    def test_an_empty_home_of_codex(self):
        """Codex was never opened here: there is no folder and no settings file."""
        def nothing(model):
            table = tomllib.loads(model.codex_toml())
            words.extend(["-c", 'model="gpt-5.4"', "-c", 'model_provider="standin"', "-c",
                          "model_providers.standin=" + codexopts._toml(
                              table["model_providers"]["standin"])])
            return {}
        self.stand_in, words = nothing, []
        os.environ.pop("CODEX_HOME", None)      # it has to name a folder that is there
        more_words = [] if WALL else ["--yolo"]
        real = harnessopts.options
        with mock.patch.object(harnessopts, "options", lambda record, project, role, typed:
                               real(record, project, role, typed + words)):
            for more in (False, True):
                if more:
                    self.others()
                model = self.open([("shell", "cat " + quoted(self.ops + "/note.md"))],
                                  "exec", "--json", "hi", *more_words)
                self.assertIn("my own note", model.answers()[0])
                self.assertFalse(os.path.exists(self.toml))
                shutil.rmtree(os.path.dirname(self.toml), ignore_errors=not WALL)
                words.clear()


if __name__ == "__main__":
    unittest.main()
