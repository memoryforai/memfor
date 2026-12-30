"""A memory with two teams, a server beside it and what a test does with them.

Shared by the unit files of the saver's modules. The memory holds the teams `ops`
and `ui`, each with its id and a list; `hub.git` is the server, and `self.repo` has
its branch main from there.
"""

import contextlib
import os
import shutil
import subprocess
from unittest import mock

from tests.unit.ops._gitenv_support import GitTestCase, gitenv

import agentware_lib.core.kblayout as kblayout  # noqa: E402
import agentware_lib.core.say as say  # noqa: E402
import agentware_lib.ops.saver as saver  # noqa: E402
import agentware_lib.ops.shelfcopy as shelfcopy  # noqa: E402

LIST = b"one\ntwo\nthree\n"
#: A name that another system cannot hold, and this one can.
BAD_NAME = "What now?.md" if os.name != "nt" else "\u00e9" * 130 + ".md"
BAD_NAME_WHY = ("Windows cannot hold this name" if os.name != "nt"
                else "Linux cannot hold a name")


class SaverTestCase(GitTestCase):

    def setUp(self):
        super().setUp()
        self.shelf = []
        self.give_a_shelf()
        self.hub = os.path.join(self.tmp, "hub.git")
        gitenv.git(self.tmp, "init", "-q", "--bare", "-b", "main", self.hub)
        self.put(".gitignore", "/teams/*/logs/\n")
        for team in ("ops", "ui"):
            self.note(team, ".team-id", "id-%s\n" % team)
            self.note(team, "list.md", LIST)
        self.clone = gitenv.Clone(self.repo)
        self.git("remote", "add", "origin", self.slashes(self.hub))
        self.by_hand("the beginning")
        self.git("push", "-q", "-u", "origin", "main")

    def give_a_shelf(self):
        """A stand-in for the shelf: it keeps what it is given in self.shelf. A class
        that needs the real one leaves this empty.
        """
        def lay(clone, team, work, sign, files, known, settled=(), stop=""):
            self.shelf.append(dict(team=team, work=work, sign=sign, files=dict(files),
                                   settled=sorted(settled), stop=stop))
            return "/shelf/%d" % len(self.shelf)

        patch = mock.patch.object(shelfcopy, "copy", lay)
        patch.start()
        self.addCleanup(patch.stop)

    # --- the folder and git
    def path(self, name):
        return os.path.join(self.repo, *name.split("/"))

    def put(self, name, text="n\n"):
        os.makedirs(os.path.dirname(self.path(name)), exist_ok=True)
        with open(self.path(name), "wb") as f:
            f.write(text if isinstance(text, bytes) else text.encode())
        return name

    def note(self, team, name, text="n\n"):
        """A note where memfor writes: `name` alone lies in `work/`, as a new file at the
        top of the team would wait for a person.
        """
        mine = "/" in name or name[0] == "." or name in kblayout.OWN_FILES
        return self.put("teams/%s/%s%s" % (team, "" if mine else "work/", name), text)

    def read(self, name):
        with open(self.path(name), "rb") as f:
            return f.read()

    def move(self, old, new):
        os.makedirs(os.path.dirname(self.path(new)), exist_ok=True)
        os.rename(self.path(old), self.path(new))

    def git(self, *words, **how):
        return gitenv.line(self.repo, *words, **how)

    def by_hand(self, title="by hand"):
        self.git("add", "-A")
        self.git("commit", "-q", "-m", title)

    def files(self, rev="HEAD"):
        return set(gitenv.names(self.repo, "ls-tree", "-r", "-z", "--name-only", rev))

    def text(self, name, rev="HEAD"):
        done = gitenv.git(self.repo, "cat-file", "blob", "%s:%s" % (rev, name), ok=False)
        return None if done.returncode else done.stdout

    def count(self):
        return int(self.git("rev-list", "--count", "HEAD"))

    # --- saving
    def save(self, team, *wrote, folder=None, **how):
        """`wrote`: the names of the files that the command has just written."""
        written = {f: self.read(f) if os.path.exists(self.path(f)) else None
                   for f in wrote}
        return saver.save(folder or self.repo, team, wrote=written, **how)

    def told(self, answer):
        """All that a person reads: so each situation has every part it needs."""
        return "\n".join(say.saved(s, **p) for s, p in answer.notes)

    def assertSaved(self, answer, *files):
        """Saved, with nothing else to say, and these files are in git as they are."""
        self.assertEqual((self.told(answer), answer.state), ("", "here"))
        self.assertFalse(answer.failed)
        for name in files:
            self.assertEqual(self.text(name), self.read(name), name)

    def by_force(self, *words):
        """What a person types while memfor works: git finds the lock file and says "remove
        the file manually to continue", and he does."""
        with contextlib.suppress(FileNotFoundError):
            os.unlink(self.clone.own + "/index.lock")
        return plain_git(self.repo, *words)

    def refused(self, answer, *words):
        self.assertEqual(answer.state, "folder", self.told(answer))
        for word in words:
            self.assertIn(word, self.told(answer))


class At:
    """`with At(before=condition, do=act):` act once beside a git call of ours."""

    def __init__(self, do, before=None, after=None):
        self.do, self.before, self.after, self.done = do, before, after, False

    def __enter__(self):
        self.real = gitenv.git

        def git(folder, *words, **how):
            self.act(self.before, words)
            out = self.real(folder, *words, **how)
            self.act(self.after, words)
            return out

        gitenv.git = git
        return self

    def act(self, condition, words):
        if condition and not self.done and condition(words):
            self.done = True
            self.do()

    def __exit__(self, *_):
        gitenv.git = self.real


class Watch:
    """`with Watch(folder) as gone:` after each git call of ours a person looks. `gone`: the
    files that his git takes for deleted then; his next commit would delete them for all.
    """

    def __init__(self, folder):
        self.folder, self.gone = folder, set()

    def __enter__(self):
        self.real = gitenv.git

        def git(folder, *words, **how):
            out = self.real(folder, *words, **how)
            self.gone.update(plain_git(
                self.folder, "diff", "--cached", "--name-only", "--no-renames",
                "--diff-filter=D").stdout.decode().splitlines())
            return out

        gitenv.git = git
        return self.gone

    def __exit__(self, *_):
        gitenv.git = self.real


def plain_git(folder, *words):
    """git as a person types it; it may end with an error."""
    return subprocess.run([shutil.which("git"), *words], cwd=folder,
                          stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE)
