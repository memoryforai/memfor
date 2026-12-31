"""agentware_lib.ops.memorymake — one function that makes a memory (layer: ops).

Owns: repository(), a new repository with one team in it, and team_folder(), the folder
of a new team in a repository that is there; both finish what a killed call began.
initialized(), a small file that a team needs beside its notes.
inside_git(), may a memory be made here; being_made() and entered(), the mark of a
repository whose making has not come to its end.
Does NOT own: the folders of a team and the member list (agentware_lib.ops.team); the
steps up to today's form (agentware_lib.features.migratecmd); which folder a person gets, and the settings
(agentware_lib.features.placesetup); the ids (agentware_lib.core.teamid).
Layer deps: ops -> core (config, dates, jobrecord, kblayout, orgkeys, teamid, wholefile) and ops (gitenv,
savebranch, team, templaterefresh); inside one function features.migratecmd.
Fan-in: 0 (modules that import this; see catalog/modules.json depended_on_by; regen: python3 tests/_manifest_gen.py --write).

Every step looks first whether it is done, so whoever calls again goes on where a kill
has cut. A repository that is still being made carries a mark in its git folder: only
with it, or in an empty folder, does memfor write into a folder that is there already.
"""

import contextlib
import os

import agentware_lib.core.config as config
import agentware_lib.core.config.sessionplace as sessionplace
import agentware_lib.core.dates as dates
import agentware_lib.core.jobrecord as jobrecord
import agentware_lib.core.kblayout as kblayout
import agentware_lib.core.orgkeys as orgkeys
import agentware_lib.core.teamid as teamid
import agentware_lib.core.wholefile as wholefile
import agentware_lib.ops.gitenv as gitenv
import agentware_lib.ops.savebranch as savebranch
import agentware_lib.ops.team as team
import agentware_lib.ops.templaterefresh as templaterefresh

#: In the git folder of a repository, from its first moment until `memfor setup` has
#: entered it.
_MARK = os.path.join(".git", "memfor", "being-made")
_TITLE = "chore(%s): a new memory"
#: How often the member list is tried: on Windows a reader can hold it for a moment.
_TRIES = 8


class NotMade(Exception):
    """Nothing was made. `situation` names the sentence, `parts` fill it."""

    def __init__(self, situation, **parts):
        super().__init__("%s: %s" % (situation, parts))
        self.situation, self.parts = situation, parts


# --- the folder of a team ------------------------------------------------------------
def initialized(folder, me):
    """Say that this memory needs no onboarding any more -> True if it is said only now.
    Without it the first chat hears FIRST_RUN and is sent into the onboarding.
    """
    path = os.path.join(folder, kblayout.SENTINEL_REL)
    if os.path.exists(path):
        return False
    wholefile.write_whole(path, "Onboarded: %s\nHandle: %s\nOnboarded by: memfor\n"
                          % (dates.utc_now_iso(), me))
    return True


def team_folder(root, name, me, id_=None):
    """Make the folder of a new team in this repository, ready for its first chat, or
    finish it -> its path. The member list is not touched. `id_`: the id for a folder that
    has none; without it a new one. NotMade without any change if a newer memfor made it.
    """
    # Function-local, upward: the one runner of these steps is a feature, and it loads
    # each of them only when it runs, as here.
    import agentware_lib.features.migratecmd as migratecmd
    folder = os.path.join(root, orgkeys.ORG_TEAMS_DIR, name)
    if kblayout._kb_schema_read(folder) > migratecmd.KB_SCHEMA_VERSION:
        raise NotMade("newer memory", path=folder)
    jobrecord.made(folder)  # a session may fill it
    folder = team._scaffold_team_dir(root, name)
    _templates(folder)
    if teamid.read(folder) is None:
        wholefile.write_whole(os.path.join(folder, teamid.FILE), (id_ or teamid.new()) + "\n")
    initialized(folder, me)
    # Written last by `migrate --apply`: with it these steps have come to their end. A folder
    # of before that is found with an older form keeps it until its people type `migrate`.
    if not os.path.exists(os.path.join(folder, kblayout.SCHEMA_REL)):
        with _pointing_at(root, name), sessionplace.meaning(
                sessionplace.Place(folder, root, name, me)):
            migratecmd._kb_migrate_apply(folder)
    return folder


def _templates(folder):
    """The templates of this package. One that is there stays: a person may edit theirs."""
    source = templaterefresh.shipped_templates_dir()
    for name in sorted(os.listdir(source)):
        path = os.path.join(folder, templaterefresh.TEMPLATES_DIRNAME, name)
        if name.endswith(".md") and not os.path.exists(path):
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(os.path.join(source, name), encoding="utf-8", newline="") as f:
                wholefile.write_whole(path, f.read())


