"""Owning unit file for `agentware_lib.ops.savehidden` (R-MOD-06).

A new file in a place where memfor does not write waits for a `git add`, and so does one
that a person has taken out of git, or one whose filter has gone.
"""

import json
import os
import shlex
import unittest

from tests.unit.ops._gitenv_support import gitenv
from tests.unit.ops._saver_support import At, SaverTestCase, plain_git
from tests.unit.ops._send_support import SendTestCase

import agentware_lib.core.wholefile as wholefile  # noqa: E402
import agentware_lib.ops.savehidden as savehidden  # noqa: E402
import agentware_lib.ops.savelist as savelist  # noqa: E402
import agentware_lib.ops.saver as saver  # noqa: E402
import agentware_lib.ops.savewaits as savewaits  # noqa: E402
import agentware_lib.ops.typedword as typedword  # noqa: E402

PAY, RULES = "teams/ops/private/pay.md", "teams/ops/.gitattributes"
WAITS = "left out: %s: memfor sends by itself what lies in its own folders."


class AgainstAListTest(SendTestCase):
    """`git add -f` on a file that an ignore list names."""

    KEEP = "teams/ops/work/keep.log"

    def setUp(self):
        super().setUp()
        self.put(".gitignore", "*.log\n")
        self.git("add", ".gitignore")
        self.git("commit", "-q", "-m", "a list")
        self.put(self.KEEP, "wanted\n")
        self.git("add", "-f", self.KEEP)

    def staged(self):
        return self.git("diff", "--cached", "--name-only").split()

    def test_it_is_named_once_and_stays_staged(self):
        for name in ("one.md", "two.md"):
            self.assertSent(self.saves("ops", self.note("ops", name)))
            told = self.told(self.saved)
            self.assertEqual("left out: %s: your ignore list names it" % self.KEEP in told,
                             name == "one.md", told)
            self.assertEqual(self.staged(), [self.KEEP])
            self.assertIsNone(self.there(self.KEEP))
            self.assertIsNotNone(self.there("teams/ops/work/" + name))
        # Nor does `memfor status` say that it waits.
        self.assertEqual(savelist.listed(self.clone, "teams/ops/", self.files()), ([], []))

    def test_the_printed_line_brings_it_to_the_others(self):
        self.saves("ops", self.note("ops", "one.md"))
        line = next(row for row in self.told(self.saved).split("\n") if "git commit" in row)
        plain_git(self.repo, *shlex.split(line)[1:])
        self.assertSent(self.saves("ops", self.note("ops", "two.md")))
        self.assertEqual(self.there(self.KEEP), b"wanted\n")
        self.put(self.KEEP, "more\n")
        self.assertSent(self.saves("ops", self.KEEP))
        self.assertEqual(self.there(self.KEEP), b"more\n")

    def test_another_team_and_taken_back_and_added_again(self):
        self.saves("ui", self.note("ui", "one.md"))
        self.assertIn(self.KEEP, self.told(self.saved))
        self.git("rm", "-q", "--cached", self.KEEP)
        self.assertSaved(self.save("ops", self.note("ops", "two.md")))
        self.git("add", "-f", self.KEEP)
        self.assertIn(self.KEEP, self.told(self.save("ops", self.note("ops", "three.md"))))

    def test_many_are_named_three_at_a_time(self):
        more = [self.put("teams/ops/work/%d.log" % n) for n in range(4)]
        self.git("add", "-f", *more)
        said = [self.told(self.save("ops", self.note("ops", name))).count("your ignore list")
                for name in ("a.md", "b.md", "c.md")]
        self.assertEqual(said, [3, 2, 0])

    def test_a_note_that_got_such_a_name(self):
        """Its deletion goes out, and the save says where the text is now."""
        note = self.note("ops", "long.md", "a text that says something\n")
        self.assertSent(self.saves("ops", note))
        self.move(note, "teams/ops/work/long.log")
        self.git("add", "-f", "teams/ops/work/long.log")
        told = self.told(self.save("ops"))
        self.assertIn("long.log: git ignores it", told)

    def test_it_does_not_hide_that_all_notes_are_gone(self):
        self.assertSent(self.saves("ops", self.note("ops", "one.md")))
        for name in self.files():
            if name.startswith("teams/ops/") and not name.endswith("/.team-id"):
                os.unlink(self.path(name))
        self.assertIn("notes are gone from", self.told(self.save("ops")))
        self.assertIn("teams/ops/work/one.md", self.files())

    def test_a_working_file_leaves_the_index_as_before(self):
        self.put("teams/ops/work/p/.loop/x.log")
        self.git("add", "-f", "teams/ops/work/p/.loop/x.log")
        self.save("ops", self.note("ops", "one.md"))
        self.assertEqual(self.staged(), [self.KEEP])


