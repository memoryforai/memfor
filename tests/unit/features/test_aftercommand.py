"""Owning unit file for `agentware_lib.features.aftercommand` (R-MOD-06).

Here the end of a command is called by itself, with what it has written. Every command
as a person types it stands in `tests/integration/test_writers_save.py`.
"""

import contextlib
import io
import os
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from tests.integration._two_clones_support import LedTestCase, SCRIPTS
from tests.unit.ops._send_support import OPS_LIST, SendTestCase, lines

import agentware_lib.cli as cli  # noqa: E402
import agentware_lib.core.config.sessionplace as sessionplace  # noqa: E402
import agentware_lib.core.filelock as filelock  # noqa: E402
import agentware_lib.core.placecheck as placecheck  # noqa: E402
import agentware_lib.core.saystart as saystart  # noqa: E402
import agentware_lib.core.startrecord as startrecord  # noqa: E402
import agentware_lib.core.wholefile as wholefile  # noqa: E402
import agentware_lib.features.aftercommand as aftercommand  # noqa: E402
import agentware_lib.features.curationcmd as curationcmd  # noqa: E402
import agentware_lib.features.migratecmd as migratecmd  # noqa: E402
import agentware_lib.ops.kbsync as kbsync  # noqa: E402
import agentware_lib.ops.saver as saver  # noqa: E402
import agentware_lib.ops.typedword as typedword  # noqa: E402
from tests.unit.ops._gitenv_support import gitenv  # noqa: E402

ONE, UI = "teams/ops/learnings/one.md", "teams/ui/learnings/one.md"
LEARN = curationcmd.cmd_learn


