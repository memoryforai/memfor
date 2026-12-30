"""Owning unit file for `agentware_lib.ops.shelf` (R-MOD-06): my text that git does
not have, on this computer and nowhere else.
"""

import os
import subprocess
import sys
import unittest
from unittest import mock

from tests.unit.ops._gitenv_support import SCRIPTS, gitenv
from tests.unit.ops._shelf_support import PLAN, ShelfTestCase

import agentware_lib.core.wholefile as wholefile  # noqa: E402
import agentware_lib.ops.shelf as shelf  # noqa: E402

LIST = "teams/ops/list.md"

MANY = """
import sys
sys.path.insert(0, sys.argv[1])
import agentware_lib.ops.gitenv as gitenv, agentware_lib.ops.shelf as shelf
clone = gitenv.Clone(sys.argv[2])
for i in range(20):
    shelf.lay(clone, "teams/ops/x.md", b"%s %d" % (sys.argv[3].encode(), i))
"""


class PlaceTest(ShelfTestCase):
    kept_on_main = False

    def ids(self, *files, **how):
        """The folder below the private one: the id of the team."""
        return [os.path.relpath(shelf.place(self.clone, f, **how), shelf.private())
                .split(os.sep)[0] for f in files]

    def test_the_shelf_lies_outside_the_memory(self):
        """So no push and no .gitignore can publish it."""
        self.assertEqual(shelf.place(self.clone, LIST), os.path.join(
            self.home, ".memfor", "private", "id-ops", "aside"))
        shared, registry = self.ids("shared/rule.md", "teams/registry.json")
        self.assertEqual(shared, registry)
        self.assertNotIn(shared, ("id-ops", "id-ui", "shared"))

    def test_the_home_is_asked_at_each_call(self):
        new = self.folder("another home")
        with mock.patch.dict(os.environ, HOME=new, USERPROFILE=new):
            self.assertTrue(shelf.place(self.clone, LIST).startswith(new))

    def test_the_id_of_the_commit_that_is_asked(self):
        self.note("ops", ".team-id", "id-new\n")
        self.assertEqual(self.ids(LIST), ["id-new"])
        self.assertEqual(self.ids(LIST, rev="HEAD"), ["id-ops"])
        os.unlink(self.path("teams/ops/.team-id"))
        self.assertEqual(self.ids(LIST), ["id-ops"], "git still has it")

    def test_a_team_that_is_gone_and_another_one_has_its_name(self):
        self.note("ops", ".team-id", "id-new\n")
        self.by_hand()
        for how in ({}, {"rev": "HEAD^"}):
            self.assertEqual(self.ids(LIST, gone="HEAD", **how), ["id-new"])
        self.assertEqual(self.ids(LIST, rev="HEAD^"), ["id-ops"])
        self.assertEqual(self.ids(LIST, rev="HEAD^", gone="HEAD^:teams/ui"), ["id-ops"],
                         "nobody has its name")

    def test_the_entries_of_a_team_that_was_made_anew(self):
        """The attack of task 16: nobody asked for the old id, so no save named them."""
        folder = shelf.lay(self.clone, LIST, b"mine\n")
        self.assertEqual(self.sentence(), (1, LIST))
        self.note("ops", ".team-id", "id-new\n")
        self.assertEqual(self.sentence(), (1, LIST))
        self.assertIsNone(self.sentence("ui"))
        shelf.lay(self.clone, LIST, b"more\n")
        self.assertEqual(len(shelf.lying(self.clone, "ops")), 2)
        self.note("platform", ".team-id", "id-ops\n")  # it has only another name
        self.assertEqual(len(shelf.lying(self.clone, "ops")), 1)
        self.assertEqual(shelf.lying(self.clone, "platform"), [folder])
        os.unlink(self.path("teams/platform/.team-id"))
        with open(self.clone.memfor + "/team-ids", "w") as f:
            f.write("[3]")
        self.assertEqual(len(shelf.lying(self.clone, "ops")), 1, "a broken list is empty")

    def test_the_id_goes_before_anybody_has_looked(self):
        """Found on 29 December in a week of random acts: somebody deletes `.team-id` and
        commits that by hand, and the entries of the team were named no more.
        """
        shelf.lay(self.clone, LIST, b"mine\n")
        os.unlink(self.path("teams/ops/.team-id"))
        self.by_hand()
        self.assertEqual(self.sentence(), (1, LIST))
        with mock.patch.object(shelf.wholefile, "write_whole", side_effect=OSError(28, "full")):
            with self.assertRaises(shelf.gitenv.GitError):
                shelf.lay(self.clone, LIST, b"no room\n")
        with mock.patch.object(shelf, "_met", side_effect=OSError(28, "full")):
            shelf.lay(self.clone, LIST, b"the text counts\n")

    def test_a_team_without_an_id_has_a_place_of_its_own(self):
        one, two = self.ids("teams/old/a.md", "teams/older/a.md")
        self.assertRegex(one, r"^[0-9a-f]{20}$")
        self.assertNotEqual(one, two)
        self.assertEqual(self.ids("teams/old/b.md"), [one])

    def test_a_team_id_cannot_lead_out_of_the_shelf(self):
        for bad in ("../../..", "a/b", "/etc", "C:\\x", "con", "..", "x" * 300):
            self.note("ops", ".team-id", bad + "\n")
            with self.subTest(id=bad):
                number = self.ids(LIST)[0]
                self.assertRegex(number, r"^[0-9a-f]{20}$")

    def test_a_clone_without_its_first_commit(self):
        new = self.folder("new")
        gitenv.git(new, "init", "-q", "-b", "main")
        folder = shelf.lay(gitenv.Clone(new), "teams/ops/a.md", b"a\n")
        self.assertEqual(shelf.text_of(folder, "teams/ops/a.md"), b"a\n")


