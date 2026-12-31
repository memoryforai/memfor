"""`tests/clean.sh`: a test command reaches neither the settings nor the notes of
the person who runs it.

Every arm uses DECOYS: a settings folder and a memory made here, to which the
planted variables lead. The control in `test_clean_the_decoy_can_be_hit` proves
that the same command without the wrapper does write there, so "nothing changed"
is not an empty claim. The real home folder is only ever named to be refused.
"""

import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

from tests._paths import REPO_ROOT

sys.path.insert(0, os.path.join(REPO_ROOT, "tests"))
sys.path.insert(0, os.path.join(REPO_ROOT, "scripts"))

import _ci_gate as cg             # noqa: E402
import _clean_places as places    # noqa: E402
from agentware_lib.core.gitio import git_bash  # noqa: E402

BASH = git_bash() if os.name == "nt" else "bash"
CLI = os.path.join(REPO_ROOT, "scripts", "agentware")
MARK = "AGENTWARE_TESTS_CLEAN"

#: What a command in the wrapper may see. PWD, SHLVL and _ come from a shell.
SHORT_LIST = {"PATH", "LANG", "TERM", "HOME", "USERPROFILE", "TMPDIR", MARK}
WINDOWS_LIST = {"SYSTEMROOT", "COMSPEC", "PATHEXT", "APPDATA", "LOCALAPPDATA",
                "TEMP", "TMP"}
SHOW_ENV = "import json, os; print(json.dumps(dict(os.environ)))"


def tree_digest(folder):
    """Names and bytes of everything below `folder`."""
    found = {}
    for base, dirs, files in os.walk(folder):
        for name in dirs:
            found[os.path.relpath(os.path.join(base, name), folder)] = "folder"
        for name in files:
            path = os.path.join(base, name)
            with open(path, "rb") as f:
                found[os.path.relpath(path, folder)] = \
                    hashlib.sha256(f.read()).hexdigest()
    return found


class CleanCase(unittest.TestCase):
    """A temp folder with a decoy settings folder that names a decoy memory."""

    def setUp(self):
        self.tmp = os.path.realpath(tempfile.mkdtemp(prefix="aw-cleanw-"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.decoys = os.path.join(self.tmp, "decoys")
        self.memory = os.path.join(self.decoys, "memory")
        self.settings = os.path.join(self.decoys, "settings")
        os.makedirs(os.path.join(self.memory, "teams", "ops"))
        os.makedirs(self.settings)
        self.write(os.path.join(self.memory, "note.md"), "a note\n")
        self.write(os.path.join(self.settings, "config.env"),
                   "AGENTWARE_KNOWLEDGE_DIR=%s\n" % self.memory)

    @staticmethod
    def write(path, text):
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)

    def env(self, **more):
        """The environment of a careless caller, without the wrapper's mark."""
        env = {k: v for k, v in os.environ.items()
               if not k.startswith(("AGENTWARE_", "MEMFOR_"))}
        env.update(more)
        return env

    def planted(self):
        return self.env(AGENTWARE_CONFIG_HOME=self.settings,
                        AGENTWARE_KNOWLEDGE_DIR=self.memory,
                        AGENTWARE_ORG_ROOT=self.memory, AGENTWARE_TEAM="ops",
                        MEMFOR_START="a-start", HOME=self.decoys,
                        USERPROFILE=self.decoys)

    def clean(self, *argv, env=None, root=REPO_ROOT, stdin=""):
        return subprocess.run(
            [BASH, os.path.join(root, "tests", "clean.sh")] + list(argv),
            cwd=root, env=self.env() if env is None else env, input=stdin,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
            encoding="utf-8")

    def assertRefused(self, proc, *words):
        self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)
        self.assertNotIn("STARTED", proc.stdout)
        for word in words:
            self.assertIn(word, proc.stderr)


