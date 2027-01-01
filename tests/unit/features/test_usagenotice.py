"""Owning unit file for `agentware_lib.features.usagenotice` (R-MOD-06).

The question about the usage numbers: which key means what, who is never asked, and that
nothing but a clear answer of a person is ever saved.
"""

import contextlib
import io
import json
import os
import subprocess
import sys
import types
import unittest
from unittest import mock

from tests.unit.ops._usage_support import (
    SCRIPTS, UsageHomeTestCase, config, usageconsent, usageswitch)

import agentware_lib.core.personterminal as personterminal  # noqa: E402
import agentware_lib.features.usagenotice as usagenotice  # noqa: E402

import agentware_lib.ops.metrics.usagemessage as usagemessage  # noqa: E402
import agentware_register as sender  # noqa: E402

#: A copy on purpose: these words need a yes before the main switch is on, each change too.
WORDS = (
    "memfor sends its makers once a day how it is used, so that they can make it better: "
    "how many chats, searches, notes, plans, tasks and loops, how loops and their reviews "
    "ended, what kind of errors came up, which models and which skills of memfor, how many "
    "tokens, how long things took, and roughly how large your team is (1, 2 to 5, 6 to 20, "
    "or more). "
    "With it go random numbers instead of your name, the version of memfor, the system and "
    "the kind of processor, which agent and which Python you have, when and how memfor was "
    "installed, which programs were missing then, and this answer. "
    "Never your chats, notes, code, what you typed, file names or your name. If a loop "
    "failed, the name of a common program such as npm can be in it. "
    "See exactly what is sent of a day: "
    "scripts/agentware register-install --day YYYY-MM-DD "
    "Stop at any time: scripts/agentware config --set-usage-metrics off "
    "Is that all right?")
YES_COMMAND = "scripts/agentware config --set-usage-metrics on"
NO_COMMAND = "scripts/agentware config --set-usage-metrics off"

#: What the person reads -> the fields of the daily message that it stands for.
DAILY = {
    "sends its makers once a day": "schema type day complete",
    "random numbers instead of your name": "id",
    "the version of memfor": "client.version",
    "the system": "client.platform",
    "which agent": "client.harness",
    "roughly how large your team is (1, 2 to 5, 6 to 20, or more)": "team",
    "how many chats": "memory.chats memory.chatsWithSearch memory.chatsWithOpenedNote "
                      "startText.chats.count startText.steps.count",
    "searches": "memory.searches memory.emptySearches",
    "notes": "memory.notesReused memory.notesSaved.* memory.stepNotes.*.*.tries "
             "memory.stepNotes.*.*.finished skills.loopLearnings skills.loopLearningsOpened",
    "plans": "plans.made plans.failedChecks plans.ended.*",
    "tasks": "plans.tasks plans.tasksAddedMidway models.*.done models.*.firstTry "
             "models.*.failedTries skills.tasksWith.done skills.tasksWith.firstTry "
             "skills.tasksWithout.done skills.tasksWithout.firstTry failedLoops.openTasks",
    "loops, ": "loops.started loops.emptySteps loops.selfRepairs",
    "how loops and their reviews ended":
        "loops.ended.* loops.reviewRounds loops.reviewsIncomplete loops.reviewFindings.*.* "
        "failedLoops.outcome failedLoops.part failedLoops.tries failedLoops.emptySteps "
        "failedLoopsLeftOut",
    "what kind of errors came up":
        "failures.total failures.refused failures.repeated failures.actions.*.* "
        "failures.after.* failures.stoppedBy.* failures.crashes.place failures.crashes.error "
        "failures.crashes.count failedLoops.tool failedLoops.kind failedLoops.exitCode",
    "which models": "failedLoops.model",
    "which skills of memfor": "skills.used.* skills.new.*",
    "how many tokens": "startText.chats.middle startText.steps.middle " + " ".join(
        "%s.tokens.%s" % (part, kind)
        for part in ("models.*", "aroundTasks", "unfinished", "skills.tasksWith",
                     "skills.tasksWithout") for kind in ("new", "cached", "written")),
    "how long things took": "loops.partMinutes.* aroundTasks.minutes " + " ".join(
        "%s.%s" % (part, kind)
        for part in ("plans.minutes", "loops.minutes", "loops.taskMinutes")
        for kind in ("count", "total", "longest")),
    "If a loop failed, the name of a common program": "failedLoops.program",
}
#: The same for the record of the installation.
INSTALLATION = {
    "random numbers instead of your name": "installId",
    "the version of memfor": "packageVersion",
    "the system and the kind of processor": "platform architecture",
    "which agent and which Python you have": "harnessInstalled pythonVersion",
    "when and how memfor was installed": "installedAt installMethod",
    "which programs were missing then": "result missingPrograms",
    "and this answer": "usageMetrics",
}


