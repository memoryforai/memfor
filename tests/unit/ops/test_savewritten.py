"""Owning unit file for `agentware_lib.ops.savewritten` (R-MOD-06).

What a person reads after each command stands in `tests/integration/test_writers_save.py`,
and the end of a command in `tests/unit/features/test_aftercommand.py`.
"""

import os
import unittest
from unittest import mock

from tests._paths import link_folder
from tests.unit.ops._send_support import OPS_LIST, SendTestCase, lines

import agentware_lib.core.startrecord as startrecord  # noqa: E402
import agentware_lib.core.wholefile as wholefile  # noqa: E402
import agentware_lib.ops.fetchedlook as fetchedlook  # noqa: E402
import agentware_lib.ops.saveanswer as saveanswer  # noqa: E402
import agentware_lib.ops.savebranch as savebranch  # noqa: E402
import agentware_lib.ops.saver as saver  # noqa: E402
import agentware_lib.ops.savewritten as savewritten  # noqa: E402
from tests.unit.ops._gitenv_support import gitenv  # noqa: E402

ONE, LISTED = "teams/ops/learnings/one.md", "teams/registry.json"


class SavewrittenTest(SendTestCase):

    def setUp(self):
        super().setUp()
        self.first_save()
        self.addCleanup(wholefile.begin)
        self.addCleanup(saver.FAULTS.clear)
        wholefile.begin()

    def writes(self, name, text="n\n"):
        os.makedirs(os.path.dirname(self.path(name)), exist_ok=True)
        wholefile.write_whole(self.path(name), text)

    def test_only_files_of_this_memory_are_named(self):
        self.writes(ONE)
        wholefile.write_whole(os.path.join(self.home, "x.md"), "x")
        self.assertEqual(savewritten.files_for_git(self.clone, self.repo), {ONE: b"n\n"})
        self.assertEqual(savewritten.files_for_git(gitenv.Clone(self.home), self.home),
                         {"x.md": b"x"})

    def test_a_file_behind_a_link_that_leads_out_is_named(self):
        """git cannot have it, so the save has to say so."""
        out = os.path.join(self.tmp, "elsewhere")
        os.makedirs(out)
        os.makedirs(self.path("teams/ops"), exist_ok=True)
        link_folder(out, self.path("teams/ops/learnings"))
        self.writes(ONE)
        self.assertEqual(savewritten.files_for_git(self.clone, self.repo), {ONE: b"n\n"})

    def test_a_note_is_named_before_the_lists(self):
        self.assertEqual(savewritten.note_first(["teams/ops/.schema", OPS_LIST, ONE]),
                         [ONE, OPS_LIST, "teams/ops/.schema"])

    def test_a_file_beside_the_teams_goes_along(self):
        for name in (ONE, LISTED):
            self.writes(name, "{}\n")
        save = savewritten.Save(self.repo, "ops", {ONE: b"{}\n", LISTED: b"{}\n"},
                                title=lambda files: "chore(ops): two", beside=(LISTED,),
                                me=fetchedlook.Me("ana", "mac-a"))
        self.assertEqual(save.run(0), (
            ["memfor: saved and sent: %s and 1 more." % ONE,
             "memfor: you are not in the member list of this memory. To be in it:\n      "
             "  " + self.register()], 0))
        self.assertEqual((self.there(LISTED), self.log()[0]), (b"{}\n", "chore(ops): two"))

    def register(self):
        import agentware_lib.core.say as say
        return say.suggest(["agentware", "--repo", savebranch.where(self.clone), "team",
                            "register", "NAME", "--handle", "HANDLE"])

    def test_a_text_that_lies_aside_changes_the_exit_code(self):
        self.he({OPS_LIST: lines("his")})
        self.writes(OPS_LIST, lines("mine"))
        save = savewritten.Save(self.repo, "ops", {OPS_LIST: lines("mine")})
        said, code = save.run(0)
        self.assertEqual(code, savewritten.ASIDE, said)

    def test_a_fault_of_ours_leaves_the_exit_code(self):
        self.writes(ONE)
        save = savewritten.Save(self.repo, "ops", {ONE: b"n\n"})
        with mock.patch.object(saver, "save", side_effect=ZeroDivisionError("x")):
            said, code = save.run(3)
        self.assertEqual(code, 3)
        self.assertIn("memfor itself has failed", said[0])

    def test_a_refusal_in_the_save_is_no_success(self):
        self.writes(ONE)
        for before, after in ((0, 1), (3, 3)):
            save = savewritten.Save(self.repo, "ops", {ONE: b"n\n"})
            with mock.patch.object(saver, "save", side_effect=startrecord.Refused("lost start")):
                said, code = save.run(before)
            self.assertEqual(code, after, said)
            self.assertIn("written: %s." % ONE, said[0])

    def test_a_refusal_after_the_save_and_after_the_send(self):
        """What is true of the note by then is said."""
        self.writes(ONE)
        for of, name, want in ((savewritten.savesend, "send", "memfor: saved: %s. " % ONE),
                               (saveanswer, "lines", "memfor: saved and sent: %s." % ONE)):
            save = savewritten.Save(self.repo, "ops", {ONE: b"n\n"})
            with mock.patch.object(of, name, side_effect=startrecord.Refused("lost start")):
                said, code = save.run(0)
            self.assertEqual((code, said[0][:len(want)]), (1, want), said)


if __name__ == "__main__":
    unittest.main()
