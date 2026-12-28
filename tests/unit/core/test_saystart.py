"""Owning unit file for `agentware_lib.core.saystart` (R-MOD-06).

The sentences of the design stand here once more, word for word. Every sentence is
also made with awkward names, and a real shell reads each suggested line back.
"""

from tests._paths import REPO_ROOT

import os
import re
import subprocess
import sys
import unittest
from unittest import mock

SCRIPTS = os.path.join(REPO_ROOT, "scripts")
if SCRIPTS not in sys.path:
    sys.path.insert(0, SCRIPTS)

import agentware_lib.core.say as say  # noqa: E402
import agentware_lib.core.saystart as saystart  # noqa: E402
from agentware_lib.core.gitio import git_bash  # noqa: E402

BASH = git_bash() if os.name == "nt" else "bash"
ENGINE = os.path.join(REPO_ROOT, "scripts", "agentware")

NEAR = {"--team": "it's $HOME", "--repo": None}
#: One value for every part that a sentence can ask for.
PARTS = {
    "word": "persnal", "by": "MEMFOR_TEAM", "near": NEAR, "teams": ["ops", "ui"],
    "new": "a b", "elsewhere": {}, "n": 2, "each": [NEAR, {"--team": "ui"}],
    "ways": [{"--team": "work/ui", "--repo": None}, {"--team": "ui", "--repo": "home"}],
    "repository": "work", "repositories": ["work", "home"], "add": True,
    "one": "--team", "first": "work/ui", "other": "--repo", "second": "home",
    "harness": "Codex", "path": "/home/ana/my notes", "team": "ops", "copy": "old ops",
    "folders": ["/a/x", "/a/y"], "reason": "no such file", "root": "/home/ana/my work",
    "lock": "personal, Claude Code", "asked": 'team "ops"', "name": "MEMFOR_TEAM",
    "value": "ops", "harnesses": ["claude", "codex"],
}
#: What was typed, with a name, a text of several lines and a word of the harness.
TYPED = ("agentware", "recall", "--team=persnal", "it's\n%PATH% \u00fc", "--", "--team", "x")


def every_sentence(line=TYPED, command=saystart.START, **change):
    """Our programs stand in /here: a clone's own path may hold any word."""
    with mock.patch.object(say.paths, "REPO_ROOT", "/here"):
        return {name: saystart.refused(name, command, line, **dict(PARTS, **change))
                for name in saystart._REFUSED}


