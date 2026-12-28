"""What a start asks `agentware_lib.core.mayuse` before it has a record (may_start).

The rest of that module, for a session that has one, is in `test_mayuse.py`.
"""

from tests.unit.core.test_mayuse import Refused, SessionTestCase, mayuse

import os
import unittest


class StartTest(SessionTestCase):
    """may_start(), before a record is written."""

    def refused_start(self, situation, *words, **change):
        before = self.files()
        with self.assertRaises(Refused) as caught:
            mayuse.may_start(self.given(**change))
        self.assertEqual((caught.exception.situation, self.files()), (situation, before))
        for word in words + ("Nothing was started.",):
            self.assertIn(word, str(caught.exception))

    def test_a_member_may_and_nobody_else(self):
        self.write(os.path.join(self.ops, mayuse.MEMORY_LOCK), "{}")
        mayuse.may_start(self.given())  # a locked team can still be read
        self.refused_start("no member", "no longer a member of", ME="bo")
        self.refused_start("id gone", TEAM_ID="id-other")

    def test_the_project_lies_in_no_other_memory(self):
        other = self.second_team()
        for project in (self.shop, "", self.ops):
            mayuse.may_start(self.given(PROJECT=project))
        for project in (other, os.path.join(other, "learnings")):
            self.refused_start("project elsewhere", project, "cannot work there",
                               PROJECT=project)


if __name__ == "__main__":
    unittest.main()