class NothingIsInheritedTest(CleanCase):

    def test_clean_the_command_sees_only_the_short_list(self):
        proc = self.clean(sys.executable, "-c", SHOW_ENV, env=self.planted())
        self.assertEqual(proc.returncode, 0, proc.stderr)
        seen = json.loads(proc.stdout)
        allowed = SHORT_LIST | (WINDOWS_LIST if os.name == "nt" else set())
        # macOS adds __CF_USER_TEXT_ENCODING to every process by itself, and
        # Python LC_CTYPE where the locale is C.
        extra = set(seen) - allowed - {"PWD", "SHLVL", "_", "LC_CTYPE",
                                       "__CF_USER_TEXT_ENCODING"}
        if os.name != "nt":     # Windows and Git Bash add variables of their own
            self.assertEqual(extra, set())
        self.assertEqual([n for n in extra
                          if n.startswith(("AGENTWARE_", "MEMFOR_"))], [])
        self.assertNotIn(seen["HOME"], (self.decoys, places.real_home()))
        self.assertFalse(os.path.exists(seen["HOME"]), "the home was left behind")
        self.assertFalse(os.path.exists(seen["TMPDIR"]))

    def test_clean_the_decoy_can_be_hit(self):
        """The control: without the wrapper the same command changes the decoy. The start
        that is not there refuses it by itself, so it is taken out for the control."""
        before = tree_digest(self.decoys)
        planted = self.planted()

        def command():
            return subprocess.run(
                [sys.executable, CLI, "config", "--set-user-handle", "ana"], env=planted,
                stdout=subprocess.PIPE, stderr=subprocess.STDOUT).returncode
        self.assertEqual((command(), tree_digest(self.decoys)), (125, before))
        self.assertEqual(planted.pop("MEMFOR_START"), "a-start")
        self.assertEqual(command(), 0)
        self.assertNotEqual(tree_digest(self.decoys), before)

    def test_clean_decoy_memory_and_settings_stay_byte_for_byte(self):
        before = tree_digest(self.decoys)
        body = (
            "import os, subprocess, sys\n"
            "kb = os.path.join(os.environ['HOME'], 'kb')\n"
            "for words in (['init', '--knowledge-dir', kb],\n"
            "              ['config', '--set-user-handle', 'ana'],\n"
            "              ['learn', '--topic', 't one', '--summary', 's one',\n"
            "               '--tags', 'a', '--content', 'text']):\n"
            "    code = subprocess.call([sys.executable, sys.argv[1]] + words)\n"
            "    print('CODE', words[0], code)\n"
            "print('NOTES', len(os.listdir(os.path.join(kb, 'learnings'))))\n")
        proc = self.clean(sys.executable, "-c", body, CLI, env=self.planted())
        for verb in ("init", "config", "learn"):
            self.assertIn("CODE %s 0" % verb, proc.stdout, proc.stderr)
        self.assertEqual(tree_digest(self.decoys), before)

    def test_clean_git_has_a_neutral_name(self):
        proc = self.clean("git", "config", "--global", "--list",
                          env=self.planted())
        self.assertIn("user.name=clean test", proc.stdout)
        self.assertIn("user.email=clean@example.invalid", proc.stdout)

    def test_clean_the_exit_code_and_stdin_are_passed_on(self):
        self.assertEqual(self.clean(BASH, "-c", "exit 7").returncode, 7)
        proc = self.clean(sys.executable, "-c",
                          "import sys; print(sys.stdin.read().upper())",
                          stdin="hello")
        self.assertIn("HELLO", proc.stdout)

    def test_clean_a_wrong_call_starts_nothing(self):
        self.assertRefused(self.clean(), "no command")
        self.assertRefused(self.clean("--hom", self.tmp, "echo", "STARTED"),
                           "unknown option")
        self.assertRefused(self.clean("--memory", "", "echo", "STARTED"),
                           "needs a folder")

    def test_clean_the_tests_package_drops_the_start_variables(self):
        proc = subprocess.run(
            [sys.executable, "-c", "import tests; " + SHOW_ENV], cwd=REPO_ROOT,
            env=self.env(MEMFOR_START="a-start", MEMFOR_TEAM="ops"),
            stdout=subprocess.PIPE, text=True)
        self.assertEqual([n for n in json.loads(proc.stdout)
                          if n.startswith("MEMFOR_")], [])

    def test_clean_the_fresh_clone_test_drops_the_settings_of_the_caller(self):
        from tests.e2e import test_fresh_clone
        planted = {"AGENTWARE_CONFIG_HOME": self.settings,
                   "AGENTWARE_ORG_ROOT": self.memory, "AGENTWARE_TEAM": "ops"}
        saved = {k: os.environ.get(k) for k in planted}
        os.environ.update(planted)
        try:
            env = test_fresh_clone._hermetic_env("a-home", "a-kb")
        finally:
            for key, value in saved.items():
                if value is None:
                    del os.environ[key]
                else:
                    os.environ[key] = value
        self.assertEqual(set(planted) & set(env), set())


