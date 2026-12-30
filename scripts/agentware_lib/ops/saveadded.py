"""agentware_lib.ops.saveadded — what a hook has put into memfor's own commits (layer: ops).

Owns: Commits, the commits of one save from the first one until they were looked at:
the note about them while they are made, how git's log names them, and look_back(),
which makes them anew without what does not belong there; strays(), the branches that
still hold such a commit with a key; and settle(), which does the same for a save that
was killed in between.
Does NOT own: which of the files may stay (agentware_lib.ops.savelist); what a key is
(agentware_lib.ops.savekeys); the commit itself (agentware_lib.ops.saver).
Layer deps: ops -> core (wholefile) and ops (gitenv, gitobjects, keyscan, savehidden,
saveindex, savekeys, savelist, saverundo).
Fan-in: 0 (modules that import this; see catalog/modules.json depended_on_by; regen: python3 tests/_manifest_gen.py --write).

A hook that ends with `git add -A` takes along all that lies there: the open text of
another team, a recording that is too large. `git commit` also reads the files once more,
so a key can come in after the look. Nobody has seen these commits yet, so they can be
made anew: each with its own words, its author and what a person has committed above it.
"""

import json
import os

import agentware_lib.core.wholefile as wholefile
import agentware_lib.ops.gitenv as gitenv
import agentware_lib.ops.gitobjects as gitobjects
import agentware_lib.ops.keyscan as keyscan
import agentware_lib.ops.savehidden as savehidden
import agentware_lib.ops.saveindex as saveindex
import agentware_lib.ops.savekeys as savekeys
import agentware_lib.ops.savelist as savelist
import agentware_lib.ops.saverundo as saverundo

_NOTE = "/memfor/saving"  # below the git folder of this one worktree
_TRIES = 3


