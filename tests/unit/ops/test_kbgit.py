"""Owning unit file for `agentware_lib.ops.kbgit` — task 99 wave 8 (R-MOD-06).

The module had no granular owner before this commit. Its behaviour was reached
only through `test_kb_git*` (the staging/commit/pull/push WORKFLOW) and through
whatever else happened to shell git, so a break confined to these read-only
state helpers reddened somebody else's file, or nobody's.

Every git-touching test drives a throwaway repo under `mkdtemp`: nothing here
reads the operator's checkout or knowledge base.
"""

from tests._paths import TESTS_DIR

import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

HERE = TESTS_DIR
REPO = os.path.dirname(HERE)
if os.path.join(REPO, "scripts") not in sys.path:
    sys.path.insert(0, os.path.join(REPO, "scripts"))

import agentware_lib.ops.kbgit as kbgit  # noqa: E402


def _have_git():
    try:
        subprocess.run(["git", "--version"], stdout=subprocess.DEVNULL,
                       stderr=subprocess.DEVNULL, check=False)
        return True
    except FileNotFoundError:  # pragma: no cover - environment dependent
        return False


HAVE_GIT = _have_git()


def _run(cwd, *args):
    return subprocess.run(["git", "-C", cwd] + list(args),
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          text=True, check=True)


class _Args(object):
    def __init__(self, **kw):
        for k, v in kw.items():
            setattr(self, k, v)


def _capture(fn, *a, **k):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        rv = fn(*a, **k)
    return rv, out.getvalue(), err.getvalue()


class SanitizeCommitTagTest(unittest.TestCase):
    """`_sanitize_commit_tag` — the conventional-commit scope sanitizer."""

    def test_lowercases_and_keeps_allowed_characters(self):
        self.assertEqual(kbgit._sanitize_commit_tag("KB.Sync-v2_x"),
                         "kb.sync-v2_x")

    def test_collapses_disallowed_runs_into_one_dash(self):
        self.assertEqual(kbgit._sanitize_commit_tag("a  b//c"), "a-b-c")

    def test_strips_leading_and_trailing_punctuation(self):
        self.assertEqual(kbgit._sanitize_commit_tag("__feat__"), "feat")

    def test_empty_and_none_fall_back_to_kb(self):
        self.assertEqual(kbgit._sanitize_commit_tag(None), "kb")
        self.assertEqual(kbgit._sanitize_commit_tag("   "), "kb")

    def test_all_disallowed_falls_back_to_kb_rather_than_empty(self):
        """A tag of pure punctuation must not produce `chore(): …`."""
        self.assertEqual(kbgit._sanitize_commit_tag("///"), "kb")


