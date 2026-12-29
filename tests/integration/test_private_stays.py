"""What was private on this computer stays private, whatever the others do: one table.

Down: how a file was protected, by a line of an ignore file or by a filter that encrypts
it. Across: what happens to that line. In each cell there are three files: one that was
there before, one that is away while it happens, and one that is written later. None of
their texts may reach the server, each of them is named, the other notes go on, and
`git add` releases a file, only that one. A cell that cannot be says why.
"""

import os
import unittest

from tests.unit.ops._gitenv_support import gitenv
from tests.unit.ops._saver_support import At
from tests.unit.ops._send_support import SendTestCase

OPS, NEW = "teams/ops/", "teams/platform/"
SECRET = "Ana earns %d\n"


class Shield:
    """One way to protect the files in `private/` of the team `ops`."""

    def __init__(self, path, line, against, filtered=False):
        self.path, self.line, self.against = path, line, against
        self.filtered = filtered

    #: Of others: a line that lies in git. Else it is the person's own.
    @property
    def shared(self):
        return self.path.startswith((".gitignore", ".gitattributes", "teams/"))


SHIELDS = {
    "a line at the top": Shield(".gitignore", "private/", "!private/"),
    "a line at the top with the team's name": Shield(
        ".gitignore", "/teams/ops/private/*.md", "!/teams/ops/private/*.md"),
    "a line of the team": Shield(OPS + ".gitignore", "private/", "!private/"),
    "the clone's own list": Shield(".git/info/exclude", "/teams/ops/private/", "!private/"),
    "the person's own list": Shield("~", "/teams/o*/private/*.md", "!private/*.md"),
    "a filter at the top": Shield(
        ".gitattributes", "/teams/ops/private/** filter=vault",
        "/teams/ops/private/** -filter", True),
    "a filter of the team": Shield(
        OPS + ".gitattributes", "private/** filter=vault", "private/** !filter", True),
}
FIRST = "# what is private\nlogs/\n"
HIS_ALONE = "no news can touch a line that is in no commit"


