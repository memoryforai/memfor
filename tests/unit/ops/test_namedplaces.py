"""Owning test for agentware_lib.ops.namedplaces (which places does a tool call name?)."""

from tests.unit.ops._start_support import StartTestCase

import os
import unittest
from unittest import mock

import agentware_lib.core.startrecord as startrecord
import agentware_lib.ops.namedplaces as namedplaces

MINE = "0a1b2c3d-1111-4222-8333-444455556666"
THEIRS = "0a1b2c3d-1111-4222-8333-444455557777"


class PlacesTestCase(StartTestCase):

    def setUp(self):
        super().setUp()
        self.more_memories()
        self.made = self.record()
        self.lock = namedplaces.Lock.of(self.made, self.loaded())
        self.write(self.shop + "/src/a.py", "text\n")

    def ask(self, tool, given, cwd=None):
        """The situation of the refusal, or None if the call goes through."""
        try:
            namedplaces.check(tool, given, cwd or self.shop, self.lock, MINE)
        except startrecord.Refused as refused:
            refused.parts["team"] = "ops"
            self.assertTrue(str(refused))       # every part of the sentence is there
            return refused.situation
        return None

    def run_(self, text, cwd=None):
        return self.ask("Bash", {"command": text, "description": "about teams/ui"}, cwd)

    def refused(self, *texts, cwd=None, why="other memory"):
        for text in texts:
            self.assertEqual(self.run_(text, cwd), why, text)

    def goes(self, *texts, cwd=None):
        for text in texts:
            self.assertIsNone(self.run_(text, cwd), text)


class CommandTest(PlacesTestCase):

    def test_the_full_path_in_any_spelling(self):
        ui, home = self.ui, os.path.dirname(self.home)
        os.environ["PLACE"] = self.work
        self.refused(
            "cat %s/note.md" % ui, "cat '%s/note.md'" % ui, 'cat "%s"/note.md' % ui,
            "cat %s/te\"am\"s/ui/note.md" % self.work, 
            "cat $PLACE/teams/ui/note.md", "cat ${PLACE}/teams/ui/note.md",
            "cat <%s/note.md" % ui, "x=%s; cat $x/note.md" % ui, "cp -r %s ." % ui,
            "python3 -c 'print(open(\"%s/note.md\").read())'" % ui,
            "node -e 'fs.readFileSync(\"%s/note.md\")'" % ui,
            "cat %s/./teams//ui/note.md" % self.work, "cat --file=%s/note.md" % ui,
            "cat %s/teams/ops/../ui/note.md" % self.work, "echo $(cat %s/note.md)" % ui,
            "cat <<X | sh\ncat %s/note.md\nX" % ui, "cat %s/note.md" % self.other,
            "cat %s/x" % self.flat, "ls %s/old-notes" % home)

    def test_the_home_folder(self):
        os.environ["HOME"] = os.environ["USERPROFILE"] = self.tmp
        self.refused("cat ~/work/teams/ui/note.md", "cat $HOME/work/teams/ui/note.md",
                     'cat "${HOME}/old-notes/x"', "cat ~/old-notes/x", "cd; cat old-notes/x",
                     "cd ~ && cat work/teams/ui/note.md", "bash -c 'cat ~/old-notes/x'")
        self.goes("ls ~", "cat ~/shop/src/a.py", "echo ~")

    def test_a_sign_that_the_shell_takes_out(self):
        self.refused("cat %s/teams/%s/note.md" % (self.work, "u^i" if os.name == "nt" else
                                                  "u\\i"))

    def test_a_relative_path(self):
        os.symlink(self.ui, self.shop + "/link")
        self.refused("cat ../work/teams/ui/note.md", "cat link/note.md", "cat link",
                     "cd ../work/teams/ops && cat ../ui/note.md",
                     "cd ../work/teams/ops; cd /; cd -; cat ../ui/note.md",
                     "cd ../work/teams/ops; cd ../ui", "pushd ../work/teams/ops; cat ../ui/x",
                     "tar c -C %s ../ui" % self.ops)
        self.refused("cat ../ui/note.md", "cat ../../teams/ui/note.md", cwd=self.ops)

    def test_the_repository_itself(self):
        self.refused("ls ../work", "ls ../work/teams", "cat ../work/teams/*/note.md",
                     "cat ../work/teams/u?/note.md", "cat ../w*/teams/[u]i/note.md",
                     "grep -r x ../work", "python3 -c 'import os; os.walk(\"%s\")'" % self.work,
                     why="above a memory")
        self.goes("ls ../work/shared", "cat ../work/teams/ops/*.md",
                  "cat ../work/teams/registry.json", "cat ../work/teams/ops/note.md")

    def test_a_name_beside_the_repository(self):
        self.refused("git show HEAD:teams/ui/note.md", "cat teams/ui/note.md",
                     cwd=self.ops)
        self.refused("ls %s; cat teams/ui/note.md" % self.ops,
                     "diff %s/note.md teams/ui/note.md" % self.ops)

    def test_searches_from_above(self):
        home = self.tmp
        for text in ("grep -r marker %s", "grep -Rn marker %s", "rg marker %s", "find %s -name x",
                     "ls -R %s", "cp -r %s /tmp/x", "tar cf x.tar %s", "tree %s", "fd x %s",
                     "cd %s && rg marker", "cd %s; grep --recursive marker .", "rsync -a %s /x",
                     "python3 -c 'import os; list(os.walk(\"%s\"))'", "grep marker -r %s"):
            self.refused(text % home, why="above a memory")
        self.refused("rg marker", cwd=home, why="above a memory")
        self.goes("rg marker", "grep -r marker .", "find . -name x", "ls %s" % home,
                  "grep marker %s/shop/src/a.py" % home, "tar cf x.tar src",
                  "grep -r marker %s" % self.ops, "rg marker %s/shared" % self.work)

    def test_ordinary_work(self):
        self.goes("", "git status", "git log -p", "git show HEAD", "make test", "echo 1/2",
                  "python3 -m unittest tests.unit", "npm run build && npm test",
                  "git commit -m 'teams and notes'", "sed -i s/a/b/ src/a.py", "cat /etc/hosts",
                  "scripts/agentware learn --topic ui --summary 'about teams'",
                  "cat $NOT_SET/teams", "echo '%s-other'" % self.ui, "curl https://example.com/x")

    def test_a_very_long_command(self):
        text = "echo " + "word " * 20000
        self.goes(text)
        self.refused(text + "; cat %s/note.md" % self.ui)


