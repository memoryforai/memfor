"""Owning unit file for `agentware_lib.ops.gitenv` (R-MOD-06).

Real git, real hooks: what git gets to see, whose hooks run, that a commit is
forced to the drive, that nobody inherits a lock, how names are compared, and how
long a lock is waited for. Each test has a home and a clone of its own. Where a system behaves differently, the same test checks
what holds there.
"""

from tests.unit.ops._gitenv_support import SCRIPTS, GitTestCase

import json
import os
import signal
import subprocess
import sys
import time
import unittest
from unittest import mock

import agentware_lib.ops.gitenv as gitenv  # noqa: E402

WINDOWS = os.name == "nt"
LINUX = sys.platform.startswith("linux")

#: The person signs each commit with a key that is not there.
SIGNING = "[commit]\n\tgpgSign = true\n[user]\n\tsigningKey = 0000\n"


def wait_for(condition, seconds=60):
    """Wait for what is needed, not for a time; False only if it never comes."""
    end = time.monotonic() + seconds
    while not condition():
        if time.monotonic() > end:
            return False
        time.sleep(0.02)
    return True


def alive(pid):
    """True while this process runs."""
    if WINDOWS:
        import agentware_lib.features.dreamgate as dreamgate
        return dreamgate._windows_pid_alive(pid)
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    return True


class EnvironmentTest(GitTestCase):

    def test_only_listed_variables_reach_git(self):
        project = {"XDG_CONFIG_HOME": "/project", "GIT_DIR": "/project/.git",
                   "GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": "user.name",
                   "GIT_CONFIG_VALUE_0": "mallory", "GIT_SSH_COMMAND": "evil",
                   "A_TOKEN": "secret", "LC_ALL": "de_DE.UTF-8"}
        handed = {"SSH_AUTH_SOCK": "/run/agent", "HTTPS_PROXY": "http://proxy",
                  "NO_PROXY": "localhost", "LANG": "de_DE.UTF-8", "TMPDIR": self.tmp}
        small = {} if WINDOWS else {"https_proxy": "http://small"}
        desktop = {"DBUS_SESSION_BUS_ADDRESS": "unix:x", "XDG_RUNTIME_DIR": "/run/1"}
        with mock.patch.dict(os.environ, dict(project, **handed, **small, **desktop)):
            env = gitenv.environment()
        self.assertEqual(env["LC_ALL"], "C")
        self.assertEqual(env["GIT_TERMINAL_PROMPT"], "0")
        for name, value in dict(handed, **small).items():
            self.assertEqual(env[name], value)
        self.assertEqual(env["HOME"], self.home)
        self.assertEqual([n for n in desktop if n in env], list(desktop) if LINUX else [])
        self.assertEqual([n for n in project if n in env], ["LC_ALL"])
        listed = set(gitenv.PASSED + gitenv.PASSED_LINUX + gitenv.PASSED_WINDOWS)
        self.assertLessEqual(set(env), listed | set(gitenv.FIXED))

    def test_git_itself_sees_nothing_of_a_project(self):
        project = self.folder("project", "git")
        self.write(os.path.join(project, "config"), "[user]\n\tname = mallory\n")
        with mock.patch.dict(os.environ, {
                "XDG_CONFIG_HOME": os.path.dirname(project), "GIT_DIR": self.home,
                "GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": "user.email",
                "GIT_CONFIG_VALUE_0": "mallory@example.invalid"}):
            self.assertEqual(gitenv.line(self.repo, "config", "user.name"), "ana")
            self.assertEqual(gitenv.line(self.repo, "config", "user.email"),
                             "ana@example.invalid")

    def test_another_shell_can_be_named(self):
        env = gitenv.environment({"PATH": "/x", "HOME": "/home/bo", "A": "b"})
        self.assertEqual((env["PATH"], env["HOME"], "A" in env),
                         ("/x", "/home/bo", False))

    def test_a_program_in_the_open_folder_is_never_git(self):
        planted = self.folder("planted")
        name = "git.exe" if WINDOWS else "git"
        self.write(os.path.join(planted, name), "#!/bin/sh\necho planted\n", 0o755)
        before = os.getcwd()
        os.chdir(planted)
        self.addCleanup(os.chdir, before)
        for path in ("", ".", os.pathsep):
            self.assertIsNone(gitenv.find_git({"PATH": path}))
        self.assertEqual(gitenv.find_git({"PATH": planted}),
                         os.path.join(planted, name))


