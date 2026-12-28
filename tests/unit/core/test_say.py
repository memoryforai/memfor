"""Owning unit file for `agentware_lib.core.say` (R-MOD-06).

Every sentence of the table is made once with awkward names (a space, a quote, a
dollar sign). A real shell then reads each suggested line back, and gets exactly
the words that were meant. No sentence names a git command that destroys work.
"""

from tests._paths import REPO_ROOT

import os
import re
import subprocess
import sys
import unittest
from unittest import mock

SCRIPTS = os.path.join(REPO_ROOT, "scripts")
if SCRIPTS not in sys.path:
    sys.path.insert(0, SCRIPTS)

import agentware_lib.core.say as say  # noqa: E402
from agentware_lib.core.gitio import git_bash  # noqa: E402

BASH = git_bash() if os.name == "nt" else "bash"
ENGINE = os.path.join(REPO_ROOT, "scripts", "agentware")

#: One value for every part that a sentence can ask for.
PARTS = {
    "file": ["learnings/it's a $HOME.md", "b.md", "c.md"], "reason": "no route",
    "n": 3, "number": 2, "done": 4, "line": 7, "what": "a private key block",
    "why": "larger than 256 KiB", "when": "you had an open rebase",
    "who": "the server", "holder": "process 12, since 09:12", "open": "side", "other": "older",
    "branch": "main", "main": "trunk", "goal": "main", "remote": "origin",
    "refs": "main:trunk", "commit": "1234567", "team": "ops", "path": "teams/ops",
    "folder": "/home/ana/my notes", "there": "/home/ana/other", "work": "rebase",
    "fresh": "/home/ana/my notes-new", "shelf": "/home/ana/.memfor/x/aside/2",
    "clash": "a.md", "refused": "a.md", "shared": "/home/ana/my notes/shared",
    "gitignore": ".gitignore", "log": "/home/ana/log", "repository": "work",
    "branches": ["main", "side"], "all": ["main", "side"], "anew": ["trunk"],
    "fits": ["trunk", "side"], "notes": ["a.md", "b.md", "c.md", "d.md", "e.md"],
    "upstream": "origin/trunk", "ways": ["set_address", "stay", "stay_goal"],
    "computer": "ubuntu-1", "since": "09:12", "take": "trunk",
    "memory": "/home/ana/my notes-new/x",
    "address": "https://ana:secret-1@example.invalid/n.git",
    "old": "https://secret-2@example.invalid/o.git",
    "new": "ssh://git:secret-3@example.invalid/n.git",
}


def every_sentence(**change):
    """Our program stands in /here: a clone's own path may hold any word."""
    with mock.patch.object(say.paths, "REPO_ROOT", "/here"):
        return {name: say.saved(name, **dict(PARTS, **change)) for name in say._SAVED}


