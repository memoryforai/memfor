"""Owning unit file for `agentware_lib.core.cmdline` (R-MOD-06).

The file of `--args-file` is a real one in a temporary folder of the test, and the
teams are real folders. The whole way, from the typed line to the note, is in
`tests/integration/test_start.py`.
"""

from tests import _no_lock_rows as rows
from tests._paths import CAN_SYMLINK
from tests.unit.core import _whichteam_cases as cases
from tests.unit.core._whichteam_support import WorldTestCase, startrecord

import argparse
import contextlib
import io
import json
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

import agentware_lib.cli as cli  # noqa: E402
import agentware_lib.core.cmdline as cmdline  # noqa: E402
import agentware_lib.core.config as config  # noqa: E402
import agentware_lib.core.config.mysettings as mysettings  # noqa: E402
import agentware_lib.core.say as say  # noqa: E402
from agentware_lib.features import migratecmd  # noqa: E402

#: A program of ours that was called with its folder, as a line for the person names it.
X_AGENTWARE = say.suggest(["/x/agentware"], elsewhere=False)
#: What PowerShell, `cmd` and a `.cmd` file change or cut off.
TEXT = 'one "two"\nthree %PATH% & \'four\' ^ | > `five` $HOME\n\u00fcber \u4e2d \U0001f600\\'


def every_parser(parser=None, words=()):
    """(the words of the command, its parser) for the root and all below it."""
    parser = parser or cli.build_parser()
    yield words, parser
    for action in parser._actions:
        if isinstance(action, argparse._SubParsersAction):
            for name, below in action.choices.items():
                yield from every_parser(below, words + (name,))


class ThroughCmdTest(unittest.TestCase):
    """What scripts/agentware.cmd hands over: a part of it can be lost, and nobody sees it."""

    def setUp(self):
        how = mock.patch.dict(sys._xoptions, memfor="cmd")
        how.start()
        self.addCleanup(how.stop)
        fd, self.path = tempfile.mkstemp(prefix="memfor-args-", suffix=".json")
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(["--content", TEXT], f)
        self.addCleanup(os.unlink, self.path)

    def test_a_text_comes_from_a_file(self):
        given = [cmdline.ARGS_FILE, self.path]
        for front in (["learn"], ["decide"], ["relate"], ["prefer", "capture"],
                      ["--team", "learn", "--repo=x", "learn"]):
            for file in (given, ["=".join(given)]):
                self.assertEqual(cmdline.Line(front + file).words(),
                                 front + ["--content", TEXT])
            for words in (["--content", "a"], ["--content", "a"] + given,
                          given + ["--content", "a"], ["=".join(given), "a"],
                          ["--"] + given, []):
                with self.subTest(front=front, words=words), \
                        self.assertRaises(startrecord.Refused) as said:
                    cmdline.Line(front + words).words()
                self.assertEqual(said.exception.situation, "text through cmd")
        self.assertIn(say.suggest("agentware --team learn --repo=x learn --args-file FILE"
                                  .split()),
                      str(said.exception))
        self.assertIn("Nothing was saved.", str(said.exception))

    def test_all_else_goes_on(self):
        for words in (["learn", "--help"], ["prefer", "list", "--project", "x"], ["prefer"],
                      ["recall", "a b"], ["--team", "learn", "kb-git", "push"], []):
            self.assertEqual(cmdline.Line(words).words(), words)
        sys._xoptions.clear()       # started in any other way every word arrives
        self.assertEqual(cmdline.Line(["learn", "a"]).words(), ["learn", "a"])

    def test_the_two_files(self):
        """What they do is tried on Windows; here what every change of them has to keep."""
        texts = []
        for name in ("agentware", "memfor"):
            with open(say.place(name) + ".cmd", encoding="ascii") as f:
                texts.append(f.read().replace(name, "NAME"))
        # The one word that is not the name of the program.
        self.assertEqual(texts[0], texts[1].replace("NAME=cmd", "memfor=cmd").replace(
            '=NAME"', '=memfor"'))
        lines = texts[0].splitlines()
        self.assertTrue(all(line.startswith("@") for line in lines))
        self.assertIn("NoDefaultCurrentDirectoryInExePath", lines[1])
        self.assertTrue(lines[-1].endswith('-X memfor=cmd "%~dp0NAME" %*'))
        self.assertEqual(texts[0].count("%*"), 1)


