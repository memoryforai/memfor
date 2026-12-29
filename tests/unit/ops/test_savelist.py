"""Owning unit file for `agentware_lib.ops.savelist` (R-MOD-06).

The outcome of a whole save stands in `test_saver.py`; here is what the list itself
answers.
"""

import os
import unittest
from unittest import mock

from tests._paths import link_folder
from tests.unit.ops._gitenv_support import gitenv
from tests.unit.ops._saver_support import BAD_NAME, LIST, SaverTestCase

import agentware_lib.ops.gitobjects as gitobjects  # noqa: E402
import agentware_lib.ops.savelist as savelist  # noqa: E402

OPS = "teams/ops/"


class ListedTest(SaverTestCase):

    def listed(self, area=OPS):
        known = gitenv.names(self.repo, "ls-files", "-z", "--", *self.clone.mem)
        return savelist.listed(self.clone, area, known)

    def test_changed_new_and_deleted(self):
        self.put(OPS + "list.md", "x\n")
        self.note("ops", "new/deep.md")
        self.note("ui", "his.md")
        os.unlink(self.path(OPS + ".team-id"))
        go, no = self.listed()
        self.assertEqual((sorted(go), no),
                         ([OPS + ".team-id", OPS + "list.md", OPS + "new/deep.md"], []))
        self.assertEqual(savelist.missing(self.clone, go), [OPS + ".team-id"])

    def test_a_file_beside_the_teams_goes_along_only_if_it_is_named(self):
        for name in ("teams/registry.json", "teams/other.json"):
            self.put(name, "{}\n")
        known = gitenv.names(self.repo, "ls-files", "-z", "--", *self.clone.mem)
        self.assertEqual(self.listed(), ([], []))
        self.assertEqual(
            savelist.listed(self.clone, OPS, known, ("teams/registry.json",)),
            (["teams/registry.json"], []))

    def test_side_files_and_local_files_are_not_even_named(self):
        for name in (".tmp-0a1b2c3d", "index.json", ".index.lock", "work/p/.loop/state"):
            self.note("ops", name)
        self.assertEqual(self.listed(), ([], []))

    def test_which_files_of_a_hook_may_stay(self):
        """Those that a save of this team would take along itself."""
        def row(name, text="x\n", old=None):
            return self.put(name, text), (old, ("100644", "1" * 40))
        self.put(OPS + ".gitignore", "secret.md\n")
        rows = dict([row(OPS + "TOC.md"), row(OPS + "talk.har"), row(OPS + "secret.md"),
                     row(OPS + "index.json"), row(OPS + "big.md", "x" * 300000),
                     row("teams/ui/a.md"), row("README.md"), row(OPS + BAD_NAME)])
        rows[OPS + "gone.md"] = ("100644", "1" * 40), None
        self.assertEqual(savelist.may_stay(self.clone, OPS, rows), {OPS + "TOC.md"})

    def test_a_filter_has_to_be_there_and_to_work(self):
        """The attack of task 16: git takes the plain text if a filter fails."""
        name = self.note("ops", "vault/a.md")
        self.put(".gitattributes", "teams/ops/vault/** filter=vault\n")
        why = "its filter `vault` is not set up on this computer"
        self.assertEqual(self.listed(), ([], [(name, why)]))
        self.git("config", "filter.vault.clean", "")
        self.assertEqual(self.listed(), ([], [(name, why)]))
        self.git("config", "filter.vault.clean", "tr a-z A-Z")
        # Some computers have `lfs` for everybody, in git's settings of the system.
        self.assertEqual([x for x in savelist.filters(self.clone) if x != "lfs"], ["vault"])
        self.assertEqual(self.listed(), ([name], []))
        self.save("ops")
        self.assertEqual(self.text(name), b"N\n")
        self.git("config", "filter.vault.clean", "exit 1")
        self.put(name, "more\n")
        other = self.note("ops", "n.md")
        answer = self.save("ops", other)
        self.assertIn("left out: " + name, self.told(answer))
        self.assertEqual((self.text(name), self.text(other)), (b"N\n", b"n\n"))

    def test_a_line_without_a_name_for_its_filter(self):
        """The attack of task 16: `filter=` answers with an empty word, and the names of
        all files behind it were read as filters.
        """
        plain, secret = self.note("ops", "a.md"), self.note("ops", "b.md")
        self.put(".gitattributes", "a.md filter= diff= text\nb.md filter=vault\n")
        self.assertEqual(self.listed(), ([plain], [(
            secret, "its filter `vault` is not set up on this computer")]))

    def test_git_is_told_not_to_look(self):
        for word in ("skip-worktree", "assume-unchanged"):
            with self.subTest(word):
                self.git("update-index", "--" + word, OPS + "list.md")
                self.assertIn("git update-index", savelist.flagged(self.clone, OPS + "list.md"))
                self.git("update-index", "--no-" + word, OPS + "list.md")
                self.assertIsNone(savelist.flagged(self.clone, OPS + "list.md"))

    def test_an_id_that_git_has_left_out_is_not_lost(self):
        """`git sparse-checkout` deletes nothing."""
        self.git("update-index", "--skip-worktree", OPS + ".team-id")
        os.unlink(self.path(OPS + ".team-id"))
        self.assertFalse(savelist.lost_id(self.clone, "ops"))
        self.git("update-index", "--no-skip-worktree", OPS + ".team-id")
        self.assertTrue(savelist.lost_id(self.clone, "ops"))

    def test_a_folder_that_leads_to_another_memory(self):
        """git goes into a junction of Windows and lists each note there as a new one of
        mine. So it is asked here on every system what it would answer."""
        self.note("ui", "deep/his.md")
        self.note("ui", "deep/more.md")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "x")
        link_folder(self.path("teams/ui/deep"), self.path(OPS + "linked"))
        want = ([], [(OPS + "linked", "a link")])
        self.assertEqual(self.listed(), want)
        there = [OPS + "linked/his.md", OPS + "linked/more.md"]
        with mock.patch.object(savelist, "_pending", lambda *_: (there, set())):
            self.assertEqual(self.listed(), want)
        for path in there:
            self.assertEqual(savelist.left_out(self.clone, path), "behind a link")

    def test_what_is_taken_out_at_this_moment(self):
        """`git rm --cached` was typed, the line in .gitignore not yet."""
        self.git("rm", "-q", "--cached", OPS + "list.md")
        half = [], [(OPS + "list.md", savelist.HALF_OUT)]
        self.assertEqual(self.listed(), half, "nobody puts it back")
        self.put(".gitignore", "list.md\n")
        self.assertEqual(self.listed(), half, "the save takes it out before it lists")
        self.git("add", "-f", OPS + "list.md")
        self.assertEqual(self.listed(), ([], []))

    def test_an_old_file_with_a_bad_name_goes_on(self):
        self.note("ops", BAD_NAME)
        self.assertEqual([f for f, _ in self.listed()[1]], [OPS + BAD_NAME])
        self.git("add", "-f", OPS + BAD_NAME)
        self.git("commit", "-q", "-m", "by an older engine")
        self.note("ops", BAD_NAME, "more\n")
        self.assertEqual(self.listed(), ([OPS + BAD_NAME], []))

    def test_a_sink_has_no_limit(self):
        sink = self.note("ops", "fleet/ana.jsonl", "x" * 300000)
        self.assertEqual(self.listed(), ([sink], []))

    def test_a_folder_that_has_taken_the_name_of_a_note(self):
        os.unlink(self.path(OPS + "list.md"))
        inside = self.note("ops", "list.md/inside.md")
        go, no = self.listed()
        self.assertEqual((go, no), ([inside],
                                    [(OPS + "list.md", "a folder has taken its name")]))


