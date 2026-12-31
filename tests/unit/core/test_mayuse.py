"""Owning unit file for `agentware_lib.core.mayuse` (R-MOD-06).

One computer, one session, and for each check the one thing that is wrong. Each
refusal has its own sentence, says what did not happen, and leaves every file of this
computer as it was. This test program is the harness of its own session, unless a test
needs a real one that has ended or belongs to somebody else.
"""

from tests._paths import CAN_SYMLINK, REPO_ROOT, link_folder, network_away
from tests.unit.core._record_support import CHAT, ComputerTestCase

import json
import os
import shutil
import tempfile
import time
import unittest
import uuid
from unittest import mock

import agentware_lib.core.config.mysettings as mysettings  # noqa: E402
import agentware_lib.core.mayuse as mayuse  # noqa: E402
import agentware_lib.core.say as say  # noqa: E402
import agentware_lib.core.startrecord as startrecord  # noqa: E402

Refused = startrecord.Refused


def codex_number(seconds):
    return str(uuid.UUID(int=int(seconds * 1000) << 80 | 7 << 76 | 2 << 62 | 5))


class SessionTestCase(ComputerTestCase):

    def setUp(self):
        super().setUp()
        self.begin()

    def begin(self, record=None, **change):
        """This program is the harness of a session."""
        self.record = record or startrecord.write(self.given(**change))
        os.environ.update(startrecord.handover(self.record))
        return self.record

    def second_team(self):
        return self.team("work", "ui", "id-ui")

    def goes(self, writing=True, folder=None, **asked):
        self.assertEqual(startrecord.may_use(folder, writing, **asked), self.record)

    def plain(self, writing=True, **asked):
        self.assertIsNone(startrecord.may_use(None, writing, **asked))

    def refused(self, situation, *words, writing=True, folder=None, **asked):
        """The sentence, after making sure that nothing was changed."""
        before = self.files()
        with self.assertRaises(Refused) as caught:
            startrecord.may_use(folder, writing, **asked)
        self.assertEqual(self.files(), before)
        said = str(caught.exception)
        self.assertEqual(caught.exception.situation, situation, said)
        self.assertIn("Nothing was saved." if writing else "Nothing was read.", said)
        for word in words:
            self.assertIn(word, said)
        return said


class RecordChecksTest(SessionTestCase):
    """Checks 1 and 2."""

    def test_a_session_may_use_its_own_memory(self):
        for writing in (True, False):
            self.goes(writing)
            self.goes(writing, self.ops)

    def test_without_a_record_it_is_a_plain_terminal(self):
        del os.environ[startrecord.VARIABLE]
        self.plain()

    def test_1_a_lost_record_is_never_none(self):
        os.unlink(self.record.path)
        for writing in (True, False):
            self.refused("lost start", "has lost its start record", writing=writing)

    def test_2_one_team_an_ended_or_foreign_session_goes_on(self):
        harness, record = self.session()
        self.begin(record)
        self.goes()  # an editor that was opened from another chat
        harness.end()
        self.plain()

    def test_2_two_teams_an_ended_session_needs_a_typed_team(self):
        self.second_team()
        harness, record = self.session()
        harness.end()
        self.begin(record)
        for writing in (True, False):
            self.refused("ended", "opened by a session that has ended", say.suggest(
                ["memfor", "--team", "ops"]), writing=writing)
        self.refused("ended", typed={"harness": "claude"})
        with mock.patch.dict(os.environ, {"MEMFOR_TEAM": "ops"}):
            self.refused("ended")
        self.plain(typed={"team": "ui"})

    def test_2_two_teams_a_foreign_session_is_refused(self):
        self.second_team()
        _, record = self.session()
        self.begin(record)
        for typed in ({}, {"team": "ops"}):
            self.refused("elsewhere", "another session that is still open",
                         "tmux set-environment -gu MEMFOR_START", typed=typed)

    def test_2_a_sandbox_that_hides_the_processes_counts_as_inside(self):
        self.second_team()
        _, record = self.session()
        self.begin(record)
        with mock.patch.object(startrecord.livingprocs, "processes", lambda: None):
            self.goes()


