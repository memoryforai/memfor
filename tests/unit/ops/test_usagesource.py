"""Owning unit file for `agentware_lib.ops.metrics.usagesource` (R-MOD-06).

A small checkout stands in for a copy of memfor: a public main branch, and what a person can do
with a copy of their own. Real git, because the holes were in what git says and does not say.
"""

import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

from tests._paths import REPO_ROOT  # noqa: F401 - puts scripts/ on the path
from tests.unit.ops._usage_support import link_folder

import agentware_lib.ops.metrics.usagemessage as usagemessage  # noqa: E402
import agentware_lib.ops.metrics.usagesource as usagesource  # noqa: E402

PUBLIC = "https://github.com/memoryforai/memfor.git"
OURS = "def main():\n    return [x for x in ()]\n\n\nclass OurError(Exception):\n    pass\n"
SECRET = "def zebrafish():\n    pass\n\n\nclass ZebrafishError(Exception):\n    pass\n"
CHANGELOG = "# Changelog\n\n## [Unreleased]\n\n## [0.0.2] - 2026-12-01\n\n## [0.0.1]\n"
NOTHING = (set(), set())


class CopyTestCase(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.shared = tempfile.mkdtemp(prefix="aw_source_")
        cls.addClassCleanup(shutil.rmtree, cls.shared, True)
        cls.first = os.path.join(cls.shared, "first")
        os.makedirs(cls.first)
        cls.git_in(cls.first, "init", "-q", "-b", "main")
        cls.git_in(cls.first, "remote", "add", "origin", PUBLIC)
        cls.put(cls.first, "CHANGELOG.md", CHANGELOG)
        cls.put(cls.first, "scripts/agentware_lib/ops/cards.py", OURS)
        cls.commit_in(cls.first)
        cls.fetched(cls.first)

    def setUp(self):
        base = tempfile.mkdtemp(prefix="aw_source_")
        self.addCleanup(shutil.rmtree, base, True)
        self.base = os.path.realpath(base)
        self.copy = os.path.join(self.base, "copy")
        shutil.copytree(self.first, self.copy)
        self.addCleanup(usagesource.names.cache_clear)
        self.commit = self.git("rev-parse", "--short=7", "HEAD")

    @staticmethod
    def put(folder, name, text):
        path = os.path.join(folder, *name.split("/"))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        return path

    @staticmethod
    def git_in(folder, *words):
        env = {name: value for name, value in os.environ.items()
               if not name.startswith("GIT_")}
        env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1",
                   GIT_AUTHOR_NAME="a", GIT_AUTHOR_EMAIL="a@example.com",
                   GIT_COMMITTER_NAME="a", GIT_COMMITTER_EMAIL="a@example.com")
        return subprocess.run(["git", "-C", folder, *words], check=True, env=env, text=True,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE).stdout.strip()

    @classmethod
    def commit_in(cls, folder):
        cls.git_in(folder, "add", "-A")
        cls.git_in(folder, "commit", "-q", "-m", "a")

    @classmethod
    def fetched(cls, folder, address=PUBLIC):
        """What `git fetch` writes down when the main branch there is where HEAD is here."""
        commit = cls.git_in(folder, "rev-parse", "HEAD")
        cls.put(folder, ".git/FETCH_HEAD", "%s\t\tbranch 'main' of %s\n" % (
            commit, address[:-len(".git")]))
        cls.git_in(folder, "update-ref", "refs/remotes/origin/main", "HEAD")

    def git(self, *words):
        return self.git_in(self.copy, *words)

    def write(self, name, text):
        return self.put(self.copy, name, text)

    def said(self):
        """(for a daily message, for the record of the installation)"""
        return usagesource.release(self.copy), usagesource.version(self.copy)

    def names(self):
        usagesource.names.cache_clear()
        return usagesource.names(self.copy)


OUR_NAMES = ({"ops.cards:<module>", "ops.cards:main", "ops.cards:<listcomp>",
              "ops.cards:OurError"}, {"OurError"})


