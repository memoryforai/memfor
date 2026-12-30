"""Owning unit file for `agentware_lib.ops.hookadds` (R-MOD-06).

A hook of the person's that types `git add -A` gives no word in his name.
"""

import os
import subprocess
import unittest
from unittest import mock

from tests.unit.ops._saver_support import At, SaverTestCase
from tests.unit.ops._send_support import OPS_LIST, SendTestCase

import agentware_lib.ops.gitenv as gitenv  # noqa: E402
import agentware_lib.ops.hookadds as hookadds  # noqa: E402

PAY, OTHER = "teams/ui/private/pay.md", "teams/ops/private/pay.md"


class PutBackTest(SaverTestCase):

    def test_only_what_is_new_goes(self):
        for name in ("a.md", "b.md", "gone.md"):
            self.put(name, "1\n")
        self.by_hand()
        self.put("a.md", "2\n")
        self.put("mine.md", "1\n")
        self.git("add", "a.md", "mine.md")
        self.git("rm", "-q", "--cached", "gone.md")
        before = hookadds.staged(self.clone)
        self.assertEqual({f: bool(entry) for f, entry in before.items()},
                         {"a.md": True, "mine.md": True, "gone.md": False})
        for name in ("a.md", "b.md", "mine.md", "new.md"):
            self.put(name, "3\n")
        self.git("add", "-A")
        hookadds.put_back(self.clone, before)
        self.assertEqual(hookadds.staged(self.clone), before)
        self.assertEqual(self.read("b.md"), b"3\n")

    def test_a_repository_without_a_commit(self):
        self.git("switch", "-q", "--orphan", "empty")
        self.put("a.md")
        before = hookadds.staged(self.clone)
        self.git("add", "a.md")
        self.assertIn("a.md", hookadds.staged(self.clone))
        hookadds.put_back(self.clone, before)
        self.assertEqual(hookadds.staged(self.clone), before)

    def test_a_repository_with_long_ids(self):
        """`git init --object-format=sha256`: the id that stands for "gone" is longer too."""
        long = self.folder("long")
        gitenv.git(long, "init", "-q", "--object-format=sha256")
        clone = gitenv.Clone(long)
        with open(clone.on_disk("a.md"), "wb") as f:
            f.write(b"x\n")
        gitenv.git(long, "add", "a.md")
        gitenv.git(long, "commit", "-qm", "t")
        gitenv.git(long, "rm", "-q", "--cached", "a.md")
        before = hookadds.staged(clone)
        self.assertEqual(before, {"a.md": None})
        gitenv.git(long, "add", "-A")
        hookadds.put_back(clone, before)
        self.assertEqual(hookadds.staged(clone), before)


class AfterTheCommitTest(SaverTestCase):

    def test_the_file_of_another_team_waits_as_before(self):
        """The hook runs after the commit, so nothing of it is in there."""
        self.put(PAY, "1000\n")
        self.put("src/main.c", "x\n")
        self.git("add", "src/main.c")
        self.hook(self.clone.common + "/hooks", "post-commit", "git add -A\n")
        self.save("ops", self.note("ops", "n.md"))
        self.assertEqual(self.git("diff", "--cached", "--name-only"), "src/main.c")
        self.assertIn("left out: " + PAY, self.told(self.save("ui", self.note("ui", "n.md"))))
        self.assertNotIn(PAY, self.files())
        self.git("add", PAY)
        self.save("ops", self.note("ops", "more.md"))
        self.assertSaved(self.save("ui"), PAY)


