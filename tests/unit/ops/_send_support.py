"""Two clones of one memory: `self.repo` is mine, `self.his` is a colleague's.

Shared by the unit files of the modules that ask a server. `hub.git` is that server;
the colleague works with plain git, so only one side of a test is memfor.
"""

import os
import shutil
import tempfile
import unittest

from tests.unit.ops._gitenv_support import GitTestCase, gitenv
from tests.unit.ops._saver_support import SaverTestCase

import agentware_lib.core.say as say  # noqa: E402
import agentware_lib.ops.savebranch as savebranch  # noqa: E402
import agentware_lib.ops.savesend as savesend  # noqa: E402

OPS_LIST = "teams/ops/work/list.md"
#: The server refuses every push in which a file holds the word of "$1".
REFUSES = """while read old new ref; do
  for f in $(git diff --name-only $old $new); do
    git show $new:$f 2>/dev/null | grep -q %s && { echo "%s" | sed "s|FILE|$f|"; exit 1; }
  done
done
exit 0
"""


def lines(first="one", last="three"):
    """The list of the memory with another first or last line."""
    return ("%s\ntwo\n%s\n" % (first, last)).encode()


class SendTestCase(SaverTestCase):

    #: The three repositories, made once: on Windows each git takes a tenth of a second.
    _made = None
    _PARTS = ("clone", "hub.git", "his")

    def setUp(self):
        if SendTestCase._made:
            GitTestCase.setUp(self)
        else:
            super().setUp()
            # Git for Windows would write his files with line ends of its own.
            gitenv.git(self.tmp, "clone", "-q", "-c", "core.autocrlf=false",
                       "hub.git", "his")
            for folder in (self.repo, os.path.join(self.tmp, "his")):
                gitenv.git(folder, "remote", "set-url", "origin", "@/hub.git")
            made = tempfile.TemporaryDirectory(prefix="aw-send-",
                                               ignore_cleanup_errors=True)
            unittest.addModuleCleanup(self._forget, made)
            for part in self._PARTS:
                os.rename(os.path.join(self.tmp, part), os.path.join(made.name, part))
            SendTestCase._made = made.name
        self.person("[core]\n\tautocrlf = false\n")
        self.shelf = []
        self.hub, self.his = (os.path.join(self.tmp, part) for part in self._PARTS[1:])
        for part in self._PARTS:
            shutil.copytree(os.path.join(SendTestCase._made, part),
                            os.path.join(self.tmp, part), dirs_exist_ok=True)
        for folder in (self.repo, self.his):
            with open(os.path.join(folder, ".git", "config"), "r+",
                      encoding="utf-8", newline="") as f:
                text = f.read().replace("@/hub.git", self.slashes(self.hub))
                f.seek(0)
                f.write(text)
        self.clone = gitenv.Clone(self.repo)  # now it has teams

    @staticmethod
    def _forget(made):
        SendTestCase._made = None
        made.cleanup()

    def give_a_shelf(self):
        """The real one: below the home of this test."""

    # --- the colleague
    def he(self, files, title="his", push=("-q",)):
        """He gets the news, writes these files (None deletes) and sends them."""
        gitenv.git(self.his, "pull", "-q", "--ff-only")
        for name, text in files.items():
            path = os.path.join(self.his, *name.split("/"))
            if text is None:
                os.unlink(path)
                continue
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "wb") as f:
                f.write(text if isinstance(text, bytes) else text.encode())
        gitenv.git(self.his, "add", "-A")
        gitenv.git(self.his, "commit", "-q", "-m", title)
        gitenv.git(self.his, "push", *push)
        return gitenv.line(self.his, "rev-parse", "HEAD")

    def anew(self, *gone, branch="main"):
        """He makes the history anew, without these files -> the new commit."""
        gitenv.git(self.his, "pull", "-q", "--ff-only")
        gitenv.git(self.his, "switch", "-q", "--orphan", "anew")
        gitenv.git(self.his, "checkout", "-q", "main", "--", ".")
        gitenv.git(self.his, "rm", "-q", "-f", "--", *gone)
        gitenv.git(self.his, "commit", "-q", "-m", "clean")
        gitenv.git(self.his, "push", "-q", "-f", "origin", "anew:" + branch)
        return gitenv.line(self.his, "rev-parse", "HEAD")

    def kept(self, name):
        """Where files with this name lie on the shelf."""
        return [os.path.join(folder, f) for folder, _, files
                in os.walk(os.path.join(self.home, ".memfor")) for f in files if f == name]

    # --- the server
    def server(self, *words):
        return gitenv.line(self.hub, *words)

    def there(self, name, branch="main"):
        """The text of this file on the server, None without one."""
        done = gitenv.git(self.hub, "cat-file", "blob", "%s:%s" % (branch, name),
                          ok=False)
        return None if done.returncode else done.stdout

    def refuse(self, word, answer="FILE holds a key"):
        self.hook(os.path.join(self.hub, "hooks"), "pre-receive",
                  REFUSES % (word, answer))

    def log(self, form="%s", rev="main"):
        return self.server("log", "--format=" + form, rev).split("\n")

    # --- the saver
    def noted(self):
        return savebranch.noted(self.clone)

    def first_save(self):
        """memfor has saved and sent here before: it knows the server's state."""
        self.assertSent(self.saves("ops", self.note("ops", "first.md")))

    def saves(self, team, *wrote, **how):
        """Save and send, as a command does -> savesend.Sent."""
        self.saved = self.save(team, *wrote)
        return self.send(team, saved=self.saved, **how)

    def send(self, team="ops", **how):
        self.sent = savesend.send(self.repo, team, **how)
        return self.sent

    def words(self, sent):
        """All that a person reads: so each situation has every part it needs."""
        told = [*sent.notes, *filter(None, (sent.why, sent.news))]
        return "\n".join(say.saved(s, **p) for s, p in told)

    def assertSent(self, sent, *files):
        """Sent, with nothing else to say, and the server has the text of the folder."""
        self.assertEqual((sent.state, self.words(sent)), ("sent", ""))
        for name in files:
            self.assertEqual(self.there(name), self.read(name), name)

    def assertWaits(self, sent, situation, *words):
        """Not sent, for this reason; the server's branch has not moved."""
        self.assertIsNotNone(sent.why, self.words(sent))
        self.assertEqual((sent.state, sent.why[0]), ("here", situation),
                         self.words(sent))
        for word in words:
            self.assertIn(word, self.words(sent))
