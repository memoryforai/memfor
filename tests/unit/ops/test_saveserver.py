"""Owning unit file for `agentware_lib.ops.saveserver` (R-MOD-06).

A real server beside the clone. What a network or a time limit would answer is put
in the place of git's answer.
"""

import os
import subprocess
import unittest
from unittest import mock

from tests.unit.ops._gitenv_support import gitenv
from tests.unit.ops._saver_support import At
from tests.unit.ops._send_support import OPS_LIST, SendTestCase, lines

import agentware_lib.ops.saveserver as saveserver  # noqa: E402


def answers(code, out=b"", err=b""):
    """Whatever git is asked, it answers this."""
    return mock.patch.object(gitenv, "git", lambda *_a, **_k: subprocess.CompletedProcess(
        (), code, out, err))


class FetchTest(SendTestCase):

    def test_the_state_of_the_one_branch(self):
        self.save("ops")
        now = self.he({OPS_LIST: lines("his")})
        self.assertEqual(saveserver.fetch(self.clone, self.noted()), now)
        self.assertNotEqual(self.git("rev-parse", "origin/main"), now)

    def test_what_a_person_has_fetched_stays_his(self):
        """The attack of task 16, round 85: he then types `git merge FETCH_HEAD`."""
        self.save("ops")
        self.write(self.clone.own + "/FETCH_HEAD", "his\n")
        saveserver.fetch(self.clone, self.noted())
        saveserver.branches(self.clone, self.noted())
        with open(self.clone.own + "/FETCH_HEAD") as f:
            self.assertEqual(f.read(), "his\n")

    def test_a_git_that_does_not_know_that_word(self):
        """Before 2.29 it ends with the list of its options."""
        self.save("ops")
        now, asked, real = self.he({OPS_LIST: lines("his")}), [], gitenv.git

        def old(folder, *words, **how):
            asked.append(words)
            if "--no-write-fetch-head" in words:
                return subprocess.CompletedProcess(
                    words, 129, b"", b"error: unknown option `no-write-fetch-head'\n")
            return real(folder, *words, **how)

        with mock.patch.object(gitenv, "git", old):
            self.assertEqual(saveserver.fetch(self.clone, self.noted()), now)
        self.assertEqual(sum("fetch" in words for words in asked), 2)

    def test_a_branch_that_is_not_there(self):
        self.save("ops")
        note = dict(self.noted(), goal="refs/heads/other")
        self.assertIsNone(saveserver.fetch(self.clone, note))

    def test_a_server_that_cannot_be_read(self):
        self.save("ops")
        note = self.noted()
        os.rename(self.hub, self.hub + "-off")
        for ask in (saveserver.fetch, saveserver.branches):
            with self.assertRaises(gitenv.NotYet) as caught:
                ask(self.clone, note)
            self.assertEqual(caught.exception.situation, "waiting")
            self.assertIn("the server could not be read: ", str(caught.exception))

    def test_the_time_is_over(self):
        self.save("ops")
        note = self.noted()
        with answers(124, err=b"no answer within 7 seconds"):
            for ask, limit, seconds in ((saveserver.fetch, 7, 7),
                                        (saveserver.branches, 7, 7),
                                        (saveserver.branches, None, 15)):
                with self.assertRaises(gitenv.NotYet) as caught:
                    ask(self.clone, note, limit)
                self.assertEqual((caught.exception.situation, caught.exception.parts),
                                 ("too slow", {"n": seconds}))


class BranchesTest(SendTestCase):

    def test_all_of_them_and_the_main_one(self):
        self.save("ops")
        state = self.server("rev-parse", "main")
        gitenv.git(self.his, "push", "-q", "origin", "main:a", "main:b")
        before = self.git("for-each-ref")
        self.assertEqual(saveserver.branches(self.clone, self.noted()),
                         ({"a": state, "b": state, "main": state}, "main"))
        self.assertEqual(self.git("for-each-ref"), before)

    def test_an_empty_server(self):
        self.save("ops")
        self.server("update-ref", "-d", "refs/heads/main")
        self.assertEqual(saveserver.branches(self.clone, self.noted())[0], {})