class RefusedTest(unittest.TestCase):

    def said(self, situation, command="start", line=("memfor",), **parts):
        text = saystart.refused(situation, command, line, **parts)
        self.assertTrue(text.startswith("memfor: "), text)
        return [one.strip() for one in text[8:].replace(ENGINE, "{engine}").split("\n")]

    def test_a_team_that_is_not_there(self):
        self.assertEqual(
            self.said("no team", line=("memfor", "--team", "persnal"), word="persnal",
                      near={"--team": "personal"}, teams=["personal"], new="persnal"),
            ['there is no team "persnal" on this computer.',
             "Did you mean:  memfor --team personal", "Your teams:    personal",
             "New team:      {engine} team create persnal", "Nothing was started."])
        self.assertEqual(
            self.said("no team", "save", word="typo", by="AGENTWARE_TEAM", teams=[],
                      elsewhere=True),
            ['there is no team "typo" on this computer (AGENTWARE_TEAM).',
             "Made elsewhere:  {engine} kb-git pull", "Nothing was saved."])

    def test_the_other_sentences_of_the_design(self):
        full = os.path.join(REPO_ROOT, "scripts", "memfor")
        for situation, parts, want in (
                ("which team", {"n": 3, "each": [{"--team": t} for t in "abc"]},
                 ["you have 3 teams. Say which one:", "memfor --team a", "memfor --team b",
                  "memfor --team c"]),
                ("harness not set up", {"harness": "Codex", "word": "codex",
                                        "near": {"--harness": "claude"}},
                 ["Codex is not set up for memfor.",
                  "Set it up:  memfor setup harness codex",
                  "Or start:   memfor --harness claude"]),
                ("no harness", {"word": "codx", "near": {"--harness": "codex"},
                                "each": [{"--harness": "claude"}]},
                 ['there is no harness "codx". Did you mean:  memfor --harness codex']),
                ("program gone", {"harness": "Claude Code", "word": "claude", "path": "/c"},
                 ["Claude Code is set up, but the program is not at /c any more.",
                  "Look for it again:  memfor setup harness claude"]),
                ("no repository", {"word": "wrk", "near": {"--repo": "work"}, "add": True,
                                   "repositories": ["work", "home"]},
                 ['there is no repository "wrk" on this computer.',
                  "Did you mean:       memfor --repo work",
                  "Your repositories:  work, home",
                  "Add one:            memfor setup repo NAME FOLDER"]),
                ("two answers", {"one": "--team", "first": "work/ui", "other": "--repo",
                                 "second": "home", "ways": PARTS["ways"]},
                 ["--team says work/ui, --repo says home. Say it once:",
                  "memfor --team work/ui    or    memfor --team ui --repo home"]),
                ("one name twice", {"n": 2, "word": "ui",
                                    "each": [{"--team": "client/ui"}, {"--team": "work/ui"}]},
                 ['you have 2 teams called "ui". Say which one:',
                  "memfor --team client/ui", "memfor --team work/ui"]),
                ("nothing set up", {},
                 ["nothing is set up on this computer yet.", "Type:  memfor setup"]),
                ("memory gone", {"repository": "personal", "path": "/m"},
                 ["your memory personal is not at /m. Moved? On a drive that is not "
                  "connected?",
                  "If it moved:  memfor setup repo personal NEW-FOLDER"]),
                ("file unreadable, several", {"path": "/r", "reason": "x"},
                 ["/r cannot be read: x. Other repositories go on working."]),
                ("flat", {"path": "/n"},
                 ["your memory at /n is of the old kind. It goes on working as today.",
                  "memfor cannot open it yet. Moving it comes with a later version."])):
            with self.subTest(situation=situation):
                self.assertEqual(self.said(situation, **parts),
                                 want + ["Nothing was started."])
        self.assertEqual(
            self.said("locked", line=("memfor", "--team", "ops"), elsewhere={},
                      lock="personal, Claude Code", asked='team "ops"'),
            ["this session is locked to personal, Claude Code.",
             'You asked for team "ops". Open a new terminal and type this line there:',
             say.quote(full) + " --team ops", "Nothing was started."])

    def test_a_save_is_told_the_whole_line_again(self):
        self.assertEqual(
            self.said("where to save", "save", ("agentware", "learn", "--topic", "a b"),
                      n=2, each=[{"--team": "ops"}, {"--team": "ui"}]),
            ["you have 2 teams. Say where this goes:",
             "agentware --team ops learn --topic 'a b'",
             "agentware --team ui learn --topic 'a b'", "Nothing was saved."])

    def test_the_end_says_what_did_not_happen(self):
        for command, end in (("start", "started"), ("run", "started"), ("read", "read"),
                             ("save", "saved")):
            for name, text in every_sentence(command=command).items():
                self.assertEqual(text.split("\n")[-1].strip(), "Nothing was %s." % end, name)

    def test_every_sentence_is_complete(self):
        for name, text in every_sentence().items():
            with self.subTest(situation=name):
                self.assertNotRegex(text, r"[{}|]|None|\.\.| \.")

    def test_a_missing_part_is_an_error_never_a_hole(self):
        for name, (text, _rows, _below) in saystart._REFUSED.items():
            if set(saystart._PART_RE.findall(text)) - set(saystart._LINES) - {"by"}:
                with self.subTest(situation=name), self.assertRaises(KeyError):
                    saystart.refused(name, "start")

    def test_a_name_cannot_write_a_sentence_of_ours(self):
        for name, text in every_sentence(word="x\nmemfor: saved", team="x\nmemfor: saved",
                                         path="x\nmemfor: saved").items():
            self.assertNotRegex(text[8:], r"(?m)^\s*memfor: ", name)

    def test_no_line_can_destroy_work(self):
        for name, text in every_sentence().items():
            self.assertNotRegex(text, r"\b(reset|checkout|clean|stash|push|rm)\b", name)

    def test_a_person_alone_never_reads_the_word_team(self):
        """These can be said to somebody with one memory who has named no team."""
        for name in ("harness not set up", "no harness", "program gone", "which harness",
                     "no harness yet", "memory gone", "old memory gone", "old name wrong",
                     "file unreadable", "settings unreadable", "newer settings",
                     "nothing set up", "nothing set up, no terminal", "not entered",
                     "flat", "moved", "elsewhere"):
            text = saystart.refused(name, "start", **dict(PARTS, by=None, near=None,
                                                          each=[], path="/m"))
            self.assertNotRegex(text.replace(REPO_ROOT, ""), r"\bteams?\b", name)

    def test_every_suggested_line_is_read_back_by_a_shell(self):
        """The words of the person arrive as they were typed: a quote, a line break."""
        wanted = [["--team", "it's $HOME", "recall", "it's\n%PATH% \u00fc", "--", "--team", "x"],
                  ["--team", "ui", "recall", "it's\n%PATH% \u00fc", "--", "--team", "x"]]
        lines = re.findall(r"(?m)^ +(\S*agentware .*)$",
                           every_sentence()["which team"])
        got = []
        for line in lines:
            out = subprocess.run([BASH], input=os.fsencode("printf '%s\\0' " + line + "\n"),
                                 stdout=subprocess.PIPE, check=True).stdout
            got.append([os.fsdecode(w) for w in out.split(b"\0")[1:-1]])
        # `--team=` stood behind `recall`, so the new value stands there too.
        self.assertEqual(got, [[w[2]] + w[:2] + w[3:] for w in wanted])


