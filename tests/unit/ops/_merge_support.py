"""Two sides of one memory: `main` is mine, `there` is what the server has.

Shared by the unit files of `savemerge` and `savemove`. The commits are real ones,
made in the test's own folder, and the shelf is the real one.
"""

import contextlib
import json
import os
import shutil
import stat
import tempfile
import unittest

from tests.unit.ops._gitenv_support import GitTestCase, gitenv
from tests.unit.ops._shelf_support import ShelfTestCase

import agentware_lib.core.say as say  # noqa: E402
import agentware_lib.ops.fetchedlook as fetchedlook  # noqa: E402
import agentware_lib.ops.savemerge as savemerge  # noqa: E402
import agentware_lib.ops.savemove as savemove  # noqa: E402

LIST = "teams/ops/work/list.md"
UI_LIST = "teams/ui/work/list.md"
NEW = "teams/ops/work/his.md"


def tag(**words):
    """The list of 1 to 8, with a word behind some lines: tag(l1="a", l8="b")."""
    return b"".join(b"%d%s\n" % (n, words.get("l%d" % n, "").encode())
                    for n in range(1, 9))


class MergeTestCase(ShelfTestCase):

    #: The common state, made once: on Windows each git takes a tenth of a second.
    _made = None

    def setUp(self):
        GitTestCase.setUp(self)
        self.person("[core]\n\tautocrlf = false\n")
        self.shelf = []
        if MergeTestCase._made is None:
            made = tempfile.TemporaryDirectory(prefix="aw-merge-",
                                               ignore_cleanup_errors=True)
            unittest.addModuleCleanup(self._forget, made)
            self.put(".gitignore", "/teams/*/logs/\n.index.lock\n")
            for team in ("ops", "ui"):
                self.note(team, ".team-id", "id-%s\n" % team)
                self.note(team, "list.md", tag())
            self.both({})
            MergeTestCase._made = (made.name, self.base)
            shutil.copytree(self.repo, os.path.join(made.name, "clone"))
        folder, self.base = MergeTestCase._made
        shutil.rmtree(self.clone.own, onexc=self._although_read_only)
        shutil.copytree(os.path.join(folder, "clone"), self.repo, dirs_exist_ok=True)
        self.clone = gitenv.Clone(self.repo)  # now it has teams

    @staticmethod
    def _although_read_only(remove, path, _exc):
        """Windows deletes no file that git has protected against writing."""
        os.chmod(path, stat.S_IWRITE)
        remove(path)

    @staticmethod
    def _forget(made):
        MergeTestCase._made = None
        made.cleanup()

    # --- the three commits
    def commit(self, files, links=()):
        """One commit with these texts; None deletes, `links` are {path: target}."""
        for name, value in files.items():
            if value is None:
                os.unlink(self.path(name))
                with contextlib.suppress(OSError):  # a file may take its name
                    os.rmdir(os.path.dirname(self.path(name)))
            else:
                self.put(name, value)
        self.git("add", "-A")
        kept = [name for name, value in files.items() if value is not None]
        if kept:  # also what git ignores
            self.git("add", "-f", "--", *kept)
        for name, target in dict(links).items():
            number = self.git("hash-object", "-w", "--stdin", inp=target.encode())
            self.git("update-index", "--add", "--cacheinfo",
                     "120000,%s,%s" % (number, name))
        self.git("commit", "-q", "--allow-empty", "-m", "x")
        return self.git("rev-parse", "HEAD")

    def both(self, files):
        """A state that both sides have."""
        self.base = self.commit(files)

    def flat(self, files):
        """From here on it is a memory of one person, without teams."""
        self.git("rm", "-q", "-r", "teams")
        shutil.rmtree(self.path("teams"), ignore_errors=True)
        self.both(files)
        self.clone = gitenv.Clone(self.repo)
        self.assertTrue(self.clone.flat)

    def there(self, files=(), moves=(), **how):
        """What the colleague has made of it; the folder is on `main` again then."""
        self.git("switch", "-q", "-f", "-C", "there", self.base)
        for old, new in moves:
            self.git("mv", old, new)
        self.up = self.commit(dict(files), **how)
        self.git("switch", "-q", "-f", "main")

    def mine(self, files, **how):
        self.ours = self.commit(files, **how)

    def cut_short(self, left):
        """A kill while git moved the folder to `there`: all is written, but of `left`
        {name: what lies there now, None: nothing}. The branch and the index are still
        at the old commit, and the note of the move is there.
        """
        head, index = self.git("rev-parse", "main"), self.clone.own + "/index"
        shutil.copyfile(index, index + ".old")
        self.git("read-tree", "-m", "-u", head, self.up)
        for name, value in left.items():
            if value is None:
                os.unlink(self.path(name))
            else:
                self.put(name, value)
        os.replace(index + ".old", index)
        self.note_of_a_move(json.dumps({"from": head, "to": self.up, "here": []}))

    def note_of_a_move(self, text):
        os.makedirs(os.path.dirname(self.clone.moving), exist_ok=True)
        self.write(self.clone.moving, text)

    # --- the merge
    def merge(self, runs=(), **commits):
        """The merged commit is in self.done, the Merge in the answer."""
        three = dict(base=self.base, ours=self.git("rev-parse", "main"),
                     up=self.git("rev-parse", "there"))
        three.update(commits)
        look = fetchedlook.Look(self.clone, runs=runs, **three)
        merge = savemerge.Merge(look)
        self.done = merge.commit()
        return merge

    def has(self, name):
        """The text of this file in the merged commit."""
        return self.text(name, self.done)

    def said(self, merge):
        """Every sentence, so each has all its parts."""
        return "\n".join(say.saved(s, **p) for s, p in merge.notes)

    def assertAside(self, merge, situation, *files):
        """One note of this kind with exactly these files, and all lie there."""
        found = [p for s, p in merge.notes if s == situation]
        self.assertEqual([p["file"] for p in found], [list(files)], merge.notes)
        self.assertIn(files[0], self.said(merge))
        for name in files:
            self.assertEqual(len(self.kept(name)), 1, name)
        self.assertEqual(self.folders()[-1], found[0]["shelf"])


class MoveTestCase(MergeTestCase):

    def move(self, to=None, team="ops", stays=None):
        """Why the news wait, as a person reads it; None if the folder is there."""
        self.notes = []
        out = savemove.move(self.clone, to or self.up, team,
                            lambda s, **p: self.notes.append((s, p)), stays)
        self.told_aside = "\n".join(say.saved(s, **p) for s, p in self.notes)
        return out if out in (None, savemove.AGAIN) else say.saved(out[0], **out[1])

    def assertThere(self, *files):
        """The branch and the folder are at the server's state, with nothing open."""
        self.assertEqual(self.git("rev-parse", "main"), self.up)
        self.assertEqual(self.git("diff", "--name-only", "HEAD"), "")
        self.assertFalse(os.path.exists(self.clone.moving))
        for name in files:
            self.assertEqual(self.read(name), self.text(name, self.up), name)

    def assertWaits(self, said, *words):
        """Nothing was written at all, and the answer has these words."""
        for word in words:
            self.assertIn(word, said or "the news are there")
        self.assertEqual(self.git("rev-parse", "main"), self.start_of_move)
        self.assertFalse(os.path.exists(self.clone.moving))

    def news(self, files=(), **how):
        """The server has these, and one more note."""
        self.there(dict({NEW: b"his\n"}, **dict(files)), **how)
        self.start_of_move = self.git("rev-parse", "main")
