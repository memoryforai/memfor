"""Owning unit file for `agentware_lib.ops.savesend` (R-MOD-06).

What comes out of one send beside a colleague's clone. How a server that was made
anew is met stands in `test_savelook`, whole days of two computers in
`tests/integration/test_two_clones.py`.
"""

import contextlib
import io
import json
import os
import time
import unittest
from unittest import mock

from tests.unit.ops._gitenv_support import gitenv
from tests.unit.ops._key_forms import FORMS
from tests.unit.ops._saver_support import At
from tests.unit.ops._send_support import OPS_LIST, SendTestCase, lines

import agentware_lib.ops.fetchedlook as fetchedlook  # noqa: E402
import agentware_lib.ops.saver as saver  # noqa: E402
import agentware_lib.ops.savemove as savemove  # noqa: E402
import agentware_lib.ops.savesend as savesend  # noqa: E402
import agentware_lib.ops.saveserver as saveserver  # noqa: E402

UI_LIST = "teams/ui/work/list.md"
ONE, TWO = "teams/ops/work/one.md", "teams/ops/work/two.md"
TOKEN = FORMS["a GitHub token"][0]
KEY = "the key: %s\n" % TOKEN
ANA = fetchedlook.Me("ana", "macbook", "")


def pushing(words):
    return "push" in words