class AfterTest(SendTestCase):

    def setUp(self):
        super().setUp()
        self.first_save()
        os.environ["AGENTWARE_KNOWLEDGE_DIR"] = self.path("teams/ops")
        self.addCleanup(wholefile.begin)
        self.addCleanup(saver.FAULTS.clear)
        wholefile.begin()

    def writes(self, name, text="n\n"):
        os.makedirs(os.path.dirname(self.path(name)), exist_ok=True)
        wholefile.write_whole(self.path(name), text)

    def after(self, code=0, func=LEARN, begun=None):
        errors = io.StringIO()
        with contextlib.redirect_stderr(errors):
            code = aftercommand.after(func, code, begun)
        return code, errors.getvalue()

    def test_one_save_and_one_send(self):
        self.writes(ONE)
        self.writes("teams/ops/.schema")
        with mock.patch.object(saver, "save", wraps=saver.save) as save, mock.patch.object(
                aftercommand.savesend, "send", wraps=aftercommand.savesend.send) as send:
            self.assertEqual(self.after(), (
                0, "memfor: saved and sent: %s and 1 more.\n" % ONE))
        self.assertEqual((save.call_count, send.call_count), (1, 1))
        self.assertEqual(self.there(ONE), b"n\n")
        self.assertEqual(self.log()[0], "chore(kb): learnings: one")

    def test_a_file_in_a_team_that_is_closed_to_this_session(self):
        """It is told, it stays, and only the own note is saved."""
        self.writes(ONE)
        self.writes(UI)

        def may_write(folder):
            if folder.endswith("ui"):
                raise startrecord.Refused("other memory", path=folder)
        with mock.patch.object(aftercommand.sessionplace, "may_write", may_write):
            code, said = self.after()
        self.assertEqual(code, 1)
        self.assertIn("left out: %s: this session may not write" % UI, said)
        self.assertEqual((self.there(ONE), self.there(UI)), (b"n\n", None))
        self.assertTrue(os.path.isfile(self.path(UI)))

    def test_nothing_was_written_for_git(self):
        """Open text of the person is no reason for a save."""
        self.put(OPS_LIST, "open\n")
        head = self.git("rev-parse", "HEAD")
        for name in ("teams/ops/index.json", "teams/ops/logs/x.md", "teams/ops/work/a.md.tmp"):
            self.writes(name)
        wholefile.write_whole(os.path.join(self.home, "settings.json"), "{}")
        self.assertEqual(self.after(), (0, ""))
        self.assertEqual(self.git("rev-parse", "HEAD"), head)

    def test_a_command_that_writes_no_memory(self):
        self.writes(ONE)
        self.assertEqual(self.after(func=print), (0, ""))
        self.assertIsNone(self.text(ONE))

    def test_the_two_switches(self):
        self.writes(ONE)
        os.environ["AGENTWARE_KB_AUTOCOMMIT"] = "0"
        self.assertEqual(self.after(), (0, ""))
        self.assertIsNone(self.text(ONE))
        del os.environ["AGENTWARE_KB_AUTOCOMMIT"]
        os.environ["AGENTWARE_KB_PUSH"] = "0"
        self.assertEqual(self.after(), (0, "memfor: saved: %s.\n" % ONE))
        self.assertEqual(self.text(ONE), b"n\n")
        self.assertIsNone(self.there(ONE))

    def test_two_teams_and_a_note_for_all(self):
        for name in (ONE, UI, "shared/learnings/all.md"):
            self.writes(name)
        code, said = self.after()
        self.assertEqual(code, 0)
        for name in (ONE, UI):
            self.assertIn("memfor: saved and sent: %s.\n" % name, said)
            self.assertEqual(self.there(name), b"n\n")
        # What the person has typed for stands last, where it is read.
        self.assertLess(said.index(UI), said.index(ONE))
        self.assertIn("memfor: written: shared/learnings/all.md. It is for all teams", said)
        self.assertIsNone(self.text("shared/learnings/all.md"))

    def test_a_note_beside_the_teams_is_named(self):
        """The setting still leads to the top of a memory that has teams by now. It was not
        saved, and nobody was told.
        """
        for name in ("learnings/a.md", "MAIN.md"):
            wholefile.begin()
            self.writes(name)
            code, said = self.after()
            self.assertIn("left out: %s: it lies beside the teams of this memory" % name, said)
            self.assertEqual(code, 0)
        for name in ("index.json", "logs/a.log", "README.md"):
            wholefile.begin()
            self.writes(name)
            self.assertNotIn("beside the teams", self.after()[1])

    def test_the_note_of_the_person_is_named_first(self):
        plan, lists = "teams/ops/work/p/plan.md", "teams/ops/.schema"
        self.assertEqual(aftercommand._note_first([lists, plan, ONE]), [ONE, plan, lists])

    def test_the_settings_name_another_memory_by_now(self):
        """Somebody changes the default while the command runs: the note is saved where
        it was written, and the person reads it.
        """
        begun = aftercommand.before(LEARN)
        self.assertEqual(begun, self.path("teams/ops"))
        other = os.path.join(self.home, "other")
        os.makedirs(other)
        for number, now in enumerate((other, os.path.join(other, "not there"))):
            wholefile.begin()
            self.writes(ONE, "%d\n" % number)
            os.environ["AGENTWARE_KNOWLEDGE_DIR"] = now
            self.assertEqual(self.after(begun=begun),
                             (0, "memfor: saved and sent: %s.\n" % ONE))
            self.assertEqual(self.there(ONE), b"%d\n" % number)
        # `init` writes into the memory that it has just put into the settings.
        os.environ["AGENTWARE_KNOWLEDGE_DIR"] = self.path("teams/ops")
        wholefile.begin()
        self.writes(ONE, "2\n")
        self.assertEqual(self.after(begun=other), (0, "memfor: saved and sent: %s.\n" % ONE))

    def test_what_is_not_saved_is_not_followed_by_a_send(self):
        self.git("switch", "-q", "-c", "topic")
        self.writes(ONE)
        with mock.patch.object(aftercommand.savesend, "send") as send:
            _code, said = self.after()
        send.assert_not_called()
        self.assertIn("branch topic is open", said)
        self.assertIsNone(self.text(ONE))

    def test_the_exit_codes(self):
        self.writes(ONE)
        self.assertEqual(self.after(125)[0], 125)  # refused stays refused
        self.he({OPS_LIST: lines("his")})
        self.writes(OPS_LIST, lines("mine").decode())
        self.assertEqual(self.after()[0], aftercommand.ASIDE)
        self.he({OPS_LIST: lines("his again")})
        self.writes(OPS_LIST, lines("mine again").decode())
        self.assertEqual(self.after(3)[0], 3)

    def test_a_fault_anywhere_leaves_the_exit_code(self):
        for number, (module, name, word) in enumerate((
                (saver, "save", "written"), (aftercommand.savesend, "send", "saved"),
                (aftercommand.saveanswer, "lines", "saved and sent"),
                (aftercommand, "_by_team", None))):
            wholefile.begin()
            self.writes(ONE, "%d\n" % number)
            with mock.patch.object(module, name, side_effect=ZeroDivisionError("x")):
                code, said = self.after(number)
            self.assertEqual(code, number)
            self.assertIn("memfor: %s. memfor itself has failed: ZeroDivisionError."
                          % ("the note is written" if word is None else
                             "%s: %s" % (word, ONE)), said)
        with open(self.path("teams/ops/logs/memfor-errors.log"), encoding="utf-8") as f:
            self.assertEqual(f.read().count("Traceback"), 4)

    # --- a refusal that comes after the note is written
    def test_the_team_with_a_new_name_is_not_closed(self):
        def is_left(situation="id gone", team="ops"):
            refused = startrecord.Refused(situation, path=self.path("teams/" + team))
            return aftercommand._has_left(refused, self.repo, "ops")
        self.assertFalse(is_left())                       # it is still there
        os.unlink(self.path("teams/ops/.team-id"))
        self.assertTrue(is_left())
        self.assertFalse(is_left(team="ui"))
        self.assertFalse(is_left("ended"))

    def test_the_settings_name_no_memory_any_more(self):
        """The note is saved where the command has begun."""
        self.writes(ONE)
        with mock.patch.object(aftercommand.config, "resolve_knowledge_dir",
                               side_effect=startrecord.Refused("lost start")):
            code, said = self.after(begun=self.path("teams/ops"))
        self.assertEqual((code, said), (0, "memfor: saved and sent: %s.\n" % ONE))

    def refused(self, exc, func=LEARN):
        errors = io.StringIO()
        with contextlib.redirect_stderr(errors):
            code = aftercommand.refused(exc, func, self.path("teams/ops"))
        return code, errors.getvalue()

    def test_how_a_refused_command_ends(self):
        """By what is true of its notes, whatever has refused it."""
        half = "      The rest of this command was not done.\n"
        wrong = placecheck.Wrong(self.path("teams/ops"), "ops", self.repo, None, None, False)
        chat = startrecord.Refused("lost start")
        chat.doing = saystart.SAVE  # as Command.told() has it
        for exc in (chat, placecheck.Gone(wrong),
                    filelock.NoLock("held", "/kb", seconds=10)):
            with self.subTest(exc=type(exc).__name__):
                wholefile.begin()
                code, said = self.refused(exc)
                self.assertEqual(code, 125)
                self.assertIn("Nothing was saved.", said)
                self.writes(ONE, type(exc).__name__)
                code, said = self.refused(exc)
                self.assertEqual(code, 1)
                self.assertTrue(said.startswith("memfor: saved and sent: %s.\n" % ONE), said)
                self.assertTrue(said.endswith(half), said)
                self.assertNotIn("once more", said)
                self.assertNotIn("again.", said)

    def test_a_refused_command_that_saves_nothing_by_itself(self):
        self.writes(ONE)
        with mock.patch.dict(os.environ, AGENTWARE_KB_AUTOCOMMIT="0"):
            code, said = self.refused(startrecord.Refused("lost start"))
        self.assertEqual(code, 1)
        self.assertIn("written: %s. Not in git yet: " % ONE, said)

    def test_git_fails_while_a_refusal_is_said(self):
        """Then nobody can ask git, and still it is not "Nothing was saved"."""
        self.writes(ONE)
        with mock.patch.object(aftercommand.gitenv, "Clone", side_effect=OSError("gone")):
            code, said = self.refused(startrecord.Refused("lost start"))
        self.assertEqual(code, 1)
        self.assertNotIn("Nothing was saved", said)
        self.assertNotIn("Traceback", said)
        self.assertIn("The rest of this command was not done.", said)

    def test_the_save_is_refused_for_the_same_reason(self):
        """Both have the same last word, and it stands there once."""
        self.writes(ONE)
        exc = startrecord.Refused("lost start")
        with mock.patch.object(saver, "save", side_effect=exc):
            code, said = self.refused(exc)
        self.assertEqual((code, said.count("The rest of this command was not done.")), (1, 1),
                         said)

    def test_a_refusal_is_said_once(self):
        """The end of the line does not say it again."""
        command = sessionplace.Command()
        with command:
            command.refused = refused = startrecord.Refused("lost start")
            self.refused(refused)
        self.assertIsNone(command.refused)


