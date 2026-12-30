"""agentware_lib.ops.emptymerge — a person's merge that has met memfor's lock of the index (layer: ops).

Owns: ended(), which finds such a merge and closes it; committed(), which takes it out of
the commits of a person who has closed it himself; tell(), the sentence about it; and
begin(), based() and over(), by which the holder of the lock says since when he holds it, to
which commit the person's index belongs, and that he holds it no longer.
Does NOT own: the lock (agentware_lib.ops.saveindex); what a person has open besides
(agentware_lib.ops.saverundo), which nobody here touches.
Layer deps: ops -> ops (gitenv, gitobjects, saverundo).
Fan-in: 0 (modules that import this; see catalog/modules.json depended_on_by; regen: python3 tests/_manifest_gen.py --write).

Nearly every command of git ends at once if it does not get the lock. Not so a merge, and
a pull that merges, of a git before 2.46: it says "Unable to write index", merges nothing, and then writes down
that a merge is open, with the words "fix conflicts and then commit the result". A person
who commits then has told git that he has all of the others' work, and has none of it:
with the next push it is gone for everybody. memfor holds the lock, so memfor closes it.

If memfor is killed with the lock, git tells the person to remove it and to commit. So the
next save looks at the merges that he has made since then.
"""

import os
import time

import agentware_lib.ops.gitenv as gitenv
import agentware_lib.ops.gitobjects as gitobjects
import agentware_lib.ops.saverundo as saverundo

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


def _brings_nothing(top, commit, first=None, *others):
    """Do the `others` have something new that this merge has left out, and is nothing of
    theirs in it? Also true for `merge -s ours`: only for a time in which memfor held the
    lock it is to be taken for an accident. Nor can a clash that he has resolved with
    nothing but his own lines be told from one. Then the next save merges anew, and lays his
    text aside; the other way round theirs would be gone for everybody without a word.
    """
    changed = gitobjects.changed(top, first, commit)
    for other in others:
        begun = gitenv.asked(top, "merge-base", first, other)
        mine = gitobjects.changed(top, begun, first) if begun else {}
        new = {path for path, (old, now) in gitobjects.changed(top, begun, other).items()
               if mine.get(path, (old, old))[1] != now} if begun else ()
        if not new or new.intersection(changed):
            return False
    return bool(others)


def committed(clone, begun, since):
    """Those that a person has closed with a commit after the commit `begun` and the time
    `since`, in nanoseconds, are no merges any more: the commits that are not sent yet are
    made anew without them. What else he has committed stays, word for word, and no file
    changes. A later merge on top of one says that all of the others' work is in it, and
    what the first has left out is not: it becomes an ordinary commit, and the next save
    merges. The index is ours.
    """
    now, new = clone.head(), {}
    if not now:
        return
    said = gitenv.git(clone.top, "rev-list", "--reverse", "--topo-order", "--parents",
                      "--max-age=%d" % (since // 10 ** 9), "HEAD", "--not",
                      *([begun] if begun else []), "--remotes", ok=False)
    # It fails if `begun` is gone from the repository: then nothing is known.
    rows = [] if said.returncode else said.stdout.decode().split("\n")
    for commit, *parents in map(str.split, filter(None, rows)):
        if _brings_nothing(clone.top, commit, *parents):
            first = new.get(parents[0], parents[0])
            new[commit] = (gitobjects.once_more(clone, commit, {}, [first])
                           if gitobjects.changed(clone.top, parents[0], commit) else first)
        elif any(parent in new for parent in parents):
            new[commit] = gitobjects.once_more(
                clone, commit, {}, [new.get(parents[0], parents[0])])
    if now in new:
        saverundo.must(clone, "update-ref", "-m", "memfor save", "HEAD", new[now], now)
        _found.add(clone.own)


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
    "committed",
    "tell",
]

__all__ = list(_EXPORTS)
