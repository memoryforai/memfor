"""Owning unit file for `agentware_lib.ops.staging` (R-MOD-06): `kb-git commit`.

What goes into git is the saver's matter (`test_saver.py`). Here: which memory the
command means, what it prints, how it ends, and `--only fleet`. The subject and the
flat memory stand in `test_kb_git.py` and `test_kb_git_contract.py`.
"""

import contextlib
import io
import os
import unittest
from unittest import mock

from tests._fixtures import run_cli
from tests.unit.ops._gitenv_support import gitenv
from tests.unit.ops._key_forms import FORMS
from tests.unit.ops._saver_support import SaverTestCase

import agentware_lib.ops.staging as staging  # noqa: E402


class CommitOfATeamTest(SaverTestCase):

    def commit(self, *more, path="teams/ops"):
        target = self.path(path)
        return run_cli(["kb-git", "commit", "--path", target, *more], target)

    def test_which_memory_is_meant(self):
        place = staging._memory_of
        self.assertEqual(place(self.path("teams/ops")), (self.repo, "ops", None))
        os.makedirs(self.path("shared"))
        self.assertEqual(place(self.path("shared")), (self.repo, None, "shared"))
        self.assertEqual(place(self.repo), (self.repo, None, None))
        self.assertEqual(place(self.home), (self.home, None, None))

    def test_only_the_team_and_the_commit_is_named(self):
        mine, his = self.note("ops", "learnings/a.md"), self.note("ui", "his.md")
        code, out, err = self.commit("--tag", "x")
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(out.strip(), "kb-git commit: %s — %s" % (
            self.git("rev-parse", "--short=9", "HEAD"),
            self.git("log", "-1", "--format=%s")))
        self.assertIn(mine, self.files())
        self.assertNotIn(his, self.files())

    def test_the_ids_of_this_memory_in_the_hook_of_another_one(self):
        """The attack of task 16, round 37: git sets GIT_DIR in a hook, and the ids came
        from the memory of the hook.
        """
        self.note("ops", "learnings/a.md", "---\nid: learn-a\n---\nx\n")
        self.by_hand()
        other = os.path.join(self.tmp, "other")
        gitenv.git(self.tmp, "init", "-q", other)
        with mock.patch.dict(os.environ, {"GIT_DIR": os.path.join(other, ".git"),
                                          "GIT_WORK_TREE": other}):
            self.assertEqual(staging.git_entry_ids_at_ref(self.repo, "HEAD", "teams/ops"),
                             {"learn-a"})
            self.assertIsNone(staging.git_entry_ids_at_ref(self.repo, "none", "teams/ops"))

    def test_a_key_in_the_message(self):
        note, before = self.note("ops", "a.md"), self.git("rev-parse", "HEAD")
        for key in (FORMS["a GitHub token"][0], FORMS["an AWS key"][0]):
            code, _out, err = self.commit("--message", "deploy with " + key)
            self.assertEqual(code, 1)
            self.assertIn("what looks like a key", err)
            self.assertNotIn(key, err)
        self.assertEqual(self.git("rev-parse", "HEAD"), before)
        self.assertEqual(self.commit("--message", "the key of the door")[0], 0)
        self.assertIn(note, self.files())

    def test_only_the_fleet(self):
        shard, note = self.note("ops", "fleet/ana.jsonl", "{}\n"), self.note("ops", "a.md")
        code, _out, err = self.commit("--only", "fleet")
        self.assertEqual((code, err), (0, ""))
        self.assertIn(shard, self.files())
        self.assertNotIn(note, self.files())

    def test_what_is_for_all(self):
        shared, mine = self.put("shared/learnings/a.md"), self.note("ops", "a.md")
        self.assertEqual(self.commit(path="shared")[0], 0)
        self.assertIn(shared, self.files())
        self.assertNotIn(mine, self.files())

    def test_a_left_out_file_is_named_and_is_no_failure(self):
        good = self.note("ops", "a.md")
        self.note("ops", "film.har")
        self.note("ops", "work/new/big.md", "x" * 300000)
        code, _out, err = self.commit()
        self.assertEqual(code, 0)
        self.assertIn("memfor: left out: teams/ops/work/film.har and 1 more: type .har", err)
        self.assertEqual(self.files() & {good, "teams/ops/work/film.har",
                                         "teams/ops/work/new/big.md"}, {good})
        self.assertEqual(self.commit()[1].strip(),
                         "kb-git commit: nothing to commit — what is left out stands above.")
        for name in ("film.har", "new/big.md"):
            os.unlink(self.path("teams/ops/work/" + name))
        self.assertEqual(self.commit()[1].strip(),
                         "kb-git commit: nothing to commit — work tree clean.")

    def test_what_cannot_be_committed_is_a_failure(self):
        note = self.note("ops", "a.md")
        self.commit()
        self.git("switch", "-q", "-c", "topic")
        self.note("ops", "a.md", "more\n")
        code, out, err = self.commit()
        self.assertEqual((code, out), (1, ""))
        self.assertIn("branch topic is open, and this memory is kept on branch main", err)
        self.assertEqual(self.text(note), b"n\n")

    def test_the_first_commit_of_a_new_repository(self):
        """Its whole folder is new for git, which used to hide every file in it."""
        new = self.folder("new")
        gitenv.git(new, "init", "-q", "-b", "main")
        target = os.path.join(new, "teams", "ops")
        os.makedirs(os.path.join(target, "learnings"))
        self.write(os.path.join(target, "learnings", "a.md"), "x\n")
        code, _out, err = run_cli(["kb-git", "commit", "--path", target], target)
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(gitenv.names(new, "ls-files", "-z"), ["teams/ops/learnings/a.md"])


class StatusOfATeamTest(SaverTestCase):

    def status(self, *more):
        target = self.path("teams/ops")
        return run_cli(["kb-git", "status", "--path", target, *more], target)

    def test_what_waits_and_why(self):
        kept = ("memfor: this memory is kept on branch main. It goes to origin, branch "
                "main there (%s).\n" % self.slashes(self.hub))
        self.assertEqual(self.status()[2], kept)
        self.save("ops")
        self.git("switch", "-q", "-c", "topic")
        self.assertEqual(self.status()[2], kept, "nothing is written that could wait")
        self.note("ops", "a.md")
        self.note("ops", "b.md")
        code, out, err = self.status()
        self.assertEqual(code, 0)
        self.assertIn("is_clean:     no", out)
        self.assertIn("memfor: written: teams/ops/work/a.md and 1 more. Not in git yet: branch "
                      "topic is open", err)
        self.assertIn("memfor: is main the wrong one? Type in a terminal:", err)
        self.assertTrue(err.strip().endswith("kb-git branch topic"), err)
        self.assertEqual(self.status("--format", "json")[2], "")

    def test_open_work_of_the_person(self):
        self.git("switch", "-q", "--detach")
        self.note("ops", "a.md")
        self.assertIn("memfor: 1 file is written and not in git yet: no branch is open in "
                      "this folder.", self.status()[2])


class SurfaceTest(unittest.TestCase):

    def test_every_exported_name_exists(self):
        with contextlib.redirect_stderr(io.StringIO()):
            missing = [n for n in staging._EXPORTS if not hasattr(staging, n)]
        self.assertEqual(missing, [])


if __name__ == "__main__":
    unittest.main()
