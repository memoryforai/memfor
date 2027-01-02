"""Tests of `agentware_lib.features.setupcopy`: one empty place gets one branch, and
nobody gets a note who should not read it."""

from tests._paths import link_folder
from tests.unit.features._setup_support import SetupTestCase, gitenv

import contextlib
import functools
import http.server
import os
import threading
import unittest
from unittest import mock

import agentware_lib.features.setupcopy as setupcopy
import agentware_lib.ops.branchword as branchword
import agentware_lib.ops.gitlogin as gitlogin
import agentware_lib.ops.savebranch as savebranch
import agentware_lib.ops.saver as saver


WISH = setupcopy.Wish("")


class _Quiet(http.server.SimpleHTTPRequestHandler):
    """Answers everybody, or asks everybody for a login."""

    def log_message(self, *_):
        pass

    def do_GET(self):
        if not self.server.locked:
            return super().do_GET()
        self.send_response(401)
        self.send_header("WWW-Authenticate", 'Basic realm="x"')
        self.end_headers()


class CopyTestCase(SetupTestCase):

    def there(self, hub, *words):
        return self.git(self.tmp, "--git-dir", hub, *words)

    def branches(self, hub):
        return self.there(hub, "for-each-ref", "--format=%(refname:short)")

    def files(self, hub, branch="main"):
        return self.there(hub, "ls-tree", "-r", "--name-only", branch).split("\n")

    def kept(self, root):
        return savebranch.home(gitenv.Clone(root))


class FolderTest(CopyTestCase):

    def test_an_empty_folder_is_made_ready(self):
        self.done("--yes")
        stick = self.folder("stick", "my notes")
        said = self.done("repo", "personal", "--address", stick)
        self.assertIn("your memory is on", said)
        self.assertNotIn("exists only on this computer", said)
        self.assertEqual(self.branches(stick), "main")
        self.assertIn("teams/personal/.team-id", self.files(stick))
        self.assertEqual(self.there(stick, "symbolic-ref", "HEAD"), "refs/heads/main")
        self.assertEqual(self.data()["repositories"]["personal"]["address"],
                         stick.replace(os.sep, "/"))
        self.assertEqual(os.listdir(os.path.join(stick, "hooks"))
                         if os.path.isdir(stick + "/hooks") else [], [])
        before = self.everything()
        self.done("repo", "personal", "--address", stick)
        self.done("--yes")
        self.assertEqual(self.changed(before), [])
        clone = os.path.join(self.tmp, "clone")
        gitenv.git(self.tmp, "clone", "-q", stick, clone)
        self.assertTrue(os.path.isfile(clone + "/teams/personal/.initialized"))

    def test_sent_and_not_noted_here(self):
        """A lock file that a killed git has left. Nobody may read "Nothing was changed"."""
        self.done("--yes")
        stick = self.folder("stick")
        self.git(self.place, "remote", "add", "stick", stick)
        lock = self.write(self.place + "/.git/config.lock", "")
        said = self.half("repo", "personal", "--address", stick)
        self.assertEqual(self.branches(stick), "main", said)
        for part in ("your memory is on", "could not note that here", "could not lock",
                     "type the same line again"):
            self.assertIn(part, said)
        for part in ("Nothing was", "no second copy"):
            self.assertNotIn(part, said)
        os.unlink(lock)
        with mock.patch.object(setupcopy, "_noted", side_effect=gitenv.Busy("a save")):
            self.assertIn("could not note that here: a save.",
                          self.setup("repo", "personal", "--address", stick)[1])
        for words in (("repo", "personal", "--address", stick), ("--yes",)):
            self.done(*words)
            self.assertEqual(self.data()["repositories"]["personal"]["address"],
                             stick.replace(os.sep, "/"), words)
        self.assertEqual(self.git(self.place, "remote"), "stick")

    def test_git_cannot_enter_the_place(self):
        """The same lock file, and a folder that git has no name for yet. It is a git
        repository by then, so "Nothing was changed" would be wrong here too."""
        self.done("--yes")
        stick = self.folder("stick")
        lock = self.write(self.place + "/.git/config.lock", "")
        said = self.half("repo", "personal", "--address", stick)
        self.assertIn("could not lock", said)
        self.assertIn("Nothing was sent.", said)
        self.assertNotIn("Nothing was changed", said)
        self.assertEqual(self.branches(stick), "")
        os.unlink(lock)
        self.done("repo", "personal", "--address", stick)
        self.assertEqual(self.branches(stick), "main")

    def test_folders_that_get_nothing(self):
        self.done("--yes")
        used = self.folder("used")
        self.write(used + "/a.txt", "a\n")
        work = self.memory()
        for place, part in ((self.tmp + "/nowhere", "there is no folder"),
                            (used, "is not empty"), (work, "is not empty"),
                            (self.place, "lie in each other"),
                            (os.path.join(self.place, "teams"), "lie in each other"),
                            (os.path.dirname(self.place), "lie in each other")):
            with self.subTest(place=place):
                said = self.refused("repo", "personal", "--address", place)
                self.assertIn(part, said)
                self.assertIn("Nothing was sent.", said)

    def test_a_folder_that_was_begun(self):
        self.done("--yes")
        stick = self.folder("stick")
        gitenv.git(stick, "init", "-q", "--bare")
        os.unlink(os.path.join(stick, "HEAD"))
        self.done("repo", "personal", "--address", stick)
        self.assertEqual(self.branches(stick), "main")


