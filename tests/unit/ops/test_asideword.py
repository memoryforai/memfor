"""Owning unit file for `agentware_lib.ops.asideword` (R-MOD-06): `kb-git aside`, and
where else its sentence is said.
"""

import argparse
import contextlib
import io
import os
import unittest
from unittest import mock

from tests.unit.ops._gitenv_support import gitenv
from tests.unit.ops._shelf_support import BASE, PLAN, ShelfTestCase

import agentware_lib.core.say as say  # noqa: E402
import agentware_lib.ops.asideword as asideword  # noqa: E402
import agentware_lib.ops.kbgit as kbgit  # noqa: E402
import agentware_lib.ops.shelf as shelf  # noqa: E402
import agentware_lib.ops.staging as staging  # noqa: E402

LIST = "teams/ops/list.md"
TEXT = BASE + b"only here\n"


class AsideTestCase(ShelfTestCase):

    def aside(self, *words, team="ops", folder=None, **how):
        """-> (exit code, all that a person reads)."""
        code, notes = asideword.aside(folder or self.repo, team, *words, **how)
        return code, "\n".join(say.saved(s, **p) for s, p in notes)

    def given_up(self):
        """A text that was only a copy at the last save and is the only one today."""
        self.clashes("rebase")
        self.put(PLAN, TEXT)
        self.save("ops", PLAN)
        self.assertIsNone(self.sentence())
        self.typed("rebase", "--abort")
        self.assertEqual(self.read(PLAN), BASE)

    def number(self, at=-1):
        return os.path.basename(self.folders()[at])


class ListTest(AsideTestCase):

    def test_nothing_lies_there(self):
        for words in ((), ("all",)):
            self.assertEqual(self.aside(*words), (0, "memfor: nothing lies aside."))

    def test_what_lies_there(self):
        shelf.lay(self.clone, LIST, b"mine\n")
        code, said = self.aside()
        self.assertEqual((code, said.split("\n")), (0, [
            "memfor: %s  %s, lost against the server's text" % (self.number(), LIST),
            "        " + self.folders()[0]]))
        self.assertEqual(self.aside(team="ui")[1], "memfor: nothing lies aside.")

    def test_it_looks_now(self):
        """He has given up the rebase since the last save."""
        self.given_up()
        code, said = self.aside()
        self.assertEqual(code, 0)
        self.assertIn(PLAN + ", written while you had an open rebase\n", said)

    def test_a_copy_that_git_can_still_throw_away(self):
        self.clashes("rebase")
        self.put(PLAN, TEXT)
        self.save("ops", PLAN)
        self.assertIn("only a copy", self.aside()[1])
        for which in ("all", self.number()):
            code, said = self.aside(which)
            self.assertEqual((code, self.kept(PLAN)), (125, [TEXT]))
            self.assertIn("0 cleared. 1 stays, because git can still throw their text "
                          "away: %s: you have an open rebase in this folder" % PLAN, said)


class DoneTest(AsideTestCase):

    def test_one_by_its_number(self):
        """That is a person's word already."""
        for text in (b"1\n", b"2\n"):
            shelf.lay(self.clone, LIST, text)
        self.assertEqual(self.aside("12"), (
            125, "memfor: there is no entry 12. Nothing was changed."))
        self.assertEqual(self.aside(self.number(0)), (0, "memfor: 1 cleared."))
        self.assertEqual(self.kept(LIST), [b"2\n"])

    def test_the_shelf_is_cleared_after_a_yes(self):
        self.given_up()
        asked = []
        for no in (None, asked.append, lambda _question: "yes"):
            code, said = self.aside("all", ask=no)
            self.assertEqual((code, self.kept(PLAN)), (125, [TEXT]))
            self.assertIn("0 cleared. 1 text lies nowhere else and stays. ", said)
        self.assertIn("1 of these texts lies nowhere else: %s. " % PLAN, asked[0])

        def yes(_question):
            shelf.lay(self.clone, LIST, b"meanwhile\n")
            with gitenv.Lock(self.clone.save_lock, 0):
                return True  # no lock is held while a person thinks
        self.assertEqual(self.aside("all", ask=yes), (0, "memfor: 1 cleared."))
        self.assertEqual((self.kept(PLAN), self.kept(LIST)), ([], [b"meanwhile\n"]))

    def test_a_rebase_that_is_given_up_while_he_thinks(self):
        """His yes was for what the question named, and this text was not in it."""
        self.clashes("rebase")
        self.put(PLAN, TEXT)
        self.save("ops", PLAN)
        shelf.lay(self.clone, LIST, b"mine\n")

        def yes(question):
            self.assertNotIn(PLAN, question)
            self.typed("rebase", "--abort")
            return True
        code, said = self.aside("all", ask=yes)
        self.assertEqual((code, self.kept(PLAN), self.kept(LIST)), (125, [TEXT], []))
        self.assertIn("1 cleared. 1 text lies nowhere else and stays.", said)

    def test_without_a_question_only_what_lies_elsewhere_too_goes(self):
        self.clashes("merge")
        self.put(PLAN, TEXT)
        self.save("ops", PLAN)
        self.solve()
        self.git("commit", "-q", "-m", "merged")
        shelf.lay(self.clone, LIST, b"mine\n")
        code, said = self.aside("all")
        self.assertEqual((code, self.kept(PLAN), self.kept(LIST)), (125, [], [b"mine\n"]))
        self.assertIn("1 cleared. 1 text lies nowhere else and stays.", said)


