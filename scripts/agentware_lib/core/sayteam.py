"""agentware_lib.core.sayteam — the sentences about teams, word for word (layer: core).

Owns: wrong_place(), the refusal of every command whose settings lead to no memory
(M3 and M16 of the design); said(), the answers of `team create` and `team register`.
Does NOT own: whether a setting is wrong (agentware_lib.core.placecheck); which name is
allowed (agentware_lib.core.teamname); the sentences after a save, and the function that
builds a line to type (agentware_lib.core.say).
Layer deps: core -> core only (config, orgkeys, placecheck, say, teamname).
Fan-in: 0 (modules that import this; see catalog/modules.json depended_on_by; regen: python3 tests/_manifest_gen.py --write).

Every line that a person is to type stands behind a word and a colon, complete, with
the full path of the program. Only NEW-FOLDER and NAME ask for something.
"""

import difflib
import os

import agentware_lib.core.config as config
import agentware_lib.core.orgkeys as orgkeys
import agentware_lib.core.placecheck as placecheck
import agentware_lib.core.say as say
import agentware_lib.core.teamname as teamname

SAVED, READ = "Nothing was saved.", "Nothing was read."

#: The option of `config` that changes a setting.
_OPTION = {config.CONFIG_KEY: "--set-knowledge-dir", orgkeys.ORG_ROOT_KEY: "--set-org-root",
           orgkeys.ORG_TEAM_KEY: "--set-team"}
_BESIDE = ("Everybody who can push to this repository can write what your agents read, "
           "and can read all teams in it.\nClose open chats once.")

#: The answers of `team create` and `team register`.
_SAID = {
    "bad name": '"{team}" cannot be the name of a new team: {why}.\nNothing was made.',
    "taken": "there is already a team {team}, made by {who}. Choose another name, or "
             "ask to join it.\nNothing was made.",
    "two with one id": "the folders teams/{team} and teams/{other} have the same id, so "
                       "one is a copy of the other. If teams/{team} is the copy:  "
                       "{new_id}\nNothing was made.",
    "no second id": "no other folder in this repository has the id of teams/{team}. A new "
                    "one would take the team away from the others.\nNothing was changed.",
    "no folder": "the team {team} stands in the member list, and there is no folder "
                 "teams/{team} in {root}. If it was made elsewhere:  {pull}\nNothing was "
                 "changed.",
    "no id": "{why}\nNothing was changed.",
    "unreadable": "{root}/teams/registry.json cannot be read: {why}.\nNothing was "
                  "changed.",
    "newer memory": "the folder teams/{team} is there already, and a newer memfor has made it. "
                    "Update this one.\nNothing was made.",
    "one more": _BESIDE,
    "next": "To open chats with it, type once:  {setup}",
    "not entered": "The team {team} stands in the member list, and your settings do not know "
                   "it: {why}. This enters it:  {enter}",
    "which repository": "you have {n} repositories: {names}. Say which one:  {again}\n"
                        "Nothing was made.",
}
_LINES = {
    "new_id": ("agentware", "team", "register", "{team}", "--new-id"),
    "pull": ("agentware", "kb-git", "pull"),
    "setup": ("memfor", "setup"),
    "enter": ("memfor", "setup", "repo", "{repository}", "{root}"),
}


def _whole(text):
    return "memfor: " + text.replace("\n", "\n      ")


def said(situation, **parts):
    """One answer, ready to be printed to the error output. A part that is missing
    raises KeyError.
    """
    values = {"team": "", "repository": "NAME", "root": "", **parts}
    lines = {name: say.suggest([word.format(**values) for word in words])
             for name, words in _LINES.items()}
    shown = {name: say.shown(value) for name, value in parts.items()}
    return _whole(_SAID[situation].format(**dict(lines, **shown)))


# --- a setting that leads nowhere --------------------------------------------
def _change(wrong, value):
    """The line that puts the wrong setting right, where it stands."""
    if wrong.by_env:
        return say.suggest(["export", "%s=%s" % (wrong.key, value)])
    return say.suggest(["agentware", "config", _OPTION[wrong.key], value])


def _another_team(wrong, name):
    """The same setting with the name of another team."""
    if wrong.key == config.CONFIG_KEY:
        name = os.path.join(wrong.root, orgkeys.ORG_TEAMS_DIR, name)
    return _change(wrong, name)


def _no_team(wrong, pulled):
    teams = placecheck.teams_here(wrong.root)
    rows = ['there is no team "%s" on this computer.' % say.shown(wrong.team)]
    near = difflib.get_close_matches(wrong.team.lower(), teams, 1)
    if near:
        rows.append("Did you mean:  " + _another_team(wrong, near[0]))
    if teams:
        rows.append("Your teams:  " + ", ".join(say.shown(name) for name in teams))
    if teams and not near:
        rows.append("To take one of them:  " + _another_team(wrong, "NAME"))
    if not teamname.why_not(wrong.team):
        rows.append("New team:  " + say.suggest(["agentware", "team", "create", wrong.team]))
    if not pulled:
        rows.append("Made elsewhere:  " + say.suggest(["agentware", "kb-git", "pull"]))
    return rows


def _no_memory(wrong):
    rows = ["your memory is not at %s. Moved? On a drive that is not connected?"
            % say.shown(wrong.missing),
            "If it moved:  " + _change(wrong, "NEW-FOLDER")]
    if wrong.key == config.CONFIG_KEY:
        rows.append("A new memory there:  " + say.suggest(
            ["agentware", "init", "--knowledge-dir", wrong.missing]))
    return rows


def wrong_place(wrong, writes):
    """`wrong`: a placecheck.Wrong; `writes`: the refused command would have written.
    None: nothing was refused, a pull has just looked for the team and not found it. A text:
    the last sentence of a command that had written something before.
    """
    if wrong.key is None or isinstance(writes, str):
        rows = ["the team %s has got another name while this command was waiting.%s" % (
            say.shown(wrong.team), " Type the command once more." if writes is True else "")]
    else:
        rows = _no_memory(wrong) if wrong.team is None else _no_team(wrong, writes is None)
    ending = {None: [], True: [SAVED], False: [READ]}.get(writes, [writes])
    return _whole("\n".join(rows + ending))


_EXPORTS = [
    "said",
    "wrong_place",
]

__all__ = list(_EXPORTS)
