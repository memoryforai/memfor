"""Owning unit file for `agentware_lib.ops.teamsave` (R-MOD-06).

The two commands themselves stand in `test_team.py`, and what two people see of them in
`tests/integration/test_two_clones.py`.
"""

import json
import os
import unittest

from tests.unit.ops._send_support import SendTestCase

import agentware_lib.core.filelock as filelock  # noqa: E402
import agentware_lib.core.teamid as teamid  # noqa: E402
import agentware_lib.core.wholefile as wholefile  # noqa: E402
import agentware_lib.ops.saver as saver  # noqa: E402
import agentware_lib.ops.teamsave as teamsave  # noqa: E402
from tests.unit.ops._gitenv_support import gitenv  # noqa: E402

LISTED = "teams/registry.json"


def listed(*rows):
    return json.dumps({"teams": [{"name": t} for _, t in rows],
                       "members": [{"user": u, "team": t} for u, t in rows]}) + "\n"


class TeamsaveTestCase(SendTestCase):

    def setUp(self):
        super().setUp()
        self.first_save()
        self.addCleanup(wholefile.begin)
        self.addCleanup(saver.FAULTS.clear)
        wholefile.begin()

    def makes(self, team, *files):
        """What `team create` writes for this team -> its id."""
        for name in ("MAIN.md", *files):
            path = self.path("teams/%s/%s" % (team, name))
            os.makedirs(os.path.dirname(path), exist_ok=True)
            wholefile.write_whole(path, "ana\n")
        number = teamid.new()
        teamsave.write(self.repo, team, number)
        wholefile.write_whole(self.path(LISTED), listed(("ana", team)))
        return number


class NumberTest(TeamsaveTestCase):

    def number(self, team, made=False, another=False):
        return teamsave.number(self.repo, team, made, another)

    def test_a_team_that_has_an_id_keeps_it(self):
        self.assertIsNone(self.number("ops"))

    def test_an_old_team_gets_the_same_id_on_every_computer(self):
        self.he({"teams/old/work/a.md": "a\n"})
        self.assertSent(self.send())
        first = gitenv.line(self.repo, "rev-list", "--max-parents=0", "HEAD")
        want = teamid.calculate([first], "old")
        self.assertEqual(self.number("old"), want)
        self.assertEqual(teamsave.number(self.his, "old", False, False), want)

    def test_a_folder_that_git_does_not_have_gets_a_new_one(self):
        self.note("old", "a.md")
        self.assertNotEqual(self.number("old"), self.number("old"))
        self.assertNotEqual(self.number("fresh", made=True), self.number("fresh", made=True))

    def test_a_clone_without_its_first_commit(self):
        self.he({"teams/old/work/a.md": "a\n"})
        short = os.path.join(self.tmp, "short")
        gitenv.git(self.tmp, "clone", "-q", "--depth", "1", "file://" + (
            "/" if os.name == "nt" else "") + self.slashes(self.hub), short)
        with self.assertRaises(teamsave.Refused) as caught:
            teamsave.number(short, "old", False, False)
        self.assertIn("git fetch --unshallow", caught.exception.parts["why"])

    def test_two_folders_with_one_id(self):
        self.note("copy", ".team-id", self.read("teams/ops/.team-id").decode())
        with self.assertRaises(teamsave.Refused) as caught:
            self.number("copy")
        self.assertEqual((caught.exception.situation, caught.exception.parts),
                         ("two with one id", {"team": "copy", "other": "ops"}))
        self.assertRegex(self.number("copy", another=True), r"^[0-9a-f]{20}$")

    def test_a_team_without_a_copy_gets_no_second_id(self):
        with self.assertRaises(teamsave.Refused) as caught:
            self.number("ops", another=True)
        self.assertEqual(caught.exception.situation, "no second id")

    def test_an_id_that_cannot_be_read_is_not_written_over(self):
        os.makedirs(self.path("teams/odd/.team-id"))
        with self.assertRaises(teamsave.Refused) as caught:
            self.number("odd")
        self.assertIn("cannot be read", caught.exception.parts["why"])


