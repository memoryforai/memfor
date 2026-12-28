"""Owning unit file for `agentware_lib.core.say` (R-MOD-06).

Every sentence of the table is made once with awkward names (a space, a quote, a
dollar sign). A real shell then reads each suggested line back, and gets exactly
the words that were meant, and a printed line really starts our program: in bash, and
on Windows in PowerShell. No sentence names a git command that destroys work.
"""

from tests._paths import REPO_ROOT

import ast
import base64
import json
import ntpath
import os
import re
import shutil
import subprocess
import sys
import tempfile
import types
import unittest
from unittest import mock

SCRIPTS = os.path.join(REPO_ROOT, "scripts")
if SCRIPTS not in sys.path:
    sys.path.insert(0, SCRIPTS)

import agentware_lib.core.say as say  # noqa: E402
from agentware_lib.core.gitio import git_bash  # noqa: E402

BASH = git_bash() if os.name == "nt" else "bash"
ENGINE = os.path.join(REPO_ROOT, "scripts", "agentware").replace(os.sep, "/")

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
    "branches": ["main", "side"], "notes": ["a.md", "b.md", "c.md", "d.md", "e.md"],
    "upstream": "origin/trunk", "ways": ["set_address", "stay", "stay_goal"],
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
        self.assertEqual(said[-1], "        %s kb-git push --as-one" % say.program("agentware"))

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


def typed_into(powershell):
    """The lines of now are for this shell, whatever this computer has."""
    return mock.patch.object(say, "_powershell", lambda: powershell)


class SuggestTest(unittest.TestCase):

    def setUp(self):
        patch = typed_into(False)
        patch.start()
        self.addCleanup(patch.stop)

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


class PowerShellTest(unittest.TestCase):

    def test_the_words(self):
        for word, want in (
                ("ops", "ops"), ("client/ui", "client/ui"), ("--team", "--team"),
                ("D:/a/b.cmd", "D:/a/b.cmd"), ("1234567", "1234567"), ("a b", "'a b'"),
                ("", "''"), ("it's", "'it''s'"), ("\u2019 \u201a", "'\u2019\u2019 \u201a\u201a'"),
                ("$HOME", "'$HOME'"), ("`x`", "'`x`'"), ("a,b", "'a,b'"), ("@x", "'@x'"),
                ("C:\\x", "'C:\\x'"), ("-a.b", "'-a.b'"), ("-a:b", "'-a:b'"),
                ("\u00fc", "'\u00fc'"), ("x\ny", "(''+'x'+[char]0x000a+'y')"),
                ("\u200b", "(''+[char]0x200b)"),
                ("\U000e0001", "(''+[char]0xdb40+[char]0xdc01)")):
            with self.subTest(word=word), typed_into(True):
                self.assertEqual(say.quote(word), want)

    def test_our_program(self):
        for root, plain, with_cmd in (
                ("/x", "/x/scripts/memfor", "/x/scripts/memfor.cmd"),
                ("/a b", "'/a b/scripts/memfor'", "& '/a b/scripts/memfor.cmd'")):
            with mock.patch.object(say.paths, "REPO_ROOT", root):
                for powershell, want in ((False, plain), (True, with_cmd)):
                    with typed_into(powershell):
                        self.assertEqual(say.program("memfor"), want)
                        self.assertEqual(say.suggest(["memfor", "a b"]), want + " 'a b'")
        with typed_into(True):  # as it was called just now
            self.assertEqual(say.suggest(["/a b/memfor.cmd", "x"], elsewhere=False),
                             "& '/a b/memfor.cmd' x")
            self.assertEqual(say.suggest(["memfor", "x"], elsewhere=False), "memfor x")

    def test_which_shell_it_is(self):
        """PowerShell only on Windows, and only if it can start our programs there."""
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder)
        os.mkdir(os.path.join(folder, "scripts"))
        with mock.patch.object(say.paths, "REPO_ROOT", folder):
            for system, cmd, want in (("nt", False, False), ("posix", False, False),
                                      ("nt", True, True), ("posix", True, False)):
                if cmd:
                    open(os.path.join(folder, "scripts", "agentware.cmd"), "w").close()
                here = types.SimpleNamespace(name=system, path=os.path, sep=os.sep)
                with mock.patch.object(say, "os", here):
                    self.assertEqual(say._powershell(), want, (system, cmd))

    def test_a_windows_folder_is_written_with_slashes(self):
        there = types.SimpleNamespace(name="nt", path=ntpath, sep="\\")
        with mock.patch.object(say, "os", there), typed_into(False), \
                mock.patch.object(say.paths, "REPO_ROOT", "D:\\a\\memfor"):
            self.assertEqual(say.suggest(["memfor", "--team", "ops"]),
                             "D:/a/memfor/scripts/memfor --team ops")