class PushTest(SendTestCase):

    def setUp(self):
        super().setUp()
        self.save("ops", self.note("ops", "n.md"))
        self.up = self.server("rev-parse", "main")

    def push(self, new="HEAD", up=None, **how):
        return saveserver.push(self.clone, dict(self.noted(), **how),
                               self.git("rev-parse", new), up or self.up)

    def test_exactly_this_commit(self):
        self.git("tag", "-a", "v1", "-m", "mine")
        self.git("branch", "private")
        self.git("config", "push.followTags", "true")
        self.git("config", "remote.origin.mirror", "true")
        self.assertEqual(self.push(), (saveserver.SENT, ""))
        self.assertEqual(self.server("for-each-ref", "--format=%(refname) %(objectname)"),
                         "refs/heads/main " + self.git("rev-parse", "HEAD"))

    def test_the_server_has_moved_since_we_looked(self):
        his = self.he({OPS_LIST: lines("his")})
        self.assertEqual(self.push()[0], saveserver.FASTER)
        self.assertEqual(self.server("rev-parse", "main"), his)

    def test_nothing_goes_out_that_does_not_contain_the_servers_state(self):
        his = self.he({OPS_LIST: lines("his")})
        gitenv.git(self.repo, "fetch", "-q", "origin")
        with self.assertRaises(gitenv.GitError):
            self.push(up=his)
        self.assertEqual(self.server("rev-parse", "main"), his)

    def test_a_branch_that_somebody_has_just_made(self):
        """`None` means: there is none. Nothing is written over then."""
        self.assertEqual(saveserver.push(
            self.clone, self.noted(), self.git("rev-parse", "HEAD"), None)[0],
            saveserver.FASTER)
        self.assertEqual(self.server("rev-parse", "main"), self.up)

    def between(self, text):
        """What happens on the server after it has begun to take a push."""
        self.hook(os.path.join(self.hub, "hooks"), "update", text)

    def test_another_push_comes_in_while_the_server_takes_ours(self):
        his = self.he({OPS_LIST: lines("his")})
        self.server("update-ref", "refs/heads/main", self.up)
        self.between("git update-ref refs/heads/main %s\n" % his)
        self.assertEqual(self.push()[0], saveserver.FASTER)
        self.assertEqual(self.server("rev-parse", "main"), his)

    def test_the_branch_is_made_while_the_server_takes_ours(self):
        self.between("git update-ref refs/heads/new %s\n" % self.up)
        self.assertEqual(saveserver.push(
            self.clone, dict(self.noted(), goal="refs/heads/new"),
            self.git("rev-parse", "HEAD"), None)[0], saveserver.FASTER)
        self.assertEqual(self.server("rev-parse", "new"), self.up)

    def test_a_lock_file_left_on_the_server_is_not_somebody_faster(self):
        self.between(": > refs/heads/main.lock\n")
        how, reason = self.push()
        self.assertEqual(how, saveserver.REFUSED)
        self.assertIn("main.lock", reason)
        self.assertEqual(self.server("rev-parse", "main"), self.up)

    def test_a_hook_that_declines_is_a_refusal_whatever_it_prints(self):
        said = "cannot lock ref 'refs/heads/main': is at 1a but expected 2b"
        self.between('echo "%s" >&2; exit 1\n' % said)
        how, reason = self.push()
        self.assertEqual(how, saveserver.REFUSED)
        self.assertIn(said, reason)

    def test_the_server_refuses_and_its_whole_answer_comes(self):
        self.hook(os.path.join(self.hub, "hooks"), "pre-receive",
                  "echo 'first line' >&2; echo 'teams/ops/work/n.md' >&2; exit 1\n")
        self.assertEqual(self.push(), (saveserver.REFUSED, "first line teams/ops/work/n.md"))

    def test_the_hook_of_this_clone_refuses(self):
        self.hook(os.path.join(self.repo, ".git", "hooks"), "pre-push",
                  "echo 'not before noon' >&2; exit 1\n")
        self.assertEqual(self.push(), (saveserver.HOOK, "not before noon"))
        self.assertEqual(self.server("rev-parse", "main"), self.up)

    def test_no_answer(self):
        with At(before=lambda words: "push" in words,
                do=lambda: os.rename(self.hub, self.hub + "-off")):
            how, reason = self.push()
        self.assertEqual(how, saveserver.NO_ANSWER)
        self.assertTrue(reason)


class AnswerTest(unittest.TestCase):

    def test_no_reason_at_all(self):
        done = subprocess.CompletedProcess((), 1, b"", b"error: failed to push some refs")
        self.assertEqual(saveserver._answer(done, None),
                         (saveserver.HOOK, "it gives no reason"))

    def test_one_refusal_of_several_addresses_is_enough(self):
        rows = [b"=\ta:refs/heads/main\t[up to date]", b"!\ta:refs/heads/main\t[rejected] (x)"]
        for said in (rows, rows[::-1]):
            done = subprocess.CompletedProcess((), 1, b"To x\n" + b"\nTo y\n".join(said), b"")
            self.assertEqual(saveserver._answer(done, None)[0], saveserver.FASTER)

    def test_the_time_is_over(self):
        done = subprocess.CompletedProcess((), 124, b"", b"")
        self.assertEqual(saveserver._answer(done, 0.4),
                         (saveserver.NO_ANSWER, "no answer within 1 seconds"))

    def refused(self, row, server=""):
        """What memfor makes of this row and these words of the server."""
        return saveserver._answer(subprocess.CompletedProcess(
            (), 1, b"To x\n!\ta:refs/heads/main\t[remote rejected] (%s)\nDone\n"
            % row.encode(), server.encode()), None)[0]

    def test_each_git_words_a_push_in_between_in_another_way(self):
        moved = "cannot lock ref 'refs/heads/main': is at 12ab but expected 34cd"
        made = "cannot lock ref 'refs/heads/main': reference already exists"
        for row, server in (
                ("failed to update ref", moved), ("incorrect old value provided", moved),
                ("failed to update ref", made), ("reference already exists", made)):
            with self.subTest(row=row, server=server):
                self.assertEqual(self.refused(row, "remote: error: %s        \n" % server),
                                 saveserver.FASTER)
        self.assertEqual(self.refused(moved), saveserver.FASTER)  # a server that says it there

    def test_a_lock_file_has_the_same_row_in_some(self):
        left = ("remote: error: cannot lock ref 'refs/heads/main': Unable to create "
                "'/srv/n.git/refs/heads/main.lock': File exists.\n")
        for row in ("failed to update ref", "reference already exists"):
            with self.subTest(row=row):
                self.assertEqual(self.refused(row, left), saveserver.REFUSED)

    def test_what_a_person_reads_is_short_and_without_a_password(self):
        said = saveserver.shown("no https://ana:geheim@example.invalid/n.git " + "x" * 400)
        self.assertNotIn("geheim", said)
        self.assertLess(len(said), 310)
        self.assertEqual(saveserver.shown("no"), "no")


if __name__ == "__main__":
    unittest.main()
