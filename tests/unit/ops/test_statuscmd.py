"""Owning test for agentware_lib.ops.statuscmd: what `memfor status` says is true."""

from tests.unit.ops._start_support import StartTestCase

import contextlib
import io
import json
import os
import sys
import unittest
from unittest import mock

import agentware_lib.core.paths as paths
import agentware_lib.core.startrecord as startrecord
import agentware_lib.core.typedline as typedline
import agentware_lib.ops.gitenv as gitenv
import agentware_lib.ops.harnessopts as harnessopts
import agentware_lib.ops.runstart as runstart
import agentware_lib.ops.savebranch as savebranch
import agentware_lib.ops.shelf as shelf
import agentware_lib.ops.shelllock as shelllock
import agentware_lib.ops.startcmd as startcmd
import agentware_lib.ops.statuscmd as statuscmd


class StatusTestCase(StartTestCase):
    """~/work holds the team ops and is in git, with a server beside it."""

    def setUp(self):
        super().setUp()
        program = self.write(self.tmp + "/bin/claude", "")
        self.settings["harnesses"] = {"claude": {"program": program}}
        self.settings["default"] = {"team_id": "id-ops", "harness": "claude"}
        self.save_settings()
        self.write(self.work + "/shared/rules.md", "rules\n")
        self.hub = os.path.join(self.tmp, "hub.git")
        gitenv.git(self.tmp, "init", "-q", "--bare", "-b", "main", self.hub)
        self.git("init", "-q", "-b", "main")
        for key, value in (("user.name", "ana"), ("user.email", "ana@example.org"),
                           ("core.autocrlf", "false")):
            self.git("config", key, value)
        self.git("remote", "add", "origin", self.hub.replace(os.sep, "/"))
        self.commit("the beginning")
        self.git("push", "-q", "-u", "origin", "main")
        self.before = os.getcwd()
        os.chdir(self.shop)
        self.addCleanup(os.chdir, self.before)

    def git(self, *words):
        return gitenv.line(self.work, *words)

    def commit(self, title):
        self.git("add", "-A")
        self.git("commit", "-q", "-m", title)

    def enter(self, **change):
        """This process is the harness of a chat that was opened with its options."""
        role = change.pop("role", "work")
        words = change.pop("words", ())
        record = self.record(**dict({"ENGINE": paths.REPO_ROOT}, **change))
        harnessopts.options(record, self.shop, role, words)
        os.environ.update(startrecord.handover(record))
        return record

    def run_line(self, *words, code=0):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            self.assertEqual(statuscmd.called(list(words)), code, out.getvalue() + err.getvalue())
        self.assertEqual(bool(err.getvalue()), bool(code))
        return out.getvalue() or err.getvalue()

    def status(self, *words):
        """(the text, the answer for a program); both change nothing."""
        before = self.files()
        text = self.run_line(*words)
        found = json.loads(self.run_line("--json", *words))
        self.assertEqual("".join(line + "\n" for line in found["said"]), text)
        self.assertEqual({k: v for k, v in self.files().items() if ".git" not in k},
                         {k: v for k, v in before.items() if ".git" not in k})
        return text, found