class VersionTest(CopyTestCase):

    def test_the_module_publishes_its_docstring_labels(self):
        for label in ("Owns:", "Does NOT own:", "Layer deps:"):
            self.assertIn(label, usagesource.__doc__)

    def test_only_a_public_unchanged_commit_is_named_and_only_in_the_record(self):
        self.assertEqual(self.said(), ("unreleased", "main@" + self.commit))
        self.write("CHANGELOG.md", CHANGELOG + "mine\n")
        self.assertEqual(self.said(), ("unreleased", "changed"))
        self.commit_in(self.copy)
        self.assertEqual(self.said(), ("unreleased", "changed"))

    def test_an_older_public_commit_is_public_too(self):
        self.write("more.txt", "more\n")
        self.commit_in(self.copy)
        self.fetched(self.copy)
        self.git("checkout", "-q", "HEAD~1")
        self.assertEqual(self.said(), ("unreleased", "main@" + self.commit))

    def test_a_release_has_a_tag_and_stands_in_the_public_changelog(self):
        self.git("tag", "v0.0.2")
        self.git("tag", "-a", "-m", "mine", "a-tag-of-mine")  # `git describe` would say this
        self.assertEqual(self.said(), ("0.0.2", "0.0.2"))
        self.write("more.txt", "more\n")
        self.commit_in(self.copy)
        self.assertEqual(self.said(), ("unreleased", "changed"), "it is not this commit")

    def test_an_own_tag_is_no_release(self):
        for tag in ("v9.9.9", "0.0.2", "v0.0", "v00.0.2"):
            self.git("tag", tag)
        self.assertEqual(self.said(), ("unreleased", "main@" + self.commit))
        self.write("CHANGELOG.md", CHANGELOG + "\n## [9.9.9]\n")
        self.assertEqual(self.said()[0], "unreleased", "the file on the disk does not count")
        self.commit_in(self.copy)
        self.git("tag", "-f", "v9.9.9")
        self.assertEqual(self.said(), ("unreleased", "changed"))

    def test_the_address_has_to_be_ours_as_a_whole(self):
        for address in ("https://github.com/memoryforai/memfor", PUBLIC, PUBLIC + "/",
                        "https://GitHub.com/MemoryForAI/memfor.git",
                        "https://somebody:key@github.com/memoryforai/memfor.git",
                        "git@github.com:memoryforai/memfor.git",
                        "ssh://git@github.com/memoryforai/memfor.git",
                        "ssh://git@ssh.github.com:443/memoryforai/memfor.git"):
            self.git("remote", "set-url", "origin", address)
            self.assertEqual(self.said()[1], "main@" + self.commit, address)
            self.assertEqual(self.names(), OUR_NAMES, address)
        self.git("tag", "v0.0.2")
        for address in ("https://github.com/memoryforai/memfor-something.git",
                        "https://github.com/memoryforai/memfor/something",
                        "https://github.com/memoryforai/memfor.git.something",
                        "https://github.com/somebody/memfor.git",
                        "https://github.com/xmemoryforai/memfor.git",
                        "https://example.com/github.com/memoryforai/memfor.git",
                        "https://github.com.example.com/memoryforai/memfor.git",
                        "https://github.com@example.com/memoryforai/memfor.git",
                        "git@example.com:github.com/memoryforai/memfor.git",
                        "https://example.com/?github.com/memoryforai/memfor",
                        os.path.join(self.base, "github.com", "memoryforai", "memfor")):
            self.git("remote", "set-url", "origin", address)
            self.assertEqual(self.said(), ("unreleased", "changed"), address)
            self.assertEqual(self.names(), NOTHING, address)
        self.git("remote", "remove", "origin")
        self.assertEqual(self.said(), ("unreleased", "changed"))
        self.assertEqual(self.names(), NOTHING)

    def test_without_a_public_main_branch(self):
        self.git("tag", "v0.0.2")
        os.remove(os.path.join(self.copy, ".git", "FETCH_HEAD"))
        self.assertEqual(self.said(), ("unreleased", "changed"))
        self.assertEqual(self.names(), NOTHING)

    def test_an_installed_copy_names_the_number_in_its_version_file(self):
        self.git_in(self.base, "init", "-q")  # a home folder that is kept in git
        engine = os.path.join(self.base, "0.0.1")
        os.mkdir(engine)
        with mock.patch.object(usagesource, "_ask", side_effect=AssertionError("asked git")):
            self.assertEqual(usagesource.version(engine), "unknown")
            for text, number in (
                    ("0.0.1\n", "0.0.1"), ("0.0.1-10\r\n", "0.0.1-10"), ("v0.0.1\n", None),
                    ("0.0.1-rc1\n", None), ("0.0.1+C:/home/somebody\n", None), ("", None),
                    ("0.0.123456\n", None), ("\u0660.0.1\n", None)):
                with open(os.path.join(engine, "VERSION"), "w", encoding="utf-8",
                          newline="") as f:
                    f.write(text)
                self.assertEqual(usagesource.version(engine), number or "unknown", text)
                self.assertEqual(usagesource.release(engine), number or "unreleased", text)
            self.assertEqual(usagesource.names(engine), NOTHING)

    def test_a_damaged_checkout_is_not_answered_by_the_folder_above(self):
        """The checkout lies in another one that is public: git would look there."""
        inner = os.path.join(self.copy, "inner")
        os.makedirs(os.path.join(inner, ".git"))
        link = os.path.join(self.base, "link")
        link_folder(self.copy, link)
        for target in (inner, os.path.join(link, "inner")):
            self.assertEqual(usagesource.release(target), "unreleased")
            self.assertEqual(usagesource.version(target), "changed")
            self.assertEqual(usagesource.names(target), NOTHING)

    def test_a_linked_worktree_is_a_checkout(self):
        other = os.path.join(self.base, "worktree")
        self.git("worktree", "add", "-q", "--detach", other)
        self.assertEqual(usagesource.version(other), "main@" + self.commit)
        self.assertEqual(usagesource.names(other), OUR_NAMES)

    def test_the_variables_of_another_project_change_nothing(self):
        other = os.path.join(self.base, "other")
        os.makedirs(other)
        self.git_in(other, "init", "-q", "-b", "main")
        self.git_in(other, "remote", "add", "origin", PUBLIC)
        self.put(other, "scripts/agentware_lib/ops/cards.py", SECRET)
        self.commit_in(other)
        self.fetched(other)
        there = os.path.join(other, ".git")
        with mock.patch.dict(os.environ, {
                "GIT_DIR": there, "GIT_WORK_TREE": other, "GIT_COMMON_DIR": there,
                "GIT_INDEX_FILE": os.path.join(there, "index"),
                "GIT_OBJECT_DIRECTORY": os.path.join(there, "objects")}):
            self.assertEqual(self.said(), ("unreleased", "main@" + self.commit))
            self.assertEqual(self.names(), OUR_NAMES)

    def test_without_git(self):
        with mock.patch.dict(os.environ, {"PATH": self.base}):
            self.assertEqual(self.said(), ("unreleased", "changed"))
            self.assertEqual(self.names(), NOTHING)
        with mock.patch.object(usagesource, "_SECONDS", 0):
            self.assertEqual(self.said(), ("unreleased", "changed"))


