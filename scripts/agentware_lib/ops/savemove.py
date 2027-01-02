"""agentware_lib.ops.savemove — the person's folder follows to a commit (layer: ops).

Owns: move(), which brings the news of the others into the folder, all of them or
none; the note about it while git writes (journal, `clone.moving`); settle(), which
puts a move right that a kill has cut; news() and held_up(), why they wait and who can end that;
and follow(), which takes unsaved files along when a team
has another folder now, and follow_to(), the same for one team when the news are here.
Does NOT own: the commit that it goes to (agentware_lib.ops.savemerge); which file of
a cut move gets which text (agentware_lib.ops.saverundo); the lists of a team, which are
built anew afterwards; the sentences (agentware_lib.core.say).
Layer deps: ops -> core (filelock, kblayout, notenames, teamid, wholefile), knowledge (index.indexlock, the lock
of every writer) and ops (emptymerge, fetchedlook, gitenv, gitobjects,
savehidden, saveindex, savelist, savemerge, saverundo, shelf).
Fan-in: 0 (modules that import this; see catalog/modules.json depended_on_by; regen: python3 tests/_manifest_gen.py --write).

Only files that nobody has open are written: git compares them once more itself, and
writes nothing if one has changed. No stash, no reset and no rebase ever runs here.
The caller holds the save lock.
"""

import contextlib
import json
import os
import re

import agentware_lib.core.filelock as filelock
import agentware_lib.core.kblayout as kblayout
import agentware_lib.core.notenames as notenames
import agentware_lib.core.teamid as teamid
import agentware_lib.core.wholefile as wholefile
import agentware_lib.knowledge.index.indexlock as indexlock
import agentware_lib.ops.emptymerge as emptymerge
import agentware_lib.ops.fetchedlook as fetchedlook
import agentware_lib.ops.gitenv as gitenv
import agentware_lib.ops.gitobjects as gitobjects
import agentware_lib.ops.savehidden as savehidden
import agentware_lib.ops.saveindex as saveindex
import agentware_lib.ops.savelist as savelist
import agentware_lib.ops.savemerge as savemerge
import agentware_lib.ops.saverundo as saverundo
import agentware_lib.ops.shelf as shelf
from agentware_lib.ops.savelist import LITERAL

#: The commit does not contain what is in git here: somebody has just committed.
AGAIN = "again"
OPEN = "has unsaved text here and was changed on the server"
IN_THE_WAY = "lies in the way here"
_BAD_NAME = re.compile(r"invalid path '(.+)'")
#: Of these each folder has its own.
_MADE_HERE = kblayout.KB_DERIVED_GITIGNORE_RELS + (kblayout.KB_INDEX_LOCK_REL,)


# --- why the news wait --------------------------------------------------------
def news(clone, team, path, how, stays):
    """Who can end it that this file holds up the news -> (situation, parts).

    `team`: whose save this is. `stays`: {file: why it cannot go into git}, what the
    save has found out already.
    """
    owner, parts = clone.team_of(path), dict(file=path, how=how)
    why = stays.get(path) or _never_goes(clone, path, owner)
    if not why and _by_force(clone, path):
        why, parts["how"] = savelist.IGNORED, IN_THE_WAY
    if why:
        return "news, for good", dict(parts, why=why)
    if not owner and (not clone.flat or clone.inner(path) is None):
        return ("news, no team" if _several_teams(clone) else "news, alone"), parts
    if owner and owner != team:
        return "news, other team", dict(parts, team=owner)
    return "news, next save", parts


def _never_goes(clone, path, owner):
    """Why no save takes this file along, or None."""
    why = savelist.left_out(clone, path)
    if not why and gitenv.asked(clone.top, "check-ignore", "--", path) is not None:
        why = savelist.IGNORED
    why = why or savelist.flagged(clone, path)
    if owner and not why:  # it can wait for a person's `git add`
        why = savehidden.Waits(clone).hold([path]).get(path)
    return why


def _by_force(clone, path):
    """A person has staged it against an ignore list, and it is in no commit here."""
    return (gitenv.asked(clone.top, "rev-parse", "-q", "--verify", "HEAD:" + path) is None
            and bool(savelist.against_a_list(clone, [path])))


