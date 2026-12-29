"""Owning unit file for `agentware_lib.ops.savehidden` (R-MOD-06).

The attack of task 16: a line of .gitignore kept a file here, the news of the others took
the line away or gave the folder another name, and the next save sent the file.
"""

import json
import os
import unittest

from tests.unit.ops._saver_support import At, SaverTestCase
from tests.unit.ops._send_support import SendTestCase

import agentware_lib.ops.savehidden as savehidden  # noqa: E402
import agentware_lib.ops.saver as saver  # noqa: E402

PAY, IGNORE = "teams/ops/private/pay.md", "teams/ops/.gitignore"


class HereTest(SaverTestCase):
    """Without a server: what git ignored at the last save."""

    def setUp(self):
        super().setUp()
        self.put(IGNORE, "private/\n")
        self.put(PAY, "1000\n")
        self.save("ops")
        self.assertNotIn(PAY, self.files())

    def by_a_hand(self, text="\n"):
        """The line is gone, and the commit that took it away is there."""
        self.put(IGNORE, text)
        self.git("commit", "-q", "-m", "x", "--", IGNORE)

    def held(self, *files, **words):
        return savehidden.Rules(self.clone).hold(files, [])

    def note_of_it(self):
        with open(self.clone.own + savehidden._NOTE) as f:
            return json.load(f)

    def test_it_waits_until_a_person_adds_it(self):
        self.by_a_hand()
        for name in ("n.md", "private/new.md"):
            self.note("ops", name)
            answer = self.save("ops", self.note("ops", "k.md", name))
            told = self.told(answer).replace("private/new.md and 1 more", "private/pay.md")
            self.assertIn("left out: %s: git has ignored it here until now: the line "
                          "`private/` of %s is gone" % (PAY, IGNORE), told)
            self.assertEqual((answer.state, answer.failed), ("here", False))
        self.save("ui", self.note("ui", "n.md"))
        self.git("add", PAY)
        self.save("ops")
        self.assertIn(PAY, self.files())
        self.assertNotIn("teams/ops/private/new.md", self.files())  # its word was not given
        self.assertEqual(self.note_of_it()["released"], [])

    def test_his_word_outlives_the_save_of_another_team(self):
        """That save takes back what lies staged."""
        self.by_a_hand()
        self.save("ops")
        self.git("add", PAY)
        self.save("ui", self.note("ui", "n.md"))
        self.assertEqual(self.git("diff", "--cached", "--name-only"), "")
        self.assertSaved(self.save("ops"), PAY)

    def test_whoever_takes_out_the_line_here_means_it(self):
        self.put(IGNORE, "\n")
        self.assertSaved(self.save("ops"), PAY)
        self.assertSaved(self.save("ops", self.put("teams/ops/private/b.md")),
                         "teams/ops/private/b.md")

    def test_an_exception_that_is_added_here_is_meant_too(self):
        self.put(IGNORE, "private/*\n!private/pay.md\n")
        self.assertSaved(self.save("ops"), PAY)

    def test_an_exception_for_a_line_that_is_gone(self):
        self.by_a_hand("a\n")
        self.assertIn("left out: " + PAY, self.told(self.save("ops")))
        self.put(IGNORE, "a\n!private/\n")
        self.assertSaved(self.save("ops"), PAY)

    def test_a_file_of_lines_that_is_missing_as_a_whole_is_no_wish(self):
        os.unlink(self.path(IGNORE))
        self.assertIn("left out: " + PAY, self.told(self.save("ops")))
        self.assertIsNone(self.text(PAY))
        self.assertIn("left out: " + PAY, self.told(self.save("ops")))

    def test_another_line_that_is_added_here_is_no_wish(self):
        self.by_a_hand()
        self.put(IGNORE, "\ndrafts/\n")
        self.assertIn("left out: " + PAY, self.told(self.save("ops")))

    def test_what_the_command_has_written_there_waits_too(self):
        self.by_a_hand()
        answer = self.save("ops", PAY)
        self.assertEqual(answer.state, "folder")
        self.assertIn("left out: " + PAY, self.told(answer))

    def test_the_commit_of_the_last_look_is_gone_from_git(self):
        """A history that is made anew, and git's old objects are cleaned away."""
        self.save("ops", self.note("ops", "n.md"))
        self.put(IGNORE, "a\n")
        self.git("checkout", "-q", "--orphan", "anew")
        self.git("add", IGNORE)
        self.git("commit", "-q", "-m", "one commit")
        self.git("branch", "-q", "-M", "main")
        with open(self.clone.own + savehidden._NOTE, "r+") as f:
            data = json.load(f)
            f.seek(0)
            f.write(json.dumps(dict(data, at="1" * 40)))
            f.truncate()
        self.assertEqual(list(self.held(PAY)), [PAY])

    def test_many_files_and_many_lines_need_few_questions(self):
        names = [self.put("teams/ops/private/%d.md" % n) for n in range(300)]
        lines = "".join("folder-%d/\n" % n for n in range(100))
        self.put(IGNORE, "private/\n" + lines)
        self.save("ops")
        self.by_a_hand("a\n")
        asked = []
        with At(lambda: None, before=lambda words: asked.append(words)):
            self.assertEqual(len(self.held(*names)), 300)
        self.assertLess(len(asked), 20)

    def test_a_line_that_comes_back_counts_by_itself(self):
        """And whoever takes it out then means it."""
        self.by_a_hand()
        self.save("ops")
        self.assertTrue(self.note_of_it()["kept"][".gitignore"])
        self.put(IGNORE, "private/\n")
        self.assertEqual(self.told(self.save("ops")), "")
        self.assertEqual(self.note_of_it()["kept"][".gitignore"], {})
        self.put(IGNORE, "x\n")
        self.assertSaved(self.save("ops"), PAY)

    def test_a_line_that_kept_nothing_here_goes_for_good(self):
        """Else nobody could make `drafts/` common again without a word for each file."""
        self.put(IGNORE, "private/\ndrafts/\n")
        self.save("ops")
        self.by_a_hand("private/\n")
        self.save("ops")
        self.assertSaved(self.save("ops", self.put("teams/ops/drafts/a.md")),
                         "teams/ops/drafts/a.md")

    def test_a_list_that_ignores_all_but_the_notes(self):
        self.put(IGNORE, "*\n!*/\n!*.md\n!.gitignore\n!.team-id\nprivate/\n")
        self.put("teams/ops/x.dat")
        self.assertSaved(self.save("ops"))
        self.by_a_hand("a\n")
        answer = self.save("ops", self.note("ops", "new.md"))
        self.assertIn("teams/ops/new.md", self.files())
        self.assertIn("left out: teams/ops/private/pay.md and 1 more", self.told(answer))
        self.assertNotIn("teams/ops/x.dat", self.files())

    def test_taken_out_of_git_with_a_commit_by_hand(self):
        """`git rm --cached` and `git commit`, and the line for .gitignore comes later."""
        mine = self.note("ops", "mine.md")
        self.save("ops")
        self.git("rm", "-q", "--cached", mine)
        self.git("commit", "-q", "-m", "mine only")
        self.put(mine, "2000\n")
        for _ in range(2):
            self.assertIn("left out: %s: git has ignored it here until now: you have taken "
                          "it out of git" % mine, self.told(self.save("ops")))
        self.assertNotIn(mine, self.files())

    def test_a_note_that_is_written_anew_is_no_such_file(self):
        """Deleted by a save of memfor, or by a commit of somebody else."""
        again = self.note("ops", "again.md")
        self.save("ops")
        os.unlink(self.path(again))
        self.save("ops")
        self.assertSaved(self.save("ops", self.note("ops", "again.md")), again)
        os.unlink(self.path(again))
        self.git("-c", "user.email=ben@example.invalid", "commit", "-q", "-m", "x", "--", again)
        self.assertSaved(self.save("ops", self.note("ops", "again.md")), again)

    def test_a_list_that_git_leaves_out_of_the_folder_counts(self):
        self.git("sparse-checkout", "init", "--no-cone")
        self.git("sparse-checkout", "set", "/*", "!" + IGNORE)
        self.assertFalse(os.path.exists(self.path(IGNORE)))
        self.save("ops", self.note("ops", "n.md"))
        self.assertNotIn(PAY, self.files())
        self.assertEqual(self.note_of_it()["kept"][".gitignore"], {})

    def test_nobody_is_told_of_it_as_waiting(self):
        self.by_a_hand()
        self.assertEqual(saver.keys_waiting(self.repo, "ops"), [])
        self.git("switch", "-q", "-c", "other")
        self.assertIsNone(saver.waiting(self.repo, "ops"))

    def test_another_team_keeps_its_own(self):
        self.by_a_hand()
        self.save("ui", self.note("ui", "n.md"))
        self.assertIn("left out: " + PAY, self.told(self.save("ops")))

    def test_a_note_that_cannot_be_read_is_none(self):
        for text in ("{", "3", '{"at": 3, "kept": [4], "ignored": 3, "released": [4]}',
                     '{"at": "%s", "kept": {".gitignore": 3}}' % ("0" * 40)):
            with open(self.clone.own + savehidden._NOTE, "w") as f:
                f.write(text)
            with self.subTest(text=text):
                self.assertEqual(self.held(PAY), {})
                self.save("ops", self.note("ops", "n.md", text))

    def test_nothing_is_written_as_long_as_nothing_changes(self):
        self.save("ops")
        before = os.stat(self.clone.own + savehidden._NOTE).st_mtime_ns
        self.save("ops")
        self.assertEqual(os.stat(self.clone.own + savehidden._NOTE).st_mtime_ns, before)
        self.assertEqual(self.note_of_it()["ignored"], ["teams/ops/private/"])

    def test_a_filter_that_is_gone(self):
        """The text that git has is encrypted; the next one would not be."""
        self.git("config", "filter.vault.clean", "tr a-z n-za-m")
        rules, pot = "teams/ops/.gitattributes", self.note("ops", "pot.md", "a word\n")
        self.put(rules, "pot.md filter=vault\n")
        self.save("ops")
        self.assertEqual(self.text(pot), b"n jbeq\n")
        self.put(rules, "x -text\n")
        self.git("commit", "-q", "-m", "x", "--", rules)
        self.put(pot, "two words\n")
        for _ in range(2):
            self.assertIn("left out: %s: it would go out without its filter `vault`: the line "
                          "`pot.md filter=vault` of %s is gone" % (pot, rules),
                          self.told(self.save("ops")))
        self.git("add", pot)
        self.assertSaved(self.save("ops"), pot)
        self.put(pot, "three words\n")  # it is in git as plain text now
        self.assertSaved(self.save("ops"), pot)


