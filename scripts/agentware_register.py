#!/usr/bin/env python3
"""Hands one message to the address in `SERVER`: an installation record or the numbers of a day.

While `SERVER` is empty nothing is sent: no connection is opened and the network
module is not even loaded. With an address, a message still leaves only when the
person said yes (`numbers` is true). It is one question and one answer for both: the
numbers of a day and the record of the installation.

A program of its own, like the dashboard: the engine may hold no network code
(tests/gates/test_invariants.py). The engine starts it, gives it one of

    {"record": {...}, "numbers": ..., "server": ...}
    {"message": {...}, "numbers": ..., "server": ...}

on stdin and reads one JSON line back, {"state": ...}:

    off         there is no address
    no-consent  the yes is missing
    registered  a record: the server has it
    stored      a day: the server has it, now or from before (201, 200)
    rejected    a day: the server will never take it (400, 413)
    stop        the server wants nothing more from here (410)
    failed      everything else; try again another time

It never raises and always exits 0: a server that is slow, gone or refuses must
not turn a good installation into a failed one.

The address is a constant on purpose. A variable or an option could be used to
lead somebody's message to another server. `server` is for our own trials: the engine
takes it from the person's own settings file only (agentware_lib.ops.metrics.usageswitch),
and here it can only name a computer of the own network. This program itself reads no
file and no variable. What a day may hold is checked by the engine before
(agentware_lib.ops.metrics.usagemessage); what a record may hold, here (`FORMS`): it comes
from a file that somebody can have edited.
"""

import datetime
import json
import os
import re
import sys
import uuid

#: The address that accepts a message. Empty = off.
SERVER = ""


def _text(pattern):
    return lambda value: type(value) is str and re.fullmatch(pattern, value) is not None


def _some_of(*words):
    return lambda value: (type(value) is list and all(type(word) is str for word in value)
                          and len(set(value)) == len(value) and set(value) <= set(words))


def _is_id(value):
    """Only a random one: other ids can hold the address of the computer or a time."""
    try:
        return type(value) is str and str(uuid.UUID(value)) == value and (
            uuid.UUID(value).version == 4)
    except ValueError:
        return False