class NotByItselfTest(unittest.TestCase):

    def test_each_one_has_a_reason_and_writes_a_memory(self):
        writers = migratecmd._kb_writer_funcs()
        silent = migratecmd._resolve_targets(aftercommand.NOT_BY_ITSELF)
        self.assertEqual(len(silent), len(aftercommand.NOT_BY_ITSELF))
        self.assertLessEqual(set(silent), set(writers))
        for reason in aftercommand.NOT_BY_ITSELF.values():
            self.assertGreater(len(reason.split()), 5)

    def test_who_saves(self):
        with mock.patch.object(aftercommand.config, "resolve_kb_autocommit", lambda: "1"):
            self.assertTrue(aftercommand._saves(LEARN))
            for func in (kbsync.cmd_kb_git_push, kbsync.cmd_kb_git_branch, print):
                self.assertFalse(aftercommand._saves(func), func)

    def test_every_word_of_kb_git_that_writes_is_named(self):
        words = {func for func in migratecmd._kb_writer_funcs()
                 if func.__name__.startswith("cmd_kb_git_")}
        self.assertLessEqual(words, set(migratecmd._resolve_targets(
            aftercommand.NOT_BY_ITSELF)))


class BeforeTest(LedTestCase):
    """A command that writes finds no half of a note."""

    def test_only_a_command_that_saves(self):
        with mock.patch.dict(os.environ, AGENTWARE_KNOWLEDGE_DIR=self.room), \
                mock.patch.object(typedword, "finish_move") as finish:
            aftercommand.before(print)
            finish.assert_not_called()
            aftercommand.before(LEARN)
            finish.assert_called_once()

    def test_a_cut_move_is_put_right_before_the_command_reads(self):
        """The kill has left half of a colleague's note here, and `relate` reads it."""
        ana, note = self.ana, "teams/ops/learnings/first.md"
        self.assertEqual(ana.learn("pot", "about the pot")[0], 0)
        before = ana.git("rev-parse", "HEAD")
        self.ben.git("pull", "-q")
        self.ben.write(note, self.there(note) + b"his line\n")
        self.ben.git("commit", "-q", "-a", "-m", "his")
        self.ben.git("push", "-q")
        ana.git("fetch", "-q")
        to = ana.git("rev-parse", "origin/main")
        ana.write(note, ana.read(note)[:40])
        with open(gitenv.Clone(ana.clone).moving, "w", encoding="utf-8") as f:
            f.write('{"from": "%s", "to": "%s", "here": []}' % (before, to))
        code, _out, err = ana.command("relate", "learn-first", "--relates-to", "learn-pot")
        self.assertEqual(code, 0, err)
        self.assertIn(b"his line", self.there(note))
        self.assertIn(b"learn-pot", self.there(note))
        self.assertEqual(ana.read(note), self.there(note))


class ProgramTest(unittest.TestCase):

    def test_a_second_command_in_one_process_begins_with_an_empty_list(self):
        with tempfile.TemporaryDirectory() as folder:
            self.addCleanup(wholefile.begin)
            wholefile.write_whole(os.path.join(folder, "of-the-first.md"), "x\n")
            with contextlib.redirect_stdout(io.StringIO()):
                cli.main(["skill", "list"])
        self.assertEqual(wholefile.written(), {})

    def test_help_and_a_wrong_word_load_no_memory(self):
        """The end of a command must not cost those who write nothing."""
        for words in (("--help",), ("nothing",)):
            done = subprocess.run([sys.executable, os.path.join(SCRIPTS, "agentware"),
                                   *words], stdin=subprocess.DEVNULL,
                                  stdout=subprocess.PIPE, stderr=subprocess.PIPE)
            self.assertNotIn(b"memfor: ", done.stderr)


if __name__ == "__main__":
    unittest.main()