class GitTest(PlacesTestCase):

    def test_the_history_of_all_teams(self):
        self.refused("git show HEAD", "git log -p", "git log --stat", "git diff HEAD~1",
                     "git cat-file -p HEAD^{tree}",
                     "git archive HEAD", "git -c a=b show HEAD",
                     "git log -S marker", "git stash show -p", cwd=self.ops,
                     why="history of all")
        self.refused("git -C %s show HEAD" % self.ops, "cd %s && git show" % self.ops,
                     why="history of all")

    def test_my_part_of_it(self):
        self.goes("git log", "git log --oneline -5", "git status", "git log -p -- .",
                  "git show HEAD:teams/ops/note.md", "git show HEAD:./note.md",
                  "git diff HEAD -- note.md ../../shared", "git log -p -- note.md",
                  cwd=self.ops)

    def test_a_repository_with_one_team(self):
        """Then nothing of others is in its history."""
        lock = self.lock._replace(repo=None)
        namedplaces.check("Bash", {"command": "git show HEAD"}, self.ops, lock, MINE)


class ToolTest(PlacesTestCase):

    def test_file_tools(self):
        for tool, given in (
                ("Read", {"file_path": self.ui + "/note.md"}),
                ("Edit", {"file_path": self.shop + "/../work/teams/ui/note.md",
                          "old_string": "a", "new_string": "b"}),
                ("NotebookEdit", {"notebook_path": self.flat + "/a.ipynb"}),
                ("Grep", {"pattern": "marker", "path": self.ui}),
                ("mcp__files__read", {"paths": [self.ui + "/note.md"]}),
                ("mcp__files__read", {"uri": "file://" + self.ui + "/note.md"}),
                ("mcp__shell__run", {"command": "cat %s/note.md" % self.ui})):
            self.assertEqual(self.ask(tool, given), "other memory", (tool, given))

    def test_searching_tools(self):
        above = self.tmp
        for tool, given, cwd in (
                ("Grep", {"pattern": "marker", "path": above}, None),
                ("Grep", {"pattern": "marker"}, above),
                ("Glob", {"pattern": "**/*.md"}, above),
                ("Glob", {"pattern": "**/*.md", "path": above}, None),
                ("Glob", {"pattern": self.work + "/teams/*/note.md"}, None)):
            self.assertEqual(self.ask(tool, given, cwd), "above a memory", (tool, given))
        self.assertIsNone(self.ask("Grep", {"pattern": self.ui}))
        self.assertIsNone(self.ask("Glob", {"pattern": "**/*.py"}))

    def test_a_text_is_no_place(self):
        """A note may speak of another team; only a place is refused."""
        text = "See %s/note.md\n" % self.ui
        for tool, given in (
                ("Write", {"file_path": self.shop + "/a.md", "content": text}),
                ("Edit", {"file_path": self.shop + "/a.md", "old_string": text,
                          "new_string": self.ui}),
                ("Task", {"prompt": self.ui, "description": self.ui}),
                ("Read", {"file_path": self.ops + "/note.md"}),
                ("Read", {"file_path": self.work + "/shared/rules.md"}),
                ("WebFetch", {"url": "https://example.com/teams/ui", "prompt": "x"})):
            self.assertIsNone(self.ask(tool, given), (tool, given))

    def test_a_skill_of_another_team(self):
        folder = self.skill("theirs")
        self.lock = namedplaces.Lock.of(self.made, self.loaded())
        self.refused("cat %s/SKILL.md" % folder)
        self.assertEqual(self.ask("Skill", {"skill": "theirs"}), "other memory")
        self.assertIsNone(self.ask("Skill", {"skill": "knowledge-base"}))

    def test_a_team_that_arrives_later(self):
        late = self.team("work", "late", "id-late", mine=False)
        self.lock = namedplaces.Lock.of(self.made, self.loaded())
        self.refused("cat %s/note.md" % late)


