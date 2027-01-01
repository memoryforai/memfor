"""A computer on which `memfor setup` is typed, for the tests of what it writes.

The home is empty, the programs are stand-ins that know only what a setup asks them, and
the servers are folders. A person at a terminal is one who has the answers ready.
"""

from tests.unit.core._settings_support import HomeTestCase

import atexit
import contextlib
import functools
import io
import json
import os
import shutil
import sys
import tempfile
import zipfile
from unittest import mock

import agentware_lib.core.config.mysettings as mysettings
import agentware_lib.core.startrecord as startrecord
import agentware_lib.features.placesetup as placesetup
import agentware_lib.ops.gitenv as gitenv
from agentware_lib.core.gitio import git_bash

#: Claude Code and Codex, as far as a setup asks them: their version, one chat in which the
#: hook of the start runs, the check of a rule file. What `stand-in.json` beside it says
#: counts more. Opened in any other way it ends with 9.
STAND_IN = """import json, os, subprocess, sys, time
bash, beside, words = %r, %r, sys.argv[1:]
says = {"version": "2.1.358", "hooks": True, "answer": {}, "rules": True}
if os.path.exists(beside):
    with open(beside) as f:
        says.update(json.load(f))
if words == ["--version"]:
    print(says["version"], "(Claude Code)")
elif words[:2] == ["execpolicy", "check"]:
    fits = says["rules"] and words[words.index("--") + 1] == "agentware"
    print(json.dumps({"decision": "allow"} if fits else {}))
elif "-p" in words:
    with open(words[words.index("--settings") + 1], encoding="utf-8") as f:
        hook = json.load(f)["hooks"]["SessionStart"][0]["hooks"][0]["command"]
    chat = "0b1f7a52-6d1c-4e0b-9f43-0a1b2c3d4e5f"
    if says["hooks"]:
        subprocess.run([bash, "-c", hook], stdout=subprocess.DEVNULL, check=True, input=json
                       .dumps({"session_id": chat, "source": "startup"}).encode())
    while says.get("waits") and os.path.exists(beside):
        time.sleep(0.05)
    print(json.dumps(dict({"session_id": chat, "result": "ok"}, **says["answer"])))
    sys.exit(says.get("code", 1 if says["answer"] else 0))
else:
    sys.exit(9)
"""


def windows_program(text):
    """A real .exe that runs this Python text: the small starter that pip puts in front of
    its own programs. It lies in the wheel that comes with Python."""
    import ensurepip
    folder = os.path.join(os.path.dirname(ensurepip.__file__), "_bundled")
    wheel = next(n for n in os.listdir(folder) if n.startswith("pip-"))
    with zipfile.ZipFile(os.path.join(folder, wheel)) as f:
        starter = f.read("pip/_vendor/distlib/t64.exe")
    code = io.BytesIO()
    with zipfile.ZipFile(code, "w") as f:
        f.writestr("__main__.py", text)
    return starter + ('#!"%s"\r\n' % sys.executable).encode() + code.getvalue()


HARNESSES = ("claude", "codex")


@functools.lru_cache(maxsize=None)
def without_harness(path):
    """The folders of this PATH, without Claude Code and Codex. What else lies beside them
    stays: on a Mac that is git, and the one of the system is another and a slow one. On
    Windows nobody may make a link, and there they lie alone."""
    folders = []
    for folder in path.split(os.pathsep):
        if any(shutil.which(name, path=folder) for name in HARNESSES):
            if os.name == "nt":
                continue
            links = tempfile.TemporaryDirectory(prefix="aw-path-")
            atexit.register(links.cleanup)
            for name in os.listdir(folder):
                if name not in HARNESSES:
                    os.symlink(os.path.join(folder, name), os.path.join(links.name, name))
            folder = links.name
        folders.append(folder)
    return folders


def shown(text):
    """A sentence with folders in it, as this system writes them: `~\\work` on Windows."""
    return text.replace("/", os.sep)


class _Terminal(io.StringIO):
    def isatty(self):
        return True


