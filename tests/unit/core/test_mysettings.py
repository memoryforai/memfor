"""Owning unit file for `agentware_lib.core.config.mysettings` (R-MOD-06).

The file is changed by real processes at once, read while it is replaced, and laid
down in every broken form that a person or a newer version can leave behind. The
second half breaks one repository after the other: only the one that is meant may
stop a command (R15).
"""

from tests._paths import HAS_MODE_BITS
from tests.unit.core._settings_support import HomeTestCase, SCRIPTS, mysettings

import concurrent.futures
import contextlib
import json
import os
import stat
import subprocess
import sys
import threading
import time
import unittest
from unittest import mock

import agentware_lib.core.filelock as filelock
import agentware_lib.core.startrecord as startrecord

#: One writer as a process of its own. The pause stands between reading and writing:
#: without the lock most entries would be lost.
WRITER = """
import sys, time
sys.path.insert(0, sys.argv[1])
import agentware_lib.core.config.mysettings as mysettings
number = sys.argv[2]
def edit(data):
    time.sleep(0.02)
    mysettings.enter_team(data, "work", "id-" + number, "team-" + number)
sys.stdin.readline()
mysettings.change(edit)
"""


class FileTest(HomeTestCase):

    def ready(self, **more):
        self.repository("work", teams=["ops"])
        self.settings(repositories={"work": self.enter("work", teams=["ops"])}, **more)

    def test_without_a_file_nothing_is_made(self):
        before = self.everything()
        self.assertIsNone(mysettings.load())
        self.assertIsNone(mysettings.change(self.fail))
        self.assertEqual(self.everything(), before, "no folder, no lock file")

    def test_settings_that_go_while_a_writer_waits_do_not_come_back(self):
        """The way back is to rename the file: nobody may begin a new one by himself."""
        self.ready()

        @contextlib.contextmanager
        def waited():
            os.remove(mysettings.path())
            yield
        with mock.patch.object(mysettings, "_locked", waited):
            self.assertIsNone(mysettings.change(self.fail))
        self.assertFalse(os.path.exists(mysettings.path()))

    def test_the_moment_in_which_a_writer_moves_the_new_file(self):
        """Windows can say then that there is no file. "None" would send a note to the
        place of before."""
        self.ready()
        mysettings.change(lambda d: d.update(flat="/notes"))
        real, left = open, []

        def gone(name, *more, **how):
            if name == mysettings.path() and left:
                left.pop()
                raise FileNotFoundError(2, "gone", name)
            return real(name, *more, **how)
        with mock.patch.object(mysettings, "open", gone, create=True):
            left[:] = [1]
            self.assertEqual(mysettings.load()["flat"], "/notes")
            left[:] = [1]
            with mock.patch.object(os.path, "lexists", lambda path, real=os.path.lexists:
                                   path != mysettings.path() and real(path)):
                self.assertTrue(mysettings.is_there())
                left[:] = [1]
                mysettings.change(lambda d: d.update(flat="/more"))
            left[:] = [1]
            with mysettings._locked(), \
                    mock.patch.object(mysettings, "LOCK_WAIT_SECONDS", 0.1), \
                    concurrent.futures.ThreadPoolExecutor(1) as other:
                with self.assertRaises(mysettings.Unusable) as got:    # never "none"
                    other.submit(mysettings.load).result()
        self.assertEqual(got.exception.situation, "settings unreadable")
        self.assertEqual(mysettings.load()["flat"], "/more")

    def test_who_renames_the_file_goes_back(self):
        """The lock file stays there, and nobody has to wait or is refused."""
        self.ready()
        mysettings.change(lambda d: d.update(flat="/notes"))
        os.rename(mysettings.path(), mysettings.path() + ".old")
        for locks in (mysettings._locks, None):
            with mock.patch.object(mysettings, "_locks", locks):
                self.assertIsNone(mysettings.load())
                self.assertFalse(mysettings.is_there())
        self.assertIsNone(mysettings.change(self.fail))
        mysettings.change(lambda d: self.assertIsNone(mysettings.load()), create=True)

    def test_a_reader_finds_the_settings_at_every_moment(self):
        self.ready()
        mysettings.change(lambda d: d.update(flat="0"))
        done, found = threading.Event(), []

        def read():
            while not done.is_set():
                found.append(mysettings.load() is not None and mysettings.is_there())
                time.sleep(0.002)       # on Windows an open file cannot be replaced
        with concurrent.futures.ThreadPoolExecutor(3) as pool:
            readers = [pool.submit(read) for _ in range(3)]
            try:
                for number in range(200):
                    mysettings.change(lambda d: d.update(flat=str(number)))
            finally:
                done.set()
            for reader in readers:
                reader.result()
        self.assertEqual(found.count(False), 0, len(found))
        self.assertTrue(found)

    def test_it_lies_in_the_folder_of_the_start_records(self):
        self.assertEqual(mysettings.path(),
                         os.path.join(self.home, ".memfor", "settings.json"))
        self.assertEqual(os.path.dirname(startrecord.starts()), mysettings.home())

    def test_setup_begins_the_file_and_it_is_private(self):
        mysettings.change(lambda d: mysettings.enter_repository(
            d, "work", "/srv/\u00fcber", "ana"), create=True)
        self.assertEqual(mysettings.load(), {"format": 1, "repositories": {
            "work": {"folder": "/srv/\u00fcber", "me": "ana", "teams": {}}}})
        self.assertIn("/srv/\u00fcber".encode(), self.read(mysettings.path()))
        for path, bits in ((mysettings.path(), 0o600), (mysettings.home(), 0o700)):
            mode = stat.S_IMODE(os.stat(path).st_mode)
            self.assertEqual(mode, bits if HAS_MODE_BITS else mode, path)

    def test_twenty_writers_at_once_all_land(self):
        self.ready(updates={"channel": "x"})
        writers = [subprocess.Popen([sys.executable, "-c", WRITER, SCRIPTS, str(n)],
                                    stdin=subprocess.PIPE, env=dict(os.environ))
                   for n in range(20)]
        torn, done = [], threading.Event()

        def reader():
            while not done.is_set():
                try:
                    torn.extend([] if mysettings.load() else ["gone"])
                except mysettings.Unusable as exc:
                    torn.append(str(exc))
        thread = threading.Thread(target=reader)
        thread.start()
        try:
            for writer in writers:  # all are ready before the first one begins
                writer.stdin.write(b"go\n")
                writer.stdin.flush()
            codes = [writer.wait(60) for writer in writers]
        finally:
            done.set()
            thread.join()
            for writer in writers:
                writer.stdin.close()
        self.assertEqual(codes, [0] * 20)
        self.assertEqual(torn, [], "a reader sees the old file or the new one")
        data = mysettings.load()
        self.assertEqual(set(data["repositories"]["work"]["teams"].values()),
                         {"ops"} | {"team-%d" % n for n in range(20)})
        self.assertEqual(data["updates"], {"channel": "x"})

    def test_a_key_that_nobody_knows_survives_on_every_level(self):
        self.ready(tomorrow=[1], harnesses={"claude": {"program": "/old", "ask": "off"}})
        data = json.loads(self.read(mysettings.path()))
        data["repositories"]["work"]["kind"] = "x"
        data["default"] = {"wall": "off"}
        self.settings(**data)

        def edit(d):
            mysettings.enter_repository(d, "work", "/new", "bo")
            mysettings.enter_harness(d, "claude", "/new/claude", "2.1")
            mysettings.choose_default(d, "id-work-ops", "claude")
        now = mysettings.change(edit)
        self.assertEqual(now, mysettings.load())
        self.assertEqual(now["tomorrow"], [1])
        self.assertEqual(now["harnesses"]["claude"],
                         {"program": "/new/claude", "ask": "off", "checked": "2.1"})
        self.assertEqual(now["repositories"]["work"], {
            "folder": "/new", "me": "bo", "teams": {"id-work-ops": "ops"}, "kind": "x"})
        self.assertEqual(now["default"], {"wall": "off", "team_id": "id-work-ops",
                                          "harness": "claude"})

    def test_the_mark_of_a_trial_goes_with_the_next_one_that_fails(self):
        data = {"harnesses": {"codex": "broken by hand"}}
        mysettings.enter_harness(data, "claude", "/c", "2.1")
        self.assertEqual(mysettings.unchecked(data), ["codex"])
        mysettings.enter_harness(data, "codex", "/x", "0.1")
        self.assertEqual(mysettings.unchecked(data), [])
        mysettings.enter_harness(data, "claude", "/c")
        self.assertEqual(mysettings.unchecked(data), ["claude"])
        self.assertEqual(data["harnesses"], {
            "claude": {"program": "/c"}, "codex": {"program": "/x", "checked": "0.1"}})
        self.assertEqual(mysettings.unchecked({}), [])

    def test_what_cannot_be_used_is_refused_and_stays_as_it_is(self):
        for text, situation in (
                ('{"format": 2, "repositories": {}}', "newer settings"),
                ("{ rubbish", "settings unreadable"), ("", "settings unreadable"),
                ("[]", "settings unreadable"), ('{"repositories": {}}', "settings unreadable"),
                ('{"format": true}', "settings unreadable"),
                ('{"format": 0}', "settings unreadable"),
                ('{"format": 1, "repositories": []}', "settings unreadable"),
                ('{"format": 1, "default": "x"}', "settings unreadable"),
                ('{"format": 1, "flat": {}}', "settings unreadable"),
                ('{"format": 1, "switches": 1}', "settings unreadable"),
                ("[" * 100000, "settings unreadable")):
            self.write(mysettings.path(), text)
            for ask in (mysettings.load, lambda: mysettings.change(self.fail),
                        lambda: mysettings.change(self.fail, create=True)):
                with self.subTest(text=text), self.assertRaises(mysettings.Unusable) as got:
                    ask()
                self.assertEqual(got.exception.situation, situation)
                self.assertEqual(got.exception.parts["path"], mysettings.path())
            self.assertEqual(self.read(mysettings.path()), text.encode())

    def test_an_editor_on_windows_puts_a_mark_in_front(self):
        self.write(mysettings.path(), '\ufeff{"format": 1}')
        self.assertEqual(mysettings.written(), {"format": 1})

    def test_as_long_as_no_memory_is_entered_there_are_none(self):
        """A setup that has stopped, or `setup harness` typed first. What worked before goes
        on, and the next write loses nothing of what stands there."""
        self.write(mysettings.path(), '{"format": 1, "kind": "x"}')
        mysettings.change(lambda data: mysettings.enter_harness(data, "claude", "/c"))
        self.assertEqual((mysettings.load(), mysettings.is_there()), (None, False))
        mysettings.change(lambda data: mysettings.choose_default(data, harness="claude"),
                          create=True)
        whole = {"format": 1, "kind": "x", "harnesses": {"claude": {"program": "/c"}},
                 "default": {"harness": "claude"}}
        self.assertEqual((mysettings.written(), mysettings.load()), (whole, None))
        for more in ({"flat": "/kb"}, {"repositories": {"work": {}}}):
            self.write(mysettings.path(), json.dumps(dict(whole, **more)))
            self.assertEqual(mysettings.load(), dict(whole, **more))
            self.assertTrue(mysettings.is_there())

    def test_an_edit_that_fails_or_changes_nothing_writes_nothing(self):
        self.ready()
        before = self.everything()

        def broken(data):
            data["default"] = {"team_id": "x"}
            raise ZeroDivisionError

        def wrong(data):
            data["default"] = "x"
        for edit, error in ((broken, ZeroDivisionError), (wrong, ValueError)):
            with self.assertRaises(error):
                mysettings.change(edit)
        with mock.patch.object(mysettings.wholefile, "write_whole", self.fail):
            mysettings.change(lambda data: None)
        after = self.everything()
        after.pop(os.path.join(mysettings.home(), "settings.lock"))
        self.assertEqual(after, before)

    def test_who_gets_no_lock_writes_nothing(self):
        self.ready()
        before = self.read(mysettings.path())
        with mysettings._locked(), mock.patch.object(mysettings, "LOCK_WAIT_SECONDS", 0.1):
            with self.assertRaises(filelock.NoLock) as got:
                mysettings.change(self.fail)
            self.assertEqual(got.exception.situation, "held")
        with mock.patch.object(mysettings, "_locks", None):
            with self.assertRaises(filelock.NoLock) as got:
                mysettings.change(self.fail)
            self.assertEqual(got.exception.situation, "no locks")
        self.assertEqual(self.read(mysettings.path()), before)
        mysettings.change(lambda d: d.update(flat="/notes"))  # the lock is free again
        self.assertEqual(mysettings.load()["flat"], "/notes")

    def test_a_folder_name_that_is_no_utf8(self):
        self.ready()
        name = "/srv/\udcff"
        mysettings.change(lambda d: d.update(flat=name))
        self.assertEqual(mysettings.load()["flat"], name)


