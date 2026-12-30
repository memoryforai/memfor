"""git's own lock, and a copy of the index: agentware_lib.ops.saveindex.

Run: python3 -m unittest tests.unit.ops.test_saveindex -v
"""

import contextlib
import os
import shutil
import signal
import subprocess
import sys
import unittest
from unittest import mock

from tests.unit.ops._gitenv_support import SCRIPTS, gitenv
from tests.unit.ops._saver_support import At, SaverTestCase, Watch

import agentware_lib.ops.saveindex as saveindex  # noqa: E402
import agentware_lib.ops.saverundo as saverundo  # noqa: E402

NOTE = "teams/ops/work/new.md"
KNOWN = "teams/ops/work/list.md"
real = saveindex.Held._create


class IndexTestCase(SaverTestCase):

    def setUp(self):
        super().setUp()
        self.index, self.lock, self.merging = (
            self.clone.own + n for n in ("/index", "/index.lock", "/MERGE_HEAD"))

    def person(self, more, *words):
        """What git says to a person who types this; in setUp() his settings."""
        if more[:1] in ("[", "\t"):
            return super().person(more)
        return subprocess.run([shutil.which("git"), more, *words], cwd=self.repo,
                              stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT)

    def staged(self):
        """What the person's index has beside the last commit."""
        return self.person("diff", "--cached", "--name-status").stdout.decode().split()

    def is_open(self):
        return os.path.exists(self.merging)

    def met(self):
        """A merge of the branch `his` beside a held lock. git before 2.46 leaves it open
        with nothing merged; a newer one ends at once, and what the old one leaves is
        written down by hand.
        """
        done = self.person("merge", "his")
        said = done.stdout.decode()
        self.assertIn("Unable to write index", said)
        if done.returncode == 128:
            self.assertIn("fatal: Unable to write index", said)
            self.assertFalse(self.is_open())
            self.write(self.merging, self.person("rev-parse", "his").stdout.decode())
        else:
            self.assertIn("then commit the result", said)
        self.assertTrue(self.is_open())

    def nothing_left(self):
        self.assertFalse(os.path.exists(self.lock))
        self.assertEqual([n for n in os.listdir(self.clone.memfor) if "index" in n], [])