class OthersTest(SessionTestCase):
    """What counts as a second memory."""

    def others(self):
        return mayuse._Question(self.record, False, {}).alone is False

    def test_only_my_team(self):
        self.assertFalse(self.others())
        self.folder("work", "teams", ".trash")
        self.assertFalse(self.others())
        self.settings["repositories"]["work"]["moved_from"] = ["/old"]
        self.save_settings()
        self.assertFalse(self.others(), "the backup of a move is none")
        os.unlink(os.path.join(startrecord.home(), "settings.json"))
        self.assertFalse(self.others())

    def test_a_team_of_a_colleague_in_this_repository(self):
        self.team("work", "ui", "id-ui", mine=False)
        self.assertTrue(self.others())
        os.unlink(mysettings.path())
        self.assertTrue(self.others(), "nobody has to tell me")

    def test_a_team_of_mine_whose_folder_is_gone(self):
        self.settings["repositories"]["work"]["teams"]["id-ui"] = "ui"
        self.save_settings()
        self.assertTrue(self.others())

    def test_a_team_in_another_repository_also_if_it_is_not_there(self):
        self.settings["repositories"]["home"] = {"folder": "/gone", "teams": {"id-x": "x"}}
        self.save_settings()
        self.assertTrue(self.others())

    def test_a_team_beside_me_in_the_folder_that_the_settings_name(self):
        """The clone was made anew somewhere else; this session is still in the old one."""
        self.team("clone", "ops", "id-ops", mine=False)
        self.settings["repositories"]["work"]["folder"] = self.tmp + "/clone"
        self.save_settings()
        self.assertFalse(self.others())
        self.folder("clone", "teams", ".old")
        self.assertFalse(self.others())
        self.team("clone", "ui", "id-ui", mine=False)
        self.assertTrue(self.others())

    def test_my_memory_on_a_network_that_is_away(self):
        with network_away(os.path.join(self.tmp, "work")):
            self.assertFalse(self.others())
            self.team("work", "ui", "id-ui", mine=False)
            self.assertTrue(self.others())

    def test_a_memory_of_the_old_kind(self):
        self.settings["flat"] = self.folder("notes")
        self.save_settings()
        self.assertTrue(self.others())

    def test_settings_that_cannot_be_understood_count_as_a_second_memory(self):
        path = mysettings.path()
        for text in ("{", "[]", "{}", "[" * 100000, '{"format": 2}', '{"format": "1"}',
                     '{"format": 1, "repositories": []}',
                     '{"format": 1, "repositories": {"a": 1}}',
                     '{"format": 1, "repositories": {"a": {"teams": 1}}}'):
            self.write(path, text)
            self.assertTrue(self.others(), text)
        self.write(path, '{"format": 1}')
        self.assertFalse(self.others())