class EditTest(HomeTestCase):

    def test_the_name_of_a_repository(self):
        for folder, address, want in (
                ("/home/ana/work", None, "work"), ("/home/ana/work/", None, "work"),
                ("C:\\Users\\ana\\work", None, "work"),
                ("/x", "git@example.invalid:ana/notes.git", "notes"),
                ("/x", "example.invalid:notes.git", "notes"),
                ("/x", "https://example.invalid/ana/notes/", "notes"),
                ("/x", "D:\\copies\\notes", "notes")):
            self.assertEqual(mysettings.proposed_name(folder, address), want)

    def test_a_name_that_a_line_cannot_hold(self):
        for name in ("", "-x", "a/b", "a\\b", ".", "..", " x", "a\nb"):
            with self.subTest(name=name), self.assertRaises(ValueError):
                mysettings.enter_repository({}, name, "/x", "ana")

    def test_no_password_in_the_settings(self):
        data = {}
        mysettings.enter_repository(data, "work", "/x", "ana",
                                    "https://ana:secret@example.invalid/n.git")
        self.assertEqual(data["repositories"]["work"]["address"],
                         "https://example.invalid/n.git")

    def test_a_known_repository_in_a_new_folder_keeps_its_teams(self):
        data = {"repositories": {"work": self.enter("work", teams=["ops"])}}
        mysettings.enter_repository(data, "work", "/new", "ana")
        self.assertEqual(data["repositories"]["work"], {
            "folder": "/new", "me": "ana", "teams": {"id-work-ops": "ops"}})

    def test_the_folder_as_the_system_spells_it(self):
        shop = self.folder("Shop")
        typed = os.path.join(self.tmp, "sHOP")
        before = os.getcwd()
        self.assertEqual(mysettings.real_folder(os.path.join(shop, "..", "Shop")), shop)
        if os.path.exists(typed):  # a Mac, Windows
            self.assertEqual(mysettings.real_folder(typed), shop)
        else:
            with self.assertRaises(OSError):
                mysettings.real_folder(typed)
        self.assertEqual(os.getcwd(), before)
        gone = self.folder("gone")
        self.addCleanup(os.chdir, before)
        os.chdir(gone)
        if os.name != "nt":     # Windows removes no folder in which a program stands
            os.rmdir(gone)
        self.assertEqual(mysettings.real_folder(shop), shop)
        self.assertEqual(mysettings.linkedpath.here(), None if os.name != "nt" else gone,
                         "it stands where it stood")

    def test_a_team_that_took_the_name_of_another_one(self):
        root = self.repository("work", teams=["ops"])
        data = {"repositories": {"work": self.enter("work", teams=["ops", "ui"])}}
        # `ops` was renamed by hand, then somebody made a new team called `ops`.
        os.rename(os.path.join(root, "teams", "ops"), os.path.join(root, "teams", "platform"))
        self.team(root, "ops", "id-new")
        mysettings.enter_team(data, "work", "id-new", "ops")
        teams = data["repositories"]["work"]["teams"]
        self.assertEqual(teams, {"id-work-ops": "platform", "id-work-ui": "ui",
                                 "id-new": "ops"})
        mysettings.enter_team(data, "work", "id-newer", "ui")  # its folder is gone
        self.assertEqual(teams, {"id-work-ops": "platform", "id-newer": "ui",
                                 "id-new": "ops"})
        with self.assertRaises(mysettings.Unusable):
            mysettings.enter_team(data, "home", "id", "x")

    def test_a_default_that_does_not_exist_is_refused(self):
        data = {"repositories": {"work": self.enter("work", teams=["ops"])}}
        with self.assertRaises(ValueError):
            mysettings.choose_default(data, team_id="nobody")
        with self.assertRaises(mysettings.Unusable):
            mysettings.choose_default(data, harness="codex")
        self.assertNotIn("default", data)

    def test_the_repository_that_a_new_team_goes_into(self):
        one = {"repositories": {"work": {}}}
        two = {"repositories": {"work": {}, "home": {}}}
        self.assertEqual(mysettings.the_repository(one), "work")
        self.assertEqual(mysettings.the_repository(two, "home"), "home")
        for data, name, situation in ((two, None, "which repository"),
                                      (two, "wrk", "no repository"),
                                      ({}, None, "which repository")):
            with self.assertRaises(mysettings.Unusable) as got:
                mysettings.the_repository(data, name)
            self.assertEqual(got.exception.situation, situation)