class NewsTest(SendTestCase):

    def private_here(self, ignore=IGNORE, line="private/\n"):
        self.put(ignore, line)
        self.put(PAY, "1000\n")
        self.assertSent(self.saves("ops"))

    def never_sent(self, name=PAY):
        self.saves("ops", self.note("ops", "later.md"))
        self.assertIn("left out: %s: git has ignored it" % name, self.told(self.saved))
        self.assertNotIn(name, self.server("log", "--all", "--name-only", "--format="))

    def test_a_colleague_takes_the_line_out(self):
        self.private_here()
        self.he({IGNORE: "\n"})
        self.send()
        self.never_sent()

    def test_both_add_a_line(self):
        """Both lines stay, as in a log."""
        self.he({IGNORE: "a\nprivate/\n"})
        self.send()
        self.he({IGNORE: "a\nprivate/\ndrafts/\n"})
        self.put(IGNORE, "a\nprivate/\nsecret/\n")
        self.put("teams/ops/secret/k.md")
        self.assertSent(self.saves("ops"))
        self.assertEqual(sorted(self.there(IGNORE).split()),
                         [b"a", b"drafts/", b"private/", b"secret/"])
        self.assertSent(self.saves("ops", self.note("ops", "n.md")))
        self.assertIsNone(self.there("teams/ops/secret/k.md"))

    def open_line(self, text):
        """Her line is only in the open folder, and another team has been saved since."""
        self.assertSent(self.saves("ops", self.note("ops", "n.md")))
        self.put(IGNORE, text)
        self.put(PAY, "1000\n")
        self.assertSent(self.saves("ui", self.note("ui", "n.md")))

    def test_an_open_list_that_theirs_replaces(self):
        """git takes no news over a file of hers: so she has to clear the way for them."""
        self.open_line("private/\n")
        self.he({IGNORE: "x\n"})
        os.unlink(self.path(IGNORE))
        self.git("pull", "-q", "--ff-only")
        self.never_sent()

    def test_an_open_line_that_theirs_replaces(self):
        self.he({IGNORE: "a\n"})
        self.send()
        self.open_line("a\nprivate/\n")
        self.he({IGNORE: "a\nx\n"})
        self.git("checkout", "-q", "--", IGNORE)
        self.git("pull", "-q", "--ff-only")
        self.never_sent()

    def test_an_open_list_that_is_gone(self):
        self.open_line("private/\n")
        os.unlink(self.path(IGNORE))
        self.never_sent()

    def test_a_list_that_ignores_itself_and_that_theirs_replaces(self):
        """git writes over an ignored file without a word."""
        mine = "teams/ops/private/.gitignore"
        self.first_save()
        self.put(mine, "*\n")
        self.put(PAY, "1000\n")
        self.assertSent(self.saves("ui", self.note("ui", "n.md")))
        self.he({mine: "x\n"})
        self.git("pull", "-q", "--ff-only")
        self.assertEqual(self.read(mine), b"x\n")
        self.never_sent()

    def test_a_list_in_a_folder_that_is_ignored_does_not_count(self):
        self.put(IGNORE, "private/\n")
        self.put("teams/ops/private/.gitignore", "n.md\n")
        self.assertSent(self.saves("ops"))
        os.unlink(self.path("teams/ops/private/.gitignore"))
        name = self.note("ops", "n.md")
        self.assertSent(self.saves("ops", name), name)
        self.assertEqual([line for line in savehidden.Rules(self.clone).here[IGNORE[10:]]
                          if "n.md" in line], [])

    def test_an_open_line_that_she_takes_out_again(self):
        self.open_line("drafts/\nprivate/\n")
        self.put(IGNORE, "drafts/\n")
        self.saves("ops")
        self.assertEqual(self.there(PAY), b"1000\n")

    def test_an_open_list_and_the_command_brings_theirs(self):
        self.open_line("private/\n")
        self.he({IGNORE: "x\n"})
        self.send()
        self.assertSent(self.saves("ops", self.note("ops", "later.md")))
        self.assertEqual(self.read(IGNORE), b"private/\nx\n")
        self.assertIsNone(self.there(PAY))

    def test_the_team_gets_another_name(self):
        with open(self.clone.common + "/info/exclude", "a") as f:
            f.write("/teams/ops/private/\n")
        self.put(PAY, "1000\n")
        self.assertSent(self.saves("ops", self.note("ops", "n.md")))
        os.rename(os.path.join(self.his, "teams", "ops"),
                  os.path.join(self.his, "teams", "platform"))
        self.he({"teams/platform/more.md": "x\n"})
        self.send()
        now = "teams/platform/private/pay.md"
        self.assertEqual(self.read(now), b"1000\n")
        self.saves("platform", self.put("teams/platform/n2.md"))
        self.assertIn("left out: " + now, self.told(self.saved))
        self.assertIsNone(self.there(now))

    def test_a_kill_in_the_middle_of_the_move(self):
        self.private_here()
        self.he({IGNORE: "\n"})

        def stop():
            raise KeyboardInterrupt()
        with At(stop, after=lambda words: "merge" in words):
            with self.assertRaises(KeyboardInterrupt):
                self.send()
        self.never_sent()


if __name__ == "__main__":
    unittest.main()
