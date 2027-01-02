"""agentware_lib.ops.savehidden — what waits for a person's word stays here (layer: ops).

Owns: taken_out() and leaving(), which files a person has taken out of git by hand, and
which only half; and Waits: which files go only after a `git add` of that file, hold(),
and what has to be known of them at the next look, note().
Does NOT own: the places where memfor itself writes (agentware_lib.core.kblayout, asked
through notenames); which files go into git otherwise, and which deletion waits with a
file (agentware_lib.ops.savelist); the commit (agentware_lib.ops.saver); the move of the
folder (agentware_lib.ops.savemove).
Layer deps: ops -> core (notenames, teamid, wholefile) and ops (fetchedlook, gitenv,
gitobjects, savelist).
Fan-in: 0 (modules that import this; see catalog/modules.json depended_on_by; regen: python3 tests/_manifest_gen.py --write).

By hand a person sees in `git status` what a commit would take along. memfor adds by
itself, so it takes only what lies where memfor writes. Five kinds of files wait:
  - a new one in any other place;
  - one that a person has taken out of git, and that still lies here;
  - a known one that is encrypted in git and that no filter would encrypt any more;
  - one that git has ignored, or would have encrypted, until memfor itself has moved it
    into the new folder of its team, for there no line names it;
  - a new one in a folder whose team has another name now or is gone: the line that held
    it back can have gone with the team;
  - one that lay in a folder before that became another team's, if a list or a filter of
    then held it back. Who owns the folder decides, not what was saved last.
Released is a file that a person has added with git, as long as it is staged and lies
here with the same text. It stays staged until it goes, and `git reset` takes the word
back. A release holds for this one file, never for its folder.
"""

import hashlib
import json
import os
import re

import agentware_lib.core.notenames as notenames
import agentware_lib.core.teamid as teamid
import agentware_lib.core.wholefile as wholefile
import agentware_lib.ops.fetchedlook as fetchedlook
import agentware_lib.ops.formerly as formerly
import agentware_lib.ops.gitenv as gitenv
import agentware_lib.ops.gitobjects as gitobjects
import agentware_lib.ops.savelist as savelist

#: git's ids of a text with nothing in it: no filter has made that one.
_EMPTY = tuple(make(b"blob 0\0").hexdigest() for make in (hashlib.sha1, hashlib.sha256))
_NOTE = "/memfor/waits"  # below the git folder of this one worktree
_NAMED = "/memfor/named"  # beside it: see against_a_list()
_AT_ONCE = 3
_COMMIT = re.compile(r"[0-9a-f]{40,64}")
_ADD = ". If it is for everybody, type  git add  and its name, then the next save takes it along"
_MOVE = ". If it is for everybody, move it there"
_OUT = "you have taken it out of git" + _ADD
_PLAIN_MOVED = "in the old folder of its team the filter `%s` encrypted it" + _ADD
_PLAIN = "it is in git through the filter `%s`, and now it would go out without it" + _ADD
_MOVED = ("git ignored it until its team got another name, and no line of an ignore list "
          "names it in the new folder" + _ADD)
_NOBODY = "?"  # in the place of a filter: see comes_over()
_HERE = "="  # before a filter: not the file has moved, its folder is another team's now
_BEFORE = "another team had this folder before, and "
_HERE_SAYS = {"": "an ignore list of then names it, but none of today" + _ADD,
              _NOBODY: ("git's log of this clone does not say whether an ignore list named it "
                        "then" + _ADD)}
_HERE_PLAIN = "by the lists of then it goes through the filter `%s`, by those of today not" + _ADD
_NO_LOG = ("its team has another name now, and git's log of this clone does not say whether an "
           "ignore list named it in the old folder" + _ADD)
_LEFT = ("its team is %s now, and nobody can say whether an ignore list named it here"
         "%s")