class NamesTest(HomeTestCase):
    """What a person types for a team, and what a line for them says."""

    def test_the_names_of_a_team(self):
        data = {"repositories": {"work": {"teams": {"1": "ops", "2": "ui"}},
                                 "home": {"teams": {"3": "ui"}}, "bad": 7}}
        for word, ids in (("ops", {"1"}), ("work/ops", {"1"}), ("home/ops", set()),
                          ("ui", {"2", "3"}), ("work/ui", {"2"}), ("/ui", set()),
                          ("x/work/ui", set()), ("work/", set()), ("", set())):
            self.assertEqual(mysettings.ids_called(data, word), ids, word)
        self.assertEqual({t.id: mysettings.short_name(data, t) for t in mysettings.teams(data)},
                         {"1": "ops", "2": "work/ui", "3": "home/ui"})

    def test_a_row_that_somebody_broke_is_named(self):
        rows = {"a": 7, "b": {"teams": []}, "c": {}, "d": {"folder": "/d", "teams": {}},
                "e": {"folder": 7}}
        self.assertEqual(mysettings.broken_rows({"repositories": rows}), ["a", "b"])
        self.assertEqual(mysettings.roots({"repositories": rows}), ["/d"])

    def test_the_sentence_knows_whether_there_are_others(self):
        for name, one, several in (
                ("repository gone", "memory gone", "repository gone"),
                ("file unreadable", "file unreadable", "file unreadable, several"),
                ("team gone", "team gone", "team gone")):
            exc = mysettings.Unusable(name)
            self.assertEqual([mysettings.situation(exc, data) for data in (
                None, {"repositories": {"a": {}}}, {"repositories": {"a": {}, "b": {}}})],
                [one, one, several])