class ParserTest(unittest.TestCase):

    def test_no_short_options_anywhere(self):
        """R11. Every option of every command, one letter shorter."""
        tried = 0
        for words, parser in every_parser():
            longs = [o for a in parser._actions for o in a.option_strings
                     if o.startswith("--")]
            for action in parser._actions + parser._mutually_exclusive_groups:
                action.required = False
            for option in longs:
                short = option[:-1]
                if short in longs or short == "--":
                    continue
                with self.subTest(command=" ".join(words), short=short), \
                        contextlib.redirect_stderr(io.StringIO()):
                    _, left = parser.parse_known_args([short])
                    self.assertEqual(left, [short])
                tried += 1
        self.assertGreater(tried, 400)

    def test_every_command_takes_a_file_of_words(self):
        """The one place in which every option of every command is listed is the parser."""
        for words, parser in every_parser():
            found = [a for a in parser._actions if cmdline.ARGS_FILE in a.option_strings]
            self.assertEqual(len(found), 1, words)
            self.assertEqual(found[0].help == argparse.SUPPRESS, bool(words),
                             "one line in the first help is enough")
            with contextlib.redirect_stderr(io.StringIO()) as said, \
                    self.assertRaises(SystemExit):
                found[0](parser, None, "x")
            self.assertIn("cannot stand here", said.getvalue())

    def test_the_team_stands_before_the_command(self):
        parse = cli.build_parser().parse_args
        args = parse(["--team", "x", "--team=ops", "--repo", "work", "recall", "q",
                      "--team", "ui"])
        self.assertEqual((args.chosen_team, args.chosen_repo, args.team),
                         ("ops", "work", "ui"), "the last one counts; recall has its own")
        self.assertIsNone(parse(["recall", "q"]).chosen_team)
        for line in (["learn", "--team", "ops"], ["--team"], ["--te", "ops", "recall", "q"]):
            with self.subTest(line=line), self.assertRaises(SystemExit) as got, \
                    contextlib.redirect_stderr(io.StringIO()):
                parse(line)
            self.assertEqual(got.exception.code, 2, "as every wrong line of today")


class CalledTest(unittest.TestCase):

    def test_our_program_as_it_was_typed(self):
        for first, want in (("/x/memfor", "/x/memfor"), ("/x/memfor.cmd", "/x/memfor.cmd"),
                            ("/x/agentware", "memfor"), ("-c", "memfor"), ("", "memfor")):
            with mock.patch.object(sys, "argv", [first]):
                self.assertEqual(cmdline.called("memfor"), want)


class NoteTest(unittest.TestCase):

    #: Write into a memory, and are not in the one table of the commands that save.
    NOT_IN_THE_TABLE = {
        "skill propose", "skill promote", "bench redact", "eval", "review", "init",
        "attach", "migrate", "fanout merge-policy"}
    #: In the table, and no note of one team.
    NO_NOTE = {"dream", "checkup", "fleet-emit", "team create", "team register",
               "kb-git pull"}

    def test_which_commands_take_a_note(self):
        """Asked of the table that lists every command and what it changes."""
        parser, writers = cli.build_parser(), migratecmd._kb_writer_funcs()
        wrong = []
        for row in rows.ROWS:
            if row.command == "scaffold new":  # its line there has no number of a task
                continue
            want = row.kind != rows.FREE and \
                row.command not in self.NOT_IN_THE_TABLE | self.NO_NOTE
            if cmdline.takes_a_note(parser.parse_args(row.argv), writers) != want:
                wrong.append((row.command, want))
        self.assertEqual(wrong, [])