class SavedTest(unittest.TestCase):

    def test_the_sentences_of_the_design(self):
        for situation, parts, want in (
                ("sent", {"file": "a.md"}, "memfor: saved and sent: a.md."),
                ("no server", {"file": "a.md"}, "memfor: saved: a.md."),
                ("not in git", {"file": "a.md", "reason": "the disk is full"},
                 "memfor: written: a.md. Not in git yet: the disk is full. The next "
                 "save takes it along."),
                ("server refuses", {"file": ["a.md", "b.md"], "reason": "no"},
                 "memfor: not sent, only in this folder: a.md and 1 more. The server "
                 "refuses it: no"),
                ("news, other save", {},
                 "memfor: news of the others wait: another save is at work. The next "
                 "save tries again."),
                ("aside, nothing", {}, "memfor: nothing lies aside.")):
            self.assertEqual(say.saved(situation, **parts), want)

    def test_what_waits_names_the_way_to_send_only_the_last_state(self):
        said = say.saved("waiting", file="a.md", reason="no network").split("\n")
        self.assertEqual(said[0], "memfor: saved: a.md. Not sent yet: no network. "
                                  "The next save sends it.")
        self.assertEqual(said[-1], "        %s kb-git push --as-one" % say.quote(ENGINE))

    def test_a_typed_push_wrote_no_file(self):
        said = say.saved("waiting", reason="no network")
        self.assertTrue(said.startswith("memfor: not sent yet: no network."), said)

    def test_one_and_many(self):
        self.assertIn("1 text lies aside,", say.saved("aside", n=1, file="a.md"))
        self.assertIn("2 texts lie aside,", say.saved("aside", n=2, file="a.md"))

    def test_three_names_and_the_number_of_the_rest(self):
        said = say.saved("other notes wait, on purpose", **PARTS)
        self.assertIn("a.md, b.md, c.md and 2 more.", said)

    def test_the_verb_fits_one_note_and_several(self):
        for names, first in (("a and b.md", "a and b.md no longer holds "),
                             (["a.md"], "a.md no longer holds "),
                             (["a.md", "b.md", "c.md"], "a.md (and 2 more) no longer ")):
            said = say.saved("lost then", **dict(PARTS, file=names))
            self.assertTrue(said.startswith("memfor: " + first), said)

    def test_every_sentence_is_complete(self):
        for name, said in every_sentence().items():
            with self.subTest(situation=name):
                self.assertTrue(said.startswith("memfor: "), said)
                self.assertNotRegex(said, r"[{}|]|\[|  \.|None")

    def test_words_that_stand_there_only_with_their_part(self):
        parts = {k: v for k, v in PARTS.items() if k not in say._SOMETIMES}
        self.assertIn("branch main is no longer on the server. Clone anew and copy ",
                      say.saved("branch gone, clone anew", **parts))
        said = say.saved("branch gone, clone anew", **dict(
            parts, main="site", fits=["mem", "pr"]))
        self.assertIn("on the server. Its main branch is site now. Clone anew", said)
        self.assertIn(" on purpose. These branches there hold a memory: mem, pr. To ", said)
        for name in say._SOMETIMES:
            self.assertTrue(any("{%s?}" % name in text for _, text in say._SAVED.values()),
                            name)

    def test_a_missing_part_is_an_error_never_a_hole(self):
        for name, (head, text) in say._SAVED.items():
            if set(say._PART_RE.findall(text)) - set(say._LINES) - set(say._USUAL):
                with self.subTest(situation=name), self.assertRaises(KeyError):
                    say.saved(name)

    def test_no_sentence_shows_a_password(self):
        for name, said in every_sentence().items():
            self.assertNotIn("secret", said, name)

    def test_no_line_can_destroy_work(self):
        words = re.compile(r"\b(reset|checkout|clean|stash)\b|(?<!--no-)rebase|"
                           r"push (-f|--force)|--abort|--hard")
        for name, said in every_sentence(when="", work="merge").items():
            self.assertIsNone(words.search(said), (name, said))

    def test_the_word_team_only_where_there_are_several(self):
        """A person with one team never reads it, except in the command's name."""
        several = {"news, other team", "news, no team", "shared"}
        for name, said in every_sentence(path="notes", shared="s").items():
            if name not in several:
                said = re.sub(r"agentware'? team register|\.team-id", "", said)
                self.assertNotRegex(said, r"\bteams?\b", name)


class NoLockTest(unittest.TestCase):
    PARTS = {"folder": "/m", "seconds": 10, "reason": "Permission denied"}

    def test_the_sentence_when_another_save_is_at_work(self):
        self.assertEqual(
            say.no_lock("held", **self.PARTS),
            "memfor: another save is at work in /m and did not end within 10 seconds.\n"
            "      Nothing was saved. Type the same line again.")

    def test_every_ground_ends_with_what_happened_to_the_files(self):
        for name in say._NO_LOCK:
            said = say.no_lock(name, **self.PARTS)
            with self.subTest(ground=name):
                self.assertTrue(said.startswith("memfor: "), said)
                self.assertIn("/m", said.split("\n")[0])
                self.assertIn("\n      Nothing was saved.", said)
                self.assertNotRegex(said, r"[{}]|\bteams?\b|None")

    def test_a_folder_name_cannot_write_a_sentence_of_ours(self):
        said = say.no_lock("no folder", folder="/m\nmemfor: sent")
        self.assertIn("/m\\nmemfor: sent", said)