def fields_of(form, at=""):
    """The full name of every single value that a message of this `form` can hold."""
    if isinstance(form, usagemessage._Fields):
        form = {**form.needed, **form.more}
    if isinstance(form, usagemessage._Table):
        return fields_of(form.form, at + ".*")
    if isinstance(form, usagemessage._List):
        return fields_of(form.form, at)
    if isinstance(form, tuple):  # several forms of one value
        return {name for one in form for name in fields_of(one, at)
                if isinstance(one, dict) or not any(isinstance(other, dict) for other in form)}
    if isinstance(form, dict):
        return {name for key, one in form.items()
                for name in fields_of(one, "%s.%s" % (at, key) if at else key)}
    return {at}


class Screen(io.StringIO):
    """Input or output that says of itself whether it is a terminal."""

    def __init__(self, text="", terminal=True, error=None):
        super().__init__(text)
        self.terminal, self.error, self.reads = terminal, error, 0

    def isatty(self):
        return self.terminal

    def readline(self, *args):
        self.reads += 1
        if self.error is not None:
            raise self.error
        return super().readline(*args)


class NoticeTestCase(UsageHomeTestCase):

    def setUp(self):
        super().setUp()
        self.settings_file("%s=1\n" % usageswitch.GATE_KEY)
        # Whoever runs the tests can be a chat, or a build on GitHub.
        for name in (*personterminal.CHAT_MARKS, "CI"):
            os.environ.pop(name, None)  # the base class puts it back
        # The Screen below is no real terminal; TypedBeforeTest has real ones.
        patch = mock.patch.object(usagenotice, "_forget_typed")
        self.forget = patch.start()
        self.addCleanup(patch.stop)

    def settings_file(self, text):
        self.write(self.home_config, text)

    def ask(self, typed="", terminal=(True, True), error=None):
        """(what ask() says, what stood on the screen). `terminal`: is the input one, is the
        output, and are the errors shown on one."""
        self.stdin = Screen(typed, terminal[0], error)
        out = Screen("", terminal[1])
        with mock.patch.object(sys, "stdin", self.stdin), contextlib.redirect_stdout(out), \
                contextlib.redirect_stderr(Screen("", terminal[-1])):
            word = usagenotice.ask()
        return word, out.getvalue()

    def assertNotAnswered(self, typed="", **how):
        before = self.read(self.home_config)
        word, out = self.ask(typed, **how)
        self.assertEqual(word, "not-asked")
        self.assertEqual(usageswitch.choice(), "not-asked")
        self.assertEqual(self.read(self.home_config), before)
        self.assertFalse(os.path.exists(self.usage))
        self.assertIn(YES_COMMAND + "\n", out)
        self.assertIn(NO_COMMAND + "\n", out)
        return out