class HeldTest(IndexTestCase):

    def test_a_rebase_never_meets_the_lock(self):
        """The attack of task 16, round 85: git takes the lock anew for each commit of it, so
        one that memfor held only to look broke the rebase off.
        """
        for folder, open_ in (("rebase-merge", True), ("rebase-apply", True),
                              ("rebase-merge", False)):
            at = os.path.join(self.clone.own, folder)
            os.makedirs(at)
            self.write(at + ("/head-name" if open_ else "/autostash"), "x\n")
            taken = []
            with self.subTest(folder, open=open_), mock.patch.object(
                    saveindex.Held, "_create", lambda held: taken.append(1) or real(held)):
                with (self.assertRaises(saveindex.Open) if open_
                      else contextlib.nullcontext()), saveindex.held(self.clone):
                    pass
                self.assertEqual(bool(taken), not open_)
            shutil.rmtree(at)

    def test_a_question_takes_no_lock_of_a_person_s_index(self):
        """`git status` would write the times of the files down, and take it for that."""
        self.save("ops", self.note("ops", "a.md"))
        before, text = os.stat(self.index), self.read(".git/index")
        os.utime(self.path(KNOWN), (1e9, 1e9))
        gitenv.git(self.repo, "status", "--porcelain")
        after = os.stat(self.index)  # without the time of the last reading
        self.assertEqual((before.st_ino, before.st_mtime_ns), (after.st_ino, after.st_mtime_ns))
        self.assertEqual(self.read(".git/index"), text)

    def test_what_a_person_types_is_refused_and_changes_nothing(self):
        self.put(KNOWN, "mine\n")
        before = self.person("ls-files", "-s").stdout
        with saveindex.held(self.clone):
            for words in (("rm", "-q", "--cached", KNOWN), ("stash",),
                          ("reset", "-q", "--hard"), ("add", "-A")):
                done = self.person(*words)
                self.assertNotEqual(done.returncode, 0, words)
        self.assertEqual(self.person("ls-files", "-s").stdout, before)
        self.assertEqual(self.read(KNOWN), b"mine\n")
        self.nothing_left()

    def test_what_is_added_is_only_in_the_copy_until_the_end(self):
        self.put(NOTE)
        with saveindex.held(self.clone) as index:
            self.git("add", NOTE)
            self.assertEqual(self.staged(), [])
            self.assertTrue(index.keep())
            self.assertEqual(self.staged(), ["A", NOTE])
            self.assertTrue(os.path.exists(self.lock))
            self.git("rm", "-q", "--cached", NOTE)
        self.assertEqual(self.staged(), [])
        self.nothing_left()

    def test_after_an_error_the_index_is_as_it_was(self):
        self.put(NOTE)
        with self.assertRaises(ValueError), saveindex.held(self.clone):
            self.git("add", NOTE)
            raise ValueError
        self.assertEqual(self.staged(), [])
        self.nothing_left()

    def test_after_an_error_the_index_has_what_was_committed(self):
        for name in (NOTE, "teams/ops/work/second.md"):
            self.put(name)
        with self.assertRaises(ValueError), saveindex.held(self.clone):
            self.git("add", "-A")
            self.git("commit", "-q", "-m", "one", "--", NOTE)
            raise ValueError
        self.assertEqual(self.staged(), [])
        self.assertIn(NOTE, self.person("ls-files").stdout.decode())
        self.nothing_left()

    def test_one_inside_another_is_the_same(self):
        with saveindex.held(self.clone) as one:
            with saveindex.held(self.clone) as two:
                self.assertIs(one, two)
            self.assertTrue(os.path.exists(self.lock))
        self.nothing_left()

    def test_a_file_that_was_changed_in_the_same_moment_is_seen(self):
        """git trusts the time of a file only if it is older than the index."""
        before = os.stat(self.index).st_mtime_ns
        with saveindex.held(self.clone) as index:
            self.assertEqual(os.stat(index.copy).st_mtime_ns, before)

    def test_an_index_that_nobody_has_touched_is_not_written(self):
        before = os.stat(self.index)
        with saveindex.held(self.clone):
            self.git("ls-files")
        after = os.stat(self.index)
        self.assertEqual((before.st_ino, before.st_mtime_ns), (after.st_ino, after.st_mtime_ns))

    def test_a_clone_without_a_commit(self):
        empty = self.folder("empty")
        gitenv.git(empty, "init", "-q")
        clone = gitenv.Clone(empty)
        with saveindex.held(clone):
            pass
        self.assertFalse(os.path.exists(clone.own + "/index"))
        self.write(empty + "/a.md", "a\n")
        with saveindex.held(clone):
            gitenv.git(empty, "add", "a.md")
        self.assertEqual(gitenv.names(empty, "ls-files", "-z"), ["a.md"])

    def test_a_linked_worktree_has_an_index_of_its_own(self):
        other = os.path.join(self.tmp, "other")
        self.git("worktree", "add", "-q", "-b", "other", other)
        clone = gitenv.Clone(other)
        self.write(os.path.join(other, "b.md"), "b\n")
        with saveindex.held(clone):
            gitenv.git(clone.top, "add", "b.md")
            self.assertEqual(self.person("add", "-A").returncode, 0)
        self.assertIn("b.md", gitenv.names(other, "ls-files", "-z"))