@unittest.skipUnless(HAVE_GIT, "git not available")
class GitStateTest(unittest.TestCase):
    """The three state booleans, their dict shape, and the introspectors.

    Every one of them must DEGRADE on a non-repo rather than raise: the loop
    calls them on whatever the operator's knowledge dir happens to be.
    """

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="agentware-test-kbgit-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.plain = os.path.join(self.tmp, "plain")
        os.makedirs(self.plain)
        self.repo = os.path.join(self.tmp, "repo")
        os.makedirs(self.repo)
        _run(self.repo, "init", "-q", "-b", "main")
        _run(self.repo, "config", "user.email", "test@example.com")
        _run(self.repo, "config", "user.name", "Test")
        with open(os.path.join(self.repo, "README.md"), "w",
                  encoding="utf-8") as f:
            f.write("seed\n")
        _run(self.repo, "add", "-A")
        _run(self.repo, "commit", "-q", "-m", "seed")

    def test_is_work_tree_true_inside_a_repo(self):
        self.assertTrue(kbgit.git_is_work_tree(self.repo))

    def test_is_work_tree_false_outside_and_does_not_raise(self):
        self.assertFalse(kbgit.git_is_work_tree(self.plain))

    def test_is_work_tree_false_on_a_path_that_does_not_exist(self):
        self.assertFalse(
            kbgit.git_is_work_tree(os.path.join(self.tmp, "absent")))

    def test_has_upstream_false_without_a_tracking_branch(self):
        self.assertFalse(kbgit.git_has_upstream(self.repo))

    def test_has_upstream_short_circuits_on_a_non_repo(self):
        """The work-tree guard comes FIRST, so a non-repo answers False without
        the `@{upstream}` rev-parse — which on a nested checkout would resolve
        against the PARENT repo and report a tracking branch this dir has not
        got."""
        self.assertFalse(kbgit.git_has_upstream(self.plain))

    def test_has_upstream_true_after_a_push_with_u(self):
        bare = os.path.join(self.tmp, "up.git")
        _run(self.tmp, "init", "-q", "--bare", bare)
        _run(bare, "symbolic-ref", "HEAD", "refs/heads/main")
        _run(self.repo, "remote", "add", "origin", bare)
        _run(self.repo, "push", "-q", "-u", "origin", "main")
        self.assertTrue(kbgit.git_has_upstream(self.repo))

    def test_is_clean_true_on_a_committed_tree(self):
        self.assertTrue(kbgit.git_is_clean(self.repo))

    def test_is_clean_false_with_an_untracked_file(self):
        """UNTRACKED counts as dirty: `status --porcelain` lists it, and the
        pull precondition must refuse to fast-forward over one."""
        with open(os.path.join(self.repo, "new.md"), "w",
                  encoding="utf-8") as f:
            f.write("x\n")
        self.assertFalse(kbgit.git_is_clean(self.repo))

    def test_the_lock_file_of_a_memory_is_no_change(self):
        """In a memory that does not ignore it, each save would make the next pull
        skip, and the commit after it would send the file to everybody."""
        os.makedirs(os.path.join(self.repo, "teams", "ui"))
        for rel in ("teams/ui/a.md", ".index.lock", "teams/ui/.index.lock"):
            with open(os.path.join(self.repo, rel), "w", encoding="utf-8"):
                pass
        _run(self.repo, "add", "teams/ui/a.md")
        _run(self.repo, "commit", "-q", "-m", "a text")
        self.assertTrue(kbgit.git_is_clean(self.repo))
        self.assertEqual(kbgit.git_changed_paths(self.repo), [])

    def test_a_name_that_only_ends_like_the_lock_file_is_a_change(self):
        with open(os.path.join(self.repo, "my.index.lock"), "w", encoding="utf-8"):
            pass
        self.assertEqual(kbgit.git_changed_paths(self.repo), ["my.index.lock"])

    def test_is_clean_false_with_a_modified_tracked_file(self):
        with open(os.path.join(self.repo, "README.md"), "a",
                  encoding="utf-8") as f:
            f.write("more\n")
        self.assertFalse(kbgit.git_is_clean(self.repo))

    def test_is_clean_false_on_a_non_repo(self):
        self.assertFalse(kbgit.git_is_clean(self.plain))

    def test_status_dict_shape_on_a_repo(self):
        self.assertEqual(kbgit.git_status(self.repo),
                         {"is_work_tree": True, "has_upstream": False,
                          "is_clean": True})

    def test_status_forces_the_other_two_false_on_a_non_repo(self):
        """The SHAPE is the contract: three keys whatever the target, so a
        consumer never has to distinguish absent from False."""
        self.assertEqual(kbgit.git_status(self.plain),
                         {"is_work_tree": False, "has_upstream": False,
                          "is_clean": False})

    def test_toplevel_is_the_realpath_of_the_repo_root(self):
        sub = os.path.join(self.repo, "learnings")
        os.makedirs(sub)
        self.assertEqual(kbgit.git_toplevel(sub),
                         os.path.realpath(self.repo))

    def test_toplevel_is_none_outside_a_repo(self):
        """`None` rather than "" is what makes the C-3 package-repo guard
        (`top and pkg_top and top == pkg_top`) fall through instead of matching
        two unresolvable targets to each other."""
        self.assertIsNone(kbgit.git_toplevel(self.plain))

    def test_changed_paths_lists_staged_unstaged_and_untracked(self):
        with open(os.path.join(self.repo, "README.md"), "a",
                  encoding="utf-8") as f:
            f.write("edit\n")
        with open(os.path.join(self.repo, "untracked.md"), "w",
                  encoding="utf-8") as f:
            f.write("u\n")
        with open(os.path.join(self.repo, "staged.md"), "w",
                  encoding="utf-8") as f:
            f.write("s\n")
        _run(self.repo, "add", "staged.md")
        self.assertEqual(kbgit.git_changed_paths(self.repo),
                         ["README.md", "staged.md", "untracked.md"])

    def test_changed_paths_is_empty_on_a_clean_tree(self):
        self.assertEqual(kbgit.git_changed_paths(self.repo), [])

    def test_changed_paths_is_empty_on_a_non_repo(self):
        self.assertEqual(kbgit.git_changed_paths(self.plain), [])

    def test_changed_paths_takes_the_destination_of_a_rename(self):
        """A rename must contribute the NEW path: the commit summary names what
        exists now, and staging the old one would fail."""
        _run(self.repo, "mv", "README.md", "RENAMED.md")
        self.assertEqual(kbgit.git_changed_paths(self.repo), ["RENAMED.md"])

    def test_changed_paths_are_the_names_on_the_disk(self):
        """git writes a name with a space or an accent in quotes, and a new folder as
        one name, unless it is asked for exactly the names."""
        os.makedirs(os.path.join(self.repo, "new", "deep"))
        names = ["new/deep/a b.md", "new/caf\u00e9.md", "x -> y.md" if os.name != "nt"
                 else "x - y.md"]
        for name in names:
            with open(os.path.join(self.repo, *name.split("/")), "w",
                      encoding="utf-8"):
                pass
        self.assertEqual(kbgit.git_changed_paths(self.repo), sorted(names))

