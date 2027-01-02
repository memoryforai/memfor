"""Owning unit file for `agentware_lib.ops.savelook` (R-MOD-06).

A colleague takes something back, makes the memory anew or gives its branch another
name. Nothing that he has taken out may ever come back from this clone, and no line
that is printed may do it either.
"""

import json
import os
import re
import unittest
from unittest import mock

from tests.unit.ops._gitenv_support import gitenv
from tests.unit.ops._send_support import OPS_LIST, SendTestCase, lines

import agentware_lib.core.config as config  # noqa: E402
import agentware_lib.core.config.mysettings as mysettings  # noqa: E402
import agentware_lib.ops.fetchedlook as fetchedlook  # noqa: E402
import agentware_lib.ops.savebranch as savebranch  # noqa: E402
import agentware_lib.ops.savelook as savelook  # noqa: E402
import agentware_lib.ops.savesend as savesend  # noqa: E402

SECRET = "teams/ops/work/login.md"


class LookTestCase(SendTestCase):

    def clean_the_logs(self):
        self.git("reflog", "expire", "--expire=now", "--all")

    def rename(self, name, old="main"):
        self.server("branch", "-m", old, name)

    def waits(self, situation, *words):
        """The next save is not sent, for this reason, and its note is not lost."""
        sent = self.saves("ops", self.note("ops", "later.md"))
        self.assertWaits(sent, situation, *words)
        self.assertTrue(self.text("teams/ops/work/later.md"))
        return self.words(sent)


class SeenTest(LookTestCase):

    def test_every_state_that_this_clone_has_had(self):
        first = self.git("rev-parse", "HEAD")
        self.first_save()
        second = self.server("rev-parse", "main")
        third = self.he({OPS_LIST: lines("his")})
        self.assertSent(self.saves("ops"))
        seen = savelook.seen(self.clone, self.noted(), self.git("rev-parse", "HEAD"))
        self.assertEqual(seen, {first, second, third})

    def test_with_cleaned_logs_the_note_still_knows_the_last_one(self):
        self.first_save()
        self.clean_the_logs()
        self.git("update-ref", "-d", savebranch.SERVER)
        self.git("update-ref", "-d", "refs/remotes/origin/main")
        now = self.git("rev-parse", "HEAD")
        self.assertEqual(savelook.seen(self.clone, self.noted(), now), {now})

    def test_each_look_notes_what_both_have(self):
        self.save("ops")
        note = {k: v for k, v in self.noted().items() if k != "state"}
        savebranch.keep(self.clone, note)
        now = self.git("rev-parse", "HEAD")
        self.assertEqual(savelook.look(self.clone, note, now, now), now)
        self.assertEqual(self.noted()["state"], now)

    def test_what_went_to_another_place_was_never_there(self):
        self.first_save()
        now = self.git("rev-parse", "HEAD")
        note = dict(self.noted(), elsewhere=["the setting", now])
        self.assertNotIn(now, savelook.seen(self.clone, note, now))


class TakenBackTest(LookTestCase):

    def test_a_state_that_the_server_no_longer_has(self):
        for clean in (False, True):
            with self.subTest(clean=clean):
                self.he({SECRET: "geheim %s\n" % clean})
                self.assertSent(self.saves("ops"))
                if clean:
                    self.clean_the_logs()
                gitenv.git(self.his, "reset", "-q", "--hard", "HEAD~1")
                gitenv.git(self.his, "push", "-q", "-f")
                said = self.waits("taken back", "somebody has taken back what", "his",
                                  "To bring them back, type,")
                self.assertIn("git pull --no-rebase --ff --no-edit origin main", said)
                self.assertNotIn(str(clean).encode(), self.there(SECRET) or b"")
                self.git("push", "-q", "origin", "main")  # it was a mistake

    def test_my_own_unsent_commit_may_be_taken_back(self):
        self.first_save()
        self.save("ops", self.note("ops", "mine.md"))
        self.git("reset", "-q", "--soft", "origin/main")
        self.assertSent(self.saves("ops", self.note("ops", "n.md")), "teams/ops/work/mine.md")

    def test_made_anew(self):
        self.he({SECRET: "geheim\n"})
        self.assertSent(self.saves("ops"))
        new = self.anew(SECRET)
        said = self.waits("taken back, made anew", "This clone and branch main on the "
                          "server have no common beginning", "do not mix the two")
        self.assertNotRegex(said, r"git (pull|push|merge)")
        self.assertIn("-new\n", said)
        self.assertEqual(self.server("rev-parse", "main"), new)

    def test_made_anew_and_nothing_here_knows_of_a_server(self):
        self.anew("teams/ui/work/list.md")
        self.clean_the_logs()
        self.git("update-ref", "-d", "refs/remotes/origin/main")
        self.waits("made anew", "not sent: this clone and branch main")


