"""Owning unit file for `agentware_lib.core.config.sessionplace` (R-MOD-06).

Every lookup of the engine asks place() first. In a session it gets the memory of the
record and nothing else; in a plain terminal the team that section 4 of the design
finds; and where nobody has typed `memfor setup`, the answer of before.
"""

from tests.unit.core import _whichteam_cases as cases
from tests.unit.core._session_support import Session
from tests.unit.core._whichteam_support import WorldTestCase, bare, startrecord, whichteam

import os
import unittest
from unittest import mock

import agentware_lib.core.config as config
import agentware_lib.core.config.sessionplace as sessionplace
import agentware_lib.core.livingprocs as livingprocs
import agentware_lib.core.routing as routing
import agentware_lib.knowledge.index.indexlock as indexlock

CHAT = "0a1b2c3d-1111-4222-8333-444455556666"
OLD = ("AGENTWARE_KNOWLEDGE_DIR", "AGENTWARE_ORG_ROOT", "AGENTWARE_TEAM")


class PlaceTestCase(WorldTestCase):

    def memory(self, repository, team):
        return os.path.join(self.tmp, repository, "teams", team)

    def looked_up(self):
        """What each of the lookups of before says now."""
        return (config.resolve_knowledge_dir(), config.resolve_org_root(),
                config.resolve_team(), config.resolve_org_team_dir(),
                routing.resolve_user_handle())

    def is_team(self, repository, team, me):
        memory = self.memory(repository, team)
        self.assertEqual(self.looked_up(),
                         (memory, os.path.join(self.tmp, repository), team, memory, me))

    def no(self, situation, **env):
        before = self.everything()
        with mock.patch.dict(os.environ, env):
            for ask in (config.resolve_knowledge_dir, config.resolve_org_root,
                        config.resolve_team, routing.resolve_user_handle):
                with self.assertRaises(startrecord.Refused) as got:
                    ask()
                self.assertEqual(got.exception.situation, situation, str(got.exception))
        self.assertEqual(self.everything(), before)
        return bare(got.exception)


class BeforeTest(PlaceTestCase):
    """Nobody has typed `memfor setup` and no start is involved."""

    def test_nothing_is_asked_and_nothing_made(self):
        with mock.patch.object(whichteam, "decide", side_effect=AssertionError):
            self.assertIsNone(sessionplace.place())
            self.assertEqual(self.looked_up(), (None,) * 5)
            notes = self.folder("notes")
            with mock.patch.dict(os.environ, {OLD[0]: notes, "CLAUDECODE": "1",
                                              "CLAUDE_CODE_SESSION_ID": CHAT}):
                self.assertEqual(config.resolve_knowledge_dir(), notes)
        self.assertFalse(os.path.exists(startrecord.home()))

    def test_a_chosen_team_without_settings_is_refused(self):
        self.no("nothing set up, no terminal", MEMFOR_TEAM="ops")


class TerminalTest(PlaceTestCase):

    def test_the_default_and_the_words(self):
        self.build("memories", "work", "client")
        self.is_team("memories", "personal", "ana")
        with mock.patch.dict(os.environ, MEMFOR_TEAM="ops"):
            self.is_team("work", "ops", "a.miller")
        with mock.patch.dict(os.environ, {OLD[1]: os.path.join(self.tmp, "client"),
                                          OLD[2]: "ui"}):
            self.is_team("client", "ui", "ana")
        self.no("no team", MEMFOR_TEAM="opz")

    def test_the_name_in_the_repository_stands_before_the_old_one(self):
        """R14: two repositories, two names of one person."""
        self.build("memories", "work")
        self.write(self.old_config, "AGENTWARE_USER_HANDLE=before\n")
        with mock.patch.dict(os.environ, MEMFOR_TEAM="ops"):
            self.assertEqual(routing.resolve_user_handle(), "a.miller")
        self.assertEqual(routing.resolve_user_handle(), "ana")

    def test_config_env_no_longer_decides(self):
        self.build("memories")
        self.write(self.old_config, "%s=%s\n" % (OLD[0], self.folder("elsewhere")))
        self.is_team("memories", "personal", "ana")

    def test_a_folder_that_is_none_of_my_teams_goes_as_before(self):
        self.build("memories")
        notes = self.folder("notes")
        self.write(os.path.join(notes, "learnings", "one.md"), "x")
        with mock.patch.dict(os.environ, {OLD[0]: notes, "AGENTWARE_USER_HANDLE": "bo"}):
            self.assertEqual(self.looked_up(), (notes, None, None, None, "bo"))

    def test_a_flat_memory(self):
        notes = self.folder("notes")
        self.build("memories", flat=notes, default={})
        self.assertEqual(self.looked_up(), (notes, None, None, None, None))

    def test_a_mistyped_name_makes_nothing(self):
        self.build("memories")
        self.no("old name wrong", **{OLD[0]: os.path.join(self.tmp, "nots")})

    def test_a_command_that_makes_a_memory_goes_on_without_one(self):
        self.build("memories", "work", default={"harness": "claude"})
        self.no("which team")
        with sessionplace.Command(makes=True):
            self.assertEqual(self.looked_up(), (None,) * 5)
            with mock.patch.dict(os.environ, {OLD[1]: os.path.join(self.tmp, "work")}):
                self.assertEqual(config.resolve_org_root(), os.path.join(self.tmp, "work"))
            with mock.patch.dict(os.environ, MEMFOR_TEAM="opz"):
                with self.assertRaises(startrecord.Refused):
                    config.resolve_knowledge_dir()


