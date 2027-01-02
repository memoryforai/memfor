"""`memfor setup` that stops, or is typed in another order, on a computer with an older memory.

Until the first memory is entered every command does what it did before, whatever a setup has
written by then: the program of a harness, a folder of locks. With it the settings decide, and
then nothing may go into another memory than before without a word. Each kind of older
installation, and each step at which a setup can end.
"""

from tests._paths import REPO_ROOT
from tests.integration._setup_before_support import Shapes
from tests.integration._twin_support import BASH
from tests.integration.test_setup import TypedCase
from tests.unit.features._setup_support import SetupTestCase, shown
from tests.unit.ops._cut_support import put, remove, stands

import json
import os
import re
import subprocess
import unittest
from unittest import mock

import agentware_lib.core.config as config
import agentware_lib.core.config.mysettings as mysettings
import agentware_lib.core.config.whichteam as whichteam

ROOT, TEAM, FLAT = "AGENTWARE_ORG_ROOT", "AGENTWARE_TEAM", "AGENTWARE_KNOWLEDGE_DIR"
SCRIPTS = os.path.join(REPO_ROOT, "scripts").replace(os.sep, "/")


class HalfwayCase(Shapes, SetupTestCase):

    def answers(self):
        """Where each kind of command works now, in Python and in bash."""
        found = []
        for command in (whichteam.READ, whichteam.SAVE, whichteam.RUN):
            try:
                found.append(whichteam.decide(command, makes=command == whichteam.RUN).memory)
            except whichteam.Refused as refused:
                found.append(str(refused))
        bash = subprocess.run([BASH, SCRIPTS + "/aw-knowledge-dir"], stdin=subprocess.DEVNULL,
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT, cwd=self.home)
        return found + [config.resolve_knowledge_dir(), config.resolve_team(),
                        config.resolve_org_root(),
                        (bash.returncode, bash.stdout.decode().strip())]

    def what_a_start_says(self):
        """Nothing of before can be opened with `memfor`, and each refusal says why."""
        with self.assertRaises(whichteam.Refused) as got:
            whichteam.decide(whichteam.START)
        return str(got.exception), whichteam.old_start()

    # --- the kinds
    def two_teams(self):
        self.plain()

    def one_team(self):
        self.write(self.old_config, "%s=%s\n%s=ops\n" % (ROOT, self.memory(), TEAM))
        self.root = os.path.join(self.home, "work")

    def variables(self):
        self.root = self.memory(teams=("ops", "ui"))
        os.environ.update({ROOT: self.root, TEAM: "ui"})

    def flat(self):
        self.root = self.old_notes()
        self.write(self.old_config, "%s=%s\n" % (FLAT, self.root))

    def flat_by_a_variable(self):
        self.root = os.environ[FLAT] = self.old_notes()

    # --- where a setup ends
    def harness_first(self):
        self.done("harness", "claude")

    def default_first(self):
        self.setup("default", "--harness", "claude")

    def harness_and_default(self):
        self.done("harness", "claude")
        self.done("default", "--harness", "claude")

    def a_name_that_is_not_in_the_list(self):
        self.setup("--yes", "--me", "zoe")

    def the_same_with_a_harness(self):
        self.done("harness", "claude")
        self.setup("--yes", "--me", "zoe", "--harness", "claude")

    def an_empty_folder_in_its_place(self):
        """The drive is away, and the system has left the folder on which it hangs."""
        os.rename(self.root, self.root + ".away")
        os.makedirs(self.root)
        self.setup("--yes")
        os.rmdir(self.root)
        os.rename(self.root + ".away", self.root)

    def no_harness(self):
        os.rename(self.bin, self.bin + ".away")
        self.setup("--yes")
        os.rename(self.bin + ".away", self.bin)

    def another_memory_first(self):
        """Commands follow config.env, and the notes would go into this one from now on."""
        if not os.path.exists(os.path.join(self.home, "other")):
            self.memory("other", teams=("own",), server=False)
        code, said = self.setup("repo", "other", os.path.join(self.home, "other"))
        self.assertIn(code, (0, 125), said)

    STEPS = (harness_first, default_first, harness_and_default, a_name_that_is_not_in_the_list,
             the_same_with_a_harness, an_empty_folder_in_its_place, no_harness,
             another_memory_first)