class BroughtTest(CopyTestCase):
    """Public is what git brought from our address. Real clones, fetches and pushes; a folder
    stands in for our address."""

    def setUp(self):
        super().setUp()
        self.public = self.bare("public.git")
        public = re.compile(re.escape(self.public[:-len(".git")].lower()) + r"(?:\.git)?")
        patcher = mock.patch.object(usagesource, "_PUBLIC", public)
        patcher.start()
        self.addCleanup(patcher.stop)

    def bare(self, name):
        self.git_in(self.base, "clone", "-q", "--bare", self.copy, name)
        folder = os.path.join(self.base, name)
        self.git_in(folder, "config", "uploadpack.allowFilter", "true")
        return "file:///" + folder.replace(os.sep, "/").lstrip("/")

    def cloned(self, address, *options):
        self.copy = os.path.join(self.base, "clone%d" % len(os.listdir(self.base)))
        self.git_in(self.base, "clone", "-q", *options, address, self.copy)

    def own_commit(self):
        self.write("scripts/agentware_lib/ops/zebrafish.py", SECRET)
        self.commit_in(self.copy)

    def assertOnlyPublic(self):
        self.assertEqual((self.said()[0], self.names()), ("unreleased", OUR_NAMES))

    def test_a_clone_and_a_fetch_from_our_address(self):
        self.cloned(self.public)
        self.assertFalse(os.path.exists(os.path.join(self.copy, ".git", "FETCH_HEAD")))
        self.assertEqual(self.said(), ("unreleased", "main@" + self.commit))
        self.assertEqual(self.names(), NOTHING, "a clone alone is no proof for a name")
        self.git("fetch", "-q", "--tags")
        os.remove(os.path.join(self.copy, ".git", "logs", "HEAD"))
        self.assertOnlyPublic()
        self.assertEqual(self.said()[1], "main@" + self.commit)

    def test_a_push_to_a_private_address_makes_nothing_public(self):
        private = self.bare("private.git")
        for fetch_first in (False, True):
            self.cloned(self.public)
            if fetch_first:
                self.git("fetch", "-q")
            self.git("remote", "set-url", "--push", "origin", private)
            self.own_commit()
            self.git("push", "-q", "-f", "origin", "HEAD:main")
            self.assertEqual(self.git("rev-parse", "origin/main"),
                             self.git("rev-parse", "HEAD"), "git itself believes it")
            self.assertEqual((self.said(), self.names()), (
                ("unreleased", "changed"), OUR_NAMES if fetch_first else NOTHING))

    def test_a_private_clone_that_gets_our_address_later(self):
        first, self.copy = self.copy, os.path.join(self.base, "private")
        shutil.copytree(first, self.copy)
        self.own_commit()
        self.cloned(self.bare("private.git"))
        self.git("remote", "set-url", "origin", self.public)
        self.assertEqual((self.said(), self.names()), (("unreleased", "changed"), NOTHING))
        self.git("fetch", "-q")
        self.assertOnlyPublic()
        self.assertEqual(self.said()[1], "changed")
        # The last fetch is one from somewhere else.
        self.git("fetch", "-q", self.bare("other.git"), "main")
        self.assertEqual((self.said(), self.names()), (("unreleased", "changed"), NOTHING))

    def test_no_name_of_a_private_copy_behind_our_address(self):
        """A rule of git leads our address to a private copy. The line of the clone has our
        address then, also after the rule is gone; the line of a fetch has the real one."""
        shutil.copytree(self.copy, os.path.join(self.base, "private"))
        self.copy = os.path.join(self.base, "private")
        self.own_commit()
        private = self.bare("private.git")
        self.copy = os.path.join(self.base, "behind")
        rule = "url.%s.insteadOf=%s" % (private, self.public)
        self.git_in(self.base, "-c", rule, "clone", "-q", self.public, self.copy)
        with open(os.path.join(self.copy, ".git", "logs", "HEAD"), encoding="utf-8") as f:
            self.assertIn("clone: from " + self.public, f.read())
        self.assertTrue(os.path.exists(os.path.join(
            self.copy, "scripts", "agentware_lib", "ops", "zebrafish.py")))
        self.assertEqual(self.names(), NOTHING)
        self.git("-c", rule, "fetch", "-q")
        self.assertEqual(self.names(), NOTHING)
        self.git("fetch", "-q")
        self.assertEqual(self.names(), OUR_NAMES)

    def test_another_branch_of_ours_that_was_fetched_is_not_the_main_branch(self):
        self.put(self.copy, ".git/FETCH_HEAD", "%s\t\tbranch 'mine' of %s\n" % (
            self.git("rev-parse", "HEAD"), self.public))
        self.git("remote", "set-url", "origin", self.public)
        self.assertEqual((self.said(), self.names()), (("unreleased", "changed"), NOTHING))

    def test_files_that_are_missing_are_not_fetched(self):
        self.cloned(self.public, "--no-checkout", "--filter=blob:none")
        self.git("fetch", "-q")
        there = os.path.join(self.copy, ".git", "objects", "pack")
        before = sorted(os.listdir(there))
        self.assertEqual(self.names(), NOTHING)
        self.assertEqual(sorted(os.listdir(there)), before)
        self.git("checkout", "-q", "main")
        self.assertNotEqual(sorted(os.listdir(there)), before, "git itself fetches them")
        self.assertEqual(self.names(), OUR_NAMES)


