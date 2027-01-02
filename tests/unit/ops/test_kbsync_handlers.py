"""`test_kbsync` part 2 — the CLI HANDLERS (task 99 wave 8).

Split from the owning unit file at the module's own seam.
`tests/unit/ops/test_kbsync.py` remains the R-MOD-06 owning path and holds the
nothing-lost gate; the shared header is
`_kbsync_support`. This part holds what the `cmd_*` entry points own: the
precondition chain two of them share (`_resolve_sync_target`), the options that
still answer without effect, and who may name another branch.
"""

from unittest import mock

from tests.unit.ops._kbsync_support import (  # noqa: F401
    SeamRestoringTest, _Args, _capture, _raiser, kbgit, kbsync, os, typedword,
    unittest)
from tests.unit.ops._gitenv_support import gitenv
from tests.unit.ops._send_support import OPS_LIST, SendTestCase, lines

#: Absolute on every platform: on Windows `/kb` has no drive.
KB = os.path.abspath("/kb")


class ResolveSyncTargetTest(SeamRestoringTest):
    """`_resolve_sync_target` — the precondition chain the two write verbs
    share, and the ORDER that makes each notice the actionable one."""

    def setUp(self):
        SeamRestoringTest.setUp(self)
        kbgit.git_is_work_tree = lambda t: True
        kbgit.git_toplevel = lambda t: "/somewhere/%s" % os.path.basename(t)
        kbgit.git_has_server = lambda t: True

    def test_an_explicit_path_is_absolutized_and_expanded(self):
        target, rc = kbsync._resolve_sync_target(_Args(path="~/kb"), "v", "s")
        self.assertEqual(rc, 0)
        self.assertEqual(target, os.path.abspath(os.path.expanduser("~/kb")))

    def test_an_explicit_path_bypasses_the_resolver_entirely(self):
        class _Cfg(object):
            @staticmethod
            def require_knowledge_dir():
                raise AssertionError("resolver reached despite --path")
        kbsync.config = _Cfg()
        target, _rc = kbsync._resolve_sync_target(_Args(path=KB), "v", "s")
        self.assertEqual(target, KB)

    def test_no_path_falls_back_to_the_resolved_knowledge_dir(self):
        class _Cfg(object):
            @staticmethod
            def require_knowledge_dir():
                return "/resolved/kb"
        kbsync.config = _Cfg()
        target, _rc = kbsync._resolve_sync_target(_Args(path=None), "v", "s")
        self.assertEqual(target, "/resolved/kb")

    def test_an_unresolvable_knowledge_dir_fails_loud(self):
        """The ONE fail-loud arm of the chain: a target that cannot be NAMED is
        a configuration error, not an absent repo, so it must not degrade."""
        class _Cfg(object):
            @staticmethod
            def require_knowledge_dir():
                return None
        kbsync.config = _Cfg()
        kbgit.git_is_work_tree = _raiser("work-tree probe on an unnamed target")
        self.assertEqual(kbsync._resolve_sync_target(_Args(path=None), "v", "s"),
                         (None, 1))

    def test_a_non_work_tree_is_a_graceful_skip_with_the_verb_wording(self):
        kbgit.git_is_work_tree = lambda t: False
        (target, rc), out, _err = _capture(
            kbsync._resolve_sync_target, _Args(path=KB),
            "kb-git merge-continue", "nothing to continue")
        self.assertEqual((target, rc), (None, 0))
        self.assertEqual(out, "kb-git merge-continue: %s is not a git work "
                              "tree — nothing to continue (local-only).\n" % KB)

    def test_the_package_repo_is_refused_on_stderr_with_rc_one(self):
        kbgit.git_toplevel = lambda t: "/pkg/top"
        (target, rc), out, err = _capture(
            kbsync._resolve_sync_target, _Args(path=KB), "kb-git push",
            "skipping push")
        self.assertEqual((target, rc), (None, 1))
        self.assertEqual(out, "")
        self.assertIn("refusing — target resolves to the agentware package "
                      "repo (/pkg/top)", err)

    def test_the_package_refusal_precedes_the_upstream_check(self):
        """ORDER, on a fixture where BOTH would fire: a package repo with no
        upstream must REFUSE (rc 1), not skip (rc 0). A transposition turns a
        loud refusal into a quiet no-op on the operator's own checkout."""
        kbgit.git_toplevel = lambda t: "/pkg/top"
        kbgit.git_has_server = lambda t: False
        (target, rc), _out, err = _capture(
            kbsync._resolve_sync_target, _Args(path=KB), "kb-git push",
            "skipping push", require_upstream=True)
        self.assertEqual((target, rc), (None, 1))
        self.assertIn("refusing", err)

    def test_the_work_tree_check_precedes_the_package_refusal(self):
        """Also ORDER: a plain directory inside the package checkout is a
        local-only SKIP, because `git_toplevel` on a non-repo is None and the
        refusal would never have matched anyway — but only if the work-tree
        guard ran first."""
        kbgit.git_is_work_tree = lambda t: False
        kbgit.git_toplevel = _raiser("toplevel probe on a non-work-tree")
        (target, rc), out, _err = _capture(
            kbsync._resolve_sync_target, _Args(path=KB), "kb-git push",
            "skipping push")
        self.assertEqual((target, rc), (None, 0))
        self.assertIn("not a git work tree", out)

    def test_an_unresolvable_toplevel_falls_through_rather_than_refusing(self):
        """`top and pkg_top and top == pkg_top` — a None on either side must
        NOT match, or two unresolvable targets would be refused as each other."""
        kbgit.git_toplevel = lambda t: None
        target, rc = kbsync._resolve_sync_target(_Args(path=KB), "v", "s")
        self.assertEqual((target, rc), (KB, 0))

    def test_the_upstream_check_is_skipped_unless_requested(self):
        """merge-continue does NOT require one: it answers anywhere."""
        kbgit.git_has_server = _raiser("upstream probe without require")
        target, rc = kbsync._resolve_sync_target(_Args(path=KB), "v", "s")
        self.assertEqual((target, rc), (KB, 0))

    def test_a_missing_upstream_is_a_graceful_skip_when_requested(self):
        kbgit.git_has_server = lambda t: False
        (target, rc), out, _err = _capture(
            kbsync._resolve_sync_target, _Args(path=KB), "kb-git push",
            "skipping push", require_upstream=True)
        self.assertEqual((target, rc), (None, 0))
        self.assertIn("no upstream tracking branch", out)

    def test_a_missing_path_attribute_is_read_as_absent(self):
        class _Cfg(object):
            @staticmethod
            def require_knowledge_dir():
                return "/resolved/kb"
        kbsync.config = _Cfg()
        target, _rc = kbsync._resolve_sync_target(_Args(), "v", "s")
        self.assertEqual(target, "/resolved/kb")


