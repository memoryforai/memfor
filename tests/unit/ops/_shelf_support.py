"""A memory with the real shelf, and what a person has open in git beside it.

Shared by the unit files of `shelf`, `shelfcopy` and `asideword`. The clash is
always in a list of team `ui`, so that every text of team `ops` is only the one
that the test writes there.
"""

import glob
import os

from tests.unit.ops._saver_support import SaverTestCase, plain_git

import agentware_lib.ops.shelf as shelf  # noqa: E402

STEPS = "teams/ui/work/steps.md"
PLAN = "teams/ops/work/p/notes.md"
BASE = b"".join(b"%d\n" % i for i in range(1, 10))


class ShelfTestCase(SaverTestCase):

    #: Has a save noted already on which branch this memory is kept?
    kept_on_main = True

    def setUp(self):
        super().setUp()
        self.person("[core]\n\tautocrlf = false\n\teditor = true\n"
                    "[advice]\n\tdetachedHead = false\n")
        self.put(STEPS, BASE)
        self.put(PLAN, BASE)
        self.by_hand("the lists")
        if self.kept_on_main:
            self.save("ops")
        self.start = self.git("rev-parse", "HEAD")

    def again(self):
        """Everything as it was at the beginning, for the next round of a test."""
        self.git("switch", "-q", "-C", "main", self.start)
        if "side" in self.git("branch", "--list", "side"):
            self.git("branch", "-q", "-D", "side")
        for folder in self.folders():
            shelf.clear(folder)

    def without_a_server(self):
        self.git("remote", "remove", "origin")
        os.unlink(self.clone.memfor + "/branch")
        self.save("ops")

    def give_a_shelf(self):
        """The real one: below the home of this test."""

    # --- the shelf
    def folders(self):
        found = glob.glob(os.path.join(shelf.private(), "*", "aside", "*"))
        return sorted(found, key=lambda f: int(os.path.basename(f)))

    def kept(self, name):
        """The texts of this file in all entries, the oldest entry first."""
        return [shelf.text_of(folder, f) for folder in self.folders()
                for f in shelf.held_in(folder) if f == name]

    def sentence(self, team="ops"):
        """What a save, the status and the start of a chat say about the shelf."""
        said = shelf.lies(self.clone, team)
        return said and (said[1]["n"], said[1]["file"])

    # --- the person's git
    def edit(self, line, word):
        """One commit that changes this line of the steps."""
        rows = self.read(STEPS).split(b"\n")
        rows[line - 1] = b"%d %s" % (line, word.encode())
        self.put(STEPS, b"\n".join(rows))
        self.git("commit", "-q", "-a", "-m", "%s %d" % (word, line))

    def clashes(self, how):
        """`how` clashes at line 2 and, after the first `--continue`, at line 6."""
        self.git("switch", "-q", "-c", "side")
        self.edit(2, "side")
        self.edit(6, "side")
        self.git("switch", "-q", "main")
        self.edit(2, "mine")
        self.edit(6, "mine")
        if how == "revert":
            self.edit(2, "later")
            self.edit(6, "later")
        if how == "am":
            self.git("format-patch", "-q", "-2", "side", "-o", self.folder("patches"))
        self.typed(how, *{
            "rebase": ["side"], "merge": ["--no-edit", "side"],
            "cherry-pick": ["side~2..side"],
            "revert": ["--no-edit", "HEAD~3", "HEAD~2"],
            "am": ["-3", *sorted(glob.glob(os.path.join(self.tmp, "patches", "*")))],
        }[how])
        self.assertTrue(self.clash(), how)

    def typed(self, *words):
        return plain_git(self.repo, *words)

    def clash(self):
        return self.git("ls-files", "-u")

    def solve(self):
        self.put(STEPS, b"".join(
            row for row in self.read(STEPS).splitlines(True)
            if row[:3] not in (b"<<<", b"===", b">>>", b"|||")))
        self.git("add", "-A")