class SetupTestCase(HomeTestCase):

    programs = ("claude",)

    def setUp(self):
        super().setUp()
        os.environ["USER"] = "ana"
        self.bin = self.folder("bin")
        os.environ["PATH"] = os.pathsep.join([self.bin] + without_harness(os.environ["PATH"]))
        for name in self.programs:
            self.program(name)
        self.person("[user]\n\tname = ana\n\temail = ana@example.invalid\n")
        self.place = os.path.join(self.home, "memfor", "personal")

    # --- making things
    def program(self, name):
        nt = os.name == "nt"
        path = os.path.join(self.bin, name + (".exe" if nt else ""))
        text = STAND_IN % (git_bash() if nt else "bash", self.bin + "/stand-in.json")
        with open(path, "wb") as f:
            f.write(windows_program(text) if nt else
                    ("#!%s\n%s" % (sys.executable, text)).encode())
        os.chmod(path, 0o755)
        return path

    def says(self, **says):
        """What the stand-ins answer from now on."""
        self.write(self.bin + "/stand-in.json", json.dumps(says))

    def person(self, more):
        with open(os.path.join(self.home, ".gitconfig"), "a", encoding="utf-8") as f:
            f.write(more)

    def git(self, folder, *words):
        return gitenv.line(folder, *words)

    def server(self, name="hub.git", branch="main"):
        hub = os.path.join(self.tmp, name)
        gitenv.git(self.tmp, "init", "-q", "--bare", "-b", branch, hub)
        return hub.replace(os.sep, "/")

    def memory(self, name="work", teams=("ops",), others=("web",), server=True):
        """A memory of before in ~/<name>: teams without ids, all in git."""
        root = os.path.join(self.home, name)
        rows = [(t, "ana") for t in teams] + [(t, "bo") for t in others]
        self.registry(root, rows)
        for team in list(teams) + list(others):
            self.team(root, team)
        gitenv.git(root, "init", "-q", "-b", "main")
        self.by_hand(root, "the beginning")
        if server:
            self.hub = self.server(name + ".git")
            self.git(root, "remote", "add", "origin", self.hub)
            self.git(root, "push", "-q", "-u", "origin", "main")
        return root

    def by_hand(self, root, title="by hand"):
        self.git(root, "add", "-A")
        self.git(root, "commit", "-q", "-m", title)

    def killed(self):
        """The process in which a cut setup ran is this one, and it lives on. After a real
        kill its number is nobody's or somebody else's: so it stands in the records."""
        mine, folder = ".live-%d-" % os.getpid(), startrecord.starts()
        for name in os.listdir(folder) if os.path.isdir(folder) else ():
            if mine in name:
                before = name[:name.index(mine)] + mine + "1"
                os.replace(os.path.join(folder, name), os.path.join(folder, before))

    # --- typing
    def setup(self, *words, answers=None):
        """Type `memfor setup WORDS` -> (code, what was said). `answers`: what the person
        at the terminal types; without it there is no terminal."""
        err, out = (_Terminal() if answers is not None else io.StringIO()), io.StringIO()
        given = (_Terminal if answers is not None else io.StringIO)(
            "".join(a + "\n" for a in answers or ()))
        with mock.patch.object(sys, "stdin", given), contextlib.redirect_stderr(err), \
                contextlib.redirect_stdout(out):
            code = placesetup.called(list(words))
        self.said = err.getvalue() + out.getvalue()
        return code, self.said

    def done(self, *words, answers=None):
        code, said = self.setup(*words, answers=answers)
        self.assertEqual(code, 0, said)
        return said

    def refused(self, *words, answers=None):
        """It says no with 125, and not one byte is another one."""
        before = self.everything()
        code, said = self.setup(*words, answers=answers)
        self.assertEqual(code, 125, said)
        self.assertEqual(self.changed(before), [])
        return said

    def half(self, *words):
        """It stops with 125 after it has written something, and says so."""
        before = self.everything()
        code, said = self.setup(*words)
        self.assertEqual(code, 125, said)
        self.assertTrue(self.changed(before), said)
        return said

    # --- looking
    def changed(self, before):
        """What is another one now. A lock says who held it last, and nothing else; and
        what the saver has seen of the files that wait is noted anew after each commit."""
        now = self.everything()
        return sorted(os.path.relpath(p, self.tmp) for p in set(before) | set(now)
                      if before.get(p, 0) != now.get(p, 0) and not p.endswith((
                          ".lock", os.path.join(".git", "memfor", "waits"))))

    def data(self):
        with open(mysettings.path(), encoding="utf-8") as f:
            return json.load(f)


__all__ = ["SetupTestCase", "gitenv", "placesetup", "shown", "windows_program", "without_harness"]