class SessionPlaceTest(PlaceTestCase):

    def setUp(self):
        super().setUp()
        self.build("memories", "work")
        self.env = self.session(cases.ALIVE)

    def test_the_record_decides(self):
        with mock.patch.dict(os.environ, self.env):
            self.is_team("work", "ops", "a.miller")
        with mock.patch.dict(os.environ, MEMFOR_START=self.env["MEMFOR_START"]):
            self.is_team("work", "ops", "a.miller")

    def test_nobody_else_does(self):
        for name, value in ((OLD[0], self.memory("work", "ui")), (OLD[2], "ui"),
                            ("MEMFOR_TEAM", "personal"), ("AGENTWARE_USER_HANDLE", "bo")):
            said = self.no("variable inside", **dict(self.env, **{name: value}))
            self.assertIn("the session belongs to ops", said)
        self.write(os.path.join(self.memory("work", "ops"), ".team-id"), "id-new\n")
        self.no("id gone", **self.env)

    def test_who_takes_the_variable_away_is_still_inside(self):
        """`AGENTWARE_KNOWLEDGE_DIR= AGENTWARE_TEAM=ui agentware recall …`"""
        self.no("lost start")
        self.no("lost start", **{OLD[0]: "", OLD[1]: os.path.join(self.tmp, "work"),
                                 OLD[2]: "ui"})
        self.no("lost start", MEMFOR_START=" ", MEMFOR_TEAM="ui")
        with sessionplace.Command(makes=True):
            self.no("lost start", **{OLD[1]: os.path.join(self.tmp, "work")})
        os.remove(self.env["MEMFOR_START"])
        self.no("lost start")

    def test_a_chat_that_memfor_knows_needs_its_record(self):
        record = startrecord.read(self.env["MEMFOR_START"])
        startrecord.note_chat(CHAT, record)
        self.new_terminal()
        self.is_team("memories", "personal", "ana")
        for name in ("CLAUDE_CODE_SESSION_ID", "CODEX_THREAD_ID"):
            self.no("lost start", **{name: CHAT})
            self.no("set up already", **{name: "../settings.json"})     # a chat from before
        os.remove(os.path.join(startrecord.home(), "settings.json"))
        with mock.patch.dict(os.environ, {"CLAUDE_CODE_SESSION_ID": "../settings.json"}):
            self.assertIsNone(config.resolve_knowledge_dir(), "and nothing is set up")
        self.no("lost start", CLAUDE_CODE_SESSION_ID=CHAT)

    def test_another_session_beside_mine_is_nothing_to_me(self):
        self.new_terminal()
        beside = Session(self)
        self.session(cases.ALIVE, pid=beside.pid)
        self.is_team("memories", "personal", "ana")
        self.session(cases.ENDED)
        self.is_team("memories", "personal", "ana")

    def test_where_no_process_can_be_seen_this_is_only_a_guard(self):
        with mock.patch.object(livingprocs, "processes", lambda: None):
            self.is_team("memories", "personal", "ana")


