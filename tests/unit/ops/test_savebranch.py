"""Owning unit file for `agentware_lib.ops.savebranch` (R-MOD-06).

The branch of a memory is noted, or obvious, or a person is asked. Never guessed.
"""

import json
import os
import unittest
from unittest import mock

from tests.unit.ops._gitenv_support import gitenv
from tests.unit.ops._saver_support import SaverTestCase

import agentware_lib.core.say as say  # noqa: E402
import agentware_lib.ops.savebranch as savebranch  # noqa: E402

MAIN = "refs/heads/main"


class PushesTest(SaverTestCase):

    def pushes(self):
        return savebranch.pushes(self.clone, "origin")

    def test_where_git_pushes_to(self):
        self.assertEqual(self.pushes(), "")
        other, hub = self.slashes(self.tmp) + "/other.git", self.slashes(self.hub)
        for key, value in (("remote.origin.pushurl", other),
                           ("url.%s.pushInsteadOf" % other, hub)):
            self.git("config", key, value)
            self.assertEqual(self.pushes(), "%s -> %s" % (hub, other), key)
            self.git("config", "--unset", key)
        self.git("config", "remote.origin.pushurl", hub)
        self.assertEqual(self.pushes(), "", "the same one")

    def test_a_login_is_no_other_place_and_is_never_kept(self):
        self.git("config", "remote.origin.url", "https://example.invalid/a.git")
        self.git("config", "remote.origin.pushurl", "https://ana:pw@example.invalid/a.git")
        self.assertEqual(self.pushes(), "")
        self.git("config", "remote.origin.pushurl", "https://ana:pw@example.invalid/b.git")
        self.assertNotIn("pw", self.pushes())
        self.assertIn("b.git", self.pushes())


class AstrayTest(SaverTestCase):
    """The attack of task 16: git was told to push elsewhere, and memfor sent to main."""

    def astray(self, *settings):
        for number, (key, value) in enumerate(settings):
            self.git("config", "--add", key, value)
        out = savebranch.astray(self.clone, savebranch.now(
            self.clone, MAIN, ["origin", MAIN]))
        for key, _value in settings:
            gitenv.git(self.repo, "config", "--unset-all", key, ok=False)
        self.git("config", "remote.origin.url", self.slashes(self.hub))
        return out

    def test_what_changes_nothing(self):
        hub, spec = self.slashes(self.hub), "refs/heads/%s:refs/heads/%s"
        self.git("remote", "add", "same", hub + "/")
        for settings in ((), [("remote.origin.url", hub + "/")],
                         [("branch.main.pushRemote", "origin")],
                         [("branch.main.pushRemote", "same")],
                         [("remote.pushDefault", "not-here")],
                         [("remote.pushDefault", "other"),
                          ("branch.main.pushRemote", "origin")],
                         [("remote.origin.push", "main")], [("remote.origin.push", ":")],
                         [("remote.origin.push", "HEAD")],
                         [("remote.origin.push", spec % ("x", "y")),
                          ("remote.origin.push", "+" + spec % ("*", "*"))]):
            with self.subTest(settings=settings):
                self.assertFalse(self.astray(*settings))

    def test_what_leads_elsewhere(self):
        other = self.slashes(self.tmp) + "/other.git"
        self.git("remote", "add", "fork", other)
        for settings in ([("remote.origin.url", other)],
                         [("remote.origin.pushurl", self.slashes(self.hub)),
                          ("remote.origin.pushurl", other)],
                         [("branch.main.pushRemote", "no_push")],
                         [("remote.pushDefault", "fork")],
                         [("remote.origin.push", "main:review/ana")],
                         [("remote.origin.push", "HEAD:refs/for/main")],
                         [("remote.origin.push", "refs/heads/*:refs/heads/ana/*")],
                         [("remote.origin.push", "draft")]):
            with self.subTest(settings=settings):
                self.assertTrue(self.astray(*settings))


