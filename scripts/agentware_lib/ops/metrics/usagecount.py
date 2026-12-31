"""agentware_lib.ops.metrics.usagecount — which command counts as what (layer: ops).

Owns: ended(), which agentware_lib.cli.main calls after every command; the TABLE of
the metrics (one row for each command that counts); what is a crash of memfor and
which words about it are kept; the fingerprint of a plan, a note and a memory; writing
one line into the file of its day, with the age and the size at which such files stop.
Does NOT own: whether anything is counted, the folder, its lock and state.json
(the sibling usageswitch); what a yes and a no do (the sibling usageconsent); adding up
a day (the sibling usageday); whether a day is to be sent (the sibling usagedue, which is
asked after each line); the token report and logs/metrics.jsonl (the siblings
metricspricing, metricsaggregate, metricsemit).
Layer deps: ops -> core (config, config.sessionplace, dates, filelock, startrecord) and
knowledge (curation, index, proposals), DOWNWARD; ops.planauthor.planedit and the siblings
usageconsent, usagedue and usageswitch, same layer.
Fan-in: 4 (modules that import this; see catalog/modules.json depended_on_by; regen: python3 tests/_manifest_gen.py --write).

What a line may hold: a time, a word from a fixed list, a yes or no, the id of the
chat, the fingerprints of a plan, a note and the memory, and for a crash the place in
OUR code and the class of the error. Never a word the person typed, a name, a path or the
text of an error.

The command of the person goes first: whatever goes wrong in here, the line is
dropped and nothing is raised or printed.
"""

import datetime
import errno
import hashlib
import hmac
import json
import os
import re
import stat
import sys

import agentware_lib.core.config as config
import agentware_lib.core.config.sessionplace as sessionplace
import agentware_lib.core.dates as dates
import agentware_lib.core.filelock as filelock
import agentware_lib.core.startrecord as startrecord
import agentware_lib.knowledge.curation as curation
import agentware_lib.knowledge.index as index
import agentware_lib.knowledge.proposals as proposals
import agentware_lib.ops.metrics.usageconsent as usageconsent
import agentware_lib.ops.metrics.usagedue as usagedue
import agentware_lib.ops.metrics.usageswitch as usageswitch
import agentware_lib.ops.planauthor.planedit as planedit

#: A file takes no more lines once it has this size. So a file of this size or more
#: may lack lines, and a smaller one does not.
DAY_BYTES = 1024 * 1024
KEEP_DAYS = 35
#: A file of so many days before says that the clock is right, so old ones may go.
SURE_DAYS = 7

_CHAT_KEY = "CLAUDE_CODE_SESSION_ID"
#: Set for memfor's own trial of a new version (features.pkgapply): its search is no search
#: of a person. It hides only the line of that command, never a no.
TRIAL_KEY = "AGENTWARE_USAGE_TRIAL"
_CHAT = re.compile(r"[0-9A-Za-z_-]{1,64}")

#: A topic that `learn` takes for the name of the file as it is: SLUG_RE of
#: features.curationcmd, which this layer may not import. A test compares the two.
_SLUG = re.compile(r"^[a-z0-9][a-z0-9-]*$")

#: Python's own modules with error classes, for a Python before 3.10, which has no
#: list of its modules.
_PYTHON = frozenset((
    "_csv", "argparse", "ast", "asyncio", "binascii", "builtins", "concurrent",
    "configparser", "email", "http", "json", "queue", "re", "shutil", "socket",
    "sqlite3", "sre_constants", "ssl", "struct", "subprocess", "tarfile", "tempfile",
    "urllib", "xml", "zipfile", "zlib"))


# --- the table: what a command writes ----------------------------------------
# Each gives the fields of the line, or None if this run does not count. `plan` and
# `note` are paths here; only their fingerprints are written.
def _search(args, code):
    return _chat() if code == 0 else None


def _plan_new(args, code):
    if code != 0 or getattr(args, "auto", False):
        return None
    kdir = config.resolve_knowledge_dir()
    return dict(plan=planedit._plan_path(kdir, args.feature), **_chat())