class SendTest(SendTestCase):

    def test_mine_goes_and_the_news_come(self):
        self.he({UI_LIST: lines("his")})
        self.put(OPS_LIST, lines("mine"))
        self.assertSent(self.saves("ops", OPS_LIST), OPS_LIST, UI_LIST)
        self.assertEqual(self.sent.pushes, 1)
        self.assertEqual(self.sent.there, self.server("rev-parse", "main"))
        self.assertEqual(self.git("status", "--porcelain", "-uno"), "")

    def test_nothing_new_pushes_nothing(self):
        self.first_save()
        self.assertSent(self.saves("ops"))
        self.assertEqual(self.sent.pushes, 0)

    def test_nothing_stands_between_the_push_and_git_s_own_name_for_the_branch(self):
        """In that moment a `git reset --soft origin/main` takes back what came along."""
        self.he({UI_LIST: lines("his")})
        self.put(OPS_LIST, lines("mine"))
        calls, real = [], gitenv.git

        def git(folder, *words, **how):
            calls.append(words)
            return real(folder, *words, **how)

        with mock.patch.object(gitenv, "git", git):
            self.assertSent(self.saves("ops", OPS_LIST), OPS_LIST, UI_LIST)
        (at,) = [i for i, words in enumerate(calls) if pushing(words)]
        self.assertIn("update-ref", calls[at + 1])

    def test_both_texts_of_one_file(self):
        self.he({OPS_LIST: lines("one", "his")})
        self.put(OPS_LIST, lines("mine", "three"))
        self.assertSent(self.saves("ops", OPS_LIST), OPS_LIST)
        self.assertEqual(self.read(OPS_LIST), lines("mine", "his"))

    def test_the_line_ends_of_git_for_windows(self):
        """core.autocrlf is on here: the folder has other line ends than the server, and
        no line counts as changed because of them.
        """
        self.git("config", "core.autocrlf", "true")
        for name in (OPS_LIST, UI_LIST):
            os.unlink(self.path(name))
        self.git("checkout", "--", ".")
        self.assertIn(b"\r\n", self.read(OPS_LIST))
        self.he({UI_LIST: lines("his")})
        self.put(OPS_LIST, lines("mine").replace(b"\n", b"\r\n"))
        self.assertSent(self.saves("ops", OPS_LIST))
        self.he({OPS_LIST: lines("mine", "his")})
        self.put(OPS_LIST, lines("mine 2").replace(b"\n", b"\r\n"))
        self.assertSent(self.saves("ops", OPS_LIST))
        self.assertEqual(self.there(OPS_LIST), lines("mine 2", "his"))
        self.assertEqual(self.there(UI_LIST), lines("his"))
        for name in (OPS_LIST, UI_LIST):
            self.assertEqual(self.read(name),
                             self.there(name).replace(b"\n", b"\r\n"), name)
        self.assertEqual(self.kept("list.md"), [])

    def test_the_same_line_twice(self):
        self.he({OPS_LIST: lines("his")})
        self.put(OPS_LIST, lines("mine"))
        sent = self.saves("ops", OPS_LIST)
        self.assertEqual((sent.state, [s for s, _ in sent.notes]),
                         ("sent", ["lost a conflict"]))
        self.assertEqual(self.read(OPS_LIST), lines("his"))
        with open(os.path.join(sent.notes[0][1]["shelf"], OPS_LIST), "rb") as f:
            self.assertEqual(f.read(), lines("mine"))

    def test_a_typed_send_tells_the_same(self):
        self.he({OPS_LIST: lines("his")})
        self.save("ops", self.put(OPS_LIST, lines("mine")))
        self.assertEqual([s for s, _ in self.send(limit=None).notes], ["lost a conflict"])

    def test_somebody_is_quicker(self):
        with At(before=pushing, do=lambda: self.he({UI_LIST: lines("his")})):
            self.assertSent(self.saves("ops", self.put(ONE)), ONE, UI_LIST)
        self.assertEqual(self.sent.pushes, 2)

    def test_what_waits_goes_along(self):
        os.rename(self.hub, self.hub + "-off")
        sent = self.saves("ui", self.put(UI_LIST, lines("mine")))
        self.assertEqual((sent.state, sent.why[0]), ("here", "waiting"))
        self.assertIn("the server could not be read", self.words(sent))
        os.rename(self.hub + "-off", self.hub)
        self.assertSent(self.saves("ops", self.put(ONE)), ONE, UI_LIST)

    def test_no_server_and_no_repository(self):
        self.git("remote", "remove", "origin")
        self.assertEqual((self.saves("ops").state, self.words(self.sent)), ("alone", ""))
        plain = savesend.send(self.folder("plain"))
        self.assertEqual((plain.state, plain.why), ("alone", None))

    def test_the_engine_itself_is_refused(self):
        with mock.patch.object(saver, "is_engine", return_value=True):
            self.assertEqual(savesend.send(self.repo).state, "refused")

    def test_the_settings_of_the_clone_are_the_same(self):
        self.save("ops")
        before = self.git("config", "--list", "--show-origin")
        self.he({UI_LIST: lines("his")})
        self.assertSent(self.saves("ops", self.put(ONE)))
        self.assertEqual(self.git("config", "--list", "--show-origin"), before)


class PullTest(SendTestCase):

    def pull(self):
        return savesend.pull(self.repo, "ops")

    def test_only_the_news(self):
        now = self.he({OPS_LIST: lines("one", "his")})
        self.save("ops", self.put(ONE))
        sent = self.pull()
        self.assertEqual((sent.state, self.words(sent), sent.pushes), ("here", "", 0))
        self.assertEqual((self.read(OPS_LIST), self.server("rev-parse", "main")),
                         (lines("one", "his"), now))

    def test_an_open_file_stops_it_and_nothing_stays_on_the_shelf(self):
        self.save("ops")
        self.he({OPS_LIST: lines("his"), UI_LIST: lines("his")})
        self.put(OPS_LIST, lines("mine"))
        self.save("ops", OPS_LIST)
        self.put(UI_LIST, "open\n")
        sent = self.pull()
        self.assertEqual((sent.news[0], sent.notes), ("news, other team", []))
        self.assertEqual((self.read(OPS_LIST), self.read(UI_LIST)),
                         (lines("mine"), b"open\n"))
        self.assertEqual(self.kept("list.md"), [])

    def test_into_an_empty_clone(self):
        empty = os.path.join(self.tmp, "empty")
        gitenv.git(self.tmp, "init", "-q", "-b", "main", empty)
        gitenv.git(empty, "remote", "add", "origin", self.slashes(self.hub))
        gitenv.git(empty, "config", "branch.main.remote", "origin")
        gitenv.git(empty, "config", "branch.main.merge", "refs/heads/main")
        sent = savesend.pull(empty)
        self.assertEqual(self.words(sent), "")
        with open(os.path.join(empty, *OPS_LIST.split("/")), "rb") as f:
            self.assertEqual(f.read(), lines())


