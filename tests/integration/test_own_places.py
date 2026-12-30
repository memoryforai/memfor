"""What memfor writes goes by itself: the list of its own places is complete.

A new file goes to the server without a `git add` only if it lies in a folder or has a name
that stands in `core.kblayout` (OWN_DIRS, OWN_FILES). So each command of the parser runs
here, with the lines of `tests/_no_lock_rows.py`, where none can be missing. If one of them
writes a file into another place of the memory, this fails: its place belongs on the list,
or nobody but the writer would ever get the file.

Hermetic: a memory, a home and a copy of the program in a temporary folder.
"""

from tests._no_lock_rows import FREE, GRAPH, NODE_A, ROWS, STARTS
from tests._paths import REPO_ROOT

import os
import re
import subprocess
import sys
import unittest

SCRIPTS = os.path.join(REPO_ROOT, "scripts")
if SCRIPTS not in sys.path:
    sys.path.insert(0, SCRIPTS)

import tests.integration.test_no_lock_no_write as locks  # noqa: E402

import agentware_lib.core.kblayout as kblayout  # noqa: E402
import agentware_lib.core.notenames as notenames  # noqa: E402
import agentware_lib.core.orgkeys as orgkeys  # noqa: E402
import agentware_lib.knowledge.index as index  # noqa: E402
import agentware_lib.ops.gitenv as gitenv  # noqa: E402
import agentware_lib.ops.templaterefresh as templaterefresh  # noqa: E402

#: Not folders of a memory for the writers: the test's own sources and answers.
_OF_THE_TEST = ("elsewhere", "review-state")


def not_own(repo, names):
    """Those of the names that no save would take along by itself."""
    clone = gitenv.Clone(repo)
    out = []
    for name in names:
        inner = clone.inner(name)
        if (inner is not None and not notenames.own_place(inner)
                and not notenames.local(inner)
                and inner.split("/")[0] not in _OF_THE_TEST):
            out.append(name)
    return out


def names_the_home(memory, names):
    """Those that go to everybody and name the home folder of this person."""
    clone, out = gitenv.Clone(memory.repo), []
    for name in names:
        inner = clone.inner(name)
        if inner and not notenames.local(inner) and inner.split("/")[0] not in _OF_THE_TEST:
            with open(os.path.join(memory.repo, name), encoding="utf-8", errors="replace") as f:
                if memory.home in f.read():
                    out.append(name)
    return out


def every_file(repo):
    """All that lies in the memory, also what git ignores."""
    out = set()
    for folder, below, files in os.walk(repo):
        below[:] = [name for name in below if name != ".git"]
        inside = os.path.relpath(folder, repo).replace(os.sep, "/")
        out |= {name if inside == "." else inside + "/" + name for name in files}
    return out