class LayTest(ShelfTestCase):
    kept_on_main = False

    def test_the_shelf_never_overwrites(self):
        texts = [b"a%d\n" % i for i in range(3)]
        for text in texts:
            shelf.lay(self.clone, LIST, text)
        self.assertEqual(self.kept(LIST), texts)
        self.assertEqual(self.sentence(), (3, LIST))

    def test_a_number_never_comes_back(self):
        """Also if the clock of this computer was set back."""
        first = shelf.lay(self.clone, LIST, b"1\n")
        with mock.patch.object(shelf.time, "time_ns", return_value=5):
            second = shelf.lay(self.clone, LIST, b"2\n")
        self.assertEqual(self.folders(), [first, second])

    def test_two_processes_get_two_numbers(self):
        running = [subprocess.Popen([sys.executable, "-c", MANY, SCRIPTS, self.repo,
                                     str(i)]) for i in range(4)]
        self.assertEqual([p.wait() for p in running], [0] * 4)
        self.assertEqual(len(set(self.kept("teams/ops/x.md"))), 80)

    def fails_at(self, condition, number, why):
        real = wholefile.write_whole

        def write(path, text, *more):
            if condition(path.replace(os.sep, "/")):
                raise OSError(number, why)
            real(path, text, *more)
        return mock.patch.object(wholefile, "write_whole", write)

    def test_a_name_that_the_shelf_cannot_hold(self):
        """It is longer there. The text gets a short name, its real path beside it."""
        with self.fails_at(lambda p: p.endswith("/" + LIST), 63, "File name too long"):
            folder = shelf.lay(self.clone, LIST, b"mine\n")
        self.assertEqual(sorted(n[:5] for n in os.listdir(folder)), ["text-", "text-"])
        self.assertEqual(self.kept(LIST), [b"mine\n"])
        self.assertEqual(shelf.entries(self.clone, "ops")[0].files, [LIST])
        shelf.lay(self.clone, LIST, b"newer\n", into=folder)
        self.assertEqual(self.kept(LIST), [b"newer\n"], "one file has one place")

    def test_the_longest_name_that_a_note_can_have(self):
        name = "teams/ops/" + "a" * 252 + ".md"
        folder = shelf.lay(self.clone, name, b"mine\n")
        self.assertEqual(shelf.text_of(folder, name), b"mine\n")

    def test_the_shelf_cannot_be_written(self):
        """The error names the file, and no half entry stays."""
        with self.fails_at(lambda p: "/aside/" in p, 28, "No space left on device"):
            with self.assertRaisesRegex(gitenv.GitError, "list.md cannot be laid on "
                                        "the shelf: No space left on device"):
                shelf.lay(self.clone, LIST, b"mine\n")
        self.assertEqual(self.folders(), [])
        self.write(os.path.join(self.home, "in the way"), "x")
        with mock.patch.object(shelf, "private",
                               lambda: os.path.join(self.home, "in the way")):
            self.assertRaisesRegex(gitenv.GitError, "list.md cannot be laid", shelf.lay,
                                   self.clone, LIST, b"mine\n")

    def test_a_note_that_is_called_like_a_slip(self):
        folder = shelf.lay(self.clone, shelf.SLIP, b"a note\n")
        self.assertEqual((shelf.held_in(folder), shelf.slip(folder)), ([shelf.SLIP], {}))
        self.assertEqual(shelf.text_of(folder, shelf.SLIP), b"a note\n")