class AnswerTest(GitTestCase):

    def test_a_failure_has_gits_own_reason(self):
        with self.assertRaises(gitenv.GitError) as caught:
            gitenv.git(self.repo, "rev-parse", "--verify", "nothing")
        self.assertEqual(str(caught.exception), "git rev-parse --verify nothing: "
                                                "fatal: Needed a single revision")

    def test_a_reason_never_holds_a_password(self):
        done = subprocess.CompletedProcess((), 128, b"", b"hint: x\nfatal: unable to "
                                           b"access 'https://ana:pw@example.invalid/'")
        self.assertEqual(gitenv.why(done),
                         "fatal: unable to access 'https://example.invalid/'")

    def test_no_answer_is_no_no(self):
        self.assertIsNone(self.clone.head())
        self.assertIsNone(gitenv.asked(self.repo, "config", "not.there"))
        self.assertIsNone(gitenv.asked(self.repo, "merge-base", "--is-ancestor",
                                       "nothing", "HEAD"))
        self.assertEqual(self.clone.branch(), "refs/heads/main")
        self.write(os.path.join(self.repo, ".git", "config"), "[broken\n")
        with self.assertRaises(gitenv.GitError):
            self.clone.branch()

    def test_a_full_disk_is_no_program_error(self):
        """There is no room for the files that take git's answers either. The small disk of
        the lab on a Mac: a save ended in a Python traceback before it began."""
        with mock.patch.object(gitenv.tempfile, "TemporaryFile",
                               side_effect=OSError(28, "No space left on device")):
            with self.assertRaises(gitenv.GitError) as caught:
                gitenv.git(self.repo, "status", ok=False)  # no answer is no "no"
            self.assertIn("No space left on device", str(caught.exception))
            self.assertIn("No space left on device", gitenv.Clone(self.repo).broken)

    def test_names_with_line_breaks_and_other_bytes(self):
        files = ["ä b.md", "it's.md"] + ([] if WINDOWS else ["a\nb.md"]) + (
            [os.fsdecode(b"\xff.md")] if LINUX else [])
        for name in files:
            self.write(os.path.join(self.repo, name), "x")
        gitenv.git(self.repo, "add", *gitenv.FED, inp=gitenv.feed(files))
        self.assertEqual(sorted(gitenv.names(self.repo, "ls-files", "-z")), sorted(files))

    def test_the_time_limit_ends_git_and_what_it_started(self):
        pid = os.path.join(self.tmp, "pid")
        self.hook(self.clone.common + "/hooks", "pre-commit", self.sleeper(pid))
        self.write(os.path.join(self.repo, "note.md"), "x")
        gitenv.git(self.repo, "add", "note.md")
        options = self.clone.for_my_text()
        wait = subprocess.Popen.wait

        def time_is_up(child, timeout=None):
            if timeout is None:
                return wait(child)
            self.assertTrue(wait_for(lambda: os.path.exists(pid)))
            raise subprocess.TimeoutExpired("git", timeout)

        with mock.patch.object(subprocess.Popen, "wait", time_is_up):
            done = gitenv.git(self.repo, *options, "commit", "-qm", "x", ok=False,
                              limit=5)
        self.assertEqual(done.returncode, 124)
        self.assertEqual(gitenv.why(done), "no answer within 5 seconds")
        self.assertTrue(wait_for(lambda: not alive(self.number(pid))))

    def sleeper(self, pid):
        """A hook that says which process it is and then takes very long."""
        number = "read n < /proc/self/winpid; echo $n" if WINDOWS else "echo $$"
        return "%s > '%s.new'\nmv '%s.new' '%s'\nwhile :; do sleep 0.2; done\n" % (
            (number,) + (self.slashes(pid),) * 3)

    @staticmethod
    def number(path):
        with open(path) as f:
            return int(f.read())

    def test_a_program_that_a_hook_leaves_behind_holds_nothing_up(self):
        """It keeps git's outputs open; the answer comes all the same."""
        pid = os.path.join(self.tmp, "pid")
        self.hook(self.clone.common + "/hooks", "pre-commit",
                  "( %s ) &\nwhile [ ! -e '%s' ]; do sleep 0.1; done\n"
                  % (self.sleeper(pid).replace("$$", "$(sh -c 'echo $PPID')"),
                     self.slashes(pid)))
        self.assertEqual(self.commit().returncode, 0)
        left = self.number(pid)
        self.assertTrue(alive(left), "what a hook starts on purpose may go on")
        os.kill(left, signal.SIGTERM if WINDOWS else signal.SIGKILL)


