"""Owning test for agentware_lib.ops.namedplaces (which places does a tool call name?)."""

from tests._paths import link_folder, network_away
from tests.unit.ops._start_support import StartTestCase

import os
import unittest
from unittest import mock

import agentware_lib.core.startrecord as startrecord
import agentware_lib.ops.closedplaces as closedplaces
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

    def test_a_team_that_only_the_shell_knows(self):
        self.refused("for t in ops ui; do cat %s/teams/$t/note.md; done" % self.work,
                     'for t in ops ui; do cat "%s/teams/${t}/note.md"; done' % self.work,
                     "cat %s/teams/$(echo ui)/note.md" % self.work, "ls ../work/$x",
                     why="above a memory")
        self.refused("for t in ops ui; do cat teams/$t/note.md; done", cwd=self.ops,
                     why="above a memory")
        self.goes("for f in a b; do cat %s/$f.md; done" % self.ops, "cat $x/teams/a", "cat ../$x/a",
                  "cat ../work/shared/$x")
        self.goes("cat $x/a", "cat $x", "echo $1", cwd=self.ops)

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
                  "grep -r marker %s" % self.ops, "rg marker %s/shared" % self.work,
                  "tar xzf x.tgz -C %s" % home, "tar --extract -f x.tar -C %s" % home)

    def test_a_pattern_for_any_depth(self):
        """`**` stands for as many folders as it likes, so also for those of a deep place."""
        self.lock = self.lock._replace(closed=[self.ui.replace("/", os.sep)], written=[],
                                       repo=None)
        self.refused("cat %s/**/note.md" % self.tmp, "cat ../**/note.md", why="above a memory")
        self.goes("cat **/note.md", "cat ../shop/**/a.py", "cat ../*/note.md")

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

    def test_my_own_file_without_two_dashes(self):
        """As it is typed most of the time. git itself refuses a word that can be both a
        commit and a file."""
        self.goes("git diff note.md", "git diff HEAD~1 note.md", "git log -p note.md",
                  "git blame note.md", "git log -p -n 3 note.md", "git show HEAD note.md",
                  cwd=self.ops)
        self.write(self.work + "/plan.md", "of all teams\n")
        self.refused("git log -p -S note.md", "git log -p --author note.md", "git show nowhere.md",
                     "git bundle create note.md HEAD", "git archive -o note.md HEAD",
                     "git diff note.md ../../plan.md", cwd=self.ops, why="history of all")
        self.refused("git diff note.md ../ui/note.md", "git diff HEAD:teams/ui/a.md note.md",
                     cwd=self.ops)

    def test_the_git_folder_itself(self):
        os.makedirs(self.work + "/.git/objects")
        self.write(self.work + "/.git/HEAD", "ref: x\n")
        self.lock = namedplaces.Lock.of(self.made, self.loaded())
        self.refused("git --git-dir=%s/.git show HEAD" % self.work, "cat %s/.git/HEAD" % self.work,
                     "GIT_DIR=%s/.git git show" % self.work)
        self.refused("git --git-dir=../../.git show HEAD", "git --git-dir ../../.git show HEAD",
                     "GIT_DIR=../../.git git show", cwd=self.ops)

    def test_the_name_of_git_as_the_system_reads_it(self):
        """Where capital and small letters are one name, `GIT` is git. Else it is another
        program."""
        other = ("GIT show HEAD", "Git.EXE log -p", "GIT -C . show", "/usr/bin/GIT show",
                 "& GIT show HEAD", "bash -c 'GIT show HEAD'")
        for folds, ask in ((True, self.refused), (False, self.goes)):
            with mock.patch.object(namedplaces, "_FOLDS", folds):
                ask(*other, cwd=self.ops, **({"why": "history of all"} if folds else {}))
                self.refused("git show HEAD", "git.exe show HEAD", "git.cmd show HEAD",
                             "& git show HEAD", "& 'git' show HEAD", cwd=self.ops,
                             why="history of all")
                self.goes("GIT status", "GIT show HEAD:./note.md", "digit show HEAD",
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
                     "\\\\%s\\c$\\x" % namedplaces.platform.node()):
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