class CommandTest(PlaceTestCase):

    def setUp(self):
        super().setUp()
        self.build("memories", "work")
        self.env = self.session(cases.ALIVE)
        patch = mock.patch.dict(os.environ, self.env)
        patch.start()
        self.addCleanup(patch.stop)
        self.real, self.asked = startrecord.may_use, []
        patch = mock.patch.object(startrecord, "may_use", self.may_use)
        patch.start()
        self.addCleanup(patch.stop)

    def may_use(self, *args, **more):
        self.asked.append((args, more))
        return self.real(*args, **more)

    def test_one_command_asks_once_and_never_for_long(self):
        with sessionplace.Command():
            for _ in range(5):
                self.is_team("work", "ops", "a.miller")
            self.assertEqual(len(self.asked), 1)
            with mock.patch.dict(os.environ, MEMFOR_TEAM="personal"):
                with self.assertRaises(startrecord.Refused):
                    config.resolve_knowledge_dir()
            self.assertLess(sessionplace.KEEP_SECONDS, 5)
            later = sessionplace.time.monotonic() + sessionplace.KEEP_SECONDS
            with mock.patch.object(sessionplace.time, "monotonic", lambda: later):
                os.remove(self.env["MEMFOR_START"])
                with self.assertRaises(startrecord.Refused):
                    config.resolve_knowledge_dir()
        self.assertIsNone(sessionplace.Command.now)

    def test_a_refusal_that_was_swallowed_is_kept(self):
        os.remove(self.env["MEMFOR_START"])
        with sessionplace.Command() as command:
            self.assertIsNone(command.refused)
            try:
                config.resolve_knowledge_dir()
            except Exception:
                pass
            self.assertEqual(command.refused.situation, "lost start")

    def test_a_command_inside_a_command(self):
        with sessionplace.Command() as outer:
            with sessionplace.meaning(None):
                self.assertIsNone(config.session_place())
            self.assertIs(sessionplace.Command.now, outer)
            self.is_team("work", "ops", "a.miller")

    def test_a_place_that_somebody_names(self):
        shop, other = self.folder("shop"), self.memory("work", "ui")
        sessionplace.may_read(shop)
        with self.assertRaises(startrecord.Refused):
            sessionplace.may_read(other)
        with mock.patch.dict(os.environ):
            del os.environ["MEMFOR_START"]
            with self.assertRaises(startrecord.Refused) as got:
                sessionplace.may_read(shop)
            self.assertEqual(got.exception.situation, "lost start")
            self.new_terminal()
            sessionplace.may_read(other)

    def test_what_an_index_or_a_walk_names(self):
        """The own notes cost no question at all, for there are thousands of them."""
        mine, other = self.memory("work", "ops"), self.memory("work", "ui")
        with sessionplace.Command(writes=False):
            sessionplace.place()
            count = len(self.asked)
            for name in ("a.md", os.path.join("learnings", "not-there.md")):
                sessionplace.may_open(os.path.join(mine, name))
            with mock.patch.object(sessionplace, "KEEP_SECONDS", 0):    # nor much later
                sessionplace.may_open(os.path.join(mine, "a.md"))
            self.assertEqual(len(self.asked), count)
            sessionplace.may_open(self.folder("shop"))
            for path in (other, os.path.join(mine, "..", "ui", "a.md"), mine + "-2/a.md"):
                with self.assertRaises(startrecord.Refused, msg=path):
                    sessionplace.may_open(path)
        with mock.patch.dict(os.environ):
            del os.environ["MEMFOR_START"]
            sessionplace.may_open(other)    # the lookup itself has asked before

    def test_who_may_write_under_the_lock(self):
        mine, other = self.memory("work", "ops"), self.memory("work", "ui")
        sessionplace.may_write(mine)
        self.assertTrue(self.asked[-1][0][1], "asked for writing")
        with sessionplace.Command(writes=False):
            sessionplace.may_write(mine)
            self.assertFalse(self.asked[-1][0][1])
        sessionplace.may_write(self.folder("locks"))
        with self.assertRaises(startrecord.Refused):
            sessionplace.may_write(other)
        with mock.patch.dict(os.environ):
            del os.environ["MEMFOR_START"]
            count = len(self.asked)
            sessionplace.may_write(other)
            self.assertEqual(len(self.asked), count, "a plain terminal is asked elsewhere")

    def test_the_lock_asks_again(self):
        """A merge has put another team into the folder while this one waited."""
        mine = self.memory("work", "ops")
        self.write(os.path.join(mine, ".team-id"), "0123456789abcdef0123\n")
        with self.assertRaises(startrecord.Refused):
            with indexlock._index_lock(mine):
                self.fail("it writes into another team")
        with mock.patch.object(sessionplace, "may_write"), indexlock._index_lock(mine):
            pass    # and the lock was given back


if __name__ == "__main__":
    unittest.main()
