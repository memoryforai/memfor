"""The real Claude Code in a terminal, with the gate of a start: `/clear` and `/resume` are
words of its screen, `-p` does not know them. And the real Codex: only from its screen does
it use a server that runs in the background for all its chats.

Only on macOS and Linux: Python can open no terminal of its own on Windows. The answers of
the gate to the same two events are asked for on every system in `test_gate.py`.
"""

from tests.e2e.fake_model import FakeModel
from tests.integration._harness_support import CLOSED
from tests.integration.test_harness_present import LIMIT
from tests.integration.test_start_codex import CodexChatTestCase
from tests.integration.test_start_gate import CHAT, GateTestCase

import json
import os
import re
import select
import signal
import struct
import subprocess
import time
import unittest

from _ci_gate import leave_to_start_yml as load_tests  # noqa: F401

import agentware_lib.core.startrecord as startrecord
import agentware_lib.ops.harnessopts as harnessopts

_SIGNS = re.compile(rb"\x1b\[[0-9;?<>=]*[A-Za-z]|\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)|\x1b.|\s", re.S)


class Terminal:
    """A program that has a screen. What it writes is compared without blanks: it moves the
    cursor instead of writing them."""

    def __init__(self, argv, cwd, env):
        import fcntl
        import pty
        import termios
        self.fd, inner = pty.openpty()
        fcntl.ioctl(inner, termios.TIOCSWINSZ, struct.pack("HHHH", 50, 160, 0, 0))
        self.process = subprocess.Popen(argv, cwd=cwd, env=dict(env, TERM="xterm-256color"),
                                        stdin=inner, stdout=inner, stderr=inner,
                                        start_new_session=True)
        os.close(inner)
        self.raw = b""

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        try:
            os.killpg(self.process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        self.process.wait()
        os.close(self.fd)

    def _more(self, seconds):
        """Did something come within this time?"""
        if not select.select([self.fd], [], [], seconds)[0]:
            return False
        try:
            self.raw += os.read(self.fd, 65536)
        except OSError:     # Linux says so when the program has ended
            raise AssertionError("the program has ended: " + self.text()) from None
        return True

    def text(self, start=0):
        return _SIGNS.sub(b"", self.raw[start:]).decode("utf-8", "replace")

    def until(self, words, start=0):
        words, end = re.sub(r"\s", "", words), time.monotonic() + LIMIT
        while words not in self.text(start):
            assert time.monotonic() < end, "%r did not come: %s" % (words, self.text(start))
            self._more(0.2)

    def quiet(self):
        """It waits for the person: while it works, something on its screen moves."""
        end = time.monotonic() + LIMIT
        while self._more(1.5):
            assert time.monotonic() < end, "it never came to rest: " + self.text()

    def type(self, line):
        """One line and the key Enter. -> where in the output its answer begins."""
        start = len(self.raw)
        os.write(self.fd, line.encode())
        self.until(line, start)     # else both arrive as one text that was pasted
        self.quiet()
        start = len(self.raw)
        os.write(self.fd, b"\r")
        return start


class TerminalTest(GateTestCase):

    def test_clear_goes_on_and_an_old_chat_does_not(self):
        with FakeModel() as model:          # a chat from before memfor
            subprocess.run(self.program + ["-p", "a marker of before", "--session-id", CHAT],
                           cwd=self.engine, env=dict(os.environ, **model.claude_env()),
                           stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, timeout=LIMIT)
            self.assertTrue(model.requests)
        # What Claude Code asks a person once, before the first chat in a folder.
        with open(self.home + "/.claude.json", encoding="utf-8") as f:
            known = json.load(f)
        known.update(hasCompletedOnboarding=True, theme="dark", customApiKeyResponses={
            "approved": [model.claude_env()["ANTHROPIC_API_KEY"]], "rejected": []})
        known.setdefault("projects", {}).setdefault(os.path.realpath(self.engine), {}).update(
            hasTrustDialogAccepted=True, hasCompletedProjectOnboarding=True)
        self.write(self.home + "/.claude.json", json.dumps(known))
        self.others()
        record = self.record(HARNESS="claude", PROJECT=self.shop)
        done = harnessopts.options(record, self.shop, "work", [])

        def chats():
            return {n: startrecord.chat(n)["START"] for n in os.listdir(startrecord.chats())}
        with FakeModel() as model:
            environ = dict(os.environ, **model.claude_env())
            environ.update((k, v) for k, v in done.environ.items() if v is not None)
            with Terminal(self.program + done.argv, self.engine, environ) as screen:
                screen.until("notes go to ops.")
                screen.quiet()
                screen.type("the first prompt")
                screen.quiet()
                self.assertIn("the first prompt", json.dumps(model.requests))
                first = chats()
                self.assertEqual(list(first.values()), [record["ID"]])

                screen.until("notes go to ops.", screen.type("/clear"))
                screen.quiet()
                self.assertEqual(len(chats()), 2, "the chat after it is a new one")
                self.assertEqual(set(chats().values()), {record["ID"]})
                screen.type("the second prompt")
                screen.quiet()
                asked = json.dumps(model.requests[-1])
                self.assertIn("the second prompt", asked)
                self.assertNotIn("the first prompt", asked)

                known = chats()
                screen.until("notes go to ops.", screen.type("/compact"))
                screen.quiet()
                self.assertEqual(chats(), known, "it is the same chat, with a shorter text")
                screen.type("the prompt behind it")
                screen.quiet()
                self.assertIn("the prompt behind it", json.dumps(model.requests[-1]))

                before = len(model.requests)
                screen.until("does not know to which team", screen.type("/resume " + CHAT))
                screen.quiet()
                screen.until("The model was not asked.", screen.type("the third prompt"))
                screen.quiet()
                self.assertEqual(len(model.requests), before, model.requests[before:])
                self.assertNotIn(CHAT, chats())


class CodexTerminalTest(CodexChatTestCase):

    def server(self, word):
        """The server of Codex for all chats of this home folder: `start` or `stop`."""
        subprocess.run(self.program + ["app-server", "daemon", word], cwd=self.engine,
                       check=True, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                       stderr=subprocess.DEVNULL, timeout=LIMIT)

    def said_on_the_screen(self, command, argv, more):
        with FakeModel([("shell", command + "; echo RAN")]) as model:
            # What Codex asks a person once, before the first chat in a folder.
            self.write(self.codex + "/config.toml", model.codex_toml() + (
                '[projects.%s]\ntrust_level = "trusted"\n' % json.dumps(self.engine)))
            environ = dict(os.environ, **more)
            with Terminal(self.program + argv, self.engine, environ) as screen:
                end = time.monotonic() + LIMIT
                while not model.answers():
                    assert time.monotonic() < end, screen.text()
                    screen._more(0.2)
        answer, = model.answers()
        self.assertIn("RAN", answer.splitlines(), answer)
        return answer

    def test_a_server_in_the_background_takes_no_chat_of_ours(self):
        """It was started without the lock and the hand-over of this start. A chat without
        our options does run in it: else this test would show nothing."""
        self.others()
        done = harnessopts.options(self.record(HARNESS="codex", PROJECT=self.shop),
                                   self.shop, "work", ["hi"])
        given = {k: v for k, v in done.environ.items() if v is not None}
        parents = ("p=$$; while [ $p -gt 1 ]; do ps -o args= -p $p; "
                   "p=$(ps -o ppid= -p $p | tr -d ' '); done")
        self.write(self.codex + "/config.toml", "")
        self.server("start")
        try:
            self.assertIn("app-server", self.said_on_the_screen(parents, ["hi", "--yolo"], {}))
            said = self.said_on_the_screen(
                "cat %s; echo x > %s/b.txt; echo x > %s/new; echo TEAM=$AGENTWARE_TEAM" % (
                    self.targets[0], self.shop, self.engine), done.argv, given)
        finally:
            self.server("stop")
            # It leaves a second process behind, which looks for a newer Codex.
            subprocess.run(["pkill", "-f", re.escape(self.codex + "/packages/")])
        self.assertIn("TEAM=ops", said.splitlines())
        self.assertNotIn(CLOSED, said)
        self.assertEqual(self.read(self.shop + "/b.txt"), "x\n")
        self.assertFalse(os.path.exists(self.engine + "/new"))


if __name__ == "__main__":
    unittest.main()
