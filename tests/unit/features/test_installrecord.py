"""Owning unit file for `agentware_lib.features.installrecord` (R-MOD-06).

The record of an installation: its fields and their closed values, one id for
ever, and the promise that no fault of the disk or the sender turns a good
installation into a failed one. The sender itself is proven in
tests/integration/test_register_sender.py.
"""

from tests._paths import REPO_ROOT

import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import types
import unittest
import uuid
from unittest import mock

if os.path.join(REPO_ROOT, "scripts") not in sys.path:
    sys.path.insert(0, os.path.join(REPO_ROOT, "scripts"))

import agentware_lib.core.personterminal as personterminal  # noqa: E402
import agentware_lib.features.installrecord as installrecord  # noqa: E402
import agentware_lib.ops.metrics.usageconsent as usageconsent  # noqa: E402
import agentware_lib.ops.metrics.usagesource as usagesource  # noqa: E402
import agentware_lib.ops.metrics.usageswitch as usageswitch  # noqa: E402

FIELDS = {"installId", "installedAt", "platform", "architecture",
          "packageVersion", "pythonVersion", "harnessInstalled",
          "installMethod", "result", "missingPrograms", "usageMetrics"}


class InstallrecordTest(unittest.TestCase):

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = os.path.join(folder.name, "settings", "install.json")
        self.present = {"git", "bash", "jq", "claude"}
        self.sent = []
        for name, value in (
                ("record_path", lambda: self.path),
                ("_has", lambda program: program in self.present),
                ("_hand_over", self._hand_over)):
            patch = mock.patch.object(installrecord, name, value)
            patch.start()
            self.addCleanup(patch.stop)
        patch = mock.patch.object(usagesource, "version",
                                  lambda _target: "main@de34e10")
        patch.start()
        self.addCleanup(patch.stop)
        self.state = "off"
        # The choice about the usage numbers is read for real, from this folder only.
        self.settings = os.path.join(os.path.dirname(self.path), "config.env")
        for patch in (mock.patch.object(installrecord.config, "HOME_CONFIG", self.settings),
                      mock.patch.dict(os.environ)):
            patch.start()
            self.addCleanup(patch.stop)
        os.environ.pop(usageswitch.CHOICE_KEY, None)
        os.environ.pop(usageswitch.GATE_KEY, None)
        # Whoever runs the tests can be a chat, or a build on GitHub.
        for name in (*personterminal.CHAT_MARKS, "CI"):
            os.environ.pop(name, None)

    def _choose(self, word, proof=True):
        os.makedirs(os.path.dirname(self.settings), exist_ok=True)
        with open(self.settings, "w", encoding="utf-8") as f:
            f.write("%s=%s\n" % (usageswitch.CHOICE_KEY, word) if word else "")
        if word == "yes" and proof:
            self.assertEqual(usageconsent._prove(), "")

    def _usage(self):
        return self._saved()["record"]["usageMetrics"]

    def _hand_over(self, record):
        self.sent.append(record)
        return self.state

    def _run(self, method=None, fmt="text", show=False):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = installrecord.cmd_register_install(
                types.SimpleNamespace(method=method, format=fmt, show=show))
        return code, out.getvalue()

    def _saved(self):
        with open(self.path, encoding="utf-8") as f:
            return json.load(f)

    def test_the_module_publishes_its_docstring_labels(self):
        for label in ("Owns:", "Does NOT own:", "Layer deps:"):
            self.assertIn(label, installrecord.__doc__)

    def test_a_good_installation_is_saved_and_says_successful(self):
        code, out = self._run("npm")
        self.assertEqual(code, 0)
        self.assertEqual(out, "Installation successful.\n")
        record = self._saved()["record"]
        self.assertEqual(set(record), FIELDS)
        self.assertEqual(record["result"], "successful")
        self.assertEqual(record["installMethod"], "npm")
        self.assertEqual(record["harnessInstalled"], ["claude"])
        self.assertRegex(record["installedAt"], r"^\d{4}-\d\d-\d\d$")

    def test_beside_the_record_the_file_says_only_what_was_registered(self):
        self._run()
        self.assertEqual(set(self._saved()), {"record", "registered", "folder"})

    def test_the_second_yes_of_the_first_version_is_gone_after_the_next_start(self):
        self._run("npm")
        old = self._saved()
        for word in (None, True):
            with open(self.path, "w", encoding="utf-8") as f:
                json.dump(dict(old, consent=word), f)
            self._run()
            self.assertEqual(self._saved(), old, word)

    def test_a_missing_program_is_named_and_is_not_successful(self):
        self.present = {"git", "bash"}
        code, out = self._run()
        self.assertEqual(code, 1)
        self.assertNotIn("successful", out)
        self.assertIn("jq, Claude Code or Codex", out)
        record = self._saved()["record"]
        self.assertEqual(record["missingPrograms"], ["jq", "harness"])
        self.assertEqual(record["result"], "incomplete")
        self.assertIsNone(record["installedAt"])

    def test_the_id_the_day_and_the_method_stay(self):
        self._run("npm")
        first = self._saved()["record"]
        with mock.patch.object(installrecord.dates, "_today", lambda: "2031-01-01"):
            self._run()
        again = self._saved()["record"]
        for field in ("installId", "installedAt", "installMethod"):
            self.assertEqual(again[field], first[field], field)

    def test_the_id_is_random_and_not_made_from_the_computer(self):
        self._run()
        self.assertEqual(uuid.UUID(self._saved()["record"]["installId"]).version, 4)

    def test_what_somebody_typed_into_the_file_is_made_anew(self):
        self._run("npm")
        good = self._saved()
        for field, odd, new in (
                ("installedAt", ("Somebody", "2026-13-01", 7, ["2026-12-31"], ""), None),
                ("installMethod", ("Somebody", "/home/somebody", 7, ["npm"], ""), "clone"),
                # The first one holds the address of a computer and a time.
                ("installId", ("5f0c9c1e-7d1e-11ee-9a53-0d3c0b7f2a11", "Somebody", 7), None)):
            for word in odd:
                with open(self.path, "w", encoding="utf-8") as f:
                    json.dump(dict(good, record=dict(good["record"], **{field: word})), f)
                with mock.patch.object(installrecord.dates, "_today", lambda: "2031-01-01"):
                    self._run()
                found = self._saved()["record"][field]
                self.assertNotEqual(found, word)
                if field == "installedAt":
                    self.assertEqual(found, "2031-01-01")
                elif new is not None:
                    self.assertEqual(found, new)
                else:
                    self.assertEqual(uuid.UUID(found).version, 4)

    def test_a_copy_of_the_home_folder_is_another_installation(self):
        self._run("npm")
        first, path = self._saved(), self.path
        copy = os.path.join(os.path.dirname(os.path.dirname(path)), "copy")
        shutil.copytree(os.path.dirname(path), copy)
        with mock.patch.object(installrecord.config, "HOME_CONFIG",
                               os.path.join(copy, "config.env")):
            self.path = os.path.join(copy, "install.json")
            self.state = "registered"
            self.assertEqual(self._later(), [], "the record that came along is not its own")
            self._run()
            second = self._saved()
            self._run()
            self.assertEqual(self._saved(), second, "and from now on it stays")
        self.assertNotEqual(second["record"]["installId"], first["record"]["installId"])
        self.assertNotEqual(second["folder"], first["folder"])
        self.path = path
        self._run()
        self.assertEqual(self._saved()["record"], first["record"], "the old one goes on")

    def test_a_file_that_does_not_say_its_folder_keeps_its_id(self):
        """It is of an earlier version."""
        self._run("npm")
        first = self._saved()
        with open(self.path, "w", encoding="utf-8") as f:
            json.dump({name: first[name] for name in ("record", "registered")}, f)
        self._run()
        self.assertEqual(self._saved(), first)

    def test_the_number_of_the_folder_never_leaves(self):
        self._run()
        self.assertNotIn(str(self._saved()["folder"]), json.dumps(self.sent))

    def test_the_file_is_for_this_person_only(self):
        with mock.patch.object(installrecord.wholefile, "write_whole",
                               wraps=installrecord.wholefile.write_whole) as written:
            self._run()
        self.assertEqual([call.kwargs["mode"] for call in written.call_args_list], [0o600])
        if os.name != "nt":  # Windows keeps rights in the home folder's own list
            self.assertEqual(os.stat(self.path).st_mode & 0o777, 0o600)

    def test_a_damaged_file_is_replaced(self):
        os.makedirs(os.path.dirname(self.path))
        for text in ("", "{half", "[1, 2]", '{"record": {"installId": "../x"}}',
                     '{"record": 7}'):
            with open(self.path, "w", encoding="utf-8") as f:
                f.write(text)
            self.assertEqual(self._run()[0], 0, text)
            self.assertEqual(set(self._saved()["record"]), FIELDS, text)

    def test_a_folder_that_cannot_be_written_does_not_fail_the_installation(self):
        with open(os.path.dirname(self.path), "w", encoding="utf-8") as f:
            f.write("a file where the folder should be")
        code, out = self._run()
        self.assertEqual(code, 0)
        self.assertEqual(out, "Installation successful.\n")
        self.assertEqual(self.sent, [], "an id that was not kept must not be sent")

    def test_the_person_reads_the_same_words_whatever_the_registration_did(self):
        for self.state in ("off", "no-consent", "failed", "registered"):
            self.assertEqual(self._run(), (0, "Installation successful.\n"), self.state)

    def test_a_silent_server_does_not_fail_the_installation(self):
        self.state = "failed"
        code, out = self._run()
        self.assertEqual(code, 0)
        self.assertEqual(out, "Installation successful.\n")
        self.assertIsNone(self._saved()["registered"])
        self.state = "registered"
        self._run()
        self.assertEqual(len(self.sent), 2, "the next call tries again")

    def test_a_registered_record_is_sent_once_and_again_only_after_a_change(self):
        self.state = "registered"
        self._run()
        self._run()
        self.assertEqual(len(self.sent), 1)
        self.present.add("codex")
        self._run()
        self.assertEqual(len(self.sent), 2)

    def test_the_record_says_what_the_person_chose_about_the_usage_numbers(self):
        for word, value in ((None, "not-asked"), ("yes", "yes"), ("no", "no"),
                            ("C:/Users/somebody", "not-asked")):
            with self.subTest(word):
                self._choose(word)
                if os.path.exists(self.path):
                    os.remove(self.path)
                self._run()
                self.assertEqual(self._usage(), value)

    def test_a_yes_that_nobody_was_asked_for_is_no_answer(self):
        self._choose("yes", proof=False)
        self._run()
        self.assertEqual(self._usage(), "not-asked")

    def test_a_yes_or_a_no_stays_after_a_later_change(self):
        for first, later in (("yes", "no"), ("no", "yes"), ("yes", None), ("no", None)):
            with self.subTest((first, later)):
                self._choose(first)
                if os.path.exists(self.path):
                    os.remove(self.path)
                self._run()
                self._choose(later)
                self._run()
                self.assertEqual(self._usage(), first)

    def test_a_later_change_is_not_reported(self):
        self.state = "registered"
        self._choose("yes")
        self._run()
        self._choose("no")
        self._run()
        self.assertEqual([record["usageMetrics"] for record in self.sent], ["yes"])

    def test_not_asked_becomes_the_answer_once_there_is_one(self):
        for word in ("yes", "no"):
            with self.subTest(word):
                self._choose(None)
                if os.path.exists(self.path):
                    os.remove(self.path)
                self._run()
                before = self._saved()["record"]
                self.assertEqual(before["usageMetrics"], "not-asked")
                self._choose(word)
                self._run()
                self.assertEqual(self._saved()["record"],
                                 dict(before, usageMetrics=word))

    def test_a_file_from_before_this_field_still_works(self):
        self._run("npm")
        old = self._saved()
        del old["record"]["usageMetrics"]
        for value in (None, 7, ["yes"], {"yes": 1}, "Yes, /home/somebody"):
            with self.subTest(value):
                if value is not None:
                    old["record"]["usageMetrics"] = value
                with open(self.path, "w", encoding="utf-8") as f:
                    json.dump(old, f)
                self._choose("no")
                self.assertEqual(self._run(), (0, "Installation successful.\n"))
                self.assertEqual(self._saved()["record"],
                                 dict(old["record"], usageMetrics="no"))

    def test_the_words_on_the_screen_do_not_depend_on_the_choice(self):
        for word in (None, "yes", "no"):
            self._choose(word)
            self.assertEqual(self._run(), (0, "Installation successful.\n"), word)
            self.assertEqual(json.loads(self._run(fmt="json")[1]), {
                "result": "successful", "missingPrograms": [],
                "registration": "off"}, word)

    def test_the_record_makes_no_folder_for_the_numbers(self):
        self._choose("yes", proof=False)
        self._run()
        self.assertEqual(sorted(os.listdir(os.path.dirname(self.path))),
                         ["config.env", "install.json"])

    def test_show_saves_and_sends_nothing(self):
        code, out = self._run(show=True)
        self.assertEqual(code, 0)
        self.assertEqual(set(json.loads(out)), FIELDS)
        self.assertFalse(os.path.exists(self.path))
        self.assertEqual(self.sent, [])

    def test_json_names_the_result_and_the_registration(self):
        self.assertEqual(json.loads(self._run(fmt="json")[1]), {
            "result": "successful", "missingPrograms": [],
            "registration": "off"})

    def test_the_record_holds_nothing_about_the_person(self):
        self._run()
        text = json.dumps(self._saved()).lower()
        home = os.path.expanduser("~")
        for word in (os.path.basename(home), home, platform_node()):
            if len(word) > 2:
                self.assertNotIn(word.lower(), text)


    # --- the question about the usage numbers, in front of the record -------------
    def _screen(self, typed, fmt="text", gate="1", **more):
        """(exit code, the screen, how much was read) with a person at a terminal, in a
        fresh installation. Only a real terminal has keys that were typed too early:
        test_usagenotice proves with one that they are thrown away."""
        for path in (self.path, self.settings):
            if os.path.exists(path):
                os.remove(path)
        self.sent.clear()
        os.makedirs(os.path.dirname(self.settings), exist_ok=True)
        with open(self.settings, "w", encoding="utf-8") as f:
            f.write("%s=%s\n" % (usageswitch.GATE_KEY, gate))
        os.environ.pop(usageswitch.EMIT_KEY, None)
        keys, out = Terminal(typed), Terminal()
        with mock.patch.object(sys, "stdin", keys), contextlib.redirect_stdout(out), \
                contextlib.redirect_stderr(Terminal()), \
                mock.patch.object(installrecord.usagenotice, "_forget_typed"):
            code = installrecord.cmd_register_install(types.SimpleNamespace(
                **dict({"method": None, "format": fmt, "show": False}, **more)))
        return code, out.getvalue(), keys.tell()

    def test_the_answer_stands_in_the_record_that_follows(self):
        for typed, word in (("\n", "yes"), ("n\n", "no"), ("", "not-asked")):
            with self.subTest(typed):
                code, out, _ = self._screen(typed)
                self.assertEqual(code, 0)
                self.assertTrue(out.startswith("memfor sends its makers"), out)
                self.assertTrue(out.endswith("\n\nInstallation successful.\n"), out)
                self.assertEqual(self._usage(), word)
                self.assertEqual([r["usageMetrics"] for r in self.sent], [word])

    # --- a yes that comes after the last step ----------------------------------
    def _later(self, sending=True):
        """What was handed over after the yes."""
        self.sent = []
        with mock.patch.object(usageswitch, "sending", return_value=sending), \
                contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertIsNone(installrecord.register_later())
        self.assertEqual(out.getvalue(), "")
        return self.sent

    def test_a_later_yes_hands_over_the_record_of_now_until_it_arrived(self):
        self._run("npm")
        first = self._saved()["record"]
        self._choose("yes")
        self.state = "failed"
        self.assertEqual(self._later(), [dict(first, usageMetrics="yes")])
        self.assertIsNone(self._saved()["registered"])
        self.state = "registered"
        self.assertEqual(self._later(), [dict(first, usageMetrics="yes")])
        self.assertEqual(self._saved()["registered"], dict(first, usageMetrics="yes"))
        self.assertEqual(self._later(), [], "it is there already")
        self.present.add("codex")
        self.assertEqual(self._later(), [], "a second yes is no second installation")

    def test_a_later_yes_does_nothing_if_nothing_may_leave(self):
        self._run()
        before = self._saved()
        self._choose("yes")
        self.assertEqual(self._later(sending=False), [])
        self.assertEqual(self._saved(), before)

    def test_a_later_yes_without_a_saved_record_makes_none(self):
        self._choose("yes")
        for text in (None, "", "{half", "[1]", '{"record": 7}', '{"record": {"installId": "x"}}'):
            if text is not None:
                with open(self.path, "w", encoding="utf-8") as f:
                    f.write(text)
            self.assertEqual(self._later(), [], text)
            if text is None:
                self.assertFalse(os.path.exists(self.path))
            else:
                with open(self.path, encoding="utf-8") as f:
                    self.assertEqual(f.read(), text)

    def test_who_answered_is_asked_once(self):
        self._screen("n\n")
        self.assertEqual(self._run(), (0, "Installation successful.\n"))

    def test_the_question_does_not_hide_a_missing_program(self):
        self.present = {"git", "bash"}
        code, out, _ = self._screen("\n")
        self.assertEqual(code, 1)
        self.assertIn("\n\nInstallation not finished. Missing: jq,", out)

    def test_only_the_ordinary_form_asks(self):
        for more in ({"fmt": "json"}, {"show": True}, {"usage_numbers": True},
                     {"day": "2026-12-28"}):
            _, out, read = self._screen("y\n", **more)
            self.assertEqual(read, 0, more)
            self.assertNotIn("memfor sends", out)
            self.assertEqual(usageswitch.choice(), "not-asked")

    def test_with_the_main_switch_off_nobody_is_asked(self):
        self.assertEqual(self._screen("y\n", gate="0"),
                         (0, "Installation successful.\n", 0))
        self.assertEqual(self._usage(), "not-asked")