class RefusedFoldersTest(CleanCase):

    def _ask_a_decoy_first(self):
        """Names a REAL folder only to a wrapper that has just heeded a refusal.

        A wrapper that goes on after a "no" makes the folder it was given. With
        the check taken out, this very class made folders in a real home once.
        """
        self.assertRefused(
            self.clean("--home", os.path.join(self.memory, "x"), "echo", "STARTED",
                       env=self.env(AGENTWARE_CONFIG_HOME=self.settings)),
            self.memory)
        self.assertFalse(os.path.exists(os.path.join(self.memory, "x")))

    def test_clean_the_real_home_and_what_holds_it_are_refused(self):
        home = places.real_home()
        self.assertTrue(places.refusal(home, home))    # before the script is asked
        self._ask_a_decoy_first()
        for option in ("--home", "--memory"):
            for folder in (home, os.path.dirname(home)):
                # $HOME says something else; the user database is believed.
                self.assertRefused(self.clean(option, folder, "echo", "STARTED",
                                              env=self.planted()), "home folder")

    def test_clean_the_private_folders_are_refused(self):
        home = places.real_home()
        self._ask_a_decoy_first()
        for name in (".memfor", ".agentware", ".agentware-other"):
            folder = os.path.join(home, name, "not-there-aw-clean")
            self.assertTrue(places.refusal(folder, home))
            for option in ("--home", "--memory"):
                self.assertRefused(self.clean(option, folder, "echo", "STARTED"),
                                   name)
            self.assertFalse(os.path.exists(folder))
        # A neighbour whose name only begins alike is an ordinary folder.
        self.assertIsNone(places.refusal(
            os.path.join(home, ".memfor-tests", "home"), home))

    def test_clean_a_link_or_other_letter_case_does_not_help(self):
        home = os.path.join(self.tmp, "someone")
        private = os.path.join(home, ".agentware")
        os.makedirs(private)
        self.assertTrue(places.refusal(os.path.join(home, ".AgentWare", "x"), home))
        if os.name != "nt":     # an ordinary Windows account may not make links
            link = os.path.join(self.tmp, "link")
            os.symlink(private, link)
            self.assertTrue(places.refusal(os.path.join(link, "x"), home))
            moved = os.path.join(self.tmp, "elsewhere")
            os.makedirs(moved)
            os.symlink(moved, os.path.join(home, ".memfor"))
            self.assertTrue(places.refusal(os.path.join(moved, "x"), home))

    def test_clean_a_memory_of_the_real_settings_is_refused(self):
        env = self.env(AGENTWARE_CONFIG_HOME=self.settings)
        for folder in (self.memory, os.path.join(self.memory, "teams", "ops"),
                       self.decoys):
            for option in ("--home", "--memory"):
                self.assertRefused(self.clean(option, folder, "echo", "STARTED",
                                              env=env), self.memory)
        # Also one that only a variable of the caller names.
        self.assertRefused(
            self.clean("--memory", self.memory, "echo", "STARTED",
                       env=self.env(AGENTWARE_ORG_ROOT=self.memory)), self.memory)

    def test_clean_settings_nobody_can_read_are_named_and_closed(self):
        closed = os.path.join(self.tmp, "closed")
        os.makedirs(os.path.join(closed, "config.env"))    # a folder: unreadable
        env = self.env(AGENTWARE_CONFIG_HOME=closed)
        self.assertRefused(self.clean("--memory", os.path.join(closed, "kb"),
                                      "echo", "STARTED", env=env),
                           os.path.join(closed, "config.env"))
        proc = self.clean("echo", "STARTED", env=env)
        self.assertEqual((proc.returncode, proc.stdout.strip()), (0, "STARTED"))
        self.assertIn(os.path.join(closed, "config.env"), proc.stderr)

    def test_clean_every_place_that_names_a_memory_is_read(self):
        home = os.path.join(self.tmp, "someone")
        for name in (".agentware", ".agentware-two", ".memfor"):
            os.makedirs(os.path.join(home, name))
        self.write(os.path.join(home, ".agentware", "config.env"),
                   "# AGENTWARE_KNOWLEDGE_DIR=/no\nAGENTWARE_ORG_ROOT='~/one'\n")
        self.write(os.path.join(home, ".agentware-two", "config.env"),
                   'AGENTWARE_KNOWLEDGE_DIR = "~/two"\nAGENTWARE_TEAM=ops\n')
        self.write(os.path.join(home, ".memfor", "settings.json"), json.dumps(
            {"format": 1, "flat": os.path.join(home, "flat"),
             "repositories": {"work": {"folder": os.path.join(home, "work"),
                                       "moved_from": [os.path.join(home, "old")]}}}))
        memories, closed = places.named_memories(home, {})
        self.assertEqual({os.path.relpath(m, home) for m in memories
                          if places.inside(m, home)},
                         {"one", "two", "flat", "work", "old"})
        self.assertEqual(closed, [])
        self.write(os.path.join(home, ".memfor", "settings.json"), "{ broken")
        self.assertEqual(places.named_memories(home, {})[1],
                         [os.path.join(home, ".memfor", "settings.json")])