class AtWorkTest(IndexTestCase):

    def test_a_git_at_work_is_waited_for(self):
        self.write(self.lock, "")
        with mock.patch.object(saverundo, "living", lambda clone: {"1"}), \
                mock.patch.object(saverundo, "WAIT", 0.2), \
                self.assertRaises(gitenv.NotYet) as raised, saveindex.held(self.clone):
            pass
        self.assertEqual(str(raised.exception), saverundo.BUSY)
        self.assertEqual(self.read(".git/index.lock"), b"")  # that one is not ours

    def test_somebody_takes_the_lock_file_away(self):
        """git tells people to do that. What they have staged then stays, and the index
        knows what was committed: else the new note looks deleted, and goes for everybody
        with the next `git commit -a`."""
        self.put(NOTE)
        self.put("README.md", "r\n")
        with saveindex.held(self.clone):
            self.git("add", NOTE)
            self.git("commit", "-q", "-m", "one", "--", NOTE)
            os.unlink(self.lock)
            self.assertEqual(self.person("add", "README.md").returncode, 0)
        self.assertEqual(self.staged(), ["A", "README.md"])
        self.nothing_left()

    def test_what_is_typed_then_is_no_word_for_the_opposite(self):
        """The copy of the index knows nothing of a `git rm --cached` by force, and the file
        would look as if somebody had just added it. So this save ends, and the next one
        does it."""
        self.put(NOTE)
        moments = []

        def force():
            moments.append(self.by_force("rm", "-q", "--cached", KNOWN).returncode)
            moments.append(self.person("commit", "-q", "-m", "mine alone").returncode)

        with At(force, after=lambda w: "diff-index" in w):
            answer = self.save("ops")
        self.assertEqual(moments, [0, 0])
        self.assertIn(saverundo.BUSY, self.told(answer))
        self.assertNotIn(NOTE, self.files())
        self.assertIn("left out: %s: you have taken it out" % KNOWN, self.told(self.save("ops")))
        self.assertIn(NOTE, self.files())
        self.assertNotIn(KNOWN, self.files())
        self.assertTrue(os.path.exists(self.path(KNOWN)))
        self.nothing_left()

    def test_another_git_has_taken_the_lock_since(self):
        """Then the index is not ours, and the next save brings it up to date."""
        self.put(NOTE)
        with saveindex.held(self.clone) as index:
            self.git("add", NOTE)
            self.git("commit", "-q", "-m", "one", "--", NOTE)
            os.unlink(self.lock)
            self.write(self.lock, "")
            self.assertFalse(index.keep())
        self.assertEqual(self.staged(), ["D", NOTE])
        self.assertEqual(self.read(".git/index.lock"), b"")
        os.unlink(self.lock)
        with saveindex.held(self.clone):
            pass
        self.assertEqual(self.staged(), [])
        self.nothing_left()

    def test_a_program_that_knows_no_lock(self):
        """What it has put into the index stays there, beside what was committed."""
        self.put(NOTE)
        self.put("README.md", "r\n")
        with saveindex.held(self.clone):
            self.git("add", NOTE)
            self.git("commit", "-q", "-m", "one", "--", NOTE)
            theirs = self.path(".git/theirs")
            shutil.copy2(self.index, theirs)
            gitenv.git(self.repo, "add", "README.md", index=theirs)
            os.replace(theirs, self.index)
        self.assertEqual(self.staged(), ["A", "README.md"])