class Terminal(io.StringIO):
    def isatty(self):
        return True


def platform_node():
    import platform
    return platform.node()


class StopTest(unittest.TestCase):
    """What the answer of a server that wants nothing more does."""

    def test_it_is_remembered_for_the_yes_it_was_given_for(self):
        yes = {"id": "8fa26415-0fe4-4860-89e3-87a62d6c2603"}
        for state, answer, noted in (
                (yes, "stop", True), (None, "stop", False), (yes, "failed", False),
                (yes, "registered", False)):
            with mock.patch.object(usageswitch, "saved_state", return_value=state), \
                    mock.patch.object(installrecord, "_ask_sender", return_value=answer), \
                    mock.patch.object(installrecord.usagedue, "note") as note:
                self.assertEqual(installrecord._hand_over({}), answer)
            self.assertEqual(note.mock_calls,
                             [mock.call(yes["id"], "", "stop")] if noted else [])

    def test_a_file_that_cannot_be_written_fails_no_installation(self):
        with mock.patch.object(usageswitch, "saved_state", return_value={"id": "x"}), \
                mock.patch.object(installrecord, "_ask_sender", return_value="stop"), \
                mock.patch.object(installrecord.usagedue, "note", side_effect=PermissionError):
            self.assertEqual(installrecord._hand_over({}), "stop")


