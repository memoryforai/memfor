"""agentware_lib.ops.savelists — after news have come: the lists of this computer (layer: ops).

Owns: changed(), the folders whose entries a move has changed; and renew(), which
makes the index and the lists of those folders anew, and the skill list, so that a
colleague's note is found at once.
Does NOT own: how a list is made (agentware_lib.knowledge.index.indexrebuild); the
move (agentware_lib.ops.savemove); the sentences (agentware_lib.core.say).
Layer deps: ops -> core (kblayout), knowledge (index.indexrebuild) and ops (gitobjects, saver, and
inside one function kbpull).
Fan-in: 0 (modules that import this; see catalog/modules.json depended_on_by; regen: python3 tests/_manifest_gen.py --write).

These lists are not in git. They can be made anew at any time, so nothing here ends
a save: what fails is named, and the next one makes them.
"""

import os

import agentware_lib.core.kblayout as kblayout
import agentware_lib.knowledge.index.indexrebuild as indexrebuild
import agentware_lib.ops.gitobjects as gitobjects
import agentware_lib.ops.saver as saver

_SKILLS = "skills"


def changed(clone, before, after):
    """{folder of a team, of `shared/` or of a flat memory: whether a skill is among
    the entries that differ between these two commits}.
    """
    out = {}
    for path in gitobjects.changed(clone.top, before, after):
        inner = clone.inner(path)
        kind = inner.split("/")[0] if inner else None
        if kind in kblayout.KNOWLEDGE_SUBDIRS:
            folder = path[:len(path) - len(inner)]
            out[folder] = out.get(folder, False) or kind == _SKILLS
    return out


def renew(clone, folders):
    """Make the lists of these folders anew -> [(situation, parts)] of what fails.

    A note of a colleague that cannot be read is left out by the rebuild, which names
    it on the error output, and the others are found.
    """
    notes = []
    for folder, skills in sorted(folders.items()):
        here = clone.on_disk(folder).rstrip("/")
        if not os.path.isdir(here):  # the last note of it has gone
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
    "changed",
    "renew",
]

__all__ = list(_EXPORTS)
