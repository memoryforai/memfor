"""Owning unit file for `agentware_lib.ops.fetchedlook` (R-MOD-06): the questions to a
fetched commit. The commits are real ones; `there` is the branch of a colleague.
"""

import json
import os
import unittest
from unittest import mock

from tests.unit.ops._gitenv_support import gitenv
from tests.unit.ops._saver_support import SaverTestCase

import agentware_lib.ops.fetchedlook as fetchedlook  # noqa: E402
from agentware_lib.ops.fetchedlook import (  # noqa: E402
    CHANGED, GONE, MEMBER, NO_ROW, REPLACED, STARTED, TWO_STARTS, Me)

REGISTRY = "teams/registry.json"
PLAN = "teams/ops/work/p"
RUN = PLAN + "/run.json"


def text(value):
    return json.dumps(value).encode()


def row(user, team="ops", **more):
    return dict(user=user, team=team, **more)


class LookTestCase(SaverTestCase):

    def setUp(self):
        super().setUp()
        self.base = self.git("rev-parse", "HEAD")

    def both(self, files):
        """A state that both sides have."""
        self.commit_all(files)
        self.base = self.git("rev-parse", "HEAD")

    def commit_all(self, files):
        for name, value in files.items():
            if value is None:
                os.unlink(self.path(name))
            else:
                self.put(name, value)
        self.by_hand()

    def on_their_side(self, *states, moves=()):
        """Each of `states` is one commit of the colleague, after the common one."""
        self.git("switch", "-q", "-C", "there", self.base)
        for old, new in moves:
            self.git("mv", old, new)
        for files in states or ({},):
            self.commit_all(files) if files or moves else None
        if self.git("status", "--porcelain"):
            self.by_hand()
        self.git("switch", "-q", "main")

    def look(self, runs=(), base=True):
        return fetchedlook.Look(self.clone, self.base if base else None,
                                self.git("rev-parse", "main"),
                                self.git("rev-parse", "there"), runs)