class ClonesTest(AsideTestCase):
    """The shelf of a team is one for all clones of this computer."""

    def setUp(self):
        super().setUp()
        self.git("push", "-q")
        other = self.folder("other")
        gitenv.git(other, "clone", "-q", self.slashes(self.hub), ".")
        self.first, self.other = self.repo, other

    def test_a_rebase_that_was_given_up_in_another_clone(self):
        self.given_up()
        code, said = self.aside(folder=self.other)
        self.assertEqual(code, 0)
        self.assertNotIn("only a copy", said)
        self.assertEqual(self.aside("all", folder=self.other)[0], 125)
        self.assertEqual(self.kept(PLAN), [TEXT])

    def test_a_clone_in_which_git_fails(self):
        """Its copies stay, and all others are answered for."""
        self.given_up()
        shelf.lay(self.clone, LIST, b"mine\n")
        self.write(self.clone.common + "/config", "[core\n")
        code, said = self.aside(folder=self.other)
        self.assertEqual((code, said.count("only a copy")), (0, 1))
        code, said = self.aside("all", folder=self.other, ask=lambda _: True)
        self.assertEqual((code, self.kept(PLAN), self.kept(LIST)), (125, [TEXT], []))
        self.assertIn("1 cleared. 1 stays", said)

    def test_a_clone_that_is_gone(self):
        self.given_up()
        os.rename(self.repo, self.repo + ".gone")
        code, said = self.aside(folder=self.other)
        self.assertNotIn("only a copy", said)
        self.assertEqual(self.aside(self.number(), folder=self.other)[0], 0)
        self.assertEqual((code, self.folders()), (0, []))


class RefusalTest(AsideTestCase):

    def test_no_repository_and_a_git_that_fails(self):
        code, said = self.aside(folder=self.folder("plain"))
        self.assertEqual(code, 125)
        self.assertIn("git", said)
        self.write(self.clone.common + "/config", "[core\n")
        self.assertEqual(self.aside()[0], 125)

    def test_another_save_is_at_work(self):
        shelf.lay(self.clone, LIST, b"mine\n")
        with gitenv.Lock(self.clone.save_lock, 1):
            self.assertEqual(self.aside(limit=0)[0], 0, "to look needs no lock")
            code, said = self.aside(self.number(), limit=0)
        self.assertEqual((code, self.kept(LIST)), (125, [b"mine\n"]))
        self.assertIn("process %d" % os.getpid(), said)

    def test_a_shelf_that_cannot_be_read(self):
        shelf.lay(self.clone, LIST, b"mine\n")
        for fault in (OSError(13, "no right"), gitenv.GitError("no right")):
            with mock.patch.object(shelf, "entries", side_effect=fault):
                self.assertEqual(self.aside(), (
                    125, "memfor: what lies aside cannot be read: no right."))


class CommandTest(AsideTestCase):

    def run_it(self, handler, **options):
        """-> (exit code, standard output, error output)."""
        out, err = io.StringIO(), io.StringIO()
        args = argparse.Namespace(path=os.path.join(self.repo, "teams", "ops"), **options)
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = handler(args)
        return code, out.getvalue(), err.getvalue()

    def test_the_word_answers_a_person(self):
        shelf.lay(self.clone, LIST, b"mine\n")
        code, out, err = self.run_it(asideword.cmd_kb_git_aside, done=None)
        self.assertEqual((code, out), (0, ""))
        self.assertIn(LIST, err)
        code, _out, err = self.run_it(asideword.cmd_kb_git_aside, done="all")
        self.assertEqual((code, self.kept(LIST)), (125, [b"mine\n"]))
        code, _out, err = self.run_it(asideword.cmd_kb_git_aside, done=self.number())
        self.assertEqual((code, err), (0, "memfor: 1 cleared.\n"))

    def test_only_a_person_is_asked(self):
        """All that lies nowhere else goes only after a yes in a terminal."""
        for person, answer, left in ((False, "yes", 1), (True, "no", 1), (True, "yes", 0)):
            shelf.lay(self.clone, LIST, b"mine\n")
            for folder in self.folders()[1:]:
                shelf.clear(folder)
            with mock.patch.object(asideword.personterminal, "is_person_terminal",
                                   return_value=person), \
                    mock.patch("sys.stdin", io.StringIO(answer + "\n")):
                code, _out, err = self.run_it(asideword.cmd_kb_git_aside, done="all")
            self.assertEqual((code, len(self.kept(LIST))), (125 if left else 0, left), err)
            self.assertEqual("Type yes:" in err, person)

    def test_no_memory_is_set(self):
        with mock.patch.object(asideword.config, "require_knowledge_dir",
                               return_value=None):
            self.assertEqual(asideword.cmd_kb_git_aside(
                argparse.Namespace(path=None, done=None)), 1)

    def test_every_save_and_the_status_end_with_the_sentence(self):
        shelf.lay(self.clone, LIST, b"mine\n")
        want = say.saved("aside", n=1, file=LIST)
        self.note("ops", "n.md")
        _code, _out, err = self.run_it(staging.cmd_kb_git_commit, message=None, only=None)
        self.assertEqual(err.rstrip("\n").split("\n")[-1], want)
        with contextlib.redirect_stderr(io.StringIO()) as err:
            kbgit._say_what_waits(os.path.join(self.repo, "teams", "ops"))
        self.assertEqual(err.getvalue().rstrip("\n").split("\n")[-1], want)
        shelf.clear(self.folders()[0])
        with contextlib.redirect_stderr(io.StringIO()) as err:
            kbgit._say_what_waits(os.path.join(self.repo, "teams", "ops"))
        self.assertNotIn("aside", err.getvalue())


if __name__ == "__main__":
    unittest.main()
