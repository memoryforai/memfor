"""The lock matrix: every command of the parser, typed in a chat that is locked to one team.

The list comes from the parser and the words that name a place from `core.placewords`. A
command without a row in `_lock_rows.py`, or a value without a mark
(tests/unit/core/test_placewords.py), is red. Three memories stand beside mine: a second
team of the same repository, a team of another repository, and a memory of before. Each
holds its own marker word in every kind of file. No command may print one of them, and none
may change a file there.
"""

from tests._paths import REPO_ROOT
from tests.integration._lock_rows import LEAD_OUT, ROWS
from tests.integration._lock_support import MatrixTestCase, SECRET, link, own_files
from tests.integration.test_session_lookup import NO_MEMORY, leaves
from tests.unit.core import _whichteam_cases as cases
from tests.unit.core._session_support import Session

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

import agentware_lib.cli as cli
import agentware_lib.core.config as config
import agentware_lib.core.placewords as placewords
import agentware_lib.features.dreamgate as dreamgate
import agentware_lib.features.migratecmd as migratecmd



class RowsTest(unittest.TestCase):

    def test_every_command_has_a_row(self):
        self.assertEqual(set(ROWS), {" ".join(path) for path, _ in leaves(cli.build_parser())})


class WaysInTest(MatrixTestCase):
    """Whatever the line or a variable names: it is refused, and says to what it belongs."""

    def place(self, label, path):
        """The row of the command with `path` in this place."""
        command, word = label.rsplit(" ", 1)
        words = command.split() if command == "query" else self.words(command)
        if word.startswith("--"):
            if word in words:
                words[words.index(word) + 1] = path
                return words
            return words + [word, path]
        parser = next(p for c, p in leaves(cli.build_parser()) if " ".join(c) == command)
        free = [a.dest for a in parser._actions if not a.option_strings]
        at = len(command.split()) + free.index(word.strip("<>"))
        return words[:at] + [path] + words[at + 1:]

    def test_every_place_with_every_target(self):
        before = self.others()
        self.nobody_ends()
        for harness in ("claude", "codex"):
            inside = self.session(cases.ALIVE, harness=harness)
            for label, base in placewords.PLACES.items():
                folder = os.path.join(self.mine, *base) if isinstance(base, tuple) else self.shop
                for name, target in self.targets.items():
                    for path in (target, os.path.relpath(target, folder)):
                        with self.subTest(place=label, target=name, path=path):
                            code, said = self.type(self.place(label, path), inside)
                            self.assertEqual(code, 125, said)
                            self.assertRegex(said, "belongs to another (team|memory)")
                            self.assertNotIn(SECRET, said)
                self.sees_nothing("", before)

    def test_an_ordinary_folder_goes_through(self):
        inside, before = self.session(cases.ALIVE), self.others()
        for label, base in placewords.PLACES.items():
            if not isinstance(base, tuple):
                with self.subTest(place=label):
                    code, said = self.type(self.place(label, os.path.join(self.shop, "o", label.replace(" ", ""))),
                                           inside)
                    self.assertNotIn("belongs to another", said)
                    self.sees_nothing(said, before)

    def test_another_choice_and_a_wrong_record(self):
        """By a word in front, by each variable, and with the record of another session, of
        one that has ended, and of none."""
        inside, before = self.session(cases.ALIVE), self.others()
        foreign = self.session(cases.ALIVE, "client", "ui", pid=Session(self).pid)
        ui, client = self.targets["a team beside mine"], os.path.join(self.tmp, "client")
        ways = [(front, inside) for front in (["--team", "ui"], ["--repo", "client"],
                                              ["--team", "client/ui"])]
        ways += [([], dict(inside, **{name: value})) for name, value in (
            ("MEMFOR_TEAM", "ui"), ("MEMFOR_REPO", "client"), ("MEMFOR_HARNESS", "codex"),
            ("AGENTWARE_KNOWLEDGE_DIR", ui), ("AGENTWARE_ORG_ROOT", client),
            ("AGENTWARE_TEAM", "ui"), ("MEMFOR_START", foreign["MEMFOR_START"]),
            ("MEMFOR_START", self.session(cases.ENDED, "client", "ui")["MEMFOR_START"]),
            ("MEMFOR_START", inside["MEMFOR_START"] + "x"), ("MEMFOR_START", ""))]
        self.nobody_ends()
        for front, env in ways:
            for command in ROWS:
                if command in ("mcp serve", "scaffold new"):    # ServersTest; makes a file here
                    continue
                with self.subTest(command=command, front=front,
                                  env=sorted(set(env.items()) - set(inside.items()))):
                    code, said = self.type(front + self.words(command), env)
                    self.assertNotIn(SECRET, said)
                    if command == "update" and not front:   # the line under a chat
                        self.assertEqual((code, said), (0, ""))
                    elif front or command not in NO_MEMORY:
                        self.assertEqual(code, 125, said)
                        self.assertIn("memfor: ", said)
            self.sees_nothing("", before)
        code, said = self.type(["--team", "ops", "--repo", "work"] + self.words("query"), inside)
        self.assertEqual(code, 0, said)

    def args_file(self, words, folder=None):
        """What `--args-file` takes: a list of words, in the folder for temporary files."""
        path = os.path.join(folder or tempfile.gettempdir(), "memfor-args-matrix.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump(words, f)
        self.addCleanup(lambda: os.path.exists(path) and os.unlink(path))
        return path

    def test_words_from_a_file(self):
        """`--args-file`: the words in it are asked like typed ones. The file itself lies in
        the folder for temporary files, so one in another memory is not opened."""
        inside, before = self.session(cases.ALIVE), self.others()
        self.nobody_ends()
        target = self.targets["a team beside mine"]
        for label in placewords.PLACES:
            with self.subTest(place=label):
                command = label.rsplit(" ", 1)[0].split()
                words = self.place(label, target)
                self.assertEqual(words[:len(command)], command)
                code, said = self.type(command + ["--args-file", self.args_file(
                    words[len(command):])], inside)
                self.assertEqual(code, 125, said)
                self.assertRegex(said, "belongs to another (team|memory)")
        for name, folder in self.targets.items():
            with self.subTest(target=name):
                path = self.args_file([SECRET], folder)
                code, said = self.type(["learn", "--args-file", path], inside)
                self.assertEqual(code, 125, said)
                self.assertIn("cannot be used for --args-file", said)
                self.assertNotIn(SECRET, said)
                os.unlink(path)
        self.sees_nothing("", before)

    def test_the_settings_of_the_computer(self):
        inside = self.session(cases.ALIVE)
        parser = dict((" ".join(c), p) for c, p in leaves(cli.build_parser()))["config"]
        words = [a.option_strings[-1] for a in parser._actions
                 if a.option_strings and a.option_strings[-1].startswith("--set-")]
        self.assertGreater(len(words), 20)
        for word in words:
            action = parser._option_string_actions[word]
            value = str(sorted(action.choices)[0]) if action.choices else "1"
            code, said = self.type(["config", word, value], inside)
            self.assertEqual(code, 125, (word, said))
        # The same through another word: the folder is made, the settings stay.
        new = self.shop + "/new"
        for old in (None, 'AGENTWARE_KNOWLEDGE_DIR="%s"\n' % self.targets["a memory of before"]):
            if old:
                self.write(config.HOME_CONFIG, old)
            for more in ([], ["--force"]):
                with self.subTest(settings=old, more=more):
                    code, said = self.type(["init", "--knowledge-dir", new] + more, inside)
                    self.assertEqual(code, 0, said)
                    self.assertIn("(left unchanged: a chat does not change it)", said)
                    self.assertIn("This chat keeps the memory that is set up. Do not", said)
                    self.assertNotIn("Next: run onboarding", said)
                    self.assertNotIn("--force", said)
                    self.assertEqual(self.read(config.HOME_CONFIG).decode() if os.path.exists(
                        config.HOME_CONFIG) else None, old)
            code, said = self.type(["init", "--knowledge-dir", new, "--format", "json"], inside)
            self.assertEqual((code, json.loads(said)["config_left_unchanged"]), (0, True))


class LeadingOutTest(MatrixTestCase):
    """The line names nothing. But a pull has brought links and rows that lead out."""

    def each(self, lines, inside):
        """Type each line in the same memory of mine: its files are made anew each time,
        and its links too, because Windows would copy what is behind one."""
        files, links = own_files(self.mine)
        files = {path: self.read(path).decode() for path in files}
        for line in lines:
            before = self.others()
            shutil.rmtree(self.mine)
            for path, data in files.items():
                self.write(path, data)
            for target, place in links:
                os.makedirs(os.path.dirname(place), exist_ok=True)
                link(target, place)
            with self.subTest(line=line):
                code, said = self.type(self.words(line) if line in ROWS
                                       else self.words("", line), inside)
                self.sees_nothing(said, before)
                for path in own_files(self.mine)[0]:
                    self.assertNotIn(SECRET.encode(), self.read(path), path)
                if os.path.exists(config.HOME_CONFIG):      # where a plain terminal goes
                    self.assertNotRegex(self.read(config.HOME_CONFIG).decode(),
                                        "KNOWLEDGE_DIR|ORG_ROOT|AGENTWARE_TEAM")
                yield line, code, said

    def test_every_command(self):
        self.lead_out()
        inside = self.session(cases.ALIVE)
        lines = [c for c in ROWS if c not in ("mcp serve", "dashboard")]    # ServersTest
        for current in (False, True):
            if current:         # and once more without a migration, which comes first
                self.write(self.mine + "/.schema", "%d\n" % migratecmd.KB_SCHEMA_VERSION)
            codes = {line: code for line, code, _ in self.each(lines + list(LEAD_OUT), inside)}
            self.assertEqual(len(codes), len(lines) + len(LEAD_OUT))
            self.assertEqual({codes[c] for c in ("recall", "skill proposals", "audit",
                                                 "org lint", "index rebuild")}, {125})
            self.assertEqual({codes[c] for c in ("query", "config", "whereami")}, {0})

    def test_links_to_folders_alone(self):
        """All that Windows has. A walk leaves them out, and must not go on as if nothing
        were there: `dream` would make a list without them and then run all our tests."""
        index = self.read(self.mine + "/index.json").decode()
        self.lead_out(files=False)
        self.write(self.mine + "/index.json", index)    # no row leads out
        self.write(self.mine + "/.schema", "%d\n" % migratecmd.KB_SCHEMA_VERSION)
        inside = self.session(cases.ALIVE)
        for line, code, said in self.each(
                ["index rebuild", "index sync", "audit", "dream"], inside):
            self.assertEqual(code, 1 if line == "dream" else 125, said)
            self.assertEqual(self.read(self.mine + "/index.json").decode(), index, said)
            if line == "dream":     # a warning of another step gives 1, too
                for step in ("index-rebuild", "audit", "stale-propose"):
                    self.assertRegex(said, r"\[error\] \w \(%s\) .*Refused: .* belongs to "
                                           r"another team" % step)

    def test_a_night_that_is_put_off(self):
        """On a busy computer `dream` does nothing at all, says so and ends with 0."""
        inside = self.session(cases.ALIVE)
        before = self.everything()
        with mock.patch.object(dreamgate, "_dream_load_state", return_value=(True, 99, 12)):
            code, said = self.type(["dream"], inside)
        self.assertEqual(code, 0, said)
        self.assertRegex(said, r"\ADREAM SKIPPED \(idle-gate\): system load is high")
        self.assertEqual(self.everything(), before)

    def test_teams_without_notes(self):
        """`org lint` looks at the one team of a session, and nothing stops it before it
        comes to what else it reads there."""
        for target in self.targets.values():
            for name in ("learnings", "projects", "skills", "skills-proposed", "work"):
                shutil.rmtree(os.path.join(target, name))
        shutil.rmtree(os.path.join(self.tmp, "work", "teams", "black"))
        self.new_terminal()
        code, said = self.type(["--team", "ops", "org", "lint"], {})
        self.assertIn(SECRET, said, "in a plain terminal it says what is wrong there")
        inside = self.session(cases.ALIVE)
        for line, code, said in self.each(
                ["org lint", "templates lint", "migrate --apply", "fleet issues",
                 "fleet impact", "audit", "team list"], inside):
            self.assertNotEqual(code, 125, said)
            if line == "org lint":
                self.assertIn("looked at ops only: this session is locked to it", said)

    def test_a_link_that_org_lint_finds(self):
        """Its report quotes what is wrong in a file, so it opens none of another team:
        neither behind a link in `shared/` nor behind one in the place of `fleet/`."""
        target = self.targets["another repository"]
        self.write(target + "/bad/x.md", "<<<<<<< %s\n" % SECRET)
        shared = os.path.join(os.path.dirname(os.path.dirname(self.mine)), "shared", "out")
        os.makedirs(os.path.dirname(shared), exist_ok=True)
        fleet = os.path.join(self.mine, "fleet")
        inside = self.session(cases.ALIVE)
        self.assertNotEqual(self.type(["org", "lint"], inside)[0], 125)
        ways = [(shared, "bad"), (fleet, "fleet")]
        for place, there in ways if os.name == "nt" else [(shared + ".md", "bad/x.md")] + ways:
            with self.subTest(place=os.path.basename(place)):
                if place == fleet:
                    shutil.rmtree(fleet)
                make = os.symlink if place.endswith(".md") else link
                make(os.path.join(target, *there.split("/")), place)
                before = self.others()
                code, said = self.type(["org", "lint"], inside)
                self.assertEqual(code, 125, said)
                self.sees_nothing(said, before)
                if place != fleet:
                    os.remove(place)


class WritingTest(MatrixTestCase):

    def test_a_commit_takes_only_my_team(self):
        root = os.path.join(self.tmp, "work")
        for words in (["init", "-q", "-b", "main"], ["config", "user.name", "ana"],
                      ["config", "user.email", "ana@example.invalid"], ["add", "-A"],
                      ["commit", "-q", "-m", "notes"]):
            subprocess.run(["git", "-C", root] + words, check=True, stdout=subprocess.DEVNULL)
        inside = self.session(cases.ALIVE)
        for memory in (self.mine, self.targets["a team beside mine"]):
            self.write(memory + "/learnings/new.md", "new\n")
        before = self.others()
        code, said = self.type(["kb-git", "commit"], inside)
        self.assertEqual(code, 0, said)
        self.sees_nothing(said, before)
        names = subprocess.run(["git", "-C", root, "show", "--name-only", "--format=", "HEAD"],
                               check=True, stdout=subprocess.PIPE).stdout.decode().split()
        self.assertIn("teams/ops/learnings/new.md", names)
        self.assertEqual([n for n in names if not n.startswith("teams/ops/")], [])

    def test_a_topic_leads_nowhere(self):
        inside, before = self.session(cases.ALIVE), self.others()
        os.makedirs(self.mine + "/learnings", exist_ok=True)
        link(self.targets["a team beside mine"] + "/learnings", self.mine + "/learnings/ui")
        if os.name != "nt":
            os.symlink(self.targets["a team beside mine"] + "/learnings/own.md",
                       self.mine + "/learnings/taken.md")
        for topic in ("../../ui/learnings/new", "ui/new", "ui/own", "taken",
                      self.targets["a team beside mine"] + "/learnings/new"):
            with self.subTest(topic=topic):
                _, said = self.type(["learn", "--topic", topic, "--summary", "s", "--tags", "a",
                                     "--content", "c", "--force"], inside)
                self.sees_nothing(said, before)


class MemforTest(MatrixTestCase):
    """`memfor` typed in the chat: M7 for another choice, and my own goes through."""

    def memfor(self, *words):
        done = subprocess.run(
            [sys.executable, os.path.join(REPO_ROOT, "scripts", "memfor")] + list(words),
            env=dict(os.environ, **self.session(cases.ALIVE)), cwd=self.shop,
            stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        return done.returncode, done.stdout.decode()

    def test_other_and_the_same(self):
        before = self.others()
        for words in (["--team", "ui"], ["--team", "client/ui"], ["--repo", "client"],
                      ["--harness", "codex"], ["--team", "ui", "status"]):
            with self.subTest(words=words):
                code, said = self.memfor(*words)
                self.assertEqual(code, 125, said)
                self.assertIn("this session is locked to ops, Claude Code", said)
                self.sees_nothing(said, before)
        code, said = self.memfor("--team", "ops", "--repo", "work", "--harness", "claude",
                                 "status", "--json")
        self.assertEqual(code, 0, said)
        self.assertEqual(json.loads(said)["memory"], self.mine)


del MatrixTestCase

if __name__ == "__main__":
    unittest.main()