class RefusedTest(SendTestCase):

    def test_the_named_file_stays_in_the_folder(self):
        self.refuse("geheim")
        sent = self.saves("ops", self.put(ONE, "geheim\n"), self.put(TWO))
        self.assertEqual((sent.state, sent.out), ("sent", {ONE}))
        self.assertIn("one.md. The server refuses it: " + ONE, self.words(sent))
        self.assertEqual((self.there(ONE), self.there(TWO), self.read(ONE)),
                         (None, b"n\n", b"geheim\n"))
        sent = self.saves("ops")
        self.assertEqual((sent.state, sent.out), ("sent", {ONE}))

    def test_news_for_the_refused_file(self):
        """No save will ever take this text along, and the answer says so."""
        self.refuse("geheim")
        self.he({OPS_LIST: lines("one", "his")})
        sent = self.saves("ops", self.put(OPS_LIST, lines("geheim")))
        self.assertEqual((sent.state, sent.news[0]), ("sent", "news, for good"))
        self.assertIn("the server refuses it", self.words(sent))

    def test_the_old_name_stays_for_the_others(self):
        self.refuse("geheim")
        self.move(OPS_LIST, ONE)
        self.put(ONE, lines() + b"geheim\n")
        sent = self.saves("ops", OPS_LIST, ONE)
        self.assertIn("teams/ops/work/list.md stays for the others until then.",
                      self.words(sent))
        self.assertEqual(self.there(OPS_LIST), lines())

    def test_the_answer_names_no_file(self):
        self.refuse("geheim", answer="no secrets")
        sent = self.saves("ops", self.put(ONE, "geheim\n"))
        self.assertWaits(sent, "no file named", "the server refuses it: no secrets",
                         "kb-git push --as-one")
        self.put(ONE, "nothing\n")
        self.save("ops", ONE)
        self.assertSent(self.send(as_one=True, limit=None), ONE)
        self.assertEqual(self.server("rev-list", "--count", "main"), "2")

    def test_beside_the_commit_of_a_person_nothing_is_taken_back(self):
        self.refuse("geheim")
        self.first_save()
        self.put(TWO)
        self.by_hand("my own")
        head = self.git("rev-parse", "HEAD")
        sent = self.saves("ops", self.put(ONE, "geheim\n"))
        self.assertWaits(sent, "own commit", "my own", ONE)
        self.assertEqual(self.git("rev-parse", "HEAD^"), head)

    def test_the_hook_of_this_clone_not_the_server(self):
        self.save("ops")
        self.hook(os.path.join(self.repo, ".git", "hooks"), "pre-push",
                  "echo 'teams/ops/work/one.md is too long' >&2; exit 1\n")
        before = self.server("rev-parse", "main")
        words = self.words(self.saves("ops", self.put(ONE)))
        self.assertIn("The hook before a push of this clone refuses it: teams/ops/work/one.md "
                      "is too long", words)
        self.assertNotIn("server refuses", words)
        self.assertEqual(self.server("rev-parse", "main"), before)