class WhoTest(StatusTestCase):
    def test_a_person_alone(self):
        for inside in (False, True):
            if inside:
                self.enter()
            text, found = self.status()
            self.assertIn("memfor: shop, Claude Code.\n", text)
            self.assertIn("notes go to %s, written by ana.\n" % self.ops, text)
            self.assertEqual(found["chat"], inside)
            self.assertEqual("belongs to no chat" in text, not inside)
            for name in ("team", "repository", "closed"):
                self.assertIsNone(found[name])
            plain = text.replace(self.ops, "")
            for word in ("team", "flat", "repository", "handle", "guard", "wall"):
                self.assertNotIn(word, plain.lower())

    def test_several_teams(self):
        self.more_memories()
        text, found = self.status()
        self.assertIn("memfor: shop, Claude Code, team ops (your default).", text)
        self.assertIn('repository "work"', text)
        self.enter()
        text, found = self.status()
        self.assertIn("team ops (you typed it).", text)
        self.assertEqual((found["team"], found["repository"], found["memory"], found["me"]),
                         ("ops", "work", self.ops, "ana"))
        for other in ("ui", "web", "old-notes", "home"):   # nothing about the others
            self.assertNotRegex(text.replace(self.tmp, ""), r"\b%s\b" % other)

    def test_another_team_can_be_asked_only_outside(self):
        self.more_memories()
        for words in (("--team", "ui"), ("--team=work/ui",), ("--team", "ui", "--repo", "work")):
            self.assertEqual(self.status(*words)[1]["memory"], self.ui)
        self.enter()
        said = self.run_line("--team", "ui", code=125)
        self.assertIn("locked to", said)
        self.assertIn("Nothing was read.", said)

    def test_a_memory_that_is_gone(self):
        self.enter()
        os.rename(self.work, self.work + "-2")
        self.assertIn("Nothing was read.", self.run_line(code=125))

    def test_nothing_set_up(self):
        os.unlink(os.path.join(startrecord.home(), "settings.json"))
        self.assertIn("nothing is set up", self.run_line(code=125))

    def test_a_line_to_type_names_the_program_as_it_was_called(self):
        """It is no command yet, so its bare name is known to no terminal."""
        called = os.path.join(self.engine, "scripts", "memfor").replace(os.sep, "/")
        self.team("work", "ui", "id-ui")
        self.settings["default"] = {"harness": "claude"}
        self.save_settings()
        with mock.patch.object(sys, "argv", [called, "status"]):
            self.assertIn("%s --team ops status" % typedline.quote(called),
                          self.run_line(code=125).replace(".cmd", ""))
            os.unlink(os.path.join(startrecord.home(), "settings.json"))
            self.assertIn("%s setup" % typedline.quote(called),
                          self.run_line(code=125).replace(".cmd", ""))

    def test_a_memory_of_before(self):
        os.unlink(os.path.join(startrecord.home(), "settings.json"))
        flat = self.folder("old")
        self.write(flat + "/.initialized", "\n")
        with mock.patch.dict(os.environ, AGENTWARE_KNOWLEDGE_DIR=flat):
            text, found = self.status()
        self.assertEqual((found["memory"], found["team"]), (flat, None))
        self.assertIn("none can be opened here", text)

    def test_a_program_that_is_missing(self):
        """The first chat would be refused, so this says it before."""
        real = gitenv.find_program
        with mock.patch.object(gitenv, "find_program", lambda name, *more: (
                None if name == "jq" else real(name, *more))):
            text, found = self.status()
            self.assertIn("none can be opened here", text)
            self.assertIn("memfor needs the program jq", text)
            self.assertNotIn("Nothing was", text)
            self.assertNotIn("opens the one above", text)
            self.assertEqual(found["memory"], self.ops)
            self.enter()        # this one is open already
            self.assertNotIn("needs the program", self.status()[0])

    def test_wrong_words(self):
        self.assertIn("no option --jso", self.run_line("--jso", code=125))
        self.assertIn("no option shop", self.run_line("shop", code=125))
        self.assertIn("--team needs a name", self.run_line("--team", code=125))
        self.assertIn("usage: memfor", self.run_line("--help"))


