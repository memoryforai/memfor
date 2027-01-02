"""agentware_lib.ops.savelook — may what stands on the server be merged at all (layer: ops).

Owns: look(), asked after every fetch and before anything is merged or sent: does the
server still have all that this clone has had from it, is it the same memory, and is
it only a memory; view(), those questions with my names of the teams; private(), what may not go back there; seen(), those states; the
lines for a new clone.
Does NOT own: the fetch (agentware_lib.ops.saveserver); teams, locks and members in
the fetched state (agentware_lib.ops.fetchedlook); the note of the branch
(agentware_lib.ops.savebranch); the sentences (agentware_lib.core.say).
Layer deps: ops -> core (config, config.mysettings) and ops (branchword, fetchedlook, gitenv, gitobjects,
savebranch, saveserver).
Fan-in: 0 (modules that import this; see catalog/modules.json depended_on_by; regen: python3 tests/_manifest_gen.py --write).

Somebody who takes a password out of a memory makes its history anew. The old one
still lies in every other clone, and one merge would bring it back for everybody. So
where this clone cannot tell, nothing is mixed, no line is printed that would do it,
and a person clones anew.
"""

import os
import re
import tempfile

import agentware_lib.core.config as config
import agentware_lib.core.config.mysettings as mysettings
import agentware_lib.ops.branchword as branchword
import agentware_lib.ops.fetchedlook as fetchedlook
import agentware_lib.ops.gitenv as gitenv
import agentware_lib.ops.gitobjects as gitobjects
import agentware_lib.ops.savebranch as savebranch
import agentware_lib.ops.saveserver as saveserver
from agentware_lib.ops.gitenv import NotYet
from agentware_lib.ops.savebranch import SERVER, known, short


# --- what this clone has had -------------------------------------------------
def _log(clone, ref, form="%H"):
    """The rows of git's own log of this name, the newest first."""
    said = gitenv.asked(clone.top, "reflog", "show", "--format=" + form, ref, "--")
    return (said or "").split("\n") if said else []


def _before(clone, ref, count):
    """The value before the first of the `count` rows of this log, or None.

    With -q git says nothing and ends with 128 if the log began with a new name.
    """
    done = gitenv.git(clone.top, "rev-parse", "-q", "--verify",
                      "%s@{%d}" % (ref, count), ok=False)
    if done.returncode and done.stderr.strip():
        raise gitenv.GitError(gitenv.why(done))
    return None if done.returncode else os.fsdecode(done.stdout).strip()


def _commits(clone, *words):
    return set((gitenv.asked(clone.top, "rev-list", *words) or "").split())


def seen(clone, note, ours):
    """Every state of this branch on the server that this clone has had.

    From memfor's note, and from the logs of memfor's name for it and of git's own,
    with the value before their first row. What went to another place by a `pushurl`
    was never there.
    """
    out = set()
    if ours and note.get("state"):
        out.add(gitenv.asked(clone.top, "merge-base", ours, note["state"]))
    for ref in {SERVER, savebranch.tracking(note), note.get("look") or SERVER}:
        rows = _log(clone, ref)
        out.update(rows)
        out.update((known(clone, ref), _before(clone, ref, len(rows))))
    return out - {None, *(note.get("elsewhere") or [])[1:]}


def _kept(clone, note, up):
    """git here still has the last state of the old branch, and `up` holds it."""
    last = known(clone, note.get("look") or savebranch.tracking(note))
    return bool(last) and gitobjects.contains(clone.top, up, last)


def goes_on(clone, note, ours, up):
    """May this memory go on on a branch of a server that stands at `up`?

    Only if that one holds all that this clone has had. In every other case nobody
    can tell whether something was taken out.
    """
    return (_kept(clone, note, up)
            and not seen(clone, note, ours) & _commits(clone, ours, "^" + up)
            and branchword.holds_all(clone, note["branch"], up, looked=True))