@unittest.skipUnless(HAVE_GIT, "git not available")
class KbGitStatusCommandTest(unittest.TestCase):
    """`cmd_kb_git_status` — the read-only CLI handler."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="agentware-test-kbstatus-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.repo = os.path.join(self.tmp, "repo")
        os.makedirs(self.repo)
        _run(self.repo, "init", "-q", "-b", "main")
        _run(self.repo, "config", "user.email", "test@example.com")
        _run(self.repo, "config", "user.name", "Test")
        self._saved = [(kbgit, "config", kbgit.config)]
        for mod, name, val in self._saved:
            self.addCleanup(setattr, mod, name, val)

    def test_text_format_prints_the_three_booleans(self):
        rc, out, _err = _capture(kbgit.cmd_kb_git_status,
                                 _Args(path=self.repo, format="text"))
        self.assertEqual(rc, 0)
        self.assertIn("is_work_tree: yes", out)
        self.assertIn("has_upstream: no", out)
        self.assertIn("is_clean:     yes", out)

    def test_json_format_is_parseable_and_matches_git_status(self):
        rc, out, _err = _capture(kbgit.cmd_kb_git_status,
                                 _Args(path=self.repo, format="json"))
        self.assertEqual(rc, 0)
        self.assertEqual(json.loads(out), kbgit.git_status(self.repo))

    def test_missing_format_attribute_defaults_to_text(self):
        """The handler reads `getattr(args, "format", "text")`, so a caller
        that never registered the flag must still get output."""
        rc, out, _err = _capture(kbgit.cmd_kb_git_status, _Args(path=self.repo))
        self.assertEqual(rc, 0)
        self.assertIn("is_work_tree:", out)

    def test_path_override_wins_over_the_resolved_knowledge_dir(self):
        class _Cfg(object):
            @staticmethod
            def require_knowledge_dir():
                raise AssertionError("resolver reached despite --path")
        kbgit.config = _Cfg()
        rc, out, _err = _capture(kbgit.cmd_kb_git_status,
                                 _Args(path=self.repo, format="text"))
        self.assertEqual(rc, 0)
        self.assertIn("is_work_tree: yes", out)

    def test_no_path_and_no_knowledge_dir_fails_loud(self):
        class _Cfg(object):
            @staticmethod
            def require_knowledge_dir():
                return None
        kbgit.config = _Cfg()
        rc, out, _err = _capture(kbgit.cmd_kb_git_status,
                                 _Args(path=None, format="text"))
        self.assertEqual(rc, 1)
        self.assertEqual(out, "")

    def test_no_path_uses_the_resolved_knowledge_dir(self):
        class _Cfg(object):
            repo = self.repo

            @classmethod
            def require_knowledge_dir(cls):
                return cls.repo
        kbgit.config = _Cfg()
        rc, out, _err = _capture(kbgit.cmd_kb_git_status,
                                 _Args(path=None, format="json"))
        self.assertEqual(rc, 0)
        self.assertTrue(json.loads(out)["is_work_tree"])

    def test_user_path_is_expanded(self):
        """`--path ~/kb` must resolve; the handler expanduser()s before use."""
        home = os.path.join(self.tmp, "home")
        os.makedirs(home)
        fake = mock.patch.dict(os.environ, {"HOME": home, "USERPROFILE": home})
        fake.start()
        self.addCleanup(fake.stop)
        rc, out, _err = _capture(kbgit.cmd_kb_git_status,
                                 _Args(path="~", format="text"))
        self.assertEqual(rc, 0)
        self.assertIn("is_work_tree: no", out)


class ModuleSurfaceTest(unittest.TestCase):
    """The re-export contract: `_EXPORTS` is imported BY NAME onto the facade,
    so a name that is listed but absent (or defined but unlisted) breaks the
    bare-name resolution of ~10 dependents rather than this module."""

    def test_every_exported_name_exists(self):
        for name in kbgit._EXPORTS:
            self.assertTrue(hasattr(kbgit, name), "missing export: %s" % name)

    def test_all_mirrors_exports(self):
        self.assertEqual(list(kbgit.__all__), list(kbgit._EXPORTS))

if __name__ == "__main__":
    unittest.main()