class OnePlaceTest(unittest.TestCase):

    def test_no_other_module_builds_a_line(self):
        """A line written as text, or a path to our program put together elsewhere,
        would not run on every system, and only that system would show it.
        """
        found = []
        for folder, _, names in os.walk(os.path.join(SCRIPTS, "agentware_lib")):
            for name in sorted(names):
                path = os.path.join(folder, name)
                if name.endswith(".py") and not os.path.samefile(path, say.__file__):
                    with open(path, encoding="utf-8") as f:
                        found += ["%s:%d" % (name, n) for n in built_lines(f.read())]
        self.assertEqual(found, [])

    def test_such_a_place_is_found(self):
        for text in ('x = "type:  memfor --team ops"', 'x = f"memfor setup {n}"',
                     'x = "agentware kb-git push"',
                     'x = os.path.join(paths.REPO_ROOT, "scripts", "memfor")',
                     'x = REPO_ROOT + "/scripts/memfor"'):
            self.assertEqual(built_lines("a = 1\n" + text), [2], text)
        for text in ('"""Type memfor setup."""', 'x = say.place("memfor")',
                     'x = ("memfor", "setup")', 'x = "memfor: nothing"'):
            self.assertEqual(built_lines(text), [], text)


def built_lines(source):
    """The numbers of the lines of a module that build a line to type by themselves."""
    tree = ast.parse(source)
    texts = {id(n.value) for n in ast.walk(tree) if isinstance(n, ast.Expr)}
    out = []
    for n in ast.walk(tree):
        if isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in texts:
            if re.search(r"\bmemfor (-|setup\b)|\bagentware kb-git\b|scripts/memfor\b", n.value):
                out.append(n.lineno)
        elif isinstance(n, ast.Call) and [a.value for a in n.args if isinstance(
                a, ast.Constant)][-2:] == ["scripts", "memfor"]:
            out.append(n.lineno)
    return out


class TypedTest(unittest.TestCase):
    """A printed line is typed as it stands, and our program starts with its words."""

    WORDS = ["--team", "client/ui", "learn", "a b", "it's", "$HOME", "a,b", "-x.y", "@z",
             "--", "\u2019"]

    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)
        self.show = self.write("show.py", "import json, sys\nprint(json.dumps(sys.argv[1:]))\n")

    def write(self, name, text):
        path = os.path.join(self.tmp, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="") as f:
            f.write(text)
        os.chmod(path, 0o755)
        return path.replace(os.sep, "/")

    def engine(self, folder, cmd):
        """A stand-in for our program that says with which words it was started."""
        python = sys.executable.replace(os.sep, "/")
        self.write(folder + "/scripts/agentware",
                   "#!/bin/sh\nexec '%s' '%s' \"$@\"\n" % (python, self.show))
        if cmd:
            self.write(folder + "/scripts/agentware.cmd", '@"%s" "%s" %%*\r\n'
                       % (sys.executable, self.show))
        return mock.patch.object(say.paths, "REPO_ROOT", os.path.join(self.tmp, folder))

    def bash(self, line):
        return self.ran([BASH], os.fsencode(line + "\n"))

    def powershell(self, line):
        """Both of them, if there are two: 5.1, which is part of Windows, and 7."""
        for name in ("powershell", "pwsh"):
            if shutil.which(name):
                said = self.ran([shutil.which(name), "-NoProfile", "-NonInteractive",
                                 "-EncodedCommand", base64.b64encode(
                                     line.encode("utf-16-le")).decode("ascii")], b"")
                self.assertEqual(said, self.WORDS, (name, line))
        return said

    def ran(self, program, data):
        done = subprocess.run(program, input=data, stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE, cwd=self.tmp)
        self.assertTrue(done.stdout, done.stderr)
        return json.loads(done.stdout.decode("ascii"))

    def test_in_bash(self):
        for folder in ("plain", "an engine's $HOME"):
            with self.engine(folder, cmd=False):
                self.assertEqual(self.bash(say.suggest(["agentware"] + self.WORDS)), self.WORDS)

    def test_in_powershell(self):
        """There is one on Windows only; elsewhere the line stays the one for bash."""
        for folder in ("plain", "an engine's $HOME"):
            with self.engine(folder, cmd=True):
                line = say.suggest(["agentware"] + self.WORDS)
                if os.name != "nt":
                    self.assertEqual(self.bash(line), self.WORDS)
                    continue
                self.assertEqual(self.powershell(line), self.WORDS)
                if folder == "plain":  # without a quote both shells read the same line
                    words = ["--team", "client/ui", "kb-git", "push"]
                    self.assertEqual(self.bash(say.suggest(["agentware"] + words)), words)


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
