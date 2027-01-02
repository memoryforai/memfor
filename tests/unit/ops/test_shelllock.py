"""Owning test for agentware_lib.ops.shelllock: "wall" only if nothing leads out."""

from tests.unit.ops._start_support import StartTestCase

import json
import os
import subprocess
import unittest
from unittest import mock

import agentware_lib.ops.shelllock as shelllock

ON = {"enabled": True, "allowUnsandboxedCommands": False}


class LookTest(StartTestCase):
    def setUp(self):
        super().setUp()
        self.managed = os.path.join(self.tmp, "admin", "managed-settings.json")
        for name, value in (("WINDOWS", False), ("_MANAGED", self.tmp + "/admin"),
                            ("_broken", lambda: None)):
            change = mock.patch.object(shelllock, name, value)
            change.start()
            self.addCleanup(change.stop)

    def look(self, own=None, local=None, managed=None):
        for path, given in ((shelllock.own_file(), own), (self.managed, managed),
                            (self.engine + "/.claude/settings.local.json", local)):
            self.write(path, json.dumps({} if given is None else {"sandbox": given}))
        return shelllock.look(self.engine)

    def test_only_with_both_settings(self):
        self.assertEqual(self.look(ON), ("wall", {}))
        for given in (None, {}, {"enabled": True}, dict(ON, enabled=False), "on",
                      dict(ON, allowUnsandboxedCommands=True),
                      {"allowUnsandboxedCommands": False}):
            with self.subTest(given):
                self.assertEqual(self.look(given),
                                 ("guard, shell", {"path": shelllock.own_file()}))

    def test_every_file_counts(self):
        self.assertEqual(self.look(None, ON)[0], "wall")
        self.assertEqual(self.look(ON, {"enabled": False})[0], "guard, shell")
        self.assertEqual(self.look(ON, None, {"allowUnsandboxedCommands": True})[0],
                         "guard, shell")

    def test_the_ways_out(self):
        for more, said in (({"excludedCommands": ["docker *"]}, "docker *"),
                           ({"filesystem": {"allowRead": ["/"]}}, "for reading"),
                           ({"filesystem": {"disabled": True}}, "all files"),
                           ({"network": {"allowUnixSockets": ["/x.sock"]}}, "ask a program"),
                           ({"network": {"allowAllUnixSockets": True}}, "ask a program"),
                           ({"allowAppleEvents": True}, "start programs"),
                           ({"allowNestedUserNamespaces": True}, "get around it"),
                           ({"enabledPlatforms": ["macos"]}, "certain systems"),
                           ({"enableWeakerNestedSandbox": True}, "weaker")):
            for given in (dict(own=dict(ON, **more)), dict(own=ON, local=more)):
                with self.subTest(given):
                    kind, parts = self.look(**given)
                    self.assertEqual(kind, "guard, reason")
                    self.assertIn(said, parts["reason"])

    def test_what_opens_nothing(self):
        for more in ({"network": {"allowAllUnixSockets": False, "allowedDomains": ["a.org"]}},
                     {"network": True}, {"filesystem": {"allowRead": []}},
                     {"filesystem": {"denyWrite": ["/x"]}}, {"allowAppleEvents": False}):
            with self.subTest(more):
                self.assertEqual(self.look(dict(ON, **more)), ("wall", {}))

    def test_the_folder_of_an_administrator(self):
        """One file after the other, by name; the last word counts."""
        def put(name, **given):
            return self.write(self.tmp + "/admin/managed-settings.d/" + name,
                              json.dumps({"sandbox": given}))
        put("10-on.json", **ON)
        put(".hidden.json", excludedCommands=["docker *"])
        put("notes.txt", enabled=False)
        self.assertEqual(self.look()[0], "wall")
        self.assertEqual(self.look(None, None, {"enabled": False})[0], "wall")
        put("20-off.json", enabled=False)
        for names in (["10-on.json", "20-off.json"], ["20-off.json", "10-on.json"]):
            with mock.patch.object(shelllock.os, "listdir", return_value=names):
                self.assertEqual(self.look()[0], "guard, shell")
        put("20-off.json", excludedCommands=["docker *"])
        self.assertIn("docker *", self.look()[1]["reason"])

    def test_a_sandbox_that_cannot_start(self):
        with mock.patch.object(shelllock, "_broken", lambda: "it cannot start"):
            self.assertEqual(self.look(ON), ("guard, reason", {"reason": "it cannot start"}))

    def test_a_file_that_cannot_be_read(self):
        self.write(shelllock.own_file(), "{")
        self.assertEqual(shelllock.look(self.engine)[0], "guard, shell")

    def test_windows(self):
        with mock.patch.object(shelllock, "WINDOWS", True):
            self.assertEqual(self.look(ON), ("guard, Windows", {}))


class BrokenTest(unittest.TestCase):
    """A sandbox that cannot start on this computer is no wall."""

    def broken(self, found=lambda name: name, code=0, platform="linux"):
        answer = subprocess.CompletedProcess([], code)
        with mock.patch.object(shelllock.shutil, "which", found), mock.patch.object(
                shelllock.subprocess, "run", return_value=answer), mock.patch.object(
                shelllock.sys, "platform", platform):
            return shelllock._broken()

    def test_linux(self):
        self.assertIsNone(self.broken())
        self.assertIn("socat", self.broken(lambda name: name if name == "bwrap" else None))
        self.assertIn("does not let it start", self.broken(code=1))

    def test_a_mac_has_its_own(self):
        self.assertIsNone(self.broken(lambda name: None, platform="darwin"))


if __name__ == "__main__":
    unittest.main()
