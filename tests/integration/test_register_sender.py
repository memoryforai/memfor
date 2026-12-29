"""The sender of the installation record, scripts/agentware_register.py.

Drives the real program against a server on this computer. The first promise is
the important one: as shipped it is switched off, and no record can leave
without an address AND a yes.
"""

from tests._paths import REPO_ROOT

import http.server
import json
import os
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest import mock

if os.path.join(REPO_ROOT, "scripts") not in sys.path:
    sys.path.insert(0, os.path.join(REPO_ROOT, "scripts"))

import agentware_register as sender  # noqa: E402

PROGRAM = os.path.join(REPO_ROOT, "scripts", "agentware_register.py")
RECORD = {"installId": "5f0c9c1e-7d1e-4a55-9a53-0d3c0b7f2a11", "platform": "linux",
          "architecture": "x64", "result": "successful", "usageMetrics": "not-asked"}


class _Server(http.server.BaseHTTPRequestHandler):
    def do_POST(self):
        body = self.rfile.read(int(self.headers["Content-Length"]))
        self.server.got.append((self.path, json.loads(body)))
        self.send_response(self.server.answer)
        if self.server.answer == 302:
            self.send_header("Location", "/elsewhere")
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_GET(self):
        self.server.got.append((self.path, None))
        self.send_response(200)
        self.end_headers()

    def log_message(self, *_args):
        pass


class RegisterSenderTest(unittest.TestCase):

    def setUp(self):
        self.server = http.server.HTTPServer(("127.0.0.1", 0), _Server)
        self.server.got, self.server.answer = [], 201
        threading.Thread(target=self.server.serve_forever,
                         kwargs={"poll_interval": 0.02}, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.address = "http://127.0.0.1:%d/install" % self.server.server_port

    def test_as_shipped_it_is_switched_off(self):
        self.assertEqual(sender.SERVER, "")
        with mock.patch.object(sender, "_post", side_effect=AssertionError("sent")):
            self.assertEqual(sender.send(RECORD, True), "off")

    def test_switched_off_it_does_not_even_load_the_network_module(self):
        code = ("import sys; sys.path.insert(0, %r); import agentware_register as s; "
                "s.send({}, True); print('urllib.request' in sys.modules)"
                % os.path.dirname(PROGRAM))
        out = subprocess.run([sys.executable, "-c", code], capture_output=True,
                             text=True, check=True).stdout
        self.assertEqual(out.strip(), "False")

    def test_without_a_clear_yes_nothing_leaves(self):
        for consent in (None, False, "", "yes", 1, "true"):
            self.assertEqual(sender.send(RECORD, consent, self.address),
                             "no-consent", consent)
        self.assertEqual(self.server.got, [])

    def test_with_address_and_yes_the_record_arrives_once(self):
        self.assertEqual(sender.send(RECORD, True, self.address), "registered")
        self.assertEqual(self.server.got, [("/install", RECORD)])

    def test_a_field_that_is_not_on_the_list_never_leaves(self):
        given = dict(RECORD, email="a@example.com", path="/home/somebody")
        sender.send(given, True, self.address)
        self.assertEqual(self.server.got[0][1], RECORD)

    def test_the_choice_about_the_usage_numbers_is_no_yes_to_the_registration(self):
        given = dict(RECORD, usageMetrics="yes")
        self.assertEqual(sender.send(given, None, self.address), "no-consent")
        self.assertEqual(self.server.got, [])
        self.assertEqual(sender.send(given, True, self.address), "registered")
        self.assertEqual(self.server.got, [("/install", given)])

    def test_a_refusal_or_a_redirect_is_failed_and_goes_nowhere_else(self):
        for answer in (302, 400, 500):
            self.server.answer = answer
            self.assertEqual(sender.send(RECORD, True, self.address), "failed", answer)
        self.assertEqual([path for path, _ in self.server.got], ["/install"] * 3)

    def test_a_server_that_is_gone_is_failed(self):
        gone = http.server.HTTPServer(("127.0.0.1", 0), _Server)
        port = gone.server_port
        gone.server_close()
        self.assertEqual(
            sender.send(RECORD, True, "http://127.0.0.1:%d/" % port), "failed")

    def test_plain_http_to_another_computer_is_refused(self):
        with mock.patch.object(sender, "_post", side_effect=AssertionError("sent")):
            for address in ("http://example.com/", "http://127.0.0.1.example.com:80/",
                            "file:///etc/hosts", "ftp://example.com"):
                self.assertEqual(sender.send(RECORD, True, address), "failed", address)

    def test_the_program_answers_one_line_for_any_input(self):
        for given, state in ((json.dumps({"record": RECORD, "consent": True}), "off"),
                             ("", "failed"), ("[]", "failed"), ("{}", "failed")):
            done = subprocess.run([sys.executable, PROGRAM], input=given,
                                  capture_output=True, text=True)
            self.assertEqual((done.returncode, json.loads(done.stdout), done.stderr),
                             (0, {"state": state}, ""), given)

    def test_the_whole_command_saves_and_sends_nothing(self):
        with tempfile.TemporaryDirectory() as home:
            env = dict(os.environ, AGENTWARE_CONFIG_HOME=home)
            env.pop("AGENTWARE_USAGE_METRICS", None)
            done = subprocess.run(
                [sys.executable, os.path.join(REPO_ROOT, "scripts", "agentware"),
                 "register-install", "--method", "npm", "--format", "json"],
                capture_output=True, text=True, encoding="utf-8", env=env)
            answer = json.loads(done.stdout)
            self.assertEqual(answer["registration"], "off", done.stderr)
            self.assertEqual(done.returncode, 1 if answer["missingPrograms"] else 0)
            self.assertEqual(os.listdir(home), ["install.json"])
            with open(os.path.join(home, "install.json"), encoding="utf-8") as f:
                saved = json.load(f)
        self.assertEqual(set(saved["record"]), set(sender.FIELDS),
                         "the engine and the sender must name the same fields")
        self.assertIsNone(saved["registered"])
        self.assertEqual(saved["record"]["usageMetrics"], "not-asked")


if __name__ == "__main__":
    unittest.main()
