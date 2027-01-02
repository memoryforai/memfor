"""With which arguments Codex is opened.

What the real Codex makes of them: tests/integration/test_start_harness.py.
"""

from tests._paths import network_away
from tests.unit.ops._start_support import StartTestCase

import functools
import json
import os
import subprocess
import tomllib
import unittest
from unittest import mock

import agentware_lib.core.saystart as saystart
import agentware_lib.core.startrecord as startrecord
import agentware_lib.ops.closedplaces as closedplaces
import agentware_lib.ops.codexopts as codexopts
import agentware_lib.ops.codexrules as codexrules
import agentware_lib.ops.harnessopts as harnessopts

CHAT = "01a2beb1-5078-7703-b5ec-4ff06175460a"


def settings_of(argv):
    """What Codex reads from the `-c` options."""
    out = {}
    for word, value in zip(argv, argv[1:]):
        if word == "-c":
            key, _, text = value.partition("=")
            table = out
            *above, last = key.split(".")
            for part in above:
                table = table.setdefault(part, {})
            table[last] = tomllib.loads("x = " + text)["x"]
    return out


class CodexTestCase(StartTestCase):

    def setUp(self):
        super().setUp()
        for name in ("CODEX_HOME", "CLAUDE_CONFIG_DIR"):
            os.environ.pop(name, None)
        self.repository("shop")
        self.write(codexrules.path(), codexrules.text(harnessopts.SAVING_WORDS))
        # The profile is the same everywhere. When Windows gets one: its own test below.
        change = mock.patch.object(codexopts, "WINDOWS", False)
        change.start()
        self.addCleanup(change.stop)

    def repository(self, *names):
        self.write(os.path.join(self.tmp, *names, ".git", "HEAD"), "ref: refs/heads/main\n")

    def options(self, *words, role="work", project=None):
        project = self.shop if project is None else project
        self.made = self.record(HARNESS="codex", ROLE=role, PROJECT=project)
        self.done = harnessopts.options(self.made, project, role, words)
        return self.done.argv

    def config(self, *words, **change):
        return settings_of(self.options(*words, **change))

    def profile(self, *words, **change):
        given = self.config(*words, **change)
        self.assertEqual(given["default_permissions"], "memfor")
        return given["permissions"]["memfor"]

    def own(self, text, name="config.toml"):
        return self.write(os.path.join(self.home, ".codex", name), text)

    def refused(self, *words, **change):
        with self.assertRaises(startrecord.Refused) as caught:
            self.options(*words, **change)
        self.assertEqual(caught.exception.doing, saystart.START)
        self.assertIn("Nothing was started.", str(caught.exception))
        return caught.exception.situation


