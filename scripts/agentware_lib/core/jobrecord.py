"""agentware_lib.core.jobrecord — a record for a child with another memory or engine (layer: core).

Owns: for_job() and job(), the variables and the start record (KIND=job) of a program
that this one starts on purpose with another memory, or with another copy of memfor;
made() and is_made(), the folders in which this process has made a memory itself;
for_tests(), the variables of our own test suite, which belongs to no session;
OF_A_CHAT, the variables of a chat that such a child does not get.
Does NOT own: the record and its file (core.startrecord); the checks that the child
meets (core.mayuse); which places start such children (each its own).
Layer deps: core -> core only (paths, startrecord, teamid).
Fan-in: 0 (modules that import this; see catalog/modules.json depended_on_by; regen: python3 tests/_manifest_gen.py --write).

A session is locked to one memory and one engine, and so is all that it starts. A lane
with its own working folder, the update that tries a new engine, and the gate that asks
the last commit need something else. They get a record of their own, and only for the
session's memory or for one that this very process has made: nothing that a variable, an
option or a file says can add one.
"""

import contextlib
import os
import tempfile

import agentware_lib.core.paths as paths
import agentware_lib.core.startrecord as startrecord
import agentware_lib.core.teamid as teamid

#: What a chat sets for the programs in it; a job is no part of that chat.
OF_A_CHAT = ("CLAUDE_CODE_SESSION_ID", "CODEX_THREAD_ID", "MEMFOR_TEAM", "MEMFOR_REPO",
             "MEMFOR_HARNESS")
_POINTER = "AGENTWARE_KNOWLEDGE_DIR"
_made = set()


def made(folder):
    """This process has made `folder`, for a memory in it."""
    _made.add(os.path.realpath(folder))


def is_made(folder):
    """Does `folder` lie in one that this process has made?"""
    place = os.path.realpath(folder)
    return any(place == one or place.startswith(one + os.sep) for one in _made)


def for_job(environ, memory=None, engine=None):
    """(variables, record) for a child that needs another memory or engine on purpose.

    `environ`: what the child would get. `memory` None: the one it would find anyway.
    `engine`: the copy of memfor that the child runs; a folder without one means this.
    Outside a session only AGENTWARE_KNOWLEDGE_DIR is set, as ever, and there is no
    record. Inside, another memory than the session's own has to be a made() one, or it
    is Refused. Whoever gets a record gives it to forget() when the child has ended.
    """
    environ = dict(environ)
    above = startrecord.may_use(None, False)
    if above is None:
        if memory:
            environ[_POINTER] = memory
            if environ.pop(startrecord.VARIABLE, None):
                _drop_chat(environ)  # it ended, and the pointer would not count beside it
        return environ, None
    place = _own_or_made(above, memory)
    if engine is None or not os.path.isfile(os.path.join(engine, "scripts", "agentware")):
        engine = paths.REPO_ROOT
    engine = os.path.realpath(engine)
    if place == (above["REPO"], above["MEMORY"]) \
            and engine == os.path.realpath(above["ENGINE"]):
        environ.update(startrecord.handover(above))
        return environ, None
    record = _write(above, place, engine)
    _drop_chat(environ)
    environ.update(startrecord.handover(record))
    return environ, record


def _write(above, place, engine):
    """The record of the job: that of its session but for the place and the engine. git
    gets what the shell of the start had, not what this program got."""
    calling = {name[len("GIT_PASS_"):]: value for name, value in above.items()
               if name.startswith("GIT_PASS_")}
    return startrecord.write(
        dict({name: above[name] for name in startrecord.GIVEN}, KIND="job", REPO=place[0],
             MEMORY=place[1], ENGINE=engine, PARENT=above["ID"]),
        environ=dict(calling, PATH=above["GIT_PATH"]))


def _drop_chat(environ):
    for name in OF_A_CHAT:
        environ.pop(name, None)


def _own_or_made(above, memory):
    """(repository, memory). A second working folder of a repository holds the team
    where the first one has it."""
    own = above["REPO"], above["MEMORY"]
    if memory is None or os.path.realpath(memory) == os.path.realpath(own[1]):
        return own
    root = os.path.realpath(memory)
    if root in _made:
        inside = os.path.join(root, os.path.relpath(own[1], own[0]))
        if teamid.read(inside) == above["TEAM_ID"]:
            return root, inside
    raise startrecord.Refused("other memory", path=memory)


def forget(record):
    """The child of for_job() has ended. `record` may be None: it had none."""
    if record:
        startrecord.forget(record)


@contextlib.contextmanager
def job(environ, memory=None, engine=None):
    """for_job() for a child that has ended when the block does: its variables."""
    environ, record = for_job(environ, memory, engine)
    try:
        yield environ
    finally:
        forget(record)


@contextlib.contextmanager
def for_tests(environ):
    """The variables for our own tests. They make memories of their own, so in a session
    each of them would be refused, and the measured reliability would be nil. There they
    get an empty home, in which nobody has started or set up anything, and no variable
    of ours. Outside a session nothing changes.
    """
    if not environ.get(startrecord.VARIABLE, "").strip(startrecord.SPACE):
        yield dict(environ)
        return
    with tempfile.TemporaryDirectory(prefix="aw-tests-", ignore_cleanup_errors=True) as home:
        with open(os.path.join(home, ".gitconfig"), "w", encoding="utf-8", newline="\n") as f:
            f.write("[user]\n\tname = memfor tests\n\temail = tests@example.invalid\n")
        ours = ("MEMFOR_", "AGENTWARE_")
        kept = {name: value for name, value in environ.items()
                if name not in OF_A_CHAT + ("CLAUDECODE",)
                and (not name.startswith(ours) or name == "AGENTWARE_NESTED_UNITTEST")}
        yield dict(kept, HOME=home, USERPROFILE=home)


_EXPORTS = [
    "OF_A_CHAT",
    "made",
    "is_made",
    "for_job",
    "forget",
    "job",
    "for_tests",
]

__all__ = list(_EXPORTS)
