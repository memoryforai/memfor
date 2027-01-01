"""What a session may not read: every other memory, and nothing of its own."""

from tests._paths import network_away
from tests.unit.ops._start_support import StartTestCase

import json
import os
import subprocess
import unittest
from unittest import mock

import agentware_lib.core.config.configkeys as configkeys
import agentware_lib.core.startrecord as startrecord
import agentware_lib.features.skillowner as skillowner
import agentware_lib.ops.closedplaces as closedplaces


class ClosedTest(StartTestCase):

    def closed(self, here=(), **change):
        return closedplaces.closed(self.record(**change), self.loaded(), here)

    def names(self, *here):
        return [os.path.relpath(p, self.tmp) for p in self.closed(here)]

    def test_all_but_mine_and_what_the_teams_share(self):
        self.more_memories()
        self.folder("work", ".git")
        private = os.path.join("ana", ".memfor", "private")
        self.assertEqual(self.names(), sorted(
            [os.path.join(private, name) for name in (".night", "id-own", "id-ui")] + ["home",
             "old-notes", os.path.join("work", ".git"), os.path.join("work", "README.md"),
             os.path.join("work", "teams", "ui"), os.path.join("work", "teams", "web")]))

    def test_private_files_of_a_team_that_nobody_knows_any_more(self):
        self.folder("ana", ".memfor", "private", "id-gone")
        self.folder("ana", ".memfor", "private", "id-ops")
        closed = self.closed()
        self.assertIn(self.private("id-gone"), closed)
        self.assertNotIn(self.private("id-ops"), closed)

    def test_a_memory_in_another_one(self):
        """Mine lies in the flat memory; another one lies in mine."""
        flat = self.settings["flat"] = self.tmp
        inner = self.team("work/teams/ops/deep", "own", "id-own")
        closed = self.closed()
        self.assertNotIn(flat, closed)
        self.assertIn(self.shop, closed)
        self.assertIn(os.path.join(self.ops, "deep"), closed)
        self.assertFalse([p for p in closed if self.ops.startswith(p)], closed)
        self.assertTrue(os.path.normpath(inner).startswith(self.ops))

    def test_the_folder_in_which_the_session_works(self):
        self.more_memories()
        for place in (self.flat + "/shop", self.ui, self.other):
            with self.subTest(place):
                os.makedirs(place, exist_ok=True)
                with self.assertRaises(startrecord.Refused) as caught:
                    self.closed([self.engine, place])
                self.assertEqual(caught.exception.situation, "other memory")
        self.assertEqual(self.names(self.work, self.ops, self.tmp, ""), self.names())
        self.folder("old-notes-2")
        self.assertEqual(self.names(self.flat + "-2"), self.names())

    def test_a_folder_that_cannot_be_listed(self):
        os.rename(self.work, self.work + "-gone")
        record = self.record()
        with self.assertRaises(startrecord.Refused) as caught:
            closedplaces.closed(record, self.loaded())
        self.assertEqual(caught.exception.situation, "file unreadable")

    def test_a_memory_on_a_network_that_is_away(self):
        """The start does not break off, and it closes the same places."""
        self.more_memories()
        given = self.record(), self.loaded(), [self.engine, self.shop]
        want = closedplaces.closed(*given)
        for away in (self.flat, self.other, self.tmp):
            with network_away(away):
                self.assertEqual(closedplaces.closed(*given), want, away)

    def test_the_engine_is_open_to_a_run_alone(self):
        """A plan may be about memfor itself. The records stay closed to both."""
        scripts = self.folder(self.engine, "scripts")
        for kind in ("chat", "job", "run"):
            fixed = closedplaces.unchanging(self.record(KIND=kind), self.shop)
            self.assertEqual(scripts in fixed, kind != "run", kind)
            self.assertIn(closedplaces.paths.memfor_home(), fixed)

    def test_the_other_lists_of_a_start_on_such_a_network(self):
        self.more_memories()
        self.write(self.work + "/.git", "gitdir: %s\n" % self.folder("history"))
        self.skill("theirs")
        record = self.record()

        def lists():
            return (closedplaces.closed(record, self.loaded()),
                    closedplaces.unchanging(record, self.shop),
                    closedplaces.foreign_skills(record),
                    [p for p in closedplaces.all_but([self.ui]) if self.tmp in p])

        want = lists()
        self.assertIn(self.tmp + os.sep + "history", want[0])
        with network_away(self.tmp):
            self.assertEqual(lists(), want)

    @staticmethod
    def link(target, path):
        """A link to a folder; on Windows a junction, which everybody may make."""
        if os.name == "nt":
            subprocess.run(["cmd", "/c", "mklink", "/J",
                            os.path.normpath(path), os.path.normpath(target)], check=True,
                           stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL)
        else:
            os.symlink(target, path)

    def test_links(self):
        self.more_memories()
        away = self.folder("away")
        self.link(away, self.work + "/teams/moved")
        self.link(self.ops, self.work + "/teams/me-too")
        self.link(self.tmp, self.work + "/teams/all")
        self.link(self.work, self.folder("links") + "/work")
        self.settings["repositories"]["home"]["folder"] = self.folder("links") + "/work"
        closed = self.closed([self.engine, self.shop])
        self.assertIn(away, closed)
        self.assertIn(self.ui, closed)
        for path in (self.ops, self.tmp, self.work, self.work + "/teams/moved"):
            self.assertNotIn(path, closed)
        self.assertEqual([p for p in closed if os.path.realpath(p) != p], [])

    def test_the_history_that_lies_elsewhere(self):
        """`git worktree add`: the notes of all teams stand in another folder."""
        main = self.folder("main", ".git", "worktrees", "work")
        self.write(main + "/commondir", "../..\n")
        self.write(self.work + "/.git", "gitdir: %s\n" % main)
        self.assertIn(os.path.join(self.tmp, "main", ".git"), self.closed())
        os.remove(main + "/commondir")
        self.assertIn(main, self.closed())