#: git's own words in its log for a commit that was made in this clone.
_MADE_HERE = re.compile(r"commit\b|(rebase|pull)\b.*\((pick|reword|edit|squash|fixup|"
                        r"continue)\)|cherry-pick\b|am\b|revert\b")
#: Of those the ones that do not say what they take out, and what makes commits anew.
_UNSAID = re.compile(r"commit \((amend|merge)\)")
_ANEW = re.compile(r"filter-branch\b|rebase\b.*\((squash|fixup)\)")


# --- taken out of git by hand -------------------------------------------------
def taken_out(clone, gone):
    """The files that a person has taken out of git by hand, among `gone` -> (those that
    git ignores, those that it does not ignore yet).

    `git rm --cached` and a line in .gitignore: the last commit has them, the index
    does not, they lie here and git ignores them. Between the two steps they are half
    out: nobody puts them back, or what is written there later goes to everybody.
    Without an index file nobody has taken out anything.
    """
    def here(path):  # not behind a link: there git gives no answer at all
        full = clone.on_disk(path)
        folder = os.path.join(os.path.realpath(clone.top), os.path.dirname(path))
        return (os.path.isfile(full) and os.path.realpath(os.path.dirname(full))
                == os.path.normpath(folder))

    out = [f for f in gone if here(f)]
    if not out or not os.path.exists(clone.own + "/index"):
        return [], []
    have = gitenv.names(clone.top, "ls-files", "-z", "--", *clone.mem)
    out = [f for f, spelled in zip(out, clone.spelled(out, have))
           if f == spelled and not notenames.local(clone.inner(f))]
    if not out:
        return [], []
    done = gitenv.git(clone.top, "check-ignore", "-z", "--stdin", inp=gitenv.feed(out),
                      ok=False)
    if done.returncode not in (0, 1):  # no answer is no "no"
        raise gitenv.GitError(gitenv.why(done))
    ignored = [os.fsdecode(f) for f in done.stdout.split(b"\0") if f]
    return ignored, [f for f in out if f not in ignored]


def against_a_list(clone, added):
    """The new files among `added`, all that is staged, that an ignore list names: a person
    has typed `git add -f` -> (all of them, the first ones that no save has named yet).

    No save takes them along, and they stay staged: he said it to git, and `git commit` is
    his next word. They are named once, for the list of the memory names them for ever.
    """
    files = savelist.against_a_list(clone, added)
    try:
        old = json.loads(savelist.read(clone.own + _NAMED) or b"[]")
        named = [f for f in old if f in files]
    except (ValueError, TypeError):
        old, named = None, []
    new = [f for f in files if f not in named][:_AT_ONCE]
    if old != named + new:
        wholefile.write_whole(clone.own + _NAMED, json.dumps(named + new))
    return files, new


def leaving(clone, commit):
    """All files that `commit` has and that a person has taken out of git since, half or
    whole.
    """
    ignored, half = taken_out(clone, gitenv.names(
        clone.top, "diff-index", "--cached", "-z", "--name-only", "--no-renames",
        "--diff-filter=D", commit, "--", *clone.mem) if commit else [])
    return {*ignored, *half}


# --- what a commit by hand has taken out -------------------------------------
def _log(clone):
    """[(commit, git's own words)] of all that was open in this clone, the newest first."""
    said = gitenv.asked(clone.top, "reflog", "show", "--format=%H %gs", "HEAD", "--")
    return [tuple(row.partition(" ")[::2]) for row in (said or "").split("\n") if row]


def _gone(clone, before, now):
    """[(commit, file)] that the commits since `before` have taken out of git, without
    those of memfor. [] if git does not have `before` any more. A file that has got
    another name in its commit was not taken out: what comes under the old one is new.
    """
    said = gitenv.git(
        clone.top, "log", "-z", "--name-only", "-M100%", "--diff-filter=D",
        "--format=%x01%H%n%(trailers:key=Saved-by,valueonly,separator=%x2C)",
        before + ".." + now, "--", *clone.mem, ok=False)
    if said.returncode:
        if gitenv.asked(clone.top, "rev-parse", "-q", "--verify", before + "^{commit}") is None:
            return []
        raise gitenv.GitError(gitenv.why(said))
    out, commit = [], None
    for word in map(os.fsdecode, said.stdout.split(b"\0")):
        word = word.lstrip("\n")
        if word.startswith("\x01"):
            commit, _, saved = word[1:].partition("\n")
            commit = None if "memfor" in saved else commit
        elif word and commit:
            out.append((commit, word))
    return out


