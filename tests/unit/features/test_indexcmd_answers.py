"""When `index sync --fix` asks its questions, and what it does with the answers.

The questions come before the lock, so a person who thinks holds up no other
save. Whatever another save registered in the meantime is left alone.

Runner:  python3 -m unittest tests.unit.features.test_indexcmd_answers -v
"""

import builtins
import sys
import unittest

try:
    from tests.unit.features._indexcmd_support import (
        IC, IndexCmdCase, _Args, _captured, _Tty)
except ImportError:  # pragma: no cover - direct-run fallback
    from _indexcmd_support import IC, IndexCmdCase, _Args, _captured, _Tty


class SyncAnswerTests(IndexCmdCase):
    def _ask(self, answer):
        """Let `answer(prompt)` stand in for a person at a terminal."""
        sys.stdin = _Tty("")
        real_input = builtins.input
        builtins.input = answer
        self.addCleanup(setattr, builtins, "input", real_input)

    def test_nobody_is_kept_waiting_while_a_person_answers(self):
        indexlock = IC.index.indexlock
        lock = indexlock._index_lock_path(self.kdir)
        depths = []
        self._ask(lambda prompt="": depths.append(
            indexlock._lock_state(lock)["depth"]) or "")
        rc, _, _ = self.sync(fix=True)
        self.assertEqual((rc, depths), (0, [0] * 4))

    def test_a_file_that_another_save_registered_meanwhile_is_left_alone(self):
        def _answer(prompt=""):
            if "loose-one" in prompt and "tags" in prompt:
                with _captured():
                    IC.cmd_index_add(_Args(
                        id="learn-by-other", title="O", category="learnings",
                        path="learnings/loose-one.md", tags="o", summary="s",
                        created="2026-02-02", last_verified=None, format="text"))
            return ""
        self._ask(_answer)
        rc, out, _ = self.sync(fix=True)
        self.assertEqual((rc, out.count("ADDED entry")), (0, 1))
        ids = [e["id"] for e in self.read_index()["entries"]
               if e["path"] == "learnings/loose-one.md"]
        self.assertEqual(ids, ["learn-by-other"])

    def test_an_input_at_its_end_takes_the_derived_values(self):
        def _at_the_end(prompt=""):
            raise EOFError
        self._ask(_at_the_end)
        rc, out, err = self.sync(fix=True)
        self.assertEqual((rc, err, out.count("ADDED entry")), (0, "", 2))

    def test_a_dry_run_takes_no_lock(self):
        self.patch("_index_lock", lambda kdir: self.fail("a read took the lock"))
        self.assertEqual(self.sync()[0], 0)


if __name__ == "__main__":
    unittest.main()