class BranchGoneTest(LookTestCase):

    def test_it_has_a_new_name_and_nothing_was_taken_out(self):
        self.first_save()
        self.rename("trunk")
        said = self.waits("branch gone", "is no longer on the server. Its main branch is "
                          "trunk now. If this memory goes on there")
        self.assertIn("git config branch.main.merge refs/heads/trunk", said)
        self.assertEqual(self.server("branch", "--format=%(refname:short)"), "trunk")

    def test_the_server_names_no_main_one(self):
        self.first_save()
        self.rename("trunk")
        self.server("symbolic-ref", "HEAD", "refs/heads/nowhere")
        self.waits("branch gone, no main one", "Ask who knows why. It has: trunk. If",
                   "refs/heads/NAME")

    def test_the_new_one_lacks_something(self):
        """Nobody can know why, so no line is printed that would bring it back."""
        self.he({SECRET: "geheim\n"})
        self.assertSent(self.saves("ops"))
        self.server("update-ref", "refs/heads/main", "main~1")
        self.rename("trunk")
        said = self.waits("branch gone, clone anew", "Its main branch is trunk now. Clone "
                          "anew", "git clone -b trunk ")
        self.assertNotIn("git config", said)
        self.assertNotIn("no common beginning", said)

    def test_git_here_has_forgotten_the_old_one(self):
        """`git fetch -p`: then nothing shows that nothing was taken out."""
        self.first_save()
        self.rename("trunk")
        self.git("fetch", "-q", "-p")
        self.waits("branch gone, clone anew", "Its main branch is trunk now. Clone anew")

    def test_something_was_taken_back_and_fetched_before_the_new_name(self):
        self.he({SECRET: "geheim\n"})
        self.assertSent(self.saves("ops"))
        self.server("update-ref", "refs/heads/main", "main~1")
        self.git("fetch", "-q")
        self.rename("trunk")
        self.waits("branch gone, clone anew", "Its main branch is trunk now. Clone anew")

    def test_the_new_one_was_made_anew(self):
        self.first_save()
        self.anew("teams/ui/work/list.md", branch="trunk")
        self.server("symbolic-ref", "HEAD", "refs/heads/trunk")
        self.server("update-ref", "-d", "refs/heads/main")
        self.waits("branch gone, clone anew", "This clone and trunk there have no common "
                   "beginning: somebody has made this memory anew", "git clone -b trunk ")

    def test_several_that_hold_a_memory(self):
        self.he({SECRET: "geheim\n"})
        self.assertSent(self.saves("ops"))
        gitenv.git(self.his, "push", "-q", "origin", "main~1:refs/heads/mem",
                   "main~1:refs/heads/pr")
        self.he({"src/main.c": "int main;\n"}, push=("-q", "origin", "main:code"))
        gitenv.git(self.his, "switch", "-q", "--orphan", "site")
        self.he_page()
        self.server("symbolic-ref", "HEAD", "refs/heads/site")
        self.server("update-ref", "-d", "refs/heads/main")
        self.waits("branch gone, clone anew", "Its main branch is site now. Clone anew",
                   "These branches there hold a memory: mem, pr. To clone",
                   "git clone -b NAME ")

    def he_page(self):
        with open(os.path.join(self.his, "index.html"), "w") as f:
            f.write("a page\n")
        gitenv.git(self.his, "add", "-A")
        gitenv.git(self.his, "commit", "-q", "-m", "page")
        gitenv.git(self.his, "push", "-q", "origin", "site")

    def test_no_branch_there_holds_a_memory(self):
        self.first_save()
        gitenv.git(self.his, "switch", "-q", "--orphan", "site")
        self.he_page()
        self.server("symbolic-ref", "HEAD", "refs/heads/site")
        self.server("update-ref", "-d", "refs/heads/main")
        said = self.waits("branch gone, no memory there", "No branch there holds a memory.")
        self.assertNotIn("git clone", said)

    def test_an_emptied_server_is_not_filled(self):
        self.first_save()
        self.server("update-ref", "-d", "refs/heads/main")
        self.waits("empty server", "it has no branch at all", "git push origin main")
        self.assertEqual(self.server("for-each-ref"), "")

    def test_a_new_server_that_never_had_a_branch(self):
        hub = os.path.join(self.tmp, "new.git")
        gitenv.git(self.tmp, "init", "-q", "--bare", "-b", "main", hub)
        self.git("remote", "remove", "origin")
        self.git("remote", "add", "origin", self.slashes(hub))
        self.git("config", "branch.main.remote", "origin")
        self.git("config", "branch.main.merge", "refs/heads/main")
        self.hub = hub
        self.assertSent(self.saves("ops", self.note("ops", "n.md")), "teams/ops/work/n.md")