def _several_teams(clone):
    """In git: an empty folder is no team."""
    head = None if clone.flat else clone.head()
    return bool(head) and len(gitenv.names(
        clone.top, "ls-tree", "-d", "-z", "--full-tree", "--name-only", head,
        clone.pre + "teams/")) > 1


def held_up(clone, team, there):
    """The first file here that the news up to the commit `there` would have to write
    over -> [(situation, parts)], or [] if nothing stands in their way.
    """
    base = gitenv.asked(clone.top, "merge-base", "HEAD", there)
    came = gitobjects.changed(clone.top, base, there) if base else {}
    here = [f for f in sorted(came) if os.path.lexists(clone.on_disk(f))]
    unsaved = _unsaved(clone, clone.head())
    texts = gitobjects.texts(clone.top, there, here)
    for path in here:
        how = OPEN if path in unsaved else None if came[path][0] else IN_THE_WAY
        if how and not gitobjects.same(savelist.read(
                clone.on_disk(path))) == gitobjects.same(texts[path]):
            return [news(clone, team, path, how, {})]
    return []


# --- the locks of the writers -------------------------------------------------
def _folders(clone, files):
    """The folders whose writers have to wait: teams, `shared/`, or a flat memory."""
    out = set()
    for path in files:
        inner = clone.inner(path)
        if inner is not None:
            out.add(clone.on_disk(path[:len(path) - len(inner)]).rstrip("/"))
    return sorted(out)


@contextlib.contextmanager
def _writers_wait(clone, files):
    """Nobody writes into these folders meanwhile. filelock.NoLock if one of them is
    busy for longer than a writer waits. A folder that is not here needs no lock.
    """
    held = set()
    with contextlib.ExitStack() as locks:
        for folder in _folders(clone, files):
            with contextlib.suppress(OSError):
                here = os.stat(folder)
                if (here.st_dev, here.st_ino) in held:
                    continue  # `Ops` and `ops`, on a disk where both are one folder
                held.add((here.st_dev, here.st_ino))
            locks.enter_context(indexlock.lock_for_git(folder))
        yield


# --- the move -----------------------------------------------------------------
def _nothing_open(clone, branch=None):
    """NotYet if a person has begun something since the last look, or opened another
    branch than `branch` -> the open one. The index is ours: from here on nobody can,
    only a program that writes into git's HEAD by itself.
    """
    emptymerge.ended(clone)
    work = saverundo.opened(clone)
    if work:
        raise work.refusal
    now = clone.branch()
    if branch and now != branch:
        raise gitenv.NotYet("not in git", reason="another branch was opened just now")
    return now


def move(clone, to, team, say, stays=None, branch=None):
    """The folder goes from its branch's commit to `to`, which contains it. `branch`: the
    one that has to be open.

    -> None: it is there; AGAIN; or (situation, parts), why the news wait. What was
    laid aside on the way is told with say(situation, **parts).
    """
    now = clone.head()  # None in an empty clone: nothing is in git here yet
    if now and gitobjects.contains(clone.top, now, to):
        return None
    if not gitobjects.contains(clone.top, to, now):
        return AGAIN
    came = gitobjects.changed(clone.top, now, to)
    try:
        with _writers_wait(clone, came), saveindex.held(clone):
            opened = _nothing_open(clone, branch) or ""
            if clone.head() != now:
                return AGAIN
            return _moved(clone, opened, now, to, came, say,
                          lambda path, how: news(clone, team, path, how, stays or {}))
    except filelock.NoLock as exc:
        if exc.situation == "held":
            return "news, others write", dict(n=1)
        return "news, git", dict(reason=str(exc))
    except gitenv.NotYet as exc:
        if str(exc) != saverundo.BUSY:
            raise  # what a person has begun: see savesend._as_news()
        return "news, git", dict(reason=str(exc))


def _unsaved(clone, head):
    """The files that differ from `head`, the last commit here, the missing ones too."""
    if head is None:
        return set()
    return set(gitenv.names(clone.top, "diff", "-z", "--name-only", "--no-renames",
                            "HEAD"))


