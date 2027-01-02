"""Somebody who has never heard of memfor, on an empty computer, for test_first_start_e2e.py.

The home folder is empty: no name for git, no memory, no settings. On the PATH stands one
of the two programs, signed in, and what every computer for programmers has. The person
types the lines of README.md and docs/GUIDE.md and those that memfor prints, letter for
letter, and answers what is asked.

`Stranger.reads` looks at everything that memfor says. A line that cannot be typed as it
stands, or a word that nobody has explained, is a fault of the product: repair it there and
never let the person here type something else.

Not a test module.
"""

from tests._paths import REPO_ROOT
from tests.integration._two_clones_support import BASH
from tests.integration.test_harness_present import LIMIT

import json
import os
import re
import shutil
import signal
import subprocess
import sys
import time

try:
    import fcntl
    import pty
    import select
    import struct
    import termios
except ImportError:  # Windows has none of them, and a person there types into no `pty`
    pty = None

NT = os.name == "nt"
ENGINE = "~/memfor"
#: What a person with one memory has to learn nothing about.
UNKNOWN_WORDS = re.compile(r"\b(teams?|flat|repositor(?:y|ies)|handles?)\b", re.IGNORECASE)
#: Our programs at the beginning of a line that is to be typed: alone, or behind a gap.
_TO_TYPE = re.compile(r"(?:^|:  | {4,})((?:& )?(['\"]?)[^\s'\"]*?\b(?:memfor|agentware)"
                      r"(?:\.cmd)?\2(?=\s|$)(?!:).*)$")
#: Behind a line can stand, in brackets, what is typed where nobody can answer.
_OTHER_WAY = re.compile(r" {4,}\(without a terminal:.*\)$")
_GIT_LINE = re.compile(r"^\s+(git .*)$")
_PATH = re.compile(r"\S*[/\\]\S+")
#: What a full-screen program writes beside its text, and spaces, which it often jumps over.
_NO_TEXT = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]|\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)|\x1b.|\s", re.S)
#: Variables that a computer needs, by name. Everything else of the caller stays outside.
_KEPT = ("LANG", "TMPDIR", "TEMP", "TMP", "SYSTEMROOT", "COMSPEC", "PATHEXT", "SYSTEMDRIVE",
         "PROGRAMFILES", "PROGRAMDATA", "MSYSTEM")


def guide(heading):
    """The text below one heading of the guide."""
    with open(os.path.join(REPO_ROOT, "docs", "GUIDE.md"), encoding="utf-8") as f:
        return re.split(r"(?m)^#+ ", f.read().split("# %s\n" % heading, 1)[1])[0]


def lines_of(text):
    """Every line in a text of the guide that starts one of our programs."""
    return [re.sub(r"\s+", " ", code) for code in re.findall(r"`([^`]+)`", text)
            if re.match(r"(?:\S*/scripts/)?(?:memfor|agentware) |\S*/scripts/\S+$"
                        r"|\./agentware\.sh ", code)]


class Said(str):
    """What stands in the terminal after one line. `code` is its exit code."""

    code = None

    def to_type(self):
        """The lines that are printed to be typed."""
        out = []
        for row in self.splitlines():
            row = _OTHER_WAY.sub("", row)
            found = _TO_TYPE.search(row) or _GIT_LINE.search(row)
            out += [found.group(1).strip()] if found else []
        return out

    def the_line(self, part):
        """The one printed line that holds this word."""
        found = [line for line in self.to_type() if part in line]
        assert len(found) == 1, "%r in %d lines of:\n%s" % (part, len(found), self)
        return found[0]