class TeamAndChatTest(SessionTestCase):
    """Checks 3 and 4."""

    def test_3_the_folder_has_another_id(self):
        for text in ("id-ui\n", "", None):
            if text is None:
                os.unlink(self.ops + "/.team-id")
            else:
                self.write(self.ops + "/.team-id", text)
            for writing in (True, False):
                self.refused("id gone", "does not carry the id of ops any more",
                             writing=writing)

    def test_3_the_folder_is_gone_or_its_id_cannot_be_read(self):
        os.unlink(self.ops + "/.team-id")
        os.mkdir(self.ops + "/.team-id")
        self.refused("id gone")
        os.rename(self.ops, self.ops + "2")
        self.refused("id gone")

    def test_4_a_chat_of_another_team(self):
        self.team("home", "ui", "id-ui")
        other = startrecord.write(self.given(TEAM_ID="id-ui", TEAM="ui"))
        startrecord.note_chat(CHAT, other)
        for name in ("CLAUDE_CODE_SESSION_ID", "CODEX_THREAD_ID"):
            with mock.patch.dict(os.environ, {name: CHAT}):
                for writing in (True, False):
                    said = self.refused("other chat", CHAT, "another team", writing=writing)
                    self.assertNotRegex(said, r"\bui\b", "no message names another team")

    def test_4_every_number_counts_not_only_the_first(self):
        other = startrecord.write(self.given(TEAM_ID="id-ui", TEAM="ui"))
        startrecord.note_chat(CHAT, self.record)
        startrecord.note_chat(CHAT[::-1], other)
        os.environ.update(CLAUDE_CODE_SESSION_ID=CHAT, CODEX_THREAD_ID=CHAT[::-1])
        self.refused("other chat", CHAT[::-1])

    def test_4_claude_without_a_chat_file_only_reads(self):
        os.environ["CLAUDE_CODE_SESSION_ID"] = CHAT
        before = self.files()
        self.goes(writing=False)
        self.assertEqual(self.files(), before)
        self.refused("no hook", "Open it with memfor, not with claude.")
        startrecord.note_chat(CHAT, self.record)
        self.goes()

    def test_4_a_codex_that_an_agent_of_claude_starts_only_reads(self):
        os.environ["CODEX_THREAD_ID"] = codex_number(time.time() + 5)
        self.goes(writing=False)
        self.refused("no hook", "not with codex.")

    def test_4_the_first_command_of_a_codex_chat_notes_it(self):
        self.second_team()
        self.begin(HARNESS="codex")
        number = os.environ["CODEX_THREAD_ID"] = codex_number(time.time() + 5)
        self.goes(writing=False)
        self.assertEqual(startrecord.chat(number)["START"], self.record["ID"])
        first = self.record
        self.begin(HARNESS="codex")  # `resume`, in a later session of this team
        self.goes()
        self.assertEqual(startrecord.chat(number)["START"], self.record["ID"])
        self.assertNotEqual(first["ID"], self.record["ID"])

    def test_4_an_older_codex_chat_needs_a_file_if_there_is_a_second_memory(self):
        self.begin(HARNESS="codex")
        old, no_time = codex_number(self.record.written - 60), CHAT
        self.second_team()
        for number in (old, no_time):
            os.environ["CODEX_THREAD_ID"] = number
            for writing in (True, False):
                self.refused("other chat", number, writing=writing)
        del self.settings["repositories"]["work"]["teams"]["id-ui"]
        self.save_settings()
        os.rename(os.path.join(self.tmp, "work", "teams", "ui"), self.folder("away") + "/ui")
        for number in (old, no_time):
            os.environ["CODEX_THREAD_ID"] = number
            self.goes()

    def test_4_where_nothing_can_be_noted_codex_only_reads(self):
        self.begin(HARNESS="codex")
        os.environ["CODEX_THREAD_ID"] = codex_number(time.time() + 5)
        with mock.patch.object(startrecord, "note_chat", side_effect=PermissionError(13, "no")):
            self.goes(writing=False)
            self.refused("chat not noted", "cannot note")


