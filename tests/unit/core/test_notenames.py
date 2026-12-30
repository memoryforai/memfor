"""Owning unit file for `agentware_lib.core.notenames` (R-MOD-06)."""

from tests._paths import REPO_ROOT

import os
import sys
import unittest

SCRIPTS = os.path.join(REPO_ROOT, "scripts")
if SCRIPTS not in sys.path:
    sys.path.insert(0, SCRIPTS)

import agentware_lib.core.kblayout as kblayout  # noqa: E402
import agentware_lib.core.notenames as notenames  # noqa: E402


class LocalTest(unittest.TestCase):

    def test_every_rule_of_the_ignore_contract_is_local(self):
        for name in kblayout.KB_DERIVED_GITIGNORE_RELS + (kblayout.KB_INDEX_LOCK_REL,):
            self.assertTrue(notenames.local(name), name)
        for folder in kblayout.KB_GITIGNORE_DIR_RULES:
            self.assertTrue(notenames.local(folder + "/a/b.md"), folder)

    def test_logs_and_lists_only_at_their_own_place(self):
        for name in ("learnings/logs/keep.md", "logs-notes.md", "projects/p/index.md",
                     "learnings/x-index.md", "work/p/index.json"):
            self.assertFalse(notenames.local(name), name)
        self.assertTrue(notenames.local("work/p/.loop/state"))

    def test_working_files_of_other_programs(self):
        for name in (".a.md.swp", ".a.md.swo", ".swp", ".swo", "~$plan.docx", "~WRL0001.tmp", "._a.md",
                     "Icon\r", ".~lock.plan.odt#", "#a.md#", "a.md~", ".#a.md",
                     ".DS_Store", ".a.md.kate-swp", ".goutputstream-X1Y2Z3",
                     "a.md___jb_tmp___", "a.md___jb_old___",
                     "a.md.sb-1a2b3c4d-Xy12Zz", ".nfs0000000001a2b3c400000001",
                     ".fuse_hidden0000a1b200000001"):
            self.assertTrue(notenames.local("work/p/" + name), name)
        for name in ("a#b.md", "x.swift", "swp.md", ".swat", "a.swp", ".hidden.md", "Icon.md", "WRL1.tmp",
                     "_a.md", ".team-id", "kate-swp.md", "a.kate-swp.md",
                     ".nfs-notes.md", "a.sb-x.md"):
            self.assertFalse(notenames.local("work/p/" + name), name)

    def test_a_file_beside_the_memory_is_not_judged(self):
        self.assertFalse(notenames.local(None))


class OwnPlaceTest(unittest.TestCase):

    def test_what_memfor_writes_goes_by_itself(self):
        """That the list is whole is proven in tests/integration/test_own_places.py."""
        for name in ("work/a.md", "learnings/deep/er/a.md", "fleet/ana.jsonl", "MAIN.md",
                     ".team-id", "skills-proposed/x/SKILL.md", None):
            self.assertTrue(notenames.own_place(name), name)
        for name in ("private/a.md", "a.md", "Work/a.md", "work", "work.md", "my/work/a.md",
                     "MAIN.md/a.md", "", "learnings2/a.md", "logs/a.md"):
            self.assertFalse(notenames.own_place(name), name)


class BadNameTest(unittest.TestCase):

    def test_a_name_from_an_old_archive(self):
        """The attack of task 16, round 37: the index could not be written with it."""
        name = b"work/caf\xe9.md".decode("utf-8", "surrogateescape")
        self.assertFalse(notenames.readable(name))
        self.assertIn("UTF-8", notenames.bad_name(name))
        self.assertTrue(notenames.readable("work/caf\u00e9.md"))

    def test_what_windows_cannot_hold(self):
        for name in ("10:30.md", "what?.md", "aux.md", "CON", "nul.txt", "lpt1.md",
                     "end.", "space ", "a\\b.md", 'q".md', "a|b.md", "<x>.md",
                     "con/plan.md", "a\nb.md", "work./a.md"):
            self.assertIn("Windows", notenames.bad_name(name) or "", name)
        for name in ("console.md", "com10.md", "auxiliary.md", ".dot.md", "a.b.c.md",
                     "nulls/x.md", "caf\u00e9.md"):
            self.assertIsNone(notenames.bad_name(name), name)

    def test_what_linux_cannot_hold(self):
        self.assertIsNone(notenames.bad_name("work/" + "x" * 255))
        self.assertIn("Linux", notenames.bad_name("work/" + "\u00e9" * 128))


class SameNameTest(unittest.TestCase):

    def test_case_and_the_form_of_an_accent(self):
        key = notenames.same_name
        self.assertEqual(key("Notes/Caf\u00e9.md"), key("notes/cafe\u0301.MD"))
        self.assertNotEqual(key("notes/a.md"), key("notes/b.md"))
        self.assertNotEqual(key("cafe.md"), key("caf\u00e9.md"))


if __name__ == "__main__":
    unittest.main()
