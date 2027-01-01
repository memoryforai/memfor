"""Tests of `agentware_lib.features.setuprepo`: a memory that is there is entered, and
nothing of it is lost or guessed."""

from tests._paths import link_folder
from tests.unit.features._setup_support import SetupTestCase, gitenv, shown

import os
import shutil
import unittest

import agentware_lib.core.config.whichteam as whichteam
import agentware_lib.core.teamid as teamid
import agentware_lib.ops.branchword as branchword
import agentware_lib.ops.gitlogin as gitlogin
import agentware_lib.ops.savebranch as savebranch
import agentware_lib.ops.saver as saver
from unittest import mock


class EnterTest(SetupTestCase):

    def test_ids_are_the_same_everywhere_in_git_and_on_the_server(self):
        root = self.memory(teams=("ops", "ui"))
        first = self.git(root, "rev-list", "--max-parents=0", "HEAD")
        said = self.done("repo", "work", root)
        ids = {t: teamid.calculate([first], t) for t in ("ops", "ui")}
        row = self.data()["repositories"]["work"]
        self.assertEqual(row["teams"], {ids[t]: t for t in ids})
        self.assertEqual((row["me"], row["address"]), ("ana", self.hub))
        for team in ids:
            self.assertEqual(self.git(self.tmp, "--git-dir", self.hub, "show",
                                      "main:teams/%s/.team-id" % team), ids[team])
        self.assertFalse(os.path.exists(root + "/teams/web/.team-id"))  # not mine
        self.assertEqual(self.git(root, "status", "--porcelain"), "")
        self.assertIn("your teams: ops, ui", said)
        self.assertIn("setup default --team ops", said)
        before = self.everything()
        self.done("repo", "work", root)
        self.done("repo", "work")
        self.assertEqual(self.changed(before), [])

    def test_one_team_is_the_default_and_the_word_team_is_not_said(self):
        said = self.done("repo", "work", self.memory(others=()))
        self.assertNotIn("team", said)
        self.assertEqual(whichteam.decide(whichteam.READ).team, "ops")

    def test_another_memory_in_the_same_folder(self):
        """A drive that was away: a new memory was begun in the empty folder on which it hangs,
        and now it is connected again. One line opens it, and nothing is deleted."""
        root = self.memory("kb", ("ops",), server=False)
        self.done("repo", "kb", root)
        self.done("harness", "claude")
        os.rename(root, root + "-hidden")
        self.assertEqual(self.memory("kb", ("ops", "ui"), server=False), root)
        self.write(root + "/src.md", "another beginning\n")
        for team in ("ops", "ui"):
            self.write(root + "/teams/%s/.team-id" % team, "id-of-%s-there\n" % team)
        hidden = {p: d for p, d in self.everything().items() if "-hidden" in p}
        with self.assertRaises(whichteam.Refused) as got:
            whichteam.decide(whichteam.READ)
        said = str(got.exception)
        self.assertIn("carries the id of", said)
        self.assertIn("setup repo kb", said)
        code, said = self.setup()
        self.assertEqual(code, 125, said)
        self.assertIn("is another one than the repository", said)
        self.assertEqual(len(self.data()["repositories"]["kb"]["teams"]), 1)
        said = self.done("repo", "kb", root)
        self.assertIn('"kb" was another memory in the same folder until now', said)
        self.assertEqual(self.data()["repositories"]["kb"]["teams"],
                         {"id-of-ops-there": "ops", "id-of-ui-there": "ui"})
        self.assertNotIn("team_id", self.data()["default"])
        self.assertEqual(whichteam.decide(whichteam.READ, whichteam.Typed("ui")).memory,
                         os.path.join(root, "teams", "ui"))
        self.assertEqual({p: d for p, d in self.everything().items() if "-hidden" in p}, hidden)
        self.assertNotIn("until now", self.done("repo", "kb", root))

    def test_a_clone_without_its_beginning(self):
        root = self.memory()
        self.write(root + "/teams/ops/two.md", "2\n")
        self.by_hand(root)
        self.git(root, "push", "-q")
        flat = os.path.join(self.home, "shallow")
        gitenv.git(self.home, "clone", "-q", "--depth", "1", "file://" + self.hub, flat)
        said = self.refused("repo", "work", flat)
        self.assertIn("fetch --unshallow", said)
        self.git(flat, "fetch", "-q", "--unshallow")   # the line that it printed
        self.done("repo", "work", flat)

    def test_who_i_am(self):
        root = self.memory()
        self.registry(root, [("ops", "ana"), ("ops", "a.miller"), ("web", "bo")])
        self.by_hand(root)
        said = self.refused("repo", "work", root, "--me", "anna")
        self.assertIn("a.miller, ana, bo", said)
        self.assertRegex(said, r"agentware(\.cmd)?\S* --repo .+ team register TEAM --handle anna")
        rows = self.read(root + "/teams/registry.json")
        self.done("repo", "work", root, "--me", "a.miller")
        self.assertEqual(self.data()["repositories"]["work"]["me"], "a.miller")
        self.assertEqual(self.read(root + "/teams/registry.json"), rows)
        self.done("repo", "work")   # without the word it stays who it is
        self.assertEqual(self.data()["repositories"]["work"]["me"], "a.miller")

    def test_somebody_who_is_not_in_the_list(self):
        root = self.memory()
        os.environ["USER"] = "zoe"
        self.assertIn("zoe is not in the member list", self.refused("repo", "work", root))

    def test_no_memory_there(self):
        self.assertIn("no memory in", self.refused("repo", "work", self.folder("home", "x")))
        root = self.memory()
        self.write(root + "/teams/registry.json", "{")
        self.assertIn("registry.json cannot be read", self.refused("repo", "work", root))

    def test_my_team_has_no_folder(self):
        root = self.memory()
        shutil.rmtree(root + "/teams/ops")
        self.assertIn("carries the id of ops", self.refused("repo", "work", root))

    def test_a_memory_without_git(self):
        root = self.folder("home", "work")
        self.registry(root, [("ops", "ana")])
        self.team(root, "ops")
        self.done("repo", "work", root)
        before = self.everything()
        self.done("repo", "work", root)
        self.assertEqual(self.changed(before), [])

    def test_links_are_listed_and_never_come_in_any_more(self):
        root = self.memory()
        os.symlink("/etc/hosts", root + "/teams/ops/hosts.md")
        away = self.folder("away", "deep")
        os.symlink("/etc/hosts", away + "/b.md")
        link_folder(os.path.dirname(away), root + "/teams/ops/away")
        said = self.done("repo", "work", root)
        self.assertRegex(said.replace("\\", "/"), "teams/ops/away(,| )")
        self.assertNotIn("b.md", said)
        self.assertRegex(said.replace("\\", "/"), "not followed by memfor.*teams/ops/hosts.md|"
                         "these links in .* teams/ops/hosts.md")
        self.assertEqual(self.git(root, "config", "--local", "core.symlinks"), "false")

    def test_the_settings_of_the_person_that_are_left_out_are_named(self):
        root = self.memory()
        hooks = self.folder("hooks")
        self.person("[core]\n\thooksPath = %s\n[commit]\n\tgpgSign = true\n"
                    % hooks.replace(os.sep, "/"))
        said = self.done("repo", "work", root)
        self.assertIn("core.hooksPath = ", said)
        self.assertIn("commit.gpgSign = true", said)
        self.assertIn("config memfor.hooks true", said)
        self.git(root, "config", "memfor.hooks", "false")
        self.assertNotIn("hooksPath", self.done("repo", "work", root))

    def test_a_repository_with_other_work(self):
        root = self.memory()
        self.write(root + "/src/app.py", "x\n")
        self.by_hand(root)
        self.git(root, "push", "-q")
        there = self.git(root, "rev-parse", "origin/main")
        self.git(root, "config", "core.symlinks", "true")
        said = self.done("repo", "work", root)
        self.assertIn("also holds src, which is no memory", said)
        self.assertNotIn("kb-git branch", said)
        self.assertIn("work", self.data()["repositories"])
        self.assertEqual(self.git(self.tmp, "--git-dir", self.hub, "rev-parse", "main"), there)
        self.assertEqual(self.git(root, "config", "--local", "core.symlinks"), "true")


