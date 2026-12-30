"""Owning unit file for `agentware_lib.ops.typedword` (R-MOD-06).

The two words as functions, beside a colleague's clone. As commands, with their exit
codes, they stand in `tests/integration/test_writers_save.py`.
"""

import contextlib
import io
import json
import os
import shutil
import unittest
from unittest import mock

from tests.unit.ops._gitenv_support import gitenv
from tests.unit.ops._key_forms import FORMS
from tests.unit.ops._send_support import OPS_LIST, SendTestCase, lines

import agentware_lib.core.say as say  # noqa: E402
import agentware_lib.ops.saver as saver  # noqa: E402
import agentware_lib.ops.savesend as savesend  # noqa: E402
import agentware_lib.ops.typedword as typedword  # noqa: E402

UI_LIST = "teams/ui/work/list.md"
ID = "teams/ops/.team-id"
ONE = "teams/ops/work/one.md"


class WordTestCase(SendTestCase):

    def setUp(self):
        super().setUp()
        self.ops = self.path("teams/ops")
        self.addCleanup(saver.FAULTS.clear)
        self.first_save()

    def types(self, word, *words, **how):
        """-> (what the function answers, what the person reads besides)."""
        errors = io.StringIO()
        with contextlib.redirect_stderr(errors):
            out = word(*words, **how)
        return out, errors.getvalue()

    def pull(self):
        return self.types(typedword.receive, self.ops)

    def push(self, **how):
        return self.types(typedword.push, self.ops, **how)

    def unsent(self, text="n\n", name=ONE):
        self.put(name, text)
        self.save("ops", name)
        return name


class BringBackTest(WordTestCase):

    def bring(self):
        said = []
        return typedword.bring_back(gitenv.Clone(self.repo), lambda s, **p: said.append(
            say.saved(s, **p))), said

    def test_a_folder_without_its_id(self):
        os.unlink(self.path(ID))
        os.unlink(self.path("teams/ops/work/first.md"))
        self.put(OPS_LIST, "mine\n")
        back, said = self.bring()
        self.assertEqual(sorted(back), [ID, "teams/ops/work/first.md"])
        self.assertEqual(said, ["memfor: teams/ops had lost its .team-id: 2 missing files "
                                "are back."])
        self.assertEqual(self.read(OPS_LIST), b"mine\n")  # never written over
        self.assertEqual(self.bring(), ([], []))

    def test_a_folder_that_is_gone_as_a_whole(self):
        shutil.rmtree(self.ops)
        shutil.rmtree(self.path("teams/ui"))
        back, said = self.bring()
        self.assertEqual(len(back), 5)
        self.assertEqual(len(said), 2)
        self.assertEqual(self.git("status", "--porcelain"), "")

    def test_notes_whose_deletion_waits_and_no_others(self):
        for name in ("a.md", "b.md", "c.md"):
            self.note("ops", name)
        self.by_hand()
        for name in ("a.md", "b.md", "c.md"):
            os.unlink(self.path("teams/ops/work/" + name))
        self.put("teams/ops/work/b.md", "made anew\n")
        clone = gitenv.Clone(self.repo)
        with open(clone.missing, "w", encoding="utf-8") as f:
            json.dump(["teams/ops/work/a.md", "teams/ops/work/b.md"], f)
        back, said = self.bring()
        self.assertEqual((back, said), (["teams/ops/work/a.md"],
                                        ["memfor: 1 missing note is back."]))
        self.assertEqual(self.read("teams/ops/work/b.md"), b"made anew\n")
        self.assertFalse(os.path.exists(self.path("teams/ops/work/c.md")))
        with open(clone.missing, encoding="utf-8") as f:
            self.assertEqual(json.load(f), [])

    def test_a_file_that_git_could_not_write_is_not_called_back(self):
        os.unlink(self.path(ID))
        with mock.patch.object(typedword.saverundo, "run"):
            self.assertEqual(self.bring(), ([], []))


