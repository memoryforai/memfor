"""Owning unit file for `agentware_lib.ops.gitobjects` (R-MOD-06)."""

import os
import unittest
from unittest import mock

from tests.unit.ops._gitenv_support import gitenv
from tests.unit.ops._saver_support import LIST, SaverTestCase

import agentware_lib.ops.gitobjects as gitobjects  # noqa: E402


class TextsTest(SaverTestCase):

    def test_many_texts_with_one_call(self):
        names = [self.note("ops", "n%d.md" % i, "text %d" % i) for i in range(50)]
        self.by_hand()
        real, calls = gitenv.git, []
        with mock.patch.object(gitenv, "git", lambda *a, **k: (
                calls.append(a), real(*a, **k))[1]):
            texts = gitobjects.texts(self.repo, "HEAD", names + ["teams/ops/work/none.md"])
        self.assertEqual(texts, dict({n: b"text %d" % i for i, n in enumerate(names)},
                                     **{"teams/ops/work/none.md": None}))
        self.assertEqual(len(calls), 1)

    def test_what_is_no_file_has_no_text(self):
        self.assertEqual(gitobjects.texts(self.repo, "HEAD", ["teams/ops", "teams/ops/a b"]),
                         {"teams/ops": None, "teams/ops/a b": None})
        self.assertEqual(gitobjects.texts(self.repo, None, ["a"]), {"a": None})
        self.assertEqual(gitobjects.texts(self.repo, "refs/heads/none", ["a"]), {"a": None})

    def test_very_many_texts_are_the_same(self):
        names = ["teams/ops/work/n%d.md" % n for n in range(60)]
        for name in names:
            self.put(name, name)
        self.by_hand("many")
        odd = [*names, "teams/ops", "teams/ops/work/none.md"]
        want = {**{n: n.encode() for n in names}, "teams/ops": None,
                "teams/ops/work/none.md": None}
        for many in (5, 1000):
            with self.subTest(many), mock.patch.object(gitobjects, "_MANY", many):
                self.assertEqual(gitobjects.texts(self.repo, "HEAD", odd), want)
                self.assertEqual(gitobjects.texts(self.repo, "refs/heads/none", odd),
                                 dict.fromkeys(odd))

    def test_a_name_with_a_line_break(self):
        at = gitenv.line(self.repo, "hash-object", "-w", "--stdin", inp=b"x\n")
        new = gitobjects.make(self.clone, "HEAD", {"teams/ops/work/a\nb.md": ("100644", at)},
                              ["HEAD"], "t")
        self.assertEqual(gitobjects.texts(self.repo, new, ["teams/ops/work/a\nb.md"]),
                         {"teams/ops/work/a\nb.md": b"x\n"})


    def test_the_texts_that_a_note_has_had(self):
        name, start = "teams/ops/work/list.md", self.git("rev-parse", "HEAD")
        for text in ("a\n", "b\n"):
            self.put(name, text)
            self.by_hand()
        os.unlink(self.path(name))
        self.by_hand("gone")
        self.put("teams/ops/work/other.md", "x\n")
        self.by_hand()

        def had(*files, **how):
            return [t for _, t in gitobjects.versions(self.repo, "HEAD", files, **how)]
        self.assertEqual(had(name), [b"b\n", b"a\n", LIST])
        self.assertEqual(had(name, since=start), [b"b\n", b"a\n"])
        commit, _text = gitobjects.versions(self.repo, "HEAD", [name])[1]
        self.assertEqual(commit, self.git("rev-parse", "HEAD~3"))
        self.assertEqual(had("teams/ops/work/*.md"), [], "a name is no pattern")
        self.assertEqual((had(), had("a\nb")), ([], []))
        self.assertEqual(gitobjects.versions(self.repo, None, [name]), [])


