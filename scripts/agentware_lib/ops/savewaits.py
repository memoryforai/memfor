"""agentware_lib.ops.savewaits — what is written and cannot go into git now (layer: ops).

Owns: waiting(), the reason and the files, for the status; and keys_waiting(), the notes
that stay out because they look like a key.
Does NOT own: the save itself (agentware_lib.ops.saver); what a person has open
(agentware_lib.ops.saverundo); the sentences (agentware_lib.core.say).
Layer deps: ops -> ops (gitenv, savebranch, savehidden, savekeys, savelist, saver,
saverundo).
Fan-in: 0 (modules that import this; see catalog/modules.json depended_on_by; regen: python3 tests/_manifest_gen.py --write).

It is asked while a save can be at work: it takes no lock and changes nothing.
"""

import agentware_lib.ops.gitenv as gitenv
import agentware_lib.ops.savebranch as savebranch
import agentware_lib.ops.savehidden as savehidden
import agentware_lib.ops.savekeys as savekeys
import agentware_lib.ops.savelist as savelist
import agentware_lib.ops.saver as saver
import agentware_lib.ops.saverundo as saverundo


def _would_go(clone, job):
    files = savelist.listed(clone, job.area, gitenv.names(
        clone.top, "ls-files", "-z", "--", *clone.mem))[0]
    return sorted(set(files).difference(savehidden.Waits(clone).hold(files)))


def waiting(folder, team, area=None):
    """What is written and cannot go into git now: (gitenv.NotYet, [files]), or None.

    It asks no server, takes no lock and changes nothing. No files: git itself
    gives no answer.
    """
    clone = gitenv.Clone(folder)
    if not clone.known:
        return (gitenv.NotYet("not in git", reason=clone.broken), []) if clone.broken else None
    try:
        bad = _stands_in_the_way(clone)
        if bad is None:
            return None
        files = _would_go(clone, saver._Job(clone, team, area, None))
        return (bad, files) if files else None
    except (gitenv.GitError, OSError) as exc:
        return gitenv.NotYet("not in git", reason=saver.reason_of(exc)), []


def keys_waiting(folder, team, area=None):
    """The notes that stay out because they look like a key -> [(situation, parts)].
    Like waiting(): no server, no lock, no change.
    """
    clone = gitenv.Clone(folder)
    if not clone.known:
        return []
    try:
        files = _would_go(clone, saver._Job(clone, team, area, None))
        return savekeys.look(clone, files).key_notes()
    except (gitenv.GitError, OSError):  # waiting() has told the reason
        return []


def _stands_in_the_way(clone):
    bad = saverundo.stopped(clone)
    if bad:
        return bad
    try:
        saverundo.cut(clone)  # one that can be read is put right by the next save
    except gitenv.NotYet as exc:
        return exc
    kept, opened = savebranch.home(clone).get("branch"), clone.branch()
    if kept == opened or savebranch.larger(clone):
        return None
    return (savebranch.elsewhere(clone, opened, kept) if kept
            else savebranch.unknown(clone))


_EXPORTS = [
    "waiting",
    "keys_waiting",
]

__all__ = list(_EXPORTS)
