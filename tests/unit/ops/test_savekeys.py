"""Owning unit file for `agentware_lib.ops.savekeys` (R-MOD-06): S31, the half on this
computer. A key stays out of git, and nothing else does.
"""

import os
import unittest

from tests._fixtures import run_cli
from tests.unit.ops._gitenv_support import gitenv
from tests.unit.ops._key_forms import FORMS, ORDINARY
from tests.unit.ops._saver_support import At, SaverTestCase

import agentware_lib.ops.keyscan as keyscan  # noqa: E402
import agentware_lib.ops.savekeys as savekeys  # noqa: E402
import agentware_lib.ops.saver as saver  # noqa: E402
import agentware_lib.ops.savewaits as savewaits  # noqa: E402

KEY = FORMS["an AWS key"][0]


class KeyTestCase(SaverTestCase):

    def every_text(self):
        """All that any object of the clone holds, reachable or not."""
        ids = [row.split()[0] for row in self.git(
            "cat-file", "--batch-all-objects", "--batch-check").split("\n")
            if " blob " in row]
        return b"\n".join(gitenv.git(self.repo, "cat-file", "blob", i).stdout
                          for i in ids)

    def assertNoPart(self, text, form):
        for at in range(len(form) - 7):
            self.assertNotIn(form[at:at + 8], text)


