"""agentware_lib.ops.metrics.usagemessage — what a daily message may hold (layer: ops).

Owns: the closed form of the daily message, with every key, every word and the limit of every
number; allowed(), which says whether a message has exactly this form and is small enough;
which places in our source and which classes of errors exist; with_known_names(), which puts
`other` for those that an update took away.
Does NOT own: working out a day (the sibling usageday); the id of a memory (the sibling
usageswitch); making the message and deciding when it goes; sending, for which this package
has no code at all; the words of the other parts (their modules have them, here they are only
put together).
Layer deps: ops -> core (paths), DOWNWARD; ops.fleet, ops.reviewschema and the siblings
metricspricing, usagecards, usagechats, usageday, usagefailures, usageloops and usagenotes,
same layer.
Fan-in: 1 (modules that import this; see catalog/modules.json depended_on_by; regen: python3 tests/_manifest_gen.py --write).

WHAT IS NOT IN THE FORM DOES NOT LEAVE. One thing that is not in it, and the whole message is
refused, not repaired: nobody can say what else is wrong with it. So a new number of the
summary needs a place here, or no day is sent any more; a test compares the two.

It loads all parts of the summary, so the counter (usagecount, usagedue) does not import it.
"""

import ast
import builtins
import collections
import datetime
import functools
import json
import os
import re
import uuid

import agentware_lib.core.paths as paths
import agentware_lib.ops.fleet as fleet
import agentware_lib.ops.metrics.metricspricing as metricspricing
import agentware_lib.ops.metrics.usagecards as usagecards
import agentware_lib.ops.metrics.usagechats as usagechats
import agentware_lib.ops.metrics.usageday as usageday
import agentware_lib.ops.metrics.usagefailures as usagefailures
import agentware_lib.ops.metrics.usageloops as usageloops
import agentware_lib.ops.metrics.usagenotes as usagenotes
import agentware_lib.ops.reviewschema as reviewschema

#: The most bytes of a message, written as JSON the way the sender writes it.
MOST_BYTES = 32 * 1024

OTHER = usagechats.OTHER

# --- how a form is written ---------------------------------------------------
# A number is the limit of a whole number from 0 on, a frozenset the words that are allowed,
# a dict a part whose fields can all be missing, a tuple several forms of which one has to
# fit, and a function says itself whether a value is right.
#: A part whose fields `needed` have to be there.
_Fields = collections.namedtuple("_Fields", "needed more")
#: {one of `words`: a value of `form`}.
_Table = collections.namedtuple("_Table", "words form")
#: At most `most` values of `form`.
_List = collections.namedtuple("_List", "most form")


def _part_fits(form, part):
    """Has the dict `part` exactly this `form`, a _Table, _Fields or a dict?"""
    if isinstance(form, _Table):
        return all(_fits(form.words, name) and _fits(form.form, found)
                   for name, found in part.items())
    if isinstance(form, _Fields):
        return form.needed.keys() <= part.keys() and _part_fits(
            {**form.needed, **form.more}, part)
    return all(name in form and _fits(form[name], found) for name, found in part.items())


def _fits(form, value):
    """Has `value` exactly this `form`? True is no number, and 1.0 neither."""
    kind = type(value)
    if callable(form):
        return form(value)
    if isinstance(form, int):
        return kind is int and 0 <= value <= form
    if isinstance(form, frozenset):
        return kind is str and value in form
    if isinstance(form, _List):
        return kind is list and len(value) <= form.most and all(
            _fits(form.form, found) for found in value)
    if isinstance(form, (dict, _Table, _Fields)):
        return kind is dict and _part_fits(form, value)
    return any(_fits(one, value) for one in form)


def _words(*words):
    return frozenset(words)


# --- our own source ----------------------------------------------------------
_NAMED = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
_INNER = {ast.Lambda: "<lambda>", ast.GeneratorExp: "<genexpr>", ast.ListComp: "<listcomp>",
          ast.DictComp: "<dictcomp>", ast.SetComp: "<setcomp>"}


def _names_in(package):
    """({module:function}, {class}) of the source in the folder `package`, named the way a
    crash names them. A module can be a package itself: its `__init__.py`."""
    found, classes = set(), set()
    for folder, _folders, files in os.walk(package):
        for file in files:
            path = os.path.join(folder, file)
            parts = os.path.relpath(path, package)[:-len(".py")].split(os.sep)
            module = ".".join(parts[:-1] if parts[-1] == "__init__" else parts)
            if not file.endswith(".py") or not module:
                continue
            try:
                with open(path, encoding="utf-8") as f:
                    tree = ast.parse(f.read())
            except (OSError, ValueError, SyntaxError):
                continue
            names = {"<module>"}
            for node in ast.walk(tree):
                if isinstance(node, ast.ClassDef):
                    classes.add(node.name)
                if isinstance(node, _NAMED):
                    names.add(node.name)
                elif type(node) in _INNER:
                    names.add(_INNER[type(node)])
            found.update("%s:%s" % (module, name) for name in names)
    return found, classes


