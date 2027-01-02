"""Tests of `agentware_lib.ops.memorymake`: a memory is made whole, whoever cuts it.

The first chat is the real hook of a session, run as the harness runs it: it has to hear
that the memory is ready, and nothing of an onboarding.
"""

from tests._paths import REPO_ROOT
from tests.unit.ops._cut_support import remove, stands
from tests.unit.ops._gitenv_support import GitTestCase, gitenv

import json
import os
import subprocess
import sys
import unittest
from unittest import mock

import agentware_lib.core.config as config
import agentware_lib.core.config.mysettings as mysettings
import agentware_lib.core.kblayout as kblayout
import agentware_lib.core.teamid as teamid
import agentware_lib.core.wholefile as wholefile
import agentware_lib.features.dreamsteps.stephealthgate as stephealthgate
import agentware_lib.features.migratecmd as migratecmd
import agentware_lib.ops.memorymake as memorymake
import agentware_lib.ops.savebranch as savebranch
import agentware_lib.ops.saver as saver
import agentware_lib.ops.team as team
from agentware_lib.core.gitio import git_bash

BASH = git_bash() if os.name == "nt" else "bash"
HOOK = os.path.join(REPO_ROOT, "scripts", "hooks", "session-start.sh")


class MakeTestCase(GitTestCase):

    def setUp(self):
        super().setUp()
        self.place = os.path.join(self.tmp, "memfor", "personal")
        patch = mock.patch.object(config, "CONFIG_PATHS",
                                  (os.path.join(self.home, ".agentware", "config.env"),))
        patch.start()
        self.addCleanup(patch.stop)

    def git(self, *words, folder=None):
        return gitenv.line(folder or self.place, *words)

    def in_git(self, folder=None):
        return gitenv.names(folder or self.place, "ls-tree", "-r", "-z", "--name-only", "HEAD")

    def files(self, folder):
        """{name: text} below `folder`, without git's own and what no two runs share."""
        out = {}
        for here, folders, names in os.walk(folder):
            folders[:] = [f for f in folders if f != ".git"]
            for name in names:
                path = os.path.join(here, name)
                with open(path, encoding="utf-8") as f:
                    text = f.read()
                if name in (".team-id", ".initialized"):
                    text = "%d lines" % len(text.splitlines())
                elif name == "registry.json":  # the id of the folder beside it
                    for row in json.loads(text)["members"]:
                        id_ = teamid.read(os.path.join(here, row["team"]))
                        text = text.replace(id_ or " ", "the id")
                elif name == "migrations.jsonl":  # a log of this computer, one line a step
                    text = ""
                out[os.path.relpath(path, folder).replace(os.sep, "/")] = text
        return out

    def hears(self, folder, name):
        """What the first chat in this team hears of its state."""
        env = dict(os.environ, AGENTWARE_ORG_ROOT=folder, AGENTWARE_TEAM=name,
                   AGENTWARE_USER_HANDLE="ana")
        done = subprocess.run(
            [BASH, HOOK], input=b'{"session_id":"s1","source":"startup",'
            b'"hook_event_name":"SessionStart"}', env=env, stdout=subprocess.PIPE,
            stderr=subprocess.PIPE)
        said = json.loads(done.stdout.decode("utf-8"))["hookSpecificOutput"]
        return said["additionalContext"].splitlines()[0].split(" (")[0].split(" \u2014")[0]


