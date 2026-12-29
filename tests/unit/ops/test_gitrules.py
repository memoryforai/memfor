"""Owning unit file for `agentware_lib.ops.gitrules` (R-MOD-06).

git itself is the judge: a line, written so that it holds from the top, has to say the same
of each file as the line in its own folder.
"""

import os
import unittest

from tests.unit.ops._gitenv_support import GitTestCase, gitenv

import agentware_lib.ops.gitrules as gitrules  # noqa: E402

FILES = ["a.md", "private/a.md", "x/private/b.md", "x/a.md", "x/y/a.md", "#h/a", "!no/a.md",
         "a b/c.md", "x/deep/private/c.md", "log/a.log", "x/log/k.log", "x/#c.md", "x/ a.md"]
LINES = ["private/", "/private", "/private/", "a.md", "/a.md", "y/a.md", "y/*", "**/a.md",
         "x/**", "*.log\n!k.log", "\\#h/", "\\!no", "a\\ b/", "a b/", "# a.md", "", "  ",
         "a.md  ", "*\n!*/\n!*.md", "private/\r", "!a.md", "deep/private/", "[ax].md", "/",
         "\ufeffprivate/"]
FOLDERS = ["", "x/", "o*[s] a/q/", "\u00e9/"]


class LineTest(GitTestCase):

    def files(self, folder):
        for name in FILES:
            os.makedirs(os.path.dirname(os.path.join(self.repo, folder + name)), exist_ok=True)
            with open(os.path.join(self.repo, folder + name), "w") as f:
                f.write("x")
        return [folder + name for name in FILES]

    def rules(self, name, folder, text):
        with open(os.path.join(self.repo, folder + name), "w", newline="",
                  encoding="utf-8") as f:
            f.write(text)

    def test_a_line_of_an_ignore_file(self):
        for folder in FOLDERS[:2] + (FOLDERS[2:] if os.name != "nt" else FOLDERS[3:]):
            files = self.files(folder)
            for text in LINES:
                with self.subTest(folder=folder, text=text):
                    self.rules(gitrules.IGNORE, folder, text + "\n")
                    want = set(gitenv.names(
                        self.repo, "check-ignore", "--no-index", "-z", "--stdin",
                        inp=gitenv.feed(files), ok=False))
                    lines = gitrules.ignoring((text + "\n").encode(), folder)
                    self.assertEqual(gitrules.ignored(self.clone, lines, files), want, lines)
            self.rules(gitrules.IGNORE, folder, "")

    def test_a_line_that_gives_a_filter(self):
        lines = ["*.md filter=vault", "/a.md filter=vault", "private/** filter=vault",
                 "\"a b/*\" filter=vault", "*.md filter=vault\n*.md -filter",
                 "  a.md\tfilter=vault text", "# a.md filter=vault", "private/a.md !filter",
                 "*.md filter=vault\r", "\ufeff*.md filter=vault"]
        for folder in FOLDERS[:2] + (FOLDERS[2:] if os.name != "nt" else FOLDERS[3:]):
            files = self.files(folder)
            for text in lines:
                with self.subTest(folder=folder, text=text):
                    self.rules(gitrules.ATTRIBUTES, folder, text + "\n")
                    want = gitrules.filters_now(self.clone, files)
                    given = gitrules.giving((text + "\n").encode(), folder)
                    self.assertEqual(gitrules.filtered(self.clone, given, files), want, given)
            self.rules(gitrules.ATTRIBUTES, folder, "")

    def test_a_word_for_several_attributes(self):
        given = gitrules.giving(b"[attr]secret filter=vault\n*.md secret\n", "")
        self.assertEqual(gitrules.filtered(self.clone, given, ["x/a.md", "b"]),
                         {"x/a.md": "vault"})
        # git takes such a word only from the list at the top.
        self.assertEqual(list(gitrules.giving(b"[attr]secret filter=vault\n", "x/")), [])

    def test_an_empty_name_of_a_filter_is_none(self):
        """And it does not move the answers for the files behind it."""
        lines = ["a.md filter=", "b.md filter=vault"]
        self.assertEqual(gitrules.filtered(self.clone, lines, ["a.md", "b.md", "c.md"]),
                         {"b.md": "vault"})
        self.rules(gitrules.ATTRIBUTES, "", "\n".join(lines) + "\n")
        self.assertEqual(gitrules.filters_now(self.clone, ["a.md", "b.md", "c.md"]),
                         {"b.md": "vault"})

    def test_several_lists_in_one_question(self):
        """Each one alone and in its own order: no line of one ends a line of another."""
        with open(self.clone.common + "/info/exclude", "w") as f:
            f.write("own.md\n")
        lists = [["/a.md", "!/a.md"], ["!/a.md", "/a.md"], [], ["/**/b/"], ["!/own.md"]]
        self.assertEqual(gitrules.deciding(self.clone, lists, ["a.md", "x/b/c", "own.md"]), [
            {"own.md": None}, {"a.md": 1, "own.md": None}, {}, {"x/b/c": 0, "own.md": None},
            {}])

    def test_a_name_means_only_this_name(self):
        # On Windows `\` stands between two folders, so no name holds one.
        for name in ("a.md", "x/[a]*.md", "x/a b ", "!a", "#a", "a\nb") + (
                () if os.name == "nt" else ("x/a\\b",)):
            with self.subTest(name=name):
                line = "/" + gitrules.literal(name)
                self.assertEqual(gitrules.ignored(
                    self.clone, [line], [name, "x/a.md", "y/" + name]), {name})

    def test_the_new_name_of_a_folder(self):
        names = {"teams/ops/": "teams/platform/", "teams/a b/": "teams/c d/"}
        for line, want in (
                ("/teams/ops/private/", "/teams/platform/private/"),
                ("!/teams/ops/**/x", "!/teams/platform/**/x"),
                ('"/teams/ops/**" filter=v', '"/teams/platform/**" filter=v'),
                ("/teams/a\\ b/x", "/teams/c\\ d/x"),
                ('"/teams/a\\\\ b/x" -filter', '"/teams/c\\\\ d/x" -filter'),
                ("/**/private/", None), ("/teams/opsx/a", None), ("[attr]a b", None)):
            with self.subTest(line=line):
                self.assertEqual(gitrules.renamed(line, names), want)

    def test_the_lists_of_the_clone_go_after_the_given_lines(self):
        """So a line with `!` that a colleague sends can end what the person's own list
        keeps, as it does in the folder.
        """
        with open(self.clone.common + "/info/exclude", "w") as f:
            f.write("private/\n")
        ask = ["private/a.md"]
        self.assertEqual(gitrules.ignored(self.clone, ["/x"], ask), set(ask))
        self.assertEqual(gitrules.ignored(self.clone, ["!/**/private/"], ask), set())

    def test_no_line_and_no_file_need_no_answer(self):
        self.assertEqual(gitrules.ignored(self.clone, [], ["a"]), set())
        self.assertEqual(gitrules.filtered(self.clone, ["a filter=x"], []), {})


if __name__ == "__main__":
    unittest.main()
