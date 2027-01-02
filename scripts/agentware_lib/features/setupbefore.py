"""agentware_lib.features.setupbefore — what worked before `memfor setup` goes on (layer: features).

Owns: Before, the old memory and the folder of settings that go into the settings of this
computer; the team in which commands work today, which becomes the default; would_lead_away()
and may_enter(), when nothing may be entered yet, for it would lead them into another memory;
not_there(), the word for a memory that is not at its place.
Does NOT own: where it is looked for (agentware_lib.features.setupfound); the order of a setup
(agentware_lib.features.placesetup); the entry itself (agentware_lib.features.setuprepo); the
sentences (agentware_lib.core.saysetup).
Layer deps: features -> core.
Fan-in: 0 (modules that import this; see catalog/modules.json depended_on_by; regen: python3 tests/_manifest_gen.py --write).

Until the first memory is entered every command works as before (mysettings.load). With it the
settings decide. So all that has to go on stands in that same write, and a setup that stops or
is killed at any place has either changed nothing for the commands, or has done this too.
"""

import os

import agentware_lib.core.config as config
import agentware_lib.core.config.mysettings as mysettings
import agentware_lib.core.config.oldplace as oldplace
import agentware_lib.core.config.whichteam as whichteam
import agentware_lib.core.orgkeys as orgkeys
import agentware_lib.core.placecheck as placecheck
import agentware_lib.core.say as say
import agentware_lib.core.saysetup as saysetup
from agentware_lib.core.saysetup import Stop


def _away(place):
    """No memory lies where this name leads: nothing at all, or the empty folder that a drive
    leaves behind. A missing team in a memory that is there is something else."""
    return bool(place) and oldplace.repository_around(place.folder) is None and not (
        os.path.isdir(place.folder) and placecheck.holds_something(place.folder))


def not_there(place):
    """The Stop for it: nobody can tell a drive that is away from a memory that was never
    begun, so both ways are printed, and none is taken."""
    situation, parts = oldplace.gone(place.folder)
    by_env = situation == "old name wrong"
    name, root = parts.get("name"), place.folder
    moved = ("export", name + "=NEW-FOLDER") if by_env else (
        "agentware", "config", parts["option"], "NEW-FOLDER")
    if name == orgkeys.ORG_ROOT_KEY or parts.get("option") == oldplace.OPTIONS[
            orgkeys.ORG_ROOT_KEY]:
        anew = ("agentware", "team", "create", os.path.basename(root), "--handle", "HANDLE")
    else:
        anew = ("unset", name) if by_env else ("agentware", "config", "--unset-knowledge-dir")
    return Stop("memory not there", path=parts["path"], moved=say.suggest(moved),
                anew=say.suggest(anew))


def _other_team(place, root):
    """The line that takes another team, where the name stands that leads to this one."""
    _situation, parts = oldplace.gone(place.folder)
    key, team = orgkeys.ORG_TEAM_KEY, "TEAM"
    if config.CONFIG_KEY in (parts.get("name"), place.by) \
            or parts.get("option") == oldplace.OPTIONS[config.CONFIG_KEY]:
        key, team = config.CONFIG_KEY, os.path.join(root, orgkeys.ORG_TEAMS_DIR, team)
    return say.suggest(("export", "%s=%s" % (key, team)) if place.by == key else (
        "agentware", "config", oldplace.OPTIONS[key], team))