class OrdinaryStateTest(SaverTestCase):
    """The attack of task 16, round 96: the person's index was a copy that is thrown away,
    and a `git pull &` or a commit in there has written into it.
    """
    LOOK = ("{ git diff --cached --name-only; ls .git/index.lock; } > .git/seen 2>/dev/null\n"
            "echo \"$GIT_INDEX_FILE\" >> .git/seen\n")

    def after(self, text, folder=None):
        self.hook(folder or self.clone.common + "/hooks", "post-commit", text)

    def seen(self):
        with open(self.clone.own + "/seen", encoding="utf-8") as f:
            return f.read().split()

    def test_it_sees_no_lock_and_nothing_staged(self):
        self.after(self.LOOK)
        note = self.note("ops", "n.md")
        self.assertSaved(self.save("ops", note), note)
        self.assertEqual(self.seen(), [".git/index"])
        os.unlink(self.clone.own + "/seen")
        self.assertSaved(self.save("ops"))
        self.assertFalse(os.path.exists(self.clone.own + "/seen"))  # there was no commit

    def test_what_it_commits_stays(self):
        self.after("test -e .git/once && exit\n: > .git/once\necho x > by-hook.md\n"
                   "git add by-hook.md\ngit commit -q -m hook\n")
        note = self.note("ops", "n.md")
        self.assertSaved(self.save("ops", note), note)
        self.assertEqual(self.git("log", "-1", "--format=%s"), "hook")
        self.assertIn("by-hook.md", self.files())
        self.assertEqual(self.git("diff", "--cached", "--name-only"), "")

    def test_a_commit_of_it_in_another_repository(self):
        """The hooks of that one are its own, and memfor's index is not used there."""
        other = self.folder("an other")
        gitenv.git(other, "init", "-q")
        self.hook(other + "/.git/hooks", "pre-commit", "echo its own > .git/ran\n")
        self.after("d=$PWD\nunset GIT_INDEX_FILE GIT_DIR\ncd '%s' || exit\n"
                   "cp \"$d/teams/ops/work/n.md\" .\ngit add -A\ngit commit -q -m mirror\n"
                   % self.slashes(other))
        note = self.note("ops", "n.md")
        self.assertSaved(self.save("ops", note), note)
        self.assertEqual(gitenv.line(other, "ls-tree", "--name-only", "HEAD"), "n.md")
        self.assertTrue(os.path.exists(other + "/.git/ran"))
        self.assertIn(note, self.files())

    def test_a_hook_before_the_commit_that_commits_in_another_repository(self):
        """The review before the merge: with memfor's `core.hooksPath` the hook of the memory
        ran there too, and called itself without an end. DEPTH ends that here.
        """
        other = self.folder("an other")
        gitenv.git(other, "init", "-q")
        self.hook(other + "/.git/hooks", "pre-commit", "echo its own >> .git/ran\n")
        text = ("[ -n \"$DEPTH\" ] && { : > '%s/again'; exit 0; }\nexport DEPTH=1\n"
                "unset GIT_INDEX_FILE GIT_DIR\ncd '%s' || exit 1\necho x >> n.md\n"
                "git add -A\ngit commit -q -m \"seen:$(git config core.hooksPath)\"\nexit 0\n"
                % (self.slashes(self.clone.own), self.slashes(other)))
        n = 0
        for after in ("", "exit 0\n"):
            if after:
                self.after(after)
            for name in ("pre-commit", "prepare-commit-msg", "commit-msg"):
                n += 1
                with self.subTest(name, after=bool(after)):
                    self.hook(self.clone.common + "/hooks", name, text)
                    note = self.note("ops", "n%d.md" % n)
                    self.assertSaved(self.save("ops", note), note)
                    os.unlink(self.clone.common + "/hooks/" + name)
                    self.assertFalse(os.path.exists(self.clone.own + "/again"))
                    with open(other + "/.git/ran", encoding="utf-8") as f:
                        self.assertEqual(f.read(), "its own\n" * n)
        self.assertEqual(gitenv.line(other, "log", "-1", "--format=%s"), "seen:")

    def test_a_hook_gets_the_person_s_lists_and_nothing_else_of_memfor_s(self):
        lists = self.folder("it's mine")
        os.makedirs(lists + "/git")
        self.write(lists + "/git/ignore", "secret.md\n")
        look = ("{ git config --get-all core.symlinks; git config core.hooksPath; "
                "git config core.excludesFile; git check-ignore secret.md; "
                "echo \"$MEMFOR_HOOKS$MEMFOR_LISTS.\"; } > '%s/%s' 2>&1\nexit 0\n")
        for name in ("pre-commit", "post-commit"):
            self.hook(self.clone.common + "/hooks", name,
                      look % (self.slashes(self.clone.own), name))
        with mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": lists}):
            note = self.note("ops", "n.md")
            self.assertSaved(self.save("ops", note), note)
        # As the person's git says it: Git for Windows has one for the whole computer too.
        by_hand = subprocess.run(
            ["git", "config", "--get-all", "core.symlinks"], cwd=self.repo,
            stdout=subprocess.PIPE, encoding="utf-8").stdout.split()
        for name in ("pre-commit", "post-commit"):
            with open(self.clone.own + "/" + name, encoding="utf-8") as f:
                said = f.read().replace(os.sep, "/").split("\n")
            with self.subTest(name):
                self.assertEqual(said, [*by_hand, self.slashes(lists) + "/git/ignore",
                                        "secret.md", ".", ""])

    def test_a_hook_gets_the_name_that_git_lacks(self):
        """memfor puts one in for its commit, and a hook that asks for it refused each one."""
        self.write(os.path.join(self.home, ".gitconfig"), "")
        for name in ("prepare-commit-msg", "post-commit"):
            self.hook(self.clone.common + "/hooks", name,
                      "{ git config user.name; git config user.email; } > .git/%s\n"
                      "test -s .git/%s\n" % (name, name))
        with mock.patch.dict(os.environ, {"USER": "ana"}):
            note = self.note("ops", "n.md")
            self.assertSaved(self.save("ops", note), note)
        for name in ("prepare-commit-msg", "post-commit"):
            with self.subTest(name), open(self.clone.own + "/" + name, encoding="utf-8") as f:
                self.assertEqual(f.read(), "ana\nana@memfor.invalid\n")

    def test_the_other_hooks_run_as_before(self):
        """What a hook before the commit stages belongs to it. The folder has a space."""
        folder = self.folder("my hooks")
        self.git("config", "core.hooksPath", self.slashes(folder))
        self.after(self.LOOK, folder)
        self.hook(folder, "pre-commit", "git diff --cached --name-only > .git/before\n")
        self.hook(folder, "commit-msg", "echo by-hook >> \"$1\"\n")
        note = self.note("ops", "n.md")
        self.assertSaved(self.save("ops", note), note)
        with open(self.clone.own + "/before", encoding="utf-8") as f:
            self.assertEqual(f.read().split(), [note])
        self.assertIn("by-hook", self.git("log", "-1", "--format=%B"))
        self.assertEqual(self.seen(), [".git/index"])
        os.unlink(self.slashes(folder) + "/commit-msg")
        note = self.note("ops", "more.md")
        self.assertSaved(self.save("ops", note), note)
        self.assertNotIn("by-hook", self.git("log", "-1", "--format=%B"))

    def test_a_hook_that_a_setting_names(self):
        """git knows them from 2.54 on; an older one takes no notice, and so does memfor."""
        self.git("config", "hook.mine.event", "post-commit")
        self.git("config", "hook.mine.command", "echo set >> .git/set; " + self.LOOK.replace(
            "\n", ";").rstrip(";"))
        knows = gitenv.git(self.repo, "hook", "list", "post-commit", ok=False).returncode == 0
        note = self.note("ops", "n.md")
        self.assertSaved(self.save("ops", note), note)
        self.assertEqual(os.path.exists(self.clone.own + "/set"), knows)
        if knows:
            self.assertEqual(self.seen(), [".git/index"])
        self.after("echo file >> .git/file\n")
        note = self.note("ops", "more.md")
        self.assertSaved(self.save("ops", note), note)
        with open(self.clone.own + "/file", encoding="utf-8") as f:
            self.assertEqual(f.read(), "file\n")  # each runs once
        if knows:
            with open(self.clone.own + "/set", encoding="utf-8") as f:
                self.assertEqual(f.read(), "set\nset\n")

    def test_a_hook_that_fails_or_cannot_start(self):
        for text in ("exit 3\n", None):
            self.after(text or "")
            if text is None:
                self.write(self.clone.common + "/hooks/post-commit", "#!/no/such/shell\n", 0o755)
            note = self.note("ops", "n%s.md" % bool(text))
            self.assertSaved(self.save("ops", note), note)