class RepositoryTest(HomeTestCase):

    def setUp(self):
        super().setUp()
        self.work = self.repository("work", "a.miller", ["ops", "ui"], ["black"])
        self.repository("home", "ana", ["personal"])
        self.data = {"format": 1, "repositories": {
            "work": self.enter("work", "a.miller", ["ops", "ui"]),
            "home": self.enter("home", "ana", ["personal"])}}

    def memory(self, name, id_):
        return mysettings.Repository(self.data, name).memory(id_)

    def refusal(self, name, id_):
        with self.assertRaises(mysettings.Unusable) as got:
            self.memory(name, id_)
        return got.exception

    def place(self, *names):
        return os.path.join(self.work, "teams", *names)

    def test_a_team_is_found_by_its_id_whatever_it_is_called(self):
        self.assertEqual(self.memory("work", "id-work-ops"), self.place("ops"))
        os.rename(self.place("ops"), self.place("platform"))
        self.team(self.work, "ops", "id-of-somebody")
        self.assertEqual(self.memory("work", "id-work-ops"), self.place("platform"))

    def test_a_broken_repository_stops_only_itself(self):
        personal = os.path.join(self.tmp, "home", "teams", "personal")
        registry = self.place("registry.json")
        good = self.read(registry).decode()
        for text in ("{ rubbish", "[]", '{"teams": {}}', "\udce4"):
            with open(registry, "wb") as f:
                f.write(text.encode("latin-1", "surrogateescape"))
            with self.subTest(registry=text):
                got = self.refusal("work", "id-work-ops")
                self.assertEqual(got.situation, "file unreadable")
                self.assertEqual(got.parts["path"], registry)
                self.assertEqual(self.memory("home", "id-home-personal"), personal)
        self.write(registry, good)
        os.rename(self.work, self.work + "-away")
        got = self.refusal("work", "id-work-ops")
        self.assertEqual((got.situation, got.parts["path"]), ("repository gone", self.work))
        for row in ("rubbish", {}, {"folder": 3, "teams": []}):
            self.data["repositories"]["work"] = row
            self.assertEqual(self.refusal("work", "x").situation, "repository gone")
            self.assertEqual(self.memory("home", "id-home-personal"), personal)
            self.assertEqual([t.name for t in mysettings.teams(self.data)], ["personal"])

    def test_one_id_in_two_folders_names_the_copy(self):
        self.team(self.work, "old-ops", "id-work-ops")
        got = self.refusal("work", "id-work-ops")
        self.assertEqual(got.situation, "one id twice")
        self.assertEqual(got.parts["copy"], "old-ops")
        self.assertEqual(got.parts["folders"], [self.place("old-ops"), self.place("ops")])
        self.assertEqual(self.memory("work", "id-work-ui"), self.place("ui"),
                         "the other teams go on")

    def test_a_team_whose_folder_is_gone(self):
        os.remove(self.place("ops", ".team-id"))
        got = self.refusal("work", "id-work-ops")
        self.assertEqual((got.situation, got.parts["team"]), ("team gone", "ops"))

    def test_the_team_in_a_folder(self):
        def at(*names):
            found = mysettings.team_at(self.data, os.path.join(self.tmp, *names))
            return found and "%s/%s" % (found.repository, found.name)
        self.assertEqual(at("work", "teams", "ops"), "work/ops")
        self.assertEqual(at("home", "..", "work", "teams", "ops"), "work/ops")
        for other in (("work", "teams", "black"), ("work", "teams"), ("work",),
                      ("work", "teams", "nix"), ("work", "teams", "ops", "learnings")):
            self.assertIsNone(at(*other), other)
        os.remove(self.place("ops", ".team-id"))
        os.mkdir(self.place("ops", ".team-id"))
        with self.assertRaises(mysettings.Unusable):
            at("work", "teams", "ops")

    def test_the_other_memories(self):
        def others(id_):
            return [os.path.relpath(f, self.tmp).replace(os.sep, "/")
                    for f in mysettings.others(self.data, id_)]
        self.assertEqual(others("id-home-personal"), ["work/teams/ops", "work/teams/ui"],
                         "a team of others in another repository is no memory of mine")
        self.assertEqual(others("id-work-ops"),
                         ["home/teams/personal", "work/teams/black", "work/teams/ui"])
        self.team(self.work, "new")  # without an id
        self.data["flat"] = self.folder("notes")
        self.data["repositories"]["home"]["moved_from"] = [self.folder("backup")]
        self.assertIn("work/teams/new", others("id-work-ops"))
        self.assertIn("notes", others("id-work-ops"))
        self.assertNotIn("backup", others("id-work-ops"))
        os.rename(self.work, self.work + "-away")  # its drive can come back
        self.assertEqual(others("id-home-personal"), ["work", "notes"])

    def test_a_person_alone_has_no_other_memory(self):
        del self.data["repositories"]["work"]
        self.assertEqual(mysettings.others(self.data, "id-home-personal"), [])

    def test_a_memory_that_was_moved(self):
        old = self.folder("notes")
        self.assertIsNone(mysettings.moved_to(self.data, old))
        self.data["repositories"]["home"]["moved_from"] = ["/nowhere", old]
        self.assertEqual(mysettings.moved_to(self.data, os.path.join(old, ".", "")), "home")
        self.assertIsNone(mysettings.moved_to(self.data, self.work))

    def test_is_this_memory_shared(self):
        home = os.path.join(self.tmp, "home")
        self.assertFalse(mysettings.is_shared(home, has_server=False))
        self.assertTrue(mysettings.is_shared(home, has_server=True))
        self.assertTrue(mysettings.is_shared(self.work, has_server=False), "ana and bo")
        self.assertFalse(mysettings.is_shared(self.folder("notes"), has_server=False))
        self.registry(home, [("personal", "ana"), ("garden", "ana")])
        self.assertFalse(mysettings.is_shared(home, False), "one person, two teams")
        self.write(os.path.join(home, "teams", "registry.json"), "{ rubbish")
        self.assertTrue(mysettings.is_shared(home, False), "the careful answer")


if __name__ == "__main__":
    unittest.main()
