"""Owning unit file for `agentware_lib.ops.savemerge` (R-MOD-06): my commit and the
server's state become one commit, and nothing of mine is lost by it.
"""

import json
import os
import unicodedata
import shutil
import unittest
from unittest import mock

from tests.unit.ops._gitenv_support import gitenv
from tests.unit.ops._merge_support import LIST, UI_LIST, MergeTestCase, tag

import agentware_lib.ops.gitobjects as gitobjects  # noqa: E402
import agentware_lib.ops.savemerge as savemerge  # noqa: E402
import agentware_lib.ops.shelf as shelf  # noqa: E402

PICTURE = b"\x89PNG\r\n\x1a\n\0\0"
WORKLOG = "teams/ops/work/p/worklog.md"
EVENTS = "teams/ops/work/p/events.jsonl"
REGISTRY = "teams/registry.json"
RUN = "teams/ops/work/p/run.json"
NOTES = "teams/ops/work/p/notes.md"


def text(value):
    return json.dumps(value).encode()


class LinesTest(MergeTestCase):
    """Both have changed one file."""

    def one(self, name, base, theirs, mine):
        if base is not None:
            self.both({name: base})
        self.there({name: theirs})
        self.mine({name: mine})
        return self.merge()

    def test_the_same_line_twice(self):
        mine = tag(l1=" a", l8=" a")
        merge = self.one(LIST, None, tag(l1=" b"), mine)
        self.assertEqual(self.has(LIST), tag(l1=" b", l8=" a"))
        self.assertAside(merge, "lost a conflict", LIST)
        self.assertEqual(self.kept(LIST), [mine])
        self.assertIn("aside --done %s" % os.path.basename(merge.laid[0]),
                      self.said(merge))

    def test_a_note_is_no_log(self):
        """Both have written behind the last line: only a log would keep both ends."""
        mine = tag() + b"mine\n"
        merge = self.one(LIST, None, tag() + b"his\n", mine)
        self.assertEqual(self.has(LIST), tag() + b"his\n")
        self.assertAside(merge, "lost a conflict", LIST)
        self.assertEqual(self.kept(LIST), [mine])

    def test_different_lines(self):
        merge = self.one(LIST, None, tag(l8=" b"), tag(l1=" a"))
        self.assertEqual(self.has(LIST), tag(l1=" a", l8=" b"))
        self.assertEqual((merge.notes, self.folders()), ([], []))

    def test_the_commit_has_both_sides_and_is_memfors(self):
        self.one(LIST, None, tag(l8=" b"), tag(l1=" a"))
        self.assertEqual(self.git("rev-list", "--parents", "-n1", self.done).split()[1:],
                         [self.ours, self.up])
        self.assertIn(gitobjects.MARK, self.git("log", "-1", "--format=%B", self.done))

    def test_logs_keep_both_ends(self):
        for name in (WORKLOG, EVENTS, "teams/ops/.gitignore", ".gitattributes"):
            with self.subTest(name):
                merge = self.one(name, b"old\n", b"old\nhis\n", b"old\nmine\n")
                self.assertEqual(sorted(self.has(name).split()),
                                 [b"his", b"mine", b"old"])
                self.assertEqual(self.has(name)[:4], b"old\n")
                self.assertEqual(merge.notes, [])

    def test_a_line_that_is_taken_out_of_a_log_does_not_come_back(self):
        old = b"# log\n- one\n- the port is 80\n- word\n"
        for name in (WORKLOG, EVENTS):
            for theirs, mine in (
                    (old + b"- his\n", old.replace(b"- word\n", b"")),
                    (old + b"- his\n", old.replace(b"- word", b"- in the safe")),
                    (old.replace(b"- word\n", b""), old + b"- mine\n")):
                with self.subTest(name, mine=mine):
                    merge = self.one(name, old, theirs, mine)
                    self.assertEqual(self.has(name), theirs)
                    self.assertEqual(self.kept(name)[-1], mine)
                    self.assertEqual([s for s, _ in merge.notes], ["lost a conflict"])

    def test_what_is_no_text_stands_whole_as_the_server_has_it(self):
        late = b"line\n" * 2000 + b"\0\n"  # git itself takes this for text
        utf16 = [word.encode("utf-16") for word in ("base\n", "his\n", "mine\n")]
        for name, base, theirs, mine in (
                ("screen.png", PICTURE, PICTURE + b"b" * 50, PICTURE + b"a" * 90),
                ("win.txt", *utf16),
                ("late.dat", late, b"his\n" + late, late + b"mine\n"),
                ("half.md", tag(), tag(l1="\0"), tag(l8=" a"))):
            name = "teams/ops/" + name
            for before in (base, None):
                with self.subTest(name, before=before):
                    self.both({name: base} if before else {})
                    if not before and os.path.exists(self.path(name)):
                        self.both({name: None})
                    merge = self.one(name, None, theirs, mine)
                    self.assertEqual(self.has(name), theirs)
                    self.assertAsideNow(merge, name, mine)

    def assertAsideNow(self, merge, name, mine):
        self.assertEqual([s for s, _ in merge.notes], ["no text"])
        self.assertEqual(self.kept(name)[-1], mine)

    def test_git_cannot_join_them(self):
        """`git merge-file` fails: that is no clean text, and no empty one."""
        real = gitenv.git

        def git(folder, *words, **how):
            if words[0] == "merge-file":
                return mock.Mock(returncode=255, stdout=b"", stderr=b"no")
            return real(folder, *words, **how)

        with mock.patch.object(gitenv, "git", git):
            merge = self.one(LIST, None, tag(l8=" b"), tag(l1=" a"))
        self.assertEqual(self.has(LIST), tag(l8=" b"))
        self.assertAside(merge, "no text", LIST)

    def test_more_clashes_than_an_exit_code_can_count(self):
        # git takes two clashes for one if only a few lines or empty ones lie between.
        between = b"".join(b"line %d\n" % n for n in range(8))
        base, theirs, mine = (b"".join(b"%d%s\n%s" % (n, who, between)
                                       for n in range(300))
                              for who in (b"", b" his", b" mine"))
        merge = self.one(LIST, base, theirs, mine)
        self.assertEqual(self.has(LIST), theirs)
        self.assertAside(merge, "lost a conflict", LIST)

    def test_the_right_to_run_it_is_kept(self):
        name = "teams/ops/run.sh"
        self.both({name: tag()})
        self.there({name: tag(l8=" b")})
        self.put(name, tag(l1=" a"))
        self.git("add", "-A")
        self.git("update-index", "--chmod=+x", name)
        self.git("commit", "-q", "-m", "mine")
        self.merge()
        self.assertEqual(gitobjects.entries(self.repo, self.done)[name][0], "100755")
        self.assertEqual(self.has(name), tag(l1=" a", l8=" b"))
        # And the other way round: the right came from the colleague.
        self.merge(ours=self.up, up=self.git("rev-parse", "main"))
        self.assertEqual(gitobjects.entries(self.repo, self.done)[name][0], "100755")

    def test_only_added(self):
        for base, text_, want in (
                (b"a\nb\n", b"a\nx\nb\ny\n", True), (b"a\nb\n", b"b\na\n", False),
                (b"a\nb\n", b"a\nb", True), (b"a\na\n", b"a\n", False),
                (b"", b"x\n", True), (b"a\r\nb\r\n", b"a\nb\nc\n", True),
                (b"a\n\nb\n", b"a\nb\n", False)):
            self.assertEqual(savemerge.only_added(base, text_), want, (base, text_))


