"""Owning unit file for `agentware_lib.ops.gitenv` (R-MOD-06).

Real git, real hooks, a real login over http: what git gets to see, whose hooks
run, that a commit is forced to the drive, that nobody inherits a lock, and that
a login that needs more than memfor hands on is named. Each test has a home and
a clone of its own. Where a system behaves differently, the same test checks
what holds there.
"""

from tests._paths import REPO_ROOT

import base64
import http.server
import json
import os
import signal
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

SCRIPTS = os.path.join(REPO_ROOT, "scripts")
if SCRIPTS not in sys.path:
    sys.path.insert(0, SCRIPTS)

import agentware_lib.ops.gitenv as gitenv  # noqa: E402

WINDOWS = os.name == "nt"
LINUX = sys.platform.startswith("linux")
#: What the test itself needs to start a program.
KEPT = ("PATH", "SYSTEMROOT", "COMSPEC", "PATHEXT", "TEMP", "TMP", "TMPDIR")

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


class GitCase(unittest.TestCase):
    """An empty home, and a clone in which nothing is saved yet."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="aw-gitenv-",
                                          ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.tmp = os.path.realpath(tmp.name)
        self.home = self.folder("home")
        env = {k: v for k, v in os.environ.items() if k.upper() in KEPT}
        patch = mock.patch.dict(os.environ, dict(
            env, HOME=self.home, USERPROFILE=self.home, USER="ana"), clear=True)
        patch.start()
        self.addCleanup(patch.stop)
        self.person("[user]\n\tname = ana\n\temail = ana@example.invalid\n")
        self.repo = self.folder("clone")
        gitenv.git(self.repo, "init", "-q", "-b", "main")
        self.clone = gitenv.Clone(self.repo)

    def folder(self, *names):
        path = os.path.join(self.tmp, *names)
        os.makedirs(path)
        return path

    def write(self, path, text, mode=0o644):
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        os.chmod(path, mode)
        return path

    def person(self, more):
        """Settings of the person for all clones; each call adds some."""
        with open(os.path.join(self.home, ".gitconfig"), "a", encoding="utf-8") as f:
            f.write(more)

    def hook(self, folder, name, text):
        os.makedirs(folder, exist_ok=True)
        return self.write(os.path.join(folder, name), "#!/bin/sh\n" + text, 0o755)

    def slashes(self, path):
        return path.replace(os.sep, "/")

    def commit(self, text="x", options=None):
        self.write(os.path.join(self.repo, "note.md"), text)
        gitenv.git(self.repo, "add", "note.md")
        return gitenv.git(self.repo, *(self.clone.for_my_text() if options is None
                                       else options),
                          "commit", "-q", "-m", "a note", ok=False)


class EnvironmentTest(GitCase):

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


class AnswerTest(GitCase):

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


class LockTest(GitCase):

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


class ForcedToDiskTest(GitCase):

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


class WhoseHooksTest(GitCase):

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
        self.assertEqual(self.clone.own_setting("core.hooksPath"), "x")
        self.assertIsNone(gitenv.Clone(other).own_setting("core.hooksPath"))


class PlacesTest(GitCase):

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


class TooOldTest(GitCase):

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


class Server(http.server.SimpleHTTPRequestHandler):
    """A repository behind a password, read as plain files."""

    WANTED = "Basic " + base64.b64encode(b"ana:let-me-in").decode()

    def do_GET(self):
        if self.headers.get("Authorization") == self.WANTED:
            super().do_GET()
            return
        self.send_response(401)
        self.send_header("WWW-Authenticate", 'Basic realm="notes"')
        self.send_header("Content-Length", "0")
        self.end_headers()

    def log_message(self, *args):
        pass


class CanReachTest(GitCase):

    def setUp(self):
        super().setUp()
        self.assertEqual(self.commit().returncode, 0)
        gitenv.git(self.repo, "update-server-info")
        root = os.path.join(self.repo, ".git")
        server = http.server.ThreadingHTTPServer(
            ("127.0.0.1", 0), lambda *a: Server(*a, directory=root))
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.address = "http://127.0.0.1:%d/" % server.server_port
        # An empty name takes out the store of the system (keychain, Windows),
        # which would ask on the screen and keep the login of this test.
        self.person("[credential]\n\thelper =\n")

    def helper(self, condition):
        """The person's password store; it answers only if `condition` holds."""
        self.person("[credential]\n\thelper = \"!f() { %s && echo username=ana && "
                    "echo password=let-me-in; }; f\"\n" % condition)

    def test_a_login_from_the_password_store(self):
        """Linux: the desktop's store is found by a variable that is handed on."""
        self.helper("test \\\"$DBUS_SESSION_BUS_ADDRESS\\\" = unix:x")
        with mock.patch.dict(os.environ, {"DBUS_SESSION_BUS_ADDRESS": "unix:x"}):
            found = gitenv.can_reach(self.address)
        if LINUX:
            self.assertEqual(found, (True, None, True, []))
        else:
            self.assertEqual((found.ok, found.names), (False, ["DBUS_SESSION_BUS_ADDRESS"]))

    def test_a_login_that_needs_an_unknown_variable_names_it(self):
        self.helper("test \\\"$STORE_KEY$STORE_PLACE\\\" = secret-1secret-2")
        many = {"UNUSED_%02d" % n: "x" for n in range(20)}
        with mock.patch.dict(os.environ, dict(many, STORE_KEY="secret-1",
                                              STORE_PLACE="secret-2")):
            found = gitenv.can_reach(self.address)
        self.assertEqual((found.ok, found.works_in_terminal, found.names),
                         (False, True, ["STORE_KEY", "STORE_PLACE"]))
        self.assertNotIn("secret", repr(found))

    def test_a_login_that_the_store_keeps_works_from_then_on(self):
        """The try with the person's environment has filled the store."""
        kept = self.slashes(os.path.join(self.tmp, "kept"))
        self.person("[credential]\n\thelper = \"!f() { case $1 in store) : > '%s' ;; "
                    "get) { test -e '%s' || test -n \\\"$STORE_KEY\\\"; } && "
                    "echo username=ana && echo password=let-me-in ;; esac; }; f\"\n"
                    % (kept, kept))
        with mock.patch.dict(os.environ, {"STORE_KEY": "x"}):
            self.assertEqual(gitenv.can_reach(self.address), (True, None, True, []))
        self.assertTrue(os.path.exists(kept))

    def test_a_store_is_told_not_to_ask_the_person(self):
        """Else the one of Git for Windows opens a window, and the save waits."""
        self.helper("test \\\"$(git config --type=bool credential.interactive)\\\" = false")
        self.assertEqual(gitenv.can_reach(self.address), (True, None, True, []))

    def test_a_login_that_works_nowhere(self):
        found = gitenv.can_reach(self.address)
        self.assertEqual((found.ok, found.works_in_terminal, found.names),
                         (False, False, []))
        # The second is what a git says that knows credential.interactive.
        self.assertRegex(found.reason, "could not read Username|"
                                       "unable to get password from user")

    def test_no_time_left_to_find_the_variable(self):
        self.helper("test -n \\\"$STORE_KEY\\\"")
        with mock.patch.dict(os.environ, {"STORE_KEY": "x"}):
            calls = []

            def late(works, some):
                calls.append(some)
                raise gitenv._TooLate()

            with mock.patch.object(gitenv, "_needed", late):
                found = gitenv.can_reach(self.address)
        self.assertEqual((found.ok, found.works_in_terminal, found.names),
                         (False, True, []))
        self.assertIn("STORE_KEY", calls[0])

    def test_an_address_is_never_an_option(self):
        ran = os.path.join(self.tmp, "ran")
        found = gitenv.can_reach("--upload-pack=touch %s" % self.slashes(ran))
        self.assertFalse(found.ok)
        self.assertFalse(os.path.exists(ran))


if __name__ == "__main__":
    unittest.main()
