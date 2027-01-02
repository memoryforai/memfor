"""agentware_lib.ops.savelists — after news have come: the lists of this computer (layer: ops).

Owns: touched(), the folders whose entries are among some files; and renew(), which
makes the index and the lists of those folders anew, and the skill list, so that a
colleague's note is found at once.
Does NOT own: how a list is made (agentware_lib.knowledge.index.indexrebuild); the
move (agentware_lib.ops.savemove); the sentences (agentware_lib.core.say).
Layer deps: ops -> core (config.sessionplace, kblayout, startrecord), knowledge
(index.indexlock, index.indexrebuild) and ops (gitenv, saver, and inside one function kbpull).
Fan-in: 0 (modules that import this; see catalog/modules.json depended_on_by; regen: python3 tests/_manifest_gen.py --write).

These lists are not in git. They can be made anew at any time, so nothing here ends
a save: what fails is named, and the next one makes them.
"""

import contextlib
import os

import agentware_lib.core.config.sessionplace as sessionplace
import agentware_lib.core.kblayout as kblayout
import agentware_lib.core.startrecord as startrecord
import agentware_lib.knowledge.index.indexlock as indexlock
import agentware_lib.knowledge.index.indexrebuild as indexrebuild
import agentware_lib.ops.gitenv as gitenv
import agentware_lib.ops.saver as saver

_SKILLS = "skills"


def touched(clone, files):
    """{folder of a team, of `shared/` or of a flat memory: whether a skill is among
    those of `files` that are entries}.
    """
    out = {}
    for path in files:
        inner = clone.inner(path)
        kind = inner.split("/")[0] if inner else None
        if kind in kblayout.KNOWLEDGE_SUBDIRS:
            folder = path[:len(path) - len(inner)]
            out[folder] = out.get(folder, False) or kind == _SKILLS
    return out


def _is_closed(here):
    """A chat is locked to its memory: it reads no note of another team, not even for
    a list."""
    try:
        sessionplace.may_read(here)
    except startrecord.Refused:
        return True
    return False


def _made_by_its_own(clone, folder):
    """The list of another team goes, and whoever opens that memory next makes it anew
    (indexread.load_index). One that lies in git came with the news."""
    name = folder + kblayout.INDEX_REL
    with indexlock.lock_for_git(clone.on_disk(folder)):
        if not gitenv.names(clone.top, "ls-files", "-z", "--", name):
            with contextlib.suppress(FileNotFoundError):
                os.unlink(clone.on_disk(name))


def renew(clone, folders):
    """Make the lists of these folders anew -> [(situation, parts)] of what fails.

    A note of a colleague that cannot be read is left out by the rebuild, which names
    it on the error output, and the others are found. A folder that git has emptied,
    for the team has another name now, gets none: a new `.gitignore` there would lie in
    the way of all news as soon as somebody uses the old name again.
    """
    notes = []
    for folder, skills in sorted(folders.items()):
        here = clone.on_disk(folder).rstrip("/")
        if not os.path.isdir(here) or folder and gitenv.asked(
                clone.top, "rev-parse", "--verify", "--quiet",
                "HEAD:" + folder.rstrip("/")) is None:  # the last note of it has gone
            continue
        if _is_closed(here):
            _made_by_its_own(clone, folder)
            continue
        try:
            errors = indexrebuild.rebuild_kb(here)[2]
        except Exception as exc:  # whatever it is, the notes themselves are here
            errors = [saver.reason_of(exc)]
        if errors:
            notes.append(("lists fail", dict(path=folder or ".", reason=errors[0])))
        elif skills:
            # In here, because the words of kb-git call the sender.
            import agentware_lib.ops.kbpull as kbpull
            kbpull._skill_reconcile_after_pull(here)
    return notes


_EXPORTS = [
    "touched",
    "renew",
]

__all__ = list(_EXPORTS)