class SaidTest(SessionTestCase):
    """Checks 5, 6 and 7."""

    def test_5_each_variable_by_itself(self):
        other = self.team("home", "ui", "id-ui")
        for name, value in (
                ("MEMFOR_TEAM", "ui"), ("MEMFOR_REPO", "home"), ("MEMFOR_HARNESS", "codex"),
                ("AGENTWARE_KNOWLEDGE_DIR", other),
                ("AGENTWARE_ORG_ROOT", os.path.join(self.tmp, "home")),
                ("AGENTWARE_TEAM", "ui"), ("AGENTWARE_USER_HANDLE", "bob"),
                ("AGENTWARE_CONFIG_HOME", self.shop)):
            with mock.patch.dict(os.environ, {name: value}):
                for writing in (True, False):
                    self.refused("variable inside", name + "=" + value,
                                 "belongs to ops", writing=writing)
            with mock.patch.dict(os.environ, {name: ""}):
                self.goes()

    def test_5_what_the_start_handed_over_goes_in_any_spelling(self):
        self.begin(SWITCHES=self.shop)
        os.environ.update(
            MEMFOR_TEAM="work/ops", MEMFOR_REPO="work", MEMFOR_HARNESS="claude",
            AGENTWARE_KNOWLEDGE_DIR=os.path.join(self.ops, "..", "ops", ""),
            AGENTWARE_CONFIG_HOME=os.path.join(self.shop, "."))
        self.goes()
        os.environ["AGENTWARE_ORG_ROOT"] = os.path.join("~", "..", "work")
        self.goes()

    def test_6_something_else_is_typed(self):
        self.second_team()
        self.team("home", "shop", "id-shop")
        for typed, words in (
                ({"team": "ui"}, ('team "ui"', "--team ui")),
                ({"team": "home/ops"}, ('team "home/ops"',)),
                ({"team": "nobody"}, ("--team nobody",)),
                ({"repo": "home"}, ('repository "home"', "--repo home")),
                ({"harness": "codex"}, ("asked for Codex", "--harness codex")),
                ({"team": "ops", "harness": "codex"}, ("asked for Codex. Open",
                                                       "--team ops --harness codex")),
                ({"team": "/ops"}, ('team "/ops"',)),
                ({"team": "x/work/ops"}, ('team "x/work/ops"',))):
            self.refused("locked", "locked to ops, Claude Code", *words, typed=typed)
        self.refused("locked", writing=False, typed={"team": "ui"})
        for typed in ({"team": "ops"}, {"team": "work/ops", "repo": "work"},
                      {"harness": "claude"}, {"team": None, "repo": ""}):
            self.goes(typed=typed)

    def test_6_a_name_that_two_teams_have_is_compared_by_its_id(self):
        self.team("home", "ops", "id-other")
        self.refused("locked", "locked to work/ops", typed={"team": "ops"})
        self.refused("locked", typed={"team": "home/ops"})
        self.goes(typed={"team": "work/ops"})

    def test_6_a_team_that_has_got_a_new_name(self):
        self.settings["repositories"]["work"]["teams"]["id-ops"] = "operations"
        self.save_settings()
        self.refused("locked", "locked to operations", typed={"team": "ui"})
        self.goes(typed={"team": "operations"})
        self.goes(typed={"team": "ops"})
        self.settings["repositories"]["work"]["teams"]["id-new"] = "ops"
        self.save_settings()
        self.refused("locked", typed={"team": "ops"})

    def test_7_another_engine(self):
        other = self.folder("engine")
        self.begin(ENGINE=other)
        for writing in (True, False):
            self.refused("other engine", "another copy of memfor", other, writing=writing)