class FilesTest(MergeTestCase):
    """What is there and what is not."""

    def test_deleted_on_one_side_and_changed_on_the_other(self):
        self.there({LIST: None})
        self.mine({LIST: tag(l1=" a")})
        self.assertEqual(self.merge().notes, [])
        self.assertEqual(self.has(LIST), tag(l1=" a"))
        self.git("reset", "-q", "--hard", self.base)
        self.there({LIST: tag(l1=" b")})
        self.mine({LIST: None})
        merge = self.merge()
        self.assertEqual(self.has(LIST), tag(l1=" b"))
        self.assertEqual(self.said(merge),
                         "memfor: %s stays: somebody has changed it." % LIST)

    def test_deletions_go_through(self):
        self.there({LIST: None})
        self.mine({UI_LIST: None})
        self.assertEqual(self.merge().notes, [])
        self.assertIsNone(self.has(LIST))
        self.assertIsNone(self.has(UI_LIST))

    def test_each_side_deletes_another_copy_of_one_entry(self):
        """The attack of task 16, round 37: no copy was left, and nothing went out any more.
        """
        a, b, c = ("teams/ops/learnings/%s.md" % n for n in "abc")
        text = "---\nid: learn-one\n---\n%s\n"
        entry, other = text % "x", text.replace("one", "two") % "x"
        for more, mine, theirs, stays, left in (
                ({}, {a: None}, {b: None}, [b], [b]),
                ({c: entry}, {a: None}, {b: None}, [], [c]),         # a third one is left
                ({}, {a: None}, {a: None}, [], [b]),         # the same copy
                ({}, {a: None}, {b: other}, [], [b]),        # he made another of it
                ({b: other}, {a: None}, {b: None}, [], []),          # two entries
                ({b: "no entry\n", a: "no entry\n"}, {a: None}, {b: None}, [], [])):
            with self.subTest(more=more, theirs=theirs):
                shutil.rmtree(self.path("teams/ops/learnings"), ignore_errors=True)
                self.both({**dict.fromkeys((a, b), entry), **more})
                self.there(theirs)
                self.mine(mine)
                self.assertEqual([p["file"] for s, p in self.merge().notes
                                  if s == "stays, last copy"], stays)
                self.assertEqual([f for f in (a, b, c) if self.has(f) is not None],
                                 left)

    def test_no_rename_is_ever_guessed(self):
        """He renames and changes, I change the old one: both texts live."""
        self.there({"teams/ops/work/names.md": tag(l3=" his")},
                   moves=[(LIST, "teams/ops/work/names.md")])
        self.mine({LIST: tag(l3=" mine")})
        self.assertEqual(self.merge().notes, [])
        self.assertEqual(self.has(LIST), tag(l3=" mine"))
        self.assertEqual(self.has("teams/ops/work/names.md"), tag(l3=" his"))

    def test_the_same_change_on_both_sides(self):
        self.there({LIST: tag(l1=" x"), "teams/ops/work/n.md": b"n\n"})
        self.mine({LIST: tag(l1=" x"), UI_LIST: None})
        self.assertEqual(self.merge().notes, [])
        self.assertEqual(self.has(LIST), tag(l1=" x"))

    def test_nothing_new_on_one_side_makes_no_commit(self):
        self.there({LIST: tag(l1=" b")})
        self.ours = self.base
        self.merge()
        self.assertEqual(self.done, self.up)
        self.mine({UI_LIST: tag(l1=" a")})
        self.merge(up=self.base)
        self.assertEqual(self.done, self.ours)

    def test_an_empty_clone_gets_the_servers_state(self):
        self.there({LIST: tag(l1=" b")})
        self.merge(base=None, ours=None)
        self.assertEqual(self.done, self.up)

    def test_two_who_began_in_an_empty_repository(self):
        self.there({LIST: tag(l1=" b"), "teams/ops/work/his.md": b"his\n"})
        self.mine({"teams/ops/work/mine.md": b"mine\n"})
        self.merge(base=None)
        self.assertEqual(self.has("teams/ops/work/his.md"), b"his\n")
        self.assertEqual(self.has("teams/ops/work/mine.md"), b"mine\n")

    def test_a_file_against_a_folder_of_the_same_name(self):
        for theirs, mine in (("todo/a.md", "todo"), ("todo", "todo/a.md")):
            with self.subTest(theirs):
                self.git("reset", "-q", "--hard", self.base)
                self.there({"teams/ops/" + theirs: b"his\n"})
                self.mine({"teams/ops/" + mine: b"mine\n"})
                merge = self.merge()
                self.assertAside(merge, "name taken", "teams/ops/" + mine)
                self.assertEqual(self.has("teams/ops/" + theirs), b"his\n")
                self.assertNotIn("teams/ops/" + mine, self.files(self.done))

    def test_names_that_are_one_file_on_another_computer(self):
        accents = [unicodedata.normalize(form, "caf\u00e9.md") for form in ("NFC", "NFD")]
        for theirs, mine in (("Deploy.md", "deploy.md"), accents):
            theirs, mine = "teams/ops/" + theirs, "teams/ops/" + mine
            with self.subTest(mine):
                self.git("reset", "-q", "--hard", self.base)
                number = self.git("hash-object", "-w", "--stdin", inp=b"mine\n")
                self.there({theirs: b"his\n"})
                # Beside the folder: a Mac or Windows holds only one of the two.
                ours = gitobjects.make(self.clone, self.base,
                                       {mine: ("100644", number)}, [self.base], "x")
                merge = self.merge(ours=ours)
                self.assertEqual(self.has(theirs), b"his\n")
                self.assertNotIn(mine, self.files(self.done))
                self.assertEqual([(s, p["other"]) for s, p in merge.notes],
                                 [("name taken", theirs)])

    def test_two_new_names_of_mine_that_are_one_file_elsewhere(self):
        """A commit made by hand on Linux can hold both."""
        self.there({UI_LIST: tag(l1=" b")})
        self.mine({}, links={"teams/ops/work/New.md": "a", "teams/ops/work/new.md": "b"})
        merge = self.merge()
        self.assertEqual([f for f in self.files(self.done) if "new" in f.lower()],
                         ["teams/ops/work/New.md"])
        self.assertAside(merge, "name taken", "teams/ops/work/new.md")

    def test_a_repository_inside_the_memory(self):
        """git keeps only the number of its commit, so there is no text to read."""
        name = "teams/ops/tool"
        self.there({}, links={name: "x"})
        ours = gitobjects.make(self.clone, self.base, {name: ("160000", self.base)},
                               [self.base], "x")
        self.assertAside(self.merge(ours=ours), "no text", name)
        self.assertEqual(self.kept(name),
                         [b"Subproject commit %s\n" % self.base.encode()])

    def test_a_name_that_i_have_made_free_can_be_used(self):
        """Only the case of my note's name is new: that is no clash with itself."""
        number = gitobjects.entries(self.repo, self.base)[LIST]
        self.there({UI_LIST: tag(l1=" b")})
        ours = gitobjects.make(self.clone, self.base,
                               {LIST: None, "teams/ops/work/List.md": number}, [self.base], "x")
        self.assertEqual(self.merge(ours=ours).notes, [])
        self.assertIn("teams/ops/work/List.md", self.files(self.done))
        self.assertNotIn(LIST, self.files(self.done))

    def test_a_link_is_no_text(self):
        self.there({LIST: tag(l8=" b")})
        self.mine({}, links={LIST: "../ui/list.md"})
        merge = self.merge()
        self.assertEqual(self.has(LIST), tag(l8=" b"))
        self.assertAside(merge, "no text", LIST)
        self.assertEqual(self.kept(LIST), [b"../ui/list.md"])

    def test_local_files_leave_git_and_mine_never_go(self):
        self.there({"teams/ops/logs/his.jsonl": b"his\n", "teams/ops/work/n.md": b"n\n"})
        self.mine({"teams/ui/logs/mine.jsonl": b"mine\n"})
        self.merge()
        self.assertEqual([f for f in self.files(self.done) if "/logs/" in f], [])
        self.assertIn("teams/ops/work/n.md", self.files(self.done))

    def test_the_folder_and_the_branch_are_not_touched(self):
        self.there({LIST: tag(l1=" b")})
        self.mine({UI_LIST: tag(l1=" a")})
        self.put(LIST, b"open\n")
        self.merge()
        self.assertEqual(self.read(LIST), b"open\n")
        self.assertEqual(self.git("rev-parse", "main"), self.ours)
        self.assertEqual(os.listdir(self.clone.memfor), [])