def _rewritten(clone, log, before):
    """The files that a person has taken out in a step whose commit does not say so: an
    amended commit, a merge that was finished by hand, a commit after `git reset`, or one
    that was made anew later without its text (`git filter-branch`). The step itself tells,
    from the state before it to the one after it.
    """
    seen = [(words.startswith("reset:"), n)  # `git reset` can lead back to it
            for n, (commit, words) in enumerate(log) if commit == before]
    steps = log[:min(seen, default=(True, 0))[1]]
    # A plain commit says itself what it takes out, as long as it is there.
    tells = _MADE_HERE if any(_ANEW.match(words) for _, words in steps) else _UNSAID
    pairs, after_reset, was, back = [], [], before, None
    for commit, words in reversed(steps):
        if words.startswith("reset:"):
            back = back or was
        else:
            if back and _MADE_HERE.match(words):
                after_reset.append((commit, back))
            elif tells.match(words) and "(memfor " not in words:
                pairs.append((commit, was))
            back = None
        was = commit
    out = _taken(clone, after_reset)
    if out:  # what only the commit had that he took back is not in git yet, and new
        out &= {*gitenv.names(clone.top, "ls-tree", "-r", "-z", "--name-only", "--full-tree",
                              before), *gitenv.names(
            clone.top, "log", "-z", "--format=", "--name-only", "--fixed-strings",
            "--grep=" + gitobjects.MARK, *(old for _, old in after_reset), "^" + before,
            "--", *clone.mem)}
    return out | _taken(clone, pairs)


def _taken(clone, pairs):
    """The files that these steps have taken out, each [(the commit after it, before it)]."""
    said = gitenv.git(clone.top, "diff-tree", "--stdin", "--no-commit-id", "-r", "-z",
                      "--name-only", "-M100%", "--diff-filter=D", "--", *clone.mem,
                      inp="".join("%s %s\n" % pair for pair in pairs).encode(),
                      ok=False) if pairs else None
    return set(gitenv.in_groups(said.stdout)) if said and not said.returncode else set()


def _by_hand(clone, before, now):
    """The files that were taken out of git by a commit that was made in this clone:
    git's own log says it. No name and no e-mail does, for both can stand where memfor
    does not look. Without a log that goes up to `now` nobody knows: then it was here.
    """
    log = _log(clone)
    before = before or (log[-1][0] if log else None)
    if not before or before == now:
        return set()
    here = {commit for commit, words in log if _MADE_HERE.match(words)}
    sure = bool(log) and log[0][0] == now
    out = {path for commit, path in _gone(clone, before, now) if commit in here or not sure}
    return out | _rewritten(clone, log, before) if sure else out


def _renamed(clone, before, now):
    """{the old folder of a team: its new one} between two commits."""
    if not before or before == now or not any(
            path.endswith("/" + teamid.FILE)
            for path in gitobjects.changed(clone.top, before, now)):
        return {}
    return {clone.folder(old): clone.folder(new) for old, new in fetchedlook.moved(
        fetchedlook.teams(clone, before), fetchedlook.teams(clone, now)).items() if new}


