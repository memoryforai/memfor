"""Owning unit file for `agentware_lib.ops.kbsync` — task 99 wave 8 (R-MOD-06).

The nothing-lost gate, and that `kb-git push` brings together what two people have
written, lists included. The handlers with their guards are in `test_kbsync_handlers`;
the shared header is `_kbsync_support`. How something is sent, and how often it is
tried, is `test_savesend`.
"""

import json

from tests.unit.ops._kbsync_support import (  # noqa: F401
    SeamRestoringTest, _Args, _capture, _raiser, index, kbsync, staging, unittest)
from tests.unit.ops._send_support import SendTestCase


class NothingLostGateTest(SeamRestoringTest):
    """`kb_nothing_lost_gate` (C-2) — the mechanical superset check that runs on
    the resolved work tree BEFORE the network push."""

    def test_rejects_invalid_frontmatter(self):
        index.build_index_from_frontmatter = lambda t: ({"entries": []},
                                                        ["bad fm"])
        ok, note = kbsync.kb_nothing_lost_gate("/kb", ["ORIG_HEAD"])
        self.assertFalse(ok)
        self.assertIn("invalid frontmatter after merge", note)

    def test_rejects_an_invalid_index(self):
        index.build_index_from_frontmatter = lambda t: ({"entries": []}, [])
        index.validate_index = lambda t, d: ["dup id"]
        ok, note = kbsync.kb_nothing_lost_gate("/kb", ["ORIG_HEAD"])
        self.assertFalse(ok)
        self.assertIn("index invalid after merge", note)

    def test_rejects_a_merge_that_drops_a_parent_id(self):
        index.build_index_from_frontmatter = lambda t: (
            {"entries": [{"id": "learn-a"}]}, [])
        index.validate_index = lambda t, d: []
        staging.git_entry_ids_at_ref = lambda t, ref: {"learn-a", "learn-b"}
        ok, note = kbsync.kb_nothing_lost_gate("/kb", ["ORIG_HEAD"])
        self.assertFalse(ok)
        self.assertIn("would DROP entry id(s): learn-b", note)

    def test_passes_when_the_merge_is_a_superset(self):
        index.build_index_from_frontmatter = lambda t: (
            {"entries": [{"id": "learn-a"}, {"id": "learn-b"}]}, [])
        index.validate_index = lambda t, d: []
        staging.git_entry_ids_at_ref = lambda t, ref: {"learn-a"}
        ok, note = kbsync.kb_nothing_lost_gate("/kb", ["ORIG_HEAD"])
        self.assertTrue(ok)
        self.assertIn("2 merged id(s)", note)

    def test_an_unresolvable_parent_is_skipped_not_counted_as_empty(self):
        """A parent whose ref does not resolve (a server that is not known here yet)
        returns None and must be SKIPPED. Counting it as an empty
        set would make the superset check vacuously pass."""
        index.build_index_from_frontmatter = lambda t: (
            {"entries": [{"id": "learn-a"}]}, [])
        index.validate_index = lambda t, d: []
        seen = []

        def _ids(t, ref):
            seen.append(ref)
            return None if ref == "@{upstream}" else {"learn-a"}
        staging.git_entry_ids_at_ref = _ids
        ok, note = kbsync.kb_nothing_lost_gate("/kb",
                                               ["ORIG_HEAD", "@{upstream}"])
        self.assertTrue(ok)
        self.assertIn("1 parent id(s)", note)
        self.assertEqual(seen, ["ORIG_HEAD", "@{upstream}"])

    def test_a_falsy_parent_ref_is_skipped_without_a_git_call(self):
        index.build_index_from_frontmatter = lambda t: ({"entries": []}, [])
        index.validate_index = lambda t, d: []
        staging.git_entry_ids_at_ref = _raiser("git_entry_ids_at_ref on None")
        ok, _note = kbsync.kb_nothing_lost_gate("/kb", [None, ""])
        self.assertTrue(ok)

    def asked(self, base, mine, theirs, merged):
        """The gate about sets of ids, as the saver asks: nothing is on the disk."""
        index.build_index_from_frontmatter = _raiser("the work tree")
        return kbsync.kb_nothing_lost_gate("/kb", [mine, theirs], base=base,
                                           merged=merged)

    def test_what_one_side_has_deleted_may_be_missing(self):
        for mine, theirs in (({"a"}, {"a", "b"}), ({"a", "b"}, {"a"}), ({"a"}, {"a"})):
            self.assertTrue(self.asked({"a", "b"}, mine, theirs, {"a"})[0])
        self.assertTrue(self.asked({"a"}, {"a"}, set(), set())[0])  # the last entry

    def test_what_nobody_has_deleted_may_not(self):
        for base, mine, theirs in (({"a", "b"}, {"a", "b"}, {"a", "b"}),
                                   ({"a"}, {"a", "b"}, {"a"}), ({"a"}, {"a"}, {"b"}),
                                   (None, {"a"}, {"a", "b"})):
            ok, note = self.asked(base, mine, theirs, {"a"})
            self.assertFalse(ok, (base, mine, theirs))
            self.assertIn("would DROP entry id(s): b", note)


class PushOnceOrderTest(SendTestCase):
    """Two people have added notes, and an older engine keeps the lists in git."""

    ENTRY = "---\nid: learn-%s\ntitle: %s\n---\ntext\n"
    INDEX = "teams/ops/index.json"

    def test_all_derived_conflicts_reach_the_resolver(self):
        """Both have another index.json in git. It is made anew from the notes, never
        put together line by line, and nobody finds a list on the shelf."""
        for name in ("a", "b"):
            text = self.ENTRY % (name, name)
            files = {"teams/ops/learnings/%s.md" % name: text,
                     self.INDEX: '{"entries": ["only %s"]}\n' % name}
            if name == "a":
                self.he(files)
                continue
            for path, words in files.items():
                self.put(path, words)
            self.by_hand("mine")
        self.assertEqual(_capture(kbsync.cmd_kb_git_push,
                                  _Args(path=self.path("teams/ops"))),
                         (0, "kb-git push: pushed\n", ""))
        for name in ("a", "b"):
            self.assertEqual(self.there("teams/ops/learnings/%s.md" % name),
                             (self.ENTRY % (name, name)).encode())
        with open(self.path(self.INDEX), encoding="utf-8") as f:
            ids = {entry["id"] for entry in json.load(f)["entries"]}
        self.assertEqual(ids, {"learn-a", "learn-b"})
        self.assertEqual(self.kept("index.json"), [])


if __name__ == "__main__":
    unittest.main()