class NeverBehindTest(IndexTestCase):
    """The attack of rounds 65 and 66: the branch had the new note, the index did not yet, and
    after a kill the person's next commit deleted it for everybody."""

    #: What his git takes for deleted, while a hook of memfor's own commit runs.
    LOOK = ("(unset GIT_INDEX_FILE; git diff --cached --name-only --diff-filter=D) "
            ">> .git/seen\n")

    def test_after_each_step_of_a_save(self):
        """With a hook that adds all, too: git puts that into the commit alone, and these two
        files leave it again at once."""
        for hook, leave in (("", set()), (
                "git add -A\n", {"mine alone.md", "teams/ui/index.json"})):
            with self.subTest(hook):
                self.hook(self.clone.common + "/hooks", "pre-commit", hook + "exit 0\n")
                self.hook(self.clone.common + "/hooks", "post-commit", self.LOOK)
                self.put(NOTE, hook + "new\n")
                self.put(KNOWN, hook + "changed\n")
                self.put("mine alone.md", "x\n")
                self.put("teams/ui/index.json", "{}\n")
                with Watch(self.repo) as gone:
                    self.save("ops")
                gone.update(self.read(".git/seen").decode().splitlines())
                self.assertEqual(gone, leave)
                self.assertEqual(self.text(KNOWN), self.read(KNOWN))
                self.assertIn(NOTE, self.files())
                self.assertFalse(leave & self.files())

    def test_a_file_that_leaves_git_goes_out_of_the_index_first(self):
        """The other way round it would look like one that somebody has just added."""
        local = self.put("teams/ops/work/.plan.md.swp", "x\n")
        self.git("add", "-f", local)
        self.git("commit", "-q", "-m", "old")
        seen = []
        with At(lambda: seen.extend(self.staged()), before=lambda w: "update-ref" in w):
            self.save("ops")
        self.assertEqual(seen, ["D", local])
        self.assertNotIn(local, self.files())

    def test_what_is_taken_out_after_a_kill_stays_out(self):
        """The index was in its place already, so the next save has nothing to make up."""
        self.killed_in_a_save()
        self.assertIn(NOTE, self.files())
        self.assertEqual(self.staged(), [])
        self.assertEqual(self.by_force("rm", "-q", "--cached", NOTE).returncode, 0)
        self.put(".gitignore", NOTE + "\n")
        self.put(NOTE, "private\n")
        self.put(KNOWN, "changed\n")
        self.save("ops")
        self.assertEqual(self.text(KNOWN), b"changed\n")
        self.assertNotIn(NOTE, self.files())
        self.nothing_left()

    def killed_in_a_save(self):
        """All of it at once, right after the commit."""
        self.put(NOTE)
        done = subprocess.run([sys.executable, "-c", """
import os, sys
sys.path.insert(0, sys.argv[1])
import agentware_lib.ops.gitenv as gitenv
import agentware_lib.ops.saver as saver
real = gitenv.git
def git(folder, *words, **how):
    out = real(folder, *words, **how)
    if "commit" in words:
        os._exit(9)
    return out
gitenv.git = git
saver.save(sys.argv[2], "ops")
""", SCRIPTS, self.repo])
        self.assertEqual(done.returncode, 9)