class NetworkAwayTest(PlacesTestCase):
    """Windows cannot say where a path leads while its network folder is away."""

    def looked_at(self, note, away):
        """What is asked of a path in there, by a tool, in a command, and from that folder."""
        with network_away(away):
            self.lock = namedplaces.Lock.of(self.made, self.loaded())
            return {self.ask("Read", {"file_path": note}), self.run_("cat '%s'" % note),
                    self.run_("cat ./a.md", os.path.dirname(note)),
                    self.ask("Glob", {"pattern": os.path.dirname(note) + "/*.md"})}

    def test_what_is_open_stays_open(self):
        share = self.folder("share")
        for away in (share, self.tmp, os.path.join(os.path.splitdrive(share)[0], os.sep)):
            self.assertEqual(self.looked_at(share + "/a.md", away), {None}, away)
            self.assertEqual(self.looked_at(self.ops + "/a.md", away), {None}, away)

    def test_what_is_closed_stays_closed(self):
        way = os.path.join(self.tmp, "way")
        link_folder(self.ui, way)
        for note, away in ((self.ui, self.ui), (self.ui, self.work), (self.other, self.tmp),
                           (self.flat, self.flat), (way, self.ui + "/a.md")):
            self.assertEqual(self.looked_at(note + "/a.md", away), {"other memory"},
                             (note, away))

    def test_a_drive_that_gives_no_answer_the_second_time(self):
        """`Z:/work` leads to another name. That was known when the list was made, and then
        the drive went away: the path stays as it is written."""
        drive = self.folder("drive")
        for name, target in (("work", self.work), ("notes", self.flat)):
            link_folder(target, os.path.join(drive, name))
        self.settings["repositories"]["work"]["folder"] = os.path.join(drive, "work")
        self.settings["flat"] = os.path.join(drive, "notes")
        self.save_settings()
        self.lock = namedplaces.Lock.of(self.made, self.loaded())
        self.refused("rg marker", cwd=drive, why=None)     # no link in it is followed
        with mock.patch.object(os.path, "realpath", side_effect=OSError(64, "away")):
            for place in ("work/teams/ui", "notes"):
                note = os.path.join(drive, *place.split("/"), "a.md")
                self.assertEqual(self.ask("Read", {"file_path": note}), "other memory", note)
                self.refused("cat '%s'" % note, "cat '%s/%s'/*.md" % (drive, place))
            for note in ("work/teams/ops/a.md", "work/shared/a.md", "notes2/a.md"):
                self.goes("cat '%s/%s'" % (drive, note))

    def test_git_and_a_team_that_only_the_shell_knows(self):
        with network_away(self.work):
            self.refused("git show HEAD", cwd=self.ops, why="history of all")
            self.goes("git show HEAD -- note.md", cwd=self.ops)
            self.refused("cat %s/teams/$t/a.md" % self.work, why="above a memory")
            self.refused("cat note.md teams/ui/note.md", cwd=self.ops)
            self.refused("cat %s/note.md teams/ui/note.md" % self.ops)

    def test_a_chat_text_in_a_prompt(self):
        mine = closedplaces.chat_texts("codex")[0]
        with network_away(mine, self.shop):
            namedplaces.check_prompt("look at @src/a.py", self.shop, self.lock, MINE)
            with self.assertRaises(startrecord.Refused):
                namedplaces.check_prompt("look at @%s/a" % mine, self.shop, self.lock, MINE)

    def test_this_computer_by_its_network_name(self):
        """What is written decides, before anybody asks the disk."""
        with mock.patch.object(namedplaces, "WINDOWS", True), \
                mock.patch.object(os.path, "realpath", side_effect=OSError(64, "away")):
            self.assertEqual(self.ask("Read", {"file_path": "\\\\localhost\\c$\\x"}),
                             "network path")