class KeyStaysOutTest(KeyTestCase):

    def test_a_key_stays_out_of_git(self):
        for number, (kind, forms) in enumerate(FORMS.items()):
            for form in forms:
                with self.subTest(kind=kind, length=len(form)):
                    text = "# A\n\n%s\n" % form
                    key = self.note("ops", "key.md", text)
                    good = self.note("ops", "good%d.md" % number, form[:2] + "\n")
                    answer = self.save("ops", key)
                    self.assertEqual(
                        (answer.state, answer.failed), ("folder", False))
                    self.assertEqual(
                        self.told(answer), "memfor: written: teams/ops/work/key.md. Not in "
                        "git: line 3 looks like a key (%s). Take it out, then the next "
                        "save takes the note along. If it is a real one, change it too."
                        % kind)
                    self.assertNoPart(self.told(answer).replace(kind, ""), form)
                    self.assertEqual(self.read(key), text.encode())
                    self.assertNotIn(key, self.files())
                    self.assertIn(good, self.files())
                    self.assertNotIn(form.encode(), self.every_text())
        self.note("ops", "key.md", "# A\n\n")
        self.assertSaved(self.save("ops"), "teams/ops/work/key.md")

    def test_a_large_file_and_one_in_utf_16(self):
        large = self.note("ops", "large.md", "a line\n" * 29000 + KEY)
        wide = self.note("ops", "wide.md", ("one\r\n%s\r\n" % KEY).encode("utf-16"))
        said = self.told(self.save("ops"))
        self.assertIn("%s. Not in git: line 29001 looks" % large, said)
        self.assertIn("%s. Not in git: line 2 looks" % wide, said)
        self.assertFalse({large, wide} & self.files())

    def test_links_and_branches_are_ordinary_notes(self):
        self.assertSaved(self.save("ops", self.note("ops", "a.md", "\n".join(ORDINARY))),
                         "teams/ops/work/a.md")

    def test_a_new_private_key_between_two_old_lines(self):
        block = FORMS["a private key"][0]
        text = "# How to\n%s\n%s\n" + block.replace("BEGIN", "END") + "\n"
        name = self.note("ops", "key.md", text % (block, "Old+" * 16))
        self.by_hand("a colleague")
        self.note("ops", "key.md", text % (block, "New+" * 16))
        answer = self.save("ops", name)
        self.assertEqual(answer.notes[0], ("looks like a key", dict(
            file=name, line=3, what="a private key")))
        self.assertNotIn(b"New+", self.text(name))
        self.note("ops", "key.md", "more\n" + text % (block, "Old+" * 16))
        self.assertSaved(self.save("ops", name), name)

    def test_an_old_key_stops_nobody(self):
        note = self.note("ops", "old.md", "one\n%s\n" % KEY)
        self.by_hand("somebody has not looked")
        self.note("ops", "old.md", "one\n%s\ntwo\n" % KEY)
        self.assertSaved(self.save("ops"), note)
        self.move(note, "teams/ops/work/new.md")
        answer = self.save("ops")
        self.assertIn("line 2 looks like a key", self.told(answer))
        self.assertIn(note, self.files(), "its text lies only in a file that stays out")

    def test_the_text_that_was_looked_at_is_the_text_in_git(self):
        """An editor writes at the last moment: `git commit` reads the file once more."""
        note, other = self.note("ops", "n.md", "fine\n"), self.note("ops", "o.md")
        with At(lambda: self.note("ops", "n.md", KEY), before=lambda w: "commit" in w):
            answer = self.save("ops")
        self.assertIn("n.md. Not in git: line 1 looks like a key", self.told(answer))
        self.assertNotIn(note, self.files())
        self.assertIn(other, self.files())
        self.assertEqual(self.count(), 2)
        self.assertEqual(self.git("status", "--porcelain"), "?? " + note)

    def test_the_time_of_a_file_says_nothing(self):
        """The attack of task 16: written again within one tick of the clock, with the
        same length, the file looked as if nobody had touched it."""
        note = self.note("ops", "n.md", "x" * len(KEY))
        was = os.stat(self.path(note))

        def write():
            with open(self.path(note), "r+") as f:
                f.write(KEY)
            os.utime(self.path(note), ns=(was.st_atime_ns, was.st_mtime_ns))
        with At(write, before=lambda w: "add" in w):
            answer = self.save("ops")
        self.assertIn("n.md. Not in git: line 1 looks like a key", self.told(answer))
        self.assertNotIn(note, self.files())

    def test_a_file_that_is_called_like_a_key(self):
        note, good = self.note("ops", KEY + ".md"), self.note("ops", "good.md")
        answer = self.save("ops")
        self.assertIn("left out: teams/ops/work/[...].md: its name looks like a key (an AWS key)",
                      self.told(answer))
        self.assertNoPart(self.told(answer), KEY)
        self.assertFalse(answer.failed)
        self.assertEqual({note, good} & self.files(), {good})
        self.by_hand("somebody has not looked")
        self.note("ops", KEY + ".md", "more\n")
        self.assertSaved(self.save("ops"), note)

    def test_written_at_the_last_moment_without_a_key(self):
        note = self.note("ops", "n.md", "fine\n")
        with At(lambda: self.note("ops", "n.md", "better\n"),
                before=lambda w: "commit" in w):
            self.assertSaved(self.save("ops"), note)

    def test_only_a_file_with_a_key_at_the_last_moment(self):
        before = self.git("rev-parse", "HEAD")
        self.note("ops", "n.md", "fine\n")
        with At(lambda: self.note("ops", "n.md", KEY), before=lambda w: "commit" in w):
            answer = self.save("ops")
        self.assertFalse(answer.new)
        self.assertEqual(self.git("rev-parse", "HEAD"), before)

    def test_a_hook_that_looks_too_agrees(self):
        hook = os.path.join(self.repo, ".git", "hooks", "pre-commit")
        os.makedirs(os.path.dirname(hook), exist_ok=True)
        with open(hook, "w", newline="\n") as f:
            f.write("#!/bin/sh\nif git diff --cached | grep -q '%s[0-9A-Z]'; then\n"
                    "  echo refused >&2; exit 1\nfi\n" % KEY[:4])
        os.chmod(hook, 0o755)
        self.note("ops", "key.md", KEY)
        good = self.note("ops", "good.md")
        answer = self.save("ops")
        self.assertEqual([s for s, _ in answer.notes], ["looks like a key"])
        self.assertIn(good, self.files())

    def test_the_status_names_it_until_it_is_gone(self):
        self.note("ops", "key.md", "\n" + KEY)
        self.note("ops", "good.md")
        for _ in range(2):
            target = self.path("teams/ops")
            code, out, err = run_cli(["kb-git", "status", "--path", target], target)
            self.assertEqual(code, 0)
            self.assertIn("key.md. Not in git: line 2 looks like a key (an AWS key)", err)
            self.assertNoPart(out + err, KEY)
            self.save("ops")
        self.note("ops", "key.md", "gone\n")
        self.assertEqual(savewaits.keys_waiting(self.repo, "ops"), [])

    def test_nothing_is_asked_for_a_folder_without_git(self):
        self.assertEqual(savewaits.keys_waiting(self.home, None), [])