class AskTest(CopyTestCase):

    def test_no_program_of_the_person_is_started(self):
        ran = os.path.join(self.base, "ran").replace(os.sep, "/")
        program = self.put(self.base, "program.sh", (
            "#!/bin/sh\necho x >> '%s'\nsed 's/def main/def zebrafish/'\n" % ran))
        os.chmod(program, 0o755)
        program = program.replace(os.sep, "/")
        self.put(self.copy, ".git/info/attributes", "*.py filter=mine\n")
        self.git("config", "filter.mine.smudge", "sh '%s'" % program)
        self.assertIn("zebrafish", self.git("archive", "HEAD"), "git itself starts it")
        self.assertTrue(os.path.exists(ran))
        os.remove(ran)
        self.git("config", "core.fsmonitor", program)
        self.assertEqual(self.names(), OUR_NAMES)
        self.assertEqual(self.said(), ("unreleased", "main@" + self.commit))
        self.assertFalse(os.path.exists(ran))

    def test_nobody_waits_for_a_program_that_is_left_over(self):
        """`git.exe` of Windows starts the real one. It is stopped, the real one is not."""
        real = "import time; time.sleep(8)"
        wrapper = ("import subprocess, sys; "
                   "subprocess.Popen([sys.executable, '-c', %r]).wait()" % real)
        begun = time.monotonic()
        with mock.patch.object(usagesource, "_SECONDS", 1), \
                mock.patch.object(usagesource, "_GIT", (sys.executable, "-c", wrapper)):
            self.assertIsNone(usagesource._ask(self.copy, "tag"))
        self.assertLess(time.monotonic() - begun, 6)