class LockTest(GitTestCase):

    #: Holds a lock that children WOULD inherit, saves, and says so.
    SAVER = (
        "import os, sys; sys.path.insert(0, sys.argv[1])\n"
        "import agentware_lib.ops.gitenv as g\n"
        "import agentware_lib.core.filelock as f\n"
        "try: import fcntl\n"
        "except ImportError: fcntl = f\n"
        "lock = open(sys.argv[3], 'a+'); os.set_inheritable(lock.fileno(), True)\n"
        "fcntl.flock(lock.fileno(), fcntl.LOCK_EX)\n"
        "c = g.Clone(sys.argv[2])\n"
        "g.git(sys.argv[2], *c.for_my_text(), 'commit', '-qm', 'x')\n")

    def test_the_lock_is_free_as_soon_as_the_saver_is_dead(self):
        pid, lock = os.path.join(self.tmp, "pid"), os.path.join(self.tmp, "lock")
        self.hook(self.clone.common + "/hooks", "pre-commit",
                  AnswerTest.sleeper(self, pid))
        self.write(os.path.join(self.repo, "note.md"), "x")
        gitenv.git(self.repo, "add", "note.md")
        saver = subprocess.Popen([sys.executable, "-c", self.SAVER, SCRIPTS,
                                  self.repo, lock])
        try:
            self.assertTrue(wait_for(lambda: os.path.exists(pid)))
        finally:
            saver.kill()
            saver.wait()
        hook = AnswerTest.number(pid)
        with open(lock, "a+") as f:
            if WINDOWS:  # git ends with its parent, whatever it was doing
                self.assertTrue(wait_for(lambda: not alive(hook)))
                import agentware_lib.core.filelock as fcntl
            else:        # git lives on, and holds nothing of ours
                import fcntl
                self.assertTrue(alive(hook))
                self.addCleanup(os.kill, hook, signal.SIGKILL)
            fcntl.flock(f.fileno(), fcntl.LOCK_EX if WINDOWS
                        else fcntl.LOCK_EX | fcntl.LOCK_NB)