class TableTest(HalfwayCase):

    def check(self, kind):
        kind()
        before, says = self.answers(), self.what_a_start_says()
        stand = os.path.join(self.tmp, "stand")
        put(self.home, stand)
        for step in self.STEPS:
            with self.subTest(step=step.__name__), mock.patch.dict(os.environ):
                step(self)
                self.assertEqual(self.answers(), before, self.said)
                if mysettings.load() is None:
                    self.assertEqual(self.what_a_start_says(), says, self.said)
                elif kind == self.flat:     # it goes on beside the other one
                    self.assertEqual(self.data()["flat"], self.root)
            put(stand, self.home)
        # And the whole way is open still.
        self.done("--yes")
        self.assertEqual(self.answers()[0], before[0])

    def test_two_teams(self):
        self.check(self.two_teams)

    def test_one_team(self):
        self.check(self.one_team)

    def test_variables(self):
        self.check(self.variables)

    def test_a_memory_without_teams(self):
        self.check(self.flat)

    def test_a_memory_without_teams_and_a_variable(self):
        self.check(self.flat_by_a_variable)


class OtherMemoryTest(HalfwayCase):
    """Two memories of before, or a team that is not mine: the notes stay where they went."""

    def setUp(self):
        super().setUp()
        self.two_teams()
        self.other = self.memory("other", teams=("own",), server=False)
        self.before = self.answers()

    def test_the_one_of_today_cannot_be_entered(self):
        """config.env leads to `work`, where my name is another one, and a variable of this
        terminal to `other`. That one alone would take all notes from now on."""
        registry = os.path.join(self.root, "teams", "registry.json")
        self.write(registry, self.read(registry).decode().replace('"ana"', '"ann"'))
        with mock.patch.dict(os.environ, {ROOT: self.other, TEAM: "own"}):
            said = self.refused("--yes")
        self.assertIn("ana is not in the member list of the memory in " + shown("~/work"), said)
        self.assertIn("your commands go on where they work today", said)
        self.assertEqual(self.answers(), self.before)

    def test_another_one_first(self):
        said = self.refused("repo", "other", self.other)
        self.assertIn("your commands work in the memory in %s, and then they would go into this "
                      "one. Enter that one first:  " % shown("~/work"), said)
        self.done("--yes")
        self.done("repo", "other", self.other)
        self.assertEqual(self.answers()[0], self.before[0])

    def test_a_team_that_is_not_mine(self):
        """A row of the member list is missing. `setup` had chosen a team of mine instead."""
        text = self.read(self.old_config).decode()
        self.write(self.old_config, text.replace("TEAM=ops", "TEAM=web"))
        before = self.answers()
        for words in (["--yes"], ["repo", "work", self.root]):
            said = self.refused(*words)
            self.assertIn("your commands work in the team web of the memory in %s, and ana is "
                          "not in its member list" % shown("~/work"), said)
        self.assertEqual(self.answers(), before)
        self.assertRegex(said, r"team register web --handle ana\b")

    def test_the_team_of_config_env_is_not_there(self):
        """A note was refused before. The only team that is there is no answer to that."""
        os.rename(os.path.join(self.root, "teams", "ops"), os.path.join(self.home, "ops"))
        before = self.answers()
        said = self.refused("--yes")
        self.assertIn("your settings name the team ops, and it has no folder in the memory in %s. "
                      "Your teams there: ui." % shown("~/work"), said)
        self.assertRegex(said, r"config --set-team TEAM\n")
        self.assertEqual(self.answers(), before)
        self.write(self.old_config, self.read(self.old_config).decode().replace(
            "TEAM=ops", "TEAM=ui"))
        self.done("--yes")
        self.assertEqual(whichteam.decide(whichteam.READ).team, "ui")

    def test_an_old_memory_that_is_found_later(self):
        """A team is the default by then, so commands stay there, and that is what it says."""
        os.unlink(self.old_config)
        self.done("repo", "work", self.root)
        self.done("default", "--team", "ui")
        self.write(self.old_config, "%s=%s\n" % (FLAT, self.old_notes()))
        said = self.done("--yes")
        self.assertEqual(whichteam.decide(whichteam.READ).team, "ui")
        self.assertNotIn("Commands without --team go on in your old memory", said)
        self.assertIn("Only what names it in AGENTWARE_KNOWLEDGE_DIR goes on there", said)

    def test_a_memory_that_was_never_begun(self):
        """`config --set-knowledge-dir NEW`, or the same for a memory with teams, and then
        `memfor setup`: one printed line, and the same line again."""
        new = os.path.join(self.home, "new")
        for begin, line in (("%s=%s\n" % (FLAT, new), " --unset-knowledge-dir"),
                            ("%s=%s\n%s=tea\n" % (ROOT, new, TEAM), " team create tea")):
            for there in (False, True):
                with self.subTest(line=line, there=there):
                    self.write(self.old_config, begin)
                    if there:
                        os.makedirs(new)
                    self.assertIn(line, self.refused("--yes"))
                    remove(new)

    def test_a_kill_between_two_memories(self):
        """The one of today is entered first, and the team with it, in one write."""
        os.environ.update({ROOT: self.other, TEAM: "own"})
        for _step in stands(lambda: self.setup("--yes"), self.home, self.hub):
            self.killed()
            with mock.patch.dict(os.environ):
                del os.environ[ROOT], os.environ[TEAM]
                self.assertEqual(whichteam.decide(whichteam.READ).memory, self.before[0])