class HandOverTest(CodexTestCase):

    def test_what_every_chat_gets(self):
        given = self.config()
        inside = given["shell_environment_policy"]["set"]
        self.assertEqual(inside.pop("PATH").split(os.pathsep)[0],
                         os.path.join(self.engine, "scripts"))
        self.assertEqual(inside, dict(startrecord.handover(self.made),
                                      AGENTWARE_INVOKED_FROM=self.shop))
        self.assertEqual(self.done.environ, inside)
        self.assertEqual((self.done.files, self.done.says),
                         ([self.made.beside(".lock.json")], []))
        self.assertEqual(given["memories"], {"use_memories": False,
                                             "generate_memories": False})
        self.assertNotIn("mcp_servers", given)
        self.assertNotIn("skills", given)

    def test_no_project(self):
        given = self.config(project="")
        self.assertNotIn("AGENTWARE_INVOKED_FROM", given["shell_environment_policy"]["set"])
        self.assertEqual(given["permissions"]["memfor"]["extends"], ":read-only")
        self.assertEqual(given["permissions"]["memfor"]["workspace_roots"], {})
        self.assertEqual(self.done.says, [])

    def test_our_options_stand_behind_the_words(self):
        argv = self.options("exec", "--json", "hi")
        self.assertEqual(argv[:4], ["exec", "--json", "hi", "-c"])
        argv = self.options("exec", "--", "--sandbox")
        self.assertEqual((argv[:2], argv[-2:]), (["exec", "-c"], ["--", "--sandbox"]))

    def test_the_filter_of_the_person_does_not_take_the_session_away(self):
        self.own('[shell_environment_policy]\ninclude_only = ["PATH", "LC_*"]\n')
        only = self.config()["shell_environment_policy"]["include_only"]
        self.assertEqual(only[:2], ["PATH", "LC_*"])
        self.assertLessEqual(set(startrecord.handover(self.made)), set(only))

    def test_a_save_finds_the_ignore_list_of_the_person(self):
        """Also behind a filter: without its place the note goes to everybody that the git
        of the person ignores."""
        self.own('[shell_environment_policy]\ninherit = "core"\ninclude_only = ["PATH"]\n')
        with mock.patch.dict(os.environ, XDG_CONFIG_HOME="/x", GIT_CONFIG_GLOBAL="/g"):
            given = self.config()["shell_environment_policy"]
        for name, place in (("XDG_CONFIG_HOME", "/x"), ("GIT_CONFIG_GLOBAL", "/g")):
            self.assertEqual(given["set"][name], place)
            self.assertIn(name, given["include_only"])

    def test_two_settings_files_are_joined_as_codex_does_it(self):
        self.own('[shell_environment_policy]\ninclude_only = ["PATH"]\n')
        self.own('[shell_environment_policy]\ninherit = "core"\n', "mine.config.toml")
        policy = self.config("-p", "mine")["shell_environment_policy"]
        self.assertEqual(policy["include_only"][0], "PATH")

    def test_our_server_learns_its_session(self):
        self.own('[mcp_servers.notes]\ncommand = "/x/scripts/agentware"\nargs = ["mcp"]\n'
                 '[mcp_servers.by-python]\ncommand = "python3"\n'
                 'args = ["/x/scripts/agentware", "mcp"]\n'
                 '[mcp_servers.other]\ncommand = "other"\nargs = ["mcp"]\n'
                 '[mcp_servers.no-server]\ncommand = "agentware"\nargs = ["query"]\n'
                 '[mcp_servers.web]\nurl = "http://127.0.0.1/"\n')
        want = {"env": {"MEMFOR_START": None}}
        given = self.config()["mcp_servers"]
        want["env"]["MEMFOR_START"] = self.made.path
        self.assertEqual(given, {"notes": want, "by-python": want})

    def test_the_texts(self):
        self.own('developer_instructions = """\nBe "kind".\n"""\n')
        ours, theirs = self.skill("ours"), self.skill("theirs", team_id="id-ui")
        self.held("ours", self.ops)
        text = self.config()["developer_instructions"]
        self.assertTrue(text.startswith('Be "kind".\n\nRead %s' % self.engine), text)
        for part in ("agentware-execution.md", self.shop, self.ops, "`agentware ...`",
                     os.path.join(ours, "SKILL.md")):
            self.assertIn(part, text)
        self.assertNotIn(theirs, text)
        self.assertIn("agentware-planner.md", self.config(role="plan")[
            "developer_instructions"])


class RulesTest(CodexTestCase):

    def test_a_missing_or_an_old_rule_file_is_said(self):
        said = saystart.told("Codex asks")
        self.assertIn("Codex will ask before each save. To stop that:", said)
        self.assertIn("setup harness codex", said)
        self.options()
        self.assertEqual(self.done.says, [])
        old = codexrules.text(harnessopts.SAVING_WORDS[1:])
        for change in (lambda: self.write(codexrules.path(), old),
                       lambda: self.write(codexrules.path(), "# old\n"),
                       lambda: os.unlink(codexrules.path())):
            change()
            for role in ("work", "plan"):
                self.options(role=role)
                self.assertEqual(self.done.says, [said])

    def test_who_has_switched_all_questions_off_is_not_warned(self):
        said = saystart.told("Codex asks")
        os.unlink(codexrules.path())
        for words, role, says in (
                (["--yolo"], "work", []),
                (["exec", "hi", "--dangerously-bypass-approvals-and-sandbox"], "work", []),
                (["--yolo"], "plan", [said]),       # a leading chat does not get the word
                (["--sandbox", "workspace-write"], "work", [said]),
                (["exec", "--", "--yolo"], "work", [said])):    # text for the model
            with self.subTest(words=words, role=role):
                self.options(*words, role=role)
                self.assertEqual(self.done.says, says)