class CmdKbGitPushTest(SeamRestoringTest):
    """`cmd_kb_git_push` — the flags of today, and one line on stdout."""

    def setUp(self):
        SeamRestoringTest.setUp(self)
        self.seen = []
        kbsync._resolve_sync_target = lambda a, v, s, **k: (KB, 0)
        typedword.push = lambda *a: self.seen.append(a) or "pushed"

    def test_a_none_target_returns_the_resolver_rc_without_pushing(self):
        for rc in (0, 1):
            kbsync._resolve_sync_target = lambda a, v, s, rc=rc, **k: (None, rc)
            typedword.push = _raiser("push on an unresolved target")
            self.assertEqual(
                _capture(kbsync.cmd_kb_git_push, _Args(path=KB))[0], rc)

    def test_the_resolver_is_asked_for_an_upstream(self):
        """push REQUIRES one; merge-continue does not, and the two verbs share
        one resolver — so which of them passes the flag is the difference."""
        seen = []
        kbsync._resolve_sync_target = lambda a, v, s, **k: (seen.append((v, s, k))
                                                            or (KB, 0))
        _capture(kbsync.cmd_kb_git_push, _Args(path=KB))
        self.assertEqual(seen, [("kb-git push", "skipping push",
                                 {"require_upstream": True})])

    def test_the_old_options_have_no_effect(self):
        for more in ({}, dict(on_prose_conflict="pause", max_retries=0)):
            self.assertEqual(_capture(kbsync.cmd_kb_git_push, _Args(path=KB, **more)),
                             (0, "kb-git push: pushed\n", ""))
        self.assertEqual(self.seen, [(KB, False)] * 2)

    def test_as_one_is_handed_on(self):
        _capture(kbsync.cmd_kb_git_push, _Args(path=KB, as_one=True))
        self.assertEqual(self.seen, [(KB, True)])

    def test_only_without_a_path_the_own_folder_is_looked_for(self):
        """With one, the person has said which folder he means."""
        seen = []
        typedword.folder_again = seen.append
        kbsync.config = _Config("/settings/teams/ops")
        _capture(kbsync.cmd_kb_git_push, _Args(path=KB))
        self.assertEqual(seen, [])
        _capture(kbsync.cmd_kb_git_push, _Args(path=None))
        self.assertEqual(seen, ["/settings/teams/ops"])


class _Config:
    """What the settings of this computer say."""

    def __init__(self, kdir):
        self.resolve_knowledge_dir = self.require_knowledge_dir = lambda: kdir