def _forget(clone, now, came):
    """A file that is staged here, in no commit, and lies here no more: git would take the
    one that comes for a file that the person has deleted, and the next save would delete
    it for everybody. Each save forgets such files; this is for one that has just gone.
    """
    new = {path for path, (old, _) in came.items()
           if not old and not os.path.lexists(clone.on_disk(path))}
    if now and new:
        saverundo.unstage(clone, sorted(new.intersection(gitenv.names(
            clone.top, "diff-index", "--cached", "-z", "--name-only", "--no-renames",
            "--diff-filter=A", now))))


def _moved(clone, opened, now, to, came, say, waits):
    """move() with the locks; `opened`: the branch. `waits(path, how)`: see news()."""
    def here(path):
        return os.path.lexists(clone.on_disk(path))

    _forget(clone, now, came)
    unsaved = _unsaved(clone, now)
    for path in sorted(unsaved.intersection(came)):
        if here(path):  # a missing file has no text, it comes back
            return waits(path, OPEN)
    in_the_way = [path for path, (old, _) in came.items() if not old and here(path)]
    if in_the_way and not now:  # there git would write over an ignored file
        return waits(in_the_way[0], IN_THE_WAY)
    waits_here = savehidden.Waits(clone, now)
    waits_here.goes_to(to)
    waits_here.note((), savelist.filters(clone))  # the news can end one
    saveindex.alone(clone)
    wholefile.write_whole(clone.moving, json.dumps(
        {"from": now, "to": to, "here": in_the_way}))
    done = _git_moves(clone, opened.replace("refs/heads/", "", 1), to)
    if done.returncode and not _half_done(clone, done, came, unsaved, in_the_way):
        os.unlink(clone.moving)
        waits_here.stays()
        return _refusal(done, waits)
    if done.returncode:
        try:
            if not _put_right(clone, saverundo.Cut(now, to, in_the_way), came, say):
                waits_here.stays()
                return _refusal(done, waits)
        except gitenv.NotYet as exc:  # the note stays: the next save tries again
            return "news, git", dict(reason=str(exc))
        return None
    follow(clone, now, to, say)
    os.unlink(clone.moving)
    return None


def settle(clone, say):
    """If a kill has cut the last move, it is put right before anything else is done
    here. NotYet if that cannot be now: then nothing may go into git.

    -> the files that came with it after all: the lists of their folders are old now.
    """
    found = saverundo.cut(clone)
    if found is None:
        return []
    saverundo.wait_for_git(clone)
    came = gitobjects.changed(clone.top, found.before, found.to)
    try:
        with _writers_wait(clone, came), saveindex.held(clone):
            _nothing_open(clone)
            return list(came) if _put_right(clone, found, came, say, True) else []
    except filelock.NoLock as exc:
        raise gitenv.NotYet("not in git", reason=(
            "a move of this folder was cut, and somebody is writing there now"
            if exc.situation == "held" else str(exc))) from None


def _put_right(clone, found, came, say, later=False):
    """-> True if the branch is at the new commit: then only the last part of the move
    is made up. Else what git has written goes back, and False. `later`: since the cut a
    person can have written here.
    """
    def lay(texts):
        for team in sorted({clone.team_of(path) or "" for path in texts}):
            files, folder = [f for f in texts if (clone.team_of(f) or "") == team], None
            for path in files:
                try:
                    folder = shelf.lay(clone, path, texts[path], found.before, folder)
                except gitenv.GitError as exc:  # nothing is written over without a copy
                    raise gitenv.NotYet("not in git", reason=str(exc)) from None
            say("cut move, kept", file=files, shelf=folder, number=os.path.basename(folder))

    head = clone.head()
    there = bool(head) and gitobjects.contains(clone.top, head, found.to)
    if there:
        follow(clone, found.before, found.to, say)
    else:
        saverundo.put_back(clone, found, came, head, lay if later else None)
    os.unlink(clone.moving)
    return there


def _git_moves(clone, branch, to):
    """git writes all files or, if somebody has one of them open, none."""
    front, env = saveindex.for_a_move(clone)
    return saverundo.run(
        clone, *clone.without_hooks(), *front, "-c", "merge.autoStash=false",
        "-c", "branch.%s.mergeOptions=" % branch, "merge", "-q", "--ff-only",
        "--no-overwrite-ignore", "--no-verify-signatures", to, env=env)