class GitTest(StatusTestCase):
    def test_all_is_sent(self):
        text, found = self.status()
        self.assertIn("kept on branch main. It goes to origin", text)
        self.assertEqual([found[n] for n in ("waits", "not_sent", "left_out", "branch",
                                             "second_copy")], [[], [], [], "main", True])

    def test_not_sent(self):
        self.write(self.ops + "/learnings/a.md", "a\n")
        self.write(self.work + "/teams/ui/b.md", "of another team\n")
        self.commit("notes")
        text, found = self.status()
        self.assertEqual(found["not_sent"], ["teams/ops/learnings/a.md"])
        self.assertIn("1 file is in git here and not on the server yet: teams/ops/learnings/a.md. "
                      "The next save sends it.", text)
        self.git("push", "-q")
        self.assertEqual(self.status()[1]["not_sent"], [])

    def test_never_sent(self):
        self.git("update-ref", "-d", "refs/remotes/origin/main")
        self.assertIn("teams/ops/note.md", self.status()[1]["not_sent"])

    def test_another_branch_and_open_work(self):
        self.git("switch", "-q", "-c", "try")
        self.write(self.ops + "/learnings/a.md", "a\n")
        text, found = self.status()
        self.assertEqual(found["waits"], ["other branch", "other branch, wrong one"])
        self.assertIn("this memory is kept on branch main", text)
        self.assertIn("kb-git branch try", text)

    def test_left_out(self):
        self.write(self.ops + "/film.zip", "x")
        self.write(self.ops + "/learnings/big.md", "x" * 300000)
        text, found = self.status()
        self.assertEqual([path for path, _ in found["left_out"]],
                         ["teams/ops/film.zip", "teams/ops/learnings/big.md"])
        self.assertIn("left out: teams/ops/learnings/big.md: larger than 256 KiB", text)
        self.assertIn("left out: teams/ops/film.zip: type .zip", text)

    def test_what_looks_like_a_key(self):
        """It names the file and never shows the key."""
        key = "AKIA" + "ABCDEFGHIJKLMNOP"
        self.write(self.ops + "/learnings/new.md", "use %s for it\n" % key)
        text, _ = self.status()
        self.assertIn("teams/ops/learnings/new.md", text)
        self.assertIn("looks like a key", text)
        self.assertNotIn(key, text)

    def test_what_waits_for_a_word(self):
        """A file at a place of its own, and one that a person has taken out of git."""
        self.write(self.ops + "/plan.md", "a plan\n")
        self.git("rm", "-q", "--cached", "teams/ops/note.md")
        self.git("commit", "-q", "-m", "not for everybody")
        text, found = self.status()
        self.assertEqual([path for path, _ in found["left_out"]],
                         ["teams/ops/note.md", "teams/ops/plan.md"])
        self.assertIn("left out: teams/ops/plan.md: ", text)
        self.git("add", "teams/ops/plan.md")
        self.assertEqual([path for path, _ in self.status()[1]["left_out"]],
                         ["teams/ops/note.md"])

    def test_git_would_push_it_to_another_place(self):
        """The same words as after a save, and nothing that says the next one sends it."""
        savebranch.noted(gitenv.Clone(self.work))
        self.write(self.ops + "/learnings/a.md", "a\n")
        self.commit("notes")
        self.git("remote", "add", "fork", self.tmp + "/fork.git")
        self.git("config", "remote.pushDefault", "fork")
        text, found = self.status()
        self.assertIn("git in this folder is told to push this branch to several", text)
        self.assertEqual(found["not_sent"], ["teams/ops/learnings/a.md"])
        self.assertNotIn("The next save sends it", text)
        self.git("config", "--unset", "remote.pushDefault")
        self.git("config", "remote.origin.pushurl", self.tmp + "/fork.git")
        clone = gitenv.Clone(self.work)
        kept = savebranch.noted(clone)
        savebranch.keep(clone, kept, elsewhere=[savebranch.pushes(clone, "origin")])
        self.assertIn("pushes to another place than it fetches from", self.status()[0])

    def test_a_memory_at_the_top_of_older_work(self):
        os.unlink(os.path.join(startrecord.home(), "settings.json"))
        flat = self.folder("old")
        self.write(flat + "/app.py", "x\n")
        gitenv.git(flat, "init", "-q", "-b", "main")
        for words in (("add", "-A"), ("commit", "-q", "-m", "work")):
            gitenv.git(flat, "-c", "user.name=ana", "-c", "user.email=a@example.org", *words)
        self.write(flat + "/.initialized", "\n")
        self.write(flat + "/app.py", "open work\n")
        self.write(flat + "/todo.md", "not for the memory\n")
        with mock.patch.dict(os.environ, AGENTWARE_KNOWLEDGE_DIR=flat):
            text, found = self.status()
        self.assertIn("this folder held app.py before the memory was made in it", text)
        self.assertEqual((found["branch"], found["left_out"]), (None, []))

    def test_git_leads_elsewhere(self):
        clone = gitenv.Clone(self.work)
        savebranch.noted(clone)
        self.git("remote", "set-url", "origin", self.tmp + "/fork.git")
        text, _ = self.status()
        self.assertIn("Nothing goes out until a person says which one is meant", text)
        self.assertNotIn("It goes to origin", text)

    def test_the_shelf(self):
        shelf.lay(gitenv.Clone(self.work), "teams/ops/note.md", b"an older text\n")
        text, found = self.status()
        self.assertEqual(found["waits"], ["aside"])
        self.assertIn("1 text lies aside, the newest from teams/ops/note.md", text)

    def test_which_branch(self):
        self.git("branch", "other")
        self.git("switch", "-q", "--detach")
        self.git("branch", "-D", "main")
        self.git("switch", "-q", "-c", "third")
        text, found = self.status()
        self.assertIsNone(found["branch"])
        self.assertIn("does not know on which branch", text)
        self.write(self.ops + "/learnings/a.md", "a\n")     # now it is why a note waits, too
        text, found = self.status()
        self.assertEqual(text.count("does not know on which branch"), 1, text)
        self.assertIn("teams/ops/learnings/a.md", text)

    def test_no_server(self):
        self.git("remote", "remove", "origin")
        text, found = self.status()
        self.assertIs(found["second_copy"], False)
        self.assertIn("your memory exists only on this computer. A second copy:", text)
        self.assertIn(" setup repo work --address ADDRESS-OR-FOLDER\n", text)
        os.rename(self.work + "/.git", self.tmp + "/gone")
        self.assertIs(self.status()[1]["second_copy"], False)

    def test_beside_other_work(self):
        self.write(self.work + "/code/main.c", "int x;\n")
        self.commit("code")
        self.assertIn("also holds code,", self.status()[0])

    def test_the_news_wait(self):
        """A colleague has changed four files, and here one of them has text of its own.
        How far the server is, memfor has seen when it last sent or received."""
        names = {"teams/ops/note.md": "The next save tries again",
                 "teams/ui/x.md": "The next save in team ui takes it along",
                 "README.md": "No save takes this file along",
                 "teams/ops/learnings/big.md": "It cannot go into git: larger than 256 KiB"}
        for name in names:
            self.write(os.path.join(self.work, name), "1\n")
        self.commit("all")
        self.git("push", "-q")
        was = self.git("rev-parse", "HEAD")
        for name in list(names) + ["teams/ops/other.md"]:
            self.write(os.path.join(self.work, name), "2\n")
        self.commit("the colleague")
        self.git("push", "-q")
        self.git("update-ref", savebranch.SERVER, "HEAD")
        self.git("reset", "-q", "--hard", was)
        self.assertNotIn("news of the others", self.status()[0])
        for name, said in names.items():
            path = os.path.join(self.work, name)
            self.write(path, "3\n" * (200000 if "big" in name else 1))
            text, _ = self.status()
            self.assertEqual(text.count("news of the others wait"), 1, text)
            self.assertRegex(text, r"wait: %s has unsaved text here[^\n]*%s" % (name, said))
            self.git("checkout", "-q", "--", name)

    def test_the_start_line_says_it_too(self):
        self.git("switch", "-q", "-c", "try")
        self.write(self.ops + "/learnings/a.md", "a\n")
        choice = mock.Mock(team="ops", why="typed", by=None)
        said = io.StringIO()
        with contextlib.redirect_stderr(said):
            startcmd.say_start(choice, self.record(), ["memfor: more"])
        self.assertRegex(said.getvalue(), r"\Amemfor: shop, Claude Code\.\nmemfor: more\n"
                                          r"memfor: written: teams/ops/learnings/a.md\. Not in git yet")