class ObviousTest(SaverTestCase):

    def obvious(self):
        return savebranch.home(self.clone).get("branch")

    def test_the_only_branch_that_follows_a_server(self):
        self.git("branch", "draft")
        self.assertEqual(savebranch.home(self.clone), dict(
            branch=MAIN, remote="origin", goal=MAIN, place=self.slashes(self.hub)))
        self.git("switch", "-q", "draft")
        self.assertEqual(self.obvious(), MAIN, "whichever is open")
        self.assertFalse(os.path.exists(self.clone.branch_note), "looking writes nothing")

    def test_without_a_server_the_only_branch(self):
        self.git("remote", "remove", "origin")
        self.assertEqual((self.obvious(), savebranch.home(self.clone)["remote"]), (MAIN, ""))
        self.git("branch", "draft")
        self.assertIsNone(self.obvious())

    def test_several_follow_one_server(self):
        self.git("switch", "-q", "-c", "topic", "origin/main")
        self.assertIsNone(self.obvious(), "git here does not know the main branch")
        self.git("remote", "set-head", "origin", "main")
        self.assertEqual(self.obvious(), MAIN, "of two, the one with its name")
        self.git("branch", "-q", "-m", "main", "mine")
        self.assertIsNone(self.obvious())

    def test_a_branch_of_a_colleague_is_not_the_memorys_own(self):
        self.git("push", "-q", "origin", "main:pr")
        self.git("switch", "-q", "-c", "pr", "--track", "origin/main")
        self.git("fetch", "-q")
        self.git("branch", "-q", "-u", "origin/pr")
        self.git("branch", "-q", "-D", "main")
        self.git("remote", "set-head", "origin", "main")
        self.assertIsNone(self.obvious())
        with self.assertRaises(gitenv.NotYet) as caught:
            savebranch.noted(self.clone)
        self.assertIn("git branch --track main origin/main  then  git switch main",
                      say.saved(caught.exception.situation, **caught.exception.parts))

    def test_a_branch_with_other_work_is_not_taken(self):
        self.put("src/app.py", "x\n")
        self.by_hand()
        self.assertIsNone(self.obvious())


class NoteTest(SaverTestCase):

    def noted(self):
        return savebranch.noted(self.clone)

    def test_the_first_save_notes_the_obvious_branch(self):
        note = self.noted()
        self.assertEqual((note["branch"], note["state"]),
                         (MAIN, self.git("rev-parse", "HEAD")))
        with open(self.clone.branch_note) as f:
            self.assertEqual(json.load(f), note)
        self.git("switch", "-q", "-c", "topic", "origin/main")
        self.assertEqual(self.noted(), note, "it stays, whatever is open")

    def test_the_address_is_noted_without_a_password(self):
        self.git("remote", "set-url", "origin", "https://ana:word@example.invalid/n.git")
        self.assertEqual(self.noted()["place"], "https://example.invalid/n.git")
        with open(self.clone.branch_note) as f:
            self.assertNotIn("word", f.read())

    def test_a_note_that_is_half_counts_as_none(self):
        self.noted()
        for text in ("", "{", "[]", '{"branch": "refs/heads/main"}'):
            self.write(self.clone.branch_note, text)
            self.assertEqual(savebranch.written(self.clone), {}, text)
        self.assertEqual(self.noted()["branch"], MAIN)

    def test_the_noted_branch_has_a_new_name(self):
        """Only a branch that goes to the same place is it, and its state stays."""
        state = self.noted()["state"]
        self.git("branch", "-q", "-m", "main", "trunk")
        self.git("branch", "draft")
        note = self.noted()
        self.assertEqual((note["branch"], note["goal"], note["state"]),
                         ("refs/heads/trunk", MAIN, state))
        self.git("branch", "-q", "--unset-upstream", "trunk")
        self.git("branch", "-q", "-m", "trunk", "other")
        with self.assertRaises(gitenv.NotYet) as caught:
            self.noted()
        self.assertIn("git branch --track trunk origin/main  then  git switch trunk",
                      say.saved(caught.exception.situation, **caught.exception.parts))
        self.git("remote", "remove", "origin")
        with self.assertRaises(gitenv.NotYet) as caught:
            self.noted()
        self.assertIn("branch trunk is no longer here. Say it once",
                      say.saved(caught.exception.situation, **caught.exception.parts))

    def test_another_branch_and_another_place(self):
        first = self.noted()
        self.git("push", "-q", "-u", "origin", "main:trunk")
        now = savebranch.now(self.clone, MAIN, savebranch.follows(self.clone)[MAIN])
        note = savebranch.begin(self.clone, now)
        self.assertEqual((note["goal"], note["state"], note["look"]), (
            "refs/heads/trunk", first["state"], "refs/remotes/origin/main"))
        self.git("branch", "side")
        note = savebranch.begin(self.clone, dict(first, branch="refs/heads/side"))
        self.assertEqual(note["had"], {MAIN: first["state"]})

    def test_a_clone_in_which_nothing_was_yet(self):
        new = self.folder("new")
        gitenv.git(new, "init", "-q", "-b", "main")
        os.makedirs(os.path.join(new, "teams", "ops"))
        clone = gitenv.Clone(new)
        self.assertTrue(savebranch.noted(clone)["empty"])
        self.assertNotIn("empty", savebranch.keep(clone, savebranch.written(clone),
                                                  state="abc"))