class RepositoryTest(MakeTestCase):

    def test_a_new_one_is_ready_for_its_first_chat(self):
        folder = memorymake.repository(self.place, "personal", "ana")
        self.assertEqual(folder, os.path.join(self.place, "teams", "personal"))
        self.assertEqual(self.hears(self.place, "personal"), "AGENTWARE_STATUS: initialized")
        self.assertEqual(kblayout._kb_schema_read(folder), migratecmd.KB_SCHEMA_VERSION)
        self.assertEqual(sorted(os.listdir(os.path.join(folder, "templates"))),
                         sorted(os.listdir(os.path.join(REPO_ROOT, "templates"))))
        self.assertEqual(len(teamid.read(folder)), teamid.LENGTH)
        found = []
        stephealthgate._dream_hg_check_sentinel(folder, found)
        self.assertEqual(found, [])
        rows = team.load_registry(self.place)
        self.assertEqual(rows["members"], [
            {"user": "ana", "team": "personal", "team_id": teamid.read(folder)}])
        self.assertEqual([t["name"] for t in rows["teams"]], ["personal"])

    def test_it_is_in_git_with_one_commit_and_its_branch_is_noted(self):
        memorymake.repository(self.place, "personal", "ana")
        self.assertEqual(self.git("rev-list", "--count", "HEAD"), "1")
        self.assertEqual(self.git("status", "--porcelain"), "")
        for name in ("registry.json", "personal/.team-id", "personal/.initialized",
                     "personal/.schema", "personal/MAIN.md"):
            self.assertIn("teams/" + name, self.in_git())
        self.assertNotIn("teams/personal/index.json", self.in_git())
        clone = gitenv.Clone(self.place)
        self.assertEqual(savebranch.written(clone)["branch"], "refs/heads/main")
        self.assertEqual(self.git("config", "--local", "core.symlinks"), "false")

    def test_the_next_save_goes_into_it(self):
        folder = memorymake.repository(self.place, "personal", "ana")
        with open(os.path.join(folder, "learnings", "note.md"), "w", encoding="utf-8") as f:
            f.write("a note\n")
        answer = saver.save(self.place, "personal")
        self.assertEqual((answer.state, answer.notes), ("here", []))
        self.assertIn("teams/personal/learnings/note.md", self.in_git())

    def test_nothing_that_it_lays_into_a_team_hides_that_all_notes_are_gone(self):
        folder = memorymake.repository(self.place, "personal", "ana")
        notes = [os.path.join(folder, "learnings", "%d.md" % n) for n in range(2)]
        for note in notes:
            with open(note, "w", encoding="utf-8") as f:
                f.write("text of %s\n" % os.path.basename(note))
        saver.save(self.place, "personal")
        for note in notes:
            os.unlink(note)
        said = [situation for situation, _ in saver.save(self.place, "personal").notes]
        self.assertEqual(said, ["notes gone"])
        self.assertIn("teams/personal/learnings/1.md", self.in_git())

    def test_a_person_whom_git_does_not_know(self):
        os.unlink(os.path.join(self.home, ".gitconfig"))
        memorymake.repository(self.place, "personal", "ana")
        self.assertEqual(self.git("log", "--format=%an %ae"), "ana ana@memfor.invalid")

    def test_git_says_why_it_cannot_work_there(self):
        with mock.patch.object(gitenv.Clone, "broken", "dubious ownership", create=True), \
                mock.patch.object(gitenv.Clone, "__init__", return_value=None), \
                self.assertRaises(memorymake.NotMade) as got:
            memorymake.repository(self.place, "personal", "ana")
        self.assertEqual((got.exception.situation, got.exception.parts),
                         ("git fails", {"reason": "dubious ownership"}))
        memorymake.repository(self.place, "personal", "ana")  # later it works: finished
        self.assertEqual(self.git("rev-list", "--count", "HEAD"), "1")

    def test_what_the_person_has_set_for_all_clones_does_not_stop_it(self):
        hooks = os.path.join(self.tmp, "hooks")
        self.hook(hooks, "pre-commit", "exit 1\n")
        self.hook(os.path.join(self.tmp, "template", "hooks"), "pre-commit", "exit 1\n")
        self.person("[core]\n\thooksPath = %s\n[commit]\n\tgpgSign = true\n"
                    "[init]\n\ttemplateDir = %s\n\tdefaultBranch = notes\n" % (
                        self.slashes(hooks), self.slashes(self.tmp + "/template")))
        memorymake.repository(self.place, "personal", "ana")
        self.assertEqual(self.git("symbolic-ref", "HEAD"), "refs/heads/notes")
        self.assertFalse(os.path.exists(os.path.join(self.place, ".git", "hooks")))

    def test_what_the_installer_of_git_has_written_is_no_choice(self):
        """On Windows the settings of the whole computer name a first branch. What the
        person has chosen counts, also in a file that their settings include."""
        whole = self.write(os.path.join(self.tmp, "gitconfig"),
                           "[init]\n\tdefaultBranch = master\n")
        env = dict(gitenv.environment(), GIT_CONFIG_SYSTEM=whole)
        with mock.patch.object(gitenv, "environment", lambda *_: env):
            memorymake.repository(self.place, "personal", "ana")
        self.assertEqual(self.git("symbolic-ref", "HEAD"), "refs/heads/main")
        chosen = self.write(os.path.join(self.tmp, "more"), "[init]\n\tdefaultBranch = notes\n")
        self.person("[include]\n\tpath = %s\n" % self.slashes(chosen))
        with mock.patch.object(gitenv, "environment", lambda *_: env):
            memorymake.repository(self.place + "-2", "personal", "ana")
        self.assertEqual(self.git("symbolic-ref", "HEAD", folder=self.place + "-2"),
                         "refs/heads/notes")

    def test_variables_that_lead_elsewhere_change_nothing_there(self):
        other = self.folder("other")
        os.environ.update(AGENTWARE_ORG_ROOT=other, AGENTWARE_TEAM="ops")
        memorymake.repository(self.place, "personal", "ana")
        self.assertEqual(os.listdir(other), [])
        self.assertEqual((os.environ["AGENTWARE_ORG_ROOT"], os.environ["AGENTWARE_TEAM"]),
                         (other, "ops"))
        self.assertNotIn("AGENTWARE_KNOWLEDGE_DIR", os.environ)

    def test_settings_that_lead_elsewhere_change_nothing_there(self):
        """The steps of `migrate` look up the memory themselves, and `teams/` and the
        team would else be made in the repository that the settings name."""
        other = self.folder("other")
        mysettings.change(lambda data: data.update(repositories={
            "work": {"folder": other, "me": "ana", "teams": {"an-id": "ops"}}},
            default={"team_id": "an-id"}), create=True)
        self.assertTrue(mysettings.is_there())
        memorymake.repository(self.place, "personal", "ana")
        self.assertEqual(os.listdir(other), [])

    def test_cut_at_any_step_the_next_call_finishes_it(self):
        memorymake.repository(self.place, "personal", "ana")
        whole = self.files(self.place)
        remove(self.place)
        seen = 0
        for step in stands(lambda: memorymake.repository(self.place, "personal", "ana"),
                           self.place):
            memorymake.repository(self.place, "personal", "ana")
            with self.subTest(step=step):
                self.assertEqual(self.files(self.place), whole)
                self.assertEqual(self.git("status", "--porcelain"), "")
                self.assertEqual(self.git("rev-list", "--count", "HEAD"), "1")
                self.assertEqual(savebranch.written(gitenv.Clone(self.place))["branch"],
                                 "refs/heads/main")
            seen += 1
        self.assertGreater(seen, 40)

    def test_the_second_call_may_name_another_person(self):
        folder = memorymake.repository(self.place, "personal", "ana")
        memorymake.repository(self.place, "personal", "bo")
        rows = team.load_registry(self.place)
        self.assertEqual(rows["members"], [
            {"user": "bo", "team": "personal", "team_id": teamid.read(folder)}])
        self.assertEqual([t["name"] for t in rows["teams"]], ["personal"])
        self.assertEqual(self.git("status", "--porcelain"), "")

    def test_it_is_marked_until_it_is_entered(self):
        memorymake.repository(self.place, "personal", "ana")
        self.assertTrue(memorymake.being_made(self.place))
        memorymake.entered(self.place)
        memorymake.entered(self.place)
        self.assertFalse(memorymake.being_made(self.place))
        with self.assertRaises(memorymake.NotMade) as got:
            memorymake.repository(self.place, "personal", "ana")
        self.assertEqual(got.exception.situation, "not empty")


