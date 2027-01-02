"""agentware_lib.ops.savehome — a note goes to the folder in which its team lives (layer: ops).

Owns: bring(), which takes what lies in the old folder of a team to its new one, before the
save; paths_now(), where files lie after a save; and renamed(), the parts of the sentence
about it.
Does NOT own: the name that a team has now (agentware_lib.ops.fetchedlook.name_now); how
unsaved files follow a team (agentware_lib.ops.savemove); what the lists of before said
(agentware_lib.ops.formerly); what waits for a person's word (agentware_lib.ops.savehidden);
a team without `.team-id` that git still has (agentware_lib.ops.savelist.lost_id); the
sentences (agentware_lib.core.say).
Layer deps: ops -> core (teamid) and ops (fetchedlook, formerly, gitenv, gitobjects,
savehidden, savelist, savemove).
Fan-in: 0 (modules that import this; see catalog/modules.json depended_on_by; regen: python3 tests/_manifest_gen.py --write).

Another window or a typed `git pull` can bring the new name of a team, and git takes only what
it has to the new folder. The rest lies in what is left of the old one: a note that was
written just now, one from before, a text that is still open in an editor. Sent from there it
would be a team that nobody has made, and left there nobody would find it. So there is one way
for both, whoever has brought the name: a text that git had goes on in the new folder, joined
with what the others have written; a new one follows; and what an ignore list or a filter held
back in the old folder waits in the new one for a person's word.
"""

import agentware_lib.core.teamid as teamid
import agentware_lib.ops.fetchedlook as fetchedlook
import agentware_lib.ops.formerly as formerly
import agentware_lib.ops.gitenv as gitenv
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
    """What lies in the old folder of a team that has another name now goes into its new one,
    as if memfor had brought that name; a save of the old name is one of the new. The save
    lock is held, the index is ours, and nobody has anything open.
    """
    for team in dict.fromkeys([job.team] * bool(job.team) + savehidden.left_with_files(clone)):
        now = fetchedlook.name_now(clone, team)
        if now == team or not now and team != job.team:
            continue
        try:
            _bring(clone, job, team, now)
        except gitenv.NotYet:  # somebody writes there: the next save, if it is not this one's
            if team == job.team:
                raise


def _bring(clone, job, team, now):
    folder, waits = clone.folder(team), savehidden.Waits(clone)
    files, was, held = waits.lying_in(folder), None, ()
    if files and now:
        was = formerly.last_state(clone, folder, fetchedlook.last_id(
            clone, folder + teamid.FILE))
        held = waits.comes_over(files, folder, clone.folder(now), was, job.wrote)
        waits.note((), savelist.filters(clone))  # first this: a kill can come in between
    went, aside = savemove.follow_to(clone, team, now, job.say, was, held) if files else ([], [])
    waits.have_gone({*went, *aside})
    # A text on the shelf is told already, and is no matter of this save any more.
    mine = {name: text for name, text in job.wrote.items() if name not in aside}
    if now:
        job.came += [_elsewhere(clone, name, team, now) for name in went]  # for its lists
        more = {name for name in went if clone.inner(name)[0] != "."}.intersection(
            files).difference(held, mine)
        if more:
            job.say("team renamed, more", **renamed(clone, team, now), file=sorted(
                _elsewhere(clone, name, team, now) for name in more))
        elif team == job.team and (mine or aside):
            job.say("team renamed", **renamed(clone, team, now))
        mine = {_elsewhere(clone, name, team, now): text for name, text in mine.items()}
        if team == job.team:
            job.team = now
            job.area = _elsewhere(clone, job.area, team, now) if job.area else job.area
    job.wrote, job.before = mine, gitobjects.texts(clone.top, clone.head(), mine)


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
