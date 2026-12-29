"""Owning unit file for `agentware_lib.core.typedline` (R-MOD-06).

A real shell reads a line back, and gets exactly the words that were meant; and a printed
line really starts our program: in bash, and on Windows in PowerShell. No other module of
memfor builds such a line. The lines of the sentences: `test_say.py`.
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

import agentware_lib.core.typedline as typedline  # noqa: E402
from agentware_lib.core.gitio import git_bash  # noqa: E402

BASH = git_bash() if os.name == "nt" else "bash"
ENGINE = os.path.join(REPO_ROOT, "scripts", "agentware").replace(os.sep, "/")


def typed_into(powershell):
    """The lines of now are for this shell, whatever this computer has."""
    return mock.patch.object(typedline, "_powershell", lambda: powershell)


def read_back(line):
    """What a real shell makes of the line."""
    # Through its input, like typed: Windows changes the words of a command.
    out = subprocess.run([BASH], input=os.fsencode("printf '%s\\0' " + line + "\n"),
                         stdout=subprocess.PIPE, check=True).stdout
    return [os.fsdecode(w) for w in out.split(b"\0")[:-1]]


class SuggestTest(unittest.TestCase):

    def setUp(self):
        patch = typed_into(False)
        patch.start()
        self.addCleanup(patch.stop)

    def test_a_shell_reads_the_same_words(self):
        words = ["git", "a b", "it's", "$HOME", "`x`", "*", "", "a;b", "ü", "a\\b",
                 "x\ny", "\x1b[31m'\\"]
        line = typedline.suggest(words)
        self.assertEqual(read_back(line), words)
        self.assertTrue(line.isprintable(), "it is one line, and steers no terminal")

    def test_the_full_path_only_for_another_terminal(self):
        self.assertEqual(read_back(typedline.suggest(["agentware", "x"])), [ENGINE, "x"])
        self.assertEqual(typedline.suggest(["agentware", "x"], elsewhere=False), "agentware x")
        self.assertEqual(typedline.suggest(["git", "x"]), "git x")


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
                self.assertEqual(typedline.quote(word), want)

    def test_our_program(self):
        for root, plain, with_cmd in (
                ("/x", "/x/scripts/memfor", "/x/scripts/memfor.cmd"),
                ("/a b", "'/a b/scripts/memfor'", "& '/a b/scripts/memfor.cmd'")):
            with mock.patch.object(typedline.paths, "REPO_ROOT", root):
                for powershell, want in ((False, plain), (True, with_cmd)):
                    with typed_into(powershell):
                        self.assertEqual(typedline.program("memfor"), want)
                        self.assertEqual(typedline.suggest(["memfor", "a b"]), want + " 'a b'")
        with typed_into(True):  # as it was called just now
            self.assertEqual(typedline.suggest(["/a b/memfor.cmd", "x"], elsewhere=False),
                             "& '/a b/memfor.cmd' x")
            self.assertEqual(typedline.suggest(["memfor", "x"], elsewhere=False), "memfor x")

    def test_which_shell_it_is(self):
        """PowerShell only on Windows, and only if it can start our programs there."""
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder)
        os.mkdir(os.path.join(folder, "scripts"))
        with mock.patch.object(typedline.paths, "REPO_ROOT", folder):
            for system, cmd, want in (("nt", False, False), ("posix", False, False),
                                      ("nt", True, True), ("posix", True, False)):
                if cmd:
                    open(os.path.join(folder, "scripts", "agentware.cmd"), "w").close()
                here = types.SimpleNamespace(name=system, path=os.path, sep=os.sep)
                with mock.patch.object(typedline, "os", here):
                    self.assertEqual(typedline._powershell(), want, (system, cmd))

    def test_a_windows_folder_is_written_with_slashes(self):
        there = types.SimpleNamespace(name="nt", path=ntpath, sep="\\")
        with mock.patch.object(typedline, "os", there), typed_into(False), \
                mock.patch.object(typedline.paths, "REPO_ROOT", "D:\\a\\memfor"):
            self.assertEqual(typedline.suggest(["memfor", "--team", "ops"]),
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
                if name.endswith(".py") and not os.path.samefile(path, typedline.__file__):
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
        return mock.patch.object(typedline.paths, "REPO_ROOT", os.path.join(self.tmp, folder))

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
                self.assertEqual(self.bash(typedline.suggest(["agentware"] + self.WORDS)), self.WORDS)

    def test_in_git_bash(self):
        """The line of PowerShell begins with `&` if the folder of memfor has a blank in
        its name. A chat has no person in Git Bash beside it."""
        typed = ["agentware"] + self.WORDS
        bash = mock.patch.dict(typedline.sys._xoptions, memfor="bash")
        with self.engine("an engine's $HOME", cmd=True), typed_into(True), bash, \
                mock.patch.dict(os.environ):
            for mark in ("MEMFOR_START", *typedline.personterminal.CHAT_MARKS):
                os.environ.pop(mark, None)
            self.assertEqual(self.bash(typedline.suggest(typed)), self.WORDS)
            for mark in ("MEMFOR_START", *typedline.personterminal.CHAT_MARKS):
                with mock.patch.dict(os.environ, {mark: "x"}):
                    self.assertTrue(typedline.suggest(typed).startswith("& '"), mark)
            with mock.patch.object(typedline.paths, "REPO_ROOT", "D:/a"):
                self.assertEqual(typedline.suggest(["memfor", "setup"]),
                                 "D:/a/scripts/memfor.cmd setup", "both shells read this one")

    def test_in_powershell(self):
        """There is one on Windows only; elsewhere the line stays the one for bash."""
        for folder in ("plain", "an engine's $HOME"):
            with self.engine(folder, cmd=True):
                line = typedline.suggest(["agentware"] + self.WORDS)
                if os.name != "nt":
                    self.assertEqual(self.bash(line), self.WORDS)
                    continue
                self.assertEqual(self.powershell(line), self.WORDS)
                if folder == "plain":  # without a quote both shells read the same line
                    words = ["--team", "client/ui", "kb-git", "push"]
                    self.assertEqual(self.bash(typedline.suggest(["agentware"] + words)), words)
