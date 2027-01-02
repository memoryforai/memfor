"""agentware_lib.ops.saveserver — the three questions to the server of a memory (layer: ops).

Owns: fetch(), the state of the one branch; branches(), all of them, only to look;
push(), one commit to that branch, and what the answer means.
Does NOT own: whether what stands there may be merged (agentware_lib.ops.savelook);
when something is sent, and how often it is tried (agentware_lib.ops.savesend);
the sentences (agentware_lib.core.say).
Layer deps: ops -> core (say) and ops (gitenv, gitobjects, savebranch, saverundo).
Fan-in: 0 (modules that import this; see catalog/modules.json depended_on_by; regen: python3 tests/_manifest_gen.py --write).

Everything is asked by the full name of the branch, and no setting of the person
decides what goes where: no tags, no mirror, no other branch.
"""

import os
import re

import agentware_lib.core.say as say
import agentware_lib.ops.gitenv as gitenv
import agentware_lib.ops.gitobjects as gitobjects
import agentware_lib.ops.saverundo as saverundo
from agentware_lib.ops.savebranch import HEADS, SERVER

SENT = "sent"
FASTER = "faster"      # the server has moved since we looked
REFUSED = "refused"    # the server says no
HOOK = "hook"          # the hook of this clone before a push says no
NO_ANSWER = "no answer"

_TIME_OVER = 124       # see gitenv.git
_LONGEST = 300         # so many signs of an answer a person reads
_LOOK_SECONDS = 15
# So a server says that another push came in between while it was taking ours. A lock
# file that somebody left there begins with the same words, and is something else.
_CAME_BETWEEN = re.compile(r"cannot lock ref '[^']*': (?:"
                           r"is at [0-9a-f]+ but expected [0-9a-f]+|"
                           r"reference already exists)")


def shown(reason):
    """What a person reads of an answer; it is searched for names as a whole."""
    reason = say.without_login(reason)
    return reason if len(reason) <= _LONGEST else reason[:_LONGEST] + " ..."


def no_answer(done, limit):
    """Why the server has said nothing: a NotYet."""
    if done.returncode == _TIME_OVER and limit:
        return gitenv.NotYet("too slow", n=max(1, int(limit)))
    return gitenv.NotYet(
        "waiting", reason="the server could not be read: " + gitenv.why(done))


# --- looking -----------------------------------------------------------------
def _fetched(clone, *words, front=(), limit=None):
    """git's own FETCH_HEAD stays that of the person: he may be about to merge it."""
    done = saverundo.run(clone, *front, "fetch", "--no-write-fetch-head", *words, limit=limit)
    if done.returncode and b"no-write-fetch-head" in done.stderr:  # a git before 2.29
        done = saverundo.run(clone, *front, "fetch", *words, limit=limit)
    return done


def fetch(clone, note, limit=None):
    """The commit at which this branch of the server stands, None if there is none.

    It goes into memfor's own name for it, and that one keeps a log: a state that
    this clone has seen is never forgotten.
    """
    done = _fetched(
        clone, "-q", "--no-tags", "--no-prune", "--no-recurse-submodules", "--refmap=",
        note["remote"], "+%s:%s" % (note["goal"], SERVER),
        front=("-c", "core.logAllRefUpdates=always"), limit=limit)
    if done.returncode and b"couldn't find remote ref" in done.stderr:
        return None
    if done.returncode:
        raise no_answer(done, limit)
    return gitenv.line(clone.top, "rev-parse", SERVER)


def branches(clone, note, limit=None):
    """({branch of the server: its commit}, the name of its main one or "").

    They are fetched only to look: no branch and no name of git here moves.
    """
    short = min(limit or _LOOK_SECONDS, _LOOK_SECONDS)
    done = gitenv.git(clone.top, "ls-remote", "--symref", note["remote"], ok=False,
                      limit=short)
    if done.returncode:
        raise no_answer(done, short)
    at, main = {}, ""
    for row in os.fsdecode(done.stdout).splitlines():
        value, _, name = row.partition("\t")
        if name.startswith(HEADS):
            at[name[len(HEADS):]] = value
        elif name == "HEAD" and value.startswith("ref: " + HEADS):
            main = value[len("ref: " + HEADS):]
    if at:
        done = _fetched(
            clone, "-q", "--no-tags", "--no-prune", "--no-recurse-submodules",
            "--refmap=", note["remote"], *(HEADS + name for name in at), limit=limit)
        if done.returncode:
            raise no_answer(done, limit)
    return dict(sorted(at.items())), main


# --- sending -----------------------------------------------------------------
def push(clone, note, new, up, limit=None):
    """Send exactly the commit `new`, only while the server still stands at `up`
    -> (one of the words above, the whole reason).

    git's own word for that condition also lets through what does not contain `up`. So
    that is asked first, and there is no other word here that can press a push through.
    """
    if up and not gitobjects.contains(clone.top, new, up):
        raise gitenv.GitError("the merge does not contain the server's state")
    done = gitenv.git(
        clone.top, "-c", "push.followTags=false", "-c", "push.gpgSign=false",
        "-c", "push.recurseSubmodules=no", "-c",
        "remote.%s.mirror=false" % note["remote"], "push", "--porcelain",
        "--force-with-lease=%s:%s" % (note["goal"], up or ""), note["remote"],
        "%s:%s" % (new, note["goal"]), ok=False, limit=limit)
    return _answer(done, limit)


def _others_were_faster(row, server):
    """Whether a refused row only says that the server has moved.

    `[rejected]` is said by git here, before anything goes out. After that only the
    server's own words tell it: the reason in the row is another one in each version of
    git, and in some a lock file left behind has the same as a new branch. What a hook
    of the server declines is a refusal, whatever it prints.
    """
    if "[rejected]" in row:
        return True
    return "hook declined" not in row and bool(_CAME_BETWEEN.search(server + " " + row))


def _answer(done, limit):
    """git's answer has one row for each branch, `!` in front if it was refused. With
    several addresses there is one for each, and one refusal is enough.
    """
    rows = [row for row in done.stdout.decode("utf-8", "replace").splitlines()
            if row[1:2] == "\t"]
    said = [row.strip() for row in done.stderr.decode("utf-8", "replace").splitlines()]
    rows.sort(key=lambda row: not row.startswith("!"))
    if rows and not rows[0].startswith("!"):
        return SENT, ""
    if rows:
        server = " ".join(row[len("remote:"):].strip() for row in said
                          if row.startswith("remote:")).strip()
        return (FASTER if _others_were_faster(rows[0], server) else REFUSED,
                server or rows[0].split("\t")[-1])
    if done.returncode == _TIME_OVER and limit:
        return NO_ANSWER, "no answer within %d seconds" % max(1, int(limit))
    reason = " ".join(row for row in said if not row.startswith("error: failed to push"))
    return (HOOK if done.returncode == 1 else NO_ANSWER,
            reason.strip() or "it gives no reason")


_EXPORTS = [
    "SENT",
    "FASTER",
    "REFUSED",
    "HOOK",
    "NO_ANSWER",
    "shown",
    "no_answer",
    "fetch",
    "branches",
    "push",
]

__all__ = list(_EXPORTS)