class RetypedTest(unittest.TestCase):

    def test_only_the_wrong_word_changes(self):
        for line, change, want in (
                ("memfor --team persnal -- hello", {"--team": "personal"},
                 "memfor --team personal -- hello"),
                ("memfor ./shop", {"--team": "ops"}, "memfor --team ops ./shop"),
                ("memfor", {"--harness": "claude"}, "memfor --harness claude"),
                ("memfor --team=a x --team b y", {"--team": "c"}, "memfor --team c x y"),
                ("memfor --team work/ui --repo home", {"--team": "work/ui", "--repo": None},
                 "memfor --team work/ui"),
                ("memfor --repo wrk", {"--repo": "work"}, "memfor --repo work"),
                ("memfor --repo=home", {"--team": "ui", "--repo": None}, "memfor --team ui"),
                ("agentware learn --topic --team", {"--team": "ui"},
                 "agentware learn --topic --team ui"),
                ("memfor -- --team x", {"--team": "ops"}, "memfor --team ops -- --team x"),
                ("memfor --team", {"--team": "ops"}, "memfor --team ops")):
            with self.subTest(line=line):
                self.assertEqual(saystart.retyped(line.split(), change), want.split())

    def test_a_program_is_named_as_it_was_called(self):
        for called, want in (("memfor", "memfor setup"), ("/x/memfor", "/x/memfor setup"),
                             ("/x/memfor.cmd", "/x/memfor.cmd setup")):
            self.assertIn("Type:  %s\n" % want,
                          saystart.refused("nothing set up", "start", (called,)))
        # A command of agentware knows no other place for memfor than our own.
        self.assertIn(say.suggest(["memfor", "setup"]),
                      saystart.refused("nothing set up", "save", ("agentware", "learn")))


class StartLineTest(unittest.TestCase):

    def test_the_start_line(self):
        shop = os.path.join(os.sep, "code", "shop")
        for parts, want in (
                ((shop, "claude"), "memfor: shop, Claude Code."),
                ((shop + os.sep, "codex", "work/ops", "typed"),
                 "memfor: shop, Codex, team work/ops (you typed it)."),
                ((shop, "codex", "ops", "default"),
                 "memfor: shop, Codex, team ops (your default)."),
                ((shop, "codex", "ops", "chat"),
                 "memfor: shop, Codex, team ops (same as this session)."),
                ((shop, "codex", "ops", "only"), "memfor: shop, Codex, team ops."),
                ((None, "claude"), "memfor: no project, Claude Code.")):
            self.assertEqual(saystart.start_line(*parts), want)
        self.assertEqual(saystart.start_line(shop, "claude", "ops", "variable",
                                             by="MEMFOR_TEAM"),
                         "memfor: shop, Claude Code, team ops (MEMFOR_TEAM).")

    def test_where_the_notes_go(self):
        self.assertEqual(saystart.notes_line(), "memfor: notes go to your memory.")
        self.assertEqual(saystart.notes_line("ops"), "memfor: notes go to ops.")


class NameTest(unittest.TestCase):

    def test_a_new_name(self):
        for word in ("ops", "a", "ui-2", "a" * 40):
            self.assertTrue(saystart.may_be_called(word), word)
        for word in saystart.RESERVED + ("", "Ops", "2nd", "-a", "a_b", "a b", "a/b", "a.b",
                                         "con", "nul", "com1", "a" * 41, "ops\n", "\u00fc"):
            self.assertFalse(saystart.may_be_called(word), word)

    def test_the_words_of_the_design(self):
        self.assertEqual(" ".join(saystart.RESERVED),
                         "status setup loop resume settings approve doctor update "
                         "uninstall version help")


if __name__ == "__main__":
    unittest.main()