class HeldTest(SaverTestCase):

    def test_only_the_file_that_has_the_text_holds_the_deletion(self):
        gone = [OPS + "list.md", "teams/ui/list.md"]
        self.note("ops", "a.pdf", LIST.replace(b"\n", b"\r\n") + b"more\r\n")
        self.note("ops", "b.pdf", "something else\n")
        no = [(OPS + "b.pdf", "x"), (OPS + "a.pdf", "x")]
        self.assertEqual(savelist.only_renamed(self.clone, gone, no),
                         dict.fromkeys(gone, OPS + "a.pdf"))
        self.assertEqual(savelist.only_renamed(self.clone, gone, []), {})

    def test_a_note_inside_a_git_folder_of_its_own(self):
        gitenv.git(self.tmp, "init", "-q", self.path(OPS + "tool"))
        self.note("ops", "tool/deep/list.md", LIST)
        self.assertEqual(
            savelist.only_renamed(self.clone, [OPS + "list.md"], [(OPS + "tool/", "x")]),
            {OPS + "list.md": OPS + "tool/"})

    def test_a_bad_name_holds_the_deletions_of_its_team(self):
        new = OPS + BAD_NAME
        gone = [OPS + "list.md", "teams/ui/list.md"]
        self.assertEqual(savelist.named_badly(self.clone, gone, [(new, "x")], []),
                         {OPS + "list.md": new})
        self.assertEqual(savelist.named_badly(self.clone, gone, [(new, "x")], [new]), {})

    def test_a_waiting_list_that_cannot_be_read_is_empty(self):
        os.makedirs(os.path.dirname(self.clone.missing), exist_ok=True)
        for text in ("{", "[1, 2]", '{"a": 1}'):
            self.write(self.clone.missing, text)
            os.unlink(self.path(OPS + "list.md"))
            hold = savelist.emptied(self.clone, "ops", OPS, [OPS + "list.md"],
                                    [OPS + "list.md"], {}, True)
            self.assertEqual(hold, set(), "one deleted note is an ordinary deletion")
            self.note("ops", "list.md", LIST)


if __name__ == "__main__":
    unittest.main()