class KeptFoldersTest(CleanCase):

    def test_clean_a_kept_home_and_memory_stay(self):
        home, memory = (os.path.join(self.tmp, n) for n in ("home", "scratch"))
        body = ("import os; open(os.path.join(os.environ['HOME'], 'h'), 'w');"
                "open(os.path.join(os.environ['AGENTWARE_KNOWLEDGE_DIR'], 'm'),"
                " 'w')")
        proc = self.clean("--home", home, "--memory", memory, sys.executable,
                          "-c", body, env=self.planted())
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertTrue(os.path.isfile(os.path.join(home, "h")))
        self.assertEqual(os.listdir(memory), ["m"])

    def test_clean_a_kept_home_keeps_its_own_git_name(self):
        home = os.path.join(self.tmp, "home")
        os.makedirs(home)
        self.write(os.path.join(home, ".gitconfig"), "[user]\n\tname = ana\n")
        proc = self.clean("--home", home, "git", "config", "--global", "user.name")
        self.assertEqual(proc.stdout.strip(), "ana")

    def test_clean_the_token_is_handed_over_and_never_shown(self):
        home, token = os.path.join(self.tmp, "home"), "tok-" + "a1" * 20
        os.makedirs(home)
        self.write(os.path.join(home, ".token"), token + "\n")
        body = ("import hashlib, os; print(hashlib.sha256(os.environ["
                "'CLAUDE_CODE_OAUTH_TOKEN'].encode()).hexdigest())")
        proc = self.clean("--home", home, sys.executable, "-c", body)
        self.assertEqual(proc.stdout.strip(),
                         hashlib.sha256(token.encode()).hexdigest(), proc.stderr)
        self.assertNotIn(token, proc.stdout + proc.stderr)
        if os.name != "nt":     # what every user of the computer could read
            shown = self.clean("--home", home, "ps", "-A", "-ww", "-o", "args")
            self.assertEqual(shown.returncode, 0, shown.stderr)
            self.assertIn("clean.sh", shown.stdout)
            self.assertNotIn(token, shown.stdout)

    def test_clean_without_a_kept_home_no_token_is_handed_over(self):
        self.write(os.path.join(self.decoys, ".token"), "tok-decoy")
        env = self.planted()
        env["CLAUDE_CODE_OAUTH_TOKEN"] = "tok-inherited"
        proc = self.clean(sys.executable, "-c", SHOW_ENV, env=env)
        self.assertNotIn("CLAUDE_CODE_OAUTH_TOKEN", json.loads(proc.stdout))