class PermissionTest(CodexTestCase):

    def test_one_team(self):
        self.assertEqual(self.profile(), {
            "extends": ":workspace", "workspace_roots": {self.shop: True},
            "filesystem": {":workspace_roots": {".": "read"}, self.shop: "write",
                           self.ops: "read",
                           os.path.join(self.home, ".memfor"): "read",
                           os.path.join(self.home, ".codex"): "read"}})

    def test_another_memory(self):
        self.more_memories()
        theirs, ours = self.skill("theirs"), self.skill("ours", team_id="id-ops")
        chats = [self.write(os.path.join(self.home, *names), "x") for names in (
            (".claude", "projects", "p", "a.jsonl"), (".claude", "history.jsonl"),
            (".codex", "sessions", "a.jsonl"), (".codex", "archived_sessions", "a.jsonl"),
            (".codex", "history.jsonl"), (".codex", "state_5.sqlite"),
            (".codex", "state_5.sqlite-wal"))]
        self.write(self.home + "/.codex/AGENTS.md", "x")
        given = self.config()
        self.assertEqual(given["skills"], {"config": [
            {"path": os.path.join(theirs, "SKILL.md"), "enabled": False}]})
        for path in closedplaces.closed(self.made, self.loaded()) + chats + [theirs]:
            self.assertIsNone(self.access(path), path)
        for path in (self.ops + "/note.md", self.work + "/shared/rules.md", ours,
                     self.engine + "/scripts", self.home + "/.codex/AGENTS.md",
                     self.made.path):
            self.assertEqual(self.access(path), "read", path)
        self.assertEqual(self.access(self.shop + "/a.txt"), "write")
        self.assertIsNone(self.access(self.work + "/teams/comes-later"))
        self.assertEqual(self.profile()["filesystem"][":minimal"], "read")

    def test_no_line_closes_anything(self):
        """With one `deny` Codex lets no saving command out of its sandbox any more."""
        self.more_memories()
        self.assertNotIn("deny", self.profile()["filesystem"].values())
        self.assertNotIn("extends", self.profile())     # that would open the whole drive

    def access(self, path):
        """What the profile says about a path: the nearest line above it counts."""
        profile = settings_of(self.done.argv)["permissions"]["memfor"]
        lines = dict(dict.fromkeys(profile["workspace_roots"], "read"),
                     **profile["filesystem"])
        path = os.path.normpath(path)
        while path not in lines:
            above = os.path.dirname(path)
            if above == path:
                return None
            path = above
        return lines[path]

    def test_a_project_around_other_memories(self):
        """The home folder as project: what is mine there can be changed, the engine, the
        notes and the settings of both programs cannot, and the rest stays closed."""
        self.more_memories()
        self.repository()
        self.write(self.tmp + "/a.txt", "x")
        os.symlink(self.engine, self.tmp + "/to-engine")
        self.options(project=self.tmp)
        self.assertNotIn(self.tmp, settings_of(self.done.argv)["permissions"]["memfor"][
            "workspace_roots"])
        self.assertEqual(self.access(self.shop), "write")
        for path in (self.engine, self.ops, self.made.path, self.tmp + "/.git",
                     self.tmp + "/to-engine", self.tmp + "/a.txt"):
            self.assertEqual(self.access(path), "read", path)
        for path in (self.ui, self.other, self.flat):
            self.assertIsNone(self.access(path), path)

    def test_the_engine_deep_in_the_project(self):
        """Its folder is open for writing as a whole, and it is not."""
        self.more_memories()
        self.repository()
        for name, engine in (("tools", "engine"), ("tools [1]", "engine"),
                             ("tools 2", "engine [1]")):
            self.engine = self.folder(name, engine)
            near = self.folder(name, "mine")
            files = self.profile(project=self.tmp)["filesystem"]
            self.assertEqual(self.access(self.engine), "read", name)
            self.assertEqual(self.access(near), "read" if "[" in name else "write", name)
            self.assertEqual([p for p in files if "[" in p], [],
                             "Codex takes such a path for a pattern and starts nothing")

    def test_a_project_in_another_memory(self):
        self.more_memories()
        for project in (self.ui, self.flat):
            self.assertEqual(self.refused(project=project), "other memory")

    def test_a_typed_folder_does_not_open_another_memory(self):
        self.options("--add-dir", self.tmp)
        self.more_memories()
        for words in (["--add-dir", self.ui], ["--add-dir=" + self.tmp], ["-C", self.flat],
                      ["-C" + self.flat], ["--cd", "../work"], ["exec", "--cd=" + self.other],
                      ["-C", self.shop, "--add-dir", "../old-notes"],
                      ["-C", self.folder("ana", "deep"), "--add-dir", "../../old-notes"]):
            self.assertEqual(self.refused(*words), "other memory", words)
        self.options("--add-dir", self.shop, "-C", self.shop, "--", "--add-dir", self.ui)

    def test_a_network_folder_that_is_away(self):
        """Windows cannot say then where a path leads. The same is open and closed."""
        self.more_memories()
        want = self.profile()["filesystem"]
        with network_away(self.shop, self.work, self.engine):
            self.assertEqual(self.profile()["filesystem"], want)
            self.assertEqual(self.refused("--add-dir", self.ui), "other memory")

    def test_the_folders_for_passing_files(self):
        self.more_memories()
        with mock.patch.dict(codexopts._TEMPORARY, {
                ":tmpdir": lambda: self.shop, ":slash_tmp": lambda: self.tmp}):
            files = self.profile()["filesystem"]
        self.assertEqual(files[":tmpdir"], "write")
        self.assertNotIn(":slash_tmp", files)       # other memories lie in there
        self.assertNotIn(":tmpdir", self.profile(role="plan")["filesystem"])

    def test_a_leading_chat_never_writes(self):
        argv = self.options("exec", "--sandbox=workspace-write", "-s", "danger-full-access",
                            "--yolo", "-c", "sandbox_mode=x", "--approve-for-me", "-c", "a=1",
                            "-cdefault_permissions=x", "hi", role="plan")
        # In front, because `exec resume` knows no --sandbox.
        self.assertEqual(argv[:6], ["--sandbox", "read-only", "exec", "-c", "a=1", "hi"])
        self.assertNotIn("permissions", settings_of(argv))
        self.more_memories()
        self.own('sandbox_mode = "danger-full-access"\n')
        profile = self.profile("--yolo", role="plan")
        self.assertNotIn("write", profile["filesystem"].values())
        self.assertIsNone(self.access(self.ui))
        self.assertEqual(self.access(self.shop), "read")

    def test_the_person_has_chosen_a_sandbox(self):
        self.more_memories()
        for words in (["--sandbox", "read-only"], ["-s=read-only"], ["-sread-only"],
                      ["--approve-for-me"], ["-c", 'default_permissions=":read-only"'],
                      ["--dangerously-bypass-approvals-and-sandbox"], ["--yolo"],
                      ["-c", 'sandbox_mode="read-only"'], ['-csandbox_mode="read-only"'], ["--config=sandbox_mode='x'"]):
            with self.subTest(words):
                argv = self.options(*words)
                self.assertEqual(argv[:2 + len(words)], ["--add-dir", self.shop] + words)
                self.assertNotIn("permissions", settings_of(argv))
        self.profile("--", "--sandbox")
        self.profile("-c", 'model="sandbox_mode"')

    def test_a_sandbox_in_the_settings(self):
        """What our profile can say too stays and gets the lock. Anything else stays as it
        is: the person has opened more, or closed something that we do not know."""
        more = '[sandbox_workspace_write]\nnetwork_access = true\n'
        for closed in (False, True):
            if closed:
                self.more_memories()
            for own, project in (
                    ('sandbox_mode = "workspace-write"\n', "write"),
                    ('default_permissions = ":workspace"\n', "write"),
                    ('sandbox_mode = "read-only"\n', "read"),
                    ('sandbox_mode = "read-only"\n' + more, "read"),
                    ('default_permissions = ":read-only"\n', "read"),
                    ('sandbox_mode = "workspace-write"\ndefault_permissions = ":read-only"\n',
                     "read")):
                self.own(own)
                self.profile()
                self.assertEqual(self.access(self.shop), project, own)
                self.assertEqual(self.done.says, [])
            for own in ('sandbox_mode = "danger-full-access"\n', 'sandbox_mode = 1\n',
                        'sandbox_mode = "workspace-write"\n' + more,
                        'default_permissions = "mine"\n',
                        'sandbox_mode = "read-only"\ndefault_permissions = "mine"\n'):
                self.own(own)
                self.assertNotIn("permissions", self.config(), own)
                self.profile("exec", "--ignore-user-config")    # then it does not count
        # A folder without git: nothing would change with one, so nothing is said.
        self.own('sandbox_mode = "read-only"\n')
        self.profile(project=self.folder("bare"))
        self.assertEqual(self.done.says, [])

    def test_a_sandbox_in_a_typed_profile(self):
        self.own('sandbox_mode = "danger-full-access"\n', "mine.config.toml")
        self.profile()
        for words in (["-p", "mine"], ["--profile=mine"], ["-pmine"]):
            self.assertNotIn("permissions", self.config(*words), words)

    def test_a_sandbox_that_cannot_close_a_folder(self):
        """On Windows without `elevated` or `mxc` Codex would run no command at all with a
        profile. So there is none, and only a guard."""
        self.more_memories()
        with mock.patch.object(codexopts, "WINDOWS", True):
            for own in ("", '[windows]\nsandbox = "unelevated"\n', '[windows]\nx = 1\n'):
                self.own(own)
                self.assertEqual(self.options()[:2], ["--add-dir", self.shop], own)
                self.assertEqual(self.options(role="plan")[:2], ["--sandbox", "read-only"])
            for sandbox in ("elevated", "mxc"):
                self.own('[windows]\nsandbox = "%s"\n' % sandbox)
                self.assertNotIn("extends", self.profile())
            self.assertIn("agentware learn --args-file FILE", " ".join(self.options()))
        self.assertNotIn("--args-file", " ".join(self.options()))

    def test_a_folder_without_git(self):
        bare = self.folder("bare", "deep")
        profile = self.profile(project=bare)
        self.assertEqual((profile["extends"], self.done.says),
                         (":read-only", [saystart.told("no git")]))
        self.options(project=bare)
        self.assertEqual(self.done.says, [])        # said once for each project
        self.options(project=self.folder("bare", "other"))
        self.assertEqual(self.done.says, [saystart.told("no git")])
        self.folder("bare", ".git")         # empty: a sandbox makes such ones
        self.assertEqual(self.profile(project=bare)["extends"], ":read-only")
        os.rmdir(self.tmp + "/bare/.git")
        self.write(self.tmp + "/bare/.git", "gitdir: /x\n")
        self.assertEqual(self.profile(project=bare)["extends"], ":workspace")

    def test_names_with_signs(self):
        odd = self.folder("app [v2]")
        self.repository("app [v2]")
        self.folder("engine", "scripts")
        files = self.profile(project=odd)["filesystem"]
        self.assertEqual(files[":workspace_roots"], {".": "write"})
        self.assertEqual(files[os.path.join(self.engine, "scripts")], "read")
        self.assertNotIn(odd, files)
        self.more_memories()
        self.folder("beside [v1]")      # as a second root it would be open for writing, too
        self.assertEqual(self.profile(project=odd)["workspace_roots"], {odd: True})
        self.team("work", "a [b]", "id-ab")
        self.profile()
        self.assertIsNone(self.access(self.work + "/teams/a [b]"))
        self.assertEqual(self.access(odd + "/x"), "read")       # as a root, for reading
        self.settings["flat"] = self.folder("app [v2]", "notes")
        self.save_settings()
        profile = self.profile(project=odd)
        self.assertEqual(profile["filesystem"][":workspace_roots"], {".": "read"})
        self.assertNotIn(odd, profile["workspace_roots"])
        self.assertIsNone(self.access(odd + "/notes"))

    def test_more_names_than_codex_can_hand_on(self):
        """It is counted as Codex writes the list: tests/integration/test_start_many_names.py."""
        above, most = self.home, 0      # more than in any folder around this test
        while above != os.path.dirname(above):
            above = os.path.dirname(above)
            most = max(most, len(os.listdir(above)) if os.access(above, os.R_OK) else 0)
        for number in range(most + 400):
            self.folder("ana", "folder-%d" % number)
        self.folder("ana", "a\\b")      # counts twice here too
        with mock.patch.object(codexopts, "_LONGEST", 10):
            self.options()                      # nothing is closed, so there is no list
        self.more_memories()
        # A name that comes into a folder above this test between two looks would make the
        # second list longer. So each look finds what the first one has found.
        once = functools.lru_cache(None)(closedplaces.all_but)
        found = mock.patch.object(closedplaces, "all_but", lambda closed: list(
            once(frozenset(closed))))
        found.start()
        self.addCleanup(found.stop)
        with mock.patch.object(codexopts, "_LONGEST", 10 ** 9):     # beside many others
            files = self.profile()["filesystem"]
        files.pop(":workspace_roots")
        text = json.dumps([{"path": {"type": "path", "path": path}, "access": access}
                           for path, access in files.items()], ensure_ascii=False,
                          separators=(",", ":"))
        size = len(os.fsencode(text))       # as on Linux, see setUp
        for role in ("work", "plan"):
            with mock.patch.object(codexopts, "_LONGEST", size):
                self.options(role=role)
        with mock.patch.object(codexopts, "_LONGEST", size - 1):
            self.assertEqual(self.refused(), "too many names")
            with self.assertRaises(startrecord.Refused) as caught:
                self.options()
            self.assertEqual(caught.exception.parts["path"], self.home)
            self.assertGreaterEqual(caught.exception.parts["n"], 400)
            self.options("--yolo")
        # Windows counts the signs of the command line, where each quote has one before it.
        odd = [("C:\\a \u00e9", "read")]
        line = (r'"[{\"path\":{\"type\":\"path\",\"path\":\"C:\\a %s\"},\"access\":\"read\"}]"'
                % "\u00e9")
        with mock.patch.multiple(codexopts, WINDOWS=True, _LONGEST=len(line)):
            codexopts._must_fit(odd)
        with mock.patch.multiple(codexopts, WINDOWS=True, _LONGEST=len(line) - 1):
            with self.assertRaises(startrecord.Refused):
                codexopts._must_fit(odd)

    def test_a_name_that_is_code_on_a_mac(self):
        sign = '"' if os.name != "nt" else "'"      # no name can have the real one there
        change = mock.patch.multiple(codexopts, MAC=True, _CODE=sign)
        change.start()
        self.addCleanup(change.stop)
        odd = self.folder("quo%ste" % sign, "app")
        self.assertEqual(self.profile(project=odd)["extends"], ":read-only")    # no git
        self.repository("quo%ste" % sign, "app")
        for more in (False, True):
            if more:
                self.more_memories()
            self.assertEqual(self.refused(project=odd), "sign in a path")
            self.options("--yolo", project=odd)
            self.options(project=odd, role="plan")
        # Beside the project it is open for reading, and in the project no more than that.
        self.profile()
        self.assertEqual(self.access(odd), "read")
        self.repository()
        self.options(project=self.tmp)
        self.assertEqual((self.access(odd), self.access(self.shop)), ("read", "write"))
        with mock.patch.dict(codexopts._TEMPORARY, {":tmpdir": lambda: odd}):
            self.assertNotIn(":tmpdir", self.profile()["filesystem"])
        with mock.patch.object(codexopts, "MAC", False):
            self.assertEqual(self.profile(project=odd)["filesystem"][odd], "write")
            self.options(project=self.tmp)
            self.assertEqual(self.access(odd), "write")

    def test_every_sign_arrives(self):
        for text in ('a "b" \\ c', "\u00fc\u2028\U0001f600", "a\tb\nc\x7f\x01", "=,{}[]'#"):
            self.assertEqual(tomllib.loads("x = " + codexopts._toml({text: [text]}))["x"],
                             {text: [text]})