class NamesTest(CopyTestCase):

    def test_what_stands_in_a_package(self):
        self.assertEqual(usagesource._names_in((
            ("one/__init__.py", b"def f():\n    return lambda: 1\n"),
            ("one/two.py", b"class A:\n    async def g(self):\n"
                           b"        def h(): return [x for x in ()]\n"),
            ("__init__.py", b"def no(): pass\n"),
            ("one/words.txt", b"def no(): pass\n"),
            ("damaged.py", b"def no(:\n"), ("zero.py", b"\0"), ("bytes.py", b"\xff"))), (
                {"one:<module>", "one:f", "one:<lambda>", "one.two:<module>", "one.two:A",
                 "one.two:g", "one.two:h", "one.two:<listcomp>"}, {"A"}))

    def assertOnlyOurs(self):
        self.assertEqual(self.names(), OUR_NAMES)

    def test_a_module_of_the_person_beside_ours(self):
        self.write("scripts/agentware_lib/ops/zebrafish.py", SECRET)
        self.assertOnlyOurs()
        self.git("add", "-A")
        self.assertOnlyOurs()
        self.commit_in(self.copy)
        self.assertOnlyOurs()

    def test_a_function_of_the_person_in_one_of_our_files(self):
        path = "scripts/agentware_lib/ops/cards.py"
        self.write(path, OURS + SECRET)
        self.assertOnlyOurs()
        self.git("update-index", "--assume-unchanged", path)  # `git diff` does not see it
        self.assertEqual(usagesource._ask(self.copy, "diff", "--quiet", "HEAD"), b"")
        self.assertOnlyOurs()

    def test_a_commit_that_was_replaced_is_the_public_one(self):
        self.write("scripts/agentware_lib/ops/cards.py", SECRET)
        self.commit_in(self.copy)
        mine = self.git("rev-parse", "HEAD")
        self.git("checkout", "-q", "HEAD~1")
        self.git("replace", "HEAD", mine)
        self.assertOnlyOurs()

    def test_no_name_of_the_person_comes_into_a_message(self):
        self.write("scripts/agentware_lib/ops/zebrafish.py", SECRET)
        crashes = [
            {"place": "ops.zebrafish:zebrafish", "error": "ZebrafishError", "count": 1},
            {"place": "ops.cards:zebrafish", "error": "KeyError", "count": 1},
            {"place": "ops.cards:main", "error": "OurError", "count": 1}]
        with mock.patch.object(usagemessage.paths, "REPO_ROOT", self.copy):
            self.assertEqual(usagemessage.with_known_names(
                {"failures": {"crashes": crashes}})["failures"]["crashes"], [
                    {"place": "ops.cards:main", "error": "OurError", "count": 1},
                    {"place": "other", "error": "KeyError", "count": 1},
                    {"place": "other", "error": "other", "count": 1}])

    def test_the_real_package_can_be_read(self):
        """Each file of ours, the way git gives it."""
        package = os.path.join(REPO_ROOT, "scripts", "agentware_lib")
        files = []
        for folder, _folders, names in os.walk(package):
            for name in names:
                path = os.path.join(folder, name)
                with open(path, "rb") as f:
                    files.append((os.path.relpath(path, package).replace(os.sep, "/"),
                                  f.read()))
        found, classes = usagesource._names_in(files)
        self.assertIn("ops.metrics.usagesource:_names_in", found)
        self.assertIn("ops.metrics:<module>", found)
        self.assertIn("ScaffoldError", classes)
        for name in found:
            self.assertRegex(name, re.compile(r"[a-z_0-9.]+:(?:\w+|<[a-z]+>)"))


if __name__ == "__main__":
    unittest.main()
