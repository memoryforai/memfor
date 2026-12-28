"""Owning unit file for `agentware_lib.core.refusals` (R-MOD-06).

Every sentence is made once with awkward names. A real shell reads each line to type
back and gets the words that were meant.
"""

from tests._paths import REPO_ROOT

import os
import subprocess
import sys
import unittest
from unittest import mock

SCRIPTS = os.path.join(REPO_ROOT, "scripts")
if SCRIPTS not in sys.path:
    sys.path.insert(0, SCRIPTS)

import agentware_lib.core.refusals as refusals  # noqa: E402
import agentware_lib.core.say as say  # noqa: E402
from agentware_lib.core.gitio import git_bash  # noqa: E402

BASH = git_bash() if os.name == "nt" else "bash"

#: One value for every part that a sentence can ask for.
PARTS = {"path": "/home/ana/my notes", "chat": "0a1b", "reason": "no room",
         "field": "PROJECT", "value": "/a\nEND=1", "program": "claude",
         "variable": "MEMFOR_REPO=home", "harness": "claude", "engine": "/home/ana/aw",
         "who": "ana", "computer": "macbook", "since": "09:12", "why": "moving"}


def every_sentence(doing="save", **change):
    """Our program stands in /here: a clone's own path may hold any word."""
    with mock.patch.object(say.paths, "REPO_ROOT", "/here"):
        return {name: refusals.refused(name, doing, **dict(
            PARTS, **dict({"team": "ops", "typed": {"team": "ui"}}, **change)))
                for name in refusals._REFUSED}


class RefusedTest(unittest.TestCase):

    def test_the_sentences_of_the_design(self):
        said = every_sentence("start", team="personal", typed={"team": "ops"})
        memfor = say.quote(os.path.join("/here", "scripts", "memfor"))
        editor = ("      In an editor: close it completely and open it again from the Dock "
                  "or the start menu.\n")
        for name, want in (
                ("locked", "memfor: this session is locked to personal, Claude Code.\n"
                 "      You asked for team \"ops\". Open a new terminal and type this line "
                 "there:\n        %s --team ops\n      Nothing was started." % memfor),
                ("ended", "memfor: this terminal was opened by a session that has ended.\n"
                 "      Say which team you mean:  %s --team personal\n"
                 "      Or open a new terminal.\n%s      Nothing was started."
                 % (memfor, editor)),
                ("elsewhere", "memfor: this terminal belongs to another session that is "
                 "still open, or to a job it left behind.\n      Open a new terminal.\n"
                 "%s      In tmux: close this window, type  tmux set-environment -gu "
                 "MEMFOR_START  and open a new window.\n      Nothing was started." % editor),
                ("other chat", "memfor: this chat (0a1b) belongs to another team.\n"
                 "      Close it. Go on with it in a terminal of that team.\n"
                 "      Nothing was started.")):
            self.assertEqual(said[name], want)

    def test_every_refusal_says_what_did_not_happen(self):
        for doing, end in refusals._NOTHING.items():
            for name, said in every_sentence(doing).items():
                self.assertIn("No task was started." if name == "no hook, run" else end,
                              said, name)

    def test_for_one_person_the_word_team_is_missing(self):
        """`ended` is not among them: with one memory such a terminal is a plain one."""
        for name, said in every_sentence(alone=True).items():
            if name != "ended":
                # Except in the line that repeats what they have typed themselves.
                self.assertNotRegex(said.replace("--team ui", ""), "(?i)team", name)
            self.assertNotIn("--team ops", said, name)
        self.assertIn('asked for "ui"', every_sentence(alone=True, typed={"repo": "ui"})[
            "locked"].replace("repository ", ""))

    def test_without_a_name_the_line_is_the_bare_word(self):
        with mock.patch.object(say.paths, "REPO_ROOT", "/here"):
            said = refusals.refused("lost start", "save")
        self.assertIn(os.path.join("scripts", "memfor"), said)
        self.assertNotIn("--team", said)
        self.assertNotIn("?", said)

    def test_a_sign_that_cannot_be_seen_becomes_visible(self):
        said = every_sentence()["bad value"]
        self.assertIn(r"/a\nEND=1", said)
        nasty = "x\nmemfor: saved.\x1b[2J"
        for name, said in every_sentence(**{k: nasty for k in PARTS}, team=nasty,
                                         typed={"team": nasty}).items():
            self.assertNotIn("\nmemfor: saved", said, name)
            self.assertNotIn("\x1b", said, name)

    def test_a_shell_reads_the_line_as_it_was_meant(self):
        typed = {"team": "it's $HOME", "harness": "codex"}
        for name, words in (("locked", ["--team", "it's $HOME", "--harness", "codex"]),
                            ("lost start", ["--team", "a b"])):
            said = refusals.refused(name, "read", team="a b", typed=typed, harness="claude")
            line = next(ln for ln in said.split("\n") if "--team" in ln).split("start again:")[-1]
            out = subprocess.run([BASH, "-c", 'printf "%s\\n" ' + line],
                                 stdout=subprocess.PIPE, encoding="utf-8", check=True)
            self.assertEqual(out.stdout.split("\n")[1:-1], words)


if __name__ == "__main__":
    unittest.main()