class TeamsTest(LookTestCase):

    def test_the_teams_of_a_commit(self):
        self.note("ops", ".memory-lock.json", text(dict(
            who="bo", computer="mac-b", why="moving house", since="09:12", start="")))
        self.put("teams/plain/work/a.md")
        self.by_hand()
        teams = fetchedlook.teams(self.clone, "HEAD")
        self.assertEqual([(t.name, t.id) for t in teams],
                         [("ops", "id-ops"), ("ui", "id-ui")])
        self.assertEqual((teams[0].lock.who, teams[0].lock.why), ("bo", "moving house"))
        self.assertIsNone(teams[1].lock)
        self.assertEqual(fetchedlook.teams(self.clone, None), [])

    def test_a_commit_is_asked_once_and_a_branch_each_time(self):
        commit = self.git("rev-parse", "HEAD")
        first = fetchedlook.teams(self.clone, commit)
        with mock.patch.object(gitenv, "git", side_effect=AssertionError):
            self.assertEqual(fetchedlook.teams(self.clone, commit), first)
        self.assertEqual(fetchedlook.teams(self.clone, "main"), first)
        self.commit_all({"teams/new/.team-id": "id-new\n"})
        self.assertEqual([t.name for t in fetchedlook.teams(self.clone, "main")],
                         ["new", "ops", "ui"])

    def test_a_team_is_found_by_its_id(self):
        """A colleague has given `ui` another name, and its old name to a new team."""
        self.on_their_side({"teams/ui/.team-id": "id-another\n",
                            "teams/ui/work/list.md": "new\n"}, moves=[("teams/ui", "teams/ux")])
        look = self.look()
        self.assertEqual(look.moved, {"ui": "ux"})
        self.assertEqual(look.follow("teams/ui/work/p/a.md"), "teams/ux/work/p/a.md")
        for name in ("teams/ops/work/a.md", "README.md", "shared/x.md"):
            self.assertEqual(look.follow(name), name)

    def test_a_team_is_gone(self):
        self.on_their_side({"teams/ui/work/list.md": None, "teams/ui/.team-id": None})
        look = self.look()
        self.assertEqual((look.moved, look.follow("teams/ui/work/list.md")), ({"ui": None}, None))

    def test_a_new_team_that_was_never_sent_stays(self):
        """The news of a colleague arrive first. It stood in no common state."""
        self.on_their_side({"teams/ops/work/his.md": "his\n"})
        self.commit_all({"teams/new/.team-id": "id-new\n", "teams/new/work/a.md": "a\n"})
        self.assertEqual(self.look().moved, {})
        self.assertEqual(self.look().follow("teams/new/work/a.md"), "teams/new/work/a.md")

    def test_two_teams_of_one_name(self):
        """Both were made at the same moment: the folder there is another team."""
        self.on_their_side({"teams/new/.team-id": "id-b\n"})
        self.commit_all({"teams/new/.team-id": "id-a\n"})
        self.assertEqual(self.look().moved, {"new": None})

    def copies(self, mine, theirs, base):
        """moved() for teams that are written as {name: id}."""
        return fetchedlook.moved(*([fetchedlook.Team(n, i, None) for n, i in side.items()]
                                   for side in (mine, theirs, base)))

    def test_a_copy_of_a_folder_has_the_same_id(self):
        both, one = {"copy": "x", "ops": "x"}, {"ops": "x"}
        for text_, mine, theirs, base, want in (
                ("a copy that was never sent is new", both, one, one, {}),
                ("both are on both sides", both, both, both, {}),
                ("I gave it an id of its own", {"copy": "n", "ops": "x"}, both, both, {}),
                ("a colleague did", both, {"copy": "n", "ops": "x"}, both, {}),
                ("both of us did, and his stands", {"copy": "m", "ops": "x"},
                 {"copy": "n", "ops": "x"}, both, {"copy": None}),
                ("he gave it to the first one", both, {"copy": "x", "ops": "n"}, both, {}),
                ("he took the copy away", both, one, both, {"copy": None}),
                ("he renamed the team, and my copy is new", both, {"core": "x"}, one,
                 {"ops": "core"}),
                ("no copy: the name went to another team", one, {"ops": "n"}, one,
                 {"ops": None}),
                ("no copy: I made another team of this name", {"ops": "n"}, one, one,
                 {"ops": None}),
                ("I have renamed it, and he has not", {"core": "x"}, one, one, {}),
                ("and I made a new team of the old name", {"core": "x", "ops": "n"}, one,
                 one, {}),
                ("both have renamed it, and his stands", {"core": "x"}, {"run": "x"}, one,
                 {"core": "run"}),
                ("I have renamed it, and he took it away", {"core": "x"}, {}, one,
                 {"core": None}),
                ("no copy: two have swapped their names", {"a": "x", "b": "y"},
                 {"a": "y", "b": "x"}, {"a": "x", "b": "y"}, {"a": "b", "b": "a"})):
            with self.subTest(text_):
                self.assertEqual(self.copies(mine, theirs, base), want)

    def test_a_name_that_i_have_given(self):
        one = {"ops": "x"}
        for text_, mine, theirs, base, want in (
                ("he has the old one", {"core": "x"}, one, one, {"ops": "core"}),
                ("a new team has the old one here", {"core": "x", "ops": "n"}, one, one,
                 {"ops": "core"}),
                ("he has given another one", {"core": "x"}, {"run": "x"}, one, {}),
                ("he has the new one already", {"core": "x"}, {"core": "x"}, one, {}),
                ("he has another team of that name", {"core": "x"},
                 {"ops": "x", "core": "n"}, one, {}),
                ("two have swapped their names", {"a": "y", "b": "x"},
                 {"a": "x", "b": "y"}, {"a": "x", "b": "y"}, {}),
                ("a copy of a folder", {"core": "x", "ops": "x"}, one, one, {}),
                ("nobody had it before", {"core": "x"}, one, {}, {})):
            with self.subTest(text_):
                teams = ([fetchedlook.Team(n, i, None) for n, i in side.items()]
                         for side in (mine, theirs, base))
                self.assertEqual(fetchedlook.called_here(*teams), want)

    def test_without_a_common_state(self):
        self.on_their_side()
        self.commit_all({"teams/new/.team-id": "id-new\n"})
        self.assertEqual(self.look(base=False).moved, {})
        mine, theirs = (fetchedlook.teams(self.clone, r) for r in ("main", "there"))
        self.assertEqual(fetchedlook.moved(mine, theirs), {"new": None},
                         "nobody asked whether it is new")