def _half_done(clone, done, came, unsaved, in_the_way):
    """git has refused or was stopped: has it written something already?"""
    if b"\nAborting" in done.stderr:  # git's word for "nothing was written"
        return False
    new = [path for path, (old, _) in came.items()
           if not old and path not in in_the_way]
    return (any(os.path.lexists(clone.on_disk(path)) for path in new)
            or bool((_unsaved(clone, clone.head()) - unsaved).intersection(came)))


def _refusal(done, waits):
    """git's own reason why it has written nothing."""
    said = os.fsdecode(done.stderr)
    named = next((row.strip() for row in said.splitlines() if row[:1] == "\t"), None)
    if named:
        return waits(named, OPEN if "local changes" in said else IN_THE_WAY)
    name = _BAD_NAME.search(said)
    if name:
        return "news, a name", dict(file=name.group(1))
    return "news, git", dict(reason=gitenv.why(done))


# --- unsaved files of a team that has moved -----------------------------------
def follow(clone, now, to, say):
    """Text that nobody has saved goes to the folder that has the id of its team in
    `to`, never to the one that has its name. It can be called again after a kill.
    """
    if not now:
        return
    todo = [_Following(clone, now, to, team, name) for team, name in fetchedlook.moved(
        fetchedlook.teams(clone, now), fetchedlook.teams(clone, to)).items()]
    for one in todo:  # all look first: then none takes what another one has just brought
        one.look()
    while todo:
        old = {one.folder for one in todo}
        # Into a folder that is still to be emptied goes nobody, but for two that swap.
        todo.sort(key=lambda one: one.name is not None and clone.folder(one.name) in old)
        todo.pop(0).go(say)


def follow_to(clone, team, name, say, was=None, held=()):
    """The same for one team when the news are here already: a person has typed `git pull`.
    `was`: the commit that was open before them; its texts are what an open text has grown
    from. `held`: files that wait for a person's word. `name` None: the team is gone. NotYet
    if somebody is writing there -> (the files that went, those whose text lies aside).
    """
    at = [clone.folder(t) + teamid.FILE for t in (team, name) if t]
    try:
        with _writers_wait(clone, at):
            one = _Following(clone, was or clone.head(), clone.head(), team, name, held)
            one.look()
            one.go(say)
            aside = sum(one.aside.values(), [])
            return [f for f in one.gone if f not in aside], aside
    except filelock.NoLock as exc:
        raise gitenv.NotYet("not in git", reason=str(exc)) from None


def _has_grown(base, text, path):
    """Has somebody gone on writing in `base`, or begun a text of his own under its name? That
    one would delete all lines of the other. A list loses none of its lines this way."""
    had = {row for row in gitobjects.lines(base) if row.strip()}
    kept = len(had.intersection(gitobjects.lines(text)))
    return kept == len(had) or (2 * kept >= len(had)
                                and not os.path.basename(path).startswith("."))


