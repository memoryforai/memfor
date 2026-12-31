"""`memfor setup` as a person types it: real processes, each shell of the system, a line
that is printed typed as it was printed, and a kill at every step.
"""

from tests._paths import REPO_ROOT
from tests.integration._two_clones_support import Computer
from tests.unit.features._setup_support import SetupTestCase, gitenv, placesetup
from tests.unit.ops._cut_support import put, remove, stands

import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import unittest

import agentware_lib.core.kblayout as kblayout
import agentware_lib.core.wholefile as wholefile
import agentware_lib.ops.memorymake as memorymake
from agentware_lib.core.gitio import git_bash

NT = os.name == "nt"
BASH = git_bash() if NT else "bash"
#: How a line comes into each shell of this system.
SHELLS = {"bash": [BASH, "-c"]}
if NT:
    SHELLS.update({"powershell": ["powershell", "-NoProfile", "-Command"],
                   "cmd": ["cmd"]})
#: The shell for which memfor prints its lines.
PRINTED = "powershell" if NT else "bash"
#: A folder as a person may call it.
NAME = "Ana's n\u00f6tes & more"


class TypedCase(SetupTestCase):

    def ours(self, name="memfor", shell="bash"):
        """The beginning of a line."""
        line = '"%s%s"' % (os.path.join(REPO_ROOT, "scripts", name).replace(os.sep, "/"),
                           "" if shell == "bash" else ".cmd")
        return "& " + line if shell == "powershell" else line

    def type(self, line, shell="bash", code=0, folder=None, **env):
        typed = SHELLS[shell] + [line]
        if shell == "powershell":   # else every failure ends with 1
            typed[-1] += "; exit $LASTEXITCODE"
        elif shell == "cmd":        # it reads the line as it stands, not word by word
            typed = 'cmd /d /s /c "%s"' % line
        done = subprocess.run(typed, cwd=folder or self.home,
                              env=dict(os.environ, **env), stdin=subprocess.DEVNULL,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        said = done.stderr.decode("utf-8", "replace")
        if code is not None:
            self.assertEqual(done.returncode, code, said)
        return done.stdout.decode("utf-8", "replace"), said

    def line(self, said, *words):
        """The printed line with these words. A program in a folder with a space in its name
        stands in quotes, in PowerShell with `&` in front."""
        ours = re.compile(r"(& )?('[^']*|\S*)(memfor|agentware|git|python)")
        found = [part for text in said.splitlines() for part in re.split(r":?  +", text)
                 if all(w in part for w in words) and ours.match(part)]
        self.assertTrue(found, said)
        return found[-1]

    def type_printed(self, line):
        return self.type(line, PRINTED)


class EmptyComputerTest(TypedCase):

    def test_in_every_shell(self):
        for shell in SHELLS:
            with self.subTest(shell=shell):
                for name in (".memfor", "memfor"):
                    shutil.rmtree(os.path.join(self.home, name), ignore_errors=True)
                self.type(self.ours(shell=shell) + " setup --yes --me ana", shell)
                out, _ = self.type(self.ours(shell=shell) + " status --json", shell)
                found = json.loads(out)
                self.assertEqual((found["memory"], found["harness"], found["me"]), (
                    os.path.join(self.place, "teams", "personal"), "claude", "ana"))
                self.assertEqual((found["waits"], found["second_copy"]), ([], False))
                before = self.everything()
                self.type(self.ours(shell=shell) + " setup --yes --me ana", shell)
                self.assertEqual(self.changed(before), [])

    def test_the_first_chat_is_not_sent_into_the_onboarding(self):
        self.type(self.ours() + " setup --yes")
        team = os.path.join(self.place, "teams", "personal")
        done = subprocess.run(
            [BASH, os.path.join(REPO_ROOT, "scripts", "hooks", "session-start.sh")],
            input=b'{"session_id":"s1","source":"startup","hook_event_name":"SessionStart"}',
            env=dict(os.environ, AGENTWARE_ORG_ROOT=self.place, AGENTWARE_TEAM="personal"),
            stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.assertIn(b"AGENTWARE_STATUS: initialized", done.stdout)
        self.assertTrue(os.path.exists(os.path.join(team, kblayout.SENTINEL_REL)))


class PrintedLinesTest(TypedCase):
    """Whatever setup prints as a line does what it says, typed as it stands there."""

    def test_without_a_terminal(self):
        _, said = self.type(self.ours() + " setup", code=125)
        self.type_printed(self.line(said, "setup --yes"))
        self.assertTrue(os.path.isdir(self.place))

    def test_a_memory_lies_in_the_place(self):
        os.rename(self.memory(), os.path.join(
            self.folder("home", "memfor"), os.path.basename(self.place)))
        _, said = self.type(self.ours() + " setup --yes", code=125)
        self.type_printed(self.line(said, "setup repo NAME").replace("NAME", "work"))
        self.assertEqual(self.data()["repositories"]["work"]["folder"], self.place)

    def test_a_folder_with_a_name_full_of_signs(self):
        root = self.memory(NAME)
        clone = os.path.join(self.home, "2 " + NAME)
        gitenv.git(self.home, "clone", "-q", "--depth", "1", "file://" + self.hub, clone)
        self.write(root + "/teams/ops/two.md", "2\n")
        self.by_hand(root)
        self.git(root, "push", "-q")
        remove(clone)
        gitenv.git(self.home, "clone", "-q", "--depth", "1", "file://" + self.hub, clone)
        line = "%s setup repo work %s" % (self.ours(shell=PRINTED), placesetup.say.quote(clone))
        _, said = self.type(line, PRINTED, code=125)
        self.type_printed(self.line(said, "--unshallow"))
        self.person("[commit]\n\tgpgSign = true\n")
        _, said = self.type(line, PRINTED)
        self.type_printed(self.line(said, "memfor.hooks"))
        self.assertEqual(self.git(clone, "config", "memfor.hooks"), "true")

    def test_the_new_folder_and_the_default(self):
        root = self.memory(teams=("ops", "ui"))
        _, said = self.type("%s setup repo work '%s'" % (self.ours(), root))
        self.type_printed(self.line(said, "setup default"))
        self.assertIn("team_id", self.data()["default"])
        os.rename(root, os.path.join(self.home, NAME))
        _, said = self.type(self.ours() + " setup", code=125)
        again = self.line(said, "setup repo work").replace(
            "NEW-FOLDER", placesetup.say.quote(os.path.join(self.home, NAME)))
        self.type_printed(again)
        self.assertEqual(self.data()["repositories"]["work"]["folder"],
                         os.path.join(self.home, NAME))

    def test_no_second_copy(self):
        _, said = self.type(self.ours() + " setup --yes")
        stick = self.folder("stick " + NAME)
        self.type_printed(self.line(said, "--address").replace(
            "ADDRESS-OR-FOLDER", placesetup.say.quote(stick)))
        self.assertIn("teams/personal/.team-id", self.git(
            self.tmp, "--git-dir", stick, "ls-tree", "-r", "--name-only", "main"))


class SaidByASaveTest(TypedCase):
    """The lines that a save prints about a memory that setup has entered."""

    def saved(self, root, name):
        """A script saves this note, and its variables name the memory -> what is said. It
        runs in the shell of the printed lines: in Git Bash memfor prints them for that."""
        self.write(os.path.join(root, "teams", "ops", "work", name), "n\n")
        names = dict(AGENTWARE_ORG_ROOT=root, AGENTWARE_TEAM="ops")
        line = self.ours("agentware", PRINTED) + " kb-git "
        first = self.type(line + "commit --tag notes", PRINTED, code=None, **names)
        return "".join(first + self.type(line + "push", PRINTED, code=None, **names))

    def there(self, name, branch="main", hub=None):
        return "teams/ops/work/" + name in self.git(
            self.tmp, "--git-dir", hub or self.hub, "ls-tree", "-r", "--name-only", branch
        ).split("\n")

    def entered(self):
        root = self.memory(NAME)
        self.done("repo", "work", root)
        said = self.saved(root, "one.md")
        self.assertTrue(self.there("one.md"), said)
        return root

    def test_somebody_has_made_the_memory_anew(self):
        root = self.entered()
        his = os.path.join(self.home, "his")
        gitenv.git(self.home, "clone", "-q", self.hub, his)
        self.git(his, "switch", "-q", "--orphan", "clean")
        self.git(his, "checkout", "-q", "main", "--", ".")
        self.by_hand(his)
        self.git(his, "push", "-q", "-f", "origin", "clean:main")
        said = self.saved(root, "two.md")
        self.assertFalse(self.there("two.md"), said)
        self.type_printed(self.line(said, "clone -b main"))
        self.type_printed(self.line(said, "setup repo work"))
        new = self.data()["repositories"]["work"]["folder"]
        self.assertEqual(new, root + "-new")
        self.assertTrue(os.path.exists(os.path.join(root, "teams", "ops", "work", "two.md")))
        said = self.saved(new, "three.md")
        self.assertTrue(self.there("three.md"), said)

    def test_the_server_was_emptied(self):
        root = self.entered()
        self.git(self.tmp, "--git-dir", self.hub, "update-ref", "-d", "refs/heads/main")
        said = self.saved(root, "two.md")
        self.type_printed(self.line(said, "setup repo work", "--address"))
        said = self.saved(root, "three.md")
        for name in ("one.md", "two.md", "three.md"):
            self.assertTrue(self.there(name), said)

    def test_the_branch_of_the_memory(self):
        root = self.memory(NAME)
        self.git(root, "switch", "-q", "-c", "notes")
        self.git(root, "push", "-q", "-u", "origin", "notes")
        said = self.done("repo", "work", root)
        line = self.line(said, "kb-git branch").replace("NAME", "notes")
        person = Computer(self, "ana", None)        # it is only taken from a terminal
        person.clone, person.home = root, self.home
        person.env = dict(os.environ, AGENTWARE_ORG_ROOT=root, AGENTWARE_TEAM="ops")
        code, said = person.person(*shlex.split(line)[1 + line.startswith("& "):])
        self.assertEqual(code, 0, said)
        said = self.saved(root, "one.md")
        self.assertTrue(self.there("one.md", "notes"), said)
        self.assertFalse(self.there("one.md"), said)


class KilledTest(SetupTestCase):
    """Cut at any step, the next call finishes it, and nothing was lost."""

    def kept(self, *folders):
        """All below these folders but what no two runs share."""
        out = {}
        for folder in folders:
            for here, below, names in os.walk(folder):
                below[:] = [b for b in below if b != ".git"]
                for name in names:
                    path = os.path.join(here, name)
                    if name not in (".initialized", ".team-id", "migrations.jsonl") and not (
                            name.endswith(".lock") or wholefile.is_side_file(name)):
                        out[path] = self.read(path)
        return out

    def test_setup_on_an_empty_computer(self):
        # The making itself is cut in the tests of memorymake; here all that follows.
        memorymake.repository(self.place, "personal", "ana")
        stand = os.path.join(self.tmp, "stand")
        put(self.home, stand)
        self.done("--yes")
        whole = self.kept(self.place), self.data()
        put(stand, self.home)
        seen = 0
        for step in stands(lambda: self.setup("--yes"), self.home):
            with self.subTest(step=step):
                self.killed()
                self.done("--yes")
                self.assertEqual((self.kept(self.place), self.data()), whole)
                self.assertFalse(memorymake.being_made(self.place))
                self.assertEqual(self.git(self.place, "status", "--porcelain"), "")
                seen += 1
        self.assertGreater(seen, 20)

    def test_entering_a_memory_with_a_new_address(self):
        root = self.memory()
        new = self.server("new.git")
        stand, empty = os.path.join(self.tmp, "stand"), os.path.join(self.tmp, "empty")
        put(self.home, stand)
        put(new, empty)
        words = ("repo", "work", root, "--address", new)
        self.done(*words)
        whole = self.kept(root), self.data()
        put(stand, self.home)
        put(empty, new)
        seen = 0
        for step in stands(lambda: self.setup(*words), self.home, new):
            with self.subTest(step=step):
                self.done(*words)
                self.assertEqual((self.kept(root), self.data()), whole)
                # A half write lies there under a name that no save ever takes along.
                self.assertEqual([ln for ln in self.git(
                    root, "status", "--porcelain").splitlines()
                    if not wholefile.is_side_file(os.path.basename(ln))], [])
                self.assertEqual(self.git(self.tmp, "--git-dir", new, "rev-parse", "main"),
                                 self.git(root, "rev-parse", "main"))
                self.assertLessEqual(len(self.git(root, "remote").split("\n")), 2)
                seen += 1
        self.assertGreater(seen, 20)


if __name__ == "__main__":
    unittest.main()
