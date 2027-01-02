"""Owning unit file for `agentware_lib.ops.formerly` (R-MOD-06).

Asked alone: which state was open here before a team got another name, and what its lists
said. What becomes of such a file in a save: `tests/unit/ops/test_savehome.py`.
"""

import os
import unittest

from tests.unit.ops.test_savehome import RenamedTestCase

import agentware_lib.ops.fetchedlook as fetchedlook  # noqa: E402
import agentware_lib.ops.formerly as formerly  # noqa: E402

FOLDER = "teams/ui/"


class LeftTest(RenamedTestCase):

    def test_the_folders_without_an_id(self):
        self.assertEqual(formerly.left(self.clone), [])
        self.he_renames()
        self.note("ui", "n.md")
        self.note(".hidden", "n.md")
        self.put("teams/a file.md", "x\n")
        self.news()
        self.assertEqual(formerly.left(self.clone), ["ui"])
        self.assertEqual(formerly.with_an_id(self.clone), ["ops", "ux"])


class LastStateTest(RenamedTestCase):

    def asked(self):
        return formerly.last_state(self.clone, FOLDER, fetchedlook.last_id(
            self.clone, FOLDER + ".team-id"))

    def test_the_commit_that_was_open(self):
        self.he_renames()
        before = self.git("rev-parse", "HEAD")
        self.news()
        self.assertEqual(self.asked(), before)
        # Saves since then, and a second name, change nothing of it.
        self.saves("ux", self.note("ux", "a.md"))
        self.he_renames("ux", "uy")
        self.news()
        self.assertEqual(self.asked(), before)

    def test_with_a_commit_of_my_own_it_is_mine(self):
        """Not the parent of the commit that renames: that one does not have it."""
        self.he_renames()
        self.note("ops", "own.md")
        self.by_hand("mine")
        mine = self.git("rev-parse", "HEAD")
        self.news()
        self.assertEqual(self.asked(), mine)

    def test_nobody_knows(self):
        self.he_renames()
        self.news()
        self.assertIsNone(formerly.last_state(self.clone, FOLDER, "id-of-nobody"))
        os.unlink(self.path(".git/logs/HEAD"))
        self.assertIsNotNone(self.asked(), "git reads the log of the branch then")
        os.unlink(self.path(".git/logs/refs/heads/main"))
        self.assertIsNone(self.asked())


class StatesTest(RenamedTestCase):
    """Every state in which the folder was still a team's counts: each can have had other
    lists."""

    def head(self):
        return self.git("rev-parse", "HEAD")

    def setUp(self):
        super().setUp()
        self.was = self.head()
        self.number = formerly.id_in(self.clone, "HEAD", FOLDER)

    def another_team_comes(self, number="id-new"):
        self.he_renames()
        self.he({FOLDER + ".team-id": number + "\n"})
        self.news()

    def others(self, now="id-new", noted=None):
        return formerly.of_others(self.clone, FOLDER, now, noted)

    def test_before_another_team_had_it(self):
        self.assertEqual(self.others(self.number), [], "it is this team's all the time")
        self.another_team_comes()
        self.assertEqual(self.others(), [self.was])
        self.assertEqual(formerly.of_this(self.clone, FOLDER, self.number), [self.was])
        self.assertEqual(self.others("id-of-a-third"), [self.head(), self.was])
        self.saves("ops", self.note("ops", "a.md"))
        self.assertEqual(self.others(), [self.was])

    def test_what_was_only_looked_at_comes_last(self):
        self.saves("ops", self.note("ops", "a.md"))
        mine = self.head()
        self.another_team_comes()
        now = self.git("rev-parse", "--abbrev-ref", "HEAD")
        self.git("checkout", "-q", "--detach", self.was)
        self.git("checkout", "-q", now)
        self.assertEqual(self.others(), [mine, self.was])
        self.assertEqual(formerly.last_state(self.clone, FOLDER, self.number), mine)

    def test_the_log_has_lost_its_beginning(self):
        """Three teams had the name, and the log names the second one only."""
        self.another_team_comes()
        log = self.path(".git/logs/HEAD")
        with open(log, encoding="utf-8") as f:
            last = f.readlines()[-1]
        with open(log, "w", encoding="utf-8", newline="\n") as f:
            f.write(last)
        self.he_renames("ui", "uz")
        self.he({FOLDER + ".team-id": "id-third\n"})
        self.news()
        for noted in (None, self.was):
            self.assertEqual({formerly.id_in(self.clone, c, FOLDER) for c in self.others(
                "id-third", noted)}, {self.number, "id-new"})

    def test_without_a_log(self):
        """The state that memfor has noted, and the one in the history."""
        self.saves("ops", self.note("ops", "a.md"))
        noted = self.head()
        self.another_team_comes()
        for name in ("HEAD", "refs/heads/main"):
            os.unlink(self.path(".git/logs/" + name))
        self.assertEqual(self.others(noted=noted)[0], noted)
        found = self.others()
        self.assertEqual([formerly.id_in(self.clone, c, FOLDER) for c in found],
                         [self.number] * len(found))
        self.assertTrue(found)
        self.assertEqual(formerly.of_this(self.clone, FOLDER, self.number), [])


class HeldBackTest(RenamedTestCase):

    def test_two_states_that_do_not_agree(self):
        """Any of them that ignored the file counts, and with two filters there is no right
        one."""
        commits, name = [], [FOLDER + "work/%s.md" % n for n in "abc"]
        for text in ("a.md filter=lock\nb.md filter=lock\n", "a.md filter=lock\nb.md filter=key\n"):
            self.put(".gitattributes", text)
            self.put(".gitignore", "c.md\n" if not commits else "")
            self.by_hand("lists")
            commits.append(self.git("rev-parse", "HEAD"))
        self.assertEqual(formerly.held_by_any(self.clone, commits, name),
                         dict(zip(name, ("lock", "", ""))))
        self.assertEqual(formerly.held_by_any(self.clone, [], name), {})

    def test_every_list_of_then_and_no_other(self):
        for place, text in ((".gitignore", "/teams/ui/work/top.md\n*.secret\n"),
                            (FOLDER + ".gitignore", "deep/\n"),
                            (FOLDER + "work/.gitignore", "near.md\n!open.secret\n"),
                            (FOLDER + ".gitattributes", "work/f*.md filter=lock\n")):
            self.put(place, text)
        self.by_hand("the lists")
        then = self.git("rev-parse", "HEAD")
        for place in (".gitignore", FOLDER + ".gitignore", FOLDER + "work/.gitignore",
                      FOLDER + ".gitattributes"):
            os.unlink(self.path(place))
        self.put(FOLDER + ".gitignore", "new.md\n")
        self.by_hand("other lists")
        self.put(".git/info/exclude", "/teams/ui/work/mine.md\n")
        files = {"top.md": "", "a.secret": "", "open.secret": None, "deep/x.md": "",
                 "near.md": "", "f1.md": "lock", "new.md": None, "mine.md": "", "n.md": None,
                 "with space\u00e9.md": None}
        before = self.git("status", "--porcelain")
        said = formerly.held_back(self.clone, then, [FOLDER + "work/" + f for f in files])
        self.assertEqual(said, {FOLDER + "work/" + f: how for f, how in files.items()
                                if how is not None})
        self.assertEqual(self.git("status", "--porcelain"), before)
        self.assertEqual(formerly.held_back(self.clone, then, []), {})
        self.assertEqual([n for n in os.listdir(self.clone.memfor) if n.startswith("tmp-")], [])


if __name__ == "__main__":
    unittest.main()
