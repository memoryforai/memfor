"""`gate release` compares the present code with EARLIER code, or says it did not.

A saved row holds the commit it was measured on. Rows of the present commit are the
present code: compared with them, a broken search is as good as itself. Rows of older
commits alone say nothing about the present code. Second file for
`agentware_lib.ops.releasegate`, whose owning file is at its size limit.
"""
import shlex
import unittest

try:
    from tests._clean_checkout import git
    from tests._fixtures import REPO_ROOT, load_cli
    from tests.unit.ops import test_releasegate as owner
except ImportError:  # discover -s tests puts tests/ on sys.path
    from _clean_checkout import git
    from _fixtures import REPO_ROOT, load_cli
    from unit.ops import test_releasegate as owner

import os
import shutil
import tempfile

row, releasegate = owner._row, owner.releasegate
LATER = "2026-01-02T00:00:00Z"


class PresentCommitTest(unittest.TestCase):
    setUp = owner.CheckedFlagTest.setUp
    for _name in ("_patch", "_ledger", "_own_gold", "_is", "_fixture", "_delta",
                  "_full"):
        locals()[_name] = getattr(owner.CheckedFlagTest, _name)
    del _name

    def test_a_search_result_of_the_present_commit_is_no_baseline(self):
        self._own_gold()
        for name, gate in (("gold-fixture", self._fixture),
                           ("own-gold", lambda: self._full("own-gold"))):
            suite = "gold-fixture" if name == "gold-fixture" else None
            with self.subTest(gate=name):
                self._ledger(row(suite=suite, commit="here"))
                self._is(gate(), True, False)
                self.assertIn("present commit", gate()["details"][-1])
                self._ledger(row(suite=suite, commit="here"),
                             row(suite=suite, commit="before"))
                self._is(gate(), True, True)

    def test_a_worse_result_still_fails_against_the_present_commit(self):
        self._ledger(row(commit="here"))
        self.score["metrics"] = {"recall_at_k": 0.5}
        self._is(self._fixture(), False, True)

    def test_a_row_without_a_search_number_is_no_baseline(self):
        self._own_gold()
        self._ledger(row(metrics={}), row(suite=None, metrics={}))
        self._is(self._fixture(), True, False)
        self._is(self._full("own-gold"), True, False)

    def test_reliability_of_two_older_commits_says_nothing_about_now(self):
        self._ledger(row(commit="old1"), row(commit="old2", run=LATER))
        self._is(self._delta(), True, False)
        self.assertIn("newest saved row is from commit old2",
                      self._delta()["details"][-1])

    def test_reliability_twice_on_the_present_commit_is_no_comparison(self):
        self._ledger(row(commit="here"), row(commit="here", run=LATER))
        self._is(self._delta(), True, False)

    def test_reliability_needs_a_number_in_the_earlier_row(self):
        self._ledger(row(rel=None, commit="old"), row(commit="here", run=LATER))
        self._is(self._delta(), True, False)

    def test_a_longer_or_shorter_hash_is_the_same_commit(self):
        self._patch(releasegate, "_present", lambda: ("abcdef1", False))
        for commit, same in (("abcdef12", True), ("abcdef", True), ("abcdee1", False),
                             ("unknown", False), (None, False)):
            with self.subTest(commit=commit):
                self.assertEqual(releasegate._is_present(row(commit=commit)), same)

    def test_an_unknown_commit_is_neither_present_nor_earlier(self):
        for here, saved in (("here", "unknown"), ("here", None), ("here", ""),
                            ("", "before"), ("", "unknown")):
            self._patch(releasegate, "_present", lambda: (here, False))
            with self.subTest(here=here, saved=saved):
                self.assertFalse(releasegate._is_present(row(commit=saved)))
                self.assertFalse(releasegate._is_earlier(row(commit=saved)))
                self._ledger(row(commit=saved))
                self._is(self._fixture(), True, False)

    def test_a_saved_row_of_zeros_is_nothing_to_compare_with(self):
        # Nothing can be worse than 0, so such a row would let every result pass.
        self._own_gold()
        zeros = {"recall_at_k": 0, "mrr": 0.0}
        self._ledger(row(metrics=zeros), row(suite=None, metrics=zeros))
        self._is(self._fixture(), True, False)
        self._is(self._full("own-gold"), True, False)
        self._ledger(row(rel=0, commit="old"), row(commit="here", run=LATER))
        self._is(self._delta(), True, False)

    def test_a_row_of_uncommitted_files_is_not_earlier_code(self):
        # Measured before the commit, it can hold the very change it is compared with.
        for dirty in (True, None):
            with self.subTest(dirty=dirty):
                self._ledger(row(dirty=dirty))
                self._is(self._fixture(), True, False)

    def test_a_row_of_this_commit_is_earlier_once_the_files_are_edited(self):
        self._patch(releasegate, "_present", lambda: ("here", True))
        self._ledger(row(commit="here"))
        self._is(self._fixture(), True, True)
        self._ledger(row(commit="here", dirty=True))
        self._is(self._fixture(), True, False)

    def test_reliability_of_edited_files_was_never_measured(self):
        # The loop asks in this state: package files are changed and not committed.
        rows = (row(), row(commit="here", run=LATER))
        self._ledger(*rows)
        self._is(self._delta(), True, True)
        self._patch(releasegate, "_present", lambda: ("here", True))
        self._is(self._delta(), True, False)
        self.assertIn("not measured", self._delta()["details"][-1])
        self._patch(releasegate, "_present", lambda: ("here", False))
        self._ledger(row(), row(commit="here", dirty=True, run=LATER))
        self._is(self._delta(), True, False)

    def test_a_saved_commit_cannot_print_a_line_of_its_own(self):
        self._ledger(row(commit="x\n  [PASS] own-gold"))
        self.assertNotIn("\n", "".join(self._delta()["details"]))

    def test_own_gold_is_compared_with_the_same_questions_only(self):
        self._own_gold()
        self._ledger(row(suite=None, gold_path="benchmarks/other-questions.json"))
        self._is(self._full("own-gold"), True, False)
        self._ledger(row(suite=None))
        self._is(self._full("own-gold"), True, True)


