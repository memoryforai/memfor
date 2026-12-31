"""Owning unit file for `agentware_lib.core.placewords` (R-MOD-06).

The list of options and free words comes from the parser. Each stands once in PLACES or
in NO_PLACE, so a new one that nobody has thought about turns the first test red. Then
every place is tried with another team, another repository and the old memory, by its
path, over `..` and through a link; and with an ordinary folder, which goes through.
"""

from tests.unit.core import _whichteam_cases as cases
from tests.unit.core._session_support import Session
from tests.unit.core._whichteam_support import WorldTestCase, bare, startrecord

import argparse
import functools
import os
import subprocess
import unittest
from unittest import mock

import agentware_lib.cli as cli
import agentware_lib.core.config.sessionplace as sessionplace
import agentware_lib.core.livingprocs as livingprocs
import agentware_lib.core.placewords as placewords
import agentware_lib.core.startrecord as record

#: Words that name no place: an id, a team, a number, a branch, a text that is written
#: into a note, a word that is looked for. "*": of every command.
NO_PLACE = {
    "*": "--as-of --author --base --category --concurrency --deadline --feature --gate "
         "--handle --host --id --integration-branch --kb-base --node-timeout --now --reason "
         "--session --since --summary --tags --tolerance --top-k --topic --title --team",
    "": "--repo",
    "audit": "--max-age-days",
    "bench lint": "--min-coverage",
    "bench swe": "--arms --seeds",
    "dashboard": "--port",
    "decide": "--choice --options --rationale --reversible",
    "dream": "--steps",
    "eval": "--acr-alpha --acr-margin --limit",
    "fleet-emit": "--iterations-used --max --outcome --promise-status --steering-sha "
                  "--tasks-done --tasks-total --ts",
    "index add": "--created --last-verified",
    "ingest": "--only",
    "kb-git aside": "--done",
    "kb-git branch": "<name>",
    "kb-git commit": "--message --tag",
    "kb-git push": "--max-retries",
    "learn": "--content --source",
    "metrics": "--context-window --day",
    "plan add-task": "--verify <description>",
    "plan new": "--context --evidence --generated-by --max-iterations --target --trigger",
    "plan set-state": "--superseded-by",
    "plan set-status": "<number>",
    "prefer approve": "<id>",
    "prefer capture": "--from-workorder --key --project <text>",
    "prefer digest": "--project",
    "prefer forget": "<id>",
    "prefer mine": "--max-sessions",
    "prefer reject": "<id>",
    "prefer scan-queue": "--sid",
    "prefer seed-cursor": "--sid",
    "query": "--depends-on --depth --impact --relates --tag",
    "recall": "--token-budget <query>",
    "register-install": "--day",
    "relate": "--blocks --depends-on --relates-to --supersedes <subject>",
    "remediate": "--diff-range",
    "review": "--diff-range",
    "review-report": "--outcome",
    "scaffold new": "--name --task --verb",
    "skill promote": "--reviewed-by <slug>",
    "skill propose": "--body --ref --run --slug --worklog-line",
    "skill search": "<query>",
    "skill sync": "--approve --reject --uninstall",
    "skill validate": "--name",
    "team create": "--name --repo <team_name>",
    "team register": "--name --repo <team_name>",
    "trust pin": "--comment --principal --valid-after --valid-before",
    "trust rotate": "--comment --principal --valid-after --valid-before",
}


def words_of(parser, command=()):
    """(command, action, its parser) of each option and free word that takes a value of
    one's own."""
    for action in parser._actions:
        if isinstance(action, argparse._SubParsersAction):
            for name, child in action.choices.items():
                yield from words_of(child, command + (name,))
        elif action.nargs != 0 and not action.choices \
                and "--args-file" not in action.option_strings:
            yield command, action, parser