class NotMadeTest(MakeTestCase):

    def refused(self, situation, folder):
        before = self.files(self.tmp)
        with self.assertRaises(memorymake.NotMade) as got:
            memorymake.repository(folder, "personal", "ana")
        self.assertEqual(got.exception.situation, situation)
        self.assertEqual(self.files(self.tmp), before)

    def test_a_folder_that_is_not_empty(self):
        os.makedirs(self.place)
        self.write(os.path.join(self.place, "mine.txt"), "x")
        self.refused("not empty", self.place)

    def test_a_repository_of_the_person_without_a_commit(self):
        os.makedirs(self.place)
        gitenv.git(self.place, "init", "-q")
        self.refused("not empty", self.place)

    def test_a_file_of_that_name(self):
        os.makedirs(os.path.dirname(self.place))
        self.write(self.place, "x")
        self.refused("not empty", self.place)

    def test_an_empty_folder_is_taken(self):
        os.makedirs(self.place)
        memorymake.repository(self.place, "personal", "ana")

    def test_inside_another_repository(self):
        self.refused("inside git", os.path.join(self.repo, "deep", "personal"))

    def test_inside_another_repository_behind_a_link(self):
        """Its own `..` is none of a repository, the real one is."""
        inside = self.folder("clone", "deep")
        link = os.path.join(self.tmp, "short")
        if os.name == "nt":  # a junction needs no right
            import _winapi
            _winapi.CreateJunction(inside, link)
        else:
            os.symlink(inside, link)
        self.assertTrue(memorymake.inside_git(os.path.join(link, "personal")))

    def test_an_empty_git_folder_above_is_no_repository(self):
        above = os.path.join(self.tmp, "above")
        os.makedirs(os.path.join(above, ".git"))
        self.assertFalse(memorymake.inside_git(os.path.join(above, "personal")))
        with open(os.path.join(above, ".git", "HEAD"), "w", encoding="utf-8") as f:
            f.write("ref: refs/heads/main\n")
        self.assertTrue(memorymake.inside_git(os.path.join(above, "personal")))
        os.makedirs(os.path.join(self.tmp, "worktree"))
        with open(os.path.join(self.tmp, "worktree", ".git"), "w", encoding="utf-8") as f:
            f.write("gitdir: elsewhere\n")
        self.assertTrue(memorymake.inside_git(os.path.join(self.tmp, "worktree", "personal")))

    def test_without_git(self):
        with mock.patch.dict(os.environ, PATH=self.tmp):
            self.refused("no git", self.place)