@functools.lru_cache(maxsize=None)
def _ours():
    """What _names_in() says of our package. Read once, and only if there was a crash."""
    return _names_in(os.path.join(paths.REPO_ROOT, "scripts", "agentware_lib"))


#: The classes of errors in Python's own modules, those of usagecount._PYTHON. A crash has
#: the name of the class without its module, so they cannot be looked up. What is missing
#: here becomes `other`.
_PYTHON_ERRORS = frozenset(
    kind.__name__ for kind in vars(builtins).values()
    if isinstance(kind, type) and issubclass(kind, BaseException)) | _words(
        "ArgumentError", "ArgumentTypeError", "BadStatusLine", "BadZipFile", "BrokenExecutor",
        "BrokenProcessPool", "BrokenThreadPool", "CalledProcessError", "CancelledError",
        "CannotSendHeader", "CannotSendRequest", "CompressionError", "ContentTooShortError",
        "DataError", "DatabaseError", "DuplicateOptionError", "DuplicateSectionError", "Empty",
        "Error", "ExecError", "ExpatError", "ExtractError", "Full", "HTTPError",
        "HTTPException", "HeaderError", "HeaderParseError", "Incomplete", "IncompleteRead",
        "IncompleteReadError", "IntegrityError", "InterfaceError", "InternalError",
        "InterpolationError", "InvalidStateError", "InvalidURL", "JSONDecodeError",
        "LargeZipFile", "LimitOverrunError", "LineTooLong", "MessageError",
        "MessageParseError", "MissingSectionHeaderError", "NoOptionError", "NoSectionError",
        "NotConnected", "NotSupportedError", "OperationalError", "ParseError", "ParsingError",
        "PatternError", "ProgrammingError", "QueueEmpty", "QueueFull", "ReadError",
        "RegistryError", "RemoteDisconnected", "ResponseNotReady", "SSLCertVerificationError",
        "SSLEOFError", "SSLError", "SSLSyscallError", "SSLWantReadError", "SSLWantWriteError",
        "SSLZeroReturnError", "SameFileError", "SpecialFileError", "StreamError",
        "SubprocessError", "TarError", "TimeoutExpired", "URLError", "error", "gaierror",
        "herror", "timeout")


def _is_place(value):
    return type(value) is str and (value == OTHER or value in _ours()[0])


def _is_error(value):
    return type(value) is str and (
        value == OTHER or value in _PYTHON_ERRORS or value in _ours()[1])


# --- single values -----------------------------------------------------------
_DAY = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
#: A release, a test version, a commit of the public main branch, or one of two words.
_VERSION = re.compile(r"[0-9]{1,5}(?:\.[0-9]{1,5}){2}(?:-[0-9]{1,8})?|main@[0-9a-f]{7,12}"
                      r"|changed|unknown")


def _is_day(value):
    if type(value) is not str or not _DAY.fullmatch(value):
        return False
    try:
        datetime.date.fromisoformat(value)
    except ValueError:
        return False
    return True


def _is_id(value):
    """Only what uuid4() gives: other ids can hold the address of the PC or a time."""
    try:
        return type(value) is str and str(uuid.UUID(value)) == value and (
            uuid.UUID(value).version == 4)
    except ValueError:
        return False


def _is_version(value):
    return type(value) is str and _VERSION.fullmatch(value) is not None


def _are_harnesses(value):
    return (_fits(_List(2, _words("claude", "codex")), value)
            and len(set(value)) == len(value))


# --- the form ----------------------------------------------------------------
#: More than a day of anybody can have. Such a number is damaged.
_TIMES, _MINUTES, _START_TEXT, _TOKENS = 10 ** 6, 10 ** 6, 10 ** 7, 10 ** 12
_LAST_EXIT_CODE = 255

_MODELS = frozenset(metricspricing._DEFAULT_PRICES) - {"default"} | {
    OTHER, usageloops.UNKNOWN}
_ENDS = frozenset(map(usageloops._outcome, fleet.LOOP_OUTCOME_ENUM)) | {
    usageloops.INTERRUPTED, OTHER}
_TOOLS = frozenset(usagefailures._TOOLS.values()) | {"mcp", OTHER}
_KINDS = frozenset(kind for kind, _begins, _example in usagefailures.KINDS) | {OTHER}

_SPAN = {"count": _TIMES, "total": _MINUTES, "longest": _MINUTES}
_SIZE = {"count": _TIMES, "middle": _START_TEXT}
_USED = (_words(usageloops.NO_TOKENS),
         {"new": _TOKENS, "cached": _TOKENS, "written": _TOKENS})
_DONE = {"done": _TIMES, "firstTry": _TIMES, "tokens": _USED}