class FlatTest(MergeTestCase):
    def test_a_memory_of_one_person_on_two_computers(self):
        """No team is asked for: lists are joined, a clash goes to the shelf."""
        self.flat({"list.md": tag(), "work/p/worklog.md": b"1\n", "plan.md": b"1\n"})
        self.there({"list.md": tag(l1=" there"), "work/p/worklog.md": b"1\nthere\n",
                    "plan.md": b"there\n"})
        self.mine({"list.md": tag(l8=" mine"), "work/p/worklog.md": b"1\nmine\n",
                   "plan.md": b"mine\n", "learnings/new.md": b"new\n"})
        merge = self.merge()
        self.assertEqual(self.has("list.md"), tag(l1=" there", l8=" mine"))
        self.assertEqual(sorted(self.has("work/p/worklog.md").split()),
                         [b"1", b"mine", b"there"])
        self.assertEqual(self.has("plan.md"), b"there\n")
        self.assertEqual(self.has("learnings/new.md"), b"new\n")
        self.assertAside(merge, "lost a conflict", "plan.md")
        self.assertNotIn("team", self.said(merge))


class TeamsTest(MergeTestCase):

    def test_my_note_follows_the_id(self):
        self.there(moves=[("teams/ops", "teams/run")])
        self.mine({"teams/ops/work/n.md": b"n\n", LIST: tag(l1=" a")})
        self.assertEqual(self.merge().notes, [])
        self.assertEqual(self.has("teams/run/work/n.md"), b"n\n")
        self.assertEqual(self.has("teams/run/work/list.md"), tag(l1=" a"))
        self.assertEqual([f for f in self.files(self.done) if "/ops/" in f], [])

    def test_a_team_that_is_gone(self):
        self.there({f: None for f in self.files() if f.startswith("teams/ops/")})
        self.mine({"teams/ops/work/n.md": b"n\n", LIST: tag(l1=" a"), UI_LIST: tag(l1=" a")})
        merge = self.merge()
        self.assertAside(merge, "team gone", LIST, "teams/ops/work/n.md")
        self.assertIn(os.sep + "id-ops" + os.sep, self.folders()[0])
        self.assertEqual([f for f in self.files(self.done) if "/ops/" in f], [])
        self.assertEqual(self.has(UI_LIST), tag(l1=" a"))

    def test_two_teams_of_one_name(self):
        self.there({"teams/new/.team-id": b"id-b\n", "teams/new/work/his.md": b"his\n"})
        self.mine({"teams/new/.team-id": b"id-a\n", "teams/new/work/mine.md": b"mine\n"})
        self.merge()
        self.assertEqual(self.has("teams/new/.team-id"), b"id-b\n")
        self.assertIsNone(self.has("teams/new/work/mine.md"))
        self.assertEqual(self.kept("teams/new/work/mine.md"), [b"mine\n"])
        # Nobody asks for the id of my team any more: the team that has its name sees it.
        self.assertIn(os.sep + "id-b" + os.sep, self.folders()[0])

    def test_a_new_team_of_mine_stays(self):
        self.there({LIST: tag(l1=" b")})
        self.mine({"teams/new/.team-id": b"id-n\n", "teams/new/work/n.md": b"n\n"})
        self.assertEqual(self.merge().notes, [])
        self.assertEqual(self.has("teams/new/work/n.md"), b"n\n")

    # --- the member list
    def members(self, *names):
        return text({"teams": [], "members": [
            {"user": name, "team": "ops"} for name in names]})

    def test_the_member_list_is_joined_row_by_row(self):
        self.both({REGISTRY: self.members("ana")})
        self.there({REGISTRY: self.members("ana", "bo")})
        self.mine({REGISTRY: self.members("ana", "cy")})
        self.assertEqual(self.merge().notes, [])
        self.assertEqual([r["user"] for r in json.loads(self.has(REGISTRY))["members"]],
                         ["ana", "bo", "cy"])

    def test_a_field_that_both_have_changed(self):
        def rows(role):
            return text({"teams": [], "members": [
                {"user": "ana", "team": "ops", "role": role}]})
        self.both({REGISTRY: rows("one")})
        self.there({REGISTRY: rows("two")})
        self.mine({REGISTRY: rows("three")})
        merge = self.merge()
        self.assertEqual(json.loads(self.has(REGISTRY)), json.loads(rows("two")))
        self.assertAside(merge, "lost a conflict", REGISTRY)
        self.assertEqual(self.kept(REGISTRY), [rows("three")])

    def test_a_member_list_that_cannot_be_read_stops_the_merge(self):
        self.both({REGISTRY: self.members("ana")})
        self.there({REGISTRY: b"{"})
        self.mine({REGISTRY: self.members("ana", "cy"), LIST: b"mine\n"})
        with self.assertRaisesRegex(gitenv.GitError, "member list on the server"):
            self.merge()
        self.assertEqual(self.folders(), [])