class KilledTest(IndexTestCase):
    """`os.kill` ends a program at once on Windows, whatever the number is."""

    PROGRAM = """
import os, signal, sys
sys.path.insert(0, sys.argv[1])
import agentware_lib.ops.gitenv as gitenv
import agentware_lib.ops.saveindex as saveindex
clone = gitenv.Clone(sys.argv[2])
with saveindex.held(clone):
    gitenv.git(clone.top, "add", "-A")
    if sys.argv[3] == "committed":
        gitenv.git(clone.top, "commit", "-q", "-m", "one", "--", sys.argv[4])
    os.kill(os.getpid(), int(sys.argv[5]))
"""

    def killed(self, when, how=9):
        self.put(NOTE)
        return subprocess.run([sys.executable, "-c", self.PROGRAM, SCRIPTS, self.repo, when,
                               NOTE, str(int(how))], stdout=subprocess.DEVNULL).returncode

    def test_before_the_commit(self):
        self.killed("added")
        self.assertTrue(os.path.exists(self.lock))
        self.assertEqual(self.staged(), [])  # so a `reset --hard` leaves the note alone
        with saveindex.held(self.clone):
            pass
        self.assertEqual(self.staged(), [])
        self.nothing_left()

    def test_after_the_commit(self):
        self.killed("committed")
        self.assertEqual(self.staged(), ["D", NOTE])
        self.assertSaved(self.save("ops"))
        self.assertEqual(self.staged(), [])
        self.assertIn(NOTE, self.files())
        self.nothing_left()

    def test_what_a_person_had_taken_out_stays_out(self):
        self.git("rm", "-q", "--cached", KNOWN)
        self.killed("added")
        self.assertEqual(self.staged(), ["D", KNOWN])
        with saveindex.held(self.clone):
            pass
        self.assertEqual(self.staged(), ["D", KNOWN])

    def meets_the_lock_of_a_dead_save(self, note):
        """git merges nothing and says "commit the result": see ops.emptymerge. The kill can
        come before the note is written or after it is gone: the lock alone says it too.
        """
        self.git("switch", "-q", "-c", "his")
        self.put("teams/ui/learnings/his.md", "his note\n")
        self.by_hand("his")
        self.git("switch", "-q", "main")
        self.put("README.md", "mine\n")
        self.by_hand("mine")
        self.killed("added")
        if not note:
            os.unlink(self.clone.own + "/memfor/index-held")
        self.met()
        self.assertEqual([s for s, _ in self.save("ops").notes], ["nothing merged"])
        self.assertFalse(self.is_open())
        self.assertIn(NOTE, self.files())
        self.nothing_left()

    def test_a_merge_that_met_the_lock_of_a_dead_save(self):
        self.meets_the_lock_of_a_dead_save(True)

    def test_a_merge_that_met_such_a_lock_without_its_note(self):
        self.meets_the_lock_of_a_dead_save(False)

    def test_a_merge_that_a_person_has_closed_since(self):
        """git says "remove the file manually" and "commit the result": see ops.emptymerge."""
        his = "teams/ui/learnings/his.md"
        self.git("switch", "-q", "-c", "his")
        self.put(his, "his note\n")
        self.by_hand("his")
        self.git("switch", "-q", "main")
        self.put("README.md", "mine\n")
        self.by_hand("mine")
        self.killed("added")
        self.met()
        os.unlink(self.lock)
        self.person("commit", "-q", "-m", "merge")
        self.assertEqual([s for s, _ in self.save("ops").notes], ["nothing merged"])
        self.assertIn(NOTE, self.files())
        self.assertEqual(self.person("merge", "his").returncode, 0)
        self.assertIn(his, self.files())
        self.nothing_left()

    def test_the_lock_file_of_another_git_is_not_ours(self):
        self.killed("committed")
        self.write(self.lock, "")
        with mock.patch.object(saverundo, "living", lambda clone: set()), \
                mock.patch.object(saverundo, "LEFT_OVER", 0), \
                saveindex.held(self.clone):
            pass
        self.assertEqual(self.staged(), [])
        self.nothing_left()

    def test_a_note_that_cannot_be_read(self):
        self.killed("added")
        self.write(self.clone.own + "/memfor/index-held", "{")
        with saveindex.held(self.clone):
            pass
        self.nothing_left()

    def test_a_friendly_end_leaves_nothing_behind(self):
        """Windows knows none for such a program: there the next save clears up."""
        code = self.killed("committed", signal.SIGTERM)
        if os.name == "nt":
            self.assertSaved(self.save("ops"))
        else:
            self.assertEqual(code, 128 + signal.SIGTERM)
        self.assertEqual(self.staged(), [])
        self.nothing_left()


class InTheMiddleTest(IndexTestCase):
    """What a person types in the middle of a save."""

    def typed(self, moment, *words):
        """Save a new note and an edited one; `words` are typed before this git call."""
        self.put(NOTE, "new %s\n" % moment)
        self.put(KNOWN, "edited %s\n" % moment)
        said = []
        with At(lambda: said.append(self.person(*words)), before=lambda w: moment in w):
            answer = self.save("ops")
        self.assertNotEqual(said[0].returncode, 0)
        return answer

    def test_a_merge_that_clashes(self):
        self.git("switch", "-q", "-c", "his")
        self.put("README.md", "his\n")
        self.by_hand("his")
        self.git("switch", "-q", "main")
        self.put("README.md", "mine\n")
        self.by_hand("mine")
        for moment in ("diff-index", "add", "commit"):
            with self.subTest(moment):
                answer = self.typed(moment, "merge", "his")
                self.person("merge", "--abort")
                self.assertEqual(
                    (self.read(NOTE).decode(), self.read(KNOWN).decode()),
                    ("new %s\n" % moment, "edited %s\n" % moment), self.told(answer))
                self.save("ops")

    def test_a_file_that_is_taken_out(self):
        """git refuses it, so nobody thinks that it is out."""
        self.put(".git/info/exclude", "list.md\n")
        self.assertSaved(self.typed("commit", "rm", "-q", "--cached", KNOWN), KNOWN, NOTE)