class HereTest(SaverTestCase):
    """Without a server: a new file lies beside memfor's folders."""

    def setUp(self):
        super().setUp()
        self.put(PAY, "1000\n")
        self.save("ops")
        self.assertNotIn(PAY, self.files())

    def held(self, *files, **words):
        return savehidden.Waits(self.clone).hold(files, **words)

    def note_of_it(self):
        with open(self.clone.own + savehidden._NOTE) as f:
            return json.load(f)

    def test_it_waits_until_a_person_adds_it(self):
        for name in ("n.md", "private/new.md"):
            self.note("ops", name)
            answer = self.save("ops", self.note("ops", "k.md", name))
            told = self.told(answer).replace("private/new.md and 1 more", "private/pay.md")
            self.assertIn(WAITS % PAY, told)
            self.assertIn("type  git add  and its name", told)
            self.assertEqual((answer.state, answer.failed), ("here", False))
        self.save("ui", self.note("ui", "n.md"))
        self.git("add", PAY)
        self.save("ops")
        self.assertIn(PAY, self.files())
        self.assertNotIn("teams/ops/private/new.md", self.files())  # its word was not given

    def test_his_word_outlives_the_save_of_another_team(self):
        """That save leaves staged what waits for a word, so he can also take it back."""
        self.save("ops")
        self.git("add", "-A")
        other = self.note("ui", "n.md")
        self.save("ui", other)
        self.assertEqual(self.files("HEAD") - self.files("HEAD~1"), {other})
        self.assertEqual(self.git("diff", "--cached", "--name-only"), PAY)
        self.git("reset", "-q")
        self.assertIn("left out: " + PAY, self.told(self.save("ops")))
        self.git("add", PAY)
        self.save("ui", self.note("ui", "m.md"))
        self.assertSaved(self.save("ops"), PAY)

    def test_his_word_is_for_the_text_that_he_has_added(self):
        self.git("add", PAY)
        self.put(PAY, "2000\n")
        self.assertIn("left out: " + PAY, self.told(self.save("ops")))
        self.assertIsNone(self.text(PAY))
        self.git("add", PAY)
        self.assertSaved(self.save("ops"), PAY)

    def test_his_word_ends_when_the_file_is_in_git(self):
        """Changes of it go by themselves. Later the file is to be private again."""
        self.git("add", PAY)
        self.assertSaved(self.save("ops"), PAY)
        self.put(PAY, "1500\n")
        self.assertSaved(self.save("ops"), PAY)
        self.git("rm", "-q", "--cached", PAY)
        self.git("commit", "-q", "-m", "mine only")
        self.save("ops")
        self.put(PAY, "2000\n")
        self.assertIn("left out: " + PAY, self.told(self.save("ops")))
        self.assertIsNone(self.text(PAY))

    def test_a_commit_in_the_middle_of_a_save(self):
        """What is known of the files and the commit belong to one moment. With another file
        that waits, and with none: that memfor itself has staged a file is no word of his.
        """
        for number, word in enumerate((
                "status", "ls-files", "config", "add", "rev-parse", "ls-files", "add")):
            if number > 4:
                for path in self.held(PAY, *("teams/ops/work/mine-%d.md" % n
                                             for n in range(number))):
                    os.unlink(self.path(path))
            mine = self.note("ops", "mine-%d.md" % number, "1000\n")
            self.save("ops")
            note = self.note("ops", "n.md", str(number))
            self.put(mine, "2000\n")

            def out(mine=mine):
                self.git("rm", "-q", "--cached", mine)
                self.git("commit", "-q", "-m", "mine only")
            with self.subTest(before=word, number=number):
                with At(out, before=lambda words, word=word: word in words) as at:
                    self.save("ops")
                self.assertTrue(at.done)
                self.assertIsNone(self.text(mine))
                self.assertIn(mine, self.held(mine))
                self.assertEqual(self.text(note), str(number).encode())

    def test_what_the_command_has_written_there_waits_too(self):
        answer = self.save("ops", PAY)
        self.assertEqual(answer.state, "folder")
        self.assertIn("left out: " + PAY, self.told(answer))

    def test_the_commit_of_the_last_look_is_gone_from_git(self):
        """A history that is made anew, and git's old objects are cleaned away."""
        mine = self.note("ops", "mine.md")
        self.save("ops")
        self.git("rm", "-q", "--cached", mine)
        self.git("commit", "-q", "-m", "mine only")
        self.save("ops")
        self.git("checkout", "-q", "--orphan", "anew")
        self.git("commit", "-q", "-m", "one commit")
        self.git("branch", "-q", "-M", "main")
        with open(self.clone.own + savehidden._NOTE, "r+") as f:
            data = json.load(f)
            f.seek(0)
            f.write(json.dumps(dict(data, at="1" * 40)))
            f.truncate()
        self.assertEqual(list(self.held(PAY, mine)), [PAY, mine])

    def test_many_files_need_few_questions(self):
        names = [self.put("teams/ops/private/%d.md" % n) for n in range(300)]
        self.save("ops")
        asked = []
        with At(lambda: None, before=lambda words: asked.append(words)):
            self.assertEqual(len(self.held(*names)), 300)
        self.assertLess(len(asked), 20)

    def test_taken_out_of_git_with_a_commit_by_hand(self):
        """`git rm --cached` and `git commit`, and the line for .gitignore comes later."""
        os.unlink(self.path(PAY))
        mine = self.note("ops", "mine.md")
        self.save("ops")
        self.git("rm", "-q", "--cached", mine)
        self.git("commit", "-q", "-m", "mine only")
        self.put(mine, "2000\n")
        for _ in range(2):
            self.assertIn("left out: %s: you have taken it out of git" % mine, self.told(self.save("ops")))
        self.assertNotIn(mine, self.files())

    def test_a_note_that_is_written_anew_is_no_such_file(self):
        """Deleted by a save of memfor, or by hand, and a command makes a new one."""
        os.unlink(self.path(PAY))
        again = self.note("ops", "again.md")
        self.save("ops")
        os.unlink(self.path(again))
        self.save("ops")
        self.assertSaved(self.save("ops", self.note("ops", "again.md")), again)
        self.git("rm", "-q", again)
        self.git("commit", "-q", "-m", "outdated")
        self.addCleanup(wholefile.begin)
        wholefile.write_whole(self.path(again), "new\n")
        self.assertSaved(self.save("ops", again), again)

    def test_once_it_is_gone_here_too_its_name_is_free(self):
        os.unlink(self.path(PAY))
        mine = self.note("ops", "mine.md")
        self.save("ops")
        self.git("rm", "-q", "--cached", mine)
        self.git("commit", "-q", "-m", "mine only")
        self.assertIn("you have taken it out of git", self.told(self.save("ops")))
        os.unlink(self.path(mine))
        self.save("ops")
        self.assertSaved(self.save("ops", self.note("ops", "mine.md", "new\n")), mine)

    def test_a_commit_by_hand_is_known_without_a_name(self):
        """The attack of task 16: his e-mail stood where memfor does not look. Without a log
        of git the file stays here too.
        """
        for more in ((), ("-c", "core.logAllRefUpdates=false")):
            mine = self.note("ops", "mine%d.md" % len(more))
            self.save("ops")
            self.git("rm", "-q", "--cached", mine)
            self.git("-c", "user.email=ana@elsewhere.invalid", *more, "commit", "-q", "-m", "x")
            with self.subTest(more):
                self.assertIn("you have taken it out of git", self.told(self.save("ops")))
                self.assertNotIn(mine, self.files())

    def taken_out_by(self, step, name):
        """The note `name` is in git; `step(note)` takes it out -> what the next save says."""
        note = self.note("ops", name)
        self.note("ops", "beside-" + name)
        self.save("ops")
        step(note)
        self.assertNotIn(note, self.files())
        self.put(note, "2000\n")
        said = [self.told(self.save("ops", self.note("ops", "later-" + name))) for _ in range(2)]
        self.assertNotIn(note, self.files())
        return said

    def test_taken_out_in_a_step_whose_commit_does_not_say_so(self):
        def amended(note):
            self.git("rm", "-q", "--cached", note)
            self.git("commit", "-q", "--amend", "--no-edit")

        def made_anew(note):
            self.git("reset", "-q", "--soft", "HEAD~1")
            self.git("reset", "-q", "--", note)
            self.git("commit", "-q", "-m", "without it")

        def merged(note):
            self.git("switch", "-q", "-c", "side", "HEAD~1")
            self.git("commit", "-q", "--allow-empty", "-m", "side")
            self.git("switch", "-q", "-")
            self.git("merge", "-q", "--no-commit", "--no-ff", "side")
            self.git("rm", "-q", "--cached", note)
            self.git("commit", "-q", "-m", "merged")

        def without_its_text(note):
            for words in (("rm", "-q", "--cached", note), ("commit", "-q", "-m", "out")):
                self.git(*words)
            self.git("filter-branch", "-f", "--index-filter",
                     "git rm -q --cached --ignore-unmatch " + note, "HEAD")

        os.unlink(self.path(PAY))
        for step in (amended, made_anew, merged, without_its_text):
            with self.subTest(step.__name__):
                for said in self.taken_out_by(step, step.__name__ + ".md"):
                    self.assertIn("you have taken it out of git", said)

    def test_a_reset_alone_takes_nothing_out(self):
        """Whoever takes the last commit back has said nothing about its notes."""
        os.unlink(self.path(PAY))
        mine = self.note("ops", "mine.md")
        self.save("ops")
        self.git("reset", "-q", "HEAD~1")
        self.save("ops")
        self.assertIn(mine, self.files())

    def test_a_new_note_of_a_commit_that_was_taken_back(self):
        """The attack of task 16, round 86: `git reset HEAD~1` and a smaller commit. No save
        has had the note, so nobody has taken it out of git.
        """
        os.unlink(self.path(PAY))
        self.save("ops", self.note("ops", "first.md"))
        mine = self.note("ops", "mine.md")
        self.by_hand("all at once")
        self.git("reset", "-q", "HEAD~1")
        self.put("README.md", "a part\n")
        self.git("add", "README.md")
        self.git("commit", "-q", "-m", "a part")
        self.save("ops", self.note("ops", "second.md"))
        self.save("ops")
        self.assertIn(mine, self.files())

    def test_a_note_with_another_name_leaves_its_old_one_free(self):
        """`git mv` and `git commit`: a new note under the old name is a new note."""
        os.unlink(self.path(PAY))
        old, new = self.note("ops", "log.md", "old words\n"), "teams/ops/log-november.md"
        self.save("ops")
        self.git("mv", old, new)
        self.git("commit", "-q", "-m", "archive")
        self.put(old, "new words\n")
        self.save("ops")
        self.assertLessEqual({old, new}, self.files())

    def test_nobody_is_told_of_it_as_waiting(self):
        self.assertEqual(savewaits.keys_waiting(self.repo, "ops"), [])
        self.git("switch", "-q", "-c", "other")
        self.assertIsNone(savewaits.waiting(self.repo, "ops"))

    def test_another_team_keeps_its_own(self):
        self.save("ui", self.note("ui", "n.md"))
        self.assertIn("left out: " + PAY, self.told(self.save("ops")))

    def test_a_note_that_cannot_be_read_is_none(self):
        """Then git's own log says what was taken out here."""
        mine = self.note("ops", "mine.md")
        self.save("ops")
        self.git("rm", "-q", "--cached", mine)
        self.git("commit", "-q", "-m", "mine only")
        self.save("ops")
        good = self.note_of_it()
        self.assertEqual(good["out"], [mine])
        for text in ("{", "3", "", "[]", '{"at": 3}', *(
                json.dumps(dict(good, **{key: value})) for key in good
                for value in (3, [3], {"x": 3}))):
            with open(self.clone.own + savehidden._NOTE, "w") as f:
                f.write(text)
            with self.subTest(text=text):
                self.assertEqual(list(self.held(PAY, mine)), [PAY, mine])
                self.save("ops", self.note("ops", "n.md", text))
                self.assertIsNone(self.text(PAY))
                self.assertIsNone(self.text(mine))

    def test_nothing_is_written_as_long_as_nothing_changes(self):
        self.save("ops")
        before = os.stat(self.clone.own + savehidden._NOTE).st_mtime_ns
        self.save("ops")
        self.assertEqual(os.stat(self.clone.own + savehidden._NOTE).st_mtime_ns, before)
        self.assertEqual(self.note_of_it(), dict(
            at=self.clone.head(), out=[], made={}, free=[],
            teams={"ops": "id-ops", "ui": "id-ui"}))

    def test_a_filter_that_is_gone(self):
        """The text that git has is encrypted; the next one would not be."""
        os.unlink(self.path(PAY))
        self.git("config", "filter.vault.clean", "tr a-z n-za-m")
        rules, pot = RULES, self.note("ops", "pot.md", "a word\n")
        self.put(rules, "pot.md filter=vault\n")
        self.save("ops")
        self.assertEqual(self.text(pot), b"n jbeq\n")
        self.put(rules, "x -text\n")
        self.git("commit", "-q", "-m", "x", "--", rules)
        self.put(pot, "two words\n")
        for _ in range(2):
            self.assertIn("left out: %s: it is in git through the filter `vault`, and now "
                          "it would go out without it" % pot, self.told(self.save("ops")))
        self.git("add", pot)
        self.assertSaved(self.save("ops"), pot)
        self.put(pot, "three words\n")  # it is in git as plain text now
        self.assertSaved(self.save("ops"), pot)
        self.put(rules, "pot.md filter=vault\n")  # and from here on it is not
        self.save("ops")
        self.put(rules, "x -text\n")
        self.git("commit", "-q", "-m", "x", "--", rules)
        self.put(pot, "four words\n")
        self.assertIn("left out: " + pot, self.told(self.save("ops")))

    def test_the_list_of_the_filter_is_deleted(self):
        """Round 84: git asks the list that its index still has, until the deletion is in."""
        os.unlink(self.path(PAY))
        self.git("config", "filter.vault.clean", "tr a-z n-za-m")
        pot = self.note("ops", "pot.md", "a word\n")
        self.put(RULES, "pot.md filter=vault\n")
        self.save("ops")
        self.assertEqual(self.text(pot), b"n jbeq\n")
        os.unlink(self.path(RULES))
        self.put(pot, "two words\n")
        for n in range(2):
            other = self.note("ops", "other%d.md" % n)
            self.assertIn("left out: %s: it is in git through the filter" % pot,
                          self.told(self.save("ops", other)))
            self.assertEqual((self.text(pot), self.text(other)), (b"n jbeq\n", b"n\n"))
        self.assertNotIn(RULES, self.files())

    def test_a_file_that_the_filter_makes_empty(self):
        """git has one id for all empty texts: that is no sign of a filter."""
        os.unlink(self.path(PAY))
        self.git("config", "filter.none.clean", "true")
        self.put(RULES, "hollow.md filter=none\n")
        self.save("ops", self.note("ops", "hollow.md"))
        note = self.note("ops", "n.md", "")
        self.assertSaved(self.save("ops"), note)
        self.put(note, "now with a word\n")
        self.assertSaved(self.save("ops"), note)

    def test_an_opposite_line_ends_the_filter(self):
        """The attack of task 16, round 36: the older line stands above it still."""
        os.unlink(self.path(PAY))
        self.git("config", "filter.vault.clean", "tr a-z n-za-m")
        rules, pot = RULES, self.note("ops", "pot.md", "a word\n")
        self.put(rules, "*.md -filter\npot.md filter=vault\n")
        self.save("ops")
        self.put(rules, "*.md -filter\n")
        self.git("commit", "-q", "-m", "x", "--", rules)
        self.put(pot, "two words\n")
        self.assertIn("left out: " + pot, self.told(self.save("ops")))
        self.assertEqual(self.text(pot), b"n jbeq\n")