class OtherPlaceTest(LookTestCase):

    def go_to(self, goal):
        note = dict(self.noted(), goal="refs/heads/" + goal, look="refs/remotes/origin/main")
        return savelook.look(self.clone, note, self.git("rev-parse", "HEAD"),
                             self.server("rev-parse", goal)), note

    def test_it_holds_all_that_this_clone_has_had(self):
        self.first_save()
        self.server("branch", "trunk", "main")
        base, note = self.go_to("trunk")
        self.assertEqual(base, self.server("rev-parse", "trunk"))
        self.assertNotIn("look", note)

    def test_it_does_not(self):
        self.first_save()
        self.server("branch", "trunk", "main~1")
        with self.assertRaises(gitenv.NotYet) as caught:
            self.go_to("trunk")
        self.assertEqual(caught.exception.situation, "other name")

    def test_other_work_there(self):
        self.first_save()
        self.he({"src/main.c": "int main;\n"})
        self.waits("other work there", "src")
        self.assertFalse(os.path.exists(self.path("src")))


class BeginningsTest(LookTestCase):

    def test_only_who_began_empty_may_meet(self):
        other = self.anew("teams/ui/work/list.md", branch="other")
        gitenv.git(self.repo, "fetch", "-q", "origin")
        self.save("ops")
        ours = self.git("rev-parse", "HEAD")
        note = self.noted()
        self.assertFalse(savelook.apart(self.clone, note, ours, None))
        self.assertFalse(savelook.apart(self.clone, note, ours, ours))
        self.assertTrue(savelook.apart(self.clone, note, ours, other))
        note["empty"] = True  # all here has to be memfor's own: it is not
        self.assertTrue(savelook.apart(self.clone, note, ours, other))
        with mock.patch.object(savelook, "foreign", return_value=None):
            self.assertFalse(savelook.apart(self.clone, note, ours, other))

    def test_the_commit_of_a_person_is_named(self):
        self.first_save()
        up = self.git("rev-parse", "HEAD")
        self.save("ops", self.note("ops", "n.md"))
        self.assertIsNone(savelook.foreign(self.clone, "HEAD", up))
        self.note("ops", "mine.md")
        self.by_hand("my own")
        self.save("ops", self.note("ops", "o.md"))
        self.assertRegex(savelook.foreign(self.clone, "HEAD", up),
                         r"^[0-9a-f]{7,} \(my own\)$")


