"""A wrong name makes nothing: not a hook, not a command, not the send behind it.

The settings lead to a team or a folder that is not there. Every hook of a chat and
every command that needs a memory leaves the disk and the server as they were, and says
in a sentence what is wrong. The answer itself: `tests/unit/core/test_placecheck.py`.
"""

import argparse
import json
import os
import shutil
import subprocess
import sys
import unittest
from unittest import mock

from tests._paths import REPO_ROOT
from tests.integration._two_clones_support import BASH, MEMFOR, Computer, TwoClonesTestCase

HOOKS = ("session-start.sh", "log-prompt.sh", "log-tool.sh", "retrieval-state.sh",
         "log-subagent.sh", "log-stop.sh")
LEARN = ("learn", "--topic", "a", "--summary", "b", "--tags", "c", "--content", "d")
#: What today's hook and one `recall`, `query`, `index validate` and `index rebuild`
#: of an older engine leave in a folder that nobody has made.
LEFT = {"logs/prompts.log": b"hi\n", ".cache/bm25-postings.json": b"{}\n",
        ".gitignore": b"logs/\n", ".index.lock": b"", "FEATURES.md": b"x\n",
        "index.json": b'{"entries": [], "tags": {}}\n'}


class WrongPlaceTest(TwoClonesTestCase):

    def setUp(self):
        super().setUp()
        self.ana = self.begin(self.folders)
        self.ana.write("teams/registry.json", json.dumps({
            "teams": [{"name": "ops"}, {"name": "ui"}], "members": []}).encode())
        self.ana.git("add", "-A")
        self.ana.git("commit", "-q", "-m", "the member list")
        self.ana.git("push", "-q")
        self.chat = os.path.join(self.ana.home, "chat.jsonl").replace(os.sep, "/")
        with open(self.chat, "w", encoding="utf-8") as f:
            f.write("{}\n")
        above = os.path.join(self.ana.home, "s", "subagents")
        os.makedirs(above)
        shutil.copy(self.chat, os.path.join(above, "agent-1.jsonl"))
        self.sub = os.path.join(above, "agent-1.jsonl").replace(os.sep, "/")

    # --- what is there
    def disk(self):
        """{every file and folder of the home, but git's own and Python's: its size}."""
        out = {}
        for folder, folders, files in os.walk(self.ana.home):
            folders[:] = [d for d in folders if d not in (".git", "__pycache__")]
            for name in folders + files:
                path = os.path.join(folder, name)
                out[path] = os.path.getsize(path) if name in files else None
        return out

    def server(self):
        return subprocess.run(["git", "for-each-ref"], cwd=self.hub, check=True,
                              stdout=subprocess.PIPE).stdout

    # --- what is done
    def hook(self, name, **env):
        """-> what this hook says."""
        given = dict(session_id="s1", prompt="hi", cwd="x", tool_name="Bash",
                     tool_input={"command": "grep x"}, tool_response={"success": True},
                     transcript_path=self.sub if "subagent" in name else self.chat)
        done = subprocess.run(
            [BASH, os.path.join(REPO_ROOT, "scripts", "hooks", name).replace(os.sep, "/")],
            input=json.dumps(given).encode(), cwd=self.ana.home,
            env=dict(self.ana.env, **env), stdout=subprocess.PIPE,
            stderr=subprocess.PIPE, timeout=120)
        self.assertEqual(done.returncode, 0, done.stderr)
        return done.stdout.decode("utf-8", "replace")

    def nothing_comes_of_it(self, word, **env):
        """`word` stands in what the chat and each command says."""
        disk, server = self.disk(), self.server()
        for name in HOOKS:
            said = self.hook(name, **env)
            if name == "session-start.sh":
                self.assertIn("AGENTWARE_STATUS: NO_MEMORY", said)
                self.assertIn(word, said)
                self.assertNotIn("FIRST_RUN", said)
            self.assertEqual(self.disk(), disk, name)
        for words, ending in ((LEARN, "Nothing was saved."),
                              (("kb-git", "push"), "Nothing was saved."),
                              (("kb-git", "commit", "--tag", "x"), "Nothing was saved."),
                              (("recall", "x"), "Nothing was read."),
                              (("index", "rebuild"), "Nothing was saved."),
                              (("whereami",), "Nothing was read.")):
            code, out, err = self.ana.command(*words, **env)
            self.assertEqual((code, out), (125, ""), words)
            self.assertIn(word, err)
            self.assertTrue(err.endswith(ending + "\n"), err)
            self.assertEqual((self.disk(), self.server()), (disk, server), words)

    # --- the ways to a wrong name
    def test_the_variable(self):
        self.lead(self.ana)
        self.nothing_comes_of_it("typo", AGENTWARE_TEAM="typo")

    def test_the_settings(self):
        self.lead(self.ana, "typo")
        self.nothing_comes_of_it("typo")
        code, _out, err = self.ana.command("recall", "x")
        self.assertEqual(code, 125)
        self.assertIn("Your teams:  ops, ui", err)

    def test_a_folder_that_is_not_there(self):
        gone = os.path.join(self.ana.home, "gone").replace(os.sep, "/")
        self.nothing_comes_of_it("gone", AGENTWARE_KNOWLEDGE_DIR=gone)

    def test_a_folder_that_an_older_engine_has_left(self):
        self.lead(self.ana, "typo")
        for name, text in LEFT.items():
            self.ana.write("teams/typo/" + name, text)
        self.nothing_comes_of_it("typo")

    def test_a_memory_that_has_moved_and_the_line_that_brings_it_back(self):
        """Every program prints the same line, for the name that leads there. Another
        option would begin a second memory in the middle of the first one."""
        ana, moved = self.ana, os.path.join(self.ana.home, "elsewhere", "my notes")
        was, team = ana.clone, os.path.join("teams", "ops")
        ana.write("teams/ops/learnings/tea.md", b"---\nid: tea\n---\n# tea\nhot tea\n")
        root = {"AGENTWARE_ORG_ROOT": was, "AGENTWARE_TEAM": "ops"}
        one = {"AGENTWARE_KNOWLEDGE_DIR": os.path.join(was, team)}
        settings = os.path.join(ana.home, ".agentware", "config.env")
        os.makedirs(os.path.dirname(settings), exist_ok=True)
        os.makedirs(os.path.dirname(moved))
        os.rename(was, moved)
        ana.clone = moved
        for names, new, in_file in ((root, moved, True), (one, os.path.join(moved, team), True),
                                    (root, moved, False),
                                    (one, os.path.join(moved, team), False)):
            with self.subTest(names=sorted(names), in_file=in_file):
                with open(settings, "w", encoding="utf-8") as f:
                    f.write("".join("%s=%s\n" % row for row in names.items()) * in_file)
                env, lines = {} if in_file else names, set()
                for program, words in ((MEMFOR, ("setup",)), (MEMFOR, ("status",)),
                                       (MEMFOR, ()), (None, ("recall", "tea"))):
                    code, out, err = ana.command(
                        *words, **dict({"program": program} if program else {}, **env))
                    said = out + err
                    was_at = next(iter(names.values()))
                    if words == ("setup",):  # a sentence of its own, with both ways on
                        was_at = was_at.replace(ana.home, "~", 1)
                        self.assertIn("You want to begin a new one?", said)
                    self.assertIn(was_at, said, words)
                    self.assertIn("On a drive that is not connected? Then connect it", said)
                    self.assertNotIn("of the old kind", said)
                    self.assertNotEqual(code, 0, said)
                    lines.add(next(r.split("If it moved:  ")[1] for r in said.split("\n")
                                   if "If it moved:  " in r))
                self.assertEqual(len(lines), 1, lines)
                line = lines.pop().replace("NEW-FOLDER", "'%s'" % new.replace(os.sep, "/"))
                if in_file:
                    ana.typed(line)
                else:  # the next command in the same terminal
                    key, value = line.replace("export ", "").split("=", 1)
                    env = dict(env, **{key: value.strip("'")})
                self.assertIn("tea", ana.command("recall", "tea", **env)[1])
                self.assertFalse([f for f in os.listdir(moved) if f not in (".git", "teams")])

    # --- what goes on
    def test_a_team_with_a_note_and_no_row(self):
        self.ana.write("teams/old/work/p/a.md", b"a\n")
        self.lead(self.ana, "old")
        self.assertIn("FIRST_RUN", self.hook("session-start.sh"))
        self.hook("log-prompt.sh")
        self.assertIn(b"hi", self.ana.read("teams/old/logs/prompts.log"))
        code, _err = self.ana.learn("first")
        self.assertEqual(code, 0)
        self.assertIsNotNone(self.there("teams/old/learnings/first.md"))

    def test_the_commands_that_put_it_right(self):
        self.lead(self.ana, "typo")
        for words in (("config",), ("team", "list")):
            self.assertEqual(self.ana.command(*words)[0], 0, words)
        self.assertFalse(os.path.exists(os.path.join(self.ana.clone, "teams", "typo")))
        self.assertEqual(self.ana.command("team", "create", "typo", "--handle", "ana")[0], 0)
        self.assertEqual(self.ana.learn("first")[0], 0)

    def test_setup_goes_on_too(self):
        """The first setup, which chooses the memory, comes with a later change."""
        import agentware_lib.cli as cli
        import agentware_lib.core.cmdline as cmdline
        import agentware_lib.core.config.sessionplace as sessionplace
        missing = os.path.join(self.ana.clone, "gone")
        with mock.patch.dict(os.environ, AGENTWARE_KNOWLEDGE_DIR=missing):
            for word, refused in (("setup", False), ("recall", True)):
                args = argparse.Namespace(command=word, func=None)
                said = cli._leads_nowhere(args, sessionplace.Command(
                    makes=cmdline._makes_a_memory(args)))
                self.assertEqual(bool(said), refused, word)

    def test_a_clone_that_is_older_than_the_team(self):
        ben = Computer(self, "ben", self.hub)
        code, _out, err = self.ana.command(
            "team", "create", "new", "--handle", "ana", AGENTWARE_ORG_ROOT=self.ana.clone)
        self.assertEqual(code, 0, err)
        self.lead(ben, "new")
        code, err = ben.learn("first")
        self.assertEqual(code, 125)
        self.assertIn(" kb-git pull", err)
        self.assertFalse(os.path.exists(os.path.join(ben.clone, "teams", "new")))
        line = next(r.split(":  ")[1] for r in err.split("\n") if "Made elsewhere" in r)
        self.assertIn("kb-git pull: ", ben.typed(line))
        self.assertEqual(ben.learn("first")[0], 0)
        self.assertIsNotNone(self.there("teams/new/learnings/first.md"))

    def test_a_pull_that_does_not_bring_it_makes_no_folder(self):
        self.lead(self.ana, "typo")
        code, out, err = self.ana.command("kb-git", "pull")
        self.assertEqual((code, out), (0, "kb-git pull: up to date\n"))
        self.assertIn('there is no team "typo"', err)
        self.assertFalse(os.path.exists(os.path.join(self.ana.clone, "teams", "typo")))

    def test_the_loop_does_not_begin(self):
        self.lead(self.ana, "typo")
        done = subprocess.run([BASH, "agentware.sh", "some-feature", "--dry-run"],
                              cwd=REPO_ROOT, env=self.ana.env, stdin=subprocess.DEVNULL,
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=120)
        self.assertEqual(done.returncode, 125, done.stdout)
        self.assertIn(b'there is no team "typo"', done.stdout)

    def test_codex_writes_no_log_either(self):
        self.lead(self.ana, "typo")
        disk = self.disk()
        subprocess.run(
            [sys.executable, os.path.join(REPO_ROOT, "scripts", "hooks",
                                             "codex-stream.py"), "--prompt", "hi"],
            input=b'{"type": "item.completed", "item": {"type": "command_execution"}}\n',
            cwd=self.ana.home, env=self.ana.env, check=True, stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL, timeout=120)
        self.assertEqual(self.disk(), disk)


if __name__ == "__main__":
    unittest.main()