class ArgsFileTest(WorldTestCase):

    def setUp(self):
        super().setUp()
        self.temporary = self.folder("tmp")
        patch = mock.patch.object(tempfile, "tempdir", self.temporary)
        patch.start()
        self.addCleanup(patch.stop)

    def file(self, words=("--topic", TEXT), name="memfor-args-1.json", folder=None):
        text = words if isinstance(words, str) else json.dumps(words)
        return self.write(os.path.join(folder or self.temporary, name), text)

    def test_the_words_stand_in_its_place(self):
        path = self.file()
        for typed, want in (
                (["learn", "--args-file", path, "--tags", "a"],
                 ["learn", "--topic", TEXT, "--tags", "a"]),
                (["learn", "--args-file=" + path], ["learn", "--topic", TEXT]),
                (["--args-file", path], ["--topic", TEXT]),
                (["x", "--", "--args-file", path], ["x", "--", "--args-file", path])):
            self.assertEqual(cmdline.Line(typed).words(), want)
        # As an editor on Windows writes it, and with signs as numbers.
        with open(path, "wb") as f:
            f.write(b"\xef\xbb\xbf" + json.dumps([TEXT], ensure_ascii=False).encode())
        self.assertEqual(cmdline.Line(["--args-file", path]).words(), [TEXT])
        self.assertEqual(cmdline.Line(["--args-file", self.file([])]).words(), [])

    def test_it_goes_after_a_success_and_only_then(self):
        for code, stays in ((0, False), (None, False), (1, True), (125, True)):
            path = self.file()
            line = cmdline.Line(["--args-file", path])
            line.words()
            self.assertEqual(line.done(code), code)
            self.assertEqual(os.path.exists(path), stays, code)
        line = cmdline.Line(["--args-file", path])
        line.words()
        os.replace(self.file(["the next one"], "memfor-args-2.json"), path)
        line.done(0)
        self.assertTrue(os.path.exists(path), "another file under the same name")
        self.assertEqual(cmdline.Line(["learn"]).done(0), 0)

    def refused(self, typed, *want):
        before = self.everything()
        with self.assertRaises(startrecord.Refused) as got:
            cmdline.Line(typed).words()
        for text in want + ("Nothing was saved.",):
            self.assertIn(text, str(got.exception))
        self.assertEqual(self.everything(), before, "it is never changed or deleted")

    def test_any_other_file_is_refused_and_stays(self):
        own, gone = "memfor-args-1.json", os.path.join(self.temporary, "memfor-args-no.json")
        with self.assertRaises(FileNotFoundError) as missing:
            os.lstat(gone)      # each system has its own words for it
        for path, want in (
                (self.file(name="notes.json"), "its name is not"),
                (self.file(name="memfor-args-1.txt"), "its name is not"),
                (self.file(folder=self.folder("shop"), name=own), "it does not lie in"),
                (self.file(folder=self.folder("tmp", "below"), name=own),
                 "it does not lie in"),
                (gone, missing.exception.strerror),
                (self.folder("tmp", "memfor-args-folder.json"), "it is no ordinary file"),
                ("a\0b", "")):
            with self.subTest(path=path):
                self.refused(["learn", "--args-file", path], "cannot be used", want)
        if CAN_SYMLINK:
            link = os.path.join(self.temporary, "memfor-args-link.json")
            os.symlink(self.file(folder=self.folder("shop"), name=own), link)
            self.refused(["--args-file", link], "it is no ordinary file")
        if hasattr(os, "getuid"):
            with mock.patch.object(os, "getuid", lambda: os.geteuid() + 1):
                self.refused(["--args-file", self.file()], "it belongs to somebody else")

    def test_a_broken_file_is_refused_and_stays(self):
        for words, want in (
                ("", "Expecting value"), ('["a"', "Expecting"), ('{"a": "b"}', "no list of"),
                ('["a", 1]', "no list of texts"), ('["\\ud83d"]', "surrogates not allowed"),
                ('["a\\u0000b"]', "the sign 0"), ("[" * 100000, ""),
                (["--args-file", "x"], "a second file"), (["--args-file=x"], "a second file")):
            with self.subTest(words=words[:20]):
                self.refused(["learn", "--args-file", self.file(words)], "cannot be used", want)
        path = self.file()
        with open(path, "wb") as f:
            f.write(b'["\xfc"]')
        self.refused(["--args-file", path], "can't decode")

    def test_the_option_itself_is_wrong(self):
        path = self.file()
        for typed in (["learn", "--args-file"], ["learn", "--args-file="],
                      ["learn", "--args-file", "--", path]):
            self.refused(typed, "--args-file needs a file.")
        self.refused(["--args-file", path, "learn", "--args-file", path], "only once")