class PlansTest(MergeTestCase):

    def setUp(self):
        super().setUp()
        self.both({RUN: text({"run": "r1"}), NOTES: tag(), "teams/ops/work/p/x.md": b"x\n"})

    def replaced(self):
        self.there({RUN: text({"run": "r2", "after": "r1", "who": "bo",
                               "computer": "mac-b"}), NOTES: tag(l1=" r2")})

    def test_a_plan_that_another_run_has(self):
        self.replaced()
        self.mine({NOTES: tag(l8=" r1"), "teams/ops/work/n.md": b"n\n",
                   "teams/ops/work/p/new.md": b"new\n"})
        merge = self.merge(["r1"])
        self.assertAside(merge, "plan held", "teams/ops/work/p/new.md", NOTES)
        self.assertIn("this plan is run by bo on mac-b now", self.said(merge))
        self.assertEqual(self.has(NOTES), tag(l1=" r2"))
        self.assertIsNone(self.has("teams/ops/work/p/new.md"))
        self.assertEqual(self.has("teams/ops/work/n.md"), b"n\n")

    def test_i_delete_nothing_in_it(self):
        self.replaced()
        self.mine({"teams/ops/work/p/x.md": None})
        merge = self.merge(["r1"])
        self.assertEqual(self.has("teams/ops/work/p/x.md"), b"x\n")
        self.assertIn("x.md stays: another run has this plan now", self.said(merge))

    def test_somebody_has_changed_the_run_without_taking_over(self):
        self.there({RUN: text({"run": "r9"})})
        self.mine({NOTES: tag(l8=" r1")})
        merge = self.merge(["r1"])
        self.assertAside(merge, "plan changed", NOTES)
        self.assertIn("has not taken the run over", self.said(merge))

    def test_my_own_run_sends(self):
        self.there({LIST: tag(l1=" b")})
        self.mine({NOTES: tag(l8=" r1")})
        self.assertEqual(self.merge(["r1"]).notes, [])
        self.assertEqual(self.has(NOTES), tag(l8=" r1"))


