"""The sender of the installation record and of the daily message, scripts/agentware_register.py.

Drives the real program against a server on this computer. The first promise is
the important one: as shipped it is switched off, and nothing can leave
without an address AND a yes. No test sends anything beyond 127.0.0.1.
"""

from tests._paths import REPO_ROOT

import ast
import http.server
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

if os.path.join(REPO_ROOT, "scripts") not in sys.path:
    sys.path.insert(0, os.path.join(REPO_ROOT, "scripts"))

import agentware_lib.features.installrecord as installrecord  # noqa: E402
import agentware_lib.ops.metrics.usagesource as usagesource  # noqa: E402
import agentware_lib.ops.metrics.usageswitch as usageswitch  # noqa: E402
import agentware_register as sender  # noqa: E402

PROGRAM = os.path.join(REPO_ROOT, "scripts", "agentware_register.py")
RECORD = {"installId": "5f0c9c1e-7d1e-4a55-9a53-0d3c0b7f2a11", "platform": "linux",
          "architecture": "x64", "result": "successful", "usageMetrics": "not-asked"}
#: What arrives of RECORD.
INSTALL = {"schema": 1, "type": "install", "installId": RECORD["installId"],
           "install": {"platform": "linux", "architecture": "x64",
                       "result": "successful", "usageMetrics": "not-asked"}}
DAY = {"schema": 1, "type": "daily", "id": "8fa26415-0fe4-4860-89e3-87a62d6c2603",
       "day": "2026-12-28", "complete": True, "memory": {"searches": 12}}
#: An address that nobody can reach: `.invalid` is no name anywhere.
CONSTANT = "https://memfor.invalid/v1/reports"
CERTIFICATES = ("SSL_CERT_FILE", "SSL_CERT_DIR", "SSLKEYLOGFILE", "OPENSSL_CONF")


class _Server(http.server.BaseHTTPRequestHandler):
    def do_POST(self):
        body = self.rfile.read(int(self.headers["Content-Length"]))
        self.server.got.append((self.path, json.loads(body)))
        self.server.bytes.append(body)
        if self.server.answer == "hang":
            self.server.go_on.wait(20)
            return
        if self.server.answer == "drip":  # each byte comes in time, the answer never does
            for _ in range(100):  # 5 seconds, so a sender without a limit fails the test
                if self.server.go_on.wait(0.05):
                    break
                self.wfile.write(b"H")
            return
        self.send_response(self.server.answer)
        if self.server.answer in (301, 302, 303, 307, 308):
            self.send_header("Location", "/elsewhere")
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_GET(self):
        self.server.got.append((self.path, None))
        self.send_response(200)
        self.end_headers()

    def log_message(self, *_args):
        pass


class _QuietServer(http.server.ThreadingHTTPServer):
    daemon_threads = True

    def handle_error(self, *_args):
        pass  # the sender has gone away, which is what these tests want