class Commits:
    """The commits of one save.

    was     the commit before the first one, None in an empty repository
    branch  the branch that is open, by its full name
    area    the folder that is saved, `files` what the save has listed in it
    word    stands in git's log beside each of these commits, and beside no other
    part    the files that the last commit was asked for, all or a part of the list
    parts   {commit: its files}, of those that were asked for only a part
    stays   files that are to stay out, whatever a hook says
    here    those of `files` that are staged with a text. git reads the folder once more
            for its commit: if a program puts a note aside at this moment and writes it
            anew, the commit deletes the note, for everybody
    """

    def __init__(self, clone, was, branch, area, files, word=None, part=None, parts=(),
                 here=()):
        self.clone, self.was, self.branch, self.area = clone, was, branch, area
        self.files, self.word = files, word or os.urandom(8).hex()
        self.part, self.parts = part or files, dict(parts)
        self.made, self.late, self.stays, self.here = 0, set(), (), set(here)

    def begin(self, part=None):
        """Before the first commit, and before each one with only a part of the list: from
        now on a kill leaves this note.
        """
        self.part = part or self.files
        wholefile.write_whole(self.clone.own + _NOTE, json.dumps(dict(
            was=self.was, branch=self.branch, area=self.area, files=self.files,
            word=self.word, part=self.part, parts=self.parts, here=sorted(self.here))))

    def one_more(self, look):
        """A commit is made. If it was asked for only a part of the list, it is looked at
        now: a hook can have added a file to it that it has refused, or will refuse.
        """
        self.made += 1
        if len(self.part) < len(self.files):
            self.parts[self._now()] = self.part
            self.look_back(look, self.stays)

    def follow(self):
        """The branch has got another name since (`git branch -m`): the open one, if it holds
        these commits.
        """
        now = self.clone.branch()
        if self._now() is None and now and any(gitobjects.contains(
                self.clone.top, now, commit) for commit in self._ours()):
            self.branch = now

    def _now(self):
        return gitenv.asked(self.clone.top, "rev-parse", "-q", "--verify", self.branch)

    def end(self):
        os.unlink(self.clone.own + _NOTE)

    def environment(self):
        """For the `git commit`: the word goes into git's log of the branch."""
        return dict(gitenv.environment(),
                    GIT_REFLOG_ACTION="commit (memfor %s)" % self.word)

    # --- the look back
    def look_back(self, look, stays=()):
        """What does not belong into these commits leaves them -> (the files that hold a
        key now, True if the branch has other commits for it).

        `look`: the savekeys.Look of this save. `stays`: files that are to stay out,
        whatever a hook says.
        """
        for _ in range(_TRIES):
            now = self._now()
            if now in (None, self.was) or not gitobjects.contains(self.clone.top, now, self.was):
                # the other one: a person has just taken something back
                return sorted(self.late), False
            rows = gitobjects.changed(self.clone.top, self.was, now)
            away = self._away(rows)
            if self.made == 1 and not away and not self._suspicious(look, rows):
                return sorted(self.late), False  # one commit, as nearly always
            commits = self._chain(now)
            leaving = savehidden.leaving(self.clone, self.was) - away
            out, late, others = self._judge(look, commits, leaving.union(stays), away)
            new = self._anew(commits, out) if out else now
            if new != now and not self._goes_to(now, new, leaving):
                continue  # a person has committed at this moment
            if (others or late) and self.clone.branch() == self.branch:
                # git writes what a hook adds into the commit only, not into the index.
                saverundo.unstage(self.clone, sorted(others.union(late) - leaving))
            self.late.update(late)
            return sorted(self.late), new != now
        raise gitenv.NotYet("not in git", reason=saverundo.BUSY)

    def _goes_to(self, now, new, leaving):
        """The branch goes to `new`, which lacks what a hook has added -> False if it is no
        longer at `now`. The index goes first: what is staged counts as a person's word.
        """
        files = [] if self.clone.branch() != self.branch else sorted(
            gitobjects.changed(self.clone.top, now, new).keys() - leaving)
        if files:
            saverundo.unstage(self.clone, files, new)
            saveindex.place(self.clone)
        if not gitenv.git(self.clone.top, "update-ref", "-m", "memfor save", self.branch,
                          new, now, ok=False).returncode:
            return True
        saverundo.unstage(self.clone, files)
        return False

    def _suspicious(self, look, rows):
        """Is anything in this one commit that was not looked at?"""
        return self._others(rows, self.part) or look.unseen(rows)

    def _away(self, rows):
        """The files that these commits delete although they lie here: they were staged with
        a text, or were away only while memfor looked. Who takes one out of git by hand
        does that before or after, for the index is locked.
        """
        gone = [f for f in self.files if f in rows and not rows[f][1]]
        away = self.here.intersection(gone)
        return away.union(savehidden.taken_out(
            self.clone, [f for f in gone if f not in away])[1])

    def _others(self, rows, files):
        """The files that are not among `files`. git's spelling counts. A file that has
        gone because one of them lies in a folder of its name belongs to that one.
        """
        folders = {f[:at] for f in files for at, sign in enumerate(f) if sign == "/"}
        more = sorted(f for f in set(rows).difference(files)
                      if rows[f][1] or f not in folders)
        return {f for f, spelled in zip(more, self.clone.spelled(more, files))
                if spelled not in files}

    def _ours(self):
        """The commits of this save, by its word in git's log."""
        return set((gitenv.asked(
            self.clone.top, "log", "-g", "--format=%H",
            "--grep-reflog=^commit (memfor %s)" % self.word, "HEAD", "--") or "").split())

    def strays(self):
        """A commit of this save that a hook has put a key into, and it is not in the
        memory's branch (any more), but in another one that somebody has opened meanwhile:
        whoever sends that branch sends the key -> [(situation, parts)] for core.say.saved.
        """
        clone, top, found = self.clone, self.clone.top, {}
        now, look = self._now(), savekeys.Look(clone)
        for commit in self._ours():
            names = gitenv.line(top, "for-each-ref", "--format=%(refname:short)",
                                "--contains", commit, "refs/heads").split()
            if not names or now and gitobjects.contains(top, now, commit):
                continue
            rows = gitobjects.changed(top, gitenv.asked(
                top, "rev-parse", "-q", "--verify", commit + "^"), commit)
            keys = look.again([(f, *rows[f]) for f in rows])
            for name in names if keys else ():
                found.setdefault(name, set()).update(map(keyscan.without, keys))
        return [("key on a branch", dict(other=name, file=sorted(found[name])))
                for name in sorted(found)]

    def _chain(self, now):
        """[(commit, its parents, is it one of these)], the oldest first."""
        ours = self._ours()
        rows = gitenv.line(self.clone.top, "rev-list", "--reverse", "--topo-order", "--parents", now,
                           *(["^" + self.was] if self.was else [])).split("\n")
        return [(ids[0], ids[1:], ids[0] in ours) for ids in map(str.split, rows)]

    def _judge(self, look, commits, stays, away):
        """-> ({(file, its entry)} that has to go, the files with a key among those of the
        list, all files of no list that a hook has added). A file of the list that comes
        in the commit of another part goes too: it has, or gets, a commit of its own.
        """
        top, out, others, late = self.clone.top, set(), set(), set()
        gone = set()  # also what a later one of these commits has written into them
        for commit, parents, ours in commits:
            if not ours:
                continue
            rows = gitobjects.changed(top, parents[0] if parents else None, commit)
            more = self._others(rows, self.parts.get(commit, self.part))
            keys = look.again([(f, *rows[f]) for f in rows])
            stay = savelist.may_stay(self.clone, self.area, {
                f: rows[f] for f in more - stays - keys - set(self.files)})
            stay -= savehidden.Waits(self.clone).hold(sorted(stay), [
                f for f in stay if rows[f][0]]).keys()
            gone |= keys | more - stay
            out |= {(f, rows[f][1]) for f in gone.intersection(rows)}
            out |= {(f, None) for f in away.intersection(rows) if not rows[f][1]}
            late |= keys - more
            others |= more.difference(self.files)
        return out, sorted(late), others

    def _anew(self, commits, out):
        """These commits without `out` -> the last one."""
        top, new, back = self.clone.top, {}, {}
        for commit, parents, ours in commits:
            first = parents[0] if parents else None
            for path, (old, now) in gitobjects.changed(top, first, commit).items():
                if ours and (path, now) in out:
                    back.setdefault(path, old)
                else:  # from here on it has another text, whoever has written it
                    back.pop(path, None)
            if not back and all(p not in new for p in parents):
                continue
            made = gitobjects.once_more(self.clone, commit, back,
                                        [new.get(p, p) for p in parents])
            parent = new.get(first, first)
            empty = ours and parent and not gitobjects.changed(top, parent, made)
            new[commit] = parent if empty else made
        last = commits[-1][0]
        return new.get(last, last)


def settle(clone, say):
    """A save was killed between its commit and the look at it: the look is made up. The
    save lock is held, and the memory's branch is open. `say(situation, **parts)`.
    """
    try:
        data = json.loads(savelist.read(clone.own + _NOTE) or b"null")
        made = Commits(clone, data["was"], data["branch"], data["area"], data["files"],
                       data["word"], data["part"], data["parts"], data.get("here", ()))
    except (ValueError, TypeError, KeyError):  # none, or the disk has lost its text
        return
    saverundo.wait_for_git(clone)
    with saveindex.held(clone):
        work = saverundo.opened(clone)
        if work:  # begun since the last look: the next save does it
            raise work.refusal
        made.follow()
        if made.branch == clone.branch():
            made.look_back(savekeys.Look(clone))
        for situation, parts in made.strays():
            say(situation, **parts)
        made.end()


_EXPORTS = [
    "Commits",
    "settle",
]

__all__ = list(_EXPORTS)
