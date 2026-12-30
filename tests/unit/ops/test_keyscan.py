"""Owning unit file for `agentware_lib.ops.keyscan` (R-MOD-06).

No file here holds a whole key: each form is put together when the test runs.
"""

from tests._paths import REPO_ROOT
from tests.unit.ops._key_forms import FORMS, ORDINARY

import os
import random
import sys
import unittest
from unittest import mock

SCRIPTS = os.path.join(REPO_ROOT, "scripts")
if SCRIPTS not in sys.path:
    sys.path.insert(0, SCRIPTS)

import agentware_lib.ops.keyscan as keyscan  # noqa: E402


class ExactTest(unittest.TestCase):

    def test_every_form_with_its_line_and_kind(self):
        for kind, forms in FORMS.items():
            for form in forms:
                with self.subTest(kind=kind, length=len(form)):
                    text = "# A note\n\nuse %s here\n" % form
                    self.assertEqual(keyscan.scan(text.encode()), ([(3, kind)], []))

    def test_a_key_for_tests_only_may_be_one(self):
        """Stripe's own documents are full of them, so it goes and is named."""
        for front in ("sk_", "rk_"):
            text = "Use %stest_%s here\n" % (front, "4eC39HqLyjWDarjtT1zd" + "p7dc")
            self.assertEqual(keyscan.scan(text.encode()), ([], [(1, keyscan.PASSWORD)]))
        self.assertEqual(keyscan.scan(b"the prefix sk_test_ stands in front\n"), ([], []))

    def test_in_other_encodings_and_with_line_ends_of_windows(self):
        (form, *_), text = FORMS["an AWS key"], "caf\u00e9\r\nx %s\r\n"
        for how in ("utf-8", "utf-8-sig", "utf-16", "utf-16-le", "utf-16-be", "latin-1"):
            with self.subTest(how=how):
                self.assertEqual(keyscan.scan((text % form).encode(how)),
                                 ([(2, "an AWS key")], []))

    def test_beside_a_sign_of_another_script(self):
        """In UTF-16 a byte of it looks like a letter that stands right beside the key."""
        for kind, forms in FORMS.items():
            for front, back in (("\u300c", "\u300d"), ("\u3010", "\u3011"), ("\u3000", "\u3042"),
                                ("\u4e41", "\u4130")):
                text = "\u9375\n%s%s%s\r\n\u9375\n" % (front, forms[0], back)
                for how in ("utf-8", "utf-16", "utf-16-le", "utf-16-be"):
                    with self.subTest(kind=kind, front=front, how=how):
                        self.assertEqual(keyscan.scan(text.encode(how)), ([(2, kind)], []))

    def test_the_first_line_of_a_block_with_other_blanks(self):
        """From a web form or a page."""
        for form in FORMS["a private key"][:3]:
            for blank in ("+", "%20", "\u00a0", "\u202f", "\t"):
                with self.subTest(form=form, blank=blank):
                    self.assertEqual(keyscan.scan(form.replace(" ", blank).encode())[0],
                                     [(1, "a private key")])

    def test_each_line_of_a_private_key(self):
        """So a new key between the two old lines is new. What stands below is none."""
        body = ("Ab3+" * 16, "x9/Z" * 12 + "Qw==")
        for front, more in (("", ()), ("    ", ()), ("> ", ()), ("", ("", "Version: 1", ""))):
            for (block, last), end in (((form, form.replace("BEGIN", "END")), eol)
                                       for form in FORMS["a private key"] if " " in form
                                       for eol in ("\n", "\r\n")):
                lines = ["# Key", block, *more, *body, last, "", "a" * 40, *body]
                text = end.join(front + line for line in lines)
                want = [2, 3 + len(more), 4 + len(more)]
                self.assertEqual(keyscan.scan(text.encode()),
                                 ([(n, "a private key") for n in want], []), text)

    def test_each_line_of_a_private_key_in_a_program_or_a_table(self):
        """The attack of task 16: only the bare lines of the key counted."""
        block, body = FORMS["a private key"][0], ("Ab3+" * 16, "x9/Z" * 12 + "Qw==")
        for line in ('    "%s\\n"', '  "%s",', "| %s |", "%s \\", "key += '%s'", "%s\\n\\", "`%s`"):
            text = "\n".join([block, *(line % part for part in body), "", "a" * 40])
            with self.subTest(line=line):
                self.assertEqual([number for number, _ in keyscan.scan(text.encode())[0]],
                                 [1, 2, 3])

    def test_a_block_ends_where_other_words_begin(self):
        block, sign = FORMS["a private key"][0], "0123456789" * 4
        for between in ("never put one into a note", "%s\nand then" % ("Ab3+" * 16)):
            text = "a file with %s\n%s\nsee commit %s\n" % (block, between, sign)
            self.assertNotIn(text.count("\n"),
                             [number for number, _ in keyscan.scan(text.encode())[0]])

    def test_behind_an_escape_a_key_begins(self):
        r"""The attack of task 16: in `"a line\nKEY"` a letter stands before the key."""
        for kind, forms in FORMS.items():
            for front in ("a\\n", "\\r\\n", "x\\t", "\\u003d", "\\x3d", "a%3D", "a%0a", "TOKEN_", "TOKEN=3D",
                          "\\u001b[1;32m", "\x1b[0m", "\\\\n"):
                for form in forms:
                    with self.subTest(kind=kind, front=front):
                        self.assertEqual(keyscan.scan(('{"a": "%s%s"}' % (front, form)).encode()),
                                         ([(1, kind)], []))

    def test_no_way_of_writing_hides_a_key(self):
        """The attack of task 16: Markdown writes `_` as `\\_`, and the page shows the key.
        Each form, with each sign that is no letter written in another way.
        """
        ways = {"Markdown": "\\%s", "a link": "%%%02X", "a link twice": "%%25%02X",
                "a mail": "=%02X", "JSON": "\\u%04x", "a program": "\\x%02x",
                "a shell": "\\%03o", "HTML": "&#%d;", "HTML, short": "&#x%X;",
                "no width": "%s\u200b"}
        for kind, forms in FORMS.items():
            for form in forms:
                for way, write in ways.items():
                    text = "".join(sign if sign.isalnum() or sign in " +/" else write % (
                        sign if write[-2:] == "%s" or "%s" in write else ord(sign))
                        for sign in form)
                    with self.subTest(kind=kind, way=way, begins=form[:4]):
                        self.assertEqual(keyscan.scan(("a\nuse %s here\n" % text).encode()),
                                         ([(2, kind)], []))
                        self.assertEqual(keyscan.in_name(text), kind)
                        self.assertNotIn(form[-12:], keyscan.without("a/%s.md" % text))
        self.assertEqual(keyscan.scan(b"DB\\_PASSWORD=hunter2hunter2\n"),
                         ([], [(1, keyscan.PASSWORD)]))

    def test_the_lines_stay_where_they_are(self):
        """No escape makes a new line, or the wrong one would be named."""
        key = FORMS["a GitHub token"][0]
        text = "a &#10;&NewLine;\\u000a %%0A =0A \\012\n%s\n" % key
        self.assertEqual(keyscan.scan(text.encode()), ([(2, "a GitHub token")], []))

    def test_a_key_file_of_putty(self):
        text = "\n".join(["PuTTY-User-" + "Key-File-3: ssh-ed25519", "Encryption: none",
                          "Private-Lines: 1", "Ab3+" * 11])
        self.assertEqual([n for n, _ in keyscan.scan(text.encode())[0]], [1, 4])

    def test_bold_and_italics(self):
        """The attack of task 16: an underscore is a part of a word for `\\b`."""
        for kind, forms in FORMS.items():
            for form in forms:
                for text in ("__%s__", "_%s_", "%s_old", "**%s**"):
                    with self.subTest(kind=kind, text=text):
                        self.assertEqual(keyscan.scan((text % form).encode())[0], [(1, kind)])

    def test_a_name_and_how_it_is_told(self):
        for kind, forms in FORMS.items():
            if kind != "a private key":  # no file is called so
                name = "teams/ops/%s.md" % forms[0]
                self.assertEqual(keyscan.in_name(name), kind)
                self.assertEqual(keyscan.without(name), "teams/ops/[...].md")
        self.assertIsNone(keyscan.in_name("teams/ops/a-key-scan.md"))

    def test_what_is_nearly_a_key(self):
        """One sign less than the form asks for, or a longer word around it."""
        for kind in ("an AWS key", "a Google key", "an npm token"):
            form = FORMS[kind][0]
            self.assertEqual(keyscan.scan(form[:-1].encode())[0], [], kind)
            self.assertEqual(keyscan.scan(("X" + form).encode())[0], [], kind)

    def test_links_branches_and_ordinary_words(self):
        for text in ORDINARY:
            with self.subTest(text=text):
                self.assertEqual(keyscan.scan(text.encode()), ([], []))