class SenderTestCase(unittest.TestCase):

    def setUp(self):
        self.server = self.start_server()
        self.address = "http://127.0.0.1:%d/install" % self.server.server_port
        environment = mock.patch.dict(os.environ)  # the sender takes variables away
        environment.start()
        self.addCleanup(environment.stop)

    def start_server(self):
        server = _QuietServer(("127.0.0.1", 0), _Server)
        server.got, server.bytes, server.answer = [], [], 201
        server.go_on = threading.Event()
        threading.Thread(target=server.serve_forever,
                         kwargs={"poll_interval": 0.02}, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.addCleanup(server.go_on.set)
        return server

    def send(self, record=None, server=None, numbers=True):
        return sender.send(RECORD if record is None else record,
                           self.address if server is None else server, numbers)

    def send_day(self, message=None, server=None, numbers=True):
        return sender.send_day(DAY if message is None else message,
                               self.address if server is None else server, numbers)

    def nothing_leaves(self):
        """Any try to open a connection is an error of the test."""
        return mock.patch.object(sender, "_post", side_effect=AssertionError("sent"))


class RegisterSenderTest(SenderTestCase):

    def test_as_shipped_it_is_switched_off(self):
        self.assertEqual(sender.SERVER, "")
        with self.nothing_leaves() as post:
            self.assertEqual(sender.send(RECORD, numbers=True), "off")
            self.assertEqual(sender.send_day(DAY, numbers=True), "off")
        post.assert_not_called()

    def test_switched_off_it_does_not_even_load_the_network_module(self):
        code = ("import sys; sys.path.insert(0, %r); import agentware_register as s; "
                "print(s.send({}, numbers=True), s.send_day({}, numbers=True), "
                "[m for m in ('urllib', 'http', 'socket', 'ssl') if m in sys.modules])"
                % os.path.dirname(PROGRAM))
        out = subprocess.run([sys.executable, "-c", code], capture_output=True,
                             text=True, check=True).stdout
        self.assertEqual(out.strip(), "off off []")

    def test_without_a_clear_yes_nothing_leaves(self):
        for numbers in (None, False, "", "yes", 1, "true"):
            self.assertEqual(self.send(numbers=numbers), "no-consent", numbers)
            self.assertEqual(self.send_day(numbers=numbers), "no-consent", numbers)
        self.assertEqual(sender.send(RECORD, self.address), "no-consent")
        self.assertEqual(sender.send_day(DAY, self.address), "no-consent")
        self.assertEqual(self.server.got, [])

    def test_with_address_and_yes_the_record_arrives_once(self):
        self.assertEqual(self.send(), "registered")
        self.assertEqual(self.server.got, [("/install", INSTALL)])

    def test_a_field_that_is_not_on_the_list_never_leaves(self):
        given = dict(RECORD, email="a@example.com", path="/home/somebody")
        self.send(given)
        self.assertEqual(self.server.got[0][1], INSTALL)

    def test_a_field_with_something_else_in_it_never_leaves(self):
        """The file of the record can have been edited, and this is the last place that looks."""
        good = {"installedAt": [None, "2026-12-31"], "platform": ["windows", "mac", "wsl"],
                "packageVersion": ["0.0.1", "1.20.300-41", "main@4c7aaa0", "changed", "unknown"],
                "pythonVersion": ["3.9", "3.14"], "harnessInstalled": [[], ["claude", "codex"]],
                "missingPrograms": [[], ["git", "bash", "jq", "harness"]],
                "installMethod": ["npm", "install.sh", "install.ps1", "clone"],
                "architecture": ["arm64", "other"], "result": ["incomplete"],
                "usageMetrics": ["yes", "no", "not-asked"]}
        names = ["", "Somebody", "/home/somebody", "a@example.com", "clone\n", " clone", 7, True,
                 {"a": 1}, ["Somebody"], ["claude", "claude"], [["claude"]], [7]]
        odd = {"installedAt": ["31.12.2026", "2026-13-01", "2026-12-31\n", "2026-12-31T08:00"],
               "packageVersion": ["1.2", "4915.1234.5678", "1.2.3-123456", "main@", "main@xyz",
                                  "main@4c7aaa0 of somebody", None],
               "pythonVersion": ["3", "3.10.4", "192.168", None], "platform": ["Windows", None]}
        self.assertEqual(set(good) | {"installId"}, set(sender.FIELDS))
        for field, values in good.items():
            for value in values:
                self.send(dict(RECORD, **{field: value}))
                self.assertEqual(self.server.got.pop()[1]["install"][field], value)
            for value in names + odd.get(field, []):
                self.send(dict(RECORD, **{field: value}))
                self.assertNotIn(field, self.server.got.pop()[1]["install"], (field, value))

    def test_a_record_without_a_random_id_stays_here(self):
        """The first one holds the address of a computer and a time."""
        with self.nothing_leaves() as post:
            for odd in ("5f0c9c1e-7d1e-11ee-9a53-0d3c0b7f2a11", "Somebody", "", None, 7,
                        RECORD["installId"].upper(), RECORD["installId"] + "\n"):
                self.assertEqual(self.send(dict(RECORD, installId=odd)), "failed", odd)
        post.assert_not_called()

    def test_the_words_are_those_of_the_engine(self):
        """This program knows nothing of the engine, so each new word there needs one here."""
        words = {"installMethod": installrecord.INSTALL_METHODS,
                 "architecture": [*installrecord._ARCHITECTURES.values(), "other"],
                 "platform": ["windows", "mac", "linux", "wsl", "other"],
                 "usageMetrics": [usageswitch.YES, usageswitch.NO, usageswitch.NOT_ASKED],
                 "harnessInstalled": [list(installrecord.HARNESSES)],
                 "missingPrograms": [[*installrecord.PROGRAMS, "harness"]]}
        for field, values in words.items():
            for value in values:
                self.assertTrue(sender.FORMS[field](value), (field, value))
        for number in ("0.0.1", "999.999.999-99999", "1000.0.0", "1.2.3-100000", "1.2"):
            self.assertIs(sender.FORMS["packageVersion"](number),
                          usagesource.NUMBER.fullmatch(number) is not None, number)
        with tempfile.TemporaryDirectory() as home, mock.patch.object(
                installrecord.config, "HOME_CONFIG", os.path.join(home, "config.env")):
            record = installrecord.build_record({}, None)
        for field, value in record.items():
            self.assertTrue(sender.FORMS[field](value), (field, value))

    def test_the_word_in_the_record_is_no_yes(self):
        """It says what was chosen at the installation. What counts is the yes of now."""
        given = dict(RECORD, usageMetrics="yes")
        self.assertEqual(self.send(given, numbers=None), "no-consent")
        self.assertEqual(self.server.got, [])
        self.assertEqual(self.send(given), "registered")
        self.assertEqual(self.server.got, [("/install", dict(
            INSTALL, install=dict(INSTALL["install"], usageMetrics="yes")))])

    def test_a_refusal_or_a_redirect_is_failed_and_goes_nowhere_else(self):
        for answer in (302, 400, 500):
            self.server.answer = answer
            self.assertEqual(self.send(), "failed", answer)
        self.assertEqual([path for path, _ in self.server.got], ["/install"] * 3)

    def test_a_server_that_is_gone_is_failed(self):
        gone = http.server.HTTPServer(("127.0.0.1", 0), _Server)
        port = gone.server_port
        gone.server_close()
        address = "http://127.0.0.1:%d/" % port
        self.assertEqual(self.send(server=address), "failed")
        self.assertEqual(self.send_day(server=address), "failed")

    def test_plain_http_to_another_computer_is_refused(self):
        with self.nothing_leaves() as post:
            for address in ("http://example.com/", "http://127.0.0.1.example.com:80/",
                            "file:///etc/hosts", "ftp://example.com"):
                self.assertEqual(self.send(server=address), "failed", address)
        post.assert_not_called()

    def test_the_program_answers_one_line_for_any_input(self):
        for given, state in (
                (json.dumps({"record": RECORD, "numbers": True}), "off"),
                (json.dumps({"message": DAY, "numbers": True}), "off"),
                (json.dumps({"record": RECORD, "server": self.address}), "no-consent"),
                # The second yes of the first version: it alone lets nothing go.
                (json.dumps({"record": RECORD, "consent": True, "server": self.address}),
                 "no-consent"),
                (json.dumps({"message": 7, "numbers": True, "server": self.address}),
                 "failed"),
                ("", "failed"), ("[]", "failed"), ("{}", "failed")):
            done = self.run_program(given)
            self.assertEqual((done.returncode, json.loads(done.stdout), done.stderr),
                             (0, {"state": state}, ""), given)
        self.assertEqual(self.server.got, [])

    def run_program(self, given, **variables):
        return subprocess.run([sys.executable, PROGRAM], input=given, capture_output=True,
                              text=True, timeout=60, env=dict(os.environ, **variables))

    def test_the_program_sends_what_it_is_given(self):
        for given, state in (
                ({"record": RECORD}, "registered"),
                ({"message": DAY}, "stored")):
            done = self.run_program(json.dumps(
                dict(given, numbers=True, server=self.address)))
            self.assertEqual((done.stdout, done.stderr),
                             (json.dumps({"state": state}) + "\n", ""))
        self.assertEqual(self.server.got, [("/install", INSTALL), ("/install", DAY)])

    def environment(self, variables):
        env = dict(os.environ, **variables)
        for name in ("AGENTWARE_USAGE_METRICS", "AGENTWARE_USAGE_GATE",
                     "AGENTWARE_METRICS_EMIT"):
            env.pop(name, None)
        return env

    def run_config(self, word, **variables):
        subprocess.run(
            [sys.executable, os.path.join(REPO_ROOT, "scripts", "agentware"),
             "config", "--set-usage-metrics", word], check=True,
            stdout=subprocess.DEVNULL, env=self.environment(variables))

    def run_command(self, home, **variables):
        env = self.environment(variables)
        done = subprocess.run(
            [sys.executable, os.path.join(REPO_ROOT, "scripts", "agentware"),
             "register-install", "--method", "npm", "--format", "json"],
            capture_output=True, text=True, encoding="utf-8", env=env)
        answer = json.loads(done.stdout)
        self.assertEqual(done.returncode, 1 if answer["missingPrograms"] else 0)
        with open(os.path.join(home, "install.json"), encoding="utf-8") as f:
            return answer["registration"], json.load(f)

    def test_the_whole_command_saves_and_sends_nothing(self):
        with tempfile.TemporaryDirectory() as home:
            state, saved = self.run_command(home, AGENTWARE_CONFIG_HOME=home)
            self.assertEqual(state, "off")
            self.assertEqual(os.listdir(home), ["install.json"])
        self.assertEqual(set(saved["record"]), set(sender.FIELDS),
                         "the engine and the sender must name the same fields")
        self.assertIsNone(saved["registered"])
        self.assertEqual(saved["record"]["usageMetrics"], "not-asked")

    def test_the_whole_command_sends_the_record_only_with_the_yes_of_this_moment(self):
        with tempfile.TemporaryDirectory() as base:
            home = os.path.join(base, ".agentware")
            os.mkdir(home)
            os.environ.pop("AGENTWARE_CONFIG_HOME", None)
            # The third is a yes that somebody typed into the file: nobody was asked.
            for word, state, arrived in (("", "no-consent", 0), ("no", "no-consent", 0),
                                         ("yes", "no-consent", 0), (None, "registered", 1)):
                with open(os.path.join(home, "config.env"), "w", encoding="utf-8") as f:
                    f.write("AGENTWARE_USAGE_GATE=1\nAGENTWARE_USAGE_METRICS=%s\n"
                            "AGENTWARE_USAGE_SERVER=%s\n" % (word or "", self.address))
                if word is None:
                    self.run_config("on", HOME=base, USERPROFILE=base)
                found, saved = self.run_command(home, HOME=base, USERPROFILE=base)
                self.assertEqual((found, len(self.server.got)), (state, arrived), word)
        arrived = self.server.got[0][1]
        record = dict(saved["record"])
        self.assertEqual(arrived, {"schema": 1, "type": "install",
                                   "installId": record.pop("installId"),
                                   "install": record})
        self.assertEqual(record["usageMetrics"], "no", "the choice at the installation stays")
        self.assertEqual(set(saved), {"record", "registered", "folder"}, "no second yes")

    def test_a_yes_after_the_installation_sends_the_record_once(self):
        """An agent did the last step, where nobody can answer, asked, and saved the yes."""
        with tempfile.TemporaryDirectory() as base:
            home = os.path.join(base, ".agentware")
            os.mkdir(home)
            os.environ.pop("AGENTWARE_CONFIG_HOME", None)
            own = {"HOME": base, "USERPROFILE": base}
            with open(os.path.join(home, "config.env"), "w", encoding="utf-8") as f:
                f.write("AGENTWARE_USAGE_GATE=1\nAGENTWARE_USAGE_SERVER=%s\n" % self.address)
            state, saved = self.run_command(home, **own)
            self.assertEqual((state, saved["record"]["usageMetrics"]),
                             ("no-consent", "not-asked"))
            self.run_config("off", **own)
            self.assertEqual(self.server.got, [])
            for again in (1, 1):
                self.run_config("on", **own)
                self.assertEqual(len(self.server.got), again)
            state, saved = self.run_command(home, **own)
        self.assertEqual((state, len(self.server.got)), ("registered", 1))
        arrived = self.server.got[0][1]
        self.assertEqual(arrived["installId"], saved["record"]["installId"])
        self.assertEqual(arrived["install"]["usageMetrics"], "yes")

    def test_after_a_stop_nothing_is_sent_before_the_next_yes(self):
        with tempfile.TemporaryDirectory() as base:
            home = os.path.join(base, ".agentware")
            os.mkdir(home)
            os.environ.pop("AGENTWARE_CONFIG_HOME", None)
            own = {"HOME": base, "USERPROFILE": base}
            with open(os.path.join(home, "config.env"), "w", encoding="utf-8") as f:
                f.write("AGENTWARE_USAGE_GATE=1\nAGENTWARE_USAGE_SERVER=%s\n" % self.address)
            self.run_command(home, **own)
            self.server.answer = 410
            self.run_config("on", **own)
            self.assertEqual(len(self.server.got), 1)
            for _ in range(2):
                state, saved = self.run_command(home, **own)
                self.assertEqual((state, len(self.server.got)), ("no-consent", 1))
            self.server.answer = 201
            self.run_config("on", **own)
            state, saved = self.run_command(home, **own)
        self.assertEqual((state, len(self.server.got)), ("registered", 2))
        self.assertEqual(saved["registered"], saved["record"])


class DayTest(SenderTestCase):

    def test_a_day_arrives_as_it_was_given(self):
        self.assertEqual(self.send_day(), "stored")
        self.assertEqual(self.server.got, [("/install", DAY)])
        self.assertEqual(self.server.bytes, [json.dumps(DAY, sort_keys=True).encode()],
                         "the engine counts the bytes of this way of writing")

    def test_each_answer_has_its_word(self):
        for answer, day, install in (
                (201, "stored", "registered"), (200, "stored", "registered"),
                (400, "rejected", "failed"), (413, "rejected", "failed"),
                (410, "stop", "stop"), (202, "failed", "failed"),
                (204, "failed", "failed"), (401, "failed", "failed"),
                (404, "failed", "failed"), (429, "failed", "failed"),
                (500, "failed", "failed"), (503, "failed", "failed")):
            self.server.answer = answer
            self.assertEqual((self.send_day(), self.send()), (day, install), answer)

    def test_a_redirect_is_not_followed(self):
        for answer in (301, 302, 303, 307, 308):
            self.server.answer = answer
            self.assertEqual(self.send_day(), "failed", answer)
        self.assertEqual({path for path, _ in self.server.got}, {"/install"})

    def test_a_server_that_hangs_costs_no_more_than_the_limit(self):
        self.assertEqual(sender.TIMEOUT_SECONDS, 5)
        with mock.patch.object(sender, "TIMEOUT_SECONDS", 0.4):
            for self.server.answer in ("hang", "drip"):
                begin = time.monotonic()
                self.assertEqual(self.send_day(), "failed")
                self.assertLess(time.monotonic() - begin, 3, self.server.answer)
        self.assertEqual(len(self.server.got), 2, "it did reach the server")

    def test_only_a_daily_message_is_a_day(self):
        with self.nothing_leaves() as post:
            for given in ({}, INSTALL, dict(DAY, type="failure-report"), RECORD, [DAY], 7):
                self.assertEqual(self.send_day(given), "failed", given)
        post.assert_not_called()


class AddressTest(SenderTestCase):

    def where(self, trial):
        """The addresses that a day and a record go to; nothing is really sent."""
        with mock.patch.object(sender, "_post", return_value=201) as post:
            sender.send_day(DAY, trial, True)
            sender.send(RECORD, trial, True)
        return [call.args[0] for call in post.call_args_list]

    def test_a_trial_address_is_a_number_of_the_own_network(self):
        for address in ("http://127.0.0.1:8765/v1/reports", "http://127.0.0.1:1",
                        "http://127.255.0.9:80/", "http://10.0.0.2:8765/v1/reports",
                        "http://172.16.0.9:8765/", "http://172.31.255.254:65535/",
                        "http://192.168.1.5:8765/v1/reports"):
            self.assertEqual(self.where(address), [address] * 2, address)

    def test_every_other_trial_address_is_refused(self):
        for address in (
                "http://8.8.8.8:80/", "http://172.32.0.1:80/", "http://172.15.0.1:80/",
                "http://192.169.0.1:80/", "http://11.0.0.1:80/", "http://100.64.0.1:80/",
                "http://169.254.1.1:80/", "http://192.0.2.1:80/", "http://198.18.0.1:80/",
                "http://0.0.0.0:80/", "http://240.0.0.1:80/", "http://255.255.255.255:80/",
                "http://example.com:80/", "http://localhost:80/", "http://memfor:80/",
                "http://127.0.0.1.example.com:80/", "http://127.0.0.1:80@example.com/",
                "http://127.0.0.1:80\\@example.com/", "http://me@127.0.0.1:80/",
                "http://me:word@127.0.0.1:80/", "http://@127.0.0.1:80/",
                "https://127.0.0.1:80/", "HTTP://127.0.0.1:80/", "ftp://127.0.0.1:80/",
                "file:///etc/hosts", "//127.0.0.1:80/", "127.0.0.1:80", "http://",
                "http://0177.0.0.1:80/", "http://2130706433:80/", "http://0x7f.0.0.1:80/",
                "http://127.1:80/", "http://127.0.0.1", "http://127.0.0.1/",
                "http://127.0.0.1:/", "http://127.0.0.1:0/", "http://127.0.0.1:65536/",
                "http://127.0.0.1:080/", "http://127.0.0.1:+80/", "http://127.0.0.1:x/",
                "http://127.0.0.1:80/?a=b", "http://127.0.0.1:80/?", "http://127.0.0.1:80/#a",
                "http://127.0.0.1:80/#", "http://[::1]:80/", "http://[::ffff:127.0.0.1]:80/",
                "http://127.0.0.1:80/a\n", " http://127.0.0.1:80/", "http://127.0.0.1:80/a b",
                "http://127.0.0.1\t:80/", "http://\uff11\uff12\uff17.0.0.1:80/",
                " ", 7, True, ["http://127.0.0.1:80/"]):
            self.assertEqual(self.where(address), [], address)

    def test_the_constant_is_used_only_without_a_trial_address(self):
        with mock.patch.object(sender, "SERVER", CONSTANT):
            for nothing in (None, ""):
                self.assertEqual(self.where(nothing), [CONSTANT] * 2)
            self.assertEqual(self.where(self.address), [self.address] * 2)

    def test_a_wrong_trial_address_does_not_fall_back_to_the_constant(self):
        with mock.patch.object(sender, "SERVER", CONSTANT):
            for address in ("http://8.8.8.8:80/", "https://example.com/", CONSTANT, " ", 7):
                self.assertEqual(self.where(address), [], address)

    def test_the_constant_is_https_only(self):
        for address in ("http://memfor.invalid/", self.address, "file:///etc/hosts"):
            with mock.patch.object(sender, "SERVER", address):
                self.assertEqual(self.where(None), [], address)

    def test_a_proxy_gets_nothing_of_a_trial(self):
        thief = self.start_server()
        for name in ("no_proxy", "NO_PROXY"):
            os.environ.pop(name, None)
        for name in ("http_proxy", "https_proxy", "all_proxy", "ftp_proxy"):
            for spelling in (name, name.upper()):
                os.environ[spelling] = "http://127.0.0.1:%d" % thief.server_port
        self.assertEqual((self.send_day(), self.send()), ("stored", "registered"))
        self.assertEqual(thief.got, [])
        self.assertEqual(len(self.server.got), 2)

    def test_the_variables_of_the_certificates_are_gone_before_the_network_is_loaded(self):
        code = (
            "import os, sys; sys.path.insert(0, %r)\n"
            "import agentware_register as s\n"
            "seen = {}\n"
            "class Watch:\n"
            "    def find_spec(self, name, path=None, target=None):\n"
            "        if name in ('urllib.request', 'http.client', 'socket', 'ssl', '_ssl'):\n"
            "            seen.setdefault(name, sorted(set(%r) & set(os.environ)))\n"
            "sys.meta_path.insert(0, Watch())\n"
            "print(s.send_day(%r, %r, True), seen)\n"
            % (os.path.dirname(PROGRAM), CERTIFICATES, DAY, self.address))
        with tempfile.TemporaryDirectory() as folder:
            keys = os.path.join(folder, "keys")
            done = subprocess.run(
                [sys.executable, "-c", code], capture_output=True, text=True, timeout=60,
                env=dict(os.environ, **{name: keys for name in CERTIFICATES}))
        self.assertEqual(done.stderr, "")
        self.assertTrue(done.stdout.startswith("stored "), done.stdout)
        seen = ast.literal_eval(done.stdout.split(" ", 1)[1])
        self.assertLessEqual({"urllib.request", "http.client", "ssl"}, set(seen))
        self.assertEqual(set(map(tuple, seen.values())), {()}, seen)


if __name__ == "__main__":
    unittest.main()