class TeamFolderTest(MakeTestCase):

    def test_what_is_there_already_stays(self):
        folder = memorymake.team_folder(self.repo, "ops", "ana")
        for name, text in ((".team-id", "an id\n"), ("MAIN.md", "mine\n"),
                           ("templates/skill-template.md", "---\nmine\n"),
                           (".initialized", "Handle: bo\n")):
            self.write(os.path.join(folder, name), text)
        before = self.files(folder)
        memorymake.team_folder(self.repo, "ops", "ana")
        after = self.files(folder)
        self.assertEqual(after, before)
        self.assertEqual(teamid.read(folder), "an id")

    def test_the_form_of_a_folder_that_is_there_is_not_ours_to_raise(self):
        """A colleague's older memfor may still work in it: `migrate` is typed by a person."""
        folder = memorymake.team_folder(self.repo, "ops", "ana")
        self.write(os.path.join(folder, ".schema"), "1\n")
        memorymake.team_folder(self.repo, "ops", "ana")
        self.assertEqual(kblayout._kb_schema_read(folder), 1)

    def test_what_a_newer_memfor_has_made_is_not_touched(self):
        folder = os.path.join(self.folder("clone", "teams", "ops"))
        self.write(os.path.join(folder, ".schema"),
                   "%d\n" % (migratecmd.KB_SCHEMA_VERSION + 1))
        before = self.files(self.repo)
        with self.assertRaises(memorymake.NotMade) as got:
            memorymake.team_folder(self.repo, "ops", "ana")
        self.assertEqual(got.exception.situation, "newer memory")
        done = self.create(self.repo, "ops")
        self.assertEqual(done.returncode, 125)
        self.assertIn(b"a newer memfor has made it. Update this one.", done.stderr)
        self.assertIn(b"Nothing was made.", done.stderr)
        self.assertEqual(self.files(self.repo), before)

    def test_a_team_that_git_has_from_before_gets_the_id_of_every_computer(self):
        """It is not in the member list, so `team create` finishes its folder."""
        self.commit()
        os.makedirs(os.path.join(self.repo, "teams", "ops"))
        self.write(os.path.join(self.repo, "teams", "ops", "MAIN.md"), "mine\n")
        gitenv.git(self.repo, "add", "teams")
        gitenv.git(self.repo, "commit", "-q", "-m", "a team of before")
        first = gitenv.line(self.repo, "rev-list", "--max-parents=0", "HEAD").split("\n")
        done = self.create(self.repo, "ops")
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertEqual(teamid.read(os.path.join(self.repo, "teams", "ops")),
                         teamid.calculate(first, "ops"))

    def create(self, root, name):
        return subprocess.run(
            [sys.executable, os.path.join(REPO_ROOT, "scripts", "agentware"), "team",
             "create", "--name", name, "--handle", "ana", "--no-set-default"],
            env=dict(os.environ, AGENTWARE_ORG_ROOT=root), stdout=subprocess.PIPE,
            stderr=subprocess.PIPE)

    def test_team_create_makes_the_same(self):
        done = self.create(self.repo, "ops")
        self.assertEqual((done.returncode, done.stderr.split(b".")[0]),
                         (0, b"memfor: saved: teams/ops/MAIN"))
        memorymake.repository(self.place, "ops", "ana")
        made = self.files(os.path.join(self.repo, "teams", "ops"))
        self.assertEqual(made, self.files(os.path.join(self.place, "teams", "ops")))
        self.assertEqual(self.hears(self.repo, "ops"), "AGENTWARE_STATUS: initialized")

    def test_team_create_that_was_cut_is_finished_by_the_next(self):
        for step in range(6):
            root = self.folder("org%d" % step)
            with mock.patch.object(wholefile, "write_whole", self.failing(step)):
                self.assertRaises(KeyboardInterrupt, self.join, root)
            self.assertEqual(team.load_registry(root)["teams"], [])
            self.join(root)
            self.assertEqual(self.hears(root, "ops"), "AGENTWARE_STATUS: initialized")

    def join(self, root):
        given = mock.Mock(spec=["name", "set_default"])
        given.name, given.set_default = "ops", False
        with mock.patch("sys.stdout"):
            return team._team_join(given, "create", root, "ana", False)

    def failing(self, step, write=wholefile.write_whole):
        """write_whole that is cut behind its call number `step`."""
        calls = []

        def once(*words, **how):
            if len(calls) == step:
                raise KeyboardInterrupt()
            calls.append(words)
            return write(*words, **how)
        return once


if __name__ == "__main__":
    unittest.main()