class OwnWordTest(SaverTestCase):
    """What memfor has staged itself, and a kill or an error has left there."""
    HERS = "teams/ops/work/private.md"

    def left(self):
        self.put(self.HERS, "1000\n")
        with self.assertRaises(KeyError), hookadds.own(self.clone, [self.HERS]):
            self.git("add", self.HERS)
            raise KeyError

    def test_it_is_no_longer_staged(self):
        self.left()
        self.put(PAY, "2000\n")
        self.git("add", PAY)
        hookadds.settle(self.clone)
        self.assertEqual(self.git("diff", "--cached", "--name-only"), PAY)
        self.git("add", self.HERS)  # now it is a word
        hookadds.settle(self.clone)
        self.assertEqual(self.git("diff", "--cached", "--name-only").split(),
                         [self.HERS, PAY])

    def test_what_is_in_git_since_stays(self):
        self.left()
        self.git("commit", "-q", "-m", "mine")
        self.put(self.HERS, "1001\n")
        self.git("add", self.HERS)
        hookadds.settle(self.clone)
        self.assertEqual(self.git("diff", "--cached", "--name-only"), self.HERS)

    def test_two_after_one_another(self):
        self.left()
        first, self.HERS = self.HERS, "teams/ops/work/second.md"
        self.left()
        hookadds.settle(self.clone)
        self.assertEqual(self.git("diff", "--cached", "--name-only"), "")
        self.assertTrue(os.path.exists(self.path(first)))

    def test_a_note_that_has_lost_its_text(self):
        self.left()
        self.write(self.clone.own + "/memfor/own-staged", "")
        hookadds.settle(self.clone)
        self.assertFalse(os.path.exists(self.clone.own + "/memfor/own-staged"))

    def test_a_kill_right_before_the_commit(self):
        """The others make its name private meanwhile: then it stays here."""
        self.put(self.HERS, "1000\n")
        with At(before=lambda w: "commit" in w, do=self.stop), \
                self.assertRaises(KeyboardInterrupt):
            self.save("ops")
        self.git("add", self.HERS)  # so it lies there after a real kill, too
        self.put(".gitignore", "/teams/*/logs/\nprivate.md\n")
        self.save("ops")
        self.assertNotIn(self.HERS, self.files())
        self.assertEqual(self.git("diff", "--cached", "--name-only"), "")

    def stop(self):
        raise KeyboardInterrupt


