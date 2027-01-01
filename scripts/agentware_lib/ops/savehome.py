"""agentware_lib.ops.savehome — a note goes to the folder in which its team lives (layer: ops).

Owns: bring(), which takes what a command has written into the old folder of a team to the
new one, before the save; paths_now(), where files lie after a save; and renamed(), the
parts of the sentence about it.
Does NOT own: the name that a team has now (agentware_lib.ops.fetchedlook.name_now); how
unsaved files follow a team while the folder goes to the news of the others
(agentware_lib.ops.savemove, whose follow_to() does it here); what waits for a person's word
(agentware_lib.ops.savehidden); a team without `.team-id` that git still has
(agentware_lib.ops.savelist.lost_id); the sentences (agentware_lib.core.say).
Layer deps: ops -> ops (fetchedlook, gitobjects, savehidden, savelist, savemove).
Fan-in: 0 (modules that import this; see catalog/modules.json depended_on_by; regen: python3 tests/_manifest_gen.py --write).

Between the moment in which a command has written and its save, another window or a typed
`git pull` can bring the new name of the team. Then the note lies in what is left of the old
folder. Sent like that it would be a team that nobody has made.

What else lies in the old folder stays there and is named: the news have come without
memfor, and with them the ignore lists of today. Nobody can say what they left out before.
So no save takes it along from there either (agentware_lib.ops.savehidden).
"""

import agentware_lib.ops.fetchedlook as fetchedlook
import agentware_lib.ops.gitobjects as gitobjects
import agentware_lib.ops.savehidden as savehidden
import agentware_lib.ops.savelist as savelist
import agentware_lib.ops.savemove as savemove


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
    team, now = job.team, fetchedlook.name_now(clone, job.team)
    if now == team:
        return
    if now:
        waits = savehidden.Waits(clone)
        waits.goes_along({name: _elsewhere(clone, name, team, now) for name in job.wrote})
        waits.note((), savelist.filters(clone))  # first this: a kill can come in between
    went, aside, stay = savemove.follow_to(clone, team, now, job.say, job.wrote)
    # A text on the shelf is told already, and is no matter of this save any more.
    job.wrote = {name: text for name, text in job.wrote.items() if name not in aside}
    if not now:
        return
    job.came += [_elsewhere(clone, name, team, now) for name in went]  # for its lists
    if job.wrote or aside:
        job.say("team renamed", **renamed(clone, team, now))
    if stay:
        job.say("left behind", file=stay, **renamed(clone, team, now))
    job.team = now
    job.area = _elsewhere(clone, job.area, team, now) if job.area else job.area
    job.wrote = {_elsewhere(clone, name, team, now): text for name, text in job.wrote.items()}
    job.before = gitobjects.texts(clone.top, clone.head(), job.wrote)


def paths_now(clone, files):
    """{file: where it lies now}, after the news of the others have come."""
    names = {team: fetchedlook.name_now(clone, team)
             for team in {clone.team_of(f) for f in files}}
    return {f: _elsewhere(clone, f, clone.team_of(f), names[clone.team_of(f)])
            for f in files}


_EXPORTS = [
    "renamed",
    "bring",
    "paths_now",
]

__all__ = list(_EXPORTS)
