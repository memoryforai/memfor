"""agentware_lib.features.skillowner -- whose an approved skill is (layer: features).

Owns: the field `team_id` of an entry in the skill lock file, and the lock file as one
team sees it: load() and load_or_say(), save(), forget_all() and what it says; and which
names another team holds (free, refusal, refuse, say_refused).
Does NOT own: the file and its entries -> features.skilllock; vetting, installing and
removing -> features.skillsync; what a chat of another team sees of a skill -> the
options of a start.
Layer deps: features -> features (skilllock), core (config.mysettings, mayuse,
orgkeys, saystart, teamid).
Fan-in: 2 (modules that import this; see catalog/modules.json depended_on_by; regen: python3 tests/_manifest_gen.py --write).

All teams of a computer share one lock file and one folder of approved skills. A sync
removes what its memory does not hold any more, so it has to know which entries are its
own: else the sync of one team takes away the skills of the other. Everything behind
load() works on the own entries only; save() puts the others back as they were.

The file knows a skill by its name, so one name belongs to one team. A second team is
refused, with a sentence that does not say which team has it.

AN ENTRY WITHOUT AN ID is from before. It belongs to the memory that asks, as it always
did, while that memory has no id or is the only one here. With several memories nothing
is taken on a guess: it is mine if my memory holds this skill, and an installed one only
if the text is the approved one or no other memory here has a skill of that name. The next
save() writes the id. One that stays is named at the start of a chat: unclear().
"""

import os
import sys

import agentware_lib.core.config.mysettings as mysettings
import agentware_lib.core.mayuse as mayuse
import agentware_lib.core.orgkeys as orgkeys
import agentware_lib.core.saystart as saystart
import agentware_lib.core.teamid as teamid
import agentware_lib.features.skilllock as skilllock

#: In an entry: the team it belongs to.
FIELD = "team_id"
#: The folder of the last approval: one for the file, as before there were ids, and
#: one for each team, so that no team installs into the folder that another has typed.
PLACE, PLACES = "harness_dir", "harness_dirs"
_UNCLEAR = ("  installed, but of which team is unclear: %s (take it out: scripts/agentware "
            "skill sync --uninstall <name>)")


class OneTeam(dict):
    """The lock file as one team sees it: `skills` holds its own entries only."""

    memory = None  # its folder
    team = None    # its id; None: a memory of before the ids
    others = {}    # name -> entry that this team leaves alone
    place = None   # PLACE as the file has it
    places = {}    # PLACES as the file has it

    def folder_of(self, entry):
        """The folder of the harness in which the copy of an entry lies."""
        return (entry.get(PLACE) or self.places.get(entry.get(FIELD)) or self.place
                or os.path.join("~", ".claude", "skills"))


def load(memory):
    """The lock file as the team in the folder `memory` sees it; None: no memory.

    A `.team-id` that is there and cannot be read raises OSError: guessing would let
    this team remove the skills of another.
    """
    lock = OneTeam(skilllock.load_skill_lock())
    lock.memory, lock.team = memory, teamid.read(memory) if memory else None
    lock.place, lock.places = lock.get(PLACE), lock.get(PLACES)
    lock.places = dict(lock.places) if isinstance(lock.places, dict) else {}
    every = {n: e for n, e in lock["skills"].items() if isinstance(e, dict)}
    lock["skills"], lock.others = {}, {}
    old = [name for name, entry in every.items() if not entry.get(FIELD)]
    several = bool(lock.team and old) and (
        any(entry.get(FIELD) not in (None, lock.team) for entry in every.values())
        or _several(memory, lock.team))
    for name, entry in every.items():
        if name in old:
            mine = not several or _is_ours(memory, lock.team, name, entry)
        else:
            mine = entry[FIELD] == lock.team
        (lock["skills"] if mine else lock.others)[name] = entry
    if lock.team in lock.places:
        lock[PLACE] = lock.places[lock.team]
    return lock


def _several(memory, team):
    """Is there another memory on this computer? What cannot be read counts as one."""
    try:
        settings = mysettings.load() or {}
    except mysettings.Unusable:
        settings = None
    repository = os.path.dirname(os.path.dirname(os.path.abspath(memory)))
    return mayuse.others({"TEAM_ID": team, "REPO": repository, "MEMORY": memory}, settings)


def _holds(memory, name):
    return os.path.isfile(os.path.join(memory, "skills", name, "SKILL.md"))


def _another_holds(memory, team, name):
    """Has another memory of this computer a skill of this name? One that cannot be looked
    at may have it.
    """
    try:
        settings = mysettings.load() or {}
        if mysettings.broken_rows(settings):
            return True
        folders, beside = mysettings.others(settings, team), os.path.dirname(memory)
        if os.path.basename(beside) == orgkeys.ORG_TEAMS_DIR:
            folders += [os.path.join(beside, f) for f in os.listdir(beside) if f[0] != "."
                        and os.path.isdir(os.path.join(beside, f))]
        return any(_holds(f, name) or not os.path.isdir(f) for f in folders
                   if not mysettings.same_folder(f, memory))
    except (mysettings.Unusable, OSError):
        return True


