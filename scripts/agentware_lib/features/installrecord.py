"""agentware_lib.features.installrecord — the installation record and its registration (layer: features).

Owns: the last step of an installation: which programs must be there, the record
of this installation (its fields and their closed values), the file that keeps it
in the person's settings folder, and the verb `register-install` that says
"Installation successful" or what is missing; register_later(), for a yes that comes after
that; giving a message to the sender; the two hidden options of the usage numbers.
Does NOT own: sending (the separate program scripts/agentware_register.py, which
holds the address and the list of fields that may leave), the
settings file config.env (agentware_lib.core.config), the version of the package
(agentware_lib.ops.metrics.usagesource), the daily messages
(agentware_lib.features.usagesend), the question about the usage numbers
(agentware_lib.features.usagenotice), the answer to it
(agentware_lib.ops.metrics.usageswitch; the record only repeats it).
Layer deps: features -> core, ops, features (stdlib only; every edge DOWNWARD, R-MOD-02).
Fan-in: 0 (modules that import this; see catalog/modules.json depended_on_by; regen: python3 tests/_manifest_gen.py --write).

The record holds no name, path, address or computer name. It lies beside
config.env and never in the knowledge dir: git would give a whole team one id.
The file also keeps the number of its folder (usageswitch.place()): in a copy of the
home folder the record is not the one of that installation, so a new one begins there.

The parts that make a day are loaded only where a day is made or shown. Every command
loads this module for its options, and nobody should wait for them.
"""

import argparse
import contextlib
import json
import os
import platform
import shutil
import subprocess
import sys
import tempfile
import uuid

import agentware_lib.core.config as config
import agentware_lib.core.dates as dates
import agentware_lib.core.wholefile as wholefile
import agentware_lib.features.usagenotice as usagenotice
import agentware_lib.ops.metrics.usagedue as usagedue
import agentware_lib.ops.metrics.usageswitch as usageswitch
import agentware_lib.ops.metricscmd as metricscmd
from agentware_lib.core.gitio import git_bash
from agentware_lib.core.paths import REPO_ROOT


#: Verb declaration — the ONE place this verb is registered (R-MOD-01). Discovered
#: by `agentware_lib.verbs`, whose docstring explains the dunder name and the
#: sparse order key (the key IS the top-level --help position).
__verbs__ = (
    ("register-install", 250, "register_register_install"),
)

_EXPORTS = [
    "cmd_register_install",
]

INSTALL_METHODS = ("npm", "install.sh", "install.ps1", "clone")
HARNESSES = ("claude", "codex")
PROGRAMS = ("git", "bash", "jq")

_ARCHITECTURES = {"amd64": "x64", "x86_64": "x64", "x64": "x64",
                  "arm64": "arm64", "aarch64": "arm64"}

#: A program of its own: no network code may enter this package (INV-1).
SENDER = os.path.join(REPO_ROOT, "scripts", "agentware_register.py")


def record_path():
    """The file of the record, beside config.env."""
    return os.path.join(os.path.dirname(config.HOME_CONFIG), "install.json")


def _platform():
    if sys.platform == "win32":
        return "windows"
    if sys.platform == "darwin":
        return "mac"
    if not sys.platform.startswith("linux"):
        return "other"
    try:
        with open("/proc/version", encoding="utf-8", errors="replace") as f:
            return "wsl" if "microsoft" in f.read().lower() else "linux"
    except OSError:
        return "linux"


def _architecture():
    # A 32-bit program on 64-bit Windows is told the wrong one, except here.
    name = os.environ.get("PROCESSOR_ARCHITEW6432") or platform.machine()
    return _ARCHITECTURES.get(name.lower(), "other")


def _has(program):
    if program == "bash" and sys.platform == "win32":
        return git_bash() is not None  # a bare `bash` may be the one of WSL
    return shutil.which(program) is not None


def _load(path):
    """What was saved before; {} for a missing or damaged file, and for one that came here with
    a copy of its folder. The file of an earlier version does not say which folder it is of."""
    try:
        with open(path, encoding="utf-8") as f:
            saved = json.load(f)
        here = usageswitch.place()
        return saved if saved.get("folder", here) == here else {}
    except (OSError, ValueError, AttributeError):  # the last one: it holds no object
        return {}