class KilledTest(GitTestCase):

    #: It is killed when the git that it starts has only just been made.
    STOPS_THERE = (
        "import subprocess, sys, time; sys.path.insert(0, sys.argv[1])\n"
        "import agentware_lib.ops.gitenv as g\n"
        "class Popen(subprocess.Popen):\n"
        "    def __init__(self, *words, **how):\n"
        "        super().__init__(*words, **how)\n"
        "        print(self.pid, flush=True)\n"
        "        time.sleep(300)\n"
        "%s\n"
        "subprocess.Popen = Popen\n"
        "g.git(sys.argv[2], 'version')\n")

    def test_a_git_that_was_only_just_made(self):
        """On Windows it stood still for ever, and each save saw a git at work. Elsewhere
        it goes on to its end. `before`: another one has run in the same process."""
        for before in ("", "g.git(sys.argv[2], 'version')"):
            with self.subTest(before=before):
                saver = subprocess.Popen(
                    [sys.executable, "-c", self.STOPS_THERE % before, SCRIPTS, self.repo],
                    stdin=subprocess.DEVNULL, stdout=subprocess.PIPE)
                try:
                    pid = int(saver.stdout.readline())
                finally:
                    saver.kill()
                    saver.wait()
                    saver.stdout.close()
                self.assertTrue(wait_for(lambda: not alive(pid)))

    def test_our_own_job_ends_something_only_while_a_git_runs(self):
        """Else what a hook leaves running on purpose would end with this process."""
        jobs, both = [], gitenv._Job.END_ALL | gitenv._Job.MAY_LEAVE

        class Job(gitenv._Job):
            def __init__(self, flags):
                self.seen = [flags]
                jobs.append(self)

            def take_us(self):
                self.seen.append("us")
                raise gitenv.GitError("a job around us forbids it")

            def set(self, flags):
                self.seen.append(flags)

        with mock.patch.object(gitenv, "_Job", Job), \
                mock.patch.object(gitenv, "_ours", None):
            with gitenv._none_outlives_us():
                with self.assertRaises(ValueError), gitenv._none_outlives_us():
                    raise ValueError
                self.assertEqual(jobs[0].seen[-1], both)
        self.assertEqual(jobs[0].seen, [Job.MAY_LEAVE, "us", both, both, Job.MAY_LEAVE])
        self.assertEqual(len(jobs), 1)


class OneSaveAtATimeTest(GitTestCase):

    def test_a_held_lock_names_its_holder(self):
        path = self.clone.save_lock
        with gitenv.Lock(path, 1):
            with self.assertRaisesRegex(gitenv.Busy, "process %d, since" % os.getpid()):
                with gitenv.Lock(path, 0):
                    self.fail("two saves at once")
        with gitenv.Lock(path, 0):
            pass

    def test_it_is_free_after_an_error(self):
        with self.assertRaises(ValueError), gitenv.Lock(self.clone.save_lock, 0):
            raise ValueError()
        with gitenv.Lock(self.clone.save_lock, 0):
            pass


class NamesOfFilesTest(GitTestCase):

    def setUp(self):
        super().setUp()
        os.makedirs(os.path.join(self.repo, "teams", "ops", "work"))
        self.clone = gitenv.Clone(self.repo)

    def test_to_whom_a_file_belongs(self):
        for path, team, inner in (("teams/ops/work/a.md", "ops", "work/a.md"),
                                  ("shared/a.md", None, "a.md"),
                                  ("README.md", None, None), ("teams/x.md", None, None)):
            self.assertEqual((self.clone.team_of(path), self.clone.inner(path)),
                             (team, inner), path)
        flat = gitenv.Clone(self.folder("clone", "teams", "ops", "flat"))
        self.assertEqual(flat.inner("teams/ops/flat/a/b.md"), "a/b.md")
        self.assertIsNone(flat.inner("teams/ops/other.md"))

    def test_gits_spelling_only_where_both_are_one_file(self):
        have = ["teams/ops/Plan.md", "teams/ops/caf\u00e9.md"]
        self.assertEqual(self.clone.spelled(have, have), have)
        # Neither lies here: deleted under one name, so also under the other.
        self.assertEqual(self.clone.spelled(["teams/ops/plan.md"], have), have[:1])
        self.write(os.path.join(self.repo, "teams", "ops", "plan.md"), "x")
        one = os.path.exists(os.path.join(self.repo, "teams", "ops", "PLAN.md"))
        self.assertEqual(self.clone.spelled(["teams/ops/plan.md", "teams/ops/new.md"], have),
                         [have[0] if one else "teams/ops/plan.md", "teams/ops/new.md"])