class Before:
    """`data`: what the settings hold by now. `found`: a setupfound.Found."""

    def __init__(self, data, found):
        self.found, self.nothing_yet = found, not (data.get("repositories") or data.get("flat"))
        # Where config.env leads by itself: in the next terminal, and for a scheduled line. A
        # variable goes before the settings, so what it names goes on anyway.
        self.place = oldplace.without_variables()
        root = self.place and oldplace.repository_around(self.place.folder)
        flat = [f for f in found.flat if not mysettings.moved_to(data, f)]
        flat.sort(key=lambda f: not (self.place and mysettings.same_folder(
            f, self.place.folder)))
        self.flat = data.get("flat") or next(iter(flat), None)
        self.more = [f for f in flat if not mysettings.same_folder(f, self.flat)]
        self.new_flat = self.flat if self.flat != data.get("flat") else None
        # Only a variable of this terminal leads to the old memory: then the team of
        # config.env stays the one of every line that says nothing (D 7.5).
        self.usual = self.place.folder if root else None
        self.beside = bool(root or data.get("default", {}).get("team_id"))
        self.new_switches = (found.switches if found.switches != data.get("switches")
                             else None)

    def rows(self):
        """Of the question "do it?"."""
        rows = [saysetup.row("flat, by a variable" if self.beside else "flat",
                             flat=self.new_flat)] if self.new_flat else []
        return rows + ([saysetup.row("switches", switches=self.new_switches)]
                       if self.new_switches else [])

    # --- before anything is written
    def _is_today(self, entry):
        return bool(self.usual) and mysettings.same_folder(
            entry.folder, oldplace.repository_around(self.usual))

    def in_order(self, entries):
        """The memory in which commands work today is the first one: a kill after it has
        changed nothing for them."""
        return sorted(entries, key=lambda entry: not self._is_today(entry))

    def would_lead_away(self, entries):
        """Some memories could not be entered, only `entries` can. Is the one in which commands
        work today among the others, or is there none at all?"""
        return self.nothing_yet and (not entries or self._elsewhere(entries) is not None)

    def _elsewhere(self, entries):
        """The memory in which commands work today, if it would not be entered; else None."""
        if not self.place or any(map(self._is_today, entries)) or mysettings.same_folder(
                self.place.folder, self.flat or ""):
            return None
        return oldplace.repository_around(self.place.folder) or self.place.folder

    def may_enter(self, entries):
        """Stop if commands would work in another memory than today, and nobody has said so.
        From the first entry on the settings decide, and not config.env any more."""
        if not self.nothing_yet:
            return
        for place in (self.place, oldplace.find()):
            if _away(place):
                raise not_there(place)
        elsewhere = self._elsewhere(entries)
        if elsewhere:
            raise Stop("today's memory", path=elsewhere)
        # What config.env says holds for every terminal; the variables count if it says nothing.
        self._its_team(self.place or oldplace.find(), entries)

    def _its_team(self, place, entries):
        """Stop if a name of before leads to a team of one of these memories that is not mine,
        or is none. The printed line has to change just that name, or it leads nowhere."""
        root = place and oldplace.repository_around(place.folder)
        entry = next((e for e in entries if root and mysettings.same_folder(e.folder, root)),
                     None)
        team = place and os.path.basename(place.folder)
        if entry is None or team in entry.teams:
            return
        there, listed = os.path.isdir(place.folder), team in oldplace.team_names(root)
        if there and listed and place != self.place:
            return  # only a variable leads there, and it goes on doing so
        raise Stop("today's team" if there and listed else "today's team, no such one" if there
                   else "today's team gone", path=entry.folder, one=team, me=entry.me,
                   teams=sorted(entry.teams), take=_other_team(place, root))

    # --- the write
    def edit(self, data):
        """For the write that enters a repository. Commands go on in the team to which
        config.env leads, but not if they went into an old memory until now."""
        data.update((k, v) for k, v in (("flat", self.new_flat),
                                        ("switches", self.new_switches)) if v)
        found = oldplace.find()
        place = self.usual or found and found.folder
        team = place and mysettings.team_at(data, place)
        if team and (self.usual or not data.get("flat")) \
                and "team_id" not in data.get("default", {}):
            mysettings.choose_default(data, team.id)

    def told(self):
        """What a person reads about it when it is written: where commands go now is the word
        of whichteam, not a second opinion."""
        said = [saysetup.told("flat stays" if whichteam.unsaid() == "flat"
                              else "flat stays, by a variable",
                              flat=self.flat)] if self.new_flat else []
        said += [saysetup.told("flat, more", path=f, flat=self.flat) for f in self.more]
        return said + [saysetup.told("gone", path=f) for f in self.found.gone]


_EXPORTS = [
    "not_there",
    "Before",
]

__all__ = list(_EXPORTS)