class QuestionTest(NoticeTestCase):

    def test_the_module_publishes_its_docstring_labels(self):
        for label in ("Owns:", "Does NOT own:", "Layer deps:"):
            self.assertIn(label, usagenotice.__doc__)

    def test_enter_and_y_are_a_yes(self):
        for typed in ("\n", "y\n", "Y\n", " yes \n", "YES\n"):
            with self.subTest(typed):
                self.settings_file("%s=1\n" % usageswitch.GATE_KEY)
                word, _ = self.ask(typed)
                self.assertEqual((word, usageswitch.choice()), ("yes", "yes"))
                self.assertTrue(usageswitch.sending())
                self.assertEqual(self.stdin.reads, 1)

    def test_n_is_a_no(self):
        for typed in ("n\n", "N\n", " no \n", "No\n"):
            with self.subTest(typed):
                self.settings_file("%s=1\n" % usageswitch.GATE_KEY)
                word, _ = self.ask(typed)
                self.assertEqual((word, usageswitch.choice()), ("no", "no"))
                self.assertFalse(usageswitch.counting())
                self.assertFalse(os.path.exists(self.usage))

    def test_the_words_stand_on_the_screen_before_the_question(self):
        _, out = self.ask("n\n")
        self.assertEqual(" ".join(out.split("[Y/n]")[0].split()), WORDS)

    def test_every_field_that_is_sent_has_a_word_in_the_text(self):
        """A new field of a message needs a place here, and the words a yes again."""
        for words_of, fields in ((DAILY, fields_of(usagemessage._MESSAGE)),
                                 (INSTALLATION, set(sender.FIELDS))):
            named = [name for names in words_of.values() for name in names.split()]
            # `*` is a word of a table, for example the name of a model.
            self.assertEqual(sorted(named), sorted(fields))
            for words in words_of:
                self.assertIn(words, WORDS)

    def test_it_says_that_it_is_sent_and_by_whom_it_is_read(self):
        self.assertTrue(WORDS.startswith("memfor sends its makers once a day"))
        self.assertIn("Nothing is counted or sent before", usagenotice.LATER)

    def test_no_line_is_wider_than_a_small_window(self):
        for terminal in ((True, True), (False, False)):
            self.settings_file("%s=1\n" % usageswitch.GATE_KEY)
            for line in self.ask("n\n", terminal)[1].splitlines():
                self.assertLessEqual(len(line), 90, line)
                self.assertTrue(line.isascii(), line)

    def test_something_else_is_asked_once_more(self):
        for typed, answer in (("what?\ny\n", "yes"), ("nein\nn\n", "no")):
            with self.subTest(typed):
                self.settings_file("%s=1\n" % usageswitch.GATE_KEY)
                word, out = self.ask(typed)
                self.assertEqual(word, answer)
                self.assertEqual(out.count("[Y/n]"), 2)

    def test_something_else_twice_is_no_answer(self):
        out = self.assertNotAnswered("nein\nnot sure\ny\n")
        self.assertEqual(out.count("[Y/n]"), 2)
        self.assertEqual(self.stdin.reads, 2)

    def test_the_end_of_the_input_is_no_answer(self):
        self.assertNotAnswered("")
        self.assertNotAnswered("what?\n")

    def test_ctrl_c_is_no_answer_and_ends_nothing(self):
        self.assertNotAnswered(error=KeyboardInterrupt())

    def test_an_input_that_cannot_be_read_is_no_answer(self):
        for error in (OSError("gone"), UnicodeDecodeError("utf-8", b"\xff", 0, 1, "bad")):
            self.assertNotAnswered(error=error)