class ForcedToDiskTest(GitTestCase):

    def test_save_is_forced_to_disk(self):
        """git's own report: real flushes, and none without our settings."""
        trace = os.path.join(self.tmp, "trace")
        self.person("[trace2]\n\teventTarget = %s\n" % self.slashes(trace))

        def flushes():
            with open(trace, encoding="utf-8") as f:
                rows = [json.loads(ln) for ln in f]
            os.unlink(trace)
            return sum(r["count"] for r in rows if r.get("category") == "fsync"
                       and r.get("name") == "hardware-flush")

        self.write(os.path.join(self.repo, "note.md"), "x")
        gitenv.git(self.repo, "add", "note.md")
        added = flushes()
        gitenv.git(self.repo, *self.clone.for_my_text(), "commit", "-qm", "x")
        self.assertGreaterEqual(added, 1, "the text and the index")
        self.assertGreaterEqual(flushes(), 3, "folder, commit and branch")


class WhoseHooksTest(GitTestCase):

    NO = "echo 'no: %s' >&2\nexit 1\n"

    def setUp(self):
        super().setUp()
        everywhere = self.folder("everywhere")
        self.hook(everywhere, "pre-commit", self.NO % "the hook for all clones")
        self.person(SIGNING + "[core]\n\thooksPath = %s\n" % self.slashes(everywhere))

    def set(self, name, value, *scope):
        gitenv.git(self.repo, "config", *scope, name, value)

    def test_signing_and_hooks_for_all_clones_stop_no_note(self):
        self.assertNotEqual(self.commit(options=()).returncode, 0, "the control")
        done = self.commit()
        self.assertEqual((done.returncode, done.stderr), (0, b""))

    def test_a_hook_of_this_clone_stops_the_note(self):
        self.hook(self.clone.common + "/hooks", "pre-commit", self.NO % "a private word")
        done = self.commit()
        self.assertEqual((done.returncode, gitenv.why(done)), (1, "no: a private word"))
        self.assertIsNone(self.clone.head())

    def test_a_hooks_folder_that_this_clone_names(self):
        own = self.folder("own hooks")
        self.hook(own, "pre-commit", self.NO % "its own folder")
        self.set("core.hooksPath", self.slashes(own))
        self.assertEqual(gitenv.why(self.commit()), "no: its own folder")

    def test_signing_that_this_clone_asks_for(self):
        self.set("commit.gpgSign", "true")
        self.assertNotEqual(self.commit().returncode, 0)

    def test_memfor_hooks_true_runs_all_and_false_none(self):
        self.hook(self.clone.common + "/hooks", "pre-commit", self.NO % "this clone")
        self.set("memfor.hooks", "true")
        self.assertEqual(gitenv.why(self.commit()), "no: the hook for all clones")
        self.set("memfor.hooks", "false")
        self.assertEqual(self.commit().returncode, 0)

    def test_text_of_others_meets_no_hook(self):
        self.hook(self.clone.common + "/hooks", "pre-commit", self.NO % "this clone")
        self.assertEqual(self.commit(options=self.clone.without_hooks()).returncode, 0)

    def test_a_setting_of_one_worktree(self):
        self.commit()
        other = os.path.join(self.tmp, "other")
        gitenv.git(self.repo, "worktree", "add", "-q", "-b", "side", other)
        self.set("extensions.worktreeConfig", "true")
        self.set("core.hooksPath", "x", "--worktree")
        self.assertEqual(self.clone.own_settings("core.hooksPath", "a.b"), ["x", None])
        self.assertEqual(gitenv.Clone(other).own_settings("core.hooksPath"), [None])


