"""Owning unit file for `agentware_lib.ops.saveagain` (R-MOD-06).

Unsent commits are made once more: without the files that may not go out, or as one.
The folder is never touched by it.
"""

import os
import unittest

from tests.unit.ops._gitenv_support import gitenv
from tests.unit.ops._key_forms import FORMS
from tests.unit.ops._saver_support import At
from tests.unit.ops._send_support import OPS_LIST, SendTestCase, lines

import agentware_lib.ops.saveagain as saveagain  # noqa: E402

ONE, TWO = "teams/ops/work/one.md", "teams/ops/work/two.md"
TOKEN = FORMS["a GitHub token"][0]
KEY = "the key: %s\n" % TOKEN


class AgainTestCase(SendTestCase):

    def setUp(self):
        super().setUp()
        self.save("ops")
        self.base = self.git("rev-parse", "HEAD")

    def wait(self, *names):
        """Each file in a commit of memfor's own that is not sent."""
        for name in names:
            self.put(name, name + "\n")
            self.save("ops", name)

    def head(self):
        return self.git("rev-parse", "HEAD")


class NamedTest(AgainTestCase):

    def named(self, reason):
        return saveagain.named(self.clone, self.base, self.head(), reason)

    def test_the_whole_answer_is_searched(self):
        self.wait(ONE, TWO)
        far = "GH013: a heading\nhttps://example.invalid/%s\n" % ("x" * 4000)
        self.assertEqual(self.named(far + "path: teams/ops/work/one.md:3"), {ONE: []})
        self.assertEqual(self.named("it is work/one.md, that one"), {ONE: []})

    def test_a_name_as_git_prints_it(self):
        """A hook lists the files with git, and git puts such a name in quotes."""
        name = 'teams/ops/work/Pr\u00fcfung.md'
        self.wait(name, TWO)
        shown = self.git("-c", "core.quotePath=true", "ls-files", "--", "teams/ops/work/Pr*")
        self.assertIn("\\303\\274", shown)
        self.assertEqual(self.named("private word in: " + shown), {name: []})
        self.assertEqual(self.named("private word in: " + name), {name: []})

    def test_only_whole_names(self):
        self.wait(ONE)
        for said in ("someone.md", "one.md5", "old/one.md", "nothing", "one-md"):
            self.assertEqual(self.named(said), {}, said)

    def test_a_file_that_is_deleted_holds_nothing(self):
        os.unlink(self.path(OPS_LIST))
        self.save("ops", OPS_LIST)
        self.assertEqual(self.named(OPS_LIST), {})

    def test_the_old_name_of_a_renamed_note(self):
        self.move(OPS_LIST, ONE)
        self.save("ops", OPS_LIST, ONE)
        self.assertEqual(self.named(ONE), {ONE: [OPS_LIST]})


class WithoutTest(AgainTestCase):

    def without(self, *files, base=None):
        return saveagain.without(self.clone, self.noted(), base or self.base,
                                 self.head(), files, 5)

    def test_a_person_has_something_open(self):
        """The branch stays where it is, or his rebase could never end."""
        self.wait(ONE)
        was = self.head()
        self.write(self.clone.own + "/MERGE_HEAD", was + "\n")
        self.assertFalse(self.without(ONE))
        self.assertEqual(self.head(), was)
        os.unlink(self.clone.own + "/MERGE_HEAD")
        self.assertTrue(self.without(ONE))

    def test_one_commit_without_these_files(self):
        self.wait(ONE, TWO)
        self.put(ONE, "open text\n")
        self.assertTrue(self.without(ONE))
        self.assertEqual((self.git("rev-parse", "HEAD^"), self.text(ONE),
                          self.text(TWO)), (self.base, None, b"teams/ops/work/two.md\n"))
        self.assertEqual(self.read(ONE), b"open text\n")
        self.assertIn("?? " + ONE, self.git("status", "--porcelain", "-uall"))

    def test_nothing_is_left(self):
        self.wait(ONE)
        self.assertTrue(self.without(ONE))
        self.assertEqual(self.head(), self.base)

    def test_a_changed_file_goes_back_to_what_both_have(self):
        self.put(OPS_LIST, lines("mine"))
        self.save("ops", OPS_LIST)
        self.wait(TWO)
        self.assertTrue(self.without(OPS_LIST))
        self.assertEqual((self.text(OPS_LIST), self.read(OPS_LIST)),
                         (lines(), lines("mine")))

    def test_somebody_commits_at_this_moment(self):
        self.wait(ONE)

        def commit():
            self.git("commit", "-q", "--allow-empty", "-m", "his own")

        with At(before=lambda words: "update-ref" in words, do=commit):
            self.assertFalse(self.without(ONE))
        self.assertEqual(self.git("log", "-1", "--format=%s"), "his own")
        self.assertTrue(self.text(ONE))


