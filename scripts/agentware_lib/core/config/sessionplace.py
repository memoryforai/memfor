"""agentware_lib.core.config.sessionplace — the memory of this very program (layer: core).

Owns: place(), what every lookup of the engine asks before it looks where it looked
before: the memory, repository, team and name of the session, or those that hold in a
plain terminal; and Command, which says for the time of one command what it is, so that
one command gets one answer and a refusal that nobody handled is still a refusal;
meaning(), for a part that says itself which memory it means;
may_write(), asked under the lock of a memory; may_read() and may_open(), for a place that
a line, the index or a link names; for_shell(), for `scripts/aw-knowledge-dir`.
Does NOT own: the order that decides (agentware_lib.core.config.whichteam); the checks
of a session (agentware_lib.core.mayuse); today's lookup (agentware_lib.core.config.
configresolve and .orgresolve, which call place()).
Layer deps: core -> core only (config, config.mysettings, config.whichteam, jobrecord,
kblayout, linkedpath, mayuse, orgkeys, saystart, startrecord).
Fan-in: 0 (modules that import this; see catalog/modules.json depended_on_by; regen: python3 tests/_manifest_gen.py --write).

Where nobody has typed `memfor setup` and no start is involved, place() says None, and
the lookup is the one of before. Many parts of the engine catch every error around a
lookup and go on without a memory. A refusal must not end like that, so it is kept here
until the command has ended.
"""

import collections
import os
import sys
import time

import agentware_lib.core.config as config
import agentware_lib.core.config.mysettings as mysettings
import agentware_lib.core.config.whichteam as whichteam
import agentware_lib.core.jobrecord as jobrecord
import agentware_lib.core.kblayout as kblayout
import agentware_lib.core.linkedpath as linkedpath
import agentware_lib.core.mayuse as mayuse
import agentware_lib.core.orgkeys as orgkeys
import agentware_lib.core.saystart as saystart
import agentware_lib.core.startrecord as startrecord

#: Each may be None: a memory of the old kind has no repository and no team, and a
#: command that makes the first memory has none at all. `team_id`: only in a session;
#: its logs go to the private files of that team.
Place = collections.namedtuple("Place", "memory root team me team_id", defaults=(None,))
NOWHERE = Place(None, None, None, None)

#: One command asks up to a hundred times. An answer counts for so many seconds, so
#: that a program that runs for hours does not go on with an old one.
KEEP_SECONDS = 2

_CHOOSING = ("MEMFOR_TEAM", "MEMFOR_REPO")
#: The answer depends on these, and on the settings.
_NAMES = (startrecord.VARIABLE, "MEMFOR_HARNESS", "HOME", "USERPROFILE", config.CONFIG_KEY,
          orgkeys.ORG_ROOT_KEY, orgkeys.ORG_TEAM_KEY, config.USER_HANDLE_KEY,
          "AGENTWARE_CONFIG_HOME", "AGENTWARE_ORIGIN", "CLAUDECODE",
          "CLAUDE_CODE_SESSION_ID", "CODEX_THREAD_ID") + _CHOOSING
#: What a command that makes a memory may meet: there is none yet, or none is chosen.
_NONE_YET = ("nothing set up", "nothing set up, no terminal", "which team", "default gone")


_ASKED = object()


class Command:
    """What this process is doing, for the time of a `with` block. `line`: the words as
    typed, for the suggestions. `makes`: it may go on where there is no memory yet.
    `writes`: it writes into the memory, so the lock of the memory asks for that.
    `means`: see meaning().
    """

    now = None

    def __init__(self, line=("agentware",), makes=False, writes=True, means=_ASKED):
        self.line, self.makes, self.writes = tuple(line), makes, writes
        self.means = means
        self.refused = None    # the last refusal of place()
        self._known = {}

    def __enter__(self):
        self._before, Command.now = Command.now, self
        return self

    def __exit__(self, *_):
        Command.now = self._before

    def place(self):
        if self.means is not _ASKED:
            return self.means
        key = _state()
        said, at = self._known.get(key, (None, None))
        if at is not None and time.monotonic() - at < KEEP_SECONDS:
            return said
        try:
            said = _ask(self.line, self.makes)
        except startrecord.Refused as refused:
            self.refused = self.told(refused)
            raise
        self._known = {key: (said, time.monotonic())}
        return said

    def known(self):
        """The last answer, however old, where nothing it depends on looks different: which
        memory this command is about, and not whether it is still in order."""
        said, at = self._known.get(_state(), (None, None))
        return self.place() if at is None else said

    def told(self, refused):
        """The refusal, whose last words are about what the person has asked for."""
        if self.writes and refused.doing == saystart.READ:
            refused.doing = saystart.SAVE
        return refused