class BeforeThePushTest(SendTestCase):

    def test_what_it_stages_still_waits(self):
        self.first_save()
        self.put(OTHER, "1000\n")
        self.put("teams/ops/work/open.md", "open\n")
        self.hook(self.clone.common + "/hooks", "pre-push", "git add -A\n")
        for name in ("one.md", "two.md"):
            self.saves("ops", self.note("ops", name))
            self.assertIn("left out: " + OTHER, self.told(self.saved))
        self.assertIsNone(self.there(OTHER))
        self.assertIsNotNone(self.there("teams/ops/work/open.md"))

    def test_what_a_person_has_added_before_it_stays_his_word(self):
        self.first_save()
        self.put(PAY, "1000\n")
        self.git("add", PAY)
        self.hook(self.clone.common + "/hooks", "pre-push", "git add -A\n")
        self.saves("ops", self.note("ops", "one.md"))
        self.assertEqual(self.git("diff", "--cached", "--name-only"), PAY)

    def test_without_a_hook_git_is_not_asked(self):
        self.first_save()
        with hookadds.around_push(self.clone, lambda: self.fail("no lock is needed")):
            self.git("rm", "-q", "--cached", OPS_LIST)
        self.assertEqual(self.git("diff", "--cached", "--name-only"), OPS_LIST)


if __name__ == "__main__":
    unittest.main()
