"""Owning unit file for `agentware_lib.ops.hookadds` (R-MOD-06).

A hook of the person's that types `git add -A` gives no word in his name.
"""

import unittest

from tests.unit.ops._saver_support import SaverTestCase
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