class NobodyThereTest(NoticeTestCase):

    def test_without_a_terminal_it_only_shows_the_words_and_the_commands(self):
        for terminal in ((False, False), (True, False), (False, True), (True, False, True),
                         (True, True, False)):
            with self.subTest(terminal):
                out = self.assertNotAnswered("y\n", terminal=terminal)
                self.assertTrue(" ".join(out.split()).startswith(WORDS))
                self.assertNotIn("[Y/n]", out)
                self.assertEqual(self.stdin.reads, 0)

    def test_a_chat_or_a_build_in_a_real_terminal_is_no_person(self):
        """An agent that opens a terminal for a command would press Enter for the person."""
        for name in ("CLAUDE_CODE_SESSION_ID", "CODEX_THREAD_ID", "CI"):
            with self.subTest(name), mock.patch.dict(os.environ, {name: "true"}):
                out = self.assertNotAnswered("\n")
                self.assertTrue(" ".join(out.split()).startswith(WORDS))
                self.assertNotIn("[Y/n]", out)
                self.assertEqual(self.stdin.reads, 0)
        self.assertEqual(self.ask("\n")[0], "yes", "and without it somebody is there")

    def test_the_empty_device_is_no_answer(self):
        # On Windows it says that it is a terminal, so the question comes and gets no answer.
        with open(os.devnull, encoding="utf-8") as nothing, \
                mock.patch.object(sys, "stdin", nothing), \
                contextlib.redirect_stderr(Screen()), contextlib.redirect_stdout(Screen()):
            self.assertEqual(usagenotice.ask(), "not-asked")
        self.assertEqual(usageswitch.choice(), "not-asked")

    def test_a_closed_or_missing_input_is_no_terminal(self):
        closed = io.StringIO()
        closed.close()
        for stdin in (closed, None):
            out = Screen()
            with mock.patch.object(sys, "stdin", stdin), contextlib.redirect_stdout(out), \
                    contextlib.redirect_stderr(Screen()):
                self.assertEqual(usagenotice.ask(), "not-asked")
            self.assertIn(YES_COMMAND, out.getvalue())


class NotAskedAtAllTest(NoticeTestCase):

    def assertSilent(self, word):
        before = os.path.exists(self.home_config) and self.read(self.home_config)
        self.assertEqual(self.ask("y\n"), (word, ""))
        self.assertEqual(self.stdin.reads, 0)
        self.assertEqual(os.path.exists(self.home_config) and self.read(self.home_config),
                         before)

    def test_while_the_main_switch_is_off(self):
        self.settings_file("")
        self.assertSilent("not-asked")
        os.remove(self.home_config)
        self.assertSilent("not-asked")

    def test_who_has_answered_is_not_asked_again(self):
        for word in ("yes", "no"):
            self.both_on()
            self.settings_file("%s=1\n%s=%s\n" % (
                usageswitch.GATE_KEY, usageswitch.CHOICE_KEY, word))
            self.assertSilent(word)

    def test_a_yes_in_the_file_that_nobody_gave_is_asked_for(self):
        """One from another version, or one that another program wrote back after a no."""
        text = "%s=1\n%s=yes\n" % (usageswitch.GATE_KEY, usageswitch.CHOICE_KEY)
        for typed, word in (("n\n", "no"), ("\n", "yes")):
            self.settings_file(text)
            self.assertEqual(self.ask(typed)[0], word)
            self.assertIs(usageswitch.counting(), word == "yes")

    def test_where_a_yes_could_not_be_saved(self):
        self.write(os.path.join(self.usage, "notes.txt"), "of somebody else")
        self.assertSilent("not-asked")

    def test_with_the_counting_switched_off_for_everything(self):
        self.settings_file("%s=1\n%s=0\n" % (usageswitch.GATE_KEY, usageswitch.EMIT_KEY))
        self.assertSilent("not-asked")
        self.settings_file("%s=1\n" % usageswitch.GATE_KEY)
        os.environ[usageswitch.EMIT_KEY] = "0"
        self.assertSilent("not-asked")


class SavingTest(NoticeTestCase):

    def test_an_answer_that_cannot_be_saved_is_said_and_is_no_answer(self):
        for typed in ("y\n", "n\n"):
            for error in (OSError("full"), ValueError("not text")):
                with mock.patch.object(config, "_set_config_value", side_effect=error):
                    word, out = self.ask(typed)
                self.assertEqual(word, "not-asked")
                self.assertIn("could not be saved", out)
                self.assertNotIn("is saved", out)
                self.assertFalse(usageswitch.counting())

    def test_a_yes_without_its_proof_is_no_yes(self):
        with mock.patch.object(usageconsent, "_prove", return_value="not now."):
            word, out = self.ask("y\n")
        self.assertEqual((word, usageswitch.choice()), ("not-asked", "not-asked"))
        self.assertIn("could not be saved, so nothing is counted or sent", out)

    def test_a_no_is_a_no_if_the_deleting_fails(self):
        with mock.patch.object(usageconsent, "_forget", side_effect=OSError("busy")):
            word, out = self.ask("n\n")
        self.assertEqual((word, usageswitch.choice()), ("no", "no"))
        self.assertNotIn("could not be saved", out)

    def test_the_other_settings_stay(self):
        self.settings_file("%s=1\nAGENTWARE_TEAM=blue\n" % usageswitch.GATE_KEY)
        self.ask("\n")
        self.assertIn("AGENTWARE_TEAM=blue\n", self.read(self.home_config))


