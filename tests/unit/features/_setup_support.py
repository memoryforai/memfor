"""A computer on which `memfor setup` is typed, for the tests of what it writes.

The home is empty, both programs are stand-ins that only lie there, and the servers are
folders. A person at a terminal is one who has the answers ready.
"""

from tests.unit.core._settings_support import HomeTestCase

import contextlib
import io
import json
import os
import shutil
import sys
from unittest import mock

import agentware_lib.core.config.mysettings as mysettings
import agentware_lib.features.placesetup as placesetup
import agentware_lib.ops.gitenv as gitenv


class _Terminal(io.StringIO):
    def isatty(self):
        return True


class SetupTestCase(HomeTestCase):

    programs = ("claude",)

    def setUp(self):
        super().setUp()
        os.environ["USER"] = "ana"
        self.bin = self.folder("bin")
        rest = [f for f in os.environ["PATH"].split(os.pathsep)
                if not any(shutil.which(name, path=f) for name in ("claude", "codex"))]
        os.environ["PATH"] = os.pathsep.join([self.bin] + rest)
        for name in self.programs:
            self.program(name)
        self.person("[user]\n\tname = ana\n\temail = ana@example.invalid\n")
        self.place = os.path.join(self.home, "memfor", "personal")

    # --- making things
    def program(self, name):
        path = self.write(os.path.join(self.bin, name + (".exe" if os.name == "nt" else "")),
                          "#!/bin/sh\nexit 9\n")
        os.chmod(path, 0o755)
        return path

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

    # --- typing
    def setup(self, *words, answers=None):
        """Type `memfor setup WORDS` -> (code, what was said). `answers`: what the person
        at the terminal types; without it there is no terminal."""
        err, out = (_Terminal() if answers is not None else io.StringIO()), io.StringIO()
        given = (_Terminal if answers is not None else io.StringIO)(
            "".join(a + "\n" for a in answers or ()))
        with mock.patch.object(sys, "stdin", given), contextlib.redirect_stderr(err), \
                contextlib.redirect_stdout(out):
            code = placesetup.main(list(words))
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

    # --- looking
    def changed(self, before):
        """What is another one now. A lock says who held it last, and nothing else."""
        now = self.everything()
        return sorted(os.path.relpath(p, self.tmp) for p in set(before) | set(now)
                      if before.get(p, 0) != now.get(p, 0) and not p.endswith(".lock"))

    def data(self):
        with open(mysettings.path(), encoding="utf-8") as f:
            return json.load(f)


__all__ = ["SetupTestCase", "gitenv", "placesetup"]