class NameWithBlanksTest(PlacesTestCase):
    """My repository is `my work [new]`: the shell needs quotes, and `[new]` is a pattern."""

    NAME = "my work [new]"

    def folder(self, name, *more):
        return super().folder(self.NAME if name == "work" else name, *more)

    def given(self, **change):
        return super().given(**dict({"REPO": self.folder("work")}, **change))

    def setUp(self):
        super().setUp()
        self.work = self.folder("work").replace(os.sep, "/")
        self.write(self.ops + "/my notes/a.md", "text\n")
        self.folder("my shop", "src")

    def test_quoted(self):
        work, blank = self.work, self.work.replace(" ", "\\ ").replace("[", "\\[")
        self.refused("cat '%s/teams/ui/note.md'" % work, "cd '%s/teams/ops'; cat ../ui/note.md" % work, "cat \"%s\"/teams/ui/x" % work,
                     "bash -c \"cd '%s/teams/ops'; cat ../ui/note.md\"" % work,
                     "python3 -c 'print(open(\"%s/teams/ops/../ui/note.md\"))'" % work,
                     "cat --file='%s/teams/ui/note.md'" % work)
        self.refused("cat '%s'/teams/u*/note.md" % work, "ls '%s/teams'" % work,
                     "grep -r x '%s'" % work, "cd '%s' && cat teams/ui/note.md" % work,
                     "git -C '%s' show HEAD:teams/ui/note.md" % work,
                     "find '%s' -name a" % work, why="above a memory")
        self.refused("git -C '%s/teams/ops/my notes' show" % work,
                     "cd '%s/teams/ops/my notes' && git log -p" % work, why="history of all")
        if os.name != "nt":
            self.refused("cat %s/teams/ui/note.md" % blank)
            self.refused("cat %s/teams/w*/note.md" % blank, why="above a memory")
            self.refused("git -C %s/teams/ops/my\\ notes show" % blank, why="history of all")

    def test_my_own_work(self):
        work, shop = self.work, os.path.join(self.tmp, "my shop").replace(os.sep, "/")
        self.goes("cat '%s/teams/ops/my notes/a.md'" % work, "cat '%s/teams/ops/new.md'" % work,
                  "cd '%s' && grep -r x ." % shop, "cd '%s' && find . -name a && ls -R" % shop,
                  "cd '%s'; cd src; rg x" % shop, "grep -r x '%s/teams/ops/my notes'" % work,
                  "git -C '%s/teams/ops' show 'HEAD:teams/ops/my notes/a.md'" % work,
                  "git -C '%s/teams/ops/my notes' log --oneline" % work,
                  "git commit -m \"it's done; don't (ever) look\"", "echo 'a \"b c\" d' | wc")


class CodeBehindAPlaceTest(NameWithBlanksTest):
    """The same with a name that is no pattern. A place with blanks in the middle of code
    is no reason to take all of the code for its name."""

    NAME = "my work"

    def test_code_behind_a_place(self):
        for code in ("x=%s; cat ../ui/note.md", "echo a:%s && cat ../ui/note.md",
                     "echo a:%s $(cat ../ui/note.md)", "echo a:%s\ncat '../ui/note.md'",
                     "cd '%s'; cat ../ui/note.md"):
            self.refused('bash -c "%s"' % code % (self.work + "/teams/ops"), cwd=self.ops)
        self.write(self.ops + "/it's; cd ..; cat ui", "text\n")
        self.goes('cat "%s/teams/ops/it\'s; cd ..; cat ui"' % self.work,
                  'cat "%s/teams/ops/the new one\'s.md"' % self.work,
                  'bash -c "x=%s/teams/ops; cat note.md"' % self.work, cwd=self.ops)


class PromptTest(PlacesTestCase):

    def taken(self, text):
        try:
            namedplaces.check_prompt(text, self.shop, self.lock, MINE)
        except startrecord.Refused as refused:
            return refused.situation
        return None

    def test_a_chat_text_in_a_prompt(self):
        texts = self.home + "/.claude/projects/my p/"
        for path in (texts + THEIRS + ".jsonl", self.home + "/.claude/history.jsonl",
                     self.home + "/.codex/sessions/2026/a.jsonl", texts):
            for text in ('look at @"%s" please', '@"%s"', 'a\n@"%s#L1-20"'):
                self.assertEqual(self.taken(text % path), "chats of all", text % path)
        plain = texts.replace("my p", "p") + THEIRS + ".jsonl"
        for text in ("see @%s.", "(see) @%s, please", "@%s#L3"):
            self.assertEqual(self.taken(text % plain), "chats of all", text)
        self.assertEqual(self.taken("@~/.claude/projects/p/%s.jsonl" % THEIRS), "chats of all")

    def test_what_goes_through(self):
        for text in ("hi", "@", "ana@example.invalid", "@src/a.py and @nowhere",
                     "~/.claude/history.jsonl is a file", "@~/.claude/settings.json",
                     "@%s/.claude/projects/p/%s.jsonl" % (self.home, MINE)):
            self.assertIsNone(self.taken(text), text)


if __name__ == "__main__":
    unittest.main()
