"""agentware_lib.ops.saveagain — my unsent commits made again as one (layer: ops).

Owns: without(), the same without some files, when the server, a hook or a lock says
no to them; as_one(), all that is not on the server as one commit with the last
texts, so that what was in between never goes out; named(), the files that a refusal
names, with those that have to stay for the others (old_names()).
Does NOT own: the answer of the server (agentware_lib.ops.saveserver); when it is
tried again (agentware_lib.ops.savesend); the sentences (agentware_lib.core.say).
Layer deps: ops -> ops (gitenv, gitobjects, hookadds, savebranch, saveindex, savekeys, savelook,
saver, saverundo, saveserver).
Fan-in: 0 (modules that import this; see catalog/modules.json depended_on_by; regen: python3 tests/_manifest_gen.py --write).

The folder is never touched: what does not go out stays there as it is. A commit
that a person has made is never made again by itself, only by `--as-one`.
"""

import os
import re

import agentware_lib.ops.gitenv as gitenv
import agentware_lib.ops.gitobjects as gitobjects
import agentware_lib.ops.hookadds as hookadds
import agentware_lib.ops.savebranch as savebranch
import agentware_lib.ops.saveindex as saveindex
import agentware_lib.ops.savekeys as savekeys
import agentware_lib.ops.savelook as savelook
import agentware_lib.ops.saver as saver
import agentware_lib.ops.saverundo as saverundo
import agentware_lib.ops.saveserver as saveserver
from agentware_lib.ops.gitenv import NotYet

TITLE = "memfor save"


def _quoted(name):
    """This name as git prints it if it has a sign that is not plain ASCII."""
    return "".join(chr(sign) if 32 <= sign < 127 and sign not in b'"\\'
                   else "\\%03o" % sign for sign in os.fsencode(name))


def named(clone, base, ours, reason):
    """The files of mine that this answer names -> {file: the old names that have to
    stay for the others, because it holds their text}.

    The whole answer is searched: GitHub names the file below a heading and a link. A
    hook that lists files with git gets them quoted.
    """
    changed = gitobjects.changed(clone.top, base, ours)
    hit = []
    for path, (_old, now) in changed.items():
        names = {path, clone.inner(path)} - {None}
        if now and any(re.search(r"(?<![\w/.-])%s(?![\w/-])" % re.escape(form), reason)
                       for name in names for form in {name, _quoted(name)}):
            hit.append(path)
    return old_names(clone, base, ours, hit)


def old_names(clone, base, ours, hit):
    """{file of `hit`: the names under which the others have its text, and that I have
    deleted}: if it does not go, they have to stay for the others.
    """
    changed = gitobjects.changed(clone.top, base, ours)
    out = {path: [] for path in hit}
    gone = [path for path, (old, now) in changed.items() if old and not now]
    if hit and gone:
        texts = gitobjects.texts(clone.top, ours, hit)
        for old, text in gitobjects.texts(clone.top, base, gone).items():
            holder = next((path for path in hit if text and text.strip()
                           and gitobjects.carries(texts[path], text)), None)
            if holder:
                out[holder].append(old)
    return out


def without(clone, note, base, ours, files, limit, leave=()):
    """My unsent commits as one, from the text that was committed, without `files`: they
    go back to what both sides had or, those in `leave`, out of git. The folder keeps them.

    False: somebody has committed at this moment, or has begun a rebase or a merge: it
    would never come to its end if its branch went on. `base` is what both sides had.
    """
    old = gitobjects.changed(clone.top, base, ours)
    new = gitobjects.make(clone, ours, {
        path: None if path in leave else old[path][0] for path in files},
                          [base] if base else [], TITLE)
    if base and not gitobjects.changed(clone.top, base, new):
        new = base
    with gitenv.Lock(clone.save_lock, limit), hookadds.own(clone, files), \
            saveindex.held(clone):
        if saverundo.opened(clone):
            return False
        # The branch first: `files` stay in the folder, and an index that lacks them would
        # let a person's next commit delete them.
        if saverundo.run(clone, "update-ref", "-m", TITLE, note["branch"], new,
                         ours).returncode:
            return False
        if clone.branch() == note["branch"]:
            saverundo.unstage(clone, sorted(files))
    return True


def _newest_state(clone, note, ours):
    """The newest state of the server that lies in my branch, None if none is known.

    An older one would hide from the next look that somebody has taken something
    back, and the newest may stand only in git's logs.
    """
    base = None
    mine = set(gitenv.line(clone.top, "rev-list", ours).split())
    for state in filter(None, (note.get("state"), savebranch.known(
            clone, savebranch.SERVER), savebranch.known(clone, savebranch.tracking(note)),
            *(savelook.seen(clone, note, ours) & mine))):
        both = gitenv.asked(clone.top, "merge-base", ours, state)
        if both and (not base or gitobjects.contains(clone.top, both, base)):
            base = both
    return base


def as_one(clone, note, ours, limit):
    """`kb-git push --as-one`: all that is not on the server becomes one commit, a
    person's commits too. False: somebody has committed at this moment.

    The server is asked only if nothing of it is known here, so this works without
    a network too.
    """
    base = _newest_state(clone, note, ours)
    if not base:  # else the beginning that both have would be cut off
        up = saveserver.fetch(clone, note, limit)
        if savelook.apart(clone, note, ours, up):
            raise savelook.made_anew(clone, note)
        base = gitenv.asked(clone.top, "merge-base", ours, up) if up else None
    waits = gitobjects.changed(clone.top, base, ours)
    # Of the whole repository: a README.md at the top that he has committed waits too.
    for path in gitenv.names(clone.top, "diff", "-z", "--name-only", "--no-renames", "HEAD"):
        if path in waits:
            raise NotYet("as-one stops", file=path)
    found = savekeys.in_change(clone, base, ours)
    if found:
        raise NotYet(found[0], **found[1])
    return without(clone, note, base, ours, (), limit)


_EXPORTS = [
    "TITLE",
    "named",
    "old_names",
    "without",
    "as_one",
]

__all__ = list(_EXPORTS)