class FolderAgainTest(WordTestCase):

    def test_the_callers_own_folder(self):
        shutil.rmtree(self.ops)
        _, said = self.types(typedword.folder_again, self.ops)
        self.assertIn("teams/ops had lost its .team-id: 3 missing files are back", said)
        self.assertEqual(self.read(OPS_LIST), lines())

    def test_the_only_folder(self):
        shutil.rmtree(self.path("teams"))
        self.types(typedword.folder_again, self.ops)
        self.assertTrue(os.path.exists(self.path(ID)))

    def test_a_file_beside_the_teams_stays_staged(self):
        self.put("README.md", "mine\n")
        self.git("add", "README.md")
        shutil.rmtree(self.path("teams"))
        self.types(typedword.folder_again, self.ops)
        self.assertEqual(self.git("diff", "--cached", "--name-only"), "README.md")

    def test_nothing_to_do(self):
        for folder in (None, "", self.ops, self.path("teams/new"), self.path("notes"),
                       os.path.join(self.tmp, "nowhere", "teams", "ops")):
            self.assertEqual(self.types(typedword.folder_again, folder), (None, ""))

    def test_a_team_that_is_deleted_in_git_too(self):
        self.git("rm", "-r", "-q", "teams/ops")
        self.git("commit", "-q", "-m", "gone")
        shutil.rmtree(self.ops, ignore_errors=True)
        self.assertEqual(self.types(typedword.folder_again, self.ops), (None, ""))
        self.assertFalse(os.path.exists(self.ops))


class FinishMoveTest(WordTestCase):

    def cut(self):
        """The move was cut while it wrote the colleague's list."""
        before = self.git("rev-parse", "HEAD")
        to = self.he({OPS_LIST: lines("his")})
        self.git("fetch", "-q")
        self.put(OPS_LIST, "hi")
        with open(gitenv.Clone(self.repo).moving, "w", encoding="utf-8") as f:
            json.dump({"from": before, "to": to, "here": []}, f)

    def test_the_file_is_whole_again(self):
        self.cut()
        self.types(typedword.finish_move, self.ops)
        self.assertFalse(os.path.exists(gitenv.Clone(self.repo).moving))
        self.assertEqual(self.read(OPS_LIST), lines())
        self.assertEqual(self.pull()[0], ("1 file came", True))

    def test_without_a_cut_move_no_lock_is_taken(self):
        with mock.patch.object(gitenv, "Lock", side_effect=AssertionError):
            self.assertEqual(self.types(typedword.finish_move, self.ops), (None, ""))

    def test_another_save_is_at_work(self):
        self.cut()
        with mock.patch.object(typedword, "WAIT", 0), \
                mock.patch.object(gitenv, "Lock", side_effect=gitenv.Busy("another")):
            self.assertEqual(self.types(typedword.finish_move, self.ops), (None, ""))
        self.assertTrue(os.path.exists(gitenv.Clone(self.repo).moving))


class ReceiveTest(WordTestCase):

    def test_the_news_come_and_mine_stays_here(self):
        name = self.unsent()
        self.he({UI_LIST: lines("his")})
        self.assertEqual(self.pull(), (("1 file came", True), ""))
        self.assertEqual(self.read(UI_LIST), lines("his"))
        self.assertIsNone(self.there(name))
        self.assertEqual(self.pull(), (("up to date", True), ""))

    def test_entries_are_found_at_once(self):
        self.he({"teams/ops/learnings/a.md": "---\nid: learn-a\ntitle: a\ncategory: "
                 "learnings\ntags: [x]\nstatus: active\ncreated: 2026-12-01\nupdated: "
                 "2026-12-01\nsummary: s\n---\ntext\n", UI_LIST: lines("his")})
        self.assertEqual(self.pull()[0], (
            "2 files came (index rebuilt from pulled frontmatter)", True))

    def test_what_was_taken_out_of_git_by_hand(self):
        """And git ignores it from now on, so it is no mistake."""
        with open(self.path(".git/info/exclude"), "a", encoding="utf-8") as f:
            f.write("first.md\n")
        self.git("rm", "-q", "--cached", "teams/ops/work/first.md")
        _, said = self.pull()
        self.assertIn("teams/ops/work/first.md", said)
        self.assertNotIn("first.md", self.git("ls-tree", "-r", "--name-only", "HEAD"))
        self.assertTrue(os.path.exists(self.path("teams/ops/work/first.md")))

    def test_an_open_merge_of_the_person_is_left_alone(self):
        with open(self.path(".git/MERGE_HEAD"), "w", encoding="utf-8") as f:
            f.write(self.git("rev-parse", "HEAD") + "\n")
        os.unlink(self.path(ID))
        self.pull()
        self.assertFalse(os.path.exists(self.path(ID)))

    def test_the_server_is_away(self):
        os.rename(self.hub, self.hub + ".off")
        (line, went), said = self.pull()
        self.assertFalse(went)
        self.assertRegex(line, r"^skipped — the server could not be read.*\(offline or "
                         r"diverged; not blocking work\)\.$")
        self.assertEqual(said, "")

    def test_the_folder_cannot_follow(self):
        self.put("README.md", "one\n")
        self.git("add", "README.md")
        self.git("commit", "-q", "-m", "x")
        self.git("push", "-q")
        self.he({"README.md": "his\n"})
        self.put("README.md", "open\n")
        (line, went), said = self.pull()
        self.assertEqual((line, went), (
            "the news wait, see the line above (not blocking work).", False))
        self.assertIn("README.md has unsaved text here", said)
        self.git("fetch", "-q")
        self.assertEqual([s for s, _ in typedword.what_waits(self.ops)], ["news, no team"])

    def test_a_fault(self):
        with mock.patch.object(savesend._Send, "_turn", side_effect=ZeroDivisionError("x")):
            (_line, went), said = self.pull()
        self.assertFalse(went)
        self.assertIn("memfor: the news of the others may be missing. memfor itself has "
                      "failed: ZeroDivisionError.", said)
        self.assertEqual(said.count("ZeroDivisionError"), 1)