class StartTest(unittest.TestCase):

    def test_a_command_loads_only_the_counter_and_not_what_makes_a_day(self):
        """Every command waits for what is loaded here, also while nothing is counted."""
        code = ("import sys; sys.path.insert(0, %r)\n"
                "import agentware_lib.cli as cli; cli.build_parser()\n"
                "print(' '.join(sorted(name.rpartition('.')[2] for name in sys.modules\n"
                "      if '.usage' in name and name.startswith('agentware_lib.'))))"
                % os.path.join(REPO_ROOT, "scripts"))
        loaded = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True,
                                check=True).stdout.split()
        self.assertEqual(loaded, ["usageconsent", "usagecount", "usagedue", "usagenotice",
                                  "usageswitch"])


class ComputerTest(unittest.TestCase):

    def test_each_system_has_its_word(self):
        for name, proc, word in (
                ("win32", None, "windows"), ("darwin", None, "mac"),
                ("freebsd14", None, "other"),
                ("linux", "Linux version 6.8 (gcc)", "linux"),
                ("linux", "Linux version 5.15-Microsoft-standard-WSL2", "wsl")):
            opened = mock.mock_open(read_data=proc or "")
            with mock.patch.object(installrecord.sys, "platform", name), \
                    mock.patch("builtins.open", opened):
                self.assertEqual(installrecord._platform(), word, (name, proc))

    def test_each_processor_has_its_word(self):
        for name, word in (("AMD64", "x64"), ("x86_64", "x64"), ("arm64", "arm64"),
                           ("aarch64", "arm64"), ("riscv64", "other"), ("", "other")):
            with mock.patch.object(installrecord.platform, "machine", lambda: name), \
                    mock.patch.dict(os.environ):
                os.environ.pop("PROCESSOR_ARCHITEW6432", None)
                self.assertEqual(installrecord._architecture(), word, name)

    def test_a_broken_sender_is_a_failed_registration_and_no_error(self):
        for program in (os.devnull, os.path.join("no", "such", "file.py")):
            with mock.patch.object(installrecord, "SENDER", program):
                self.assertEqual(installrecord._hand_over({}), "failed")


if __name__ == "__main__":
    unittest.main()
