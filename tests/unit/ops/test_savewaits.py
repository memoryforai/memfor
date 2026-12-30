"""What is written and cannot go into git now: agentware_lib.ops.savewaits.

Run: python3 -m unittest tests.unit.ops.test_savewaits -v
"""

import os

from tests.unit.ops._saver_support import SaverTestCase

import agentware_lib.ops.savewaits as savewaits  # noqa: E402

NOTE = "teams/ops/work/new.md"
KEY = "AKIA" + "ABCDEFGHIJKLMNOP"


class WaitingTest(SaverTestCase):

    def test_nothing_is_in_the_way(self):
        self.put(NOTE)
        self.assertIsNone(savewaits.waiting(self.repo, "ops"))

    def test_the_reason_and_the_files(self):
        self.git("switch", "-q", "-c", "other")
        self.save("ops")
        self.git("switch", "-q", "main")
        self.save("ops")
        self.put(NOTE)
        self.git("switch", "-q", "other")
        refusal, files = savewaits.waiting(self.repo, "ops")
        self.assertEqual((refusal.parts["open"], files), ("other", [NOTE]))

    def test_only_what_would_go_by_itself(self):
        self.save("ops")
        self.put("teams/ops/private.md")
        self.git("switch", "-q", "-c", "other")
        self.assertIsNone(savewaits.waiting(self.repo, "ops"))

    def test_it_changes_nothing_and_takes_no_lock(self):
        self.put(NOTE)
        before = os.stat(self.clone.own + "/index").st_mtime_ns
        self.write(self.clone.own + "/index.lock", "")
        self.assertIsNone(savewaits.waiting(self.repo, "ops"))
        self.assertEqual(os.stat(self.clone.own + "/index").st_mtime_ns, before)

    def test_the_notes_with_a_key(self):
        self.put(NOTE, "use %s for it\n" % KEY)
        rows = savewaits.keys_waiting(self.repo, "ops")
        self.assertIn(NOTE, str(rows))
        self.assertNotIn(KEY, str(rows))

    def test_a_folder_without_git(self):
        self.assertIsNone(savewaits.waiting(self.home, None))
        self.assertEqual(savewaits.keys_waiting(self.home, None), [])