class PlaceTest(SessionTestCase):
    """Check 8."""

    def setUp(self):
        super().setUp()
        self.ui = self.second_team()
        self.work = os.path.join(self.tmp, "work")
        self.flat = self.folder("notes")
        self.settings["flat"] = self.flat
        self.save_settings()

    def test_8a_a_memory_place_lies_in_my_memory(self):
        for place in (self.ops, self.ops + "/learnings/new.md", self.work + "/shared",
                      self.work + "/shared/a.md", self.work + "/teams/registry.json",
                      os.path.join(self.ui, "..", "ops", "note.md")):
            self.goes(folder=place)
        for place in (self.ui, self.ui + "/note.md", self.work, self.work + "/teams",
                      self.ops + "2", self.shop, self.flat,
                      os.path.join(self.ops, "..", "ui", "note.md")):
            for writing in (True, False):
                self.refused("other memory", "locked to ops", folder=place, writing=writing)

    def link(self, target, *names):
        """A link to a folder, on every system."""
        return link_folder(target, os.path.join(*names))

    def test_8a_a_link_out_of_the_memory(self):
        self.refused("other memory", folder=self.link(self.ui, self.ops, "x") + "/note.md")
        self.refused("other memory", folder=self.link(self.ui, self.work, "shared") + "/a.md")
        self.goes(folder=self.link(self.ops, self.shop, "mine") + "/note.md")

    def test_8a_a_planted_member_list(self):
        kept = self.folder("away") + "/list.json"
        path = self.work + "/teams/registry.json"
        os.rename(path, kept)
        if CAN_SYMLINK:
            os.symlink(kept, path)
        else:  # whoever may make no link to a file cannot plant one
            path = kept
        self.refused("other memory", writing=False, folder=path)

    def test_8b_a_source_lies_anywhere_but_in_another_memory(self):
        self.team("home", "far", "id-far", mine=False)
        marked = self.folder("old")
        self.write(marked + "/.initialized", "x")
        for source in (self.shop, self.shop + "/a.md", self.ops + "/note.md",
                       self.work + "/shared/a.md", self.home):
            self.goes(writing=False, source=source)
        for source in (self.ui, self.ui + "/note.md", self.work + "/README.md",
                       self.flat + "/a.md", marked, marked + "/deep/er/a.md",
                       os.path.join(self.tmp, "home2", "..", "home", "teams", "far"),
                       self.link(self.ui, self.shop, "x") + "/note.md"):
            self.refused("other memory", "Nothing was read.", writing=False, source=source)

    def test_8b_a_known_memory_without_its_marks(self):
        self.settings["repositories"]["far"] = {"folder": self.folder("far"), "teams": {}}
        self.save_settings()
        self.refused("other memory", writing=False, source=self.tmp + "/far/a.md")

    def test_8_the_network_folder_of_all_is_away(self):
        """Windows cannot say then where a path leads. The answers stay the same."""
        with network_away(self.work, self.flat, self.shop, REPO_ROOT):
            for writing in (True, False):
                self.goes(writing, self.ops + "/a.md")
                self.refused("other memory", folder=self.ui + "/a.md", writing=writing)
            self.goes(writing=False, source=self.shop + "/a.md")
            for source in (self.ui + "/a.md", self.flat + "/a.md"):
                self.refused("other memory", writing=False, source=source)

    def test_8b_a_folder_above_a_memory_is_not_in_it(self):
        """The text of 8b forbids "in another memory", so what holds one goes through.
        Whoever reads everything below such a folder has to ask for each file.
        """
        projects = self.folder("projects")
        os.makedirs(projects + "/old/teams")
        self.write(projects + "/old/teams/registry.json", "{}")
        for above in (projects, self.tmp, os.path.dirname(self.tmp), os.sep):
            self.goes(writing=False, source=above)
        for inside in (projects + "/old", projects + "/old/teams", projects + "/old/src/a.md"):
            self.refused("other memory", writing=False, source=inside)

    def test_8b_a_project_that_itself_holds_a_mark(self):
        for name, mark in (("one", "teams/registry.json"), ("two", ".initialized")):
            project = self.folder(name)
            self.goes(writing=False, source=project)
            self.write(os.path.join(project, mark), "")
            self.refused("other memory", writing=False, source=project)
        for name, no_mark in (("three", "registry.json"), ("four", "teams/registry.json.md"),
                              ("five", "teams/ops/registry.json"), ("six", "initialized")):
            project = self.folder(name)
            self.write(os.path.join(project, no_mark), "")
            self.goes(writing=False, source=project)

    def test_8b_links_and_dots(self):
        os.makedirs(self.shop + "/a/b")
        self.link(self.link(self.ui, self.shop, "one"), self.shop, "two")
        kinds = []
        if CAN_SYMLINK:  # Windows allows these to some only, and junctions to all
            links = os.path.realpath(tempfile.mkdtemp())  # beside this computer's files
            self.addCleanup(shutil.rmtree, links)
            up = os.path.join(os.path.relpath(self.tmp, links), "work", "teams", "ui")
            for name, target in (("short", up), ("file", os.path.join(up, "note.md")),
                                 ("gone", os.path.join(up, "gone.md"))):
                os.symlink(target, os.path.join(links, name))
                kinds.append(os.path.join(links, name))
        for source in (*kinds, self.shop + "/one", self.shop + "/one/note.md",
                       self.link(self.tmp + "/work/teams", self.shop, "all") + "/ui",
                       self.shop + "/two/x", self.shop + "/a/b/../../../work/teams/ui/note.md",
                       self.shop + "/../work/teams/ops/../ui",
                       self.ops + "/../ui/note.md", self.ui + "/", self.ui + "/.",
                       "//" + self.ui.lstrip("/") if os.name != "nt" else self.ui,
                       os.path.relpath(self.ui, os.getcwd()) if os.name != "nt" else self.ui):
            with self.subTest(source=source):
                self.refused("other memory", writing=False, source=source)
        for source in (self.ui + "/../ops/note.md", self.shop + "/a/../b",
                       self.link(self.ops, self.shop, "mine") + "/a.md"):
            self.goes(writing=False, source=source)
        # `..` behind a link goes up from where the link leads. Not so on Windows: there
        # the words are put together first, and the file that is opened is /shop/a/x.md.
        behind = self.link(self.ui, self.shop, "a", "ui") + "/../x.md"
        if os.name == "nt":
            self.goes(writing=False, source=behind)
        else:
            self.refused("other memory", writing=False, source=behind)

    def test_8b_another_case_of_letters(self):
        """On a Mac and on Windows WORK is work. A system that tells them apart is made to
        do as those do, for the calls that ask it for a file.
        """
        real = os.lstat

        def without_case(path, *args, **kwargs):
            place = os.sep
            for name in os.path.normpath(path).split(os.sep):
                try:
                    found = [n for n in os.listdir(place) if n.lower() == name.lower()]
                except OSError:
                    found = []
                place = os.path.join(place, name if name in found or not found else found[0])
            return real(place, *args, **kwargs)

        self.folder("work", "shared")
        self.settings["repositories"]["far"] = {"folder": self.folder("far"), "teams": {}}
        self.save_settings()
        same = os.path.exists(self.tmp + "/WORK")
        with mock.patch.object(os, "lstat", real if same else without_case):
            for source in ("/WORK/teams/ui/a.md", "/work/TEAMS/UI", "/FAR/a.md", "/NOTES"):
                self.refused("other memory", writing=False, source=self.tmp + source)
            for source in ("/WORK/Teams/OPS/a.md", "/work/SHARED/a.md", "/SHOP"):
                self.goes(writing=False, source=self.tmp + source)

    def test_8b_another_memory_inside_mine(self):
        """The nearest memory above a place is the one in which it lies."""
        self.settings["flat"] = self.folder("work", "teams", "ops", "old notes")
        self.save_settings()
        copy = self.folder("work", "shared", "copy")
        self.write(copy + "/teams/registry.json", "{}")
        for source in (self.settings["flat"], self.settings["flat"] + "/a.md", copy + "/x/a.md"):
            self.refused("other memory", writing=False, source=source)
        self.goes(writing=False, source=self.ops + "/a.md")
        self.settings["flat"] = self.tmp  # and mine inside another one
        self.save_settings()
        self.goes(writing=False, source=self.ops + "/a.md")
        self.goes(writing=False, source=self.work + "/teams/registry.json")
        self.refused("other memory", writing=False, source=self.shop)