class RenamedHereTest(LookTestCase):
    """I give a team another name, and the others do not know that yet."""

    def renamed(self, how="commit"):
        self.first_save()
        self.git("mv", "teams/ui", "teams/ux")
        if how == "commit":
            self.git("commit", "-q", "-m", "ui is ux")

    def on_the_server(self, *more):
        names = self.server("ls-tree", "-r", "--name-only", "main").split("\n")
        self.assertEqual([n for n in names if n.startswith("teams/u")],
                         sorted(["teams/ux/.team-id", "teams/ux/work/list.md", *more]))

    def test_the_new_name_goes_to_the_others(self):
        for how in ("commit", "only staged"):
            with self.subTest(how):
                self.renamed(how)
                self.assertSent(self.saves("ux", self.note("ux", "a.md")), "teams/ux/work/a.md")
                self.on_the_server("teams/ux/work/a.md")
            SendTestCase.setUp(self)

    def test_what_a_colleague_writes_meanwhile_stands_in_the_new_folder(self):
        self.renamed()
        self.he({"teams/ui/work/list.md": lines("his"), "teams/ui/work/his.md": "his\n"})
        self.put("teams/ux/work/list.md", lines("one", "mine"))
        self.assertSent(self.saves("ux", "teams/ux/work/list.md"))
        self.on_the_server("teams/ux/work/his.md")
        self.assertEqual(self.there("teams/ux/work/list.md"), lines("his", "mine"))
        self.assertEqual(self.read("teams/ux/work/his.md"), b"his\n")
        self.assertFalse(os.path.exists(self.path("teams/ui/work/his.md")))
        self.he({"teams/ux/work/more.md": "more\n"})  # his next pull is an ordinary one

    def test_both_have_renamed_it(self):
        """The name that reached the server first stands."""
        self.renamed()
        gitenv.git(self.his, "pull", "-q", "--ff-only")
        gitenv.git(self.his, "mv", "teams/ui", "teams/web")
        self.he({"teams/web/work/his.md": "his\n"})
        self.saves("ops", self.note("ops", "b.md"))
        self.assertEqual(self.sent.state, "sent", self.words(self.sent))
        names = self.server("ls-tree", "-r", "--name-only", "main")
        self.assertIn("teams/web/work/list.md", names)
        self.assertNotIn("teams/ui/", names)
        self.assertNotIn("teams/ux/", names)

    def test_a_locked_team_is_found_under_its_new_name(self):
        self.renamed()
        self.he({"teams/ui/.memory-lock.json": '{"who": "ben", "computer": "b", '
                 '"since": "2026-12-26T09:12:00Z", "why": "moving", "start": ""}'})
        note = self.note("ux", "a.md")
        sent = self.saves("ux", note, me=fetchedlook.Me("ana", "macbook", ""))
        self.assertIn("ben", self.words(sent))
        self.assertIsNone(self.there(note))
        self.assertEqual(self.read(note), b"n\n")

    def test_a_file_whose_place_is_taken_keeps_the_old_one(self):
        self.put("teams/ux/work/list.md", "another\n")
        self.by_hand()
        rev = savelook._called(self.clone, self.git("rev-parse", "HEAD"), {"ui": "ux"})
        self.assertEqual((self.text("teams/ui/work/list.md", rev),
                          self.text("teams/ux/work/list.md", rev),
                          self.text("teams/ux/.team-id", rev)),
                         (lines(), b"another\n", b"id-ui\n"))