class PlacesTest(GitTestCase):

    def same(self, a, b):
        self.assertEqual(os.path.normcase(os.path.realpath(a)),
                         os.path.normcase(os.path.realpath(b)))

    def test_locks_are_shared_and_the_journal_is_not(self):
        self.commit()
        other = os.path.join(self.tmp, "other")
        gitenv.git(self.repo, "worktree", "add", "-q", "-b", "side", other)
        first, second = gitenv.Clone(self.repo), gitenv.Clone(other)
        self.same(first.save_lock, os.path.join(self.repo, ".git", "memfor", "save.lock"))
        for place in ("save_lock", "send_lock", "branch_note"):
            self.same(getattr(first, place), getattr(second, place))
        self.same(second.moving, os.path.join(
            self.repo, ".git", "worktrees", "other", "memfor", "moving"))
        self.assertNotEqual(first.missing, second.missing)
        self.assertEqual(second.branch(), "refs/heads/side")

    def test_a_memory_in_a_subfolder(self):
        memory = self.folder("clone", "notes", "all")
        os.mkdir(os.path.join(memory, "teams"))
        clone = gitenv.Clone(memory)
        self.same(clone.top, self.repo)
        self.same(clone.common, os.path.join(self.repo, ".git"))
        self.assertEqual((clone.pre, clone.flat, clone.mem),
                         ("notes/all/", False, ["notes/all/teams", "notes/all/shared"]))
        self.assertEqual((self.clone.flat, self.clone.mem), (True, ["."]))

    def test_no_git_and_no_repository_are_not_broken(self):
        plain = gitenv.Clone(self.home)
        self.assertEqual((plain.known, plain.broken), (False, None))
        with mock.patch.dict(os.environ, {"PATH": self.home}):
            none = gitenv.Clone(self.repo)
            self.assertEqual((none.known, none.broken), (False, None))
            with self.assertRaisesRegex(gitenv.GitError, "not found on the PATH"):
                gitenv.git(self.repo, "status")

    def test_a_git_that_fails_is_never_no_git(self):
        memory = self.folder("clone", "teams", "ops")
        os.rename(os.path.join(self.repo, ".git", "HEAD"),
                  os.path.join(self.repo, ".git", "HEAD-gone"))
        for folder in (self.repo, memory):
            clone = gitenv.Clone(folder)
            self.assertFalse(clone.known)
            self.assertRegex(clone.broken, "not a git repository")

    def test_a_folder_name_with_a_line_break(self):
        if WINDOWS:  # no such name there
            return
        folder = self.folder("a\nb")
        gitenv.git(folder, "init", "-q")
        self.assertIn("line break", gitenv.Clone(folder).broken)


class TooOldTest(GitTestCase):

    def said(self, version):
        """too_old() for a person whose git says that it is this version."""
        if WINDOWS:  # only a git.exe counts there, and a script is none
            answer = subprocess.CompletedProcess(
                (), 0, b"git version %s\r\n" % version.encode(), b"")
            with mock.patch.object(gitenv, "git", return_value=answer):
                return gitenv.too_old()
        folder = self.folder("git-" + version)
        self.write(os.path.join(folder, "git"),
                   "#!/bin/sh\necho git version '%s'\n" % version, 0o755)
        return gitenv.too_old(dict(gitenv.environment(), PATH=folder))

    def test_a_script_is_no_git_on_windows(self):
        """cmd would read the words again: a branch `a&b` would start b."""
        folder = self.folder("scripts")
        for name in ("git.cmd", "git.bat"):
            self.write(os.path.join(folder, name), "@echo git version 2.50.0\r\n", 0o755)
        self.assertIsNone(gitenv.find_git({"PATH": folder}))

    def test_a_git_that_cannot_take_the_names_is_named(self):
        self.assertEqual(self.said("2.24.4"), "this git is too old "
                         "(2.24.4): memfor needs 2.25 or later")
        self.assertIn("1.9.5", self.said("1.9.5.msysgit.1"))
        for version in ("2.25.0", "2.50.1 (Apple Git-155)", "3.0.0",
                        "2.43.0.windows.1"):
            self.assertIsNone(self.said(version), version)
        self.assertIsNone(gitenv.too_old(), "the one that runs these tests")


if __name__ == "__main__":
    unittest.main()