class _Following:
    """The unsaved files of one team. `name`: how it is called there, None: gone. `held`:
    those that are never joined with a text that everybody has."""

    def __init__(self, clone, now, to, team, name, held=()):
        self.clone, self.now, self.to = clone, now, to
        self.folder, self.name = clone.folder(team), name
        self.aside = {}   # {situation: [files]}
        self.gone = []    # files whose text has another place now
        self.files, self.known, self.ignored, self.held = [], [], [], held

    def _new(self, *how):
        return gitenv.names(self.clone.top, LITERAL, "ls-files", "-z", "-o", *how,
                            "--", self.folder)

    def look(self):
        """What lies here that is not saved."""
        clone = self.clone
        # What a person has added, and what waits for that, is no new file for git: it
        # goes along as one. His word was for the file in the old place.
        saverundo.unstage(clone, gitenv.names(
            clone.top, LITERAL, "diff", "--cached", "-z", "--name-only", "--no-renames",
            "HEAD", "--", self.folder))
        self.known = gitenv.names(clone.top, LITERAL, "diff", "-z", "--name-only",
                             "--no-renames", "--", self.folder)
        self.files = self.known + [path for path in self._new("--exclude-standard")
                                   if path not in self.held
                                   and not notenames.local(clone.inner(path))]
        # The rest was never in the memory: of a gone team it stays here.
        self.ignored = sorted(set(self._new()) - set(self.files)) if self.name else []

    def go(self, say):
        clone = self.clone
        self._bring(self.files)
        for path in self.ignored:
            # The lists are made anew in each folder, and the lock is ours just now.
            if clone.inner(path) not in _MADE_HERE and not path.endswith("/") \
                    and not self._rename(path) and path in self.held:
                self.aside.setdefault("lost a conflict", []).append(path)
        self._lay_aside(say)
        back = [path for path in self.known if path in self.gone]
        if back:  # another team has this name now: its files get git's text
            saverundo.run(clone, "checkout-index", "-q", "-f", "-u", "-z", "--stdin",
                          inp=gitenv.feed(back))
        for path in self.gone:
            self._clear(path, unlink=path not in back)

    def _there(self, path):
        return self.clone.folder(self.name) + self.clone.inner(path)

    def _rename(self, path):
        """True if the file has gone to its new place, or if both are one file, for
        only the case of the team's name is another. One file that cannot go does not
        hold up the saves of all teams.
        """
        old, new = (self.clone.on_disk(p) for p in (path, self._there(path)))
        if os.path.lexists(new):
            return os.path.samestat(os.lstat(old), os.lstat(new))
        try:
            os.makedirs(os.path.dirname(new), exist_ok=True)
            filelock.retry_busy(os.rename, old, new)
        except OSError:  # a file stands where its folder would be, or it may not go
            return False
        self.gone.append(path)
        return True

    def _bring(self, files):
        files = [f for f in files
                 if os.path.lexists(self.clone.on_disk(f)) and not f.endswith("/")]
        if self.name:
            files = [f for f in files if not self._rename(f)]
            files = [f for f in files if not self._made_anew(f) and not self._join(f)]
        if files:
            self.aside["lost a conflict" if self.name else "team gone"] = files

    def _made_anew(self, path):
        """The ignore list that memfor itself makes where there is none: no word of a person."""
        clone = self.clone
        if clone.inner(path) != kblayout.GITIGNORE_REL:
            return False
        had = gitobjects.texts(clone.top, self.now, [path])[path]
        ours = {*gitobjects.lines(kblayout.KB_GITIGNORE_CONTENT.encode()), *gitobjects.lines(had)}
        if not ours.issuperset(gitobjects.lines(savelist.read(clone.on_disk(path)))):
            return False
        self.gone.append(path)
        return True

    def _join(self, path):
        """Something lies in the new place already: both texts, if they fit."""
        clone, at = self.clone, self._there(path)
        base = gitobjects.texts(clone.top, self.now, [path])[path]
        theirs = gitobjects.texts(clone.top, self.to, [at])[at]
        here = savelist.read(clone.on_disk(at))
        mine = savelist.read(clone.on_disk(path))
        if theirs is None or gitobjects.same(here) != gitobjects.same(theirs) \
                or not _has_grown(base, mine, path):
            return False
        both, clean = savemerge.join(clone, *map(gitobjects.same, (mine, base, theirs)))
        if clean:
            wholefile.write_whole(clone.on_disk(at), both)
            self.gone.append(path)
        return clean

    def _lay_aside(self, say):
        """One entry for all of them, for they have one reason."""
        for situation, files in self.aside.items():
            folder = None
            for path in files:
                text = savelist.read(self.clone.on_disk(path))
                folder = shelf.lay(self.clone, path, text or b"", self.now, folder,
                                   gone=None if self.name else self.to)
            say(situation, file=files, shelf=folder, number=os.path.basename(folder))
            self.gone += files

    def _clear(self, path, unlink):
        """The old file goes, and each folder that is empty then, up to the team's."""
        old, end = (self.clone.on_disk(p).rstrip("/") for p in (path, self.folder))
        if unlink:
            with contextlib.suppress(OSError):  # it may not go: its text lies aside
                os.unlink(old)
        saverundo.prune(os.path.dirname(old), end)


_EXPORTS = [
    "AGAIN",
    "OPEN",
    "IN_THE_WAY",
    "news",
    "held_up",
    "move",
    "settle",
    "follow",
    "follow_to",
]

__all__ = list(_EXPORTS)
