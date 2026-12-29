"""A program that is killed in the middle, for the tests of what goes on where it was cut.

`stands(work, *folders)` lets `work` run once and keeps a copy of the folders whenever they
are different from every one before. Then it puts each copy back, one after the other: this
is what a kill at that moment leaves on the disk, all of it and nothing more. A look is
taken before and behind each step; a step is one change of the disk or one call of git.
Many steps only read, so there are far fewer stands than steps, and none is left out.
"""

from tests.unit.ops._gitenv_support import gitenv

import contextlib
import hashlib
import os
import shutil
import stat
import tempfile
from unittest import mock

import agentware_lib.core.wholefile as wholefile  # noqa: E402


def remove(folder):
    """All below it too, also what git has made read-only, which Windows keeps."""
    def open_it(do, path, _exc):
        os.chmod(path, stat.S_IRWXU)
        do(path)
    if os.path.isdir(folder):
        shutil.rmtree(folder, onexc=open_it)


def _copy_file(source, target):
    """On Windows nobody reads a file that is locked: then its name alone counts."""
    try:
        shutil.copy2(source, target, follow_symlinks=False)
    except PermissionError:
        open(target, "wb").close()


def put(source, target):
    """`target` becomes what lies in `source`."""
    remove(target)
    if os.path.isdir(source):
        shutil.copytree(source, target, symlinks=True, copy_function=_copy_file)


def _text(path):
    try:
        with open(path, "rb") as f:
            return f.read()
    except PermissionError:
        return b""


def sign(folders):
    """Two stands with the same sign cannot be told apart by any program: the names, the
    texts, the links and the modes."""
    found = hashlib.sha256()
    for folder in folders:
        for here, below, names in os.walk(folder):
            below.sort()
            for name in sorted(below + names):
                path = os.path.join(here, name)
                mode = os.lstat(path).st_mode
                text = (os.fsencode(os.readlink(path)) if stat.S_ISLNK(mode) else
                        b"" if stat.S_ISDIR(mode) else _text(path))
                found.update(b"%s\0%o\0%d\0" % (os.fsencode(path), mode, len(text)) + text)
    return found.digest()


class _Looks:
    """The copies of one run."""

    def __init__(self, folders, keep):
        self.folders, self.keep = folders, keep
        self.seen, self.steps, self.count, self.busy = set(), [], 0, False

    def look(self):
        if self.busy:                   # our own copying is no step
            return
        self.busy = True
        try:
            now = sign(self.folders)
            if now not in self.seen:
                self.seen.add(now)
                for n, folder in enumerate(self.folders):
                    put(folder, os.path.join(self.keep, "%d-%d" % (len(self.steps), n)))
                self.steps.append(self.count)
        finally:
            self.busy = False

    def around(self, do):
        def one_step(*words, **how):
            self.look()
            self.count += not self.busy
            try:
                return do(*words, **how)
            finally:
                self.look()
        return one_step


def stands(work, *folders):
    """Yield the number of the step at each different stand, with the folders as they were
    then. The first one is the beginning and the last one the end."""
    keep = tempfile.mkdtemp()
    looks = _Looks(folders, keep)
    places = ((os, "makedirs"), (os, "unlink"), (os, "replace"), (gitenv, "git"),
              (wholefile, "write_whole"))
    try:
        with contextlib.ExitStack() as patches:
            for owner, name in places:
                patches.enter_context(mock.patch.object(
                    owner, name, looks.around(getattr(owner, name))))
            work()
            looks.look()
        for number, step in enumerate(looks.steps):
            for n, folder in enumerate(folders):
                put(os.path.join(keep, "%d-%d" % (number, n)), folder)
            yield step
    finally:
        remove(keep)


__all__ = ["put", "remove", "sign", "stands"]
