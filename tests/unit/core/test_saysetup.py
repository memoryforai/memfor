"""Tests of `agentware_lib.core.saysetup`: no sentence has a hole, none talks of teams to
somebody who has one memory, and each no says what did not happen."""

from tests._paths import REPO_ROOT

import os
import re
import sys
import unittest
from unittest import mock

if os.path.join(REPO_ROOT, "scripts") not in sys.path:
    sys.path.insert(0, os.path.join(REPO_ROOT, "scripts"))

import agentware_lib.core.saysetup as saysetup  # noqa: E402
import agentware_lib.core.typedline as typedline  # noqa: E402

PARTS = dict(
    path=os.path.join(os.path.expanduser("~"), "work"), me="ana", harness="Codex",
    list="  1  main", branch="main", goal="main", old="https://ana:secret@host/a",
    new="git@host:a", main="main", n=2, typed="memfor setup", holder="process 7",
    word="x", words=["repo"], reason="no", names=["ana"], repository="work", teams=["ops"],
    files=["a.md"], what=["commit.gpgSign = true"], address="https://ana:secret@host/a",
    more="src", needs="Git needs X.", one="ops", flat="/old",
    other="https://ana:secret@host/b", place="a.md, line 2", also="", plan="p", team="ops", switches="/cfg", found="2.1.1", wanted="2.1.295",
    engine="/engine", example="", moved="agentware config", anew="unset NAME",
    take="agentware config --set-team TEAM")


class SentencesTest(unittest.TestCase):

    def setUp(self):
        """Our programs stand in /here: a clone's own path may hold any sign."""
        patch = mock.patch.object(typedline.paths, "REPO_ROOT", "/here")
        patch.start()
        self.addCleanup(patch.stop)

    def test_every_sentence_can_be_said(self):
        for name in saysetup._TOLD:
            for n in (1, 2):
                with self.subTest(name=name, n=n):
                    said = saysetup.told(name, **dict(PARTS, n=n))
                    self.assertTrue(said.startswith("memfor: "))
                    self.assertNotRegex(said, r"[{}\[\]|]")
                    self.assertNotIn("secret", said)
        for name in saysetup._ROWS:
            self.assertNotRegex(saysetup.row(name, **PARTS), r"[{}]")

    def test_every_line_is_used(self):
        text = " ".join(list(saysetup._TOLD.values()) + list(saysetup._ROWS.values()))
        self.assertEqual([n for n in saysetup._LINES if "{%s}" % n not in text], [])

    def test_a_hole_is_an_error(self):
        with self.assertRaises(KeyError):
            saysetup.told("made")

    def test_a_folder_is_short_and_a_sign_that_cannot_be_seen_is_shown(self):
        self.assertEqual(saysetup.short(PARTS["path"]), "~" + os.sep + "work")
        self.assertEqual(saysetup.short(os.path.expanduser("~") + "2/a"),
                         os.path.expanduser("~") + "2/a")
        self.assertIn("a\\nb", saysetup.told("bad name", word="a\nb"))

    def test_stop_says_its_sentence_and_ends_with_125(self):
        stop = saysetup.Stop("bad name", word="a/b")
        self.assertEqual((str(stop), stop.code),
                         (saysetup.told("bad name", word="a/b"), 125))

    def test_no_promise_that_the_owner_has_ruled_out(self):
        text = " ".join(saysetup._TOLD.values()) + saysetup.HELP
        self.assertIsNone(re.search(r"no account|no telemetry", text, re.I))

    def test_the_last_line_says_what_is_true(self):
        stop = saysetup.Stop("git fails", reason="no")
        self.assertEqual(str(stop), "memfor: no.\n      Nothing was changed.")
        stop.ending = "The rest was not done."
        self.assertEqual(str(stop), "memfor: no.\n      The rest was not done.")
        stop.ending = ""
        self.assertEqual(str(stop), "memfor: no.")


if __name__ == "__main__":
    unittest.main()