class WriteTest(SessionTestCase):
    """Check 9."""

    def rows(self, *rows):
        self.registry(os.path.join(self.tmp, "work"), list(rows))

    def test_9_my_row_carries_the_id_of_the_team(self):
        for row in ({"user": "ana", "team": "ops"}, {"user": "ana", "team": "old name",
                                                     "team_id": "id-ops"}):
            self.rows("strange", row)
            self.goes()
        for row in ({"user": "bob", "team": "ops"}, {"user": "ana", "team": "ui"},
                    {"user": "ana", "team": "ops", "team_id": "id-ui"}):
            self.rows(row)
            self.refused("no member", "no longer a member of ops")
            self.goes(writing=False)

    def test_9_a_member_list_that_cannot_be_read(self):
        path = os.path.join(self.tmp, "work", "teams", "registry.json")
        for text in ("{", "[]", "{}", '{"members": {}}', "<<<<<<< HEAD\n"):
            self.write(path, text)
            self.refused("file unreadable", "registry.json cannot be read")
        os.unlink(path)
        said = self.refused("file unreadable")
        self.assertNotIn("Other repositories", said)
        self.team("home", "shop", "id-shop")
        self.refused("file unreadable, several", "Other repositories go on working.")

    def test_9_somebody_has_locked_the_team(self):
        path = self.ops + "/" + mayuse.MEMORY_LOCK
        lock = {"who": "bob", "computer": "macbook", "why": "moving", "since": "09:12",
                "start": ""}
        for text, words in (
                (json.dumps(lock), ('ops is locked by bob (macbook) since 09:12: "moving".',
                                    "memory unlock")),
                (json.dumps(dict(lock, start="261226-000000000000")), ("bob",)),
                ("{", ("locked by ? (?)",)), ("[]", ()), ('{"who": 1}', ())):
            self.write(path, text)
            self.refused("memory locked", *words)
            self.goes(writing=False)
        self.write(path, json.dumps(dict(lock, start=self.record["ID"])))
        self.goes()
        os.unlink(path)
        os.mkdir(path)
        self.refused("memory locked")

    def test_9_is_asked_again_under_the_lock(self):
        mayuse.still_may_write(self.record)
        self.write(self.ops + "/.team-id", "id-ui\n")
        with self.assertRaises(Refused) as caught:
            mayuse.still_may_write(self.record)
        self.assertEqual(caught.exception.situation, "id gone")
        self.assertIn("folder of ops", str(caught.exception))
        self.assertIn("Nothing was saved.", str(caught.exception))
        self.write(self.ops + "/.team-id", "id-ops\n")
        self.rows()
        with self.assertRaises(Refused):
            mayuse.still_may_write(self.record)


