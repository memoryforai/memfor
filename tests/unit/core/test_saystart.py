"""Owning unit file for `agentware_lib.core.saystart` (R-MOD-06).

The sentences of the design stand here once more, word for word. Every sentence is
also made with awkward names, and a real shell reads each suggested line back.
"""

from tests._paths import REPO_ROOT

import ntpath
import os
import re
import subprocess
import sys
import types
import unittest
from unittest import mock

SCRIPTS = os.path.join(REPO_ROOT, "scripts")
if SCRIPTS not in sys.path:
    sys.path.insert(0, SCRIPTS)

import agentware_lib.core.say as say  # noqa: E402
import agentware_lib.core.typedline as typedline  # noqa: E402
import agentware_lib.core.saystart as saystart  # noqa: E402
import agentware_lib.core.startrecord as startrecord  # noqa: E402
from agentware_lib.core.gitio import git_bash  # noqa: E402

BASH = git_bash() if os.name == "nt" else "bash"
#: A program of ours that was called with its folder, as a line for the person names it.
X_MEMFOR = say.suggest(["/x/memfor"], elsewhere=False)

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
    "value": "ops", "harnesses": ["claude", "codex"], "chat": "0a1b", "field": "PROJECT",
    "program": "claude", "engine": "/home/ana/aw", "who": "ana", "computer": "macbook",
    "sign": '"', "since": "09:12", "why": "moving", "option": "--team", "memory": "/home/ana/my notes",
}
#: Rows whose line is its part.
PARTS.update((part, [("memfor", "--", "it's %PATH%")]) for part in (
    "as_folder", "as_team", "as_harness", "meant", "passed_on", "open", "message", "does",
    "install", "way", "opens"))
#: Refusals that say themselves what did not happen, not at their end.
SAYS_IT_ITSELF = {"no hook": "Nothing was started. Open it with memfor, not with claude.",
                  "no hook, run": "No task was started.",
                  "no hook, run ends": "The run ends after this step. No note of it was saved.",
                  "memory locked": "Nothing was started. This memfor is too old to end it",
                  "skill taken": "was not taken over", "skill unclear": "was not taken over"}
#: What was typed, with a name, a text of several lines and a word of the harness.
TYPED = ("agentware", "recall", "--team=persnal", "it's\n%PATH% \u00fc", "--", "--team", "x")


def every_sentence(line=TYPED, command=saystart.START, **change):
    """Our programs stand in /here: a clone's own path may hold any word."""
    with mock.patch.object(typedline.paths, "REPO_ROOT", "/here"):
        return {name: saystart.refused(name, command, line, **dict(PARTS, **change))
                for name in saystart._REFUSED}


