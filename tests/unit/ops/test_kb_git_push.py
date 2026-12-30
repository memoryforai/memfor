"""KbGitPushTest, KbGitProseMergeTest -- split from `test_kb_git` (task 58).

See `tests.unit.ops._kb_git_support` for the
shared header.
"""

from tests.unit.ops._kb_git_support import (  # noqa: F401
    HAVE_GIT, _init_repo, _run, _seed_entry, _write_entry, load_cli, os,
    run_cli, shutil, tempfile, unittest)


@unittest.skipUnless(HAVE_GIT, "git not available")
class KbGitPushTest(unittest.TestCase):
    """Task 4.1 — push with deterministic derived-file conflict resolution."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="agentware-test-kbpush-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.cli = load_cli()

    def _mk(self, name):
        return os.path.join(self.tmp, name)

    def _build_frontmatter_kb(self, repo):
        """A valid KB (frontmatter entries + rebuilt derived files), committed."""
        for sub in ("learnings", "projects", "configurations", "prompts",
                    "references", "skills"):
            os.makedirs(os.path.join(repo, sub), exist_ok=True)
        _write_entry(self.cli, repo, _seed_entry("alpha"))
        data, _rosters, errors = self.cli.rebuild_kb(repo)
        self.assertEqual(errors, [], "seed rebuild must be clean")
        self.assertIsNotNone(data)
        _run(repo, "add", "-A")
        _run(repo, "commit", "-q", "-m", "seed kb")

    def _clone(self, name, bare):
        clone = self._mk(name)
        _run(self.tmp, "clone", "-q", bare, clone)
        _run(clone, "config", "user.email", "test@example.com")
        _run(clone, "config", "user.name", "Test")
        return clone

    def _add_learning_and_commit(self, repo, eid):
        """Add a NEW learning + regenerate derived files + commit (the per-agent flow)."""
        _write_entry(self.cli, repo, _seed_entry(eid))
        _data, _r, errors = self.cli.rebuild_kb(repo)
        self.assertEqual(errors, [])
        _run(repo, "add", "-A")
        _run(repo, "commit", "-q", "-m", "add %s" % eid)

    def _ids_in(self, repo):
        """Entry-id set recovered from frontmatter across all entry files."""
        ids = set()
        for rel in self.cli.scan_entry_files(repo):
            fm = self.cli.read_entry_frontmatter(os.path.join(repo, rel))
            if fm.get("id"):
                ids.add(fm["id"])
        return ids

    def test_non_repo_is_noop_local_only(self):
        plain = self._mk("plain")
        os.makedirs(plain)
        code, out, err = run_cli(["kb-git", "push", "--path", plain], plain)
        self.assertEqual(code, 0, err)  # C-4: degrade, never block
        self.assertIn("not a git work tree", out)

    def test_no_upstream_skips(self):
        repo = _init_repo(self._mk("local"))
        code, out, err = run_cli(["kb-git", "push", "--path", repo], repo)
        self.assertEqual(code, 0, err)
        self.assertIn("no upstream", out)

    def test_clean_fast_forward_push(self):
        bare = self._mk("ff.git")
        _run(self.tmp, "init", "-q", "--bare", bare)
        _run(bare, "symbolic-ref", "HEAD", "refs/heads/main")
        seed = _init_repo(self._mk("ff-seed"), with_commit=False)
        self._build_frontmatter_kb(seed)
        _run(seed, "remote", "add", "origin", bare)
        _run(seed, "push", "-q", "-u", "origin", "main")
        clone = self._clone("ff-clone", bare)
        self._add_learning_and_commit(clone, "beta")
        code, out, err = run_cli(["kb-git", "push", "--path", clone], clone)
        self.assertEqual(code, 0, err)
        self.assertIn("pushed", out)

    def test_concurrent_adds_resolve_via_rebuild(self):
        """Two clones add DIFFERENT learnings; the 2nd push auto-resolves (no agent)."""
        bare = self._mk("conc.git")
        _run(self.tmp, "init", "-q", "--bare", bare)
        _run(bare, "symbolic-ref", "HEAD", "refs/heads/main")
        seed = _init_repo(self._mk("conc-seed"), with_commit=False)
        self._build_frontmatter_kb(seed)
        _run(seed, "remote", "add", "origin", bare)
        _run(seed, "push", "-q", "-u", "origin", "main")

        clone_a = self._clone("conc-a", bare)
        clone_b = self._clone("conc-b", bare)

        # Clone A adds + pushes first (clean fast-forward).
        self._add_learning_and_commit(clone_a, "bravo")
        ca, oa, ea = run_cli(["kb-git", "push", "--path", clone_a], clone_a)
        self.assertEqual(ca, 0, ea)

        # Clone B adds a DIFFERENT learning while A has moved the server on. The
        # lists of each folder are not in git, so only two different files meet:
        # they are merged beside the folder, and NOTHING is lost (asserted below).
        self._add_learning_and_commit(clone_b, "charlie")
        cb, ob, eb = run_cli(["kb-git", "push", "--path", clone_b], clone_b)
        self.assertEqual(cb, 0, eb)
        self.assertIn("pushed", ob)

        # A fresh clone of the remote has BOTH learnings; the rebuilt index is
        # valid; nothing was lost.
        final = self._clone("conc-final", bare)
        ids = self._ids_in(final)
        self.assertIn("learn-bravo", ids)
        self.assertIn("learn-charlie", ids)
        self.assertIn("learn-alpha", ids)
        # The derived index is internally consistent after the deterministic merge.
        data, _r, errors = self.cli.rebuild_kb(final)
        self.assertEqual(errors, [])
        self.assertTrue(self.cli.git_is_clean(final),
                        "rebuild on the merged remote is a no-op (derived files "
                        "already canonical)")


@unittest.skipUnless(HAVE_GIT, "git not available")
class KbGitProseMergeTest(unittest.TestCase):
    """What is left of the merge that stopped half-way: a word that still answers.

    Two texts for one line end on the shelf now; see `tests/unit/ops/test_saver.py`,
    `test_shelf.py` and `tests/integration/test_two_clones.py`.
    """

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="agentware-test-kbprose-")
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def _mk(self, name):
        return os.path.join(self.tmp, name)

    def test_merge_continue_non_repo_is_noop_local_only(self):
        plain = self._mk("plain")
        os.makedirs(plain)
        code, out, err = run_cli(
            ["kb-git", "merge-continue", "--path", plain], plain)
        self.assertEqual(code, 0, err)  # C-4: degrade, never block
        self.assertIn("not a git work tree", out)