class NamesTest(SetupTestCase):

    def setUp(self):
        super().setUp()
        self.root = self.memory()
        self.done("repo", "work", self.root)

    def test_the_new_folder_of_a_known_one(self):
        new = os.path.join(self.home, "again")
        gitenv.git(self.home, "clone", "-q", self.hub, new)
        old = self.everything()
        said = self.done("repo", "work", new)
        self.assertEqual(self.data()["repositories"]["work"]["folder"], new)
        self.assertIn(shown("The old folder ~/work stays as it is"), said)
        self.assertEqual([p for p in self.changed(old) if p.startswith("home/work")], [])

    def test_the_same_memory_twice(self):
        self.assertIn('entered already, as repository "work"',
                      self.refused("repo", "home", self.root))
        new = os.path.join(self.home, "again")
        gitenv.git(self.home, "clone", "-q", self.hub, new)
        self.assertIn("setup repo work", self.refused("repo", "home", new))

    def test_the_name_of_another_memory(self):
        other = self.memory("home2", teams=("own",))
        self.assertIn('the repository "work" is another memory',
                      self.refused("repo", "work", other))


class BranchTest(SetupTestCase):

    def setUp(self):
        super().setUp()
        self.root = self.memory()
        self.git(self.root, "switch", "-q", "-c", "notes")
        self.git(self.root, "push", "-q", "-u", "origin", "notes")

    def waits(self):
        return self.git(self.root, "status", "--porcelain")

    def test_without_a_terminal_the_line_is_printed_and_it_is_entered(self):
        said = self.done("repo", "work", self.root)
        self.assertIn("kb-git branch NAME", said.replace(".cmd", "").replace("'", ""))
        self.assertIn("here: main, notes", said)
        self.assertIn("work", self.data()["repositories"])
        self.assertIn(".team-id", self.waits())
        # What the printed line does; the command itself comes with the saving.
        self.assertEqual(branchword.branch(self.root, "notes")[0], 0)
        self.assertEqual(saver.save(self.root, "ops").failed, False)
        self.assertEqual(self.waits(), "")

    def test_a_person_is_asked(self):
        said = self.done("repo", "work", self.root, answers=["2"])
        self.assertIn("  2  notes", said)
        self.assertEqual(savebranch.home(gitenv.Clone(self.root))["branch"],
                         "refs/heads/notes")
        self.assertEqual(self.waits(), "")
        self.assertIn(".team-id", self.git(self.tmp, "--git-dir", self.hub, "ls-tree", "-r",
                                           "--name-only", "notes"))

    def test_no_answer(self):
        self.assertIn("kb-git branch NAME", self.done(
            "repo", "work", self.root, answers=[]).replace(".cmd", ""))