class LostAnswerTest(SendTestCase):
    """The connection breaks while a push that has laid a text aside is on its way."""

    def setUp(self):
        super().setUp()
        self.save("ops")
        self.he({OPS_LIST: lines("his")})
        self.put(OPS_LIST, lines("mine"))

    def send_with(self, answer, times=1):
        """`answer(real push)` takes the place of the first `times` pushes."""
        real, count = saveserver.push, []

        def push(*words):
            count.append(1)
            return answer(lambda: real(*words)) if len(count) <= times else real(*words)

        with mock.patch.object(saveserver, "push", push):
            return self.saves("ops", OPS_LIST)

    def test_the_server_has_taken_it(self):
        def arrived(push):
            push()
            return saveserver.NO_ANSWER, "the connection broke"

        sent = self.send_with(arrived)
        self.assertEqual((sent.state, [s for s, _ in sent.notes], sent.news),
                         ("sent", ["lost a conflict"], None))
        self.assertEqual((sent.pushes, len(self.kept("list.md"))), (1, 1))
        self.assertEqual(self.read(OPS_LIST), lines("his"))

    def test_the_server_has_not(self):
        sent = self.send_with(lambda push: (saveserver.NO_ANSWER, "broke"))
        self.assertEqual((sent.state, [s for s, _ in sent.notes]),
                         ("sent", ["lost a conflict"]))
        self.assertEqual((sent.pushes, len(self.kept("list.md"))), (2, 1))

    def test_never(self):
        sent = self.send_with(lambda push: (saveserver.NO_ANSWER, "it broke"), 99)
        self.assertWaits(sent, "waiting", "it broke")
        self.assertEqual((sent.pushes, self.kept("list.md")), (3, []))

    def test_ended_in_the_middle_of_a_push(self):
        """Nobody knows whether it has arrived, so the text stays where it is safe."""
        def ctrl_c(push):
            push()
            raise KeyboardInterrupt

        with self.assertRaises(KeyboardInterrupt):
            self.send_with(ctrl_c)
        self.assertEqual(len(self.kept("list.md")), 1)
        self.assertEqual(self.saves("ops").state, "sent")
        self.assertEqual(self.read(OPS_LIST), lines("his"))
        self.assertEqual(len(self.kept("list.md")), 1)


class NewsWaitTest(SendTestCase):
    """What is sent is sent: afterwards nothing may say anything else."""

    def test_an_open_file_of_another_team(self):
        self.he({UI_LIST: lines("his")})
        self.put(UI_LIST, "open\n")
        was = self.git("rev-parse", "origin/main")
        sent = self.saves("ops", self.put(ONE))
        self.assertEqual((sent.state, sent.why, sent.news[0]),
                         ("sent", None, "news, other team"))
        self.assertTrue(self.there(ONE))
        self.assertEqual(self.read(UI_LIST), b"open\n")
        # He may type `git reset --soft origin/main`: that takes back only his own.
        self.assertEqual(self.git("rev-parse", "origin/main"), was)

    def test_a_fault_of_the_program(self):
        self.he({UI_LIST: lines("his")})
        for fault, words in ((ZeroDivisionError(), "memfor itself has failed"),
                             (gitenv.Busy("process 1"), "another save is at work"),
                             (gitenv.NotYet("x", clash="a.md"), "a clash in a.md"),
                             (gitenv.NotYet("x", open="side"), "branch side is open")):
            with mock.patch.object(savemove, "move", side_effect=fault), \
                    contextlib.redirect_stderr(io.StringIO()):
                sent = self.saves("ops", self.put(ONE, str(fault) + "\n"))
            self.assertEqual((sent.state, sent.why), ("sent", None))
            self.assertIn(words, self.words(sent))
            self.assertEqual(self.there(ONE), self.read(ONE))