def _had_a_branch(clone, note):
    """Does anything here show that this server once had a branch?"""
    if any(note.get(word) for word in ("state", "had", "look")) or gitenv.line(
            clone.top, "for-each-ref", "--count=1",
            "%s%s/" % (savebranch.REMOTES, note["remote"])):
        return True
    from_there = re.compile(r"(clone|pull)\b|.*\b%s/" % re.escape(note["remote"]))
    return any(from_there.match(row) for ref in (note["branch"], "HEAD")
               for row in _log(clone, ref, "%gs"))


# --- commits of a person -----------------------------------------------------
def foreign(clone, ours, up):
    """The first unsent commit that memfor has not made, as `1234567 (title)`, or None.

    A hook may have added lines below memfor's.
    """
    said = gitenv.line(clone.top, "log", "--no-merges", "--format=%x01%h (%s)%x02%B",
                       ours, *(["^" + up] if up else []))
    for row in said.split("\1")[1:]:
        title, body = row.split("\2", 1)
        if gitobjects.MARK not in body.split("\n"):
            return title
    return None


def _named(clone, rev, files):
    """Those of `files` that a list of ignored files names in this commit."""
    if not files:
        return set()
    lists = [path for path in gitobjects.entries(clone.top, rev)
             if path.rsplit("/", 1)[-1] == ".gitignore"]
    with tempfile.TemporaryDirectory(dir=clone.memfor, prefix="tmp-") as tree:
        for path, text in gitobjects.texts(clone.top, rev, lists).items():
            os.makedirs(os.path.dirname(os.path.join(tree, path)), exist_ok=True)
            with open(os.path.join(tree, path), "wb") as f:
                f.write(text or b"")
        for path in files:
            os.makedirs(os.path.dirname(os.path.join(tree, path)), exist_ok=True)
        said = gitenv.git(tree, "--git-dir=" + clone.own, "--work-tree=" + tree,
                          "check-ignore", "--no-index", "-z", "--stdin",
                          inp=gitenv.feed(files), ok=False)
    if said.returncode not in (0, 1):
        raise gitenv.GitError(gitenv.why(said))
    return set(gitenv.in_groups(said.stdout))


def view(clone, base, ours, up, runs):
    """The look into the state `up` of the server -> fetchedlook.Look.

    If a team has got a new name here, and the server has news, both states are taken as if
    the team had been called so there: what a colleague has written into the old folder
    meanwhile stands in the new one then. The state of the server with the new name is a
    commit of its own, and the merge stands on it.
    """
    look = fetchedlook.Look(clone, base, ours, up, runs)
    if not look.called or gitobjects.contains(clone.top, ours, up):
        return look
    return fetchedlook.Look(clone, _called(clone, base, look.called), ours,
                            _called(clone, up, look.called), runs, look.called)


def _called(clone, rev, names):
    """A commit on `rev`, in which these teams have their new names. A file whose place is
    taken there keeps the old one.
    """
    have, new = gitobjects.entries(clone.top, rev), {}
    for path, entry in have.items():
        name = names.get(clone.team_of(path))
        to = name and clone.folder(name) + clone.inner(path)
        if to and to not in have:
            new.update({path: None, to: entry})
    return gitobjects.make(clone, rev, new, [rev], "chore(kb): %s" % ", ".join(
        "teams/%s is called %s now" % pair for pair in sorted(names.items())))


def private(look, added=()):
    """The files of my unsent commits that the server does not have and that a list of
    ignored files names there: they would bring back for everybody what the others have made
    private. `look`: the fetchedlook.Look of this round.

    One that both had goes back whenever I have changed it. A new one only if neither my
    list nor the one that both had names it: else I have added it in spite of the line, or
    have taken the line out. `added`: those that a person has staged for this save.
    """
    clone, there = look.clone, gitobjects.entries(look.clone.top, look.up)
    rows = gitobjects.changed(clone.top, look.base, look.ours)
    if not any(path.rsplit("/", 1)[-1] == ".gitignore"
               for path in gitobjects.changed(clone.top, look.ours, look.up)):
        rows = {path: row for path, row in rows.items() if row[0]}  # we have the same lists
    files = {path: look.follow(path) for path, (old, new) in rows.items()
             if new and (old or path not in added)}
    files = {path: at for path, at in files.items() if at and at not in there}
    named = _named(clone, look.up, set(files.values()))
    files = {path for path, at in files.items() if at in named}
    new = {path for path in files if not rows[path][0]}
    return sorted(files - _named(clone, look.ours, new) - _named(clone, look.base, new))