class AsOneTest(AgainTestCase):

    def as_one(self):
        return saveagain.as_one(self.clone, self.noted(), self.head(), 5)

    def stops(self, situation, **parts):
        before = self.head()
        with self.assertRaises(gitenv.NotYet) as caught:
            self.as_one()
        self.assertEqual((caught.exception.situation, self.head()), (situation, before))
        self.assertEqual({k: caught.exception.parts[k] for k in parts}, parts)

    def test_all_that_waits_becomes_one_commit_also_a_persons(self):
        self.wait(ONE)
        self.note("ops", "two.md", "geheim\n")
        self.by_hand("my own")
        self.wait(TWO)
        os.rename(self.hub, self.hub + "-off")  # it needs no server
        self.assertTrue(self.as_one())
        self.assertEqual(self.git("rev-parse", "HEAD^"), self.base)
        self.assertEqual((self.text(ONE), self.text(TWO)),
                         (b"teams/ops/work/one.md\n", b"teams/ops/work/two.md\n"))

    def test_a_text_that_is_newer_than_what_would_go_out(self):
        self.wait(ONE)
        self.put(ONE, "newer\n")
        self.stops("as-one stops", file=ONE)

    def test_a_file_at_the_top_counts_too(self):
        """Review of pull request 1: what he had just taken out went to the server."""
        self.put("README.md", "secret\n")
        self.by_hand("my own")
        self.put("README.md", "taken out\n")
        self.stops("as-one stops", file="README.md")

    def test_a_key_in_the_last_text(self):
        self.wait(ONE)
        self.put(TWO, "a line\n" + KEY)
        self.by_hand()
        self.stops("a key waits", file=TWO, line=2)

    def test_a_key_that_was_taken_out_again(self):
        self.put(TWO, KEY)
        self.by_hand()
        self.wait(TWO)
        self.assertTrue(self.as_one())
        self.assertEqual(self.git("log", "-S" + TOKEN, "--format=%s"), "")

    def test_nothing_of_the_server_is_known_here(self):
        """Then it is asked, or the beginning that both have would be cut off."""
        self.wait(ONE)
        for ref in ("refs/remotes/origin/main", "refs/memfor/server"):
            self.git("update-ref", "-d", ref)
        note = {k: v for k, v in self.noted().items() if k != "state"}
        self.assertTrue(saveagain.as_one(self.clone, note, self.head(), 5))
        self.assertEqual(self.git("rev-parse", "HEAD^"), self.base)

    def test_a_server_with_another_beginning(self):
        self.wait(ONE)
        self.anew("teams/ui/work/list.md")
        for ref in ("refs/remotes/origin/main", "refs/memfor/server"):
            self.git("update-ref", "-d", ref)
        note = {k: v for k, v in self.noted().items() if k != "state"}
        with self.assertRaises(gitenv.NotYet) as caught:
            saveagain.as_one(self.clone, note, self.head(), 5)
        self.assertEqual(caught.exception.situation, "made anew")

    def test_the_newest_state_counts_or_a_take_back_stays_hidden(self):
        """A plain `git fetch` or a cleaned log must not make it forget the newest."""
        self.he({TWO: "geheim\n"})
        self.assertSent(self.saves("ops"))
        newest = self.head()
        self.wait(ONE)
        self.git("reflog", "expire", "--expire=now", "--all")
        gitenv.git(self.his, "reset", "-q", "--hard", "HEAD~1")
        gitenv.git(self.his, "push", "-q", "-f")
        self.git("fetch", "-q")
        self.assertTrue(self.as_one())
        self.assertEqual(self.git("rev-parse", "HEAD^"), newest)

    def test_the_newest_state_may_stand_only_in_the_logs_of_git(self):
        self.he({TWO: "geheim\n"})
        self.git("pull", "-q", "--ff-only")
        newest = self.head()
        self.server("update-ref", "refs/heads/main", "main~1")
        self.git("fetch", "-q")
        self.wait(ONE)
        self.assertTrue(self.as_one())
        self.assertEqual(self.git("rev-parse", "HEAD^"), newest)


if __name__ == "__main__":
    unittest.main()