def _is_ours(memory, team, name, entry):
    """An entry without an id, with several memories here: does this one hold the skill?"""
    if not _holds(memory, name):
        return False
    if entry.get("status") != "installed":
        return True  # no copy lies in the folder of the harness: nothing can be lost
    if not _another_holds(memory, team, name):
        return True  # a changed text is asked about again, as in the only memory
    try:
        text = skilllock._skill_tree_sha256(os.path.join(memory, "skills", name))
        return text == entry.get("tree_sha256")
    except skilllock._SkillHashError:
        return False


def load_or_say(memory, for_writing=False):
    """load(), or None and one sentence if nobody can say which team this is."""
    try:
        return load(memory)
    except OSError as exc:
        sys.stderr.write(saystart.refused(
            "file unreadable", saystart.SAVE if for_writing else saystart.READ,
            path=os.path.join(memory, teamid.FILE),
            reason=exc.strerror or str(exc)) + "\n")
        return None


def save(lock):
    """Write the file: my entries with my id, those of the others as they were."""
    whole, places = dict(lock), dict(lock.places)
    if lock.team:
        for entry in lock["skills"].values():
            entry[FIELD] = lock.team
        whole[PLACE] = lock.place
        if lock.team in places or lock.get(PLACE) != lock.place:
            places[lock.team] = lock.get(PLACE)
    whole["skills"] = dict(lock["skills"], **lock.others)
    whole[PLACES] = {team: place for team, place in places.items() if place}
    for key in (PLACE, PLACES):
        if not whole.get(key):
            whole.pop(key, None)
    skilllock.save_skill_lock(whole)


def forget_all(lock):
    """Write the file without my entries. If nobody else has one, it is as new."""
    lock.clear()
    lock.update(skilllock._empty_skill_lock())
    if not lock.others:
        lock.place, lock.places = None, {}
    save(lock)


def staying(lock):
    """What a reset leaves in the file, as numbers: {} if nothing stays."""
    teams = sum(1 for entry in lock.others.values() if entry.get(FIELD))
    rest = {"of_other_teams": teams, "of_no_team_yet": len(lock.others) - teams}
    return {"staying": rest} if lock.others else {}


def reset_text(lock):
    """What forget_all() has done to the file, in words. It never names another team."""
    rest = staying(lock).get("staying")
    if not rest:
        return "cleared lockfile"
    said = "cleared the entries of this team"
    if rest["of_other_teams"]:
        said += ", the skills of other teams stay (%d)" % rest["of_other_teams"]
    if rest["of_no_team_yet"]:
        said += ", skills that belong to no team yet stay (%d)" % rest["of_no_team_yet"]
    return said


def unclear(lock):
    """[one line] about the installed skills from before the ids that stay here because
    nobody can say whose they are: this memory has one of that name too, or no memory has
    one any more. Else [].
    """
    names = sorted(name for name, entry in lock.others.items() if lock.memory
                   and not entry.get(FIELD) and entry.get("status") == "installed"
                   and skilllock._skill_name_ok(name)
                   and (_holds(lock.memory, name)
                        or not _another_holds(lock.memory, lock.team, name)))
    return [_UNCLEAR % ", ".join(names)] if names else []


# --- names that another team holds ----------------------------------------------
def free(lock, skills):
    """`skills` (name -> folder) without the names that another team holds."""
    return {name: folder for name, folder in skills.items() if name not in lock.others}


def refusal(lock, name):
    """The sentence why this team cannot have a skill of this name, or None if it can."""
    if name not in lock.others:
        return None
    return saystart.refused("skill taken" if lock.others[name].get(FIELD) else
                            "skill unclear", saystart.SAVE, word=name)


def refuse(lock, name, claim=False):
    """True, with the sentence on the error output, if another team holds the name.

    `claim`: a person has named the skill. An entry without an id is then this team's:
    that is the way out that refusal() names.
    """
    if claim and name in lock.others and not lock.others[name].get(FIELD):
        lock["skills"][name] = lock.others.pop(name)
    why = refusal(lock, name)
    if why:
        sys.stderr.write(why + "\n")
    return bool(why)


def say_refused(lock):
    """One line for each skill of this memory whose name another team holds."""
    for name in sorted(lock.others):
        if lock.memory and _holds(lock.memory, name):
            refuse(lock, name)


_EXPORTS = [
    "FIELD",
    "OneTeam",
    "load",
    "load_or_say",
    "save",
    "forget_all",
    "staying",
    "reset_text",
    "free",
    "refusal",
    "refuse",
    "say_refused",
    "unclear",
]

__all__ = list(_EXPORTS)
