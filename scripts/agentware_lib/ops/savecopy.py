"""agentware_lib.ops.savecopy — a copy of what git may throw away (layer: ops).

Owns: meanwhile(), the copy of what is written while a person has something open in
git; landed(), the copy of what a save has put on a branch that was opened in its
middle; and texts(), undone() and vanished(), the copy of what git took from the folder while
the save was at work.
Does NOT own: the copies themselves, when one covers another and when it goes
(agentware_lib.ops.shelfcopy); the person's open work, which is never ended; the
sentences (agentware_lib.core.say).
Layer deps: ops -> ops (gitenv, gitobjects, savebranch, savelist, saverundo,
shelfcopy).
Fan-in: 0 (modules that import this; see catalog/modules.json depended_on_by; regen: python3 tests/_manifest_gen.py --write).

A rebase or a merge that is given up puts the folder back to an older state, and with
it goes what was written in between. So no text has only one place that git can empty.
"""

import contextlib
import os
import time

import agentware_lib.ops.gitenv as gitenv
import agentware_lib.ops.gitobjects as gitobjects
import agentware_lib.ops.savebranch as savebranch
import agentware_lib.ops.savelist as savelist
import agentware_lib.ops.saverundo as saverundo
import agentware_lib.ops.shelfcopy as shelfcopy


def _to_copy(clone, area):
    """({file: text}, [(file without a copy, why)], what git knows)."""
    know = set(gitenv.names(clone.top, "ls-files", "-z", "--", *clone.mem))
    go, no = savelist.listed(clone, area, know)
    files, without = {}, []
    for path, why in [(f, None) for f in dict.fromkeys(go)] + no:
        text = None
        # A file that git knows is copied whatever its size and type.
        if not why or path in know and why != "behind a link":
            try:
                text = savelist.read(clone.on_disk(path))
            except OSError as exc:
                why = "it cannot be read: %s" % (exc.strerror or exc)
        if text is not None:
            files[path] = text
        elif why:
            without.append((path, why))
    return files, without, know


def _versions(clone, files):
    """Every text of these files that git has: {where: {file: text}}."""
    places = ["HEAD", savebranch.note(clone).get("branch"), "MERGE_HEAD",
              "CHERRY_PICK_HEAD", "REVERT_HEAD^", "REBASE_HEAD", savebranch.SERVER,
              ":0", ":1", ":2", ":3"]
    return {p: gitobjects.texts(clone.top, p, files) for p in places if p}


def _lay(clone, team, work, files, know):
    if not files:
        return None
    known = _versions(clone, files)
    index, same = known.pop(":0"), gitobjects.same
    settled = [f for f in files if same(index[f]) == same(files[f])
               or index[f] is None and f in know]
    return shelfcopy.copy(clone, team, work.work or "clash", work.sign, files,
                          list(known.values()), settled, saverundo.stop(clone))


def _why(exc):
    return str(exc) if isinstance(exc, gitenv.GitError) else exc.strerror or str(exc)


def meanwhile(clone, team, area, work):
    """Something of the person is open, or a clash: what this save would have
    committed goes to the shelf.

    `work`: the answer of saverundo.opened() -> (the refusal to tell, [(file without
    a copy, why)]).
    """
    files, without, know = _to_copy(clone, area)
    try:
        folder = _lay(clone, team, work, files, know)
    except (gitenv.GitError, OSError) as exc:
        return work.refusal, [(f, _why(exc)) for f in files] + without
    if folder is None:
        return work.refusal, without
    if work.work:
        return gitenv.NotYet("open work", work=work.work, shelf=folder), without
    return gitenv.NotYet("a clash, copy", shelf=folder, **work.refusal.parts), without


def landed(clone, team, kept, before, files):
    """Another branch was opened in the middle of a save. If its commit landed there,
    that branch stays as it is, and the texts are kept -> (the refusal or None,
    [(file without a copy, why)]).

    `kept`: the memory's branch. `before`: the commit that was open before the save.
    """
    there, old, now = (gitobjects.texts(clone.top, rev, files)
                       for rev in (kept, before, "HEAD"))
    same = gitobjects.same
    lost = {f: now[f] for f in files
            if there[f] == old[f] and same(now[f]) not in (None, same(there[f]))}
    if not lost:
        return None, []
    opened = clone.branch()
    try:
        folder = shelfcopy.copy(clone, team, "another branch",
                                "switch %s" % clone.head(), lost, [there])
    except (gitenv.GitError, OSError) as exc:
        return (savebranch.elsewhere(clone, opened, kept),
                [(f, _why(exc)) for f in lost])
    parts = dict(branch=savebranch.short(kept), shelf=folder)
    if opened is None:
        return gitenv.NotYet("just opened, no branch", **parts), []
    return gitenv.NotYet("just opened", open=savebranch.short(opened), **parts), []


def texts(clone, files):
    """{file: its text} of the new files that are about to be added."""
    out = {}
    for path in files:
        with contextlib.suppress(OSError):  # then git cannot read it either
            text = savelist.read(clone.on_disk(path))
            if text is not None:
                out[path] = text
    return out


def undone(clone, path, text, before):
    """Has this text gone from the folder, or did git put its old one (`before`) back?"""
    if text is None:
        return False
    here, same = savelist.read(clone.on_disk(path)), gitobjects.same
    return here is None or before is not None and same(here) == same(before) != same(text)


def vanished(clone, team, files, before, rev):
    """A text that this save had in its hands, and now it is neither in the folder nor
    in the memory's branch (`rev`): it goes to the shelf, and shelfcopy.look() names it
    -> [(file without a copy, why)].

    files   {file: text}, what the command wrote and what is new in this save
    before  {file: text} of what the command wrote: what git had until then

    A new file that is added and not committed yet is git's own: `git stash` and
    `git reset --hard` take it from the folder and keep it nowhere. So does the way back
    from a branch that was opened only for the moment of the commit.
    """
    gone = {}
    try:
        gone = {f: text for f, text in files.items()
                if undone(clone, f, text, before.get(f))}
        there, same = gitobjects.texts(clone.top, rev, gone), gitobjects.same
        gone = {f: text for f, text in gone.items() if same(text) != same(there[f])}
        if gone:
            shelfcopy.copy(clone, team, "a save", "save %d" % time.time_ns(), gone,
                           [there])
    except (gitenv.GitError, OSError) as exc:
        return [(f, _why(exc)) for f in gone]
    return []


_EXPORTS = [
    "texts",
    "undone",
    "vanished",
    "meanwhile",
    "landed",
]

__all__ = list(_EXPORTS)