class TheEngineIsAskedFirstTest(CleanCase):
    """A settings file inside the checkout wins even in an empty home."""

    def setUp(self):
        super().setUp()
        self.root = os.path.join(self.tmp, "checkout")
        os.makedirs(os.path.join(self.root, "tests"))
        for name in ("clean.sh", "_clean_places.py", "_ci_gate.py",
                     "_start_profile.py", "_suite_gate.py", "_parity_sweep.py",
                     "_parity_mutations.py"):
            shutil.copy(os.path.join(REPO_ROOT, "tests", name),
                        os.path.join(self.root, "tests", name))
        shutil.copy(os.path.join(REPO_ROOT, "AGENTS.md"), self.root)  # root marker
        shutil.copytree(os.path.join(REPO_ROOT, "scripts"),
                        os.path.join(self.root, "scripts"),
                        ignore=shutil.ignore_patterns("__pycache__"))

    def _name_in_checkout(self, folder):
        os.makedirs(os.path.join(self.root, ".agentware"), exist_ok=True)
        self.write(os.path.join(self.root, ".agentware", "config.env"),
                   "AGENTWARE_KNOWLEDGE_DIR=%s\n" % folder)

    def test_clean_an_engine_with_another_memory_starts_nothing(self):
        proc = self.clean("echo", "STARTED", root=self.root)
        self.assertEqual((proc.returncode, proc.stdout.strip()), (0, "STARTED"),
                         proc.stderr)
        self._name_in_checkout(self.memory)
        self.assertRefused(self.clean("echo", "STARTED", root=self.root),
                           "memory", "not the scratch memory")

    def test_clean_the_scratch_memory_wins_over_the_checkout(self):
        self._name_in_checkout(self.memory)
        scratch = os.path.join(self.tmp, "scratch")
        proc = self.clean("--memory", scratch, "echo", "STARTED", root=self.root)
        self.assertEqual((proc.returncode, proc.stdout.strip()), (0, "STARTED"),
                         proc.stderr)

    def test_clean_a_memory_inside_the_kept_home_is_scratch(self):
        home = os.path.join(self.tmp, "home")
        os.makedirs(os.path.join(home, ".agentware"))
        self.write(os.path.join(home, ".agentware", "config.env"),
                   "AGENTWARE_KNOWLEDGE_DIR=%s\n" % os.path.join(home, "notes"))
        proc = self.clean("--home", home, "echo", "STARTED", root=self.root)
        self.assertEqual((proc.returncode, proc.stdout.strip()), (0, "STARTED"),
                         proc.stderr)
        self.write(os.path.join(home, ".agentware", "config.env"),
                   "AGENTWARE_KNOWLEDGE_DIR=%s\n" % self.memory)
        self.assertRefused(self.clean("--home", home, "echo", "STARTED",
                                      root=self.root), "not the scratch memory")

    def test_clean_an_engine_that_fails_starts_nothing(self):
        self.write(os.path.join(self.root, "scripts", "agentware"),
                   "raise SystemExit('broken engine')\n")
        self.assertRefused(self.clean("echo", "STARTED", root=self.root),
                           "broken engine")

    def test_clean_the_ci_gate_starts_itself_once_through_the_wrapper(self):
        """The wrapper of this checkout writes down each start of itself."""
        script = os.path.join(self.root, "tests", "clean.sh")
        with open(script, encoding="utf-8") as f:
            body = f.read()
        log = os.path.join(self.tmp, "starts").replace(os.sep, "/")
        self.write(script, body.replace("set -u\n", "set -u\necho x >> '%s'\n"
                                        % log, 1))
        gate = os.path.join(self.root, "tests", "_ci_gate.py")
        proc = subprocess.run([sys.executable, gate, "--stage", "no-such-stage"],
                              env=self.planted(), stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT, text=True)
        self.assertEqual(proc.returncode, 2, proc.stdout)
        self.assertIn("unknown stage", proc.stdout)
        with open(log, encoding="utf-8") as f:
            self.assertEqual(f.read().split(), ["x"])

    def test_clean_the_mark_speaks_only_for_its_own_home(self):
        other = os.path.join(self.tmp, "other")
        os.makedirs(other)
        self.assertTrue(cg.is_clean({MARK: other, "HOME": other}))
        for env in ({}, {"HOME": other}, {MARK: other},
                    {MARK: other, "HOME": self.decoys},
                    {MARK: os.path.join(self.tmp, "gone"), "HOME": other}):
            self.assertFalse(cg.is_clean(env), env)


if __name__ == "__main__":
    unittest.main()
