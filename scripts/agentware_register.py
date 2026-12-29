#!/usr/bin/env python3
"""Hands one installation record to the address in `SERVER`.

While `SERVER` is empty nothing is sent: no connection is opened and the network
module is not even loaded. With an address, a record still leaves only when the
person agreed (`consent` is true).

A program of its own, like the dashboard: the engine may hold no network code
(tests/gates/test_invariants.py). `agentware register-install` starts it, gives
it `{"record": {...}, "consent": ...}` on stdin and reads one JSON line back:

    {"state": "off" | "no-consent" | "registered" | "failed"}

It never raises and always exits 0: a server that is slow, gone or refuses must
not turn a good installation into a failed one.

The address is a constant on purpose. A variable or an option could be used to
lead somebody's record to another server.
"""

import json
import sys

#: The address that accepts a record. Empty = off.
SERVER = ""

#: The only fields that may ever leave the computer. Anything else is dropped.
FIELDS = ("installId", "installedAt", "platform", "architecture",
          "packageVersion", "pythonVersion", "harnessInstalled",
          "installMethod", "result", "missingPrograms", "usageMetrics")

TIMEOUT_SECONDS = 5


def _address_allowed(server):
    """https only. Plain http is accepted for this computer alone (the tests)."""
    return server.startswith("https://") or server.startswith("http://127.0.0.1:")


def _post(server, record):
    """POST the record; True when the server took it."""
    import urllib.request  # loaded only when a record really leaves

    class NoRedirect(urllib.request.HTTPRedirectHandler):
        """A redirect would carry the record to an address nobody checked."""

        def redirect_request(self, *_args, **_kwargs):
            return None

    request = urllib.request.Request(
        server, data=json.dumps(record, sort_keys=True).encode("utf-8"),
        headers={"Content-Type": "application/json", "User-Agent": "memfor"},
        method="POST")
    opener = urllib.request.build_opener(NoRedirect)
    with opener.open(request, timeout=TIMEOUT_SECONDS) as answer:
        return 200 <= answer.status < 300


def send(record, consent, server=None):
    """Send `record` if there is an address and a yes. Returns the state."""
    server = SERVER if server is None else server
    if not server:
        return "off"
    if consent is not True:
        return "no-consent"
    if not _address_allowed(server):
        return "failed"
    allowed = {name: record[name] for name in FIELDS if name in record}
    try:
        return "registered" if _post(server, allowed) else "failed"
    except Exception:  # any fault of the net or the server: try again next time
        return "failed"


def main():
    try:
        given = json.load(sys.stdin)
        state = send(given["record"], given.get("consent"))
    except (ValueError, KeyError, TypeError, AttributeError):
        state = "failed"
    print(json.dumps({"state": state}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