class ChatTest(CodexTestCase):

    def test_with_one_team_everything_goes_on(self):
        for words in (["resume"], ["resume", CHAT], ["fork"], ["exec", "resume", "--last"]):
            self.assertEqual(self.options(*words)[:len(words)], words)

    def test_with_another_memory_only_a_chat_of_my_team(self):
        self.more_memories()
        for words in (["resume"], ["resume", "--last"], ["-m", "x", "resume"], ["fork", CHAT],
                      ["exec", "resume", "--last", "hi"], ["e", "resume"], ["agents"],
                      ["-i", "a.png", "b.png", "--search", "resume"], ["queue", CHAT, "hi"],
                      ["-ia.png", "resume"], ["exec", "--effort", "high", "fork", CHAT],
                      ["exec", "--effort=high", "resume", "--last"]):
            self.assertEqual(self.refused(*words), "chat of nobody", words)
        for words in (["resume", CHAT], ["exec", "resume", CHAT, "hi"], ["resume", "a name"]):
            self.assertEqual(self.refused(*words), "other chat", words)
        startrecord.note_chat(CHAT, self.record(TEAM_ID="id-ui"))
        self.assertEqual(self.refused("resume", CHAT), "other chat")
        os.remove(os.path.join(startrecord.chats(), CHAT))
        startrecord.note_chat(CHAT, self.record())
        self.assertEqual(self.options("resume", CHAT)[:2], ["resume", CHAT])
        for words in (["hi"], ["exec", "fork the project"], ["-m", "fork"], ["--", "fork"]):
            self.options(*words)

    def test_no_chat_opens_outside_of_the_start(self):
        """Another program would run its commands, without the profile of this start."""
        lines = (["--remote", "ws://127.0.0.1:1"], ["hi", "--remote=unix://"], ["--cloud", "hi"],
                 ["resume", CHAT, "--cloud"], ["exec", "--cloud", "hi"], ["app-server"],
                 ["remote-control"], ["-m", "x", "exec-server"])
        for words in lines:
            self.assertEqual(self.options(*words)[:len(words)], words, "one memory")
        self.more_memories()
        startrecord.note_chat(CHAT, self.record())
        for words in lines:
            self.assertEqual(self.refused(*words), "word not passed on", words)
        for words in (["exec", "app-server"], ["--", "--cloud"]):
            self.options(*words)


class SettingsTest(CodexTestCase):

    def test_settings_that_cannot_be_read(self):
        self.own("sandbox_mode = ")
        self.assertEqual(self.refused(), "file unreadable")

    def test_without_tomllib_codex_is_asked(self):
        """A stand-in for `codex app-server`; the real one: test_start_harness."""
        self.own('sandbox_mode = "read-only"\n')
        with mock.patch.dict("sys.modules", tomllib=None), mock.patch.object(
                subprocess, "Popen", side_effect=OSError(2, "no such program")):
            self.assertEqual(self.refused(), "file unreadable")
        with mock.patch.dict("sys.modules", tomllib=None), mock.patch.object(
                codexopts, "_read_with_codex", return_value={"sandbox_mode": "x"}):
            self.assertNotIn("permissions", self.config())


if __name__ == "__main__":
    unittest.main()
