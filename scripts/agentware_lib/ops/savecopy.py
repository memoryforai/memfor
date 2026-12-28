"""agentware_lib.ops.savecopy — a copy of what git may throw away (layer: ops).

Owns: meanwhile(), the copy of what is written while a person has something open in
git; landed(), the copy of what a save has put on a branch that was opened in its
middle; and SHELF, the place where the shelf puts its function.
Does NOT own: the shelf itself, its folders and slips (it registers in SHELF); the
person's open work, which is never ended; the sentences (agentware_lib.core.say).
Layer deps: ops -> ops (gitenv, gitobjects, savebranch, savelist, saverundo).
Fan-in: 0 (modules that import this; see catalog/modules.json depended_on_by; regen: python3 tests/_manifest_gen.py --write).

`git rebase --abort` and its like put the folder back to an older state, and with it
goes what was written in between. So no text has only one place that git can empty.
"""

import os

import agentware_lib.ops.gitenv as gitenv
import agentware_lib.ops.gitobjects as gitobjects
import agentware_lib.ops.savebranch as savebranch
import agentware_lib.ops.savelist as savelist
import agentware_lib.ops.saverundo as saverundo

#: Lays a copy on the shelf: (clone, team, work, sign, files, known, settled, stop)
#: -> its folder, or None if git has it all. The shelf puts its function here.
SHELF = None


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
              "CHERRY_PICK_HEAD", "REVERT_HEAD^", "REBASE_HEAD", "refs/memfor/server",
              ":0", ":1", ":2", ":3"]
    return {p: gitobjects.texts(clone.top, p, files) for p in places if p}


def _lay(clone, team, work, files, know):
    if not files:
        return None
    if SHELF is None:
        raise gitenv.GitError("this version of memfor has no shelf")
    known = _versions(clone, files)
    index, same = known.pop(":0"), gitobjects.same
    settled = [f for f in files if same(index[f]) == same(files[f])
               or index[f] is None and f in know]
    return SHELF(clone, team, work.work or "clash", work.sign, files,
                 list(known.values()), settled, saverundo.stop(clone))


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
        why = str(exc) if isinstance(exc, gitenv.GitError) else exc.strerror or str(exc)
        return work.refusal, [(f, why) for f in files] + without
    if folder is None:
        return work.refusal, without
    if work.work:
        return gitenv.NotYet("open work", work=work.work, shelf=folder), without
    return gitenv.NotYet("a clash, copy", shelf=folder, **work.refusal.parts), without


def landed(clone, team, kept, before, files):
    """Another branch was opened in the middle of a save. If its commit landed there,
    that branch stays as it is, and the texts are kept -> the refusal, or None.

    `kept`: the memory's branch. `before`: the commit that was open before the save.
    """
    there, old, now = (gitobjects.texts(clone.top, rev, files)
                       for rev in (kept, before, "HEAD"))
    lost = {f: now[f] for f in files
            if there[f] == old[f] and now[f] not in (None, there[f])}
    if not lost:
        return None
    opened = clone.branch()
    if SHELF is None:
        return savebranch.elsewhere(clone, opened, kept)
    folder = SHELF(clone, team, "another branch", "switch %s" % clone.head(), lost,
                   [there], (), "")
    if opened is None:
        return gitenv.NotYet("just opened, no branch", branch=savebranch.short(kept),
                             shelf=folder)
    return gitenv.NotYet("just opened", open=savebranch.short(opened),
                         branch=savebranch.short(kept), shelf=folder)


_EXPORTS = [
    "SHELF",
    "meanwhile",
    "landed",
]

__all__ = list(_EXPORTS)