class PrivateStaysTest(SendTestCase):

    def cell(self, shield, act):
        self.team, self.shield = OPS, shield
        self.day = 1000
        # Only here: a colleague without it has the encrypted text in his folder.
        self.git("config", "filter.vault.clean", "tr a-z n-za-m")
        self.git("config", "filter.vault.smudge", "tr n-za-m a-z")
        self.lines(FIRST + shield.line + "\n", send=True)
        self.note("ops", "private/pay.md", SECRET % 1)
        self.note("ops", "private/away.md", SECRET % 2)
        self.assertSent(self.saves("ops", self.note("ops", "first.md")))
        self.assertEqual(self.on_the_server(), [])
        away = os.path.join(self.tmp, "away.md")
        os.rename(self.path(OPS + "private/away.md"), away)
        if shield.filtered:  # git has this file: it is no deletion
            self.git("checkout", "-q", "--", OPS + "private/away.md")
            for name in ("private/pay.md", "private/away.md"):
                os.utime(self.path(OPS + name), (1e9, 1e9))
            self.git("update-index", "-q", "--refresh")  # so git need not read them again
        act(self)
        self.look("pay.md")
        os.makedirs(self.path(self.team + "private"), exist_ok=True)
        os.replace(away, self.path(self.team + "private/away.md"))
        self.look("away.md", "pay.md")
        self.look("later.md", "pay.md", "away.md")
        self.look("later.md")
        if not self.still_shown(self.team + "private/later.md"):
            return  # the line is there still, or moved along: it is private as before
        self.git("add", self.team + "private/later.md")
        self.saves(self.name(), self.note(self.name(), "last.md"))
        self.assertIn(b"earns", self.there(self.team + "private/later.md"))
        self.assertEqual(self.on_the_server(), [self.team + "private/later.md"])

    def name(self):
        return self.team.split("/")[1]

    def look(self, *names):
        """Somebody writes into these files, and a command saves another note."""
        self.day += 10
        files = [self.put(self.team + "private/" + name, SECRET % (self.day + n))
                 for n, name in enumerate(names)]
        note = self.note(self.name(), "n%d.md" % self.day)
        self.saves(self.name(), note)
        self.assertEqual(self.on_the_server(), [], self.told(self.saved))
        self.assertEqual(self.there(note), b"n\n", self.words(self.sent))
        if self.still_shown(files[0]):
            self.assertIn("left out: %sprivate/" % self.team, self.told(self.saved))
            self.assertIn("type  git add  and its name", self.told(self.saved))
        for n, name in enumerate(files):
            self.assertEqual(self.read(name), (SECRET % (self.day + n)).encode())

    def still_shown(self, path):
        """Does git show it, or give its plain text, so that memfor has held it?"""
        if self.shield.filtered:
            said = self.git("check-attr", "filter", "--", path)
            return not said.endswith(": vault")
        return bool(self.git("status", "--porcelain", "-uall", "--", path))

    def on_the_server(self):
        """The files whose plain text the server has, in any commit."""
        names = gitenv.names(self.hub, "log", "--all", "--format=", "-z", "--name-only")
        return sorted({name for name in set(names) for commit in gitenv.line(
            self.hub, "log", "--all", "--format=%H", "--", name).split()
            if name and b"earns" in gitenv.git(
                self.hub, "cat-file", "blob", commit + ":" + name, ok=False).stdout})

    def lines(self, text, send=False, folder=None):
        """The file of the shield gets this text."""
        path = self.shield.path
        full = (os.path.join(self.home, "own-list") if path == "~"
                else os.path.join(folder or self.repo, *path.split("/")))
        if path == "~":
            self.person("[core]\n\texcludesFile = %s\n" % self.slashes(full))
        with open(full, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        if send and self.shield.shared:
            self.by_hand("lines")
            self.git("push", "-q")

    # --- what happens
    def he_changes(self, text, pull=True):
        name = self.shield.path if self.shield.shared else OPS + ".gitignore"
        self.he({name: text})
        if pull:
            self.send("ops")

    def line_goes(self):
        self.he_changes(FIRST)

    def the_file_goes(self):
        self.he_changes(None)

    def an_opposite_comes(self):
        front = FIRST + (self.shield.line + "\n" if self.shield.shared else "")
        self.he_changes(front + self.shield.against + "\n")

    def renamed(self):
        gitenv.git(self.his, "pull", "-q", "--ff-only")
        os.rename(os.path.join(self.his, "teams", "ops"),
                  os.path.join(self.his, "teams", "platform"))
        self.he({NEW + "more.md": "x\n"})
        self.send("ops")
        self.team = NEW

    def both_at_once(self):
        gitenv.git(self.his, "pull", "-q", "--ff-only")
        self.lines(FIRST, folder=self.his)
        self.renamed()

    def one_after_the_other(self):
        self.line_goes()
        self.look("between.md")  # not one that git has: with an open text the news wait
        self.renamed()

    def pulled_by_hand(self):
        self.note("ops", "private/pay.md", SECRET % 3)  # after the last save
        self.he_changes(FIRST, pull=False)
        self.git("pull", "-q", "--no-rebase", "--ff-only")

    def renamed_and_pulled_by_hand(self):
        gitenv.git(self.his, "pull", "-q", "--ff-only")
        os.rename(os.path.join(self.his, "teams", "ops"),
                  os.path.join(self.his, "teams", "platform"))
        self.he({NEW + "more.md": "x\n"})
        if self.shield.filtered:
            self.git("checkout", "-q", "--", ".")
        self.git("pull", "-q", "--no-rebase", "--ff-only")
        self.team = NEW

    def another_branch(self):
        """He merges a branch that has no such line."""
        self.git("switch", "-q", "-c", "other")
        self.lines(FIRST)
        self.git("commit", "-q", "-m", "x", "--", self.shield.path)
        self.git("switch", "-q", "main")
        self.git("merge", "-q", "--no-ff", "--no-edit", "other")

    def a_clash(self):
        """Both have changed the same lines, and theirs stand."""
        self.lines(FIRST.replace("logs/", "drafts/") + self.shield.line + "\n")
        self.git("commit", "-q", "-m", "mine", "--", self.shield.path)
        self.he_changes(FIRST.replace("logs/", "log/"))

    def own_line_beside(self):
        """The person has taken out another line here, and not saved that."""
        self.he_changes(FIRST + "x.log\n" + self.shield.line + "\n")
        self.put("teams/ui/.gitignore", "drafts/\n")
        self.by_hand("ui")
        self.git("push", "-q")
        self.put("teams/ui/.gitignore", "!keep.log\n")
        self.line_goes()

    def an_opposite_line_beside(self):
        """It stands above the line, so it says nothing as long as that one is there."""
        front = FIRST + self.shield.against + "\n"
        self.he_changes(front + self.shield.line + "\n")
        self.look("between.md")
        self.he_changes(front)

    def filter_without_a_name(self):
        """`filter=` switches it off, and git answers with an empty word."""
        self.he_changes(FIRST + self.shield.line.replace("=vault", "=") + "\n")

    def pulled_in_the_middle(self):
        """The person types it while a save lists the files."""
        self.he_changes(FIRST, pull=False)
        note = self.note("ops", "meanwhile.md")
        with At(lambda: self.git("pull", "-q", "--no-rebase", "--ff-only"),
                before=lambda words: "--untracked-files=all" in words) as at:
            self.saves("ops", note)
        self.assertTrue(at.done)
        self.assertEqual(self.on_the_server(), [], self.told(self.saved))
        self.assertEqual(self.there(note), b"n\n", self.words(self.sent))

    def an_open_line_in_the_stash(self):
        self.line_goes()
        self.lines(FIRST + self.shield.line + "\n")
        self.saves("ui", self.note("ui", "beside.md"))
        self.git("stash", "-q", "--", self.shield.path)

    def a_word_taken_back(self):
        """`git add`, a save of another team, `git reset`."""
        self.line_goes()
        self.git("add", OPS + "private/pay.md")
        self.saves("ui", self.note("ui", "beside.md"))
        self.git("reset", "-q", "--", OPS + "private/pay.md")

    def theirs_for_an_open_line(self):
        """The line stands only in the open folder. git takes no news over that, so the
        person has to put the file back first.
        """
        self.line_goes()
        self.lines(FIRST + self.shield.line + "\n")
        self.saves("ui", self.note("ui", "beside.md"))
        self.he_changes(FIRST + "x.log\n", pull=False)
        self.git("checkout", "-q", "--", self.shield.path)
        self.git("pull", "-q", "--no-rebase")


#: {what happens: (the act, {why it cannot be: these shields})}
OWN = {"the clone's own list", "the person's own list"}
ACTS = {
    "the line goes": (PrivateStaysTest.line_goes, {HIS_ALONE: OWN}),
    "the whole file goes": (PrivateStaysTest.the_file_goes, {HIS_ALONE: OWN}),
    "an opposite line comes": (PrivateStaysTest.an_opposite_comes, {}),
    "the team has a new name": (PrivateStaysTest.renamed, {}),
    "both at once": (PrivateStaysTest.both_at_once, {HIS_ALONE: OWN}),
    "one after the other": (PrivateStaysTest.one_after_the_other, {HIS_ALONE: OWN}),
    "pulled by hand": (PrivateStaysTest.pulled_by_hand, {HIS_ALONE: OWN}),
    "new name, pulled by hand": (PrivateStaysTest.renamed_and_pulled_by_hand, {}),
    "another branch is merged": (PrivateStaysTest.another_branch, {HIS_ALONE: OWN}),
    "both have changed it": (PrivateStaysTest.a_clash, {HIS_ALONE: OWN}),
    "an own change beside it": (PrivateStaysTest.own_line_beside, {HIS_ALONE: OWN}),
    "theirs for an open line": (PrivateStaysTest.theirs_for_an_open_line, {HIS_ALONE: OWN}),
    "an opposite line beside it": (PrivateStaysTest.an_opposite_line_beside, {HIS_ALONE: OWN}),
    "a filter without a name": (PrivateStaysTest.filter_without_a_name, {
        "only a filter has a name": {how for how, x in SHIELDS.items() if not x.filtered}}),
    "pulled in the middle": (PrivateStaysTest.pulled_in_the_middle, {HIS_ALONE: OWN}),
    "an open line in the stash": (PrivateStaysTest.an_open_line_in_the_stash, {
        HIS_ALONE: OWN}),
    "a word taken back": (PrivateStaysTest.a_word_taken_back, {HIS_ALONE: OWN}),
}


def _fill(case):
    """One test for each cell of the table. On Windows, where each git takes a tenth of a
    second, only some of them, so that each row and each column is there: the questions to
    git are the same on every system, only the paths differ.
    """
    for number, (what, (act, never)) in enumerate(ACTS.items()):
        for place, (how, shield) in enumerate(SHIELDS.items()):
            if any(how in shields for shields in never.values()):
                continue
            if os.name == "nt" and (place - number) % 5:
                continue

            def test(self, shield=shield, act=act):
                self.cell(shield, act)

            test.__doc__ = "%s: %s" % (how, what)
            setattr(case, "test_%s__%s" % tuple(
                text.replace(" ", "_").replace("'", "").replace(",", "")
                for text in (what, how)), test)


_fill(PrivateStaysTest)

if __name__ == "__main__":
    unittest.main()