def _plan_check(args, code):
    if getattr(args, "readiness", False) or not os.path.isfile(args.path):
        return None
    return {"plan": args.path, "passed": code == 0}


def _loop_start(args, code):
    """Only the claim of the loop itself.

    The loop sets the live log before it claims its plan, and the stage only afterwards.
    So a claim typed by hand has no live log of this plan, and one inside a step has a
    stage. Only the end of the path: Git Bash and Python write the beginning differently.
    """
    live_log = os.environ.get("AGENTWARE_LIVE_LOG", "").replace("\\", "/")
    if (code != 0 or os.environ.get("AGENTWARE_STAGE")
            or not live_log.endswith("/%s/.loop/live-stream.log" % args.feature)):
        return None
    return {"plan": planedit._plan_path(config.resolve_knowledge_dir(), args.feature)}


def _skill_proposed(args, code):
    """Only a NEW skill: proposing it again also ends with 0 and adds a line."""
    if code != 0 or getattr(args, "dry_run", False):
        return None
    ledger = proposals.proposal_ledger_path(config.resolve_knowledge_dir(),
                                            args.slug.strip())
    with open(ledger, encoding="utf-8", errors="replace") as f:
        times = sum(1 for line in f if line.strip())
    return {"what": "proposed"} if times == 1 else None


def _skill_approved(args, code):
    return {"what": "approved"} if code == 0 else None


def _loop_note(args, code):
    """Only a learning that a step of a loop saved: the note itself does not say it.

    `learn` refuses a note that is there already, so 0 always means a new one.
    """
    if code != 0 or not os.environ.get("AGENTWARE_STAGE", "").startswith("loop-"):
        return None
    topic = args.topic.strip()
    topic = topic if _SLUG.match(topic) else curation._slugify(topic)
    return {"note": os.path.join(config.resolve_knowledge_dir(), index.LEARNINGS_REL,
                                 topic + ".md")}


#: The command and its subcommand -> the event and its fields.
TABLE = {
    ("recall", None): ("search", _search),
    ("query", None): ("search", _search),
    ("plan", "new"): ("plan-new", _plan_new),
    ("plan", "lint"): ("plan-check", _plan_check),
    ("plan", "claim"): ("loop-start", _loop_start),
    ("skill", "propose"): ("skill", _skill_proposed),
    ("skill", "promote"): ("skill", _skill_approved),
    ("learn", None): ("loop-note", _loop_note),
}


def _chat():
    chat = os.environ.get(_CHAT_KEY, "")
    return {"chat": chat} if _CHAT.fullmatch(chat) else {}


# --- a crash -----------------------------------------------------------------
def _is_crash(exc):
    # NoLock: somebody else is saving. Refused: this command may use no memory, or not that one.
    if isinstance(exc, (SystemExit, KeyboardInterrupt, BrokenPipeError, filelock.NoLock,
                        startrecord.Refused)):
        return False
    # What Windows raises when the reader of a pipe stops early (`… | head -1`).
    return not (isinstance(exc, OSError) and exc.errno == errno.EINVAL
                and exc.filename is None)


def _class_name(kind):
    """The name of a class of Python or memfor; a class of anybody else is `other`."""
    top = kind.__module__.partition(".")[0]
    known = getattr(sys, "stdlib_module_names", None) or _PYTHON
    return kind.__name__ if top == "agentware_lib" or top in known else "other"


def _place(exc):
    """The innermost place in our own code, as module:function."""
    place, step = "other", exc.__traceback__
    while step is not None:
        package, _, module = step.tb_frame.f_globals.get("__name__", "").partition(".")
        if package == "agentware_lib":
            place = "%s:%s" % (module, step.tb_frame.f_code.co_name)
        step = step.tb_next
    return place


# --- one line ----------------------------------------------------------------
def _event(args, code, exc):
    """The line of this run without its time, or None if it does not count."""
    if exc is not None:
        if not _is_crash(exc):
            return None
        return {"e": "crash", "place": _place(exc), "error": _class_name(type(exc))}
    command = args.command
    name, fields_of = TABLE.get(
        (command, getattr(args, "%s_command" % command, None)), (None, None))
    fields = fields_of(args, code) if name else None
    return None if fields is None else dict(e=name, **fields)