class MaybeTest(unittest.TestCase):

    def test_what_only_may_be_a_password(self):
        for line in ("password = x", "Token: abc", "API_KEY=1",
                     "see https://ana:geheim@example.org/a",
                     "Authorization: Bearer abc", "DB_PASSWORD=x", '{"password": "x"}',
                     "aws_secret_access_key = x", "db.pwd: x", "'token': 'x'"):
            with self.subTest(line=line):
                self.assertEqual(keyscan.scan(b"one\n" + line.encode()),
                                 ([], [(2, keyscan.PASSWORD)]))

    def test_a_line_stands_in_one_of_the_two_lists(self):
        text = "password = %s\npassword = x\n" % FORMS["a GitHub token"][0]
        self.assertEqual(keyscan.scan(text.encode()),
                         ([(1, "a GitHub token")], [(2, keyscan.PASSWORD)]))

    def test_the_word_alone_is_none(self):
        for line in ("The password for the door is with ana.", "max_tokens: 5",
                     "next_token: 7", "passwordless: yes", "the word `password`"):
            self.assertEqual(keyscan.scan(line.encode()), ([], []), line)

    def test_an_endless_word_is_looked_at_in_pieces(self):
        """A picture in a note: the redaction needs minutes for a word of this length."""
        words, real = [], keyscan._transcript_redact_secrets

        def look(text):
            words.extend(text.split())
            return real(text)

        with mock.patch.object(keyscan, "_transcript_redact_secrets", look):
            for before in range(484, 504, 3):  # also across a cut
                text = "x" * before + ";password=hunter2;" + "y" * 250000
                self.assertEqual(keyscan.scan(b"one\n" + text.encode() + b"\nthree")[1],
                                 [(2, keyscan.PASSWORD)], before)
            self.assertEqual(keyscan.scan(b"x" * 250000), ([], []))
        self.assertLessEqual(max(map(len, words)), 600)


class NewLinesTest(unittest.TestCase):

    def test_only_what_was_not_there(self):
        new = keyscan.new_lines
        self.assertEqual(new(b"a\nb\nc", b"c\na"), {2})
        self.assertEqual(new(b"a\r\nb\r\n", b"a\nb\n"), set())
        self.assertEqual(new(b"a\nb", None), {1, 2})


class AnswerTest(unittest.TestCase):

    def test_the_answer_never_holds_what_was_found(self):
        random.seed(1)
        for forms in FORMS.values():
            for form in forms:
                said = repr(keyscan.scan(("password = x %s" % form).encode()))
                at = random.randrange(len(form) - 8)
                self.assertNotIn(form[at:at + 8], said)


if __name__ == "__main__":
    unittest.main()