class PlaceTest(SaverTestCase):

    def test_the_ways_of_writing_one_place(self):
        spot = savebranch.spot
        one = {spot(a) for a in ("git@host:a/b.git", "ssh://git@host/a/b",
                                 "https://host/a/b/", "https://host/a/b.git")}
        self.assertEqual(one, {"host/a/b"})
        self.assertNotEqual(spot("https://host/a/c"), "host/a/b")
        self.assertNotEqual(spot("https://other/a/b"), "host/a/b")

    def test_a_folder_of_windows_with_both_strokes(self):
        spot = savebranch.spot
        with mock.patch.object(savebranch.os, "sep", "\\"):
            self.assertEqual(spot("C:\\a\\notes"), spot("C:/a/notes"))
            self.assertNotEqual(spot("C:\\a\\notes"), spot("D:/a/notes"))
        with mock.patch.object(savebranch.os, "sep", "/"):
            self.assertNotEqual(spot("/a\\b"), spot("/a/b"), "here it is a letter of a name")

    def test_a_remote_with_a_new_name_is_the_old_place(self):
        savebranch.noted(self.clone)
        self.git("remote", "rename", "origin", "server")
        self.assertEqual(savebranch.home(self.clone)["remote"], "server")
        self.git("remote", "add", "origin", "https://example.invalid/fork.git")
        self.git("config", "branch.main.remote", "origin")
        note = savebranch.home(self.clone)
        self.assertEqual(note["place"], self.slashes(self.hub),
                         "a fork does not take the place by its name")
        self.git("branch", "-q", "-m", "main", "trunk")
        self.assertEqual(savebranch.home(self.clone), {},
                         "nor if the noted branch is gone")


class LargerTest(SaverTestCase):

    def test_what_counts_as_other_work(self):
        self.assertIsNone(savebranch.beside(self.clone, "HEAD"))
        for name in ("README.md", ".github/x.yml", "LICENSE", "logs/x", "index.json"):
            self.put(name)
        self.by_hand()
        self.assertIsNone(savebranch.larger(self.clone))
        self.put("tools/x.py")
        self.by_hand()
        self.assertEqual(savebranch.larger(self.clone), "tools")

    def test_a_side_branch_with_other_work(self):
        """A page for the web on a branch of its own makes no larger repository."""
        for noted in (False, True):
            if noted:
                self.git("switch", "-q", "main")
                savebranch.noted(self.clone)
            self.git("switch", "-q", "-C", "pages")
            self.put("site/index.html", "<p>\n")
            self.by_hand("site")
            self.assertIsNone(savebranch.larger(self.clone), noted)
            self.assertEqual(savebranch.home(self.clone)["branch"], MAIN)

    def test_in_a_subfolder(self):
        big = self.folder("big")
        gitenv.git(big, "init", "-q", "-b", "main")
        os.makedirs(os.path.join(big, "docs", "memory", "teams", "ops"))
        self.write(os.path.join(big, "docs", "memory", "teams", "ops", "a.md"), "x\n")
        gitenv.git(big, "add", "-A")
        gitenv.git(big, "commit", "-q", "-m", "x")
        clone = gitenv.Clone(os.path.join(big, "docs", "memory"))
        self.assertIsNone(savebranch.larger(clone))
        self.write(os.path.join(big, "docs", "plan.txt"), "x\n")
        gitenv.git(big, "add", "-A")
        gitenv.git(big, "commit", "-q", "-m", "x")
        self.assertEqual(savebranch.larger(clone), "docs/plan.txt")
        self.assertEqual(savebranch.where(clone), self.slashes(big) + "/docs/memory")


