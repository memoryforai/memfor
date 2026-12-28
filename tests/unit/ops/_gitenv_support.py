"""The home and the clone that every test about git in a memory begins with.

Shared by the unit files of `agentware_lib.ops.gitenv`, `gitlogin` and the modules
of the saver. The home is empty and the environment holds nothing of the person.
"""

from tests._paths import REPO_ROOT

import os
import sys
import tempfile
import unittest
from unittest import mock

SCRIPTS = os.path.join(REPO_ROOT, "scripts")
if SCRIPTS not in sys.path:
    sys.path.insert(0, SCRIPTS)

import agentware_lib.ops.gitenv as gitenv  # noqa: E402

#: What the test itself needs to start a program.
KEPT = ("PATH", "SYSTEMROOT", "COMSPEC", "PATHEXT", "TEMP", "TMP", "TMPDIR")


class GitTestCase(unittest.TestCase):
    """An empty home, and a clone in which nothing is saved yet."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="aw-gitenv-",
                                          ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.tmp = os.path.realpath(tmp.name)
        self.home = self.folder("home")
        env = {k: v for k, v in os.environ.items() if k.upper() in KEPT}
        patch = mock.patch.dict(os.environ, dict(
            env, HOME=self.home, USERPROFILE=self.home, USER="ana"), clear=True)
        patch.start()
        self.addCleanup(patch.stop)
        self.person("[user]\n\tname = ana\n\temail = ana@example.invalid\n")
        self.repo = self.folder("clone")
        gitenv.git(self.repo, "init", "-q", "-b", "main")
        self.clone = gitenv.Clone(self.repo)

    def folder(self, *names):
        path = os.path.join(self.tmp, *names)
        os.makedirs(path)
        return path

    def write(self, path, text, mode=0o644):
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        os.chmod(path, mode)
        return path

    def person(self, more):
        """Settings of the person for all clones; each call adds some."""
        with open(os.path.join(self.home, ".gitconfig"), "a", encoding="utf-8") as f:
            f.write(more)

    def hook(self, folder, name, text):
        os.makedirs(folder, exist_ok=True)
        return self.write(os.path.join(folder, name), "#!/bin/sh\n" + text, 0o755)

    def slashes(self, path):
        return path.replace(os.sep, "/")

    def commit(self, text="x", options=None):
        self.write(os.path.join(self.repo, "note.md"), text)
        gitenv.git(self.repo, "add", "note.md")
        return gitenv.git(self.repo, *(self.clone.for_my_text() if options is None
                                       else options),
                          "commit", "-q", "-m", "a note", ok=False)