class TypedTest(HalfwayCase, TypedCase):

    def look(self, topic):
        """The four things a person does, typed."""
        agentware = self.ours("agentware")
        self.type(agentware + " learn --topic %s --summary s --tags a --content c" % topic)
        self.assertTrue(os.path.isfile(self.root + "/teams/ops/learnings/%s.md" % topic))
        found, _ = self.type(agentware + " recall 'a note'")
        page = subprocess.run(
            [BASH, SCRIPTS + "/hooks/session-start.sh"], cwd=self.home, stdout=subprocess.PIPE,
            input=b'{"session_id": "0a1b2c3d-1111-4222-8333-444455556666", "source": "startup"}')
        self.assertIn(b"AGENTWARE_STATUS: initialized", page.stdout)
        run, _ = self.type("./agentware.sh tea --dry-run", folder=REPO_ROOT)
        return json.loads(page.stdout), re.sub(r"\d\d:\d\d:\d\d", "", run), bool(found)

    def test_the_lines_for_a_new_beginning(self):
        for key, words, place in ((FLAT, "--unset-knowledge-dir", self.place),
                                  (ROOT, "team create", os.path.join(self.home, "new"))):
            with self.subTest(key=key):
                self.write(self.old_config, "%s=%s\n%s=personal\n" % (
                    key, os.path.join(self.home, "new"), TEAM))
                _, said = self.type(self.ours() + " setup --yes", code=125)
                self.type(self.line(said, words).replace("HANDLE", "ana"))
                self.type(self.ours() + " setup --yes")
                found = json.loads(self.type(self.ours() + " status --json")[0])
                self.assertEqual(found["memory"], os.path.join(place, "teams", "personal"))
            remove(os.path.join(self.home, ".memfor"))

    def test_a_setup_that_stops_switches_nothing_off(self):
        self.two_teams()
        self.write(self.root + "/teams/ops/.initialized", "\n")
        self.write(self.root + "/teams/ops/work/tea/plan.md",
                   "# tea\n\n- \u2b1c **1** do\n  *Verify:* `true`\n")
        before = self.look("first")
        os.environ["USER"] = "zoe"
        config_env = self.read(self.old_config).decode()
        self.write(self.old_config, config_env.replace("HANDLE=ana", "HANDLE=zoe"))
        _, said = self.type(self.ours() + " setup --yes", code=125)
        self.assertIn("zoe is not in the member list", said)
        self.write(self.old_config, config_env)
        self.type(self.ours() + " setup harness claude")
        self.type(self.ours() + " setup default --harness claude")
        self.assertEqual((list(self.data()["harnesses"]), self.data()["default"]),
                         (["claude"], {"harness": "claude"}))
        self.assertEqual(self.look("second"), before)


if __name__ == "__main__":
    unittest.main()