class NewsTest(TeamsaveTestCase):

    def test_the_news_come_before_a_name_is_taken(self):
        self.he({"teams/new/.team-id": "id-his\n"})
        self.assertEqual(teamsave.news(self.repo), [])
        self.assertEqual(teamsave.ids(self.repo)["new"], "id-his")

    def test_without_the_server_it_goes_on(self):
        self.he({"teams/new/.team-id": "id-his\n"})
        os.rename(self.hub, self.hub + "-away")
        self.assertEqual(teamsave.news(self.repo), [])
        self.assertNotIn("new", teamsave.ids(self.repo))

    def test_nobody_asks_the_server_if_sending_is_switched_off(self):
        self.he({"teams/new/.team-id": "id-his\n"})
        for key in ("AGENTWARE_KB_PUSH", "AGENTWARE_KB_AUTOCOMMIT"):
            os.environ[key] = "0"
            self.assertEqual(teamsave.news(self.repo), [])
            self.assertNotIn("new", teamsave.ids(self.repo), key)
            del os.environ[key]

    def test_a_folder_outside_of_git(self):
        self.assertEqual(teamsave.news(self.home), [])
        with teamsave.quiet(self.home):
            pass
        self.assertEqual(os.listdir(self.home), [".gitconfig"])


class QuietTest(TeamsaveTestCase):

    def test_no_save_runs_meanwhile(self):
        with teamsave.quiet(self.repo):
            with self.assertRaises(gitenv.Busy), gitenv.Lock(self.clone.save_lock, 0.1):
                pass
        with gitenv.Lock(self.clone.save_lock, 1):
            pass

    def test_another_save_that_does_not_end(self):
        self.addCleanup(setattr, saver, "WAIT", saver.WAIT)
        saver.WAIT = 0.1
        with gitenv.Lock(self.clone.save_lock, 1):
            with self.assertRaises(filelock.NoLock) as caught, teamsave.quiet(self.repo):
                self.fail("it was not quiet")
        self.assertEqual((caught.exception.situation, caught.exception.folder),
                         ("held", self.repo))


class SendTest(TeamsaveTestCase):

    def sends(self, team, made=None):
        lines, code = teamsave.send(self.repo, team, "ana",
                                    "chore(%s): team create" % team, made)
        self.assertEqual(code, 0)
        return lines

    def test_the_team_and_the_member_list_go_in_one_commit(self):
        self.makes("new")
        self.assertEqual(self.sends("new"), [
            "memfor: saved and sent: teams/new/MAIN.md and 2 more."])
        self.assertEqual(self.there(LISTED), self.read(LISTED))
        self.assertEqual(self.log()[0], "chore(new): team create")
        self.assertEqual(self.server("show", "--format=", "--name-only", "main").split(), [
            "teams/new/.team-id", "teams/new/MAIN.md", LISTED])

    def test_somebody_was_faster(self):
        """His team stands. Mine leaves no trace, not even on the shelf."""
        number = self.makes("new", "work/a.md")
        self.he({"teams/new/.team-id": "id-his\n", "teams/new/MAIN.md": "ben\n",
                 LISTED: listed(("ben", "new"))})
        with self.assertRaises(teamsave.Refused) as caught:
            self.sends("new", made=number)
        self.assertEqual((caught.exception.situation, caught.exception.parts),
                         ("taken", {"team": "new", "who": "ben"}))
        self.assertEqual(self.read("teams/new/MAIN.md"), b"ben\n")
        self.assertEqual(self.read(LISTED).decode(), listed(("ben", "new")))
        self.assertFalse(os.path.exists(self.path("teams/new/work/a.md")))
        self.assertEqual(self.kept("MAIN.md") + self.kept("registry.json"), [])
        self.assertEqual(self.there("teams/new/.team-id"), b"id-his\n")

    def test_a_text_of_the_person_stays_on_the_shelf(self):
        number = self.makes("new")
        self.note("new", "own.md", "typed by hand\n")
        self.he({"teams/new/.team-id": "id-his\n"})
        with self.assertRaises(teamsave.Refused) as caught:
            self.sends("new", made=number)
        self.assertEqual(len(self.kept("own.md")), 1)
        self.assertIn("teams/new/work/own.md", "".join(caught.exception.more))

    def test_who_has_made_it_without_a_member_list(self):
        self.he({"teams/new/.team-id": "id-his\n"})
        self.assertSent(self.send())
        self.assertEqual(teamsave.maker(self.clone, "HEAD", "new"), "ana")  # git's name
        for text in ("{", "[]", '{"members": 3}', '{"members": [3, {"team": "new"}]}'):
            self.he({LISTED: text})
            self.assertEqual(teamsave.maker(gitenv.Clone(self.his), "HEAD", "new"), "ana")

    def test_the_switch_that_saves_nothing(self):
        self.makes("new")
        os.environ["AGENTWARE_KB_AUTOCOMMIT"] = "0"
        self.assertEqual(self.sends("new"), [])
        self.assertIsNone(self.text("teams/new/MAIN.md"))


if __name__ == "__main__":
    unittest.main()