_CARD = _Fields(
    {"outcome": _ENDS - {"completed"},
     "part": _words("start", "before", "tasks", "after", "review"),
     "tries": _TIMES, "emptySteps": _TIMES},
    {"openTasks": _TIMES, "tool": _TOOLS, "kind": _KINDS,
     "exitCode": (_LAST_EXIT_CODE, _words(OTHER)),
     "program": frozenset(usagecards.PROGRAMS) | {OTHER}, "model": _MODELS})

_MESSAGE = _Fields({
    "schema": lambda value: type(value) is int and value == 1,
    "type": _words("daily"),
    "id": _is_id,
    "day": _is_day,
    "complete": lambda value: value is True,
    "client": _Fields({
        "version": _is_version,
        "platform": _words("windows", "mac", "linux", "wsl", OTHER),
        "architecture": _words("x64", "arm64", OTHER),
        "harness": _are_harnesses}, {}),
}, {
    "team": _words("1", "2-5", "6-20", "21+"),
    "memory": {
        "searches": _TIMES, "chats": _TIMES, "chatsWithSearch": _TIMES,
        "chatsWithOpenedNote": _TIMES, "notesReused": _TIMES, "emptySearches": _TIMES,
        "notesSaved": _Table(
            _words("preference", OTHER, *usageday._KINDS.values()), _TIMES),
        "stepNotes": _Table(_MODELS, _Table(
            _words("opened", "shown", "searched", "none"),
            {"tries": _TIMES, "finished": _TIMES}))},
    "plans": {
        "made": _TIMES, "minutes": _SPAN, "tasks": _TIMES, "failedChecks": _TIMES,
        "tasksAddedMidway": _TIMES,
        "ended": _Table(_words(
            "finished", "stopped", "dropped", "withoutLoop", "neverStarted"), _TIMES)},
    "loops": {
        "started": _TIMES, "ended": _Table(_ENDS, _TIMES), "minutes": _SPAN,
        "taskMinutes": _SPAN,
        "partMinutes": _Table(_words("before", "tasks", "after", "review"), _MINUTES),
        "emptySteps": _TIMES, "selfRepairs": _TIMES, "reviewRounds": _TIMES,
        "reviewsIncomplete": _TIMES,
        "reviewFindings": _Table(
            _words(OTHER, *reviewschema.REVIEW_DIMENSION_KEYS),
            _Table(_words(OTHER, *reviewschema.REVIEW_SEVERITIES), _TIMES))},
    "models": _Table(_MODELS, dict(_DONE, failedTries=_TIMES)),
    "aroundTasks": {"tokens": _USED, "minutes": _MINUTES},
    "unfinished": {"tokens": _USED},
    "startText": {"chats": _SIZE, "steps": _SIZE},
    "failures": {
        "total": _TIMES, "refused": _TIMES, "repeated": _TIMES,
        "actions": _Table(_TOOLS, _Table(_KINDS, _TIMES)),
        "after": _Table(_words("note", "web", "same", OTHER, "none"), _TIMES),
        "stoppedBy": _Table(_words(OTHER, *usagefailures.STOPS.values()), _TIMES),
        "crashes": _List(MOST_BYTES, _Fields(  # only the size is their limit
            {"place": _is_place, "error": _is_error, "count": _TIMES}, {}))},
    "skills": {
        "used": _Table(usagenotes.SHIPPED | {usagenotes.OWN}, _TIMES),
        "new": _Table(_words("proposed", "approved"), _TIMES),
        "tasksWith": _DONE, "tasksWithout": _DONE,
        "loopLearnings": _TIMES, "loopLearningsOpened": _TIMES},
    "failedLoops": _List(usagecards.MOST, _CARD),
    "failedLoopsLeftOut": _TIMES,
})


# --- the check ---------------------------------------------------------------
def allowed(message):
    """May this message leave the PC? Only if every key, word and number of it is in the
    form and it is not larger than MOST_BYTES. Says no more than yes or no: what is wrong
    may be private."""
    return _fits(_MESSAGE, message) and len(
        json.dumps(message, sort_keys=True).encode("utf-8")) <= MOST_BYTES


def with_known_names(summary):
    """`summary` with `other` for each place and class of a crash that this version does not
    know. A crash is counted with the names of that day, and one that an update took away
    would cost the whole day. The `summary` itself stays as it is."""
    crashes = summary.get("failures", {}).get("crashes")
    if not crashes:
        return summary
    times = collections.Counter()
    for crash in crashes:
        times[(crash["place"] if _is_place(crash["place"]) else OTHER,
               crash["error"] if _is_error(crash["error"]) else OTHER)] += crash["count"]
    known = [{"place": place, "error": error, "count": count} for (place, error), count
             in sorted(times.items(), key=lambda item: (-item[1], item[0]))]
    return dict(summary, failures=dict(summary["failures"], crashes=known))


_EXPORTS = [
    "MOST_BYTES",
    "allowed",
    "with_known_names",
]
__all__ = list(_EXPORTS)