class BranchTest(SendTestCase):

    def test_another_branch_is_open(self):
        self.first_save()
        self.git("switch", "-q", "-c", "side")
        self.assertWaits(self.send(), "not sent, other branch", "side")

    def test_he_switches_right_before_the_push(self):
        self.first_save()
        before = self.server("rev-parse", "main")
        with At(before=lambda words: "commit-tree" in words or "fetch" in words,
                do=lambda: self.git("switch", "-q", "-c", "side")):
            sent = self.saves("ops", self.put(ONE))
        self.assertEqual(sent.state, "here")
        self.assertEqual(self.server("rev-parse", "main"), before)

    def test_he_takes_something_back_before_the_push(self):
        self.first_save()
        self.save("ops", self.put(TWO, "geheim\n"))

        def take_back():
            self.git("reset", "-q", "--soft", "HEAD~1")
            self.git("rm", "-q", "-f", TWO)
            self.git("commit", "-q", "--allow-empty", "-m", "without it")

        with At(before=lambda words: "fetch" in words, do=take_back):
            self.assertEqual(self.send().state, "sent")
        self.assertIsNone(self.there(TWO))
        self.assertNotIn("geheim", self.server("log", "-p", "main"))

    def test_a_larger_repository(self):
        self.put("src/main.c", "int main;\n")
        self.by_hand()
        sent = self.saves("ops", self.put(ONE))
        self.assertWaits(sent, "larger repository", "src")
        self.assertIsNone(self.there(ONE))

    def test_a_push_address_that_is_another_place(self):
        """He has typed it by hand: nothing may say that it is at the usual one."""
        self.save("ops")
        fork = os.path.join(self.tmp, "fork.git")
        gitenv.git(self.tmp, "clone", "-q", "--bare", self.slashes(self.hub), fork)
        self.git("config", "remote.origin.pushurl", self.slashes(fork))
        for pushes in (1, 0):
            self.assertWaits(self.saves("ops", self.put(ONE)), "pushes elsewhere",
                             r"--show-origin --get-regexp '\.push.'")
            self.assertEqual(self.sent.pushes, pushes)
        self.assertIsNone(self.there(ONE))
        self.git("config", "remote.origin.pushurl", self.slashes(self.hub) + "/")
        self.assertSent(self.saves("ops"), ONE)  # the same place, written otherwise

    def test_a_second_address_gets_nothing_unasked(self):
        """The attack of task 16: git pushes to both, and one of them may say no."""
        self.save("ops")
        fork = os.path.join(self.tmp, "fork.git")
        gitenv.git(self.tmp, "clone", "-q", "--bare", self.slashes(self.hub), fork)
        self.git("remote", "set-url", "--add", "origin", self.slashes(fork))
        self.assertWaits(self.saves("ops", self.put(ONE)), "pushes astray",
                         "git remote -v", "--show-origin --get-regexp push")
        self.assertEqual(self.sent.pushes, 0)
        self.git("remote", "set-url", "--delete", "origin", "fork.git$")
        self.assertSent(self.saves("ops"), ONE)

    def test_a_setting_that_pushes_to_another_place(self):
        """It mostly stands in the settings of the person, for another repository."""
        self.save("ops")
        fork = os.path.join(self.tmp, "fork.git")
        gitenv.git(self.tmp, "clone", "-q", "--bare", self.slashes(self.hub), fork)
        self.git("config", "--global", "url.%s.pushInsteadOf" % self.slashes(fork),
                 self.slashes(self.hub))
        for pushes in (1, 0):
            self.assertWaits(self.saves("ops", self.put(ONE)), "pushes elsewhere",
                             r"--show-origin --get-regexp '\.push.'")
            self.assertEqual(self.sent.pushes, pushes)
        self.assertIsNone(self.there(ONE))