class TypedBeforeTest(NoticeTestCase):
    """An Enter from before the question is no answer to it."""

    def setUp(self):
        self.really = usagenotice._forget_typed
        super().setUp()

    def test_it_is_thrown_away_before_each_of_the_two_questions(self):
        seen = []
        self.forget.side_effect = lambda: seen.append(self.stdin.reads)
        self.assertEqual(self.ask("what?\nn\n")[0], "no")
        self.assertEqual(seen, [0, 1])

    def test_if_it_cannot_be_thrown_away_nobody_is_asked(self):
        self.forget.side_effect = OSError("no such device")
        self.assertNotAnswered("\n")
        self.assertEqual(self.stdin.reads, 0)

    def test_every_key_that_waits_is_taken(self):
        keys = list("y\rn\r")
        console = types.SimpleNamespace(kbhit=lambda: bool(keys), getwch=lambda: keys.pop(0))
        with mock.patch.object(usagenotice, "_console", console):
            self.really()
        self.assertEqual(keys, [])

    @unittest.skipUnless(os.name == "nt", "a console of Windows")
    def test_in_a_real_console_of_windows(self):
        """In a hidden console of its own; the second run shows that the key was there."""
        program = (
            "import ctypes, json, msvcrt, sys, time\n"
            "from ctypes import wintypes as w\n"
            "class Key(ctypes.Structure):\n"
            "    _fields_ = [('type', w.WORD), ('pad', w.WORD), ('down', w.BOOL),\n"
            "                ('times', w.WORD), ('key', w.WORD), ('scan', w.WORD),\n"
            "                ('sign', ctypes.c_wchar), ('more', w.DWORD)]\n"
            "kernel = ctypes.WinDLL('kernel32')\n"
            "kernel.CreateFileW.restype = w.HANDLE\n"
            "typed = w.HANDLE(kernel.CreateFileW('CONIN$', 0xC0000000, 3, None, 3, 0, None))\n"
            "for down in (1, 0):\n"
            "    key, done = Key(1, 0, down, 1, 13, 28, '\\r', 0), w.DWORD()\n"
            "    kernel.WriteConsoleInputW(typed, ctypes.byref(key), 1, ctypes.byref(done))\n"
            "sys.path.insert(0, sys.argv[1])\n"
            "import agentware_lib.features.usagenotice as notice\n"
            "if sys.argv[3] == 'forget':\n"
            "    notice._forget_typed()\n"
            "with open(sys.argv[2], 'w') as f:\n"
            "    json.dump(msvcrt.kbhit(), f)\n")
        waits = {}
        for word in ("forget", "keep"):
            found = os.path.join(self.base, word)
            hidden = subprocess.STARTUPINFO()
            hidden.dwFlags |= subprocess.STARTF_USESHOWWINDOW
            subprocess.run([sys.executable, "-c", program, SCRIPTS, found, word], check=True,
                           startupinfo=hidden, creationflags=subprocess.CREATE_NEW_CONSOLE,
                           timeout=60)
            waits[word] = json.loads(self.read(found))
        self.assertEqual(waits, {"forget": False, "keep": True})

    @unittest.skipIf(os.name == "nt", "a terminal of macOS or Linux")
    def test_in_a_real_terminal(self):
        import pty
        import select
        person, screen = pty.openpty()
        self.addCleanup(os.close, person)
        with os.fdopen(screen, "r") as stdin, mock.patch.object(sys, "stdin", stdin):
            os.write(person, b"\n")
            self.assertTrue(select.select([screen], [], [], 10)[0], "so this means something")
            self.really()
            self.assertFalse(select.select([screen], [], [], 0.2)[0])


if __name__ == "__main__":
    unittest.main()