def _in_their_place(clone, before, now, made, free):
    """{id: filter}, the texts that stand now where one stood that a filter had made. If
    a colleague takes the line of the filter out, his git can send the file in plain, and
    the next text of this person would follow. `free`: those that a person here has added.
    """
    if not made or not before or before == now:
        return {}
    rows = gitobjects.changed(clone.top, before, now)
    lost = {path: made[old[1]] for path, (old, _) in rows.items() if old and old[1] in made}
    moved = {path.rsplit("/", 1)[-1]: how for path, how in lost.items() if not rows[path][1]}
    out = {}
    for path, (old, new) in rows.items():
        how = lost.get(path) if old else moved.get(path.rsplit("/", 1)[-1])
        if how and new and new[1] not in (*free, *_EMPTY):
            out[new[1]] = how
    return out


# --- the files that wait -----------------------------------------------------
def _read(clone):
    """(the commit of the last look, the files that were taken out, {the id of a text that
    a filter has made: the filter}, the ids of those that a person has added without it
    in the save of that look, {a file that memfor is about to move: its filter, "" if git
    ignores it}, {a team: the id that its folder had}, the commit to which memfor was about to
    go then, or None). Every name is the one at the commit of the look. A note that cannot be
    read is none.
    """
    try:
        data = json.loads(savelist.read(clone.own + _NOTE) or b"{}")
        at, out, made, free = data["at"], data["out"], data["made"], data["free"]
        moved, teams, to = data.get("moved", {}), data.get("teams", {}), data.get("to")
        if _COMMIT.fullmatch(at) and _COMMIT.fullmatch(to or at) \
                and isinstance(out, list) and isinstance(free, list) \
                and all(isinstance(x, str) for x in (
                    *out, *free, *made.values(), *moved.values(), *teams.values())):
            return at, set(out), dict(made), free, dict(moved), dict(teams), to
    except (ValueError, TypeError, KeyError, AttributeError):
        pass
    return None, set(), {}, [], {}, {}, None


def _lying_in(clone, commit, *folders):
    """See Waits.lying_in()."""
    mine = {}
    for words in (("ls-files", "-z", "-o"), (
            "diff-index", "--cached", "-z", "--name-only", "--no-renames",
            "--diff-filter=A", commit)):
        mine.update(dict.fromkeys(gitenv.names(
            clone.top, savelist.LITERAL, *words, "--", *folders)))
    return sorted(f for f in mine
                  if not f.endswith("/") and not notenames.local(clone.inner(f)))


def left_with_files(clone, commit=None):
    """The teams of formerly.left() in whose folder a new file lies, sorted. An old folder
    keeps what each computer makes for itself, and stays for good. One git for all of them:
    asked one by one, every new name of a team would make each later save slower.
    """
    left = formerly.left(clone)
    commit = (commit or clone.head()) if left else None
    return sorted({clone.team_of(f) for f in _lying_in(
        clone, commit, *map(clone.folder, left))}) if commit else []