class LockTest(LookTestCase):

    def test_who_has_locked_a_team(self):
        lock = dict(who="bo", computer="mac-b", why="moving house", since="09:12")
        self.on_their_side({"teams/ops/.memory-lock.json": text(lock)})
        look = self.look()
        self.assertEqual(look.locks()["ops"][:4], ("bo", "mac-b", "moving house", "09:12"))
        self.assertEqual(set(look.locks(Me("ana", "mac-b"))), {"ops"})
        self.assertEqual(look.locks(Me("bo", "mac-b")), {})
        self.assertEqual(set(look.locks(Me("bo", "mac-b", "session 7"))), {"ops"},
                         "a chat is not the terminal")

    def test_the_session_that_has_set_it(self):
        lock = fetchedlook.memory_lock(text(dict(who="bo", computer="b", start="7")))
        self.assertTrue(fetchedlook.is_mine(lock, Me("bo", "b", "7")))
        for other in (None, Me("bo", "b"), Me("bo", "b", "8")):
            self.assertFalse(fetchedlook.is_mine(lock, other))

    def test_a_lock_that_cannot_be_read_is_a_lock(self):
        for broken in (b"", b"{", b"[]", b'{"who": 5}'):
            with self.subTest(text=broken):
                self.assertEqual(fetchedlook.memory_lock(broken),
                                 ("?", "?", "?", "?", ""))
                self.assertFalse(fetchedlook.is_mine(
                    fetchedlook.memory_lock(broken), Me("bo", "b")))
        self.assertIsNone(fetchedlook.memory_lock(None))


class MembershipTest(LookTestCase):

    def members(self, *rows):
        return {REGISTRY: text({"teams": [], "members": list(rows)})}

    def test_who_is_a_member(self):
        self.both(self.members(row("ana"), row("bo", team_id="id-ops")))
        self.on_their_side(self.members(row("bo", team_id="id-ops")))
        self.commit_all(self.members(row("ana"), row("bo", team_id="id-ops"),
                                     row("new")))
        look = self.look()
        self.assertEqual([look.membership(u, "ops") for u in ("bo", "ana", "new", "eva")],
                         [MEMBER, GONE, MEMBER, NO_ROW])
        self.assertEqual(look.membership("bo", "ui"), NO_ROW)

    def test_the_team_has_another_name_there(self):
        self.both(self.members(row("bo"), row("ana", team_id="id-ops")))
        self.on_their_side(self.members(row("bo", "run"),
                                        row("ana", "run", team_id="id-ops")),
                           moves=[("teams/ops", "teams/run")])
        look = self.look()
        self.assertEqual([look.membership(u, "ops") for u in ("bo", "ana")], [MEMBER] * 2)

    def test_the_id_decides_and_not_the_name(self):
        """His row of today names a team that has only the name in common."""
        self.on_their_side(self.members(row("bo", team_id="id-of-another")))
        self.assertEqual(self.look().membership("bo", "ops"), NO_ROW)

    def test_no_member_list_at_all(self):
        self.on_their_side()
        self.assertEqual(self.look().membership("ana", "ops"), NO_ROW)

    def test_a_broken_list_there_stops_this_repository(self):
        self.on_their_side({REGISTRY: "{"})
        with self.assertRaisesRegex(gitenv.GitError, "the member list on the server "
                                    "cannot be read: teams/registry.json"):
            self.look().membership("ana", "ops")

    def test_a_list_that_was_broken_before_sends_nobody_away(self):
        self.both({REGISTRY: "{"})
        self.on_their_side(self.members(row("bo")))
        self.commit_all(self.members(row("ana")))
        self.assertEqual(self.look().membership("ana", "ops"), MEMBER)