class PushTest(WordTestCase):

    def test_what_is_in_git_goes_out_and_open_text_stays(self):
        name = self.unsent()
        self.put(OPS_LIST, "open\n")
        self.assertEqual(self.push(), ("pushed", ""))
        self.assertEqual(self.there(name), b"n\n")
        self.assertEqual(self.there(OPS_LIST), lines())
        self.assertEqual(self.push(), ("up to date, the server has all that is in git here", ""))

    def test_as_one(self):
        name = self.unsent("hunter2\n")
        self.put(name, "safe\n")
        self.put(OPS_LIST, "open\n")
        before = len(self.log())
        self.assertEqual(self.push(as_one=True), ("pushed", ""))
        self.assertEqual((self.there(name), self.there(OPS_LIST)), (b"safe\n", b"open\n"))
        self.assertEqual(len(self.log()), before + 1)

    def test_as_one_says_what_stays_out(self):
        self.put(ONE, "the key: %s\n" % FORMS["a GitHub token"][0])
        self.put(OPS_LIST, "open\n")
        _, said = self.push(as_one=True)
        self.assertIn(ONE, said)
        self.assertIn("looks like a key", said)
        self.assertEqual((self.there(ONE), self.there(OPS_LIST)), (None, b"open\n"))

    def test_not_sent(self):
        self.unsent()
        os.rename(self.hub, self.hub + ".off")
        line, said = self.push()
        self.assertRegex(line, r"^skipped — the server could not be read.*\(not sent; not "
                         r"blocking work\)$")
        self.assertIn("not sent yet: the server could not be read", said)
        os.rename(self.hub + ".off", self.hub)
        self.git("switch", "-q", "-c", "topic")
        line, said = self.push()
        self.assertEqual(line, "skipped — see the line above (not sent; not blocking work)")
        self.assertIn("branch topic is open", said)

    def test_no_server(self):
        self.git("remote", "remove", "origin")
        os.unlink(self.clone.memfor + "/branch")
        self.assertEqual(self.push(), ("no server, nothing to send (local-only).", ""))

    def test_a_missing_folder_comes_back_first(self):
        name = self.unsent()
        shutil.rmtree(self.ops)
        _, said = self.types(typedword.folder_again, self.ops)
        line, _ = self.push()
        self.assertEqual(line, "pushed")
        self.assertIn("missing files are back", said)
        self.assertEqual(self.read(name), b"n\n")

    def test_a_fault_before_and_after_the_push(self):
        for number, (name, true) in enumerate((
                ("_ready", "what is in git here is not sent yet"),
                ("_follow", None))):
            file = self.unsent("%d\n" % number)
            with mock.patch.object(savesend._Send, name,
                                   side_effect=ZeroDivisionError("x")):
                _line, said = self.push()
            self.assertEqual(said.count("memfor itself has failed"), 1,
                             said)
            there = self.there(file) == b"%d\n" % number
            if true:
                self.assertIn("memfor: %s." % true, said)
                self.assertFalse(there)
            else:
                self.assertEqual("all that is in git here is sent" in said, there, said)