class MakeTest(SaverTestCase):

    def test_a_commit_beside_the_folder(self):
        """No branch moves, and neither the index nor a file of the person changes."""
        self.put("teams/ops/work/list.md", "open\n")
        self.git("add", "teams/ops/work/list.md")
        status, head = self.git("status", "--porcelain"), self.git("rev-parse", "HEAD")
        at = gitenv.line(self.repo, "hash-object", "-w", "--stdin", inp=b"beside\n")
        new = gitobjects.make(self.clone, head, {
            "teams/ui/work/list.md": None, "teams/ui/list.md/now a folder.md": ("100644", at),
            "CON": ("100644", at)}, [head], "a title")
        self.assertEqual(self.git("status", "--porcelain"), status)
        self.assertEqual(self.git("rev-parse", "HEAD"), head)
        self.assertEqual(set(gitobjects.changed(self.repo, head, new)), {
            "teams/ui/work/list.md", "teams/ui/list.md/now a folder.md", "CON"})
        self.assertEqual(gitenv.line(self.repo, "log", "-1", "--format=%s%n%b%n%P", new)
                         .split("\n"), ["a title", gitobjects.MARK, "", head])
        self.assertEqual([n for n in os.listdir(self.clone.memfor) if "tmp" in n], [])

    def test_a_commit_once_more(self):
        """Its words, author and times stay, a signature does not fit any more."""
        self.put("a.md")
        self.put("b.md")
        self.git("-c", "user.name=Ana B", "add", "a.md", "b.md")
        self.git("-c", "user.name=Ana B", "commit", "-q", "-m", "one\n\nTicket: 1")
        old, up = self.git("rev-parse", "HEAD"), self.git("rev-parse", "HEAD^")
        text = gitenv.git(self.repo, "cat-file", "commit", old).stdout
        signed = gitenv.line(
            self.repo, "hash-object", "-t", "commit", "-w", "--stdin",
            inp=text.replace(b"\n\n", b"\ngpgsig -----BEGIN\n x\n \n -----END\n\n", 1))
        self.assertEqual(gitobjects.once_more(self.clone, signed, {}, [up]), old)
        new = gitobjects.once_more(self.clone, signed, {"b.md": None}, [old, up])
        self.assertEqual(self.git("log", "-1", "--format=%P", new), "%s %s" % (old, up))
        self.assertEqual(set(gitobjects.changed(self.repo, up, new)), {"a.md"})
        form = "--format=%an %ae %ad %cn %cd %B"
        self.assertEqual(self.git("log", "-1", form, new), self.git("log", "-1", form, old))

    def test_the_first_commit_of_all(self):
        at = gitenv.line(self.repo, "hash-object", "-w", "--stdin", inp=b"x")
        new = gitobjects.make(self.clone, None, {"a.md": ("100644", at)}, [], "t")
        self.assertEqual(gitobjects.entries(self.repo, new), {"a.md": ("100644", at)})

    def test_a_repository_with_long_ids(self):
        """`git init --object-format=sha256`: its ids have 64 signs."""
        long = self.folder("long")
        gitenv.git(long, "init", "-q", "--object-format=sha256")
        clone = gitenv.Clone(long)
        at = gitenv.line(long, "hash-object", "-w", "--stdin", inp=b"x")
        first = gitobjects.make(clone, None, dict.fromkeys(
            ("a.md", "b.md"), ("100644", at)), [], "t")
        self.assertEqual(len(first), 64)
        new = gitobjects.make(clone, first, {"a.md": None}, [first], "t")
        self.assertEqual(gitobjects.entries(long, new), {"b.md": ("100644", at)})

    def test_what_changed_is_remembered_for_commits_only(self):
        """A branch moves, and nobody changes what is remembered."""
        first = self.git("rev-parse", "HEAD")
        one = self.note("ops", "one.md", "1")
        self.by_hand()
        second = self.git("rev-parse", "HEAD")
        gitobjects.changed(self.repo, first, second).clear()
        self.assertEqual(set(gitobjects.changed(self.repo, first, second)), {one})
        self.assertEqual(set(gitobjects.changed(self.repo, first, "HEAD")), {one})
        two = self.note("ops", "two.md", "2")
        self.by_hand()
        self.assertEqual(set(gitobjects.changed(self.repo, first, "HEAD")), {one, two})

    def test_what_changed_is_never_a_rename(self):
        head = self.git("rev-parse", "HEAD")
        self.move("teams/ops/work/list.md", "teams/ops/work/other.md")
        self.by_hand()
        rows = gitobjects.changed(self.repo, head, "HEAD")
        self.assertIsNone(rows["teams/ops/work/list.md"][1])
        self.assertIsNone(rows["teams/ops/work/other.md"][0])
        everything = gitobjects.changed(self.repo, None, "HEAD")
        self.assertEqual(set(everything), self.files())


class CompareTest(unittest.TestCase):

    def test_line_ends_of_windows_are_no_change(self):
        self.assertEqual(gitobjects.same(LIST.replace(b"\n", b"\r\n")), LIST)
        self.assertIsNone(gitobjects.same(None))

    def test_the_note_under_another_name(self):
        for text, want in ((LIST, True), (b"three\r\ntwo\r\nnew\r\none\r\n", True),
                           (b"one\ntwo\n", False), (b"", False)):
            self.assertEqual(gitobjects.carries(text, LIST), want, text)


if __name__ == "__main__":
    unittest.main()