def meaning(place_):
    """A `with` block in which every lookup answers `place_`, whatever the session, the
    variables and the settings say; None: as before there were settings. For `memfor setup`,
    which has to work where they name nothing or something that is gone, and for whoever
    makes a memory: the old answer would lead into another one."""
    return Command(means=place_)


def _said(name):
    return os.environ.get(name, "").strip(startrecord.SPACE)


def _state():
    """What an answer depends on, as far as it can be seen without asking anew."""
    try:
        about = os.stat(mysettings.path())
        about = about.st_mtime_ns, about.st_size, about.st_ino
    except OSError:
        about = None
    return (tuple(map(os.environ.get, _NAMES)), tuple(config.CONFIG_PATHS),
            linkedpath.here(), os.getpid(), about)


def place():
    """The Place that holds for this program, or None: the lookup of before decides.

    Refused if a session binds it and something does not fit, or if a word is missing.
    """
    return (Command.now or Command(writes=False)).place()


def _ask(line, makes):
    if not (any(map(_said, (startrecord.VARIABLE,) + _CHOOSING))
            or mysettings.is_there()):
        mayuse.not_lost()
        return None
    if makes and not _said(startrecord.VARIABLE) and _said(orgkeys.ORG_ROOT_KEY) \
            and not _said(orgkeys.ORG_TEAM_KEY):
        mayuse.not_lost()
        return None  # `agentware --repo work team create ops`: that team is not there yet
    record = startrecord.may_use(None, False)
    if record is not None:
        return Place(record["MEMORY"], record["REPO"], os.path.basename(record["MEMORY"]),
                     record["ME"], record["TEAM_ID"])
    try:
        choice = whichteam.decide(whichteam.READ, line=line, makes=makes)
    except startrecord.Refused as refused:
        if makes and refused.situation in _NONE_YET:
            return NOWHERE
        raise
    if choice.way == "team":
        return Place(choice.memory, choice.root, os.path.basename(choice.memory), choice.me)
    return Place(choice.memory, None, None, None) if choice.way == "flat" else None


def may_write(folder):
    """For whoever holds the lock in `folder`: Refused if this session may not change it
    now. Not every such folder is a memory (the member list of a repository has its lock
    beside config.env), so it is asked as a source: anywhere but in another memory. A
    command that only reads may bring its own lists up to date."""
    if _said(startrecord.VARIABLE) and not jobrecord.is_made(folder):
        writes = Command.now is None or Command.now.writes
        startrecord.may_use(None, writes, source=folder)


def may_read(path):
    """For a file or folder that somebody has named: Refused if it lies in another memory
    than the one of this session, and in a program that has lost its session."""
    try:
        if _said(startrecord.VARIABLE):
            startrecord.may_use(None, False, source=path)
        else:
            mayuse.not_lost()
    except startrecord.Refused as refused:
        if Command.now is not None:
            Command.now.told(refused)
        raise


def may_open(path):
    """For a note that the index names or a walk has found, and for a folder that a walk
    leaves out because it is a link: a row with `..`, or a link, may lead out of the
    memory, and then the answer is a refusal, never a shorter list. Asked for every note,
    so one that lies in the memory of this session costs almost nothing, and nothing at
    all without a session. It asks nothing anew about that memory: a command that has
    written its note reads it, and goes on where somebody has renamed the team meanwhile."""
    if not _said(startrecord.VARIABLE):
        return
    mine = (Command.now or Command(writes=False)).known()
    if mine is not None and mine.team_id:
        real, memory = linkedpath.real(path), linkedpath.real(mine.memory)
        if not real.startswith(memory + os.sep):
            may_read(path)


def answered():
    """For a program that answers many questions: a refusal was the answer to one of
    them, and the command goes on."""
    if Command.now is not None:
        Command.now.refused = None


def for_shell(logs=False):
    """The memory for `scripts/aw-knowledge-dir`, on standard output, and with `logs` a
    second line, where its logs go; the exit code is 0, 3 if there is none, or that of a
    refusal, which goes to standard error."""
    try:
        memory = config.resolve_knowledge_dir()
        lines = [memory or ""] + ([kblayout.logs_dir(memory)] if logs and memory else [])
    except startrecord.Refused as refused:
        sys.stderr.buffer.write(("%s\n" % refused).encode("utf-8", "replace"))
        return refused.code
    sys.stdout.buffer.write(os.fsencode("\n".join(lines)))
    return 0 if memory else 3


_EXPORTS = [
    "Place",
    "Command",
    "meaning",
    "place",
    "may_write",
    "may_read",
    "may_open",
    "answered",
    "for_shell",
]

__all__ = list(_EXPORTS)