class ChatTest(PlacesTestCase):

    def test_chat_texts(self):
        startrecord.note_chat(MINE, self.made)
        root = self.home + "/.claude"
        ours = "%s/projects/-x/%s.jsonl" % (root, MINE)
        theirs = "%s/projects/-x/%s.jsonl" % (root, THEIRS)
        self.assertIsNone(self.ask("Read", {"file_path": ours}))
        self.assertIsNone(self.ask("Read", {"file_path": "%s/projects/-x/%s/tool-results/a.txt"
                                            % (root, MINE)}))
        for path in (theirs, root + "/projects", root + "/projects/-x",
                     "%s/file-history/%s/a@v1" % (root, THEIRS),
                     "/tmp/claude-1000/-x/%s/tasks/a.output" % THEIRS):
            self.assertEqual(self.ask("Read", {"file_path": path}), "chats of all", path)
            self.refused("cat " + path, why="chats of all")
        self.refused("cat %s/projects/*/*.jsonl" % root, why="chats of all")
        self.refused("cat %s/pro*/*/*.jsonl" % root, why="above a memory")
        self.assertIsNone(self.ask("Read", {
            "file_path": "/tmp/claude-1000/-x/%s/tasks/a.output" % MINE}))
        # A chat of my team that is known as such goes through, one of another does not.
        startrecord.note_chat(THEIRS, self.made)
        self.assertIsNone(self.ask("Read", {"file_path": theirs}))
        os.remove(os.path.join(startrecord.chats(), THEIRS))
        startrecord.note_chat(THEIRS, self.record(TEAM_ID="id-ui"))
        self.assertEqual(self.ask("Read", {"file_path": theirs}), "chats of all")

    def test_what_was_typed_and_the_chats_of_codex(self):
        for name in (".claude/history.jsonl", ".codex/history.jsonl", ".codex/sessions/a/b"):
            path = os.path.join(self.home, name)
            self.assertEqual(self.ask("Read", {"file_path": path}), "other memory", name)
            self.refused("tail " + path)

    def test_the_files_of_memfor(self):
        home = startrecord.home()
        self.refused("cat %s" % self.made.path, "echo x > %s/settings.json" % home,
                     "rm -r %s" % home, "python3 -c 'open(\"%s/chats/x\", \"w\")'" % home,
                     "ls ~/.memfor", why="file of memfor")
        self.goes("cat %s/x" % self.private("id-ops"))
        self.refused("cat %s/x" % self.private("id-ui"))
        self.assertIsNone(self.ask("Read", {"file_path": home + "/settings.json"}))


class WindowsTest(PlacesTestCase):

    def setUp(self):
        super().setUp()
        change = mock.patch.object(namedplaces, "WINDOWS", True)
        change.start()
        self.addCleanup(change.stop)

    def test_programs_outside(self):
        self.refused(
            "schtasks /create /tn x /tr calc", "Register-ScheduledTask -TaskName x",
            "powershell -c \"Start-ScheduledTask x\"",
            "Invoke-CimMethod -ClassName Win32_Process -MethodName Create",
            "wmic process call create calc", "explorer C:\\notes\\a.cmd", "explorer.exe a.lnk",
            "cmd /c start explorer a.cmd", why="program outside")
        self.goes("explorer .", "explorer", "explorer src", "explorer https://example.com",
                  "Get-CimInstance Win32_Process", "wmic process list",
                  "echo the explorers")

    def test_this_computer_by_its_network_name(self):
        for path in ("\\\\localhost\\c$\\x", "//localhost/c$/x", "\\\\127.0.0.1\\c$\\x",
                     "\\\\?\\UNC\\localhost\\c$\\x", "\\\\LOCALHOST@80\\c$\\x",
                     "\\\\%s\\c$\\x" % namedplaces.socket.gethostname()):
            self.assertEqual(self.ask("Read", {"file_path": path}), "network path", path)
            self.refused("type \"%s\"" % path, "type " + path, why="network path")
        for path in ("\\\\wsl.localhost\\Ubuntu\\x", "\\\\server\\share\\x"):
            self.goes("type " + path)
            self.assertIsNone(self.ask("Read", {"file_path": path}), path)
        self.goes("curl http://localhost/x", "curl https://127.0.0.1:80/x")

    def test_other_forms_of_a_path(self):
        """`realpath` of another system knows no drive, so the comparison is made up."""
        look = namedplaces._Look(self.lock, self.shop, MINE)
        for path in ("file:///C:/notes/a", "\\\\?\\C:/notes/a", "//./C:/notes/a"):
            with mock.patch.object(look, "place") as place:
                look.path(path)
            self.assertEqual(place.call_args.args[1], "C:/notes/a")

    def test_signs_of_a_path(self):
        self.assertEqual(namedplaces._bare(r'type "C:\notes\a b"'), "type C:/notes/a b")
        self.assertEqual(namedplaces._bare("cat /c/notes"), "cat c:/notes")


if __name__ == "__main__":
    unittest.main()