class TableTest(unittest.TestCase):

    def test_every_word_that_takes_a_value_is_marked_once(self):
        known, seen = set(), set()
        for command, action, _parser in words_of(cli.build_parser()):
            label = placewords.label(command, action)
            words = NO_PLACE["*"].split() + NO_PLACE.get(" ".join(command), "").split()
            if command[:1] == ("config",) and label.startswith("config --set-"):
                words.append(label.split()[-1])   # refused in a session, see below
            with self.subTest(word=label):
                self.assertEqual((label in placewords.PLACES) + words.count(label.split()[-1]),
                                 1, "Does it name a file or a folder? Then it needs a row in "
                                    "PLACES, else one in NO_PLACE.")
            seen.add(label)
            known.add(" ".join(command))
        self.assertEqual(set(placewords.PLACES) - seen, set(), "rows without a word")
        self.assertEqual(set(NO_PLACE) - known - {"*"}, set(), "rows without a command")


class PlacesTest(WorldTestCase):

    def setUp(self):
        super().setUp()
        self.build("memories", "work", "client", flat=self.folder("flat"))
        self.shop = self.folder("shop")
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(self.shop)
        self.parser = cli.build_parser()
        # Thousands of questions, and none of them is about who lives: one look is enough.
        once = mock.patch.object(livingprocs, "processes", functools.cache(livingprocs.processes))
        once.start()
        self.addCleanup(once.stop)

    def ask(self, command, action, parser, word):
        """What is said about this one word on a line of that command."""
        given = argparse.Namespace()
        above = self.parser
        for name in command:
            below = next(a for a in above._actions
                         if isinstance(a, argparse._SubParsersAction))
            setattr(given, below.dest, name)
            above = below.choices[name]
        setattr(given, action.dest, [word] if action.nargs in ("+", "*") else word)
        try:
            return placewords.ask(self.parser, given)
        except record.Refused as refused:
            return refused.situation

    def places(self):
        for command, action, parser in words_of(self.parser):
            label = placewords.label(command, action)
            if label in placewords.PLACES:
                yield label, (command, action, parser), placewords.PLACES[label]

    def folders(self, base, target):
        """The words with which this place can be named."""
        ops = os.path.join(self.tmp, "work", "teams", "ops")
        here = os.path.join(ops, *base) if isinstance(base, tuple) else os.getcwd()
        yield target
        yield os.path.relpath(target, here)
        yield os.path.join("x", "..", os.path.relpath(target, here))

    def test_no_word_leads_into_another_memory(self):
        inside = self.session(cases.ALIVE)
        other = [os.path.join(self.tmp, *parts) for parts in (
            ("work", "teams", "ui"), ("work", "teams", "ui", "work", "not-there-yet"),
            ("memories", "teams", "personal"), ("client", "teams", "ui"), ("flat",))]
        for folder in other[:1] + other[2:]:
            self.assertTrue(os.path.isdir(folder), folder)
        before = self.everything()
        with mock.patch.dict(os.environ, inside):
            for label, word, base in self.places():
                for number, target in enumerate(other):
                    for path in list(self.folders(base, target))[:None if not number else 1]:
                        with self.subTest(word=label, path=path):
                            self.assertEqual(self.ask(*word, path), "other memory")
        self.assertEqual(self.everything(), before)

    def test_nor_through_a_link(self):
        ui = os.path.join(self.tmp, "work", "teams", "ui")
        link = os.path.join(self.shop, "docs")
        if os.name == "nt":  # a junction needs no rights, and git and people make them
            subprocess.run(["cmd", "/c", "mklink", "/J", link, ui], check=True,
                           stdout=subprocess.DEVNULL)
        else:
            os.symlink(ui, link)
        with mock.patch.dict(os.environ, self.session(cases.ALIVE)):
            for label, word, _base in self.places():
                with self.subTest(word=label):
                    self.assertEqual(self.ask(*word, os.path.join(link, "x.md")),
                                     "other memory")

    def test_an_ordinary_folder_and_the_own_memory_go_through(self):
        inside = self.session(cases.ALIVE)
        ops = os.path.join(self.tmp, "work", "teams", "ops")
        shared = os.path.join(self.tmp, "work", "shared")
        with mock.patch.dict(os.environ, inside):
            for label, word, base in self.places():
                # What a command takes for its memory is no folder of a project.
                shop = None if base in (placewords.HERE, placewords.GIT) else \
                    "plan outside" if base == placewords.WORK else "outside my memory"
                x = shop if base is placewords.CLONE else None      # from where we stand
                for path, want in ((self.shop, shop), (os.path.join(self.shop, "x.md"), shop),
                                   ("x", x), (ops, None), (shared, None),
                                   (os.path.join(ops, "work", "x", "plan.md"), None)):
                    with self.subTest(word=label, path=path):
                        self.assertEqual(self.ask(*word, path), want)
                with self.subTest(word=label, path="the repository"):
                    said = self.ask(*word, os.path.join(self.tmp, "work"))
                    self.assertEqual(said, None if base in (
                        placewords.GIT, placewords.CLONE) else "other memory")

    def test_the_home_folder_is_meant_as_the_command_takes_it(self):
        ui = os.path.join(self.tmp, "work", "teams", "ui")
        path = os.path.join("~", os.path.relpath(ui, os.path.realpath(os.path.expanduser("~"))))
        with mock.patch.dict(os.environ, self.session(cases.ALIVE)):
            for label, word, base in self.places():
                with self.subTest(word=label):
                    self.assertEqual(self.ask(*word, path), "other memory")
                    if base is placewords.CLONE:
                        self.assertIsNone(self.ask(*word, os.path.join(
                            os.path.dirname(path), "ops")), "the own one, with its ~")

    def test_a_plain_terminal_names_what_it_likes(self):
        ui = os.path.join(self.tmp, "work", "teams", "ui")
        with mock.patch.dict(os.environ, {"MEMFOR_TEAM": "ops"}):
            for label, word, _base in self.places():
                with self.subTest(word=label):
                    self.assertIsNone(self.ask(*word, ui))

    def test_a_program_that_has_lost_its_session_does_not(self):
        chat = Session(self)
        self.session(cases.ALIVE, pid=chat.pid)
        said = chat.run("""
import agentware_lib.cli as cli
for words in (["whereami", "--dir", %r], ["plan", "lint", "--path", %r],
              ["whereami"], ["skill", "roster-injectable", %r]):
    print("code", cli.main(words))
""" % ((os.path.join(self.tmp, "work", "teams", "ui"),) * 3))
        self.assertEqual(said.count("code 125"), 4, said)
        self.assertEqual(said.count("lost its start record"), 4, said)

    def test_a_session_changes_no_settings_of_the_computer(self):
        words = [(command, action, parser) for command, action, parser in words_of(self.parser)
                 if command == ("config",) and action.option_strings[-1].startswith("--set-")]
        self.assertGreater(len(words), 20)
        for env, want in ((self.session(cases.ALIVE), "settings inside"),
                          ({"MEMFOR_TEAM": "ops"}, None)):
            if want is None:
                self.new_terminal()
            with mock.patch.dict(os.environ, env):
                for word in words:
                    with self.subTest(word=word[1].dest, inside=bool(want)):
                        self.assertEqual(self.ask(*word, "x"), want)

    def test_the_sentence_for_a_place_that_is_no_memory(self):
        """It is not said to belong to another team, and it ends as the command does."""
        ops = os.path.join(self.tmp, "work", "teams", "ops")
        note = os.path.join(self.shop, "a.md")
        for words, want in (
                (["query", "--path", note], "memfor: %s is not in the memory of this session, "
                 "%s.\n      Nothing was read." % (note, ops)),
                (["plan", "new", "../../../../shop/a", "--title", "t"],
                 'memfor: "../../../../shop/a" is no name of a plan: it leads out of the folder '
                 "of the plans.\n      Nothing was saved.")):
            with mock.patch.dict(os.environ, self.session(cases.ALIVE)), \
                    sessionplace.Command(writes=words[0] == "plan"), \
                    self.assertRaises(record.Refused) as got:
                placewords.ask(self.parser, self.parser.parse_args(words))
            self.assertEqual(bare(got.exception), want)

    def test_the_sentence(self):
        with mock.patch.dict(os.environ, self.session(cases.ALIVE)):
            args = self.parser.parse_args(["config", "--set-push", "0"])
            with self.assertRaises(record.Refused) as got:
                placewords.ask(self.parser, args)
        self.assertEqual(bare(got.exception), (
            "memfor: `config --set-push` changes the settings of this computer, and a session "
            "cannot do that.\n      Type the line in a terminal of your own.\n"
            "      Nothing was saved."))


if __name__ == "__main__":
    unittest.main()