class OwnPlacesTest(unittest.TestCase):
    maxDiff = None
    setUpClass = classmethod(locks.NoLockNoWriteTest.setUpClass.__func__)
    own_memory = locks.NoLockNoWriteTest.own_memory

    def test_no_command_writes_into_a_place_that_is_not_on_the_list(self):
        wrote = 0
        for number, row in enumerate(ROWS):
            if row.kind == STARTS:
                continue
            with self.subTest(command=" ".join(row.argv)):
                memory = (self.own_memory(row, "own-%d" % number)
                          if row.setup or row.kind != FREE else self.common)
                before = every_file(memory.repo)
                done = memory.run(row.argv, wait=10)
                self.assertNotEqual(done.returncode, 125, done.stdout + done.stderr)
                new = every_file(memory.repo) - before
                wrote += bool(new)
                self.assertEqual(not_own(memory.repo, sorted(new)), [])
                self.assertEqual(names_the_home(memory, sorted(new)), [])
        self.assertGreater(wrote, 20, "the commands have written nothing")

    def test_the_folders_of_a_new_team_are_on_the_list(self):
        """Also the empty ones: a person finds them there and writes into them."""
        folder = self.common.folder
        found = {name for name in os.listdir(folder)
                 if os.path.isdir(os.path.join(folder, name))}
        found -= {*_OF_THE_TEST, "logs", ".cache"}
        self.assertEqual(found - set(kblayout.OWN_DIRS), set())
        self.assertLessEqual({*kblayout.KNOWLEDGE_SUBDIRS, "work", "profiles",
                              orgkeys.ORG_FLEET_DIR, "benchmarks"}, found)

    def test_the_writers_name_folders_of_the_list(self):
        """Folders that a command makes only when it needs them."""
        for name in (index.SKILLS_PROPOSED_DIR, templaterefresh.TEMPLATES_DIRNAME,
                     orgkeys.ORG_FLEET_DIR, kblayout.MAIN_REL, kblayout.INDEX_REL):
            self.assertIn(name, kblayout.OWN_DIRS + kblayout.OWN_FILES)

    def test_the_loop_and_the_hooks_write_there_too(self):
        """Their paths stand in the shell files, below the folder of the memory."""
        found = {}
        for above in ("agentware.sh", "scripts/loop", "scripts/hooks"):
            path = os.path.join(REPO_ROOT, *above.split("/"))
            names = [path] if os.path.isfile(path) else [
                os.path.join(path, name) for name in sorted(os.listdir(path))
                if name.endswith(".sh")]
            for name in names:
                with open(name, encoding="utf-8") as f:
                    for place in re.findall(
                            r"\$\{?(?:KNOWLEDGE_DIR|KDIR|kdir|knowledge_dir)\}?\"?/([\w.-]+)",
                            f.read()):
                        found.setdefault(place, os.path.basename(name))
        self.assertIn("work", found)
        self.assertEqual([(place, name) for place, name in sorted(found.items())
                          if not notenames.own_place(place + "/x")
                          and not notenames.own_place(place)
                          and not notenames.local(place + "/x")], [])

    def test_all_of_it_arrives_without_a_git_add(self):
        """One day: a team, a note, a decision, a plan, a graph, a report, a proposal, the
        end of a loop, and the night. Then the server has every file that is not local.
        """
        memory = self.own_memory(ROWS[0], "a-day")
        for name in _OF_THE_TEST:  # what the test has laid there is no note
            subprocess.run([sys.executable, "-c", "import shutil, sys; "
                            "shutil.rmtree(sys.argv[1], True)", memory.path(name)], check=True)
        server = os.path.join(memory.home, "server.git")
        memory.git("init", "-q", "--bare", server)
        memory.git("remote", "add", "origin", server)
        memory.git("push", "-q", "-u", "origin", "HEAD")
        memory.env["AGENTWARE_DREAM"] = "1"
        for argv in (
                ("team", "create", "--name", "ops", "--handle", "ana", "--no-set-default"),
                ("learn", "--topic", "tea", "--summary", "s", "--tags", "a",
                 "--content", "words"),
                ("decide", "--topic", "pot", "--summary", "s", "--options", "a;b",
                 "--choice", "a", "--rationale", "r", "--reversible", "yes"),
                ("plan", "new", "260819-new", "--title", "New"),
                ("graph", "checkpoint", GRAPH, NODE_A, "--verdict", "proceed"),
                ("skill", "propose", "--slug", "demo-steps", "--ref", "run-1"),
                ("bench", "scorecard"),
                ("fleet-emit", "--outcome", "complete", "--feature", NODE_A),
                ("dream", "--force"),
                ("kb-git", "commit"),
                ("kb-git", "push")):
            if argv[0] == "dream":  # its look at the memory finds the test's texts, 1
                self.assertIn("committed=True", memory.run(argv, wait=10).stdout)
            else:
                memory.must(argv)
        there = set(subprocess.run(
            ["git", "-C", server, "ls-tree", "-r", "-z", "--name-only", "HEAD"], check=True,
            stdout=subprocess.PIPE, encoding="utf-8").stdout.split("\0"))
        clone = gitenv.Clone(memory.repo)
        mine = {name for name in every_file(memory.repo)
                if clone.inner(name) and not notenames.local(clone.inner(name))}
        self.assertEqual(sorted(name for name in mine - there
                                if memory.git("check-ignore", name, ok=False) == b""), [])
        for part in ("learnings/tea.md", "decisions/pot.md", "work/260819-new/plan.md",
                     "skills-proposed/", "benchmarks/SCORECARD.md", "fleet/", ".team-id"):
            self.assertTrue([name for name in there if name.startswith("teams/ui/" + part)],
                            part)
        self.assertIn("teams/ops/.team-id", there)
        self.assertIn("teams/registry.json", there)


if __name__ == "__main__":
    unittest.main()