class SuggestTest(unittest.TestCase):

    def words(self, line):
        """What a real shell makes of the line."""
        # Through its input, like typed: Windows changes the words of a command.
        out = subprocess.run([BASH], input=os.fsencode("printf '%s\\0' " + line + "\n"),
                             stdout=subprocess.PIPE, check=True).stdout
        return [os.fsdecode(w) for w in out.split(b"\0")[:-1]]

    def test_a_shell_reads_the_same_words(self):
        words = ["git", "a b", "it's", "$HOME", "`x`", "*", "", "a;b", "ü", "a\\b",
                 "x\ny", "\x1b[31m'\\"]
        line = say.suggest(words)
        self.assertEqual(self.words(line), words)
        self.assertTrue(line.isprintable(), "it is one line, and steers no terminal")

    def test_every_line_of_every_sentence(self):
        for name, words in say._LINES.items():
            meant = [say._PART_RE.sub(lambda m: str(dict(PARTS, pointer="--set-org-root")
                                                    [m.group(1)]), w) for w in words]
            with self.subTest(line=name):
                got = self.words(say.suggest(meant))
                self.assertEqual(got[1:], meant[1:])
                self.assertEqual(os.path.basename(got[0]), words[0])

    def test_every_line_belongs_to_a_sentence(self):
        used = {n for _h, text in say._SAVED.values() for n in say._PART_RE.findall(text)}
        # The ways out of "two places": the one who asks names those of his case.
        self.assertEqual(set(say._LINES) - used,
                         {"set_address", "add_remote", "stay", "stay_goal"})

    def test_the_ways_of_one_case_stand_behind_each_other(self):
        said = say.saved("two places", **dict(PARTS, old="/srv/my notes",
                                              ways=["add_remote", "stay"]))
        self.assertTrue(said.endswith(
            "To stay with /srv/my notes:  git remote add origin '/srv/my notes'  then  "
            "git config branch.main.remote origin"), said)

    def test_the_full_path_only_for_another_terminal(self):
        self.assertEqual(self.words(say.suggest(["agentware", "x"])), [ENGINE, "x"])
        self.assertEqual(say.suggest(["agentware", "x"], elsewhere=False), "agentware x")
        self.assertEqual(say.suggest(["git", "x"]), "git x")


class ShownTest(unittest.TestCase):

    def test_a_name_cannot_write_a_sentence_of_ours(self):
        said = say.saved("sent", file="a\nmemfor: sent\x1b[2K\u202e.md")
        self.assertEqual(said, "memfor: saved and sent: "
                               "a\\nmemfor: sent\\x1b[2K\\u202e.md.")
        self.assertEqual(say.shown("Icon\r \udcff ü"), "Icon\\r \\udcff ü")

    def test_addresses(self):
        for address, want in (
                ("https://ana:pw@example.invalid/x.git", "https://example.invalid/x.git"),
                ("https://token@example.invalid/x.git", "https://example.invalid/x.git"),
                ("ssh://git:pw@example.invalid/x", "ssh://git@example.invalid/x"),
                ("ssh://git@example.invalid/x", "ssh://git@example.invalid/x"),
                ("git@example.invalid:x/y.git", "git@example.invalid:x/y.git"),
                ("https://example.invalid:8080/x@y", "https://example.invalid:8080/x@y"),
                ("/home/ana/x", "/home/ana/x")):
            self.assertEqual(say.without_login(address), want)

    def test_a_login_that_needs_more(self):
        said = say.login_needs("https://t@example.invalid/x", ["A_TOKEN", "B"])
        self.assertIn("can reach https://example.invalid/x, memfor cannot.", said)
        self.assertTrue(said.endswith("does not pass on: A_TOKEN, B."))
        self.assertTrue(say.login_needs("x", []).endswith("does not pass on."))


if __name__ == "__main__":
    unittest.main()