class PushedElsewhereTest(CopyTestCase):
    """`pushInsteadOf` in the person's settings: git reads one address and sends to another."""

    def setUp(self):
        super().setUp()
        self.done("--yes")
        self.named, self.other = self.folder("stick").replace(os.sep, "/"), self.folder(
            "other").replace(os.sep, "/")
        self.root = self.data()["repositories"]["personal"]["folder"]

    def sends_to(self, place):
        self.git(self.root, "config", "url.%s.pushInsteadOf" % place, self.named)
        # A shorter beginning does not count for git, and so not here.
        self.git(self.root, "config", "url./nowhere/.pushInsteadOf", self.named[:-2])

    def test_a_place_with_other_work_gets_nothing(self):
        gitenv.git(self.tmp, "init", "-q", "--bare", "-b", "main", self.other)
        work = os.path.join(self.tmp, "work-of-somebody")
        gitenv.git(self.tmp, "init", "-q", "-b", "main", work)
        self.git(work, "commit", "-q", "--allow-empty", "-m", "theirs")
        self.git(work, "push", "-q", self.other, "main")
        self.sends_to(self.other)
        before = self.there(self.other, "for-each-ref")
        code, said = self.setup("repo", "personal", "--address", self.named)
        self.assertEqual(code, 125, said)
        self.assertIn("git sends what is meant for %s to %s" % (self.named, self.other), said)
        self.assertEqual(self.there(self.other, "for-each-ref"), before)
        self.assertNotIn("address", self.data()["repositories"]["personal"])

    def test_the_named_place_did_not_get_it(self):
        gitenv.git(self.tmp, "init", "-q", "--bare", "-b", "main", self.other)
        self.sends_to(self.other)
        code, said = self.setup("repo", "personal", "--address", self.named)
        self.assertEqual(code, 125, said)
        self.assertIn("memfor notes no second copy", said)
        self.assertEqual(self.branches(self.named), "")
        self.assertNotIn("address", self.data()["repositories"]["personal"])

    def test_two_ways_to_one_place(self):
        way = os.path.join(self.tmp, "way")
        link_folder(self.named, way)
        self.sends_to(way.replace(os.sep, "/"))
        self.done("repo", "personal", "--address", self.named)
        self.assertEqual(self.branches(self.named), "main")
        self.assertEqual(self.data()["repositories"]["personal"]["address"], self.named)

    def test_nobody_else_reads_the_other_one_either(self):
        with mock.patch.object(setupcopy, "_nobody_else_reads") as asked:
            gitenv.git(self.tmp, "init", "-q", "--bare", "-b", "main", self.other)
            self.sends_to(self.other)
            self.setup("repo", "personal", "--address", self.named)
        self.assertEqual([call.args[-1] for call in asked.call_args_list],
                         [self.named, self.other])


