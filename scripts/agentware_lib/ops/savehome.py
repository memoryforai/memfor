"""agentware_lib.ops.savehome — a note goes to the folder in which its team lives (layer: ops).

Owns: name_now(), the name that the team of a folder has today, by the id that this folder
once had in git; bring(), which takes what a command has written into the old folder to the
new one, before the save; paths_now(), where files lie after a save; and renamed(), the
parts of the sentence about it.
Does NOT own: how unsaved files follow a team while the folder goes to the news of the
others (agentware_lib.ops.savemove, whose follow() does it here too); a team without
`.team-id` that git still has (agentware_lib.ops.savelist.lost_id); the sentences
(agentware_lib.core.say).
Layer deps: ops -> core (teamid) and ops (fetchedlook, gitenv, gitobjects, savelist,
savemove).
Fan-in: 0 (modules that import this; see catalog/modules.json depended_on_by; regen: python3 tests/_manifest_gen.py --write).

Between the moment in which a command has written and its save, another window or a typed
`git pull` can bring the new name of the team. Then the note lies in what is left of the old
folder. Sent like that it would be a team that nobody has made.
"""

import os

import agentware_lib.core.teamid as teamid
import agentware_lib.ops.fetchedlook as fetchedlook
import agentware_lib.ops.gitenv as gitenv
import agentware_lib.ops.gitobjects as gitobjects
import agentware_lib.ops.savemove as savemove
from agentware_lib.ops.savelist import LITERAL


def _last_id(clone, path):
    """The id that git had at this path when it was last there, or None: never one."""
    commit = gitenv.asked(clone.top, LITERAL, "log", "-1", "--format=%H", "--no-renames",
                          "--diff-filter=AM", "HEAD", "--", path)
    if not commit:
        return None
    return teamid.first_line(gitobjects.texts(clone.top, commit, [path])[path])


def name_now(clone, team):
    """The name that this team has now; None: it is gone. `team` itself if nothing says
    otherwise: its folder has an id, here or in git, or never had one.
    """
    if not team or clone.flat or not clone.known:
        return team
    path, head = clone.folder(team) + teamid.FILE, clone.head()
    if os.path.lexists(clone.on_disk(path)) or not head:
        return team
    found = fetchedlook.teams(clone, head)
    if not found or any(t.name == team for t in found):
        return team
    number = _last_id(clone, path)
    if not number:
        return team
    return next((t.name for t in found if t.id == number), None)


def renamed(clone, team, now):
    """The parts of the sentence about it."""
    return {name: clone.folder(t).rstrip("/") for name, t in (("old", team), ("new", now))}


def _elsewhere(clone, name, team, now):
    """The path of this file of `team` in the folder of `now`; the others stay."""
    if not now or clone.team_of(name) != team:
        return name
    return clone.folder(now) + clone.inner(name)


def bring(clone, job):
    """The files of a team that has another name now go into its folder, and the save is one
    of that team. The save lock is held, the index is ours, and nobody has anything open.
    """
    team, now = job.team, name_now(clone, job.team)
    if now == team:
        return
    went, aside = savemove.follow_to(clone, team, now, job.say)
    # A text on the shelf is told already, and is no matter of this save any more.
    job.wrote = {name: text for name, text in job.wrote.items() if name not in aside}
    if not now:
        return
    job.came += [_elsewhere(clone, name, team, now) for name in went]  # for its lists
    job.say("team renamed", **renamed(clone, team, now))
    job.team = now
    job.area = _elsewhere(clone, job.area, team, now) if job.area else job.area
    job.wrote = {_elsewhere(clone, name, team, now): text for name, text in job.wrote.items()}
    job.before = gitobjects.texts(clone.top, clone.head(), job.wrote)


def paths_now(clone, files):
    """{file: where it lies now}, after the news of the others have come."""
    names = {team: name_now(clone, team) for team in {clone.team_of(f) for f in files}}
    return {f: _elsewhere(clone, f, clone.team_of(f), names[clone.team_of(f)])
            for f in files}


_EXPORTS = [
    "name_now",
    "renamed",
    "bring",
    "paths_now",
]

__all__ = list(_EXPORTS)
