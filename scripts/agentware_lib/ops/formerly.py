"""agentware_lib.ops.formerly — what git said of a team's folder under its old name (layer: ops).

Owns: left(), the folders from which a team has gone; last_state(), the state that was open
here before that; of_others(), those in which a folder was still another team's; and
held_back() and held_by_any(), which files the ignore lists and the filters of such a state
would have kept here or changed.
Does NOT own: the name that a team has now (agentware_lib.ops.fetchedlook.name_now); what the
lists of today say (agentware_lib.ops.savelist); what becomes of such a file
(agentware_lib.ops.savehidden).
Layer deps: ops -> core (orgkeys, teamid) and ops (gitenv, gitobjects).
Fan-in: 0 (modules that import this; see catalog/modules.json depended_on_by; regen: python3 tests/_manifest_gen.py --write).

A typed `git pull` brings the new name of a team and, in the same step, other ignore lists.
What lies in the old folder then was held back by lists that are gone. git's own log of this
clone (the reflog) says which commit was open before: not the parent of the commit that has
renamed the folder, for that one can be the state of a colleague without commits of this
person, and not the last look of memfor, for a save can have come in between.
"""

import contextlib
import os
import tempfile

import agentware_lib.core.orgkeys as orgkeys
import agentware_lib.core.teamid as teamid
import agentware_lib.ops.gitenv as gitenv
import agentware_lib.ops.gitobjects as gitobjects

_LISTS = (".gitignore", ".gitattributes")
#: git's own words in the oldest row of a log from which nothing is gone.
_BEGINS = ("clone:", "commit (initial)")


def _folders(clone, with_id):
    top, names = clone.on_disk(clone.pre + orgkeys.ORG_TEAMS_DIR), []
    if not clone.flat:
        with contextlib.suppress(OSError):
            with os.scandir(top) as found:
                names = sorted(e.name for e in found if e.name[0] != "." and e.is_dir()
                               and os.path.lexists(os.path.join(
                                   e.path, teamid.FILE)) == with_id)
    return names


def left(clone):
    """The teams whose folder here has no id, sorted: another name can have come for them."""
    return _folders(clone, False)


def with_an_id(clone):
    """The teams whose folder here has one, sorted."""
    return _folders(clone, True)


def _ids(clone, folder, commits):
    """{commit: the id that it has in this folder, or None}."""
    every = list(dict.fromkeys(commits))
    return {c: teamid.first_line(text) for c, text in zip(every, gitobjects.blobs(
        clone.top, ["%s:%s%s" % (c, folder, teamid.FILE) for c in every]))}


def id_in(clone, commit, folder):
    return _ids(clone, folder, [commit])[commit]


def _changes(clone, folder, now=None):
    """([(commit, its id)], whether that is all): what was open here just before the folder
    stopped being the one of that team, the newest first. What somebody has only looked at,
    with `git checkout`, comes last. `now`: the id there today. It is not all if git keeps no
    log here, or one that does not go back to the beginning of this clone.
    """
    said = gitenv.asked(clone.top, "reflog", "show", "--format=%H %gs", "HEAD", "--")
    log = [row.partition(" ")[::2] for row in (said or "").split("\n") if row]
    ids, newer, left_by, out = _ids(clone, folder, [c for c, _ in log]), now, "", []
    for commit, words in log:
        if ids[commit] and ids[commit] != newer:
            out.append((left_by.startswith("checkout:"), commit, ids[commit]))
        newer, left_by = ids[commit], words
    return ([row[1:] for row in sorted(out, key=lambda row: row[0])],
            bool(log) and log[-1][1].startswith(_BEGINS))


def last_state(clone, folder, number):
    """The commit that was open here before the team with the id `number` left `folder`, or
    None: this is a fresh clone, or the log is switched off or too old.
    """
    return next((c for c, id_ in _changes(clone, folder)[0] if id_ == number), None)


def of_this(clone, folder, number):
    """All states that last_state() chooses from: each can have had other lists."""
    return list(dict.fromkeys(c for c, id_ in _changes(clone, folder)[0] if id_ == number))


def of_others(clone, folder, now, noted):
    """The states that were open here just before `folder` stopped being the one of another
    team than `now`, its id today or "". If the log is not whole, one of them can be missing in
    it: then also `noted`, the last one that memfor has seen, and those in the history.
    """
    rows, whole = _changes(clone, folder, now or None)
    if not whole:
        said = gitenv.asked(clone.top, "--literal-pathspecs", "log", "--format=%P", "HEAD",
                            "--", folder + teamid.FILE)
        ids = _ids(clone, folder, [noted] * bool(noted) + (said or "").split())
        rows += [(c, id_) for c, id_ in ids.items() if id_]
    return list(dict.fromkeys(c for c, id_ in rows if id_ != now))


def _above(files):
    """Every folder in which a list can name one of these files."""
    out = {""}
    for name in files:
        while "/" in name:
            name = name.rpartition("/")[0]
            out.add(name + "/")
    return out


def held_back(clone, commit, files):
    """{file: its filter, or "" if git ignored it}, as the lists of `commit` said it.

    They are laid into an empty folder, and git is asked there: so its own rules decide, and
    the lists of this person and this clone count too. The index is one that is not there, or
    git would take a list out of that.
    """
    if not files:
        return {}
    above = _above(files)
    lists = [path for path, (mode, _) in gitobjects.entries(clone.top, commit).items()
             if mode.startswith("100") and path.endswith(_LISTS)
             and path[:path.rfind("/") + 1] in above
             and path.rpartition("/")[2] in _LISTS]
    os.makedirs(clone.memfor, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=clone.memfor, prefix="tmp-") as top:
        for path, text in gitobjects.texts(clone.top, commit, lists).items():
            os.makedirs(os.path.dirname(os.path.join(top, path)), exist_ok=True)
            with open(os.path.join(top, path), "wb") as f:
                f.write(text)

        def ask(*words):
            done = gitenv.git(clone.top, "-C", top, "--git-dir=" + clone.own,
                              "--work-tree=" + top, *words, "-z", "--stdin", ok=False,
                              inp=gitenv.feed(files), index=os.path.join(top, "no-index"))
            if done.returncode not in (0, 1):  # no answer is no "no"
                raise gitenv.GitError(gitenv.why(done))
            return gitenv.in_groups(done.stdout)

        said = ask("check-attr", "filter")
        out = {path: how for path, how in zip(said[0::3], said[2::3])
               if how not in ("unspecified", "unset", "set", "")}
        out.update(dict.fromkeys(ask("check-ignore", "--no-index"), ""))
    return out


def held_by_any(clone, commits, files):
    """The same for several states. If they do not agree on the filter, it is as good as
    ignored: there is no right one."""
    out = {}
    for commit in commits:
        for path, how in held_back(clone, commit, files).items():
            out[path] = how if out.get(path, how) == how else ""
    return out


_EXPORTS = [
    "left",
    "with_an_id",
    "id_in",
    "last_state",
    "of_this",
    "of_others",
    "held_back",
    "held_by_any",
]

__all__ = list(_EXPORTS)