class NewsTest(SendTestCase):

    def private_here(self):
        self.put(PAY, "1000\n")
        self.assertSent(self.saves("ops"))

    def never_sent(self, name=PAY):
        self.saves("ops", self.note("ops", "later.md"))
        self.assertIn(WAITS % name, self.told(self.saved))
        self.assertNotIn(name, self.server("log", "--all", "--name-only", "--format="))

    def test_an_empty_folder_whose_id_was_in_no_commit(self):
        """A note that comes there later goes, and what a list names stays. Only if nobody has
        looked at the folder since its id went does the note wait."""
        self.first_save()
        self.put(".git/info/exclude", "secret.md\n")
        for team, looked in (("ghost", True), ("shade", False)):
            with self.subTest(looked=looked):
                number = self.put("teams/%s/.team-id" % team, "id-%s\n" % team)
                self.put("teams/%s/index.json" % team)
                self.saves("ops", self.note("ops", team + "-1.md"))
                os.unlink(self.path(number))
                if looked:
                    self.saves("ops", self.note("ops", team + "-2.md"))
                goes, _ = self.note(team, "goes.md"), self.note(team, "secret.md")
                self.saves("ops", self.note("ops", team + "-3.md"))
                mine = self.note(team, "mine.md")
                self.saves(team, mine)
                self.assertEqual(sorted(f for f in self.files() if f.startswith("teams/" + team)),
                                 [goes] * looked + [mine])

    def test_a_line_that_goes_counts_no_more_in_memfors_folders(self):
        """Decided on 29 December: whoever puts a private file in there carries the risk.
        As long as git ignores it, it stays.
        """
        ignore, mine = "teams/ops/.gitignore", "teams/ops/work/private/pay.md"
        self.put(ignore, "private/\n")
        self.put(mine, "1000\n")
        self.assertSent(self.saves("ops"))
        self.assertIsNone(self.there(mine))
        self.he({ignore: "\n"})
        self.send()
        self.assertSent(self.saves("ops"))
        self.assertEqual(self.there(mine), b"1000\n")

    def test_a_colleagues_git_writes_it_in_plain(self):
        """Found on 29 December: he takes the line of the filter out, and his next
        `git add -A` sends the file as it lies in his folder. That was his doing; the next
        text of the person here is not. The folder can get a new name at the same time.
        """
        for new in ("teams/ops/private/pay.md", "teams/ux/private/pay.md", "teams/ops/pay.md"):
            with self.subTest(new=new):
                self.setUp()
                self.git("config", "filter.vault.clean", "tr a-z n-za-m")
                self.put(RULES, "private/** filter=vault\n")
                self.put(PAY, "ana earns\n")
                self.git("add", PAY)
                self.assertSent(self.saves("ops"))
                self.assertEqual(self.there(PAY), b"nan rneaf\n")
                gitenv.git(self.his, "pull", "-q", "--ff-only")
                if "/ux/" in new:
                    os.rename(os.path.join(self.his, "teams", "ops"),
                              os.path.join(self.his, "teams", "ux"))
                self.he({new.split("private")[0].split("pay")[0] + ".gitattributes": "\n",
                         new: "ana earns\n", **({} if "private" in new else {PAY: None})})
                self.saves("ui", self.note("ui", "a.md"))
                team = new.split("/")[1]
                for text in ("ben earns\n", "eve earns\n"):
                    self.put(new, text)
                    note = self.note(team, text[:3] + ".md")
                    self.saves(team, note)
                    self.assertIn("left out: %s: it is in git through the filter" % new,
                                  self.told(self.saved))
                    self.assertEqual(self.there(note), b"n\n")
                    self.assertEqual(self.there(new), b"ana earns\n")
                self.git("add", new)
                self.assertSent(self.saves(team), new)
                self.put(new, "from here on for everybody\n")
                self.assertSent(self.saves(team), new)

    def test_a_file_that_a_colleague_has_beside_the_folders_is_no_new_one(self):
        """git has it, so changes of it go as before."""
        self.he({PAY: "his\n"})
        self.send()
        self.put(PAY, "mine\n")
        self.assertSent(self.saves("ops", PAY))
        self.assertEqual(self.there(PAY), b"mine\n")

    def test_a_note_that_somebody_else_has_deleted(self):
        """And that is written anew here: nobody has taken that one out of git."""
        again = self.note("ops", "again.md")
        self.assertSent(self.saves("ops", again))
        self.he({again: None})
        self.git("pull", "-q", "--ff-only")
        self.assertFalse(os.path.exists(self.path(again)))
        self.assertSent(self.saves("ops", self.note("ops", "again.md", "new\n")), again)

    def test_his_word_outlives_a_typed_word(self):
        """The answer says `git add`; `kb-git push` and `pull` take nothing of it back."""
        self.private_here()
        self.he({"teams/ops/work/his.md": "x\n"})
        self.send()
        self.git("add", PAY)
        typedword._first(self.clone, "ops")
        self.assertEqual(self.git("diff", "--cached", "--name-only"), PAY)
        self.saves("ops")
        self.assertEqual(self.there(PAY), b"1000\n")

    def test_the_team_gets_another_name(self):
        self.put(PAY, "1000\n")
        self.assertSent(self.saves("ops", self.note("ops", "n.md")))
        os.rename(os.path.join(self.his, "teams", "ops"),
                  os.path.join(self.his, "teams", "platform"))
        self.he({"teams/platform/work/more.md": "x\n"})
        self.send()
        now = "teams/platform/private/pay.md"
        self.assertEqual(self.read(now), b"1000\n")
        self.saves("platform", self.put("teams/platform/work/n2.md"))
        self.assertIn(WAITS % now, self.told(self.saved))
        self.assertIsNone(self.there(now))

    def test_a_kill_in_the_middle_of_the_move(self):
        self.private_here()
        self.he({"teams/ops/work/his.md": "x\n"})

        def stop():
            raise KeyboardInterrupt()
        with At(stop, after=lambda words: "merge" in words):
            with self.assertRaises(KeyboardInterrupt):
                self.send()
        self.never_sent()


if __name__ == "__main__":
    unittest.main()