def _fingerprint(path, key):
    """The same for every spelling of one path, and useless without the key."""
    path = os.path.normcase(os.path.realpath(path))
    return hmac.new(bytes.fromhex(key), path.encode("utf-8", "surrogatepass"),
                    hashlib.sha256).hexdigest()[:16]


def _memory():
    """Where the memory of this run really lies, or None.

    None: none is set up, or nobody can say which one, for example because config.env
    cannot be read. A crash can have that same cause, and it must not lose its line.
    """
    try:
        kdir = config.resolve_knowledge_dir()
        return os.path.realpath(kdir) if kdir else None
    except Exception:  # noqa: BLE001 - see above
        return None


def _forget_old(day):
    """Delete the files that are too old on `day`, the first line of which is written now. Only
    if there is one of the days before it: else the clock may be wrong, and the next day
    does it."""
    def before(days):
        return (datetime.date.fromisoformat(day) - datetime.timedelta(days=days)).isoformat()

    files = {path: os.path.basename(path)[:10] for path in usageswitch.day_files()}
    if not any(before(SURE_DAYS) <= name < day for name in files.values()):
        return
    for path, name in files.items():
        if name < before(KEEP_DAYS):
            try:
                os.remove(path)
            except OSError:
                pass  # the next day tries again


def _write(event):
    """Add the line to the file of today (UTC). Only inside usageswitch.held()."""
    state = usageswitch.current_state()
    if state is None:
        return
    event = dict(event, **{name: _fingerprint(event[name], state["key"])
                           for name in ("plan", "note") if name in event})
    memory = _memory()
    if memory is not None:
        event = dict(event, memory=_fingerprint(memory, state["key"]))
    now = dates.utc_now_iso()
    path = os.path.join(usageswitch.folder(), now[:10] + ".jsonl")
    try:
        found = os.lstat(path)
        if not stat.S_ISREG(found.st_mode) or found.st_size >= DAY_BYTES:
            return  # full, or a link that leads to a place that is not ours
    except FileNotFoundError:
        _forget_old(now[:10])
    line = (json.dumps(dict(t=now, **event)) + "\n").encode("ascii")
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_APPEND
                 | getattr(os, "O_BINARY", 0), 0o600)
    try:
        os.write(fd, line)
    finally:
        os.close(fd)
    if memory is not None:  # after the line: if this fails, the next line does it
        usageswitch.add_memory(state, event["memory"], memory, max(usagedue.days_of_now()))


def _without_a_yes():
    """This command is not counted. After a no in the person's file nothing of before stays. If
    something else says no while the yes stands, for example a variable, the chat of this
    command lies in the memory all the same: so its days are noted, and never sent.
    """
    state = usageswitch.saved_state()
    if state is None or usageswitch.own_choice() == usageswitch.NO:
        usageconsent.clean_up()
    else:
        memory = _memory()
        usageswitch.add_pause(memory and _fingerprint(memory, state["key"]),
                              usagedue.days_of_now())


def ended(args, code, exc=None):
    """A command ended with `code`, or with the error `exc`. Never raises or prints."""
    # A command that asked for no memory may have none, and a refusal that somebody has
    # swallowed ends it. What the counter is refused is no refusal of the command.
    command = sessionplace.Command.now
    refused = command.refused if command is not None else None
    try:
        if not usageswitch.counting():
            if usageswitch.gate_open():
                _without_a_yes()
            return
        if os.environ.get(TRIAL_KEY):
            return
        event = _event(args, code, exc)
        if event is None:
            return
        due = False
        with usageswitch.held() as ours:
            if ours:
                _write(event)
                due = usagedue.claim()
        if due:
            usagedue.start()
    except Exception:  # noqa: BLE001 - a counter must never change a command
        pass
    finally:
        if command is not None:
            command.refused = refused


_EXPORTS = [
    "DAY_BYTES",
    "KEEP_DAYS",
    "TABLE",
    "TRIAL_KEY",
    "ended",
]
__all__ = list(_EXPORTS)