class EntriesTest(ShelfTestCase):
    kept_on_main = False

    def slip(self, folder, **change):
        data = {"clone": self.clone.top, "of": "x", "what": "you had an open rebase",
                "files": {}, "lost": [], "past": [], "closed": False, "stops": {},
                "in": {}, "folder": folder}
        shelf.put_slip(dict(data, **change))

    def test_an_empty_shelf_asks_no_git(self):
        with mock.patch.object(gitenv, "git", side_effect=AssertionError):
            self.assertIsNone(shelf.lies(self.clone, "ops"))

    def test_a_team_sees_its_own_and_what_lies_in_no_team(self):
        for name in (LIST, "teams/ui/list.md", "shared/rule.md"):
            shelf.lay(self.clone, name, b"x\n")
        seen = [e.files[0] for e in shelf.entries(self.clone, "ops")]
        self.assertEqual(seen, [LIST, "shared/rule.md"])
        self.assertEqual(self.sentence(), (2, "shared/rule.md"))

    def test_a_copy_counts_only_with_what_lies_nowhere_else(self):
        folder = shelf.lay(self.clone, LIST, b"x\n")
        self.assertEqual(shelf.entries(self.clone, "ops")[0].why,
                         "lost against the server's text")
        self.slip(folder)
        self.assertEqual(shelf.entries(self.clone, "ops")[0].why,
                         "written while you had an open rebase")
        self.assertIsNone(self.sentence())
        self.slip(folder, lost=[LIST])
        self.assertEqual(self.sentence(), (1, LIST))

    def test_the_clone_of_a_copy_is_gone(self):
        """And all that git had there with it. "Access denied" is no "gone"."""
        folder = shelf.lay(self.clone, LIST, b"x\n")
        self.slip(folder, clone=os.path.join(self.tmp, "gone"))
        self.assertEqual(self.sentence(), (1, LIST))
        with mock.patch.object(shelf, "is_there", side_effect=PermissionError(13, "no")):
            self.assertIsNone(self.sentence())

    def test_a_broken_slip_makes_an_entry_of_its_own_weight(self):
        folder = shelf.lay(self.clone, LIST, b"x\n")
        for text in ("", "{", "[]", '{"clone": 1}', "[" * 100000):
            self.write(os.path.join(folder, shelf.SLIP), text)
            with self.subTest(text=text[:9]):
                self.assertEqual((shelf.slip(folder), self.sentence()), ({}, (1, LIST)))

    def test_what_a_killed_write_leaves_is_no_text(self):
        folder = shelf.lay(self.clone, PLAN, b"x\n")
        self.write(os.path.join(folder, "teams", "ops", ".tmp-0a1b2c3d"), "half")
        self.write(os.path.join(folder, ".tmp-0a1b2c3d"), "half")
        self.assertEqual(shelf.held_in(folder), [PLAN])
        os.makedirs(os.path.join(os.path.dirname(folder), "1"))
        self.assertEqual(len(shelf.entries(self.clone, "ops")), 1, "an empty entry")

    def test_a_text_that_cannot_be_read_is_not_gone(self):
        folder = shelf.lay(self.clone, LIST, b"x\n")
        with mock.patch("builtins.open", side_effect=PermissionError(13, "no")):
            self.assertRaises(PermissionError, shelf.text_of, folder, LIST)
        self.assertIsNone(shelf.text_of(folder, "teams/ops/other.md"))

    def test_an_entry_is_cleared_whole_or_not_at_all(self):
        folder, other = (shelf.lay(self.clone, LIST, t) for t in (b"1\n", b"2\n"))
        with mock.patch.object(shelf.shutil, "rmtree"):  # killed in the middle
            self.assertTrue(shelf.clear(folder))
        self.assertEqual(shelf.lying(self.clone, "ops"), [other])
        self.assertFalse(shelf.clear(folder))
        self.assertTrue(shelf.clear(other))
        self.assertEqual(os.listdir(os.path.dirname(other)), [])


if __name__ == "__main__":
    unittest.main()