class CommitsTest(KeyTestCase):
    """What a person has committed by hand, before it is sent."""

    LIST = "teams/ops/work/list.md"

    def merge(self, his, mine, both):
        """Two changes of one line, and what somebody types to end the conflict."""
        start = self.git("rev-parse", "HEAD")
        out = []
        for text, branch in ((his, "his"), (mine, "main")):
            self.git("switch", "-q", "-C", branch, start)
            self.put(self.LIST, text)
            self.by_hand()
            out.append(self.git("rev-parse", "HEAD"))
        gitenv.git(self.repo, "merge", "-q", "his", ok=False)
        self.put(self.LIST, both)
        self.by_hand()
        self.assertEqual(len(self.git("rev-parse", "HEAD^@").split()), 2)
        return out[0]

    def found(self, up):
        return savekeys.in_commits(self.clone, "HEAD", up)

    def test_a_key_typed_into_a_merge(self):
        up = self.merge("his\n", "mine\n", "both\n" + KEY)
        found = self.found(up)
        self.assertEqual(found, ("a key waits", dict(
            file=self.LIST, line=2, what="an AWS key")))
        self.put(self.LIST, "both\n")
        self.by_hand()
        self.assertEqual(self.found(up), found, "a later commit does not take it back")

    def test_a_key_of_one_side_is_not_new_in_a_merge(self):
        """A colleague's is on the server already, and stops nobody."""
        self.assertIsNone(self.found(self.merge(KEY, "mine\n", "mine\n" + KEY)))
        self.assertIsNone(self.found(self.merge(KEY, "mine\n", "more\nmine\n" + KEY)))

    def test_a_new_file_and_an_ordinary_commit(self):
        up = self.git("rev-parse", "HEAD")
        self.assertIsNone(self.found(up))
        name = self.note("ops", "new.md", "a\nb\n" + KEY)
        self.by_hand()
        self.assertEqual(self.found(up)[1], dict(file=name, line=3, what="an AWS key"))

    def test_a_key_in_the_message(self):
        """The attack of task 16: a message goes to everybody too."""
        up = self.git("rev-parse", "HEAD")
        self.note("ops", "new.md")
        self.by_hand("a new one\n\nit is __%s__" % KEY)
        commit = self.git("rev-parse", "--short", "HEAD")
        self.note("ops", "more.md")
        self.by_hand()
        self.assertEqual(self.found(up), ("a key waits, a message", dict(
            commit=commit, line=3, what="an AWS key")))
        self.assertIsNone(self.found(self.git("rev-parse", "HEAD^")))

    def test_a_key_as_the_name_of_a_file(self):
        up = self.git("rev-parse", "HEAD")
        self.note("ops", KEY + ".md")
        self.by_hand()
        self.assertEqual(self.found(up), ("a key waits, a name", dict(
            file="teams/ops/work/[...].md", what="an AWS key")))
        up = self.git("rev-parse", "HEAD")
        self.note("ops", KEY + ".md", "more\n")
        self.by_hand()
        self.assertIsNone(self.found(up), "an old name stops nobody")


class NotMeantTest(KeyTestCase):

    def test_what_nobody_means_who_names_a_folder(self):
        texts = {".env": "A=1\n", "a/.hidden/b.md": "b\n", "key.md": KEY,
                 "word.md": "password = x\n", "good.md": "good\n", "a/good.md": "good\n"}
        for name, text in texts.items():
            self.put(name, text)
        self.assertEqual(savekeys.not_meant(self.repo, sorted(texts)),
                         [".env", "a/.hidden/b.md", "key.md", "word.md"])


class PasswordTest(KeyTestCase):

    def test_what_may_be_a_password_goes_and_is_named_once(self):
        one = self.note("ops", "one.md", "a\npassword = x\n")
        answer = self.save("ops", one)
        self.assertEqual((answer.state, self.told(answer)), (
            "here", "memfor: maybe a password: teams/ops/work/one.md, line 2. If it is one, "
                    "change it and take it out."))
        self.assertEqual(self.text(one), self.read(one))
        self.note("ops", "one.md", "a\npassword = x\nmore\n")
        self.assertSaved(self.save("ops"), one)
        self.assertSaved(self.save("ops", self.note("ops", "copy.md",
                                                    "a\npassword = x\n")))
        with open(self.clone.memfor + savekeys._NAMED, encoding="utf-8") as f:
            self.assertNotIn("password =", f.read())

    def test_a_list_that_is_broken_is_empty(self):
        os.makedirs(self.clone.memfor, exist_ok=True)
        for number, text in enumerate(("{", "3")):
            with open(self.clone.memfor + savekeys._NAMED, "w", encoding="utf-8") as f:
                f.write(text)
            self.note("ops", "n.md", "password = %d\n" % number)
            self.assertIn("maybe a password", self.told(self.save("ops")))


class CostTest(KeyTestCase):

    def test_git_is_asked_nothing_as_long_as_nothing_is_found(self):
        files = [self.note("ops", "%d.md" % i, "note %d\n" % i) for i in range(300)]
        asked = []
        with At(lambda: None, before=asked.append):
            savekeys.look(self.clone, files)
        self.assertEqual(asked, [])

    def test_a_deletion_is_no_file_that_was_written_again(self):
        look = savekeys.look(self.clone, [self.note("ops", "n.md"), "teams/ops/work/gone.md"])
        asked = []
        with At(lambda: None, before=asked.append):
            self.assertEqual(look.again([
                ("teams/ops/work/gone.md", ("100644", "1" * 40), None)]), set())
        self.assertEqual(asked, [])
        self.assertEqual(keyscan.scan(b""), ([], []))


if __name__ == "__main__":
    unittest.main()