class LockTest(StatusTestCase):
    """The word for the lock is the true one, for each harness and system."""

    def setUp(self):
        super().setUp()
        for module, name in ((shelllock, "WINDOWS"), (harnessopts.codexopts, "WINDOWS")):
            change = mock.patch.object(module, name, False)
            change.start()
            self.addCleanup(change.stop)
        change = mock.patch.object(shelllock, "_broken", lambda: None)
        change.start()
        self.addCleanup(change.stop)

    def closed(self, word, *said):
        text, found = self.status()
        self.assertEqual(found["closed"], word, text)
        for one in said:
            self.assertIn(one, text)
        if word != "wall":
            self.assertNotIn("closed to this chat by a wall", text)

    def sandbox(self, **more):
        self.write(shelllock.own_file(), json.dumps({"sandbox": more}))

    def test_claude_code(self):
        self.more_memories()
        self.enter()
        self.closed("guard", "this chat by a guard only", '"allowUnsandboxedCommands": false',
                    shelllock.own_file())
        # Switched on now: this chat was opened without it, a new one has it.
        self.sandbox(enabled=True, allowUnsandboxedCommands=False)
        self.closed("guard", "opened before that")
        self.enter()
        self.closed("wall", "closed to this chat by a wall.")
        # A way out that somebody has opened since then.
        self.sandbox(enabled=True, allowUnsandboxedCommands=False, excludedCommands=["docker *"])
        self.closed("guard", "docker * runs outside of it")

    def test_outside_of_a_chat(self):
        self.more_memories()
        self.closed("guard", "a chat opened here by a guard only")
        self.sandbox(enabled=True, allowUnsandboxedCommands=False)
        self.closed("wall", "closed to a chat opened here by a wall.")

    def test_codex(self):
        toml = os.path.join(self.home, ".codex", "config.toml")
        self.settings["harnesses"]["codex"] = self.settings["harnesses"]["claude"]
        self.more_memories()
        self.write(toml, "")
        self.enter(HARNESS="codex")
        self.closed("wall")
        self.enter(HARNESS="codex", words=["--sandbox", "workspace-write"])
        self.closed("guard", "a sandbox of your own for Codex", "not protected either")
        self.write(toml, 'sandbox_mode = "workspace-write"\n')    # our profile says the same
        self.enter(HARNESS="codex")
        self.closed("wall")
        self.write(toml, 'sandbox_mode = "danger-full-access"\n')
        self.enter(HARNESS="codex")
        self.closed("guard", "a sandbox of your own for Codex")
        self.enter(HARNESS="codex", ROLE="plan", role="plan")
        self.closed("wall")
        self.write(toml, "")
        with mock.patch.object(harnessopts.codexopts, "WINDOWS", True):
            for role in ("work", "plan"):
                self.enter(HARNESS="codex", ROLE=role, role=role)
                self.closed("guard", "Codex has no sandbox here", "not protected either")

    def test_another_model_answers_for_the_person(self):
        """In Codex the person can hand over the question whether a command may leave the
        sandbox. Then nobody has to ask for the other memories to be read."""
        toml = os.path.join(self.home, ".codex", "config.toml")
        self.settings["harnesses"]["codex"] = self.settings["harnesses"]["claude"]
        self.more_memories()
        for own, words, word in (
                ('approvals_reviewer = "auto_review"\n', (), "guard"),
                ('approvals_reviewer = "user"\n', (), "wall"),
                ("", ["--approvals-reviewer", "auto_review"], "guard"),
                ("", ["-c", 'approvals_reviewer="auto_review"'], "guard"),
                ('approvals_reviewer = "auto_review"\n', ["-capprovals_reviewer='user'"],
                 "wall")):
            with self.subTest(own=own, words=words):
                self.write(toml, own)
                self.enter(HARNESS="codex", words=words)
                self.closed(word, *["approvals_reviewer"] if word == "guard" else [])
        self.write(toml, 'approvals_reviewer = "auto_review"\n')
        self.enter(HARNESS="codex", ROLE="plan", role="plan")
        self.closed("guard", "approvals_reviewer")

    def test_windows(self):
        self.more_memories()
        self.sandbox(enabled=True, allowUnsandboxedCommands=False)
        with mock.patch.object(shelllock, "WINDOWS", True):
            self.enter()
            self.closed("guard", "not by Windows: not in this version.")

    def test_a_run(self):
        """It works without questions, and may change the hooks and commands of memfor. So
        nothing is a wall there, and the person has not chosen that for Codex."""
        run = dict(KIND="run", PLAN="pot")
        self.enter(**run)
        self.more_memories()
        self.closed(None, "The next step is locked to ops.")
        self.settings["harnesses"]["codex"] = self.settings["harnesses"]["claude"]
        self.save_settings()
        self.write(os.path.join(self.home, ".codex", "config.toml"), "")
        self.sandbox(enabled=True, allowUnsandboxedCommands=False)
        for harness, words in runstart._ALONE.items():
            with self.subTest(harness):
                self.enter(HARNESS=harness, words=words + ["--", "x"], **run)
                self.closed("guard", "closed to this run by a guard only: a run works "
                            "without questions, and the folder of memfor itself is open")

    def test_a_memory_that_came_later(self):
        self.enter()
        self.more_memories()
        self.closed(None, "This chat is not locked to ops yet.")

    def test_a_chat_that_nobody_noted(self):
        """A doubt is never a wall: Codex would have one here."""
        self.more_memories()
        self.write(os.path.join(self.home, ".codex", "config.toml"), "")
        record = self.enter(HARNESS="codex")
        os.unlink(record.beside(".lock.json"))
        self.closed("guard")


if __name__ == "__main__":
    unittest.main()