class RealCommitTest(unittest.TestCase):
    """Without a stand-in for git: a broken question for the commit is noticed."""

    def test_the_present_commit_is_the_one_git_names(self):
        repo = tempfile.mkdtemp(prefix="aw-gate-commit-")
        self.addCleanup(shutil.rmtree, repo, True)
        git(repo, "init", "-q")
        path = os.path.join(repo, "scripts", "a.txt")
        os.makedirs(os.path.dirname(path))
        for text in ("one", "two"):
            with open(path, "w", encoding="utf-8") as f:
                f.write(text)
            git(repo, "add", "-A")
            git(repo, "commit", "-q", "--no-gpg-sign", "-m", text)
        now = git(repo, "rev-parse", "HEAD").strip()
        before = git(repo, "rev-parse", "HEAD~1").strip()
        capture = releasegate._ledger.gitio._git_capture
        self.addCleanup(setattr, releasegate._ledger.gitio, "_git_capture", capture)
        releasegate._ledger.gitio._git_capture = lambda args, env=None: (
            git(repo, *args).strip())
        for edited in (False, True):
            if edited:
                with open(path, "w", encoding="utf-8") as f:
                    f.write("three")
            releasegate._present.cache_clear()
            self.addCleanup(releasegate._present.cache_clear)
            with self.subTest(edited=edited):
                self.assertTrue(releasegate._is_present(row(commit=now)))
                self.assertFalse(releasegate._is_present(row(commit=before)))
                self.assertTrue(releasegate._is_earlier(row(commit=before)))
                self.assertEqual(releasegate._is_earlier(row(commit=now)), edited)


    def test_a_file_beside_the_engine_does_not_make_its_code_another_one(self):
        repo = tempfile.mkdtemp(prefix="aw-gate-beside-")
        self.addCleanup(shutil.rmtree, repo, True)

        def write(name):
            path = os.path.join(repo, *name.split("/"))
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "a", encoding="utf-8") as f:
                f.write("more\n")

        write("README.md")
        write("scripts/a.py")
        git(repo, "init", "-q")
        git(repo, "add", "-A")
        git(repo, "commit", "-q", "--no-gpg-sign", "-m", "one")
        gitio = releasegate._ledger.gitio
        self.addCleanup(setattr, gitio, "_git_capture", gitio._git_capture)
        gitio._git_capture = lambda args, env=None: git(repo, *args).strip()
        self.addCleanup(releasegate._present.cache_clear)
        here = row(commit=git(repo, "rev-parse", "HEAD").strip())
        for name, edited in (("notes.txt", False), ("README.md", False),
                             ("scripts/new.py", True), ("scripts/a.py", True)):
            write(name)
            releasegate._present.cache_clear()
            with self.subTest(name=name):
                self.assertEqual(releasegate._is_earlier(here), edited)


class PrintedCommandTest(unittest.TestCase):

    def test_the_printed_commands_are_complete(self):
        case = PresentCommitTest("test_a_worse_result_still_fails_against_the_present_commit")
        case.setUp()
        self.addCleanup(case.doCleanups)
        for gate in (case._full("longmemeval"), releasegate._gate4_swe_task()):
            with self.subTest(gate=gate["gate"]):
                words = shlex.split(gate["details"][0].split("run: ")[1])
                self.assertEqual(words[0], "scripts/agentware")
                args = load_cli().build_parser().parse_args(words[1:])
                if gate["gate"] == "swe-task":
                    self.assertTrue(os.path.isdir(os.path.join(REPO_ROOT, args.suite)))


if __name__ == "__main__":
    unittest.main()