class LockedTest(SendTestCase):

    def lock(self, team, **more):
        return self.he({"teams/%s/.memory-lock.json" % team: json.dumps(dict(
            who="ben", computer="ubuntu-1", since="2026-12-26T09:12:00Z",
            why="moving the memory", start="", **more))})

    def test_a_file_of_a_locked_team_stays_here(self):
        self.save("ops")
        self.lock("ui")
        sent = self.saves("ui", self.put(UI_LIST, lines("mine")), me=ANA)
        self.assertEqual((sent.state, sent.out), ("sent", {UI_LIST}))
        self.assertIn("ben", self.words(sent))
        self.assertEqual((self.there(UI_LIST), self.read(UI_LIST)),
                         (lines(), lines("mine")))
        self.assertEqual(self.saves("ops", self.put(ONE), me=ANA).state, "sent")
        self.assertEqual(self.there(ONE), self.read(ONE))

    def test_who_has_never_been_in_the_member_list(self):
        self.save("ops")
        self.he({UI_LIST: lines("his")})
        sent = self.saves("ops", self.put(ONE), me=ANA)
        self.assertEqual((sent.state, [s for s, _ in sent.notes]),
                         ("sent", ["no member row"]))
        self.assertIn("agentware", self.words(sent))
        self.assertEqual(savesend.pull(self.repo, "ops").notes, [])

    def test_a_commit_of_the_person_in_a_locked_team(self):
        self.first_save()
        self.lock("ui")
        self.put(UI_LIST, lines("mine"))
        self.by_hand("my own")
        self.assertWaits(self.send(me=ANA), "locked, own commit", "my own")
        self.assertEqual(self.there(UI_LIST), lines())

    def test_who_was_taken_out_of_the_member_list(self):
        self.save("ops")
        with mock.patch.object(fetchedlook.Look, "membership",
                               return_value=fetchedlook.GONE):
            self.he({OPS_LIST: lines("his")})
            sent = self.saves("ops", self.put(ONE), me=ANA)
        self.assertWaits(sent, "no longer a member")
        self.assertIsNone(self.there(ONE))
        self.assertEqual(self.read(OPS_LIST), lines())


class KeyTest(SendTestCase):

    def test_a_key_in_a_commit_by_hand(self):
        self.first_save()
        self.put(TWO, "a line\n" + KEY)
        self.by_hand()
        self.put(TWO, "a line\n")
        sent = self.saves("ops", TWO)
        self.assertWaits(sent, "a key waits", TWO, "line 2", "--as-one")
        self.assertNotIn(TOKEN, self.words(sent))
        self.assertSent(self.send(as_one=True, limit=None), TWO)
        self.assertNotIn(TOKEN, self.server("log", "-p", "main"))

    def test_what_does_not_go_out_leaves_nothing_on_the_shelf(self):
        self.save("ops")
        self.he({OPS_LIST: lines("his")})
        self.put(OPS_LIST, lines("mine"))
        self.put(TWO, KEY)
        self.by_hand()
        self.assertWaits(self.send(), "a key waits", TWO)
        self.assertEqual(self.kept("list.md"), [])

    def test_a_note_of_a_colleague_with_a_key(self):
        self.save("ops")
        self.he({TWO: KEY, UI_LIST: lines("his"), ONE: "password: hunter2hunter2\n"})
        sent = self.saves("ops")
        self.assertEqual([(s, p["file"], p["line"]) for s, p in sent.notes],
                         [("maybe a password", ONE, 1), ("maybe a password", TWO, 1)])
        self.assertEqual((self.read(TWO).decode(), self.read(UI_LIST)),
                         (KEY, lines("his")))
        self.he({UI_LIST: lines("again")})
        self.assertSent(self.saves("ops"))


class GateTest(SendTestCase):

    ENTRY = "---\nid: learn-%s\ntitle: x\n---\ntext\n"

    def test_a_deletion_of_the_colleague_stops_nobody(self):
        note = "teams/ops/learnings/a.md"
        self.assertSent(self.saves("ops", self.put(note, self.ENTRY % "a")))
        self.he({note: None})
        self.assertSent(self.saves("ops", self.put(ONE)), ONE)
        self.assertFalse(os.path.exists(self.path(note)))

    def test_a_merge_that_loses_an_entry_never_goes_out(self):
        self.save("ops")
        now = self.he({"teams/ops/learnings/b.md": self.ENTRY % "b"})
        real = savesend.savemerge.Merge.commit

        def lossy(merge):
            merge._out.pop("teams/ops/learnings/b.md")
            return real(merge)

        with mock.patch.object(savesend.savemerge.Merge, "commit", lossy):
            sent = self.saves("ops", self.put("teams/ops/learnings/a.md", self.ENTRY % "a"))
        self.assertWaits(sent, "waiting", "would DROP entry id(s): learn-b")
        self.assertEqual(self.server("rev-parse", "main"), now)


