"""Owning unit file for `agentware_lib.ops.savelist` (R-MOD-06).

The outcome of a whole save stands in `test_saver.py`; here is what the list itself
answers.
"""

import os
import shutil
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
        self.put(OPS + "work/list.md", "x\n")
        self.note("ops", "work/new/deep.md")
        self.note("ui", "his.md")
        os.unlink(self.path(OPS + ".team-id"))
        go, no = self.listed()
        self.assertEqual((sorted(go), no),
                         ([OPS + ".team-id", OPS + "work/list.md", OPS + "work/new/deep.md"], []))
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
        rows = dict([row(OPS + "work/TOC.md"), row(OPS + "work/talk.har"), row(OPS + "work/secret.md"),
                     row(OPS + "index.json"), row(OPS + "work/big.md", "x" * 300000),
                     row("teams/ui/work/a.md"), row("README.md"), row(OPS + "work/" + BAD_NAME)])
        rows[OPS + "work/gone.md"] = ("100644", "1" * 40), None
        self.assertEqual(savelist.may_stay(self.clone, OPS, rows), {OPS + "work/TOC.md"})

    def test_a_filter_has_to_be_there_and_to_work(self):
        """The attack of task 16: git takes the plain text if a filter fails."""
        name = self.note("ops", "work/vault/a.md")
        self.put(".gitattributes", "teams/ops/work/vault/** filter=vault\n")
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
                self.git("update-index", "--" + word, OPS + "work/list.md")
                self.assertIn("git update-index", savelist.flagged(self.clone, OPS + "work/list.md"))
                self.git("update-index", "--no-" + word, OPS + "work/list.md")
                self.assertIsNone(savelist.flagged(self.clone, OPS + "work/list.md"))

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
        self.git("rm", "-q", "--cached", OPS + "work/list.md")
        half = [], [(OPS + "work/list.md", savelist.HALF_OUT)]
        self.assertEqual(self.listed(), half, "nobody puts it back")
        self.put(".gitignore", "list.md\n")
        self.assertEqual(self.listed(), half, "the save takes it out before it lists")
        self.git("add", "-f", OPS + "work/list.md")
        self.assertEqual(self.listed(), ([], []))

    def test_an_old_file_with_a_bad_name_goes_on(self):
        self.note("ops", BAD_NAME)
        self.assertEqual([f for f, _ in self.listed()[1]], [OPS + "work/" + BAD_NAME])
        self.git("add", "-f", OPS + "work/" + BAD_NAME)
        self.git("commit", "-q", "-m", "by an older engine")
        self.note("ops", BAD_NAME, "more\n")
        self.assertEqual(self.listed(), ([OPS + "work/" + BAD_NAME], []))

    def test_a_sink_has_no_limit(self):
        sink = self.note("ops", "fleet/ana.jsonl", "x" * 300000)
        self.assertEqual(self.listed(), ([sink], []))

    def test_a_folder_that_has_taken_the_name_of_a_note(self):
        os.unlink(self.path(OPS + "work/list.md"))
        inside = self.note("ops", "work/list.md/inside.md")
        go, no = self.listed()
        self.assertEqual((go, no), ([inside],
                                    [(OPS + "work/list.md", "a folder has taken its name")]))


    def test_notes_that_git_ignores_are_in_no_plan(self):
        """A plan of the night goes to everybody. What is in git all the same is shared."""
        self.put(".gitignore", "private-*\nlist.md\n")
        rows = [dict(path="work/" + name) for name in ("private-a.md", "list.md", "new.md")]
        data = dict(version=1, entries=[*rows, dict(id="no path")])
        folder = self.path("teams/ops")
        self.assertEqual(savelist.without_ignored(folder, data), dict(
            version=1, entries=[*rows[1:], dict(id="no path")]))
        self.assertEqual(savelist.without_ignored(self.tmp, data), data)  # no git there
        self.assertEqual(savelist.ignored(folder, {"work/private-a.md", "work/list.md"}),
                         {"work/private-a.md"})

    def test_what_a_hook_puts_beside_memfor_s_folders(self):
        """Only a person can say yes to it; what git has already may stay."""
        new, old = (None, ("100644", "1" * 40)), (("100644", "2" * 40), ("100644", "1" * 40))
        mine, known = self.note("ops", "private/a.md"), self.note("ops", "private/b.md")
        self.assertEqual(savelist.may_stay(self.clone, OPS, {mine: new, known: old}), {known})

    def test_another_spelling_of_a_folder_of_memfor(self):
        """On a disk that does not tell them apart it is the folder that memfor made."""
        for folder in ("learnings", "Learnings", "Private", "private"):
            self.note("ops", folder + "/a.md")
        own = savelist.own
        self.assertTrue(own(self.clone, OPS + "learnings/a.md"))
        for path in ("Private/a.md", "Gone/a.md", "MAIN.MD"):
            self.assertFalse(own(self.clone, OPS + path), path)
        with mock.patch.object(savelist.os.path, "samefile", return_value=False):
            self.assertFalse(own(self.clone, OPS + "Learnings/a.md"))
        with mock.patch.object(savelist.os.path, "samefile", return_value=True) as same:
            self.assertTrue(own(self.clone, OPS + "Learnings/a.md"))
            self.assertFalse(own(self.clone, OPS + "Private/a.md"))
        same.assert_called_once_with(self.clone.on_disk(OPS + "Learnings"),
                                     self.clone.on_disk(OPS + "learnings"))