@contextlib.contextmanager
def _pointing_at(root, name):
    """While this runs the old names lead to this team, whatever the calling shell or
    config.env say: the steps would else make a folder in the repository named there.
    """
    names = {config.CONFIG_KEY: None, orgkeys.ORG_ROOT_KEY: root, orgkeys.ORG_TEAM_KEY: name}
    before = {key: os.environ.get(key) for key in names}
    _set(names)
    try:
        yield
    finally:
        _set(before)


def _set(names):
    for key, value in names.items():
        if value is None:
            os.environ.pop(key, None)
        else:
            os.environ[key] = value


# --- a repository --------------------------------------------------------------------
def inside_git(folder):
    """Does this folder, there or not, lie in a git folder above it? An empty `.git` is
    none, for git too: the sandbox of Codex puts one into `/tmp` for a moment."""
    folder = os.path.realpath(folder)
    while folder != os.path.dirname(folder):
        folder = os.path.dirname(folder)
        place = os.path.join(folder, ".git")
        if os.path.lexists(os.path.join(place, "HEAD")) or (
                os.path.lexists(place) and not os.path.isdir(place)):
            return True
    return False


def being_made(folder):
    """Has memfor begun this repository, and not come to the end?"""
    return os.path.exists(os.path.join(folder, _MARK))


def entered(folder):
    """The repository is entered in the settings: from now on it is a person's."""
    try:
        os.unlink(os.path.join(folder, _MARK))
    except FileNotFoundError:
        pass


def _is_empty(folder):
    """Nothing is there, or only the beginning of a mark: no git has written there."""
    try:
        names = os.listdir(folder)
    except FileNotFoundError:
        return not os.path.lexists(folder)
    except OSError:
        return False
    return not names or (names == [".git"] and not os.path.lexists(
        os.path.join(folder, ".git", "HEAD")))


def may_make(folder):
    """NotMade if no memory can be made there: no git, or somebody else's files."""
    if gitenv.find_git() is None:
        raise NotMade("no git")
    if inside_git(folder):
        raise NotMade("inside git", path=folder)
    if not (being_made(folder) or _is_empty(folder)):
        raise NotMade("not empty", path=folder)


def repository(folder, name, me):
    """Make a repository with the one team `name`, whose one member is `me`, or finish
    it -> the folder of the team. It stays marked until entered(). NotMade without any
    change where may_make() says no.
    """
    may_make(folder)
    os.makedirs(os.path.dirname(os.path.join(folder, _MARK)), exist_ok=True)
    wholefile.write_whole(os.path.join(folder, _MARK), "%s\n" % me)
    _git_folder(folder)
    made = team_folder(folder, name, me)
    _member_list(folder, name, me)
    _first_commit(folder, name)
    return made


def _git_folder(folder):
    """No template: a hook of the person's own could refuse every note. And a branch
    of a known name, if the person has not chosen one. What the installer of git has
    written for the whole computer is no choice: on Windows it says `master`."""
    gitenv.git(folder, "init", "-q", "--template=")
    if (gitenv.asked(folder, "rev-parse", "-q", "--verify", "HEAD") is None
            and not gitenv.asked(
                folder, "config", "--global", "--includes", "init.defaultBranch")):
        gitenv.git(folder, "symbolic-ref", "HEAD", savebranch.HEADS + "main")
    gitenv.git(folder, "config", "core.symlinks", "false")


def _member_list(folder, name, me):
    """The one member is the one of the last call, whoever began it. It comes after the
    folder, because the row of a member carries the id of the team."""
    rows = team.load_registry(folder)["members"]
    if any(row.get("user") != me for row in rows):
        os.unlink(team.registry_path(folder))
    ok, why = team._registry_add_member_locked(folder, me, name, _TRIES)
    if not ok:
        raise OSError(why)


def _first_commit(folder, name):
    """All of it in one commit, and the branch on which this memory is kept. What a kill
    has left of a half write does not go along."""
    for here, _folders, files in os.walk(os.path.join(folder, orgkeys.ORG_TEAMS_DIR)):
        for half in filter(wholefile.is_side_file, files):
            os.unlink(os.path.join(here, half))
    clone = gitenv.Clone(folder)
    if clone.broken:
        raise NotMade("git fails", reason=clone.broken)
    gitenv.git(clone.top, "add", "--", orgkeys.ORG_TEAMS_DIR)
    if gitenv.git(clone.top, "status", "--porcelain", "--", orgkeys.ORG_TEAMS_DIR).stdout:
        gitenv.git(clone.top, *clone.who(), *clone.for_my_text(), "commit", "-q", "-m",
                   _TITLE % name, "--", orgkeys.ORG_TEAMS_DIR)
    savebranch.noted(clone)


_EXPORTS = [
    "NotMade",
    "initialized",
    "team_folder",
    "inside_git",
    "being_made",
    "entered",
    "may_make",
    "repository",
]

__all__ = list(_EXPORTS)