class TimeTest(SendTestCase):

    def test_others_are_sending(self):
        self.save("ops")
        with gitenv.Lock(self.clone.send_lock, 5):
            began = time.monotonic()
            self.assertWaits(self.send(limit=1), "waiting", "others are sending")
        self.assertLess(time.monotonic() - began, 20)
        self.assertSent(self.send())

    def test_the_time_is_over(self):
        self.save("ops", self.put(ONE))
        with mock.patch.object(saveserver, "push",
                               return_value=(saveserver.FASTER, "x")), \
                mock.patch.object(savesend, "_REFUSALS", 10 ** 6):
            self.assertWaits(self.send(limit=1), "waiting", "others are sending")

    def test_a_typed_one_may_take_as_long_as_it_takes(self):
        limits, real = [], gitenv.git

        def git(folder, *words, **how):
            if "fetch" in words or "push" in words:
                limits.append(how.get("limit"))
            return real(folder, *words, **how)

        self.save("ops", self.put(ONE))
        with mock.patch.object(gitenv, "git", git):
            self.assertSent(self.send(limit=None), ONE)
        self.assertEqual(limits, [None, None])


class CheckTest(SendTestCase):
    """"Sent" has to be true for each file that the command has written."""

    def test_another_save_has_sent_it_along(self):
        saved = self.save("ops", self.put(ONE))
        self.assertSent(self.send())
        with mock.patch.object(saveserver, "fetch", side_effect=AssertionError):
            self.assertSent(self.send(saved=saved), ONE)
        self.assertEqual(self.sent.pushes, 0)

    def test_a_text_that_is_not_there(self):
        saved = self.save("ops", self.put(ONE))
        self.assertSent(self.send())
        saved.commit, saved.wrote[TWO] = None, b"never committed\n"
        self.assertWaits(self.send(saved=saved), "waiting", TWO + " is not on the server")

    def test_a_deletion_that_does_not_go(self):
        """The colleague has changed the note meanwhile: his text stays, and nobody is
        told that the deletion was sent."""
        self.saves("ops", self.put(ONE))
        self.he({ONE: "his\n"})
        os.unlink(self.path(ONE))
        saved = saver.save(self.repo, "ops", wrote={ONE: None})
        sent = self.send(saved=saved)
        self.assertEqual((sent.state, sent.out), ("sent", {ONE}))
        self.assertEqual([s for s, _ in sent.notes], ["stays"])
        self.assertEqual(self.there(ONE), b"his\n")

    def test_a_deletion_that_another_save_has_not_brought_through(self):
        saved = saver.save(self.repo, "ops", wrote={OPS_LIST: None})
        saved.out.clear()
        sent = self.send(saved=saved)
        self.assertEqual((sent.out, [s for s, _ in sent.notes]), ({OPS_LIST}, ["stays"]))

    def test_a_text_that_holds_mine_and_his(self):
        """The commit of the save was made again, so only the texts can tell."""
        self.save("ops")
        self.refuse("geheim")
        self.he({OPS_LIST: lines("one", "his")})
        sent = self.saves("ops", self.put(OPS_LIST, lines("mine")),
                          self.put(ONE, "geheim\n"))
        self.assertEqual((sent.state, [s for s, _ in sent.notes]),
                         ("sent", ["server refuses"]))
        self.assertEqual(self.there(OPS_LIST), lines("mine", "his"))


if __name__ == "__main__":
    unittest.main()