class WithoutAPersonTest(WordTestCase):
    """received() and pushed(), for a caller that prints nothing: the night."""

    def quiet(self, word, **how):
        out, said = self.types(word, self.ops, **how)
        self.assertEqual(said, "")
        return out

    def test_it_went(self):
        self.he({UI_LIST: lines("his")})
        word = self.quiet(typedword.received)
        self.assertEqual(word, ("1 file came", True, "", [], False))
        self.unsent()
        self.assertEqual(self.quiet(typedword.pushed), ("pushed", True, "", [], False))

    def test_the_reason_stands_in_the_answer(self):
        self.unsent()
        os.rename(self.hub, self.hub + ".off")
        for ask in (typedword.received, typedword.pushed):
            word = self.quiet(ask)
            self.assertFalse(word.went or word.fault, word)
            self.assertIn("the server could not be read", word.why)
        self.assertIn("not sent yet", " ".join(word.said))
        os.rename(self.hub + ".off", self.hub)
        self.git("switch", "-q", "-c", "topic")
        word = self.quiet(typedword.pushed)
        self.assertIn("branch topic is open", word.why)  # not "see the line above"

    def test_sent_although_the_news_wait(self):
        """Then there is no reason why it did not go: it did."""
        self.put("README.md", "one\n")
        self.git("add", "README.md")
        self.git("commit", "-q", "-m", "x")
        self.git("push", "-q")
        self.he({"README.md": "his\n"})
        self.put("README.md", "open\n")
        name = self.unsent()
        word = self.quiet(typedword.pushed)
        self.assertEqual((word.went, word.why, self.there(name)), (True, "", b"n\n"))
        self.assertIn("README.md has unsaved text here", " ".join(word.said))
        word = self.quiet(typedword.received)
        self.assertFalse(word.went)
        self.assertIn("README.md has unsaved text here", word.why)

    def test_a_fault_is_marked(self):
        with mock.patch.object(savesend._Send, "_turn", side_effect=ZeroDivisionError("x")):
            word = self.quiet(typedword.received)
        self.assertEqual((word.went, word.fault), (False, True))

    def test_the_time_is_handed_on(self):
        with mock.patch.object(savesend, "pull", wraps=savesend.pull) as pull, \
                mock.patch.object(savesend, "send", wraps=savesend.send) as send:
            self.quiet(typedword.received, limit=7)
            self.quiet(typedword.pushed, limit=7)
        self.assertEqual([m.call_args.kwargs["limit"] for m in (pull, send)], [7, 7])


class WhatWaitsTest(WordTestCase):

    def test_nothing(self):
        self.assertEqual(typedword.what_waits(self.ops), [])
        self.assertEqual(typedword.what_waits(self.folder("no-git")), [])

    def test_news_that_can_come(self):
        there = self.he({UI_LIST: lines("his")})
        self.git("fetch", "-q")
        self.git("update-ref", typedword.savebranch.SERVER, there)
        self.assertEqual(typedword.what_waits(self.ops), [])

    def test_open_text_of_another_team(self):
        self.he({UI_LIST: lines("his")})
        self.put(UI_LIST, "open\n")
        self.assertFalse(self.pull()[0][1])
        [(situation, parts)] = typedword.what_waits(self.ops)
        self.assertEqual((situation, parts["team"]), ("news, other team", "ui"))
        self.put(UI_LIST, lines("his"))  # the same text already
        self.assertEqual(typedword.what_waits(self.ops), [])

    def test_a_file_that_git_ignores_lies_in_the_way(self):
        name = "teams/ui/work/his.md"
        with open(self.path(".git/info/exclude"), "a", encoding="utf-8") as f:
            f.write(name + "\n")
        self.put(name, "mine\n")
        self.he({name: "his\n"})
        self.assertFalse(self.pull()[0][1])
        [(situation, parts)] = typedword.what_waits(self.ops)
        self.assertEqual((situation, parts["file"]), ("news, for good", name))

    def test_a_file_that_waits_for_a_word_lies_in_the_way(self):
        """No later save takes it along, so nobody promises that."""
        name = "teams/ui/private/his.md"
        self.put(name, "mine\n")
        self.he({name: "his\n"})
        self.assertFalse(self.pull()[0][1])
        [(situation, parts)] = typedword.what_waits(self.ops)
        self.assertEqual((situation, parts["file"]), ("news, for good", name))
        self.assertIn("git add", parts["why"])

    def test_git_does_not_answer(self):
        with mock.patch.object(typedword.savebranch, "known",
                               side_effect=gitenv.GitError("no")):
            self.assertEqual(typedword.what_waits(self.ops), [])


if __name__ == "__main__":
    unittest.main()