def apart(clone, note, ours, up):
    """Have the two no common beginning, and may not meet?

    Only who began in an empty repository may, once: no state of a server has come
    since, and all that is here is memfor's own.
    """
    if not (up and ours) or gitenv.asked(clone.top, "merge-base", ours, up):
        return False
    return not note.get("empty") or bool(foreign(clone, ours, up))


# --- a new clone -------------------------------------------------------------
def _entered(clone):
    """What `memfor setup` calls this memory on this computer, or None."""
    try:
        data = mysettings.load()
    except mysettings.Unusable:
        return None
    return mysettings.repository_at(data, clone.on_disk(clone.pre)) if data else None


def _to_new_folder(clone, fresh=""):
    """The parts of the line that leads memfor to the new folder; without `fresh` a person
    puts it in. Where nobody has typed `memfor setup`, the line of before does it, and
    typing it switches nobody over.
    """
    name, after = _entered(clone), "new" if fresh else "any"
    if name:
        return dict(ways=["enter_" + after], repository=name,
                    memory=(fresh + "/" + clone.pre).rstrip("/"))
    pointer, memory = _setting(clone, fresh)
    return dict(ways=["name_" + after], pointer=pointer, memory=memory)


def _setting(clone, fresh):
    """By the setting that leads here now -> (the option, its value)."""
    memory = (fresh + "/" + clone.pre).rstrip("/")
    direct = config._resolve_key_env_then_config(config.CONFIG_KEY)
    if clone.flat:
        return "--set-knowledge-dir", memory
    if direct:  # it names the folder of one team
        inside = os.path.relpath(os.path.realpath(os.path.expanduser(direct)),
                                 os.path.realpath(clone.top)).replace(os.sep, "/")
        if inside != ".." and not inside.startswith("../"):
            return "--set-knowledge-dir", "%s/%s" % (fresh, inside)
    return "--set-org-root", memory


def new_clone(clone, note, take=None):
    """The parts of the lines for a new clone beside this folder.

    `take`: the branch of the server that it gets, the noted one if none is named. A
    plain `git clone` takes the main one, and that may hold no memory.
    """
    fresh, number = clone.top + "-new", 1
    while os.path.lexists(fresh):
        number += 1
        fresh = "%s-new%d" % (clone.top, number)
    goal = short(note["goal"])
    return dict(folder=savebranch.where(clone), goal=goal, take=take or goal,
                address=_address(clone, note["remote"]), fresh=fresh,
                **_to_new_folder(clone, fresh))


def _address(clone, remote):
    """Where this remote leads, as a person can type it in any folder."""
    address = savebranch.lead(clone, remote)
    if not os.path.isabs(address) and os.path.isdir(os.path.join(clone.top, address)):
        address = os.path.normpath(os.path.join(clone.top, address)).replace(os.sep, "/")
    return address


def made_anew(clone, note, back=()):
    """The two have no common beginning: a NotYet. `back`: what somebody took back."""
    parts = new_clone(clone, note)
    if not back:
        return NotYet("made anew", **parts)
    return NotYet("taken back, made anew", commit=_title(clone, back[0]), **parts)


def _title(clone, commit):
    return gitenv.line(clone.top, "log", "-1", "--format=%h %s", commit)[:80]


def _lines_back(clone, note):
    """The parts of the lines that bring back what somebody took back by mistake."""
    branch, goal = short(note["branch"]), short(note["goal"])
    return dict(folder=savebranch.where(clone), remote=note["remote"], goal=goal,
                refs=branch if branch == goal else "%s:%s" % (branch, goal))