class Waits:
    """What waits here for a person's word, at this moment. It only looks; note() writes.

    at      the last commit
    out     the files that a person has taken out of git with a commit of his own
    moved   {file: its filter, or "" if git ignored it}, see goes_to()
    to      the commit to which memfor is about to go
    """

    def __init__(self, clone, head=None):
        self.clone, self.at = clone, head or clone.head()
        self._ids, self._yes, self._names = None, None, {}
        before, out, self._made, free, self.moved, self._owners, to = _read(clone)
        self.out, self.to = [], None
        if not self.at:
            return
        if before and gitenv.asked(clone.top, "rev-parse", "-q", "--verify",
                                   before + "^{commit}") is None:
            before = None
        self._made.update(_in_their_place(clone, before, self.at, self._made, free))
        was = before
        if before and to and gitobjects.contains(clone.top, self.at, to):
            out, was = self._gone_along(out, _renamed(clone, before, to)), to
        out |= {f for f in _by_hand(clone, before, self.at) if self._stands(f)}
        names = _renamed(clone, was, self.at)
        self.out = self._still_out(out, names)
        if self.moved:
            self.moved = self._still_bare(self._where_they_lie(names), before != self.at)
        self._taken_over(before)

    def _gone_along(self, out, names):
        """memfor itself has made the move that it had written down, and has taken all files
        along: each mark goes with its file, once. In a swap the old name is another file's.
        -> `out` under the new names.
        """
        moved, self.moved = self.moved, {}
        for f, how in moved.items():
            f, how = self._there(f, how, names)
            self.moved[f] = how if self.moved.get(f, how) == how else ""
        return {self._there(f, "", names)[0] for f in out}

    def _still_out(self, out, names):
        """Those of `out` that lie here still, under the names of today."""
        clone = self.clone
        # The news can have come without memfor: then it lies in the old folder still.
        was = {new + f[len(old):]: f for old, new in names.items()
               for f in out if f.startswith(old)}
        left = formerly.left(clone) if was else ()

        def lies_here(f):  # or under a name that came in between, which neither commit has
            return any(os.path.lexists(clone.on_disk(at)) for at in (f, *(
                [was[f]] + [clone.folder(t) + clone.inner(f) for t in left] if f in was else ())))

        # Seen once that it is gone here too, the next file of this name is a new one.
        return sorted(f for f in {*out, *was}.difference(self.tracked())
                      if lies_here(f)) if out else []

    def _where_they_lie(self, names):
        """What waits, under the names of today. git alone takes only its own files to a new
        folder: what lies in the old one still waits there, whoever has that one now."""
        return {**dict(self._there(f, how, names) for f, how in self.moved.items()),
                **{f: how for f, how in self.moved.items()
                   if os.path.lexists(self.clone.on_disk(f))}}

    @staticmethod
    def _there(path, how, names):
        """A file that waits, under the name of today: {old folder: new one} in `names`."""
        for old, new in names.items():
            if path.startswith(old):
                return new + path[len(old):], how.lstrip(_HERE)
        return path, how

    def _owners_now(self):
        """{team: its id, or "" if it has none} of each folder that is a team's: its id lies
        there, also one that is in no commit yet, or git has a file of it, or a save of this
        name would begin it."""
        clone, out = self.clone, {}
        teams = {clone.team_of(path) for path in self.tracked()} - {None}
        # An old folder without a file says nothing new, unless its id is in no commit.
        ids = {"", None, *(t.id for t in fetchedlook.teams(clone, self.at))}
        left = {*left_with_files(clone, self.at), *(
            t for t in formerly.left(clone) if self._owners.get(t) not in ids)}
        for team in teams.union(formerly.with_an_id(clone), (
                t for t in left if fetchedlook.name_now(clone, t) == t)):
            path = clone.folder(team) + teamid.FILE
            out[team] = teamid.first_line(savelist.read(clone.on_disk(path)))
            if not out[team] and path in self.tracked():
                out[team] = teamid.first_line(
                    gitobjects.blobs(clone.top, [self.tracked()[path]])[0])
        return {team: number or "" for team, number in out.items()}

    def _taken_over(self, before):
        """What lies in a folder from before it became another team's. Looked at once, when
        its id is another one than in the note of the last look, or there is none: so it does
        not matter what was saved or fetched in between. A folder that is nobody's keeps its
        note. What this command has made itself, where no file was, is the new team's.
        """
        clone, now = self.clone, self._owners_now()
        for team in sorted(t for t in now if self._owners.get(t) != now[t]):
            files = [f for f in self.lying_in(clone.folder(team))
                     if not wholefile.is_fresh(clone.on_disk(f))]
            states = formerly.of_others(
                clone, clone.folder(team), now[team], before) if files else ()
            held = formerly.held_by_any(clone, states, files)
            if files and not states and self._owners.get(team):
                held = dict.fromkeys(files, _NOBODY)
            self.moved.update({f: _HERE + how for f, how in self._still_bare(
                held, True).items()})
        self._owners.update(now)

    def _still_bare(self, moved, arrived):
        """Those that are not in git yet. If they have `arrived`: without those that are
        ignored in the new folder too, or have their filter there.
        """
        moved = {f: how for f, how in moved.items() if f not in self.tracked()}
        if not arrived or not moved:
            return moved
        said = gitenv.git(self.clone.top, "check-ignore", "-z", "--stdin", ok=False,
                          inp=gitenv.feed(moved))
        ignored = set(gitenv.in_groups(said.stdout))
        now = savelist.filters_now(self.clone, sorted(moved))
        return {f: how for f, how in moved.items()
                if f not in ignored and not (
                    how.lstrip(_HERE) and now.get(f) == how.lstrip(_HERE))}

    def lying_in(self, folder):
        """The new files there, also those that a person has staged. Without what never leaves
        this computer."""
        return _lying_in(self.clone, self.at, folder)

    def _kept_here(self, files):
        """{file: its filter, or "" if git ignores it}, as the lists say it now. Staged with
        `git add -f` is no word for another folder."""
        kept = savelist.filters_now(self.clone, files)
        kept.update(dict.fromkeys(savelist.against_a_list(self.clone, files), ""))
        return kept

    def goes_to(self, commit):
        """The folder is about to go to this commit. If a team has another name there, its
        files that git does not have go along: which of them does git ignore here, and
        which would a filter encrypt? Written down under the names of now, with the commit:
        whether the folder gets there is seen at the next look.
        """
        for old in _renamed(self.clone, self.at, commit):
            self.moved.update(self._kept_here(self.lying_in(old)))
            self.to = commit

    def stays(self):
        """It has not gone there, and the next news can come without memfor."""
        if self.to:
            self.to = None
            self.note((), savelist.filters(self.clone))

    def have_gone(self, files):
        """What waited under these names lies in another folder now, and is marked there: the
        next file of such a name is a new one."""
        if files.intersection((*self.out, *self.moved)):
            self.out = [f for f in self.out if f not in files]
            self.moved = {f: how for f, how in self.moved.items() if f not in files}
            self.note((), savelist.filters(self.clone))

    def comes_over(self, files, old, new, was, wrote):
        """The same if the news are here already, for a person has typed `git pull`: `files`
        are about to go from the folder `old` to `new`. What the lists of today say, those of
        the commit `was` have said too (see formerly). None: nobody knows what they said, and only
        what the command has written just now, `wrote`, may go.
        -> those of them that wait.
        """
        kept, there = self._kept_here(files), {f: new + f[len(old):] for f in files}
        before = formerly.held_by_any(self.clone, formerly.of_this(
            self.clone, old, formerly.id_in(self.clone, was, old)), files) if was else {
                f: _NOBODY for f in files if f not in wrote}
        before.update((f, self.moved[g].lstrip(_HERE)) for f in files for g in (f, there[f])
                      if g in self.moved)
        for f, how in before.items():
            kept[f] = how if kept.get(f, how) else ""
        out = {f for f in files if f in self.out or there[f] in self.out}
        self.out = sorted({*self.out, *(there[f] for f in out)}.difference(self.tracked()))
        self.moved.update(self._still_bare({there[f]: how for f, how in kept.items()}, True))
        return {*kept, *out}

    def _stands(self, path):
        """Does it lie here still? Not one like `.team-id`: that is no note, and memfor has
        made it anew. Nor one that the command has made just now, where none was: that is a
        new note with an old name.
        """
        inner = self.clone.inner(path)
        return (bool(inner) and inner[0] != "." and not notenames.local(inner)
                and savelist.is_file(self.clone, path)
                and not wholefile.is_fresh(self.clone.on_disk(path)))

    def tracked(self):
        """{file: the id of its text}, all that the last commit has of the memory."""
        if self._ids is None:
            rows = gitenv.names(self.clone.top, "ls-tree", "-r", "-z", "--full-tree",
                                self.at) if self.at else ()
            self._ids = {row.split("\t", 1)[1]: row.split("\t", 1)[0].split()[2]
                         for row in rows}
        return self._ids

    def yes(self):
        """The files that a person has added with git, with just the text that lies here."""
        if self._yes is None:
            self._yes = {row[3:] for row in gitenv.names(
                self.clone.top, savelist.LITERAL, "status", "--porcelain", "-z",
                "--no-renames", "--untracked-files=no", "--", *self.clone.mem)
                if row[0] in "AMT" and row[1] == " "}
        return self._yes

    def _bare_here(self, path):
        """It has no line here, or not the filter that it had."""
        how = self.moved[path].lstrip(_HERE)
        return not how or savelist.filters_now(self.clone, [path]).get(path) != how

    def _plain(self, files, gone):
        """{file: why} of those whose text in git a filter has made, and that have another
        one now or none. `gone`: see savelist.filters_now.
        """
        have = self.tracked()
        files = [f for f in files if have[f] in self._made]
        now = savelist.filters_now(self.clone, files, gone)
        return {f: _PLAIN % self._made[have[f]] for f in files
                if now.get(f) != self._made[have[f]]}

    def hold(self, files, known=None, word=True):
        """{file: why}, those among `files` that stay here. `known`: all that git has, if it
        is not the last commit of this look. `word` False: whether or not a person has
        added them.
        """
        gone = set(savelist.missing(self.clone, files))
        files = [f for f in files if f not in gone]
        have = self.tracked()
        known = have if known is None else set(known)
        out = {f: why for f, why in ((f, self._new(f)) for f in files if f not in known) if why}
        out.update(self._plain([f for f in files if f in have], any(
            f.endswith(".gitattributes") for f in gone)) if self._made else ())
        return {f: why for f, why in out.items() if f not in self.yes()} if word and out else out

    def _new(self, path):
        """Why a file that git does not have waits, None if it goes."""
        if path in self.moved and self._bare_here(path):
            how = self.moved[path]
            if how.startswith(_HERE):
                return _BEFORE + (_HERE_SAYS.get(how[1:]) or _HERE_PLAIN % how[1:])
            return _NO_LOG if how == _NOBODY else _PLAIN_MOVED % how if how else _MOVED
        if path in self.out:
            return _OUT
        team = self.clone.team_of(path)
        if team not in self._names:
            self._names[team] = fetchedlook.name_now(self.clone, team)
        now = self._names[team]
        if now != team:
            return _LEFT % ((self.clone.folder(now).rstrip("/"), _MOVE) if now
                            else ("gone", _ADD))
        return None if savelist.own(self.clone, path) else savelist.OUTSIDE

    def note(self, files, filters):
        """Write down what counts at the next look. `files`: they are staged, and go into
        git now. `filters`: those of this clone; without one no text is made by a filter.
        """
        have = self.tracked()
        now = savelist.filters_now(self.clone, sorted({*have, *files})) if filters else {}
        if now or self._made:
            have = {row.split("\t", 1)[1]: row.split()[1] for row in gitenv.names(
                self.clone.top, "ls-files", "-s", "-z", "--", *self.clone.mem)}
        made = {have[f]: name for f, name in now.items()
                if have.get(f, _EMPTY[0]) not in _EMPTY}
        ids = {*have.values(), *self.tracked().values()}
        # A text stays what it is when its file has lost the filter.
        made.update((id_, name) for id_, name in self._made.items() if id_ in ids)
        free = [have[f] for f in files if f in have and f not in now] if self._made else []
        rare = dict(moved=self.moved, teams=self._owners, to=self.to)
        text = json.dumps(dict(at=self.at, out=self.out, made=made, free=free, **{
            name: what for name, what in rare.items() if what})).encode()
        if self.at and text != savelist.read(self.clone.own + _NOTE):
            wholefile.write_whole(self.clone.own + _NOTE, text)


_EXPORTS = [
    "taken_out",
    "against_a_list",
    "leaving",
    "left_with_files",
    "Waits",
]

__all__ = list(_EXPORTS)