class CmdKbGitMergeContinueTest(SeamRestoringTest):
    """`cmd_kb_git_merge_continue` — it still answers, and nothing waits for it."""

    def setUp(self):
        SeamRestoringTest.setUp(self)
        kbsync._resolve_sync_target = lambda a, v, s, **k: (KB, 0)

    def test_a_none_target_returns_the_resolver_rc_without_continuing(self):
        for rc in (0, 1):
            kbsync._resolve_sync_target = lambda a, v, s, rc=rc, **k: (None, rc)
            self.assertEqual(_capture(kbsync.cmd_kb_git_merge_continue,
                                      _Args(path=None)), (rc, "", ""))

    def test_the_resolver_is_not_asked_for_an_upstream(self):
        """The word answers in a memory without a server too."""
        seen = []
        kbsync._resolve_sync_target = lambda a, v, s, **k: (seen.append((v, s, k))
                                                            or (KB, 0))
        _capture(kbsync.cmd_kb_git_merge_continue, _Args(path=KB))
        self.assertEqual(seen, [("kb-git merge-continue",
                                 "nothing to continue", {})])

    def test_it_says_that_nothing_is_left(self):
        self.assertEqual(
            _capture(kbsync.cmd_kb_git_merge_continue, _Args(path=KB)),
            (0, "kb-git merge-continue: nothing to continue\n", ""))


class OldRebaseTest(SendTestCase):

    def test_the_way_out_of_a_rebase_that_an_older_engine_has_left(self):
        """It had named this word. "Nothing to continue" left every note waiting."""
        self.he({OPS_LIST: lines("his")})
        self.put(OPS_LIST, lines("mine"))
        self.git("commit", "-q", "-am", "mine")
        self.git("fetch", "-q")
        gitenv.git(self.repo, "rebase", "origin/main", ok=False)
        rc, out, _err = _capture(kbsync.cmd_kb_git_merge_continue,
                                 _Args(path=self.path("teams/ops")))
        self.assertEqual(rc, 1)
        self.assertIn("git rebase --continue", out)
        self.assertTrue(os.path.isdir(self.path(".git/rebase-merge")))


class CmdKbGitBranchTest(SendTestCase):
    """`cmd_kb_git_branch` — everybody may ask, only a person may say."""

    def branch(self, name=None, person=False):
        with mock.patch.object(kbsync.personterminal, "is_person_terminal",
                               return_value=person):
            return _capture(kbsync.cmd_kb_git_branch,
                            _Args(path=self.path("teams/ops"), name=name))

    def test_where_it_goes_without_the_password(self):
        code, out, err = self.branch()
        self.assertEqual((code, out), (0, ""))
        self.assertEqual(err, "memfor: this memory is kept on branch main. It goes to "
                         "origin, branch main there (%s).\n" % self.slashes(self.hub))
        self.git("remote", "set-url", "origin", "https://ana:geheim@example.invalid/m")
        self.assertIn("(https://example.invalid/m)", self.branch()[2])
        self.assertNotIn("geheim", self.branch()[2])

    def test_a_name_from_somebody_else_is_refused(self):
        self.first_save()
        self.git("branch", "--track", "topic", "origin/main")
        before = self.noted()
        code, _out, err = self.branch("topic")
        self.assertEqual(code, 125)
        self.assertIn("only a person says this. Type it in a terminal of your own:", err)
        self.assertRegex(err, r"  \S.*agentware(\.cmd)?'? kb-git branch topic\n$")
        self.assertEqual(self.noted(), before)

    def test_a_name_from_a_person_counts(self):
        self.git("branch", "--track", "topic", "origin/main")
        code, _out, err = self.branch("topic", person=True)
        self.assertEqual(code, 0, err)
        self.assertEqual(self.noted()["branch"], "refs/heads/topic")

    def test_no_memory_is_set(self):
        with mock.patch.object(kbsync, "config", _Config(None)):
            self.assertEqual(kbsync.cmd_kb_git_branch(_Args(path=None, name=None)), 1)


class ModuleSurfaceTest(unittest.TestCase):
    """The re-export contract: `_EXPORTS` is imported BY NAME onto the facade,
    where the resident fanout merge-queue gate and the dream repoint step
    resolve these as bare names."""

    def test_every_exported_name_exists(self):
        for name in kbsync._EXPORTS:
            self.assertTrue(hasattr(kbsync, name), "missing export: %s" % name)

    def test_all_mirrors_exports(self):
        self.assertEqual(list(kbsync.__all__), list(kbsync._EXPORTS))

    def test_the_verb_declaration_names_this_module_registrar(self):
        self.assertEqual(kbsync.__verbs__, (("kb-git", 2800, "register_kb_git"),))


if __name__ == "__main__":
    unittest.main()