class ShelfTest(MergeTestCase):

    def two_clashes(self):
        self.there({LIST: tag(l1=" b"), UI_LIST: tag(l1=" b")})
        self.mine({LIST: tag(l1=" a"), UI_LIST: tag(l1=" a")})

    def test_a_merge_that_has_not_gone_out_leaves_nothing_there(self):
        self.two_clashes()
        merge = self.merge()
        self.assertEqual(len(self.folders()), 2)
        merge.take_back()
        self.assertEqual((self.folders(), merge.notes, merge.laid), ([], [], []))

    def test_the_shelf_cannot_be_written(self):
        self.two_clashes()
        real = shelf.lay

        def lay(clone, path, *rest, **how):
            if path == UI_LIST:
                raise gitenv.GitError("%s cannot be laid on the shelf: full" % path)
            return real(clone, path, *rest, **how)

        with mock.patch.object(shelf, "lay", lay), \
                self.assertRaisesRegex(gitenv.GitError, UI_LIST):
            self.merge()
        self.assertEqual(self.folders(), [], "the first one is taken back too")

    def test_a_thousand_files_need_no_more_git_than_three(self):
        def calls(number):
            files = ["teams/ops/many/%d.md" % n for n in range(number)]
            self.git("reset", "-q", "--hard", self.base)
            self.there({f.replace("ops", "ui"): b"his\n" for f in files})
            self.mine({f: b"mine\n" for f in files})
            seen, real = [], gitenv.git
            with mock.patch.object(gitenv, "git", lambda *a, **k: (
                    seen.append(a), real(*a, **k))[1]):
                self.merge()
            self.assertEqual(self.has(files[-1]), b"mine\n")
            return len(seen)
        calls(2)  # the teams of the common state are asked for once
        self.assertEqual(calls(1000), calls(3))


if __name__ == "__main__":
    unittest.main()