class RefusedTest(unittest.TestCase):

    def said(self, situation, command="start", line=("memfor",), **parts):
        text = saystart.refused(situation, command, line, **parts)
        self.assertTrue(text.startswith("memfor: "), text)
        return [one.strip() for one in text[8:].replace(
            say.program("agentware"), "{engine}").split("\n")]

    def test_a_line_that_is_not_the_typed_one(self):
        self.assertEqual(
            self.said("not a sentence", line=("/x/memfor", "why", "now"), open=[("memfor",)],
                      message=[("memfor", "--", "why now")])[1:3],
            ["Open this folder:      " + X_MEMFOR,
             "With a first message:  %s -- 'why now'" % X_MEMFOR])
        self.assertIn("Install it:  brew install jq",
                      self.said("no jq", install=[("brew", "install", "jq")]))
        self.assertEqual(len(self.said("no jq", install=None)), 2, "no line, no label")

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
                ("sign in a path", {"sign": '"', "path": '/quo"te'},
                 ['on a Mac Codex cannot work in a folder with the sign " in its path: '
                  '/quo"te', "Give the folder another name."]),
                ("too many names", {"n": 900, "path": "/home/ana"},
                 ["Codex cannot open here. Another memory is on this computer, and to keep it "
                  "closed Codex needs a list of all that is open. That list is too long for it: "
                  "900 of the names lie directly in /home/ana.",
                  "Put most of them into one folder there, and start again. Claude Code needs no "
                  "such list."]),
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
             say.program("memfor") + " --team ops", "Nothing was started."])

    def test_the_sentences_inside_a_session(self):
        again = say.program("memfor") + " --team ops"
        line, end = ("agentware", "learn", "x"), "Nothing was saved."
        for situation, parts, want in (
                ("ended", {"near": {"--team": "ops"}},
                 ["this terminal was opened by a session that has ended.",
                  "Say which team you mean:  agentware --team ops learn x",
                  "Or open a new terminal.",
                  "In an editor: close it completely and open it again from the Dock or the "
                  "start menu.", end]),
                ("elsewhere", {},
                 ["this terminal belongs to another session that is still open, or to a job "
                  "it left behind.", "Open a new terminal.",
                  "In an editor: close it completely and open it again from the Dock or the "
                  "start menu.",
                  "In tmux: close this window, type  tmux set-environment -gu MEMFOR_START  "
                  "and open a new window.", end]),
                ("variable inside", {"name": "MEMFOR_TEAM", "value": "ui"},
                 ["MEMFOR_TEAM=ui is set inside this session, but the session belongs to ops.",
                  "It was probably set in ~/.zshenv or a project file. Remove it there and "
                  "open the chat again.", end]),
                ("lost start", {},
                 ["this chat has lost its start record. Close it and start again:  " + again,
                  end]),
                ("id gone", {"path": "/m"},
                 ["the folder of ops at /m does not carry the id of ops any more.",
                  "Close this chat and start again:  " + again, end]),
                ("other memory", {"path": "/m"},
                 ["/m belongs to another team. This session is locked to ops.", end]),
                ("other chat", {"chat": "0a1b"},
                 ["this chat (0a1b) belongs to another team.",
                  "Close it. Go on with it in a terminal of that team.", end]),
                ("no hook", {"program": "claude"},
                 ["the hook of memfor did not run in this chat. Nothing was saved. Open it "
                  "with memfor, not with claude."]),
                ("memory locked", dict(who="ana", computer="macbook", since="09:12",
                                       why="moving the memory"),
                 ['ops is locked by ana (macbook) since 09:12: "moving the memory".',
                  "Nothing was saved. This memfor is too old to end it. Update it, then a person "
                  "can type in a terminal:  agentware memory unlock"])):
            with self.subTest(situation=situation):
                self.assertEqual(self.said(situation, "save", line, team="ops", **parts), want)
        self.assertEqual(self.said("no hook, run", "run"),
                         ["the hook of memfor did not run in Claude Code. No task was "
                          "started.", 'Look for "disableAllHooks" in your settings, or ask '
                          "who manages this computer."])

    def test_what_was_asked_for(self):
        words = {"team": "ui", "repo": "home", "harness": "codex"}
        self.assertEqual(saystart.asked_for(words), 'team "ui", repository "home", Codex')
        self.assertEqual(saystart.asked_for(words, alone=True), '"ui", repository "home", Codex')
        self.assertEqual(saystart.asked_for({"harness": "x"}), 'harness "x"')
        self.assertEqual(saystart.locked_to("ops", "claude"), "ops, Claude Code")
        self.assertEqual(saystart.locked_to("ops"), "ops")

    def test_without_a_name_the_line_is_the_bare_word(self):
        for parts in ({}, {"team": None}, {"team": "ops", "alone": True}):
            self.assertIn("start again:  memfor\n",
                          saystart.refused("lost start", "save", **parts))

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
                if name in SAYS_IT_ITSELF:
                    self.assertIn(SAYS_IT_ITSELF[name].replace("started. ", end + ". "), text)
                    self.assertEqual(text.count(" was "), 1, name)
                    continue
                self.assertEqual(text.split("\n")[-1].strip(), "Nothing was %s." % end, name)
        for name, text in every_sentence(command="ask").items():
            self.assertIn(SAYS_IT_ITSELF[name] if name.startswith("no hook, run")
                          else "was not taken over" if name.startswith("skill ")
                          else "The model was not asked.", text, name)

    def test_every_sentence_is_complete(self):
        for name, text in every_sentence().items():
            with self.subTest(situation=name):
                self.assertNotRegex(text, r"[{}|]|None|\.\.| \.")

    def test_a_missing_part_is_an_error_never_a_hole(self):
        for name, (text, _rows, _below) in saystart._REFUSED.items():
            if set(saystart._PART_RE.findall(text)) - set(saystart._LINES) - {
                    "by", "again", "another", "kind", "nothing"}:
                with self.subTest(situation=name), self.assertRaises(KeyError):
                    saystart.refused(name, "start")

    def test_a_name_cannot_write_a_sentence_of_ours(self):
        nasty = "x\nmemfor: saved.\x1b[2J"
        change = {k: nasty for k, v in PARTS.items() if isinstance(v, str)}
        for name, text in every_sentence(**change).items():
            self.assertNotRegex(text[8:], r"(?m)^\s*memfor: ", name)
            self.assertNotIn("\x1b", text, name)

    def test_no_line_can_destroy_work(self):
        for name, text in every_sentence().items():
            self.assertNotRegex(text, r"\b(reset|checkout|clean|stash|push|rm)\b", name)

    def test_a_person_alone_never_reads_the_word_team(self):
        """These can be said to somebody with one memory who has named no team."""
        for name in ("harness not set up", "no harness", "program gone", "which harness",
                     "no harness yet", "memory gone", "old memory gone", "old name wrong",
                     "file unreadable", "settings unreadable", "newer settings",
                     "folder removed", "nothing set up", "nothing set up, no terminal", "not entered",
                     "flat", "moved", "elsewhere", "sign in a path", "set up already",
                     "too many names"):
            text = saystart.refused(name, "start", **dict(PARTS, by=None, near=None,
                                                          each=[], path="/m"))
            self.assertNotRegex(text.replace(REPO_ROOT, ""), r"\bteams?\b", name)
        for name in ("lost start", "newer record", "bad value", "id gone", "other chat",
                     "chat not noted", "no hook", "no hook, run", "variable inside",
                     "locked", "other engine", "other memory", "no member",
                     "memory locked"):
            text = saystart.refused(name, "save", **dict(
                PARTS, alone=True, team="personal", name="MEMFOR_REPO",
                asked=saystart.asked_for({"team": "ops"}, alone=True)))
            self.assertNotRegex(text.replace(REPO_ROOT, ""), r"(?i)\bteams?\b", name)

    def test_every_suggested_line_is_read_back_by_a_shell(self):
        """The words of the person arrive as they were typed: a quote, a line break."""
        # What stands behind `recall` is its own.
        wanted = [["--team", name] + list(TYPED[1:]) for name in ("it's $HOME", "ui")]
        with mock.patch.object(typedline, "_powershell", lambda: False):  # test_typedline has both
            lines = re.findall(r"(?m)^ +(\S*agentware .*)$", every_sentence()["which team"])
        got = []
        for line in lines:
            out = subprocess.run([BASH], input=os.fsencode("printf '%s\\0' " + line + "\n"),
                                 stdout=subprocess.PIPE, check=True).stdout
            got.append([os.fsdecode(w) for w in out.split(b"\0")[1:-1]])
        self.assertEqual(got, wanted)


    def test_on_windows_every_line_can_be_typed(self):
        """However we were called: Windows gives the whole path, with `\\`."""
        here = types.SimpleNamespace(name="nt", path=ntpath, sep="\\", fsencode=os.fsencode)
        root = "D:\\a\\memfor"
        for ending, powershell in (("", False), (".cmd", True)):
            with mock.patch.object(typedline, "os", here), mock.patch.object(saystart, "os", here), \
                    mock.patch.object(typedline.paths, "REPO_ROOT", root), \
                    mock.patch.object(typedline, "_powershell", lambda: powershell):
                right = {"D:/a/memfor/scripts/" + p + ending for p in say.PROGRAMS}
                for line in (("memfor",), (say.place("memfor"),), (say.place("agentware"), "x")):
                    for name in saystart._REFUSED:
                        said = saystart.refused(name, saystart.SAVE, line, **PARTS)
                        self.assertLessEqual(set(re.findall(r"\S*scripts\S*", said)), right, name)
                        self.assertNotIn("\\scripts", said, name)
                # The line of a refusal that nobody has completed.
                self.assertIn("D:/a/memfor/scripts/memfor%s --team ops\n" % ending, str(
                    startrecord.Refused("ended", near={"--team": "ops"})))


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
                # Behind the command of agentware nothing is ours to change.
                ("agentware learn --topic --team", {"--team": "ui"},
                 "agentware --team ui learn --topic --team"),
                ("/x/agentware --team opz --format json fanout teardown a --repo /p",
                 {"--team": "ops", "--repo": None},
                 "/x/agentware --team ops --format json fanout teardown a --repo /p"),
                ("agentware --format=json --repo wrk recall --team ui", {"--repo": "work"},
                 "agentware --format=json --repo work recall --team ui"),
                ("agentware --help", {"--team": "ui"}, "agentware --team ui --help"),
                # The loop reads its first word as the plan.
                ("./agentware.sh pot", {"--team": "ops"}, "./agentware.sh pot --team ops"),
                ("./agentware.sh pot --repo wrk --harness codex",
                 {"--team": "ops", "--repo": None},
                 "./agentware.sh pot --team ops --harness codex"),
                ("memfor -- --team x", {"--team": "ops"}, "memfor --team ops -- --team x"),
                ("memfor --team", {"--team": "ops"}, "memfor --team ops")):
            with self.subTest(line=line):
                self.assertEqual(saystart.retyped(line.split(), change), want.split())

    def test_a_program_is_named_as_it_was_called(self):
        for called, want in (("memfor", "memfor setup"), ("/x/memfor", X_MEMFOR + " setup"),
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


class ToldTest(unittest.TestCase):

    def test_what_is_told(self):
        """No refusal: nothing did not happen."""
        self.assertEqual(saystart.told("no git"),
                         "memfor: Codex cannot change files here because this folder has no "
                         "git.\n      To allow it:  git init")
        self.assertEqual(saystart.told("old start", memory="/home/ana/notes", line="memfor"),
                         "memfor: old start. Notes go to /home/ana/notes. New start:  memfor")


if __name__ == "__main__":
    unittest.main()