class OldNameTest(SaverTestCase):

    def old_name(self, team):
        return sorted(savelist.old_name(self.clone, team, self.files()))

    def test_a_team_that_was_renamed_in_the_folder(self):
        old = ["teams/ui/.team-id", "teams/ui/work/list.md"]
        self.assertEqual(self.old_name("ui"), [])
        self.move("teams/ui", "teams/ux")
        self.assertEqual((self.old_name("ux"), self.old_name("ops")), (old, []))
        self.git("add", "-A")
        self.assertEqual(self.old_name("ux"), old, "as `git mv` leaves it")
        self.git("commit", "-q", "-m", "ux")
        self.assertEqual(self.old_name("ux"), [])

    def test_a_copy_and_a_new_team(self):
        shutil.copytree(self.path("teams/ui"), self.path("teams/copy"))
        self.note("new", ".team-id", "id-new\n")
        self.assertEqual((self.old_name("copy"), self.old_name("new")), ([], []))


class HeldTest(SaverTestCase):

    def held(self, *files):
        return savelist.only_renamed(self.clone, [OPS + "work/list.md"],
                                     [(f, savelist.OUTSIDE) for f in files])

    def test_a_note_that_was_carried_off_and_changed(self):
        """Its place says nothing about it: most of its lines do, or its name and one line
        that says something. A name alone does not: each skill has a SKILL.md."""
        long = b"# Plan\ntype: note\nit goes on like this\n" + LIST
        note = self.note("ops", "list.md", long)
        self.by_hand()
        for name, text, found in (
                ("private/LIST.md", "quite another text\n", False),
                ("private/LIST.md", b"# Plan\ntype: note\none\nother\n", False),
                ("private/LIST.md", b"it goes on like this\nother\nmore\n", True),
                ("private/b.md", b"it goes on like this\nother\nmore\n", False),
                ("private/b.md", long + b"a line of today\n", True),
                ("private/b.md", b"# Plan\none\ntwo\nthree\nelse\n", True),
                ("private/b.md", b"one\nelse\n", False),
                ("private/b.md", b"", False)):
            with self.subTest(name=name, text=text):
                there = self.note("ops", name, text)
                self.assertEqual(self.held(there), {note: there} if found else {})
        same, like = self.note("ops", "private/z.md", long), self.note("ops", "a/list.md", "x")
        self.assertEqual(self.held(like, same), {note: same}, "the whole text counts first")

    def test_a_note_that_lies_with_another_team_now(self):
        note = OPS + "work/list.md"
        self.note("ui", "private/other.md", "x\n")
        self.note("ui", "work/list.md", LIST)
        self.assertEqual(savelist.carried_away(self.clone, OPS, [note]), [])
        there = self.note("ui", "private/moved.md", LIST)
        self.assertEqual(savelist.carried_away(self.clone, OPS, [note]),
                         [(there, savelist.OUTSIDE)])
        self.assertEqual(savelist.carried_away(self.clone, OPS, []), [])

    def test_only_the_file_that_has_the_text_holds_the_deletion(self):
        gone = [OPS + "work/list.md", "teams/ui/work/list.md"]
        self.note("ops", "a.pdf", LIST.replace(b"\n", b"\r\n") + b"more\r\n")
        self.note("ops", "b.pdf", "something else\n")
        no = [(OPS + "work/b.pdf", "x"), (OPS + "work/a.pdf", "x")]
        self.assertEqual(savelist.only_renamed(self.clone, gone, no),
                         dict.fromkeys(gone, OPS + "work/a.pdf"))
        self.assertEqual(savelist.only_renamed(self.clone, gone, []), {})

    def test_a_note_inside_a_git_folder_of_its_own(self):
        gitenv.git(self.tmp, "init", "-q", self.path(OPS + "tool"))
        self.note("ops", "tool/deep/list.md", LIST)
        self.assertEqual(
            savelist.only_renamed(self.clone, [OPS + "work/list.md"], [(OPS + "tool/", "x")]),
            {OPS + "work/list.md": OPS + "tool/"})

    def test_a_bad_name_holds_the_deletions_of_its_team(self):
        new = OPS + "work/" + BAD_NAME
        gone = [OPS + "work/list.md", "teams/ui/work/list.md"]
        self.assertEqual(savelist.named_badly(self.clone, gone, [(new, "x")], []),
                         {OPS + "work/list.md": new})
        self.assertEqual(savelist.named_badly(self.clone, gone, [(new, "x")], [new]), {})

    def test_a_large_file_is_known_by_its_name_only_in_its_own_team(self):
        note = OPS + "work/list.md"
        mine, his = (self.note(team, "private/list.md", "x\n") for team in ("ops", "ui"))
        with mock.patch.object(savelist, "_READ_AT_MOST", 1):
            self.assertEqual(self.held(mine), {note: mine})
            self.assertEqual(self.held(his), {})

    def test_the_file_that_memfor_makes_itself_is_no_note(self):
        """`MAIN.md` lies there anew, and all that a person has written is gone."""
        known = [OPS + f for f in ("work/a.md", "work/b.md", "MAIN.md", "fleet/x.jsonl")]
        for name in known:
            self.put(name)
        self.by_hand()
        for name in known[:2]:
            os.unlink(self.path(name))
        self.assertEqual(savelist.emptied(self.clone, "ops", OPS, known[:2], known, {}, True),
                         set(known[:2]))

    def test_a_waiting_list_that_cannot_be_read_is_empty(self):
        os.makedirs(os.path.dirname(self.clone.missing), exist_ok=True)
        for text in ("{", "[1, 2]", '{"a": 1}'):
            self.write(self.clone.missing, text)
            os.unlink(self.path(OPS + "work/list.md"))
            hold = savelist.emptied(self.clone, "ops", OPS, [OPS + "work/list.md"],
                                    [OPS + "work/list.md"], {}, True)
            self.assertEqual(hold, set(), "one deleted note is an ordinary deletion")
            self.note("ops", "list.md", LIST)


if __name__ == "__main__":
    unittest.main()
