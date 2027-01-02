"""Every git line that memfor prints works as it stands (S29).

An answer names a line and the folder for it. Here each one is cut out of the real
output and typed in a shell, in that folder, and nothing about it is changed. Only the
word NAME asks for something: there a person puts in what the answer lists. After it the
next note arrives where the answer has promised it.
"""

import json
import os
import re
import shlex
import shutil
import subprocess
import unittest
from unittest import mock

from tests.integration._two_clones_support import BASH, LedTestCase

import agentware_lib.core.say as say

#: The program stands in quotes on Windows, and wherever its folder has a space.
LINE = re.compile(
    r"  ((?:git|(?:& )?'[^'\n]*agentware(?:\.cmd)?'|\S*agentware(?:\.cmd)?) \S.*?)(?=  |\n|$)")
FOLDER = re.compile(r"in a terminal, in the folder (.+?):(?=  |\n)")
OPS = "teams/ops/"
#: Settings of a person that change what `git pull`, `git merge` and `git push` do.
ODD = (("pull.rebase", "true"), ("merge.ff", "only"), ("push.default", "nothing"),
       ("branch.autoSetupRebase", "always"))
#: This one leads to a new clone: `tests/integration/test_two_clones.py` types it.
ELSEWHERE = {"clone"}


class PrintedLinesTest(LedTestCase):

    def further(self):
        for name, value in ODD:
            self.ana.git("config", "--global", name, value)
        self.ana.git("branch", "--unset-upstream")
        self.ana.git("branch", "-u", "origin/main")

    def test_each_line_works_as_it_is_printed(self):
        """Every `way_…` of this class; then no git line of the table is left."""
        self.seen, self.turn = [], 0
        for way in [name for name in dir(self) if name.startswith("way_")]:
            with self.subTest(way=way):
                self.setUp()
                getattr(self, way)()
        for key, words in say._LINES.items():
            if words[0] == "git" and key not in ELSEWHERE:
                like = r"\S+".join(re.escape(part) for part in re.split(
                    r"\{\w+\}", " ".join(words)))
                with self.subTest(line=key):
                    self.assertTrue([line for line in self.seen if re.match(
                        like.replace(r"'\S+", r"'.+"), line.replace("'", ""))], like)

    # --- what a person does
    def lines(self, text):
        """The lines of an answer, without those that only ask for a new folder."""
        return [line for line in LINE.findall(text) if "NEW-FOLDER" not in line]

    def type_it(self, line, text, name=None):
        """In the folder that the answer names; the word of a person in a terminal."""
        self.seen.append(line)
        line = line.replace("NAME", name) if name else line
        if " kb-git branch " in line:
            code, said = self.ana.person(*shlex.split(line)[1 + line.startswith("& "):])
            self.assertEqual(code, 0, said)
            return said
        if not line.startswith("git "):
            self.turn += 1          # on Windows in PowerShell and in Git Bash, in turn
            return self.ana.typed(line, powershell=self.turn % 2 or line.startswith("& "))
        folder = FOLDER.search(text)
        self.assertIsNotNone(folder, text)
        folder = folder[1].strip("'")
        self.assertTrue(os.path.samefile(folder, self.ana.clone), folder)
        return self.ana.run(BASH, "-c", line, cwd=folder)

    def type_all(self, text, name=None):
        lines = self.lines(text)
        self.assertTrue(lines, text)
        return [self.type_it(line, text, name) for line in lines]

    def says(self, words, topic="new"):
        """The next note stays here, and the answer says why."""
        code, err = self.ana.learn(topic)
        self.assertEqual(code, 0, err)
        self.assertIn(words, err)
        return err

    def on(self, topic, hub=None, branch="main"):
        return not subprocess.run(
            ["git", "cat-file", "-e", "%s:%slearnings/%s.md" % (branch, OPS, topic)],
            cwd=hub or self.hub, stderr=subprocess.DEVNULL).returncode

    def goes_on(self, *topics, hub=None, branch="main"):
        """After a way out nothing is left to say, and nothing is lost."""
        self.assertEqual(self.ana.learn("after"), (
            0, "memfor: saved and sent: %slearnings/after.md.\n" % OPS))
        for topic in ("first", "after", *topics):
            self.assertTrue(self.on(topic, hub, branch), topic)
            self.assertIsNotNone(self.ana.read("%slearnings/%s.md" % (OPS, topic)))

    # --- the server
    def there_do(self, *words):
        subprocess.run(["git", *words], cwd=self.hub, check=True)

    def fork(self):
        path = self.hub[:-len("hub.git")] + "fork.git"
        subprocess.run(["git", "clone", "-q", "--bare", self.hub, path], check=True)
        return path

    # --- the ways out
    def way_taken_back(self):
        self.there_do("update-ref", "refs/heads/main", "main~1")
        self.assertFalse(self.on("first"))
        self.type_all(self.says("taken back"))
        self.goes_on("new")

    def way_added_against_the_ignore_list(self):
        name = OPS + "work/p/a list.log"
        self.ana.write(OPS + "work/p/.gitignore", b"*.log\n")
        self.ana.write(name, b"wanted\n")
        self.ana.git("add", "-f", name)
        self.type_all(self.says("your ignore list names it"))
        self.goes_on("new")
        self.assertEqual(self.there(name), b"wanted\n")

    def way_new_name_there(self):
        self.there_do("branch", "-m", "main", "trunk")
        self.there_do("symbolic-ref", "HEAD", "refs/heads/trunk")
        self.type_all(self.says("Its main branch is trunk now"))
        self.goes_on("new", branch="trunk")

    def way_new_name_there_and_no_main_one(self):
        self.there_do("branch", "-m", "main", "trunk")
        self.there_do("symbolic-ref", "HEAD", "refs/heads/nothing")
        self.type_all(self.says("It has: trunk"), "trunk")
        self.goes_on("new", branch="trunk")

    def way_not_in_the_member_list(self):
        """The line names the memory, because this computer may know several."""
        rows = {"teams": [{"name": "ops"}], "members": [{"user": "ben", "team": "ops"}]}
        self.ana.write("teams/registry.json", json.dumps(rows).encode())
        self.ana.git("add", "-A")
        self.ana.git("commit", "-q", "-m", "a member list")
        with mock.patch.dict(self.ana.env, AGENTWARE_USER_HANDLE="ana"):
            text = self.says("you are not in the member list")
        line = self.lines(text)[0]
        self.assertIn(" --repo ", line)
        self.type_it(line.replace("HANDLE", "ana"), text, "ops")
        there = json.loads(self.ana.read("teams/registry.json"))["members"]
        self.assertEqual(sorted(row["user"] for row in there), ["ana", "ben"])
        self.goes_on("new")

    def way_empty_server(self):
        self.hub = self.hub[:-len("hub.git")] + "new.git"
        subprocess.run(["git", "init", "-q", "--bare", "-b", "main", self.hub], check=True)
        self.ana.git("remote", "set-url", "origin", self.hub)
        text = self.says("which one is meant")
        self.type_it(self.lines(text)[0], text)
        self.type_all(self.says("the server is empty", "new-2"))
        self.goes_on("new", "new-2")

    def way_notes_on_the_other_branch(self):
        self.ana.git("switch", "-q", "-c", "next")
        self.ana.git("push", "-q", "-u", "origin", "next")
        self.ana.write("teams/ui/work/p/more.md", b"so both have gone on\n")
        self.ana.git("add", "-A")
        self.ana.git("commit", "-q", "-m", "on next")
        self.ana.git("switch", "-q", "main")
        self.ana.git("config", "merge.ff", "only")  # a person's setting; the line goes past it
        self.assertEqual(self.ana.learn("old", AGENTWARE_KB_PUSH="0")[0], 0)
        code, said = self.ana.person("kb-git", "branch", "next")
        self.assertEqual(code, 125, said)
        self.type_all(said)
        self.assertEqual(self.ana.person("kb-git", "branch", "next")[0], 0)
        self.goes_on("old", branch="next")

    def way_branch_not_here(self):
        self.ana.git("switch", "-q", "-c", "topic")
        self.ana.git("branch", "-D", "main")
        text = self.says("branch main is no longer here")
        for line in self.lines(text)[1:]:  # the first one would keep another branch
            self.type_it(line, text)
        self.goes_on("new")

    def way_lost_folder(self):
        os.unlink(os.path.join(self.ana.clone, "teams", "ops", ".team-id"))
        text = self.says("has lost its .team-id")
        back, gone = self.lines(text)
        self.type_it(back, text)
        self.goes_on("new")
        shutil.rmtree(os.path.join(self.ana.clone, "teams", "ops"))
        self.ana.write(OPS + "MAIN.md", b"x\n")
        self.ana.write(OPS + ".initialized", b"x\n")
        text = self.says("has lost its .team-id", "last")
        self.type_it(self.lines(text)[1], text)
        self.assertEqual(gone, self.lines(text)[1])
        self.ana.agentware("kb-git", "push")
        self.assertFalse(self.on("first"))

    def way_notes_gone(self):
        for k in (0, 1):
            for part in ("learnings", "work"):
                shutil.rmtree(os.path.join(self.ana.clone, "teams", "ops", part))
            for name in ("MAIN.md", ".initialized"):
                os.unlink(os.path.join(self.ana.clone, "teams", "ops", name))
            code, _out, err = self.ana.command("kb-git", "commit")
            self.assertEqual(code, 0, err)
            self.assertIn("notes are gone from teams/ops at once", err)
            self.type_it(self.lines(err)[k], err)
            self.assertEqual(self.ana.read(OPS + "MAIN.md") is None, bool(k))
        self.ana.agentware("kb-git", "push")
        self.assertFalse(self.on("first"))

    def way_only_the_last_state(self):
        os.rename(self.hub, self.hub + ".off")
        text = self.says("Not sent yet")
        os.rename(self.hub + ".off", self.hub)
        self.type_all(text)
        self.goes_on("new")

    def way_aside(self):
        note = OPS + "work/p/list.md"
        self.ben.git("pull", "-q", "--ff-only")
        self.ben.write(note, b"his\n")
        self.ben.git("commit", "-q", "-a", "-m", "his")
        self.ben.git("push", "-q")
        self.ana.write(note, b"mine\n")
        text = self.says("somebody changed the same line")
        done, aside = self.lines(text)
        self.assertIn(note, self.type_it(aside, text))
        self.assertIn("1 cleared", self.type_it(done, text))
        self.goes_on("new")

    # --- git sends the memory elsewhere now: one line goes along, the others go back
    def elsewhere(self, how):
        """-> the server to which git sends it now, or None."""
        git, path = self.ana.git, None if how in ("nowhere", "branch") else self.fork()
        if how == "follows":
            git("remote", "add", "fork", path)
            git("fetch", "-q", "fork")
            git("branch", "-q", "-u", "fork/main")
        elif how == "address":
            git("remote", "set-url", "origin", path)
        elif how == "mine":
            git("remote", "remove", "origin")
            git("remote", "add", "mine", path)
            git("push", "-q", "-u", "mine", "main")
        elif how == "branch":
            git("push", "-q", "-u", "origin", "main:side")
        elif how == "nowhere":
            git("branch", "--unset-upstream")
        elif how == "setting":
            git("config", "url.%s.insteadOf" % path, self.hub)
        elif how == "pushes":
            git("remote", "set-url", "--push", "origin", path)
        elif how == "pushes, for all":
            git("config", "--global", "url.%s.pushInsteadOf" % path, self.hub)
        return path

    def back(self, how):
        path = self.elsewhere(how)
        text = self.says("which one is meant")
        for line in self.lines(text.split("To stay with ")[1]):
            self.type_it(line, text)
        self.goes_on("new")
        if path:
            self.assertFalse(self.on("new", path))

    def way_back_follows(self):
        self.back("follows")

    def way_back_address(self):
        self.back("address")

    def way_back_mine(self):
        self.back("mine")

    def way_back_branch(self):
        self.back("branch")

    def way_back_nowhere(self):
        self.back("nowhere")

    def way_on(self):
        path = self.elsewhere("follows")
        text = self.says("which one is meant")
        self.type_it(self.lines(text)[0], text)
        self.goes_on("new", hub=path)
        self.assertFalse(self.on("new"))

    def way_a_setting(self):
        path = self.elsewhere("setting")
        text = self.says("which one is meant")
        shown = self.type_it(self.lines(text)[1], text)
        self.assertIn(path, shown)
        self.ana.git("config", "--unset", shown.split()[0])
        self.goes_on("new")

    def way_pushes_elsewhere(self, how="pushes"):
        self.elsewhere(how)
        text = self.says("pushes to another place")
        # Also in which file it stands, for that can be the one for all repositories.
        place, setting = self.type_all(text)[0].split("\t")
        self.assertEqual(place[:5], "file:")
        self.ana.git("config", "--file", place[5:].strip('"'), "--unset", setting.split()[0])
        self.goes_on("new")

    def way_pushes_to_several_places(self):
        path = self.elsewhere("pushes")
        self.ana.git("remote", "set-url", "--add", "--push", "origin", self.hub)
        text = self.says("to several places")
        for shown in self.type_all(text):
            self.assertIn(path, shown)
        self.assertFalse(self.on("new"))
        self.ana.git("config", "--unset-all", "remote.origin.pushurl")
        self.goes_on("new")

    def way_pushes_by_another_remote(self):
        self.ana.git("remote", "add", "fork", self.fork())
        self.ana.git("config", "branch.main.pushRemote", "fork")
        text = self.says("another one than it comes from")
        self.assertIn("branch.main.pushremote fork", self.type_all(text)[1])
        self.ana.git("config", "--unset", "branch.main.pushRemote")
        self.goes_on("new")

    def way_pushes_elsewhere_for_all(self):
        self.way_pushes_elsewhere("pushes, for all")


if __name__ == "__main__":
    unittest.main()