class TwoPlacesTest(SetupTestCase):

    def setUp(self):
        super().setUp()
        self.root = self.memory()
        self.done("repo", "work", self.root)
        self.old, self.hub = self.hub, self.server("fork.git")
        self.git(self.root, "push", "-q", self.hub, "main")
        self.git(self.root, "remote", "set-url", "origin", self.hub)

    def kept_at(self):
        return savebranch.home(gitenv.Clone(self.root))["place"]

    def test_both_addresses_are_named(self):
        said = self.done("repo", "work", self.root)
        self.assertIn(self.old, said)
        self.assertIn(self.hub, said)
        self.assertEqual(self.kept_at(), self.old)

    def test_the_new_one(self):
        self.done("repo", "work", self.root, answers=["2"])
        self.assertEqual(self.kept_at(), self.hub)
        self.assertEqual(self.data()["repositories"]["work"]["address"], self.hub)

    def test_the_old_one(self):
        said = self.done("repo", "work", self.root, answers=["1"])
        self.assertIn("git remote set-url origin " + self.old, said)
        self.assertEqual(self.kept_at(), self.old)


class ServerTest(SetupTestCase):

    def test_a_login_that_needs_a_variable_is_named(self):
        root = self.memory()
        with mock.patch.object(gitlogin, "can_reach", return_value=gitlogin.Reach(
                False, "no", True, ["MY_TOKEN"])):
            said = self.done("repo", "work", root)
        self.assertIn("MY_TOKEN", said)
        self.assertNotIn(".team-id", self.git(self.tmp, "--git-dir", self.hub, "ls-tree",
                                              "-r", "--name-only", "main"))

    def test_a_server_that_is_silent(self):
        root = self.memory()
        os.rename(self.hub, self.hub + "-gone")
        said = self.done("repo", "work", root)
        self.assertIn("could not be read", said)
        self.assertIn("work", self.data()["repositories"])

    def test_news_of_the_others_come_first(self):
        root = self.memory()
        other = os.path.join(self.home, "bo")
        gitenv.git(self.home, "clone", "-q", self.hub, other)
        self.write(other + "/teams/web/two.md", "2\n")
        self.by_hand(other)
        self.git(other, "push", "-q")
        self.done("repo", "work", root)
        self.assertTrue(os.path.exists(root + "/teams/web/two.md"))
        self.assertIn(".team-id", self.git(self.tmp, "--git-dir", self.hub, "ls-tree", "-r",
                                           "--name-only", "main"))


if __name__ == "__main__":
    unittest.main()
