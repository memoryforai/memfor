"""agentware_lib.ops.emptymerge — a person's merge that has met memfor's lock of the index (layer: ops).

Owns: ended(), which finds such a merge and closes it; tell(), the sentence about it; and
begin(), based() and over(), by which the holder of the lock says since when he holds it, to
which commit the person's index belongs, and that he holds it no longer.
Does NOT own: the lock (agentware_lib.ops.saveindex); what a person has open besides
(agentware_lib.ops.saverundo), which nobody here touches.
Layer deps: ops -> ops (gitenv, gitobjects).
Fan-in: 0 (modules that import this; see catalog/modules.json depended_on_by; regen: python3 tests/_manifest_gen.py --write).

Nearly every command of git ends at once if it does not get the lock. Not so a merge, and
a pull that merges, of a git before 2.46: it says "Unable to write index", merges nothing, and then writes down
that a merge is open, with the words "fix conflicts and then commit the result". A person
who commits then has told git that he has all of the others' work, and has none of it:
with the next push it is gone for everybody. memfor holds the lock, so memfor closes it.
"""

import os
import time

import agentware_lib.ops.gitenv as gitenv
import agentware_lib.ops.gitobjects as gitobjects

#: How long after the lock is gone git may still write down such a merge.
_AFTER = 2 * 10 ** 9


class _Span:
    """One time in which the lock was held. `since`, `until`: in the numbers of a file's
    time; `base`: the commit to which the person's index belongs.
    """

    def __init__(self, base, since):
        self.base, self.since, self.until = base, since, None


#: {git's folder of a worktree: its last span}, and those of which nobody was told yet.
_spans, _found = {}, set()


def begin(clone, base, since):
    _spans[clone.own] = _Span(base, since)


def based(clone, base):
    _spans[clone.own].base = base


def over(clone):
    span = _spans.get(clone.own)
    if span and span.until is None:
        span.until = time.time_ns()


def _others(clone, base):
    """What the commits that are to be merged have changed. Empty: git knows none."""
    with open(clone.own + "/MERGE_HEAD", encoding="ascii") as f:
        heads = f.read().split()
    out = set()
    for head in heads:
        begun = gitenv.asked(clone.top, "merge-base", base, head)
        out.update(gitobjects.changed(clone.top, begun, head) if begun else ())
    return out


def ended(clone):
    """True if a merge had begun while the lock was held, and nothing of it is in the
    index: it is no longer open now. Any other one stays as it is.
    """
    span = _spans.get(clone.own)
    try:
        at = os.stat(clone.own + "/MERGE_HEAD").st_mtime_ns
        if (not span or not span.base or at < span.since
                or span.until and at > span.until + _AFTER):
            return False
        others = _others(clone, span.base)
    except (OSError, ValueError):  # there is none, or it has just been closed
        return False
    index = clone.own + "/index"  # the person's own, not a copy of it
    if gitenv.names(clone.top, "ls-files", "-u", "-z", index=index):
        return False
    here = gitenv.names(clone.top, "diff", "--cached", "-z", "--name-only", "--no-renames",
                        span.base, index=index)
    if not others or others.intersection(here):
        return False
    if gitenv.git(clone.top, "merge", "--quit", ok=False).returncode:
        return False
    _found.add(clone.own)
    return True


def tell(clone, say):
    """say(situation), once for each such merge. It is the last look, too."""
    ended(clone)
    if clone.own in _found:
        _found.discard(clone.own)
        say("nothing merged")


_EXPORTS = [
    "begin",
    "based",
    "over",
    "ended",
    "tell",
]

__all__ = list(_EXPORTS)