class PrivateTest(LookTestCase):
    """The attack of task 16, round 74: a colleague has taken a note out of git because it
    is private now, and my change of it would bring it back for everybody.
    """
    PAY = "teams/ops/work/pay.md"
    MINE = "a\nb\nana earns 5000\n"

    def setUp(self):
        super().setUp()
        self.first_save()

    def ends(self, place, pay=PAY):
        """He takes `pay` out with a line in the list `place`; I have changed it and save.
        The rest goes in any case, and my text stays in my folder.
        """
        self.assertSent(self.saves("ops", self.put(pay, "a\nb\nc\n")))
        self.he({pay: None, place: os.path.basename(pay) + "\n"})
        self.put(pay, self.MINE)
        sent = self.saves("ops", pay, self.note("ops", "with-" + os.path.basename(pay)))
        self.assertIsNotNone(self.there("teams/ops/work/with-" + os.path.basename(pay)))
        self.assertEqual(self.read(pay), self.MINE.encode())
        return self.words(sent)

    def test_it_stays_on_this_computer_and_is_named(self):
        for n, place in enumerate((".gitignore", "teams/ops/.gitignore",
                                   "teams/ops/work/.gitignore")):
            with self.subTest(place):
                pay = "teams/ops/work/pay%d.md" % n
                self.assertIn("left out: %s: the others have made it private" % pay,
                              self.ends(place, pay))
                self.assertNotIn(pay, self.files())
                self.assertNotIn("ana earns", self.server("log", "-p", "--all"))
                for text in ("one\n", "two\n"):  # nobody's news wait for it
                    self.he({"teams/ui/work/news%d.md" % n: text}, title="news")
                    self.assertSent(self.saves("ops"))
                    self.assertEqual(self.read("teams/ui/work/news%d.md" % n), text.encode())
                self.assertEqual(self.read(pay), self.MINE.encode())

    def test_without_such_a_line_the_changed_text_goes_as_before(self):
        self.ends("teams/ui/.gitignore")
        self.assertEqual(self.there(self.PAY), self.MINE.encode())

    def made_private(self, more=None):
        """I have changed the note, and he has taken it out; my folder has no news of it."""
        self.assertSent(self.saves("ops", self.put(self.PAY, "a\nb\nc\n")))
        self.he({self.PAY: None, ".gitignore": "pay.md\n", **(more or {})})
        self.put(self.PAY, self.MINE)

    def nowhere(self):
        self.assertIsNone(self.there(self.PAY))
        self.assertNotIn("ana earns", self.server("log", "-p", "--all"))
        self.assertEqual(self.read(self.PAY), self.MINE.encode())

    def test_a_pull_does_not_bring_it_back(self):
        """The attack of task 16, round 86: the next save sent what the pull had merged."""
        self.made_private()
        self.save("ops")
        pulled = savesend.pull(self.repo, "ops")
        self.assertIn("left out: %s: the others" % self.PAY, self.words(pulled))
        for n in range(2):
            note = self.note("ops", "after%d.md" % n)
            self.assertSent(self.saves("ops", note))
            self.assertEqual(self.there(note), b"n\n")
            self.nowhere()

    def test_nor_does_the_next_save_while_the_news_wait(self):
        """Round 86 as well: his line of the ignore list has not come into my folder yet."""
        self.made_private({"teams/ui/work/open.md": "his\n"})
        self.put("teams/ui/work/open.md", "mine, and not saved\n")
        for n in range(3):
            note = self.note("ops", "note%d.md" % n)
            sent = self.saves("ops", note)
            self.assertIn("left out: %s: the others" % self.PAY, self.words(sent))
            self.assertEqual(self.there(note), b"n\n")
            self.nowhere()
            savesend.pull(self.repo, "ops")
        self.assertIn(self.PAY, self.git("status", "--porcelain", "-uall"))  # no line here
        self.git("add", self.PAY)  # now he knows it: that is his word
        self.assertNotIn("left out", self.words(self.saves("ops")))
        self.assertEqual(self.there(self.PAY), self.MINE.encode())

    def test_beside_a_commit_of_a_person_nothing_goes(self):
        """Taken out in one more commit, the text would still go along in the history."""
        self.made_private()
        self.put("README.md", "by hand\n")
        self.git("add", "README.md")
        self.git("commit", "-q", "-m", "mine", "--", "README.md")
        for ask in (self.saves, lambda team: savesend.pull(self.repo, team)):
            said = self.words(ask("ops"))
            self.assertIn("the others have taken %s out of git" % self.PAY, said)
            self.assertIn("(mine) waits beside your text", said)
            self.assertNotIn("stays only in this folder", said)
            self.nowhere()
        self.saves("ops", as_one=True)
        self.assertEqual(self.there("README.md"), b"by hand\n")
        self.nowhere()

    def test_a_note_that_i_have_moved_there_goes_with_the_next_save(self):
        self.he({".gitignore": "archive/\n"})
        old, new = "teams/ops/work/list.md", "teams/ops/work/archive/list.md"
        text = self.read(old)
        os.makedirs(os.path.dirname(self.path(new)))
        self.move(old, new)
        said = self.words(self.saves("ops"))
        self.assertIn("The next save deletes %s for the others" % old, said)
        self.assertIn("give %s another name" % new, said)
        self.assertEqual((self.there(old), self.there(new)), (text, None))
        self.assertEqual(self.read(new), text)
        self.saves("ops")  # his line is here now, and a move behind it may be meant
        self.assertIsNone(self.there(old))
        self.assertIn("left out: %s: git ignores it" % new, self.told(self.saved))
        self.assertEqual(self.read(new), text)

    def test_a_line_that_i_have_taken_out_myself_holds_nothing(self):
        self.put(".gitignore", "draft.md\n")
        self.by_hand("a list")
        self.git("push", "-q")
        self.put(".gitignore", "x\n")
        self.git("commit", "-q", "-m", "no longer", "--", ".gitignore")
        self.assertSent(self.saves("ops", self.note("ops", "draft.md")))
        self.assertIsNotNone(self.there("teams/ops/work/draft.md"))

    def test_a_new_note_that_a_line_of_theirs_names(self):
        """It was never there. By hand git would have asked for `add -f`."""
        self.he({".gitignore": "draft.md\n"})
        sent = self.saves("ops", self.note("ops", "draft.md"), self.note("ops", "b.md"))
        self.assertIn("left out: teams/ops/work/draft.md", self.words(sent))
        self.assertIsNone(self.there("teams/ops/work/draft.md"))
        self.assertIsNotNone(self.there("teams/ops/work/b.md"))