def _known_id(saved):
    """The id of this installation if a random one was saved, else None."""
    record = saved.get("record")
    try:
        known = uuid.UUID(record["installId"])
    except (KeyError, TypeError, ValueError, AttributeError):
        return None
    return str(known) if known.version == 4 else None


def _usage_metrics(before):
    """The choice at the installation: a yes or a no stays, a later one is not told."""
    word = before.get("usageMetrics")
    return word if word in (usageswitch.YES, usageswitch.NO) else usageswitch.choice()


def _first_day(before, missing):
    """The day of the first good installation. The file can have been edited: only a date."""
    day = before.get("installedAt")
    return day if dates._is_valid_date(day) else None if missing else dates._today()


def _method(before, method):
    """How memfor was installed: what is known now, else what was saved, of the four words."""
    return next((word for word in (method, before.get("installMethod"))
                 if word in INSTALL_METHODS), "clone")


def build_record(saved, method):
    """The record of this installation. The id and the first day stay for ever."""
    import agentware_lib.ops.metrics.usagesource as usagesource  # see the top
    harnesses = [name for name in HARNESSES if _has(name)]
    missing = [name for name in PROGRAMS if not _has(name)]
    if not harnesses:
        missing.append("harness")
    known = _known_id(saved)
    before = saved["record"] if known else {}
    return {
        "installId": known or str(uuid.uuid4()),
        "installedAt": _first_day(before, missing),
        "platform": _platform(),
        "architecture": _architecture(),
        "packageVersion": usagesource.version(REPO_ROOT),
        "pythonVersion": "%d.%d" % sys.version_info[:2],
        "harnessInstalled": harnesses,
        "installMethod": _method(before, method),
        "result": "incomplete" if missing else "successful",
        "missingPrograms": missing,
        "usageMetrics": _usage_metrics(before),
    }


def _save(path, content):
    """Write the whole file or nothing; readable for this person only."""
    try:
        wholefile.write_whole(
            path, json.dumps(content, indent=2, sort_keys=True) + "\n", mode=0o600)
        return True
    except OSError:
        return False


def _ask_sender(given):
    """Give `given` to the sender; its state, or `failed`. Never raises.

    Whether there is a yes is looked up at this moment: after a no nothing at all is sent,
    whatever the record says about the day of the installation.
    """
    given = dict(given, numbers=usageswitch.sending(), server=usageswitch.trial_server())
    try:
        # A file, not `input`: on Windows the time limit does not cover writing to a pipe.
        with tempfile.TemporaryFile() as f:
            f.write(json.dumps(given).encode("ascii"))
            f.seek(0)
            done = subprocess.run([sys.executable, SENDER], stdin=f, capture_output=True,
                                  text=True, encoding="utf-8", timeout=20)
        return json.loads(done.stdout)["state"]
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
        return "failed"


def _hand_over(record):
    """Give the record to the sender; its state, or `failed`. Never raises. After a `stop` of
    the server nothing at all goes there until the next yes, like after one for a day."""
    yes = usageswitch.saved_state()
    state = _ask_sender({"record": record})
    if state == usageswitch.STOP and yes is not None:
        with contextlib.suppress(OSError):
            usagedue.note(yes["id"], "", state)
    return state


def _this_installation():
    return build_record(_load(record_path()), None)


def _show_messages(day):
    """`--day D`: exactly what this day sends, as a list. Nothing is sent."""
    if not usageswitch.counting():
        print(metricscmd._why_nothing_is_counted())
        return 0
    if not dates._is_valid_date(day):
        sys.stderr.write("agentware: --day must be YYYY-MM-DD\n")
        return 1
    import agentware_lib.features.usagesend as usagesend  # see the top
    going, staying = usagesend.messages(day, _this_installation)
    json.dump(going, sys.stdout, indent=2, sort_keys=True)
    sys.stdout.write("\n")
    for kdir, word in staying:
        sys.stderr.write("not sent (%s): %s\n" % (word, kdir or "what names no memory"))
    return 0