class WordsTest(SessionTestCase):

    def test_the_word_for_what_did_not_happen_can_be_given(self):
        os.unlink(self.ops + "/.team-id")
        for doing, words in (("start", "Nothing was started."),
                             ("ask", "The model was not asked.")):
            with self.assertRaises(Refused) as caught:
                startrecord.may_use(None, False, doing=doing)
            self.assertIn(words, str(caught.exception))

    def test_a_person_with_one_memory_never_reads_the_word_team(self):
        """The folder is called `teams`, so only words outside of paths count."""
        os.environ["CLAUDE_CODE_SESSION_ID"] = CHAT
        startrecord.note_chat(CHAT, startrecord.write(self.given(TEAM_ID="id-x")))
        said = self.refused("other chat")
        os.unlink(os.path.join(startrecord.chats(), CHAT))
        said += self.refused("no hook")
        del os.environ["CLAUDE_CODE_SESSION_ID"]
        said += self.refused("other memory", folder=self.shop)
        said += self.refused("locked", typed={"harness": "codex"})
        said += self.refused("locked", typed={"team": "ui"}).replace("--team ui", "")
        self.write(self.ops + "/.team-id", "x")
        said += self.refused("id gone")
        self.assertNotRegex(said.replace(self.ops, ""), r"(?i)team")


if __name__ == "__main__":
    unittest.main()