class OnePersonTest(SaverTestCase):
    """The memory of one person at the top of a repository. If other work was there first,
    memfor sends nothing until he has said so; else he keeps there what he wants."""

    def made(self, *commits):
        """A repository with these commits, each a list of files -> its clone."""
        folder = self.folder("one%d" % len(os.listdir(self.tmp)))
        gitenv.git(folder, "init", "-q", "-b", "main")
        for files in commits:
            self.add(folder, *files)
        return gitenv.Clone(folder)

    def add(self, folder, *files):
        for name in files:
            path = os.path.join(folder, *name.split("/"))
            os.makedirs(os.path.dirname(path), exist_ok=True)
            self.write(path, "x\n")
        gitenv.git(folder, "add", "-A")
        gitenv.git(folder, "commit", "-q", "-m", "x")

    def test_older_work(self):
        code, notes = ["README.md", "src/app.py"], ["MAIN.md", "learnings/a.md"]
        for name, commits, more in (
                ("a code project", [code, notes], "src"),
                ("only its learnings are in git", [code, ["learnings/a.md"]], "src"),
                ("no note is in git yet", [code], "src"),
                ("he keeps more there later", [notes, ["src/app.py", "Projects/x.txt"]], None),
                ("all in one commit", [code + notes], None),
                ("a new repository of GitHub",
                 [["README.md", "LICENSE", ".gitignore"], notes, ["src/a.py"]], None),
                ("an older engine began it",
                 [["index.json", "templates/a.md"], notes, ["src/a.py"]], None),
                ("a folder of memfor's own name was there", [["work/a.txt"], notes], None),
                ("the older work is gone", [code, notes], None)):
            with self.subTest(name):
                clone = self.made(*commits)
                if "gone" in name:
                    gitenv.git(clone.top, "rm", "-rq", "src")
                    gitenv.git(clone.top, "commit", "-q", "-m", "x")
                self.assertEqual(savebranch.larger(clone), more)
                savebranch.narrow(clone)
                self.assertEqual(clone.mem == ["."], more is None, clone.mem)

    def test_which_folders_are_the_memory(self):
        """One that the project had before belongs to the project."""
        clone = self.made(["src/app.py", "templates/page.html"], ["MAIN.md"])
        savebranch.narrow(clone)
        self.assertNotIn("templates", clone.mem)
        self.assertLessEqual({"MAIN.md", "learnings", "work"}, set(clone.mem))

    def test_a_person_has_said_it(self):
        clone = self.made(["src/app.py"], ["MAIN.md"])
        self.assertIsNone(savebranch.beside(clone, "HEAD", word=True))
        savebranch.begin(clone, savebranch.now(clone, MAIN, []))
        self.assertIsNone(savebranch.larger(clone))
        savebranch.narrow(clone)
        self.assertEqual(clone.mem, ["."])

    def test_a_shallow_clone_does_not_show_what_was_first(self):
        whole = self.made(["src/app.py"], ["MAIN.md"])
        there = os.path.join(self.tmp, "shallow")
        gitenv.git(self.tmp, "clone", "-q", "--depth", "1",
                   "file://" + self.slashes(whole.top), there)
        self.assertEqual(savebranch.larger(gitenv.Clone(there)), "src")

    def test_the_sentence(self):
        clone = self.made(["src/app.py"], ["MAIN.md"])
        why = savebranch.not_sent(clone, "src")
        said = say.saved(why.situation, **why.parts)
        self.assertIn("this folder held src before the memory was made in it", said)
        self.assertIn("kb-git branch main", said)
        why = savebranch.not_sent(self.clone, "src")
        self.assertIn("this repository also holds src", say.saved(why.situation, **why.parts))


if __name__ == "__main__":
    unittest.main()