def _send_numbers():
    """`--usage-numbers`: send what is due. A counted command starts it in the background."""
    if not usageswitch.sending():
        print("Nothing is sent: the yes has to stand in your own settings file, and the "
              "server must not have said stop." if usageswitch.counting()
              else metricscmd._why_nothing_is_counted())
        return 0
    import agentware_lib.features.usagesend as usagesend  # see the top
    if os.environ.get(usagedue.RUNNING_KEY) and hasattr(os, "nice"):
        os.nice(10)  # on Windows the start says it
    taken, end = usagesend.send_due(_this_installation,
                                    lambda message: _ask_sender({"message": message}))
    print("Days sent: %d (%s)" % (taken, end))
    return 0


def _register(method):
    """Collect, save, hand over, save the answer. Returns (record, state)."""
    path = record_path()
    saved = _load(path)
    record = build_record(saved, method)
    content = {"record": record, "registered": saved.get("registered")}
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        content["folder"] = usageswitch.place()
    except OSError:
        return record, "not-saved"
    if not _save(path, content):
        return record, "not-saved"
    if content["registered"] == record:
        return record, "registered"
    state = _hand_over(record)
    if state == "registered":
        content["registered"] = record
        _save(path, content)
    return record, state


def register_later():
    """After a yes that came later than the last step of the installation: an agent did that
    step, where nobody could answer, and asked then. Says nothing.

    Only the record that this step saved, and only if it has not arrived yet: an old
    installation is not made a new one, and a second yes is none either. Without it, or without
    a yes that holds now, nothing is started or written.
    """
    saved = _load(record_path())
    if usageswitch.sending() and _known_id(saved) and not saved.get("registered"):
        _register(None)


def cmd_register_install(args):
    """`agentware register-install` — the last step of an installation.

    0 = successful, 1 = a program is missing. The registration never decides:
    an installation without a yes or a network is a good one, and the person
    reads the same words. Its state stands in the JSON output.
    """
    if getattr(args, "day", None) is not None:
        return _show_messages(args.day)
    if getattr(args, "usage_numbers", False):
        return _send_numbers()
    if getattr(args, "show", False):
        json.dump(build_record(_load(record_path()), args.method), sys.stdout,
                  indent=2, sort_keys=True)
        sys.stdout.write("\n")
        return 0
    as_json = getattr(args, "format", "text") == "json"
    if not as_json:
        usagenotice.ask()  # before the record, which repeats the answer
    record, state = _register(args.method)
    missing = record["missingPrograms"]
    if as_json:
        json.dump({"result": record["result"], "missingPrograms": missing,
                   "registration": state}, sys.stdout, indent=2, sort_keys=True)
        sys.stdout.write("\n")
    elif missing:
        names = ["Claude Code or Codex" if m == "harness" else m for m in missing]
        print("Installation not finished. Missing: %s" % ", ".join(names))
        print("Install what is missing and run this again: "
              "scripts/agentware register-install")
    else:
        print("Installation successful.")
    return 1 if missing else 0


def register_register_install(sub, fmt_parent):
    """Declare the `register-install` verb."""
    parser = sub.add_parser(
        "register-install", parents=[fmt_parent],
        help="last step of an installation: check it, save its record on this "
             "computer and register it")
    parser.add_argument("--method", choices=INSTALL_METHODS, default=None,
                        help="how memfor was installed (default: what was saved "
                             "before, else clone)")
    parser.add_argument("--show", action="store_true",
                        help="print the record and save nothing")
    # Not in --help while the main switch of the usage numbers is off.
    for flag, more, text in (
            ("--usage-numbers", {"action": "store_true"},
             "send the usage numbers that are due, and do nothing else"),
            ("--day", {"metavar": "YYYY-MM-DD"},
             "print exactly what is sent of this day, and send nothing")):
        parser.add_argument(
            flag, help=text if usageswitch.gate_open() else argparse.SUPPRESS, **more)
    parser.set_defaults(func=cmd_register_install)
