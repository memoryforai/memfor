"""agentware_lib.ops.formerly — what git said of a team's folder under its old name (layer: ops).

Owns: left(), the folders from which a team has gone; last_state(), the newest state in which
this clone still had the team in that folder; and held_back(), which files the ignore lists and
the filters of that state would have kept here or changed.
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


def left(clone):
    """The teams whose folder here has no id, sorted: another name can have come for them."""
    top, names = clone.on_disk(clone.pre + orgkeys.ORG_TEAMS_DIR), []
    if not clone.flat:
        with contextlib.suppress(OSError):
            with os.scandir(top) as found:
                names = sorted(e.name for e in found if e.name[0] != "." and e.is_dir()
                               and not os.path.lexists(os.path.join(e.path, teamid.FILE)))
    return names


def last_state(clone, folder, number):
    """The newest commit that was open here with the id `number` in `folder`, or None: this
    is a fresh clone, or the log is switched off or too old.
    """
    said = gitenv.asked(clone.top, "reflog", "show", "--format=%H", "HEAD", "--")
    commits = list(dict.fromkeys((said or "").split()))
    ids = gitobjects.blobs(clone.top, ["%s:%s%s" % (c, folder, teamid.FILE) for c in commits])
    return next((commit for commit, text in zip(commits, ids)
                 if teamid.first_line(text) == number), None)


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


_EXPORTS = [
    "left",
    "last_state",
    "held_back",
]

__all__ = list(_EXPORTS)