class RunsTest(LookTestCase):

    def run_file(self, number, after="", **more):
        return {RUN: text(dict(run=number, after=after, who="bo", computer="mac-b",
                               **more))}

    def held(self, *files, runs=("r1",)):
        look = self.look(runs)
        return look.held(files or [PLAN + "/plan.md"])

    def how(self, **more):
        held = self.held(**more)
        return held[PLAN].how if held else None

    def test_the_plan_of_a_file(self):
        self.on_their_side()
        look = self.look()
        for name, plan in ((PLAN + "/plan.md", PLAN), (PLAN + "/a/b.md", PLAN),
                           ("teams/ops/work/p", None), ("teams/ops/learnings/p/a.md", None),
                           ("work/p/plan.md", None), ("README.md", None)):
            self.assertEqual(look.plan_of(name), plan, name)

    def test_another_run_took_over(self):
        self.both(self.run_file("r1"))
        self.on_their_side(self.run_file("r2", after="r1"))
        held = self.held(PLAN + "/plan.md", "teams/ops/work/list.md")
        self.assertEqual(held, {PLAN: (REPLACED, "r2", "bo", "mac-b")})
        self.assertEqual(self.how(runs=()), REPLACED, "the same whoever sends")

    def test_it_took_over_from_the_one_that_took_over(self):
        self.both(self.run_file("r1"))
        self.on_their_side(self.run_file("r2", after="r1"), self.run_file("r3", after="r2"))
        self.assertEqual(self.how(), REPLACED)

    def test_i_took_over_and_the_news_are_older(self):
        self.both(self.run_file("r1"))
        self.on_their_side({"teams/ops/work/x.md": "x\n"})
        self.commit_all(self.run_file("r2", after="r1"))
        self.assertIsNone(self.how())

    def test_both_began_at_the_same_moment(self):
        self.on_their_side(self.run_file("r2"))
        self.commit_all(self.run_file("r1"))
        self.assertEqual(self.how(), TWO_STARTS)

    def test_somebody_has_changed_the_file_without_taking_over(self):
        self.both(self.run_file("r1"))
        self.on_their_side(self.run_file("r9"))
        self.assertEqual(self.how(), CHANGED)

    def test_a_run_began_there_and_none_here(self):
        self.on_their_side(self.run_file("r2"))
        self.assertEqual(self.how(), STARTED)
        self.assertIsNone(self.how(runs=("r2",)), "it is a run of this computer")

    def test_a_run_that_everybody_knows_stops_nobody(self):
        self.both(self.run_file("r2"))
        self.on_their_side({"teams/ops/work/x.md": "x\n"})
        self.assertIsNone(self.how())
        self.commit_all({RUN: None})
        self.assertIsNone(self.how())

    def test_the_team_has_another_name_there(self):
        self.both(self.run_file("r1"))
        self.on_their_side({"teams/run/work/p/run.json":
                            self.run_file("r2", after="r1")[RUN]},
                           moves=[("teams/ops", "teams/run")])
        self.assertEqual(self.how(), REPLACED)

    def test_two_took_over_and_the_team_got_another_name(self):
        """The first of them wrote its file under the old name."""
        self.both(self.run_file("r1"))
        self.on_their_side(self.run_file("r2", after="r1"))
        self.git("switch", "-q", "there")
        self.git("mv", "teams/ops", "teams/run")
        self.put("teams/run/work/p/run.json", self.run_file("r3", after="r2")[RUN])
        self.by_hand()
        self.git("switch", "-q", "main")
        self.assertEqual(self.how(), REPLACED)

    def test_the_team_is_gone_there(self):
        self.both(self.run_file("r1"))
        self.on_their_side({name: None for name in self.files() if "/ops/" in name})
        self.assertIsNone(self.how())

    def test_a_broken_file_of_another_team_does_not_stop_me(self):
        self.on_their_side({"teams/ui/work/p/run.json": '{"run": "x"', RUN: "[]"})
        look = self.look()
        files = [PLAN + "/plan.md", "teams/ui/work/p/plan.md"]
        self.assertEqual((look.held(files), look.unreadable),
                         ({}, [RUN, "teams/ui/work/p/run.json"]))
        self.assertEqual((look.held([]), look.unreadable), ({}, []))