class NewCloneTest(LookTestCase):

    def parts(self, **setting):
        self.save("ops")
        with mock.patch.dict(os.environ, setting):
            return savelook.new_clone(self.clone, self.noted())

    def test_a_free_name_and_the_whole_address(self):
        os.mkdir(self.repo + "-new")
        self.git("remote", "set-url", "origin", "../hub.git")
        parts = self.parts()
        self.assertEqual(parts["fresh"], self.clone.top + "-new2")
        self.assertEqual(parts["address"], self.slashes(self.hub))
        self.assertEqual((parts["take"], parts["pointer"], parts["memory"]),
                         ("main", "--set-org-root", self.clone.top + "-new2"))

    def test_a_direct_pointer_to_a_team(self):
        parts = self.parts(**{config.CONFIG_KEY: self.path("teams/ops")})
        self.assertEqual((parts["pointer"], parts["memory"]),
                         ("--set-knowledge-dir", self.clone.top + "-new/teams/ops"))

    def test_a_pointer_to_another_memory(self):
        parts = self.parts(**{config.CONFIG_KEY: self.home})
        self.assertEqual(parts["pointer"], "--set-org-root")

    def test_a_flat_memory(self):
        flat = self.folder("flat")
        gitenv.git(flat, "init", "-q", "-b", "main")
        os.mkdir(os.path.join(flat, "learnings"))
        self.write(os.path.join(flat, "learnings", "a.md"), "a\n")
        gitenv.git(flat, "add", "-A")
        gitenv.git(flat, "commit", "-q", "-m", "x")
        clone = gitenv.Clone(flat)
        self.assertTrue(clone.flat)
        self.assertEqual(savelook._setting(clone, clone.top + "-new"),
                         ("--set-knowledge-dir", clone.top + "-new"))

    def test_the_address_shows_no_password(self):
        self.save("ops")
        self.git("remote", "set-url", "origin", "https://ana:geheim@example.invalid/n.git")
        said = self.words(mock.Mock(notes=[], news=None, why=(
            "made anew", savelook.new_clone(self.clone, self.noted()))))
        self.assertTrue(re.search(r"git clone -b main https://example.invalid/n.git ", said))
        self.assertNotIn("geheim", said)


class EnteredTest(LookTestCase):
    """`memfor setup` has entered this memory: only its own word leads to a new folder."""

    def setUp(self):
        super().setUp()
        os.makedirs(os.path.dirname(mysettings.path()), exist_ok=True)
        self.write(mysettings.path(), json.dumps({"format": 1, "repositories": {
            "work": {"folder": self.repo, "teams": {}}}}))

    def test_made_anew(self):
        self.first_save()
        self.anew(OPS_LIST)
        said = self.waits("taken back, made anew")
        self.assertRegex(said, r"memfor\S* setup repo work \S*%s-new'?$"
                         % re.escape(os.path.basename(self.repo)))
        self.assertNotIn("--set-", said)

    def test_taken_back(self):
        self.first_save()
        self.server("update-ref", "refs/heads/main", "main~1")
        said = self.waits("taken back")
        self.assertRegex(said, r"memfor\S* setup repo work NEW-FOLDER\n")
        self.assertNotIn("--set-", said)

    def test_an_emptied_server(self):
        self.first_save()
        self.server("update-ref", "-d", "refs/heads/main")
        said = self.waits("empty server")
        self.assertRegex(said, r"memfor\S* setup repo work --address \S*hub\.git")
        self.assertNotIn("git push", said)

    def test_a_login_in_the_address_is_not_printed_as_a_line(self):
        self.save("ops")
        self.git("remote", "set-url", "origin", "https://ana:geheim@example.invalid/n.git")
        parts = savelook._fill_again(self.clone, self.noted())
        self.assertEqual(parts["ways"], ["send_back"])
        self.assertNotIn("geheim", str(parts))

    def test_settings_that_cannot_be_read_or_name_another_memory(self):
        self.save("ops")
        for text in ("{ rubbish", json.dumps({"format": 1, "repositories": {
                "other": {"folder": self.home, "teams": {}}}})):
            self.write(mysettings.path(), text)
            self.assertIsNone(savelook._entered(self.clone))
            self.assertEqual(savelook.new_clone(self.clone, self.noted())["ways"],
                             ["name_new"])


if __name__ == "__main__":
    unittest.main()
