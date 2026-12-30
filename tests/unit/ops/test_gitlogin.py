"""Owning unit file for `agentware_lib.ops.gitlogin` (R-MOD-06).

A real login over http: one that needs more than memfor hands on is named, and no
value of a variable is ever shown.
"""

from tests.unit.ops._gitenv_support import GitTestCase

import base64
import http.server
import os
import sys
import threading
import unittest
from unittest import mock

import agentware_lib.ops.gitenv as gitenv
import agentware_lib.ops.gitlogin as gitlogin

LINUX = sys.platform.startswith("linux")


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


class CanReachTest(GitTestCase):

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
            found = gitlogin.can_reach(self.address)
        if LINUX:
            self.assertEqual(found, (True, None, True, []))
        else:
            self.assertEqual((found.ok, found.names), (False, ["DBUS_SESSION_BUS_ADDRESS"]))

    def test_a_login_that_needs_an_unknown_variable_names_it(self):
        self.helper("test \\\"$STORE_KEY$STORE_PLACE\\\" = secret-1secret-2")
        many = {"UNUSED_%02d" % n: "x" for n in range(20)}
        with mock.patch.dict(os.environ, dict(many, STORE_KEY="secret-1",
                                              STORE_PLACE="secret-2")):
            found = gitlogin.can_reach(self.address)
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
            self.assertEqual(gitlogin.can_reach(self.address), (True, None, True, []))
        self.assertTrue(os.path.exists(kept))

    def test_a_store_is_told_not_to_ask_the_person(self):
        """Else the one of Git for Windows opens a window, and the save waits."""
        self.helper("test \\\"$(git config --type=bool credential.interactive)\\\" = false")
        self.assertEqual(gitlogin.can_reach(self.address), (True, None, True, []))

    def test_a_login_that_works_nowhere(self):
        found = gitlogin.can_reach(self.address)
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
                raise gitlogin._TooLate()

            with mock.patch.object(gitlogin, "_needed", late):
                found = gitlogin.can_reach(self.address)
        self.assertEqual((found.ok, found.works_in_terminal, found.names),
                         (False, True, []))
        self.assertIn("STORE_KEY", calls[0])

    def test_an_address_is_never_an_option(self):
        ran = os.path.join(self.tmp, "ran")
        found = gitlogin.can_reach("--upload-pack=touch %s" % self.slashes(ran))
        self.assertFalse(found.ok)
        self.assertFalse(os.path.exists(ran))


if __name__ == "__main__":
    unittest.main()