class RestTest(StartTestCase):

    def test_all_but_two_places(self):
        self.more_memories()
        self.write(self.tmp + "/a.txt", "x")
        self.link(self.shop, self.tmp + "/to-shop")
        self.link(self.ui, self.tmp + "/to-ui")
        self.link(self.folder("work", "teams", "ui", "deep"), self.tmp + "/into-ui")
        self.link(self.tmp, self.shop + "/up")
        self.link(self.tmp, self.tmp + "/round")
        rest = closedplaces.all_but([self.ui, self.flat + "/none"])
        near = sorted(os.path.relpath(p, self.tmp) for p in rest
                      if closedplaces.below(p, self.tmp))
        self.assertEqual(near, sorted(
            ["a.txt", "ana", "engine", "home", "shop", "to-shop",
             os.path.join("old-notes", ".initialized"), os.path.join("work", "README.md"),
             os.path.join("work", "shared"), os.path.join("work", "teams", "ops"),
             os.path.join("work", "teams", "registry.json"),
             os.path.join("work", "teams", "web")]))
        for path in rest:
            self.assertFalse(closedplaces.below(self.ui, os.path.realpath(path)), path)
        with mock.patch.object(closedplaces.tempfile, "gettempdir", lambda: self.tmp):
            rest = closedplaces.all_but([self.ui])
        self.assertNotIn(self.shop, rest)       # may be gone in the next moment
        self.assertIn(self.ops, rest)
        if os.name != "nt":
            self.assertNotIn("/proc", rest)
            self.assertTrue([p for p in rest if p.startswith("/etc")])

    link = staticmethod(ClosedTest.link)


class UnchangingTest(StartTestCase):

    def names(self, project=""):
        return {os.path.relpath(p, self.tmp) for p in
                closedplaces.unchanging(self.record(), project)}

    def test_what_the_lock_hangs_on(self):
        self.write(self.engine + "/scripts/agentware", "")
        self.folder("engine", ".claude")
        os.environ["AGENTWARE_SKILLS_LOCK_PATH"] = self.home + "/lock.json"
        want = {os.path.join("ana", ".memfor"), os.path.join("ana", "lock.json"),
                os.path.join("engine", "scripts"), os.path.join("engine", ".claude"),
                os.path.relpath(os.path.realpath(configkeys.HOME_CONFIG), self.tmp)}
        for project in ("", self.shop, self.tmp):
            self.assertEqual(self.names(project), want, project)

    def test_the_project_and_my_notes_stay_open(self):
        inside = self.folder("engine", "scripts", "shop")
        self.write(self.engine + "/scripts/agentware", "")
        found = self.names(inside)
        self.assertIn(os.path.join("engine", "scripts", "agentware"), found)
        for name in ("scripts", os.path.join("scripts", "shop")):
            self.assertNotIn(os.path.join("engine", name), found)

    def test_my_notes_in_the_folder_of_memfor(self):
        """Only the rest of it is closed for writing."""
        self.write(self.home + "/.memfor/settings.json", "{}")
        mine = self.folder("ana", ".memfor", "notes", "teams", "ops")
        found = [os.path.relpath(p, self.tmp) for p in
                 closedplaces.unchanging(self.record(MEMORY=mine), "")]
        self.assertIn(os.path.join("ana", ".memfor", "settings.json"), found)
        for names in ((), ("notes",), ("notes", "teams", "ops")):
            self.assertNotIn(os.path.join("ana", ".memfor", *names), found)