class JoinTest(unittest.TestCase):

    def join(self, base, mine, theirs, **how):
        """Lists of rows -> (the rows that come out, clean)."""
        joined, clean = fetchedlook.join_registry(*(
            None if rows is None else text({"members": rows})
            for rows in (base, mine, theirs)), **how)
        return json.loads(joined).get("members", []), clean

    def test_both_have_added_a_row(self):
        old = row("ana")
        self.assertEqual(self.join([old], [old, row("bo")], [old, row("eva")]),
                         ([old, row("eva"), row("bo")], True))

    def test_the_first_list_of_both(self):
        self.assertEqual(self.join(None, [row("ana")], [row("bo")]),
                         ([row("bo"), row("ana")], True))
        self.assertEqual(self.join(None, [row("ana")], None), ([row("ana")], True))

    def test_a_row_that_one_side_has_taken_out(self):
        old, kept = row("ana"), row("bo")
        self.assertEqual(self.join([old, kept], [kept], [old, kept]), ([kept], True))
        self.assertEqual(self.join([old, kept], [old, kept], [kept]), ([kept], True))
        number = row("ana", team_id="id-ops")
        self.assertEqual(self.join([old, kept], [number, kept], [kept]), ([kept], True),
                         "memfor adds an id by itself: nobody has changed the row")
        changed = row("ana", role="curator")
        self.assertEqual(self.join([old, kept], [changed, kept], [kept]),
                         ([kept, changed], True))
        self.assertEqual(self.join([old, kept], [kept], [changed, kept]),
                         ([changed, kept], True))

    def test_both_have_changed_one_row(self):
        old = row("ana", role="member")
        one, two = row("ana", role="member", team_id="7"), row("ana", role="curator")
        self.assertEqual(self.join([old], [one], [two]),
                         ([dict(two, team_id="7")], True))
        other = row("ana", role="guest")
        self.assertEqual(self.join([old], [other], [two]), ([two], False))
        days = [row("ana", created=day) for day in ("1", "2")]
        self.assertEqual(self.join([], *days_apart(days)), ([days[1]], True))

    def test_the_team_has_another_name_there(self):
        def whole(name, *more):
            return text({"teams": [{"name": name, "path": "teams/" + name}, *more],
                         "members": [row("ana", name)]})
        joined, clean = fetchedlook.join_registry(
            whole("ui"), whole("ui", {"name": "new"}), whole("ux"), {"ui": "ux"})
        joined = json.loads(joined)
        self.assertEqual([t["name"] for t in joined["teams"]], ["ux", "new"])
        self.assertEqual((joined["members"], clean), ([row("ana", "ux")], True))

    def test_the_list_there_still_has_the_old_name(self):
        """Then the rows stay under it, or each team would stand there twice."""
        listed = text({"teams": [{"name": "ui"}], "members": [row("ana", "ui")]})
        joined, clean = fetchedlook.join_registry(listed, listed, listed, {"ui": "ux"})
        self.assertEqual((joined, clean), (listed, True))
        joined, _clean = fetchedlook.join_registry(
            listed, text({"teams": [{"name": "ui"}],
                          "members": [row("ana", "ui"), row("bo", "ui")]}),
            listed, {"ui": "ux"})
        self.assertEqual(json.loads(joined)["members"], [row("ana", "ui"), row("bo", "ui")])

    def test_the_team_is_gone_there(self):
        old, mine = row("ana", "ui"), row("bo", "ui")
        self.assertEqual(self.join([old], [old], [], moved_teams={"ui": None}), ([], True))
        self.assertEqual(self.join([old], [old, mine], [], moved_teams={"ui": None}),
                         ([], False), "a row that only I have would be lost")

    def test_what_nobody_has_changed_stays_as_it_is_written(self):
        mine, theirs = b'{"members":  []}', b'{ "members": [{"user": "a", "team": "b"}]}'
        self.assertEqual(fetchedlook.join_registry(mine, mine, theirs), (theirs, True))
        self.assertEqual(fetchedlook.join_registry(mine, theirs, mine), (theirs, True))

    def test_other_fields_and_rows_that_memfor_does_not_know(self):
        base, mine, theirs = {"v": 1}, {"v": 1, "x": 2}, {"v": 3, "members": ["odd"]}
        joined, clean = fetchedlook.join_registry(*map(text, (base, mine, theirs)))
        self.assertEqual((json.loads(joined), clean), (
            {"v": 3, "x": 2, "teams": [], "members": ["odd"]}, True))

    def test_a_broken_list_names_its_side(self):
        good = text({"members": []})
        for number, side in enumerate(("in git", "here", "on the server")):
            for broken in (b"{", b"[]", b'{"teams": {}}', b'{"members": 4}', b"\xff"):
                texts = [good] * 3
                texts[number] = broken
                with self.subTest(side=side, text=broken), self.assertRaisesRegex(
                        gitenv.GitError, "the member list %s cannot be read" % side):
                    fetchedlook.join_registry(*texts)


def days_apart(rows):
    return [[r] for r in rows]


if __name__ == "__main__":
    unittest.main()