class SettleTest(WorldTestCase):

    def settle(self, line, env=None):
        """The variables with which this command goes on: those that settle() changed."""
        words = line.split()
        with mock.patch.dict(os.environ, env or {}), \
                mock.patch.object(sys, "argv", ["/x/agentware"]):
            before = dict(os.environ)
            args = cli.build_parser().parse_args(words)
            with cmdline.Line(words) as typed:
                typed.settle(args, migratecmd._kb_writer_funcs())
                now = dict(os.environ)
            self.assertEqual(dict(os.environ), before, "a server goes on after a command")
        self.args = args
        return {k: now.get(k) for k in set(now) | set(before) if now.get(k) != before.get(k)}

    def said(self, line, env=None):
        before = self.everything()
        with self.assertRaises(startrecord.Refused) as got:
            self.settle(line, env)
        self.assertEqual(self.everything(), before)
        return str(got.exception)

    def of(self, repository, team, me):
        root = os.path.join(self.tmp, repository)
        return {"AGENTWARE_KNOWLEDGE_DIR": os.path.join(root, "teams", team),
                "AGENTWARE_ORG_ROOT": root, "AGENTWARE_TEAM": team,
                "AGENTWARE_USER_HANDLE": me}

    LEARN = "learn --topic t --summary s --tags a --content c"

    def test_a_typed_team_is_handed_on(self):
        self.build("memories", "work", "client")
        ops = self.of("work", "ops", "a.miller")
        for line, want in (
                ("--team ops " + self.LEARN, ops), ("--team ops recall q", ops),
                ("--team work/ops query --tag a", ops),
                ("--team ops config --knowledge-dir-only", ops),
                ("--team ui --repo client recall q", self.of("client", "ui", "ana")),
                ("recall q", {}), ("query --tag a", {}), ("prefer digest", {})):
            with self.subTest(line=line):
                self.assertEqual(self.settle(line), want)
        self.assertEqual(self.settle("--team ops recall q", {
            "MEMFOR_TEAM": "personal", "MEMFOR_REPO": "client", "MEMFOR_HARNESS": "x"}),
            dict(ops, MEMFOR_TEAM=None, MEMFOR_REPO=None), "typed settles it")
        self.build("client", switches=self.folder("off"), default={})
        self.assertEqual(self.settle(self.LEARN), dict(
            self.of("client", "ui", "ana"), AGENTWARE_CONFIG_HOME=self.folder("off")))

    def test_the_list_of_skills_is_the_one_that_the_chats_read(self):
        """`skill sync` writes beside the settings, so it takes the folder of setup too.
        Its other words write no such list."""
        off = self.folder("off")
        self.build("client", switches=off, default={"team_id": "id-client-ui"})
        want = dict(self.of("client", "ui", "ana"), AGENTWARE_CONFIG_HOME=off)
        for line in ("skill sync", "skill sync --approve tidy", "skill sync --status-line"):
            self.assertEqual(self.settle(line), want, line)
        self.assertEqual(self.settle("skill search tidy"), {})
        os.remove(mysettings.path())
        self.assertEqual(self.settle("skill sync"), {}, "nothing is set up: as before")

    def test_what_was_switched_off_stays_off(self):
        """In this process too, which has looked for its config.env when it began."""
        off = self.folder("off")
        self.write(os.path.join(off, "config.env"), "AGENTWARE_KB_AUTOCOMMIT=0\n")
        self.build("memories", "work", switches=off)
        words = ["--team", "ops"] + self.LEARN.split()
        args = cli.build_parser().parse_args(words)
        before = config.HOME_CONFIG, config.CONFIG_PATHS
        self.assertEqual(config.resolve_kb_autocommit(), "1")
        for env, want in (({}, "0"), ({"AGENTWARE_CONFIG_HOME": self.folder("own")}, "1")):
            with mock.patch.dict(os.environ, env), cmdline.Line(words) as line:
                line.settle(args, migratecmd._kb_writer_funcs())
                self.assertEqual(config.resolve_kb_autocommit(), want, env)
                self.assertEqual(os.environ["AGENTWARE_CONFIG_HOME"],
                                 env.get("AGENTWARE_CONFIG_HOME", off))
            self.assertEqual((config.HOME_CONFIG, config.CONFIG_PATHS), before)

    def test_a_save_wants_to_hear_which_team(self):
        """M22, with the whole line again. Reading does not ask."""
        self.build("memories", "work")
        said = self.said(self.LEARN)
        for text in ("you have 3 teams. Say where this goes:", "Nothing was saved.",
                     X_AGENTWARE + " --team ops " + self.LEARN):
            self.assertIn(text, said)
        self.assertEqual(self.settle(self.LEARN, {"MEMFOR_TEAM": "ops"}),
                         dict(self.of("work", "ops", "a.miller"), MEMFOR_TEAM=None))
        old = os.path.join(self.tmp, "work", "teams", "ui")
        self.assertEqual(self.settle(self.LEARN, {"AGENTWARE_KNOWLEDGE_DIR": old}),
                         {k: v for k, v in self.of("work", "ui", "a.miller").items()
                          if k != "AGENTWARE_KNOWLEDGE_DIR"}, "a script goes on")
        self.build("memories", "work", default={}, flat=self.folder("notes"))
        self.assertEqual(self.settle(self.LEARN),
                         {"AGENTWARE_KNOWLEDGE_DIR": self.folder("notes")})

    def test_without_settings_nothing_changes(self):
        for line in (self.LEARN, "recall q", "recall q --team ui", "kb-git push"):
            self.assertEqual(self.settle(line), {})
            self.assertEqual(self.settle(line, {"AGENTWARE_KNOWLEDGE_DIR": "/nowhere"}), {})
            self.assertEqual(self.settle(line, {"MEMFOR_TEAM": " \t"}), {})
        self.assertEqual(self.args.chosen_team, None)
        self.assertIn("nothing is set up", self.said(self.LEARN, {"MEMFOR_TEAM": "\u00a0"}))
        self.assertIn("nothing is set up", self.said("--team ops recall q"))

    def test_a_name_that_is_no_name(self):
        self.build("memories", "work")
        for line in (["--team", "", "recall", "q"], ["--repo", " ", "recall", "q"]):
            args = cli.build_parser().parse_args(line)
            with self.assertRaises(startrecord.Refused) as got:
                cmdline.Line(line).settle(args, set())
            self.assertIn("%s needs a name." % line[0], str(got.exception))
        said = self.said("--team opz --format json fanout teardown a --repo /p")
        self.assertIn(X_AGENTWARE + " --team ops --format json fanout teardown a --repo /p", said)

    def test_recall_takes_only_the_team_of_its_session(self):
        self.build("memories", "work", "client")
        inside = self.session(cases.ALIVE)
        for name in ("ops", "work/ops"):
            self.assertEqual(self.settle("recall q --team " + name, inside), {})
            self.assertEqual(self.args.team, "ops", "the entries carry the folder's name")
        for line in ("recall --team ui -- --team", "recall --team=ui -- --team"):
            said = self.said(line, inside)
            self.assertIn("this session is locked to ops, Claude Code.", said)
            self.assertIn(" --team ui recall -- --team\n", said)
            self.assertIn("Nothing was read.", said)
        self.settle("recall q --team ui")
        self.assertEqual(self.args.team, "ui", "in a plain terminal as today")

    def test_a_session_knows_its_team(self):
        self.build("memories", "work", "client")
        inside = self.session(cases.ALIVE)
        self.assertEqual(self.settle(self.LEARN, inside), {})
        self.assertEqual(self.settle("--team ops " + self.LEARN, inside), {})
        self.assertIn("locked to ops", self.said("--team personal " + self.LEARN, inside))
        self.assertIn("locked to ops", self.said("--repo client team list", inside))
        ended = self.session(cases.ENDED)
        ended["CLAUDE_CODE_SESSION_ID"] = "0a1b2c3d-1111-4222-8333-444455556666"
        got = self.settle("--team personal " + self.LEARN, ended)
        self.assertEqual((got["MEMFOR_START"], got["CLAUDE_CODE_SESSION_ID"],
                          got["AGENTWARE_TEAM"]), (None, None, "personal"),
                         "a plain terminal now, also for the programs that it starts")

    def test_the_cases_of_the_model(self):
        self.build("memories")
        for name, line, code, wants in cases.LINES[27]:
            with self.subTest(case=name), contextlib.redirect_stderr(io.StringIO()) as said:
                try:
                    got = cli.main(line[1:])
                except SystemExit as end:
                    got = end.code
                self.assertEqual(got, code, said.getvalue())
                for want in wants:
                    self.assertIn(want, said.getvalue())

    def test_only_a_command_that_needs_the_memory_is_refused(self):
        """Every command is asked where the old settings lead. That question has no answer
        here, and a command that wants no memory must not end with it."""
        self.build("memories", "work", default={})
        for line, want in (("whereami", 0), ("recall q", 125)):
            with contextlib.redirect_stderr(io.StringIO()) as said, \
                    contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(cli.main(line.split()), want, said.getvalue())

    def test_a_new_team_goes_into_the_typed_repository(self):
        self.build("client")
        self.build("memories", "work")
        work_folder = os.path.join(self.tmp, "work")
        work = {"AGENTWARE_ORG_ROOT": work_folder, "AGENTWARE_USER_HANDLE": "a.miller"}
        for line in ("team create new", "team create new --repo work", "team list"):
            self.assertEqual(self.settle("--repo work " + line), work, line)
        self.assertIn('no repository "wrk"', self.said("--repo wrk team create new"))
        self.assertEqual(self.settle("team create new"), {}, "the command asks by itself")
        self.assertEqual(self.settle("--repo work team create new", {
            "AGENTWARE_KNOWLEDGE_DIR": "/elsewhere"}), dict(work, AGENTWARE_KNOWLEDGE_DIR=None))
        self.assertEqual(self.settle("--team ops team create new"), self.of(
            "work", "ops", "a.miller"), "beside a team of mine")
        # A folder that nobody has entered yet: so the line for a missing member names it.
        client = os.path.join(self.tmp, "client")
        self.assertEqual(self.settle("--repo %s team register new" % client),
                         {"AGENTWARE_ORG_ROOT": client})
        shutil.rmtree(work_folder)
        self.assertIn("is not at", self.said("--repo work team create new"))

    def test_two_repositories_in_one_line(self):
        self.build("memories", "work")
        said = self.said("--repo work team create new --repo memories")
        self.assertIn("--repo says work, --repo says memories. Say it once:", said)
        self.assertIn(X_AGENTWARE + " --repo memories team create new --repo memories", said)


if __name__ == "__main__":
    unittest.main()