def _is_day(value):
    try:
        return value is None or (_text(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")(value)
                                 and bool(datetime.date.fromisoformat(value)))
    except ValueError:
        return False


#: The only fields of a record that may ever leave the computer, and what each can hold. A
#: field that is not here, or that holds something else, is left out. A test compares the words
#: with those of the engine.
FORMS = {
    "installId": _is_id,
    "installedAt": _is_day,
    "platform": _text("windows|mac|linux|wsl|other"),
    "architecture": _text("x64|arm64|other"),
    "packageVersion": _text(r"[0-9]{1,3}(\.[0-9]{1,3}){2}(-[0-9]{1,5})?|main@[0-9a-f]{7,40}"
                            "|changed|unknown"),
    "pythonVersion": _text(r"[0-9]\.[0-9]{1,2}"),
    "harnessInstalled": _some_of("claude", "codex"),
    "installMethod": _text(r"npm|install\.sh|install\.ps1|clone"),
    "result": _text("successful|incomplete"),
    "missingPrograms": _some_of("git", "bash", "jq", "harness"),
    "usageMetrics": _text("yes|no|not-asked"),
}
FIELDS = tuple(FORMS)

#: For the whole way there and back.
TIMEOUT_SECONDS = 5

#: This computer and the three private networks. Not `ipaddress.is_private`, which
#: also says yes to 169.254.…, 192.0.2.…, 198.18.…, 0.0.0.0 and 240.….
TRIAL_NETWORKS = ("127.0.0.0/8", "10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")
_TRIAL_PATH = re.compile(r"(?:/[A-Za-z0-9._~-]+)*/?")

#: Python would trust the certificates that the first two name, write the keys of the
#: connection into the file of the third, and load what the fourth says.
CERTIFICATE_VARIABLES = ("SSL_CERT_FILE", "SSL_CERT_DIR", "SSLKEYLOGFILE", "OPENSSL_CONF")

_STORED = (201, 200)
_REJECTED = (400, 413)
_STOP = 410


def _trial_allowed(address):
    """http, a number of the own network in its normal form, a port, a plain path."""
    import ipaddress  # loaded only for a trial, like the next one
    import urllib.parse
    try:
        parts = urllib.parse.urlsplit(address)
        host, port = ipaddress.ip_address(parts.hostname), parts.port
    except (ValueError, TypeError, AttributeError):
        return False
    return (bool(port) and _TRIAL_PATH.fullmatch(parts.path) is not None
            and any(host in ipaddress.ip_network(net) for net in TRIAL_NETWORKS)
            # Whatever else stood in it is missing here: a user, `?`, `#`, a 0 in front.
            and address == "http://%s:%d%s" % (host, port, parts.path))


def _address(trial):
    """(where a message goes, may it go there). A wrong trial address goes nowhere:
    trial data must never reach the real server."""
    if trial not in (None, ""):
        return trial, isinstance(trial, str) and _trial_allowed(trial)
    return SERVER, SERVER.startswith("https://")


def _post(server, message, trial):
    """POST the message; the number of the server's answer."""
    for name in CERTIFICATE_VARIABLES:  # before the import: OpenSSL reads them while loading
        os.environ.pop(name, None)
    import urllib.error  # loaded only when a message really leaves
    import urllib.request

    class NoRedirect(urllib.request.HTTPRedirectHandler):
        """A redirect would carry the message to an address nobody checked."""

        def redirect_request(self, *_args, **_kwargs):
            return None

    handlers = [NoRedirect]
    if trial:
        # Without https a proxy could read the message, and a project can name one.
        handlers.append(urllib.request.ProxyHandler({}))
    request = urllib.request.Request(
        server, data=json.dumps(message, sort_keys=True).encode("utf-8"),
        headers={"Content-Type": "application/json", "User-Agent": "memfor"},
        method="POST")
    try:
        with urllib.request.build_opener(*handlers).open(
                request, timeout=TIMEOUT_SECONDS) as answer:
            return answer.status
    except urllib.error.HTTPError as refusal:
        with refusal:
            return refusal.code


def _deliver(message, trial):
    """The number of the server's answer, or None if there was none in time."""
    server, allowed = _address(trial)
    if not allowed:
        return None
    import threading  # the timeout of a connection begins anew with each byte
    answers = []

    def post():
        try:
            answers.append(_post(server, message, bool(trial)))
        except Exception:  # any fault of the net or the server: try again next time
            pass

    way = threading.Thread(target=post, daemon=True)  # ends with the program
    way.start()
    way.join(TIMEOUT_SECONDS)
    return answers[0] if answers else None


def _missing(server, numbers):
    """`off` without an address, `no-consent` if the answer is no clear yes."""
    if not SERVER and not server:
        return "off"
    return None if numbers is True else "no-consent"


def send(record, server=None, numbers=None):
    """Send `record` if there is an address and a yes. Returns the state."""
    missing = _missing(server, numbers)
    if missing:
        return missing
    allowed = {name: record[name] for name, fits in FORMS.items()
               if name in record and fits(record[name])}
    if "installId" not in allowed:
        return "failed"
    message = {"schema": 1, "type": "install", "installId": allowed.pop("installId"),
               "install": allowed}
    answer = _deliver(message, server)
    if answer in _STORED:
        return "registered"
    return "stop" if answer == _STOP else "failed"


def send_day(message, server=None, numbers=None):
    """Send the numbers of a day if there is an address and a yes. Returns the state."""
    missing = _missing(server, numbers)
    if missing:
        return missing
    if not isinstance(message, dict) or message.get("type") != "daily":
        return "failed"
    answer = _deliver(message, server)
    if answer in _STORED:
        return "stored"
    if answer in _REJECTED:
        return "rejected"
    return "stop" if answer == _STOP else "failed"


def main():
    try:
        given = json.load(sys.stdin)
        server, numbers = given.get("server"), given.get("numbers")
        if "message" in given:
            state = send_day(given["message"], server, numbers)
        else:
            state = send(given["record"], server, numbers)
    except (ValueError, KeyError, TypeError, AttributeError):
        state = "failed"
    print(json.dumps({"state": state}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