def _fill_again(clone, note):
    """The parts of the line that fills an empty server. git's own line, if nobody has
    typed `memfor setup`, and if a login stands in the address: no line shows that one."""
    parts, name = _lines_back(clone, note), _entered(clone)
    whole = gitenv.line(clone.top, "ls-remote", "--get-url", note["remote"])
    if name and whole == savebranch.lead(clone, note["remote"]):
        return dict(parts, ways=["fill"], repository=name,
                    address=_address(clone, note["remote"]))
    return dict(parts, ways=["send_back"])


# --- the server has no such branch -------------------------------------------
def _no_branch(clone, note, ours, back, limit):
    """It is made only on a server that has none, and has had none for this clone."""
    at, main = saveserver.branches(clone, note, limit)
    if not at and _had_a_branch(clone, note):
        raise NotYet("empty server", **_fill_again(clone, note))
    if not (at or back):
        note.pop("look", None)  # nothing was ever there
        return
    goal = short(note["goal"])
    parts = dict(branch=short(note["branch"]), goal=goal, folder=savebranch.where(clone))
    if not back:
        parts["gone"] = "is not on the server"
    asked = [main] if main in at and main != goal else list(at)
    names = {"main": main} if asked == [main] else {"all": asked}
    if asked and all(goes_on(clone, note, ours, at[name]) for name in asked):
        raise NotYet("branch gone" if asked == [main] else "branch gone, no main one",
                     **dict(parts, main=main, branches=list(at)))
    if not any(gitenv.asked(clone.top, "merge-base", ours, at[name]) for name in at):
        names["anew"] = asked
    raise _another_clone(clone, note, at, dict(parts, **names))


def _another_clone(clone, note, at, parts):
    """This clone cannot go on on any branch there: which one a new clone takes."""
    fits = [name for name, commit in at.items() if savebranch.holds(clone, commit)
            and not savebranch.beside(clone, commit)]
    if not fits:
        return NotYet("branch gone, no memory there", **parts)
    take = fits[0]
    if fits[1:]:
        parts["fits"], take = fits, "NAME"
    return NotYet("branch gone, clone anew",
                  **dict(new_clone(clone, note, take), **parts))


# --- the look ----------------------------------------------------------------
def _taken_back(clone, note, ours, up):
    """The states that this clone has had from the server and that it has no more."""
    if not ours:
        return []
    unsent = _commits(clone, ours, *(["^" + up] if up else []))
    return [commit for commit in seen(clone, note, ours) if commit in unsent]


def _on_in_another_place(clone, note, ours, up):
    """The memory goes on under another name, goal or address: asked once."""
    if ours and not goes_on(clone, note, ours, up):
        raise NotYet("other name", **new_clone(clone, note))
    del note["look"]
    savebranch.keep(clone, note)


def _only_a_memory(clone, base, up):
    """If both had the other work, I have taken it out, and that goes to the server."""
    more = savebranch.beside(clone, up)
    if more and not (base and savebranch.beside(clone, base)):
        raise NotYet("other work there", path=more)


def look(clone, note, ours, up, limit=None):
    """May `up`, the server's state, be merged with `ours`, my commit? Each may be None.

    -> the commit that both had last, None if they meet for the first time. Else a
    NotYet that says what a person can do.
    """
    back = _taken_back(clone, note, ours, up)
    base = gitenv.asked(clone.top, "merge-base", ours, up) if ours and up else None
    if not base and apart(clone, note, ours, up):
        raise made_anew(clone, note, back)
    if up and "look" in note:
        _on_in_another_place(clone, note, ours, up)
    if back and up:
        raise NotYet("taken back", commit=_title(clone, back[0]),
                     **_to_new_folder(clone), **_lines_back(clone, note))
    if ours and not up:
        _no_branch(clone, note, ours, back, limit)
    if not up:
        return None
    _only_a_memory(clone, base, up)
    if base:
        savebranch.keep(clone, note, state=base)
    return base


_EXPORTS = [
    "seen",
    "goes_on",
    "foreign",
    "private",
    "apart",
    "new_clone",
    "made_anew",
    "look",
]

__all__ = list(_EXPORTS)