class SkillTest(StartTestCase):

    def test_whose_skill_it_is(self):
        """One rule for a chat and for the sync, and nothing is taken on a guess."""
        self.held("ours", self.ops)
        ours = self.skill("ours")
        self.write(self.ops + "/skills/lent/SKILL.md", "x")
        # Changed since it was approved, and from before the ids: ui has one of that name too,
        # so nobody knows. The other one only ops can have.
        for memory in (self.ops, self.work + "/teams/ui"):
            self.write(memory + "/skills/older/SKILL.md", "another text than the approved one")
        older = self.skill("older")
        self.write(self.ops + "/skills/changed/SKILL.md", "another text than the approved one")
        changed = self.skill("changed")
        self.skill("theirs")
        mine = self.skill("mine", team_id="id-ops")
        lent = self.skill("lent", self.folder("cache"), team_id="id-ui")
        self.skill("asked", status="quarantined")
        found = closedplaces.foreign_skills(self.record())
        self.assertEqual(found, {"lent": lent, "older": older, "theirs": os.path.join(
            self.home, ".claude", "skills", "theirs")})
        self.assertEqual(closedplaces.own_skills(self.record()), {
            "mine": mine, "ours": ours, "changed": changed})
        lock = skillowner.load(self.ops)
        self.assertEqual(sorted(lock.others), sorted([*found, "asked"]))

    def test_where_a_copy_lies_that_does_not_say_it(self):
        """The folder that its team has typed, else the one of the file, else the usual."""
        self.skill("lent", team_id="id-ui", harness_dir=None)
        lock = os.environ["AGENTWARE_SKILLS_LOCK_PATH"]
        with open(lock, encoding="utf-8") as f:
            data = json.load(f)
        for more, folder in (
                ({}, os.path.join(self.home, ".claude", "skills")),
                ({"harness_dirs": "no list"}, os.path.join(self.home, ".claude", "skills")),
                ({"harness_dir": self.folder("one")}, self.folder("one")),
                ({"harness_dir": self.folder("one"),
                  "harness_dirs": {"id-ui": self.folder("two")}}, self.folder("two"))):
            self.write(lock, json.dumps(dict(data, **more)))
            self.assertEqual(closedplaces.foreign_skills(self.record()),
                             {"lent": os.path.join(folder, "lent")}, more)

    def test_a_team_whose_id_cannot_be_read(self):
        """Nobody can say whose the skills are, so no chat opens with a guess."""
        self.skill("lent", team_id="id-ui")
        record = self.record()
        place = os.path.join(self.ops, ".team-id")
        if os.path.exists(place):
            os.remove(place)
        os.mkdir(place)
        for ask in (closedplaces.foreign_skills, closedplaces.own_skills):
            with self.assertRaises(startrecord.Refused) as said:
                ask(record)
            self.assertEqual(said.exception.situation, "file unreadable")

    def test_no_lock_file_and_a_broken_one(self):
        record = self.record()
        lock = os.environ["AGENTWARE_SKILLS_LOCK_PATH"] = self.home + "/lock.json"
        self.assertEqual(closedplaces.foreign_skills(record), {})
        for text in ("{", "[]", '{"skills": []}', '{"skills": {"a": 1}}'):
            self.write(lock, text)
            self.assertEqual(closedplaces.foreign_skills(record), {}, text)


class ChatTest(StartTestCase):

    def test_where_the_chats_lie(self):
        for name in ("CLAUDE_CONFIG_DIR", "CODEX_HOME"):
            os.environ.pop(name, None)
        self.assertEqual(closedplaces.chat_texts("claude"), [
            os.path.join(self.home, ".claude", n) for n in ("projects", "history.jsonl")])
        self.assertEqual(closedplaces.chat_texts("codex"), [
            os.path.join(self.home, ".codex", n)
            for n in ("sessions", "archived_sessions", "history.jsonl")])
        os.environ["CODEX_HOME"] = os.environ["CLAUDE_CONFIG_DIR"] = self.shop
        for harness in ("claude", "codex"):
            self.assertEqual(closedplaces.harness_home(harness), self.shop)


if __name__ == "__main__":
    unittest.main()