class LostServerTest(CopyTestCase):
    """The server is gone, and a person has made a new one."""

    def setUp(self):
        super().setUp()
        self.root = self.memory()
        self.done("repo", "work", self.root)
        self.old, self.new = self.hub, self.server("new.git")
        os.rename(self.old, self.old + "-gone")

    def fill(self):
        return self.done("repo", "work", "--address", self.new)

    def test_the_next_save_arrives(self):
        self.fill()
        kept = self.kept(self.root)
        self.assertEqual((kept["place"], kept["branch"]), (self.new, "refs/heads/main"))
        self.write(self.root + "/teams/ops/learnings/two.md", "2\n")
        saver.save(self.root, "ops")
        self.done("repo", "work")
        self.assertIn("teams/ops/learnings/two.md", self.files(self.new))

    def test_only_the_noted_branch_goes(self):
        self.git(self.root, "switch", "-q", "-c", "side")
        self.write(self.root + "/teams/ops/side.md", "s\n")
        self.by_hand(self.root)
        self.fill()
        self.assertEqual(self.branches(self.new), "main")
        self.assertNotIn("teams/ops/side.md", self.files(self.new))
        self.assertEqual(self.git(self.root, "symbolic-ref", "--short", "HEAD"), "side")
        self.assertEqual(self.kept(self.root)["branch"], "refs/heads/main")

    def test_the_old_address_is_not_lost(self):
        self.fill()
        self.assertEqual(self.git(self.root, "remote", "get-url", "origin"), self.old)
        self.assertEqual(self.git(self.root, "config", "branch.main.remote"), "memory")
        self.assertIsNone(branchword.another(gitenv.Clone(self.root), self.kept(self.root)))

    def test_the_same_address_made_anew(self):
        gitenv.git(self.tmp, "init", "-q", "--bare", "-b", "main", self.old)
        self.done("repo", "work", "--address", self.old)
        self.assertIn("teams/ops/.team-id", self.files(self.old))
        self.assertEqual(self.git(self.root, "remote"), "origin")

    def test_an_address_with_other_commits(self):
        other = self.memory("other", teams=("own",))
        there = self.branches(self.hub), self.git(other, "rev-parse", "HEAD")
        said = self.refused("repo", "work", "--address", self.hub)
        self.assertIn("is not empty and holds no copy", said)
        self.assertEqual((self.branches(self.hub),
                          self.there(self.hub, "rev-parse", "main")), there)

    def test_an_address_with_another_branch_beside_it(self):
        self.git(self.root, "push", "-q", self.new, "main", "main:more")
        self.assertIn("is not empty", self.refused("repo", "work", "--address", self.new))

    def test_an_address_that_holds_an_older_state_of_mine(self):
        self.git(self.root, "push", "-q", self.new, "main~1:refs/heads/main")
        self.fill()
        self.assertIn("teams/ops/.team-id", self.files(self.new))

    def test_somebody_is_faster(self):
        real = gitenv.git
        def git(folder, *words, **how):
            if "push" in words:
                real(self.root, "push", "-q", self.new, "main~1:refs/heads/main")
            return real(folder, *words, **how)
        with mock.patch.object(gitenv, "git", git):
            code, said = self.setup("repo", "work", "--address", self.new)
        self.assertEqual(code, 125, said)
        self.assertIn("does not take the memory", said)
        self.assertEqual(self.kept(self.root)["place"], self.old)

    def test_the_server_says_why(self):
        path = self.write(self.new + "/hooks/pre-receive", "#!/bin/sh\necho too big >&2\nexit 1\n")
        os.chmod(path, 0o755)
        code, said = self.setup("repo", "work", "--address", self.new)
        self.assertEqual(code, 125)
        self.assertIn("does not take the memory: too big.", said)

    def test_no_word_on_the_branch(self):
        os.unlink(self.root + "/.git/memfor/branch")
        self.git(self.root, "branch", "more")
        self.git(self.root, "config", "--unset", "branch.main.remote")
        code, said = self.setup("repo", "work", "--address", self.new)
        self.assertEqual(code, 125)
        self.assertIn("kb-git branch NAME", said.replace(".cmd", ""))
        self.assertIn("first it has to be clear", said)
        self.assertEqual(self.branches(self.new), "")

    def test_a_login_that_memfor_does_not_have(self):
        with mock.patch.object(gitlogin, "can_reach", return_value=gitlogin.Reach(
                False, "no", True, ["MY_TOKEN"])):
            self.assertIn("MY_TOKEN", self.refused(
                "repo", "work", "--address", "file://%s-nowhere" % self.new))

    def test_a_key_in_an_old_commit(self):
        """It is out of the note again, and would still be sent with the old commit."""
        note, text = self.root + "/teams/ops/note.md", "an answer\n"
        self.write(note, text + "ghp_" + "a1B2" * 9 + "\n")
        self.by_hand(self.root)
        self.write(note, text)
        self.by_hand(self.root)
        code, said = self.setup("repo", "work", "--address", self.new)
        self.assertEqual(code, 125)
        self.assertIn("holds what looks like a key: teams/ops/note.md, line 2 ", said)
        self.assertIn("setup repo work --address %s --as-one" % self.new, said)
        self.assertEqual((self.branches(self.new), self.git(self.root, "remote")),
                         ("", "origin"))
        self.done("repo", "work", "--address", self.new, "--as-one")
        self.assertEqual(self.there(self.new, "show", "main:teams/ops/note.md"), text.strip())
        self.assertNotIn("ghp_", self.there(self.new, "log", "-p", "--all"))
        self.assertEqual(self.git(self.root, "status", "--porcelain"), "")

    def test_a_key_in_a_name_and_in_a_message(self):
        key = "ghp_" + "a1B2" * 9
        self.write(self.root + "/teams/ops/learnings/%s.md" % key, "x\n")
        self.by_hand(self.root)
        said = self.setup("repo", "work", "--address", self.new)[1]
        self.assertIn("looks like a key: the name of teams/ops/learnings/", said)
        self.assertNotIn(key, said)
        self.git(self.root, "reset", "-q", "--hard", "HEAD~1")
        self.git(self.root, "commit", "-q", "--allow-empty", "-m", "try " + key)
        said = self.setup("repo", "work", "--address", self.new)[1]
        self.assertRegex(said, "a key: the message of commit [0-9a-f]+, line 1 ")
        self.assertEqual(self.branches(self.new), "")
        self.done("repo", "work", "--address", self.new, "--as-one")
        self.assertNotIn(key, self.there(self.new, "log", "--all", "--format=%B"))

    def test_a_key_that_still_stands_there(self):
        self.write(self.root + "/teams/ops/note.md", "ghp_" + "a1B2" * 9 + "\n")
        self.by_hand(self.root)
        for more in ((), ("--as-one",), ("--as-one", "--public")):
            with self.subTest(more=more):
                said = self.setup("repo", "work", "--address", self.new, *more)[1]
                self.assertIn("looks like a key: teams/ops/note.md, line 1 ", said)
                self.assertEqual(said.rstrip().endswith("--public"), "--public" in more)
        self.assertEqual(self.branches(self.new), "")

    def test_other_work_and_no_git(self):
        self.write(self.root + "/src/app.py", "x\n")
        self.by_hand(self.root)
        self.assertIn("sends nothing from there", self.refused(
            "repo", "work", "--address", self.new))
        plain = self.folder("home", "plain")
        self.registry(plain, [("own", "ana")])
        self.team(plain, "own")
        code, said = self.setup("repo", "home", plain, "--address", self.new)
        self.assertEqual(code, 125)
        self.assertIn("there is no git repository in", said)