class Stranger:
    """One person at one computer, until the test ends."""

    def __init__(self, test, harness, program):
        self.test, self.harness = test, harness
        self.home = os.path.join(test.tmp, "home")
        os.makedirs(self.home)
        self.env = {k: v for k, v in os.environ.items() if k.upper() in _KEPT}
        # One closed door for the whole world: only this computer answers.
        self.env.update({name: "http://127.0.0.1:9" for name in (
            "HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "http_proxy", "https_proxy")})
        self.env.update(NO_PROXY="127.0.0.1", no_proxy="127.0.0.1", TERM="xterm-256color",
                        HOME=self.home, USER="cleo", LOGNAME="cleo", PATH=self._path(program))
        if NT:
            self.env.update(USERPROFILE=self.home, USERNAME="cleo",
                            APPDATA=os.path.join(self.home, "AppData", "Roaming"),
                            LOCALAPPDATA=os.path.join(self.home, "AppData", "Local"))
        self.first_part = True      # one memory: nobody has said the word team yet

    def _path(self, program):
        """The PATH of the caller without both programs, and in front this one alone."""
        folders = []
        for at, folder in enumerate(os.environ["PATH"].split(os.pathsep)):
            if not any(shutil.which(name, path=folder) for name in ("claude", "codex")):
                folders.append(folder)
            elif not NT:    # npm may have put them beside node
                rest = os.path.join(self.test.tmp, "bin%d" % at)
                os.mkdir(rest)
                for name in set(os.listdir(folder)) - {"claude", "codex"}:
                    os.symlink(os.path.join(folder, name), os.path.join(rest, name))
                folders.append(rest)
        if NT:      # the folder of the .exe itself
            return os.pathsep.join([os.path.dirname(program)] + folders)
        only = os.path.join(self.test.tmp, "only")
        os.mkdir(only)
        os.symlink(program, os.path.join(only, self.harness))
        return os.pathsep.join([only] + folders)

    def path(self, name):
        """A file or folder of the home folder, as `~/…`."""
        return os.path.join(self.home, *name.replace("~/", "").split("/"))

    def files(self, but=()):
        """What lies in the home folder, without what is below the folders `but`."""
        out = []
        for folder, folders, names in os.walk(self.home):
            here = os.path.relpath(folder, self.home).replace(os.sep, "/")
            folders[:] = [f for f in folders if (here + "/" + f).lstrip("./") not in but]
            out += [here + "/" + name for name in names]
        return sorted(out)

    # --- typing
    def types(self, line, folder="~", code=0, model=None):
        """One line, in a shell without a terminal -> what stands there afterwards."""
        ran = subprocess.run([BASH, "-c", line], cwd=self._folder(folder),
                             env=dict(self.env, **self._signed_in(model)),
                             stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                             stderr=subprocess.STDOUT, timeout=3 * LIMIT)
        return self.reads(line, ran.stdout, ran.returncode, code)

    def begins(self, line, folder="~", model=None):
        """The same, and the person does not wait for its end."""
        return subprocess.Popen([BASH, "-c", line], cwd=self._folder(folder),
                                env=dict(self.env, **self._signed_in(model)),
                                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT)

    def ends(self, line, process, code=0):
        said, _ = process.communicate(timeout=LIMIT)
        return self.reads(line, said, process.returncode, code)

    def _folder(self, folder):
        return self.home if folder == "~" else self.path(folder)

    def in_a_terminal(self, line, talk, folder="~", code=0, model=None):
        """One line in a terminal. `talk(terminal)` is what the person does there."""
        terminal = Terminal([BASH, "-c", line], self._folder(folder),
                            dict(self.env, **self._signed_in(model)))
        try:
            talk(terminal)
            ended = terminal.end()
        except AssertionError as exc:
            raise AssertionError("%s\n%s" % (exc, terminal.seen()[-4000:])) from None
        finally:
            terminal.close()
        # A full-screen program begins with a sign that is no text. Before it stands memfor.
        return self.reads(line, terminal.all.split(b"\x1b")[0], ended, code)

    # --- reading
    def reads(self, line, said, ended, code):
        """Everything that is said comes by here."""
        said = Said(said.decode("utf-8", "replace").replace("\r\n", "\n"))
        said.code = ended
        self.test.assertEqual(ended, code, "%s\n%s" % (line, said[-4000:]))
        for typed in said.to_type():
            word = re.sub(r"^& ", "", typed).strip("'\"").split(" ")[0]
            if word.startswith("git"):
                continue
            self.test.assertTrue(os.path.isabs(word), "%r prints a line that no terminal "
                                 "knows: %r\n%s" % (line, typed, said))
        if self.first_part:
            for row in self._sentences(said):
                self.test.assertNotRegex(row, UNKNOWN_WORDS, "%r says a word that nobody "
                                         "has explained:\n%s" % (line, said))
        return said

    def _sentences(self, said):
        """What memfor says, without paths and lines to type."""
        ours, out = False, []
        for row in said.splitlines():
            ours = row.startswith("memfor: ") or ours and row.startswith("      ")
            if ours:
                typed = _TO_TYPE.search(row) or _GIT_LINE.search(row)
                row = row[:typed.start(1)] if typed else row
                out.append(_PATH.sub("", row))
        return out

    # --- the program and its sign-in
    def sign_in(self):
        """What the guide asks for before: the program is there, has been opened once, and
        somebody is signed in. For Claude Code a key counts as that."""
        if self.harness == "claude":
            self._claude({"hasCompletedOnboarding": True, "theme": "dark",
                          "customApiKeyResponses": {"approved": ["no-key"], "rejected": []}})
        else:
            os.makedirs(self.path(".codex"), exist_ok=True)

    def _claude(self, more):
        path, known = self.path(".claude.json"), {}
        if os.path.exists(path):
            with open(path, encoding="utf-8") as f:
                known = json.load(f)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(dict(known, **more), f)

    def _signed_in(self, model):
        """How the program finds the stand-in model: what a sign-in is for a person."""
        if model is None:
            return {"ANTHROPIC_API_KEY": "no-key"} if self.harness == "claude" else {}
        if self.harness == "claude":
            return model.claude_env()
        path, more = self.path(".codex/config.toml"), ""
        if os.path.exists(path):    # Codex notes there which folder is trusted
            with open(path, encoding="utf-8") as f:
                more = re.sub(r"(?s)^.*?wire_api = \"responses\"\n", "", f.read())
        with open(path, "w", encoding="utf-8") as f:
            f.write(model.codex_toml() + more)
        return {"CODEX_HOME": self.path(".codex")} if NT else {}

    def trusts(self, folder):
        """The answer to "Trust this folder?", for a system on which no test can give it."""
        if self.harness == "claude":
            folder = self.path(folder)
            self._claude({"projects": {name: {"hasTrustDialogAccepted": True} for name in (
                folder, folder.replace(os.sep, "/"))}})


class Terminal:
    """A program in a real terminal, and the person before it."""

    def __init__(self, command, folder, env):
        self.all, self._new = b"", 0
        self._ours, its = pty.openpty()
        fcntl.ioctl(its, termios.TIOCSWINSZ, struct.pack("HHHH", 50, 160, 0, 0))
        self._child = subprocess.Popen(
            [sys.executable, "-c", _OWN_TERMINAL] + command, cwd=folder, env=env, stdin=its,
            stdout=its, stderr=its, start_new_session=True)
        os.close(its)

    def seen(self):
        return self.all.decode("utf-8", "replace")

    def _read(self, seconds):
        """Take what comes, and answer what a terminal is asked: where is the cursor?"""
        if not select.select([self._ours], [], [], seconds)[0]:
            return True
        try:
            part = os.read(self._ours, 65536)
        except OSError:     # Linux: nobody holds the other end any more
            part = b""
        self.all += part
        for asked, answer in ((b"\x1b[6n", b"\x1b[1;1R"), (b"\x1b[c", b"\x1b[?1;2c")):
            if asked in part:
                os.write(self._ours, answer)
        return bool(part)

    def waits_for(self, text, seconds=LIMIT):
        """Until this stands there, after what the person has seen already."""
        wanted, begin = re.sub(r"\s", "", text), self._new

        def there(end=None):
            return wanted in _NO_TEXT.sub("", self.all[begin:end].decode("utf-8", "replace"))

        self.until(there, repr(text), seconds)
        least, most = begin, len(self.all)
        while least < most:     # the first place behind it: more may stand there already
            middle = (least + most) // 2
            least, most = (least, middle) if there(middle) else (middle + 1, most)
        self._new = least

    def until(self, holds, what, seconds=LIMIT):
        end = time.monotonic() + seconds
        while not holds():
            assert self._read(0.2), "the program ended before %s" % what
            assert time.monotonic() < end, "%d seconds without %s" % (seconds, what)

    def types(self, text):
        """Nobody types while a screen is still being drawn: a program that asks the
        terminal something at that moment takes a key for the answer."""
        quiet = time.monotonic() + 0.7
        while time.monotonic() < quiet:
            before = len(self.all)
            assert self._read(0.1), "the program ended before %r" % text
            if len(self.all) > before:
                quiet = time.monotonic() + 0.7
        os.write(self._ours, text.encode())

    def says(self, text):
        """A message to a chat. Enter comes when the text stands there: what arrives at once
        counts as pasted, and there Enter is only a new row."""
        self.types(text)
        self.waits_for(text)
        self.types("\r")

    def end(self, seconds=LIMIT):
        """Until the program has ended -> its exit code."""
        end = time.monotonic() + seconds
        while self._read(0.2) and self._child.poll() is None:
            assert time.monotonic() < end, "it does not end"
        while select.select([self._ours], [], [], 0.2)[0] and self._read(0):
            pass
        return self._child.wait(seconds)

    def close(self):
        if self._child.poll() is None:
            os.killpg(self._child.pid, signal.SIGKILL)
            self._child.wait()
        os.close(self._ours)


#: A session has its terminal only if it says so; then Ctrl-C and `/dev/tty` work.
_OWN_TERMINAL = """import fcntl, os, sys, termios
fcntl.ioctl(0, termios.TIOCSCTTY, 0)
os.execvp(sys.argv[1], sys.argv[1:])"""


def copy_of_this(folder):
    """A repository with the files of this clone as they are now -> its address."""
    names = subprocess.run(["git", "ls-files", "-z", "--cached", "--others",
                            "--exclude-standard"], cwd=REPO_ROOT, check=True,
                           stdout=subprocess.PIPE).stdout.decode().split("\0")
    for name in filter(None, names):
        source, goal = os.path.join(REPO_ROOT, name), os.path.join(folder, name)
        if os.path.lexists(source):
            os.makedirs(os.path.dirname(goal), exist_ok=True)
            shutil.copy2(source, goal, follow_symlinks=False)
    who = ["-c", "user.name=memfor", "-c", "user.email=memfor@example.invalid",
           "-c", "core.autocrlf=false"]
    for words in (["init", "-q", "-b", "main"], ["add", "-A"],
                  ["commit", "-q", "--no-verify", "-m", "memfor"]):
        subprocess.run(["git"] + who + words, cwd=folder, check=True,
                       stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL)
    return folder.replace(os.sep, "/")


__all__ = ["ENGINE", "NT", "Said", "Stranger", "copy_of_this", "guide", "lines_of", "pty"]