class OwnServerTest(CopyTestCase):

    def test_a_colleague_has_saved_there_since(self):
        """It is no strange memory, only a newer one: her note is fetched first."""
        root, his, note = self.memory(), self.tmp + "/his", "/teams/ops/learnings/his.md"
        self.done("repo", "work", root)
        self.git(self.tmp, "clone", "-q", self.hub, his)
        self.write(his + note, "his\n")
        self.by_hand(his)
        self.git(his, "push", "-q")
        for _ in range(2):
            self.done("repo", "work", "--address", self.hub)
            self.assertTrue(os.path.isfile(root + note))
            self.assertEqual(self.kept(root)["place"], self.hub)


class PublicTest(CopyTestCase):

    def setUp(self):
        super().setUp()
        self.done("--yes")
        self.hub = self.server("pages/notes.git")
        gitenv.git(self.hub, "update-server-info")

    @contextlib.contextmanager
    def web(self, locked=False):
        handler = functools.partial(_Quiet, directory=os.path.join(self.tmp, "pages"))
        with http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler) as server:
            server.locked = locked
            threading.Thread(target=server.serve_forever, daemon=True).start()
            try:
                yield "http://127.0.0.1:%d/notes.git" % server.server_port
            finally:
                server.shutdown()

    #: The words of git that ask a server.
    ASKS = {"ls-remote", "fetch", "push", "pull", "clone"}

    def test_nobody_waits_for_a_server_without_an_end(self):
        """A password, a key without an agent, the keychain of a Mac, a server that says
        nothing: whatever git waits for, it cannot ask here, and it is ended."""
        root = self.memory()
        do, seen = gitenv.git, []

        def git(folder, *words, **how):
            if self.ASKS.intersection(words) and "--get-url" not in words:
                seen.append((next(w for w in words if w in self.ASKS), how.get("limit")))
            return do(folder, *words, **how)

        with self.web(locked=True) as address, mock.patch.object(gitenv, "git", git):
            self.done("--yes")
            self.done("repo", "personal", "--address", self.server("new.git"))
            self.done("repo", "work", root)
            self.setup("repo", "personal", "--address", address)
        self.assertLessEqual({"ls-remote", "push", "fetch"}, {word for word, _ in seen})
        self.assertEqual([row for row in seen if not row[1]], [])
        self.assertEqual((gitenv.FIXED["GIT_TERMINAL_PROMPT"],
                          "credential.interactive=false" in gitenv.ALWAYS), ("0", True))

    def test_a_server_that_answers_everybody_gets_nothing(self):
        with self.web() as address:
            before = self.git(self.place, "remote")
            said = self.refused("repo", "personal", "--address", address)
            self.assertIn("everybody can read " + address + " without a login", said)
            self.assertIn("--address %s --public" % address, said)
            self.assertEqual(self.git(self.place, "remote"), before)
            # With the word it is tried: this little server cannot take anything.
            code, said = self.setup("repo", "personal", "--address", address, "--public")
            self.assertIn("does not take the memory", said)

    def test_asked_without_what_the_person_has_stored(self):
        """The person's own login opens it; asked is as somebody who has none."""
        with self.web(locked=True) as address:
            self.person('[http]\n\textraHeader = "X-Key: 1"\n[credential]\n\thelper = '
                        '"!f() { echo username=ana; echo password=x; }; f"\n')
            wants, reason = setupcopy._without_login(address)
            self.assertTrue(wants, reason)
            clone = gitenv.Clone(self.place)
            # Each version of git says it in its own words, and none of them counts.
            for words in ("fatal: unable to get password from user",
                          "fatal: could not read Username", "fatal: something new"):
                with self.subTest(words=words), mock.patch.object(
                        gitenv, "why", return_value=words):
                    self.assertIsNone(
                        setupcopy._nobody_else_reads(clone, "personal", WISH, address))
        wants, reason = setupcopy._without_login(address, 5)
        self.assertEqual((wants, bool(reason)), (False, True), "nobody is there any more")

    def test_what_cannot_be_seen_is_said(self):
        clone = gitenv.Clone(self.place)
        with mock.patch.object(setupcopy, "_without_login", return_value=(False, "no route.")):
            with self.assertRaises(setupcopy.Stop) as stop:
                setupcopy._nobody_else_reads(clone, "personal", WISH, "https://x.invalid/a.git")
        self.assertIn("cannot see whether everybody can read https://x.invalid/a.git: no "
                      "route.", str(stop.exception))

    def test_a_place_behind_ssh_is_looked_at_on_its_page(self):
        clone, asked = gitenv.Clone(self.place), []

        def answers(address, limit=0):
            asked.append(address)
            return False, None if "open" in address else "could not connect"

        with mock.patch.object(setupcopy, "_without_login", answers):
            setupcopy._nobody_else_reads(clone, "personal", WISH, "git@host.invalid:ana/notes.git")
            setupcopy._nobody_else_reads(
                clone, "personal", WISH, "ssh://git@host.invalid:22/ana/notes.git")
            self.assertEqual(set(asked), {"https://host.invalid/ana/notes.git"})
            with self.assertRaises(setupcopy.Stop) as stop:
                setupcopy._nobody_else_reads(clone, "personal", WISH, "git@host.invalid:ana/open")
        self.assertEqual(stop.exception.situation, "copy is public")


class AddressTest(unittest.TestCase):

    def test_what_is_a_folder(self):
        for word, is_folder in (("/Volumes/stick", True), ("~/copy", True), ("copy", True),
                                ("./a:b", True), ("git@host:a/b.git", False),
                                ("host:a", False), ("https://host/a", False),
                                ("file:///a", False), ("C:/copy", os.name == "nt")):
            self.assertEqual(setupcopy._is_folder(word), is_folder, word)


if __name__ == "__main__":
    unittest.main()
