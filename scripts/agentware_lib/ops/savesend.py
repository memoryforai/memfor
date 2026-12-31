"""agentware_lib.ops.savesend — what is in git here goes to the server, the news come here (layer: ops).

Owns: send() and pull(), one word in rounds: fetch, look, merge beside the folder,
push exactly that commit, then let the folder follow; and Sent, what became of it.
Does NOT own: the server's answers (agentware_lib.ops.saveserver); whether its state
may be merged (agentware_lib.ops.savelook); the merge (agentware_lib.ops.savemerge)
and the move (agentware_lib.ops.savemove); commits made again
(agentware_lib.ops.saveagain); the lists afterwards (agentware_lib.ops.savelists);
the commit of the notes (agentware_lib.ops.saver).
Layer deps: ops -> ops (branchword, emptymerge, fetchedlook, gitenv, gitobjects, hookadds, saveadded, saveagain,
savebranch, savekeys, savelists, savelook, savemerge, savemove, saver, saverundo,
saveserver, shelf, shelfcopy, and inside one function kbsync, staging).
Fan-in: 0 (modules that import this; see catalog/modules.json depended_on_by; regen: python3 tests/_manifest_gen.py --write).

A send never waits for the folder: somebody's open file stops only what arrives. And
after the push nothing may say "not sent" any more, whatever goes wrong: then only
the news of the others wait.
"""

import contextlib
import glob
import os
import shutil
import time

import agentware_lib.ops.branchword as branchword
import agentware_lib.ops.emptymerge as emptymerge
import agentware_lib.ops.fetchedlook as fetchedlook
import agentware_lib.ops.gitenv as gitenv
import agentware_lib.ops.gitobjects as gitobjects
import agentware_lib.ops.hookadds as hookadds
import agentware_lib.ops.saveadded as saveadded
import agentware_lib.ops.saveagain as saveagain
import agentware_lib.ops.savebranch as savebranch
import agentware_lib.ops.savekeys as savekeys
import agentware_lib.ops.savelists as savelists
import agentware_lib.ops.savelook as savelook
import agentware_lib.ops.savemerge as savemerge
import agentware_lib.ops.savemove as savemove
import agentware_lib.ops.saver as saver
import agentware_lib.ops.saverundo as saverundo
import agentware_lib.ops.saveserver as saveserver
import agentware_lib.ops.shelf as shelf
import agentware_lib.ops.shelfcopy as shelfcopy
from agentware_lib.ops.gitenv import NotYet
from agentware_lib.ops.savebranch import SERVER, short

WAIT = 45            # seconds for a send that nobody has typed
_ROUNDS = 300
_REFUSALS = 3        # so often the same state is tried: an answer can be lost
_LEFT_OVER = 600     # seconds after which a killed merge's files are cleared
_FASTER = "others are sending"
_WHO = {saveserver.REFUSED: "the server",
        saveserver.HOOK: "the hook before a push of this clone"}
_PRIVATE = ("the others have made it private: a list of ignored files that they have sent "
            "names it")
_SAYS_NO = {saveserver.REFUSED: "server refuses", saveserver.HOOK: "push hook refuses"}


class Sent:
    """What became of a send.

    state   "sent": all that is in git here is on the server; "here": it is not, or
            this was a pull; "alone": there is no server; "refused": not this folder
    why     (situation, parts), why it is not sent or received, or None
    news    (situation, parts), why the news of the others wait, or None
    notes   [(situation, parts)], what else a person has to know
    out     the files that the server does not get; they stay in the folder
    there   the commit of the server that holds what is sent, None without one
    pushes  how often something was pushed
    came    how many files of the others have come into the folder
    rebuilt True if entries were among them: the lists of their folders are new
    """

    def __init__(self, state="here"):
        self.state, self.why, self.news, self.notes = state, None, None, []
        self.out, self.there, self.pushes = set(), None, 0
        self.came, self.rebuilt = 0, False


class _Send:
    """One send at work. The lock for sending is held."""

    def __init__(self, clone, team, saved, me, runs, may_push, as_one):
        self.clone, self.team, self.saved = clone, team, saved
        self.me, self.runs, self.may_push, self.as_one = me, runs, may_push, as_one
        self.sent = Sent()
        self.stays = dict(saved.stays) if saved else {}
        self.note, self.end = None, None
        self.turns, self.refusals = 0, {}
        self.last = "there was no time left"
        self.view, self.merge = None, None
        self.pushed = savemerge.Pushed(clone)
        self.moved = {}       # see savelists.touched: what the move has brought

    # --- the rounds
    def go(self):
        while not self._turn():
            if self.turns > _ROUNDS or self.end and time.monotonic() > self.end:
                raise NotYet("waiting", reason=self.last)
            # Two computers that met once do not meet again and again.
            time.sleep(min(0.05 * self.turns, 1) * (1 + os.getpid() % 7 / 7))

    def left(self):
        """The seconds that are left, None without a limit."""
        return max(1, self.end - time.monotonic()) if self.end else None

    def _folder_lock(self):
        return gitenv.Lock(self.clone.save_lock, self.left() or WAIT)

    def _say(self, situation, **parts):
        self.sent.notes.append((situation, parts))

    def _turn(self):
        """One round -> True if it was the last one."""
        clone, sent = self.clone, self.sent
        self.turns += 1
        ours = self._ready()
        if self._was_sent(ours):
            sent.state, sent.there = "sent", savebranch.known(clone, SERVER)
            return True
        if self.as_one and ours:
            self.as_one = not saveagain.as_one(clone, self.note, ours, self.left() or WAIT)
            return False
        up = sent.there = saveserver.fetch(clone, self.note, self.left())
        if self.pushed.rows and self._has_come(ours, up):
            return True
        base = savelook.look(clone, self.note, ours, up, self.left())
        if not (up or ours):
            raise NotYet("nothing there")
        return self._merged(base, ours, up)

    def _has_come(self, ours, up):
        """The answer to a push was lost: was it only the answer?"""
        found = self.pushed.come(up)
        if found:
            new, base, self.merge = found
            self._arrived(new, ours, None, None,
                          savebranch.pushes(self.clone, self.note["remote"]))
            return self._move(new, base)
        if self.refusals.get(up, 0) >= _REFUSALS:
            raise NotYet("waiting", reason=self.last)
        return False

    def _merged(self, base, ours, up):
        """The second half of a round: the server's state may be merged."""
        self.view = savelook.view(self.clone, base, ours, up, self.runs) if up else None
        self._member()
        if ours and (self.may_push and self._locked(base, ours, up)
                     or self._private(base, ours, up)):
            return False
        self.merge = (self.pushed.again(ours, up) or savemerge.Merge(self.view)) if up else None
        new = self.merge.made or self.merge.commit() if up else ours
        if self.may_push and new != up:
            self._may_go(base, ours, up, new)
            return self._push(base, ours, up, new)
        return self._move(new, base)

    def _ready(self):
        """My commit now, if this folder may send at all."""
        try:
            with self._folder_lock():
                self._undisturbed()
                ours, opened = self.clone.head(), self.clone.branch()
            if opened != self.note["branch"]:  # just now: then `ours` is not the memory's
                raise NotYet("not sent, other branch", open=short(opened or "(none)"),
                             branch=short(self.note["branch"]))
            return ours
        except gitenv.Busy as exc:
            raise NotYet("waiting", reason="another save is at work (%s)" % (
                str(exc).strip()))

    def _undisturbed(self):
        """Only the memory's own branch, going where it always goes, with nothing of
        the person's half done. The save lock is held.
        """
        clone, kept = self.clone, self.note["branch"]
        emptymerge.ended(clone)
        opened = clone.branch()
        bad = saverundo.stopped(clone, opened)
        if not bad:
            self._brought(savemove.settle(clone, self._say))
        if not bad and opened != kept:
            bad = NotYet("not sent, other branch", open=short(opened), branch=short(kept))
        if not bad:
            saveadded.settle(clone, self._say)
        bad = bad or branchword.another(clone, self.note)
        if bad:
            raise bad

    def _was_sent(self, ours):
        """Whoever waited for the lock: somebody has sent mine along meanwhile."""
        return bool(self.may_push and self.turns == 1 and self.saved and self.saved.new
                    and "look" not in self.note and savebranch.known(self.clone, SERVER)
                    and gitobjects.contains(self.clone.top, SERVER, ours))

    # --- before anything is merged or sent
    def _member(self):
        """Nothing is merged for somebody who was taken out of the member list."""
        if self.me and self.team and self.view and not self.clone.flat:
            standing = self.view.membership(self.me.who, self.team)
            if standing == fetchedlook.GONE:
                raise NotYet("no longer a member", team=self.team)
            if standing == fetchedlook.NO_ROW and self.turns == 1:
                self._say("no member row", memory=savebranch.where(self.clone))

    def _locked(self, base, ours, up):
        """Files of a team that somebody has locked stay in the folder
        -> True if there were some, and my commits are other ones now.
        """
        shut = self.view.locks(self.me) if self.view else {}
        hit = {}
        for path in gitobjects.changed(self.clone.top, base, ours) if shut else ():
            team = self.clone.team_of(self.view.follow(path) or "")
            team = self.view.called.get(team, team)
            if team in shut:
                hit.setdefault(team, []).append(path)
        for team, files in sorted(hit.items()):
            lock = shut[team]
            parts = dict(team=team, who=lock.who, computer=lock.computer,
                         since=lock.since, reason=lock.why)
            his = savelook.foreign(self.clone, ours, up)
            if his:
                raise NotYet("locked, own commit", commit=his, **parts)
            if self._take_back(base, ours, files):
                self._say("locked", file=files, **parts)
            return True
        return False

    def _private(self, base, ours, up):
        """The same for files that the others have taken out of git and ignore, before a
        pull too: a merge would bring them back, and the next save would send them.
        """
        files = (savelook.private(self.view, self.saved.added if self.saved else ())
                 if self.view and base else [])
        his = savelook.foreign(self.clone, ours, up) if files else None
        if his:
            raise NotYet("private, own commit", path=files[0], commit=his)
        names = sorted(name for old in saveagain.old_names(
            self.clone, base, ours, files).values() for name in old)
        if files and self._take_back(base, ours, [*files, *names], files):
            self._say("made private, renamed" if names else "left out", file=files,
                      why=_PRIVATE, notes=names, n=len(names))
        return bool(files)

    def _take_back(self, base, ours, files, leave=()):
        done = saveagain.without(self.clone, self.note, base, ours, files,
                                 self.left() or WAIT, leave)
        if done:
            self.sent.out |= set(files)
        return done

    def _may_go(self, base, ours, up, new):
        """The last questions before a push."""
        other = savebranch.pushes(self.clone, self.note["remote"])
        if other and other == (self.note.get("elsewhere") or [""])[0]:
            raise NotYet("pushes elsewhere", folder=savebranch.where(self.clone))
        if savebranch.astray(self.clone, self.note):
            raise NotYet("pushes astray", folder=savebranch.where(self.clone))
        found = savekeys.in_commits(self.clone, ours, up)
        if found:
            raise NotYet(found[0], **found[1])
        if up:
            self._nothing_lost(self.view.base, ours, self.view.up, new)

    def _nothing_lost(self, base, ours, up, new):
        """No entry may be gone that neither side has deleted or laid on the shelf."""
        # In here, because the words of kb-git call this module.
        import agentware_lib.ops.kbsync as kbsync
        import agentware_lib.ops.staging as staging
        top = self.clone.top
        aside = [f for _, parts in self.merge.notes if "shelf" in parts
                 for f in parts["file"]]
        kept = staging.entry_ids_of(gitobjects.texts(top, ours, aside).values())
        folders = set()
        for path in gitobjects.changed(top, base, ours):
            inner = self.clone.inner(path)
            if inner is not None and self.view.follow(path):
                folders.add((path[:len(path) - len(inner)],
                             self.view.follow(path)[:-len(inner)]))
        for here, there in sorted(folders):
            old, mine, theirs, now = (
                staging.git_entry_ids_at_ref(top, rev, folder) if rev else set()
                for rev, folder in ((base, here), (ours, here), (up, there), (new, there)))
            ok, why = kbsync.kb_nothing_lost_gate(
                self.clone.on_disk(here), [mine - kept, theirs], base=old, merged=now)
            if not ok:
                raise gitenv.GitError(why)

    # --- the push
    def _push(self, base, ours, up, new):
        """Exactly this commit goes out -> True if this was the last round."""
        clone, sent = self.clone, self.sent
        now = self._ready()  # right before the push the branch is looked at once more
        if now != ours and not gitobjects.contains(clone.top, now, ours):
            self.forget()  # the person has just taken something back
            return False
        track = savebranch.tracking(self.note)
        was = savebranch.known(clone, track)
        other = savebranch.pushes(clone, self.note["remote"])  # not after the push: see _arrived
        sent.pushes += 1
        merge, self.merge = self.merge, None
        self.pushed.add(new, base, up, merge)
        with hookadds.around_push(clone, self._folder_lock):
            how, reason = saveserver.push(clone, self.note, new, up, self.left())
        self.refusals[up] = self.refusals.get(up, 0) + 1
        if how in _WHO:  # a slow server cannot say no so often in the time of one save
            savebranch.keep(clone, self.note, refused=[
                up, min(self.refusals[up], _REFUSALS - 1)])
        self.last = _FASTER if how == saveserver.FASTER else saveserver.shown(reason)
        if how == saveserver.NO_ANSWER:
            return False
        self.merge = self.pushed.answered(how == saveserver.SENT)
        if how == saveserver.SENT:
            self._arrived(new, ours, track, was, other)
            return self._move(new, base)
        self.forget()
        if self.refusals[up] < _REFUSALS:
            return False  # somebody was quicker, or the answer was lost: look again
        return self._refused(base, ours, up, how, reason)

    def _arrived(self, new, ours, track, was, other):
        """The server has it. git's own name for its branch goes back to where it was,
        and moves with the folder: whoever types `git reset --soft origin/main` then
        takes back only what is his. No other question to git stands before that.
        `other`: see savebranch.pushes().
        """
        clone = self.clone
        rows = [(SERVER, new)] if track and not other else []
        rows += [(track, was)] if was else []
        with contextlib.suppress(OSError, gitenv.GitError):  # it is sent all the same
            saverundo.run(clone, "-c", "core.logAllRefUpdates=always", "update-ref", "-m",
                          saveagain.TITLE, "--stdin", inp="".join(
                              "update %s %s\n" % row for row in rows).encode())
            if not other:
                savebranch.keep(clone, self.note, state=ours)
        if other:  # is that the same place under two addresses?
            there = saveserver.fetch(clone, self.note, self.left())
            if not there or not gitobjects.contains(clone.top, there, new):
                # git has written `new` into its log of a server that never had it.
                never = (self.note.get("elsewhere") or [])[1:] + [new]
                savebranch.keep(clone, self.note, elsewhere=[other] + never)
                if self.merge:
                    self.merge.out = False
                raise NotYet("pushes elsewhere", folder=savebranch.where(clone))
        self.sent.state, self.sent.there = "sent", new

    def _refused(self, base, ours, up, how, reason):
        """The server has not moved, and it or the hook of this clone still says no.
        The files that the answer names stay in the folder only.
        """
        if how not in _WHO:
            raise NotYet("waiting", reason=self.last)
        shown = saveserver.shown(reason)
        hit = saveagain.named(self.clone, base, ours, reason)
        if not hit:
            raise NotYet("no file named", who=_WHO[how], reason=shown)
        his = savelook.foreign(self.clone, ours, up)
        if his:
            raise NotYet("own commit", who=_WHO[how], reason=shown, refused=min(hit),
                         commit=his)
        names = sorted(name for old in hit.values() for name in old)
        if self._take_back(base, ours, sorted([*hit, *names])):
            self._say(_SAYS_NO[how], file=sorted(hit), reason=shown)
            if names:
                self._say("old names stay", notes=names, n=len(names))
            self.stays.update(dict.fromkeys(hit, "%s refuses it" % _WHO[how]))
        return False

    def forget(self):
        """This merge has not gone out, so nothing of it stays on the shelf."""
        merge, self.merge = self.merge, None
        self.pushed.forget(merge)

    # --- the folder follows
    def _move(self, to, base):
        """If the folder cannot follow now, what is sent stays sent, whatever the
        reason -> True if this was the last round.
        """
        try:
            news = self._follow(to)
        except Exception as exc:
            if not self.may_push:
                raise
            news = _as_news(exc)
        if self.may_push:
            self.sent.state = "sent"
        elif news:
            self.forget()  # nothing of this merge is anywhere yet
            if news == savemove.AGAIN:
                return False
        if self.merge:
            self.sent.notes += self.merge.notes
            self.merge = None
        # AGAIN after a push: the next save finds it on the server.
        self.sent.news = None if news == savemove.AGAIN else news
        if not news and self.sent.there and base:
            self.sent.notes += savekeys.arrived(self.clone, base, self.sent.there)
        return True

    def _follow(self, to):
        clone, there = self.clone, self.sent.there
        with self._folder_lock():
            self._undisturbed()
            before = clone.head()
            bad = savemove.move(clone, to, self.team, self._say, self.stays,
                                self.note["branch"])
            if bad:
                return bad
            with contextlib.suppress(OSError, gitenv.GitError):  # it is all here
                if there:
                    savebranch.keep(clone, self.note, state=there)
                    saverundo.run(clone, "update-ref", "-m", saveagain.TITLE,
                                  savebranch.tracking(self.note), there)
                if before != to:
                    self._brought(gitobjects.changed(clone.top, before, to))
        return None

    def _brought(self, files):
        """These files of the others are in the folder now, their lists are old."""
        self.sent.came += len(files)
        for folder, skills in savelists.touched(self.clone, files).items():
            self.moved[folder] = self.moved.get(folder, False) or skills

    # --- afterwards
    def check(self):
        """"Sent" has to be true for each file that the command has written: it is on
        the server with its text or a newer one, or a person was told why not.
        """
        saved, sent, clone = self.saved, self.sent, self.clone
        if not saved or not saved.wrote or sent.state != "sent":
            return
        self._laid_by_another()
        self._still_there()
        if saved.commit and gitobjects.contains(clone.top, sent.there, saved.commit):
            return
        told = {f for _, parts in sent.notes for f in _listed(parts.get("file"))}
        wrote = {path: text for path, text in saved.wrote.items()
                 if path not in saved.out | sent.out | told}
        at = {path: self.view.follow(path) if self.view else path for path in wrote}
        there = gitobjects.texts(clone.top, sent.there, filter(None, at.values()))
        missing = [path for path, text in wrote.items()
                   if not self._holds(path, text, there.get(at[path]))]
        if missing:
            sent.state = "here"
            sent.why = ("waiting", dict(reason="%s is not on the server" % missing[0]))

    def _has_lost(self, path, folder):
        """Is it my text that lies in this entry of the shelf, and not on the server?"""
        same, mine = gitobjects.same, self.saved.wrote[path]
        at = self.view.follow(path) if self.view else path
        there = gitobjects.texts(self.clone.top, self.sent.there, [at])[at] if at else None
        if mine is not None and same(shelf.text_of(folder, path)) == same(mine):
            return there is None or same(there) != same(mine)
        return not self._holds(path, mine, there)

    def _holds(self, path, text, there):
        """Is it the same text, or one into which mine was joined?"""
        same, saved = gitobjects.same, self.saved
        if text is None or there is None:
            return text is there
        if same(text) == same(there):
            return True
        base = saved.commit and gitenv.asked(
            self.clone.top, "merge-base", saved.commit, self.sent.there)
        old = gitobjects.texts(self.clone.top, base, [path])[path] if base else b""
        return savemerge.join(self.clone, text, old, there)[0] == there

    def _still_there(self):
        """A note that the command has deleted, and the server has it all the same: for
        somebody has changed it. That deletion is not sent.
        """
        gone = {path: self.view.follow(path) if self.view else path
                for path, text in self.saved.wrote.items()
                if text is None and path not in self.saved.out}
        there = gitobjects.texts(self.clone.top, self.sent.there, filter(None, gone.values()))
        told = {f for situation, parts in self.sent.notes if situation.startswith("stays")
                for f in _listed(parts.get("file"))}
        for path, at in gone.items():
            if there.get(at) is not None:
                self.sent.out.add(path)
                if at not in told:
                    self._say("stays", file=path)

    def _laid_by_another(self):
        """Another save has laid a text of this command on the shelf meanwhile. The shelf
        is one for all clones of a person: an entry with this file can hold the text of
        another clone.
        """
        told = {parts.get("shelf") for _, parts in self.sent.notes}
        wrote = self.saved.wrote
        for folder in shelf.lying(self.clone, self.team):
            number = os.path.basename(folder)
            if int(number) > self.saved.began and folder not in told \
                    and not shelf.slip(folder):
                mine = [f for f in shelf.held_in(folder)
                        if f in wrote and self._has_lost(f, folder)]
                if mine:
                    self._say("lost a conflict", file=mine, shelf=folder, number=number)


def _listed(value):
    return [value] if isinstance(value, str) else value or []


def _as_news(exc):
    """Why the news wait, if the folder could not even be asked."""
    if isinstance(exc, gitenv.Busy):
        return "news, other save", {}
    if isinstance(exc, NotYet) and "clash" in exc.parts:
        return "news, git", dict(reason="git has left both texts of a clash in %s"
                                 % exc.parts["clash"])
    if isinstance(exc, NotYet) and "open" in exc.parts:
        return "news, git", dict(reason="branch %s is open" % exc.parts["open"])
    return "news, git", dict(reason=saver.reason_of(exc))


# --- the words ---------------------------------------------------------------
def _rounds(at_work, limit):
    """Everything under the lock for sending; NotYet if something stops it."""
    clone, began = at_work.clone, time.monotonic()
    more = savebranch.larger(clone)
    if more:
        raise savebranch.not_sent(clone, more)
    home = savebranch.home(clone)
    if not home:
        raise savebranch.unknown(clone)
    if not home["remote"]:
        at_work.sent.state = "alone"
        return
    with gitenv.Lock(clone.send_lock, limit or WAIT):
        with gitenv.Lock(clone.save_lock, limit or WAIT):
            at_work.note = savebranch.noted(clone)
            at_work.refusals.update([at_work.note.get("refused") or (None, 0)])
        for left in glob.glob(glob.escape(clone.memfor) + "/tmp-*"):
            with contextlib.suppress(OSError):
                if time.time() - os.lstat(left).st_mtime > _LEFT_OVER:
                    shutil.rmtree(left)
        if limit:  # who has waited long for the lock still gets a third
            waited = time.monotonic() - began
            at_work.end = time.monotonic() + max(limit / 3, limit - waited)
        at_work.go()
        with contextlib.suppress(OSError, gitenv.GitError, gitenv.Busy):
            with gitenv.Lock(clone.save_lock, WAIT):
                shelfcopy.sent(clone, at_work.team)


def send(folder, team=None, saved=None, me=None, runs=(), limit=WAIT, may_push=True,
         as_one=False):
    """Send all that is in git here, and bring the news of the others -> Sent.

    folder    of the memory, as for saver.save
    team      whose save this is, None for a flat memory and for all
    saved     the saver.Answer before it: then "sent" is checked for its files
    me        fetchedlook.Me, who asks; None: no question about locks and members
    runs      the numbers of the runs of this computer
    limit     seconds, None for what a person has typed: that takes as long as it takes
    may_push  False: only receive, nothing leaves this computer
    as_one    make one commit of all that is unsent first, with the last texts
    """
    clone = gitenv.Clone(folder)
    if not clone.known:
        out = Sent("here" if clone.broken else "alone")
        out.why = ("waiting", dict(reason=clone.broken)) if clone.broken else None
        return out
    if saver.is_engine(clone):
        return Sent("refused")
    at_work = _Send(clone, team, saved, me, runs, may_push, as_one)
    out = at_work.sent
    try:
        _rounds(at_work, limit)
        at_work.check()
    except NotYet as exc:
        out.why = exc.situation, exc.parts
    except gitenv.Busy as exc:
        out.why = "waiting", dict(reason="%s (%s)" % (_FASTER, str(exc).strip()))
    except Exception as exc:  # whatever it is, the note is written and in git
        out.why = "waiting", dict(reason=saver.reason_of(exc))
    finally:
        at_work.forget()
    emptymerge.tell(clone, at_work._say)
    out.notes += savelists.renew(clone, at_work.moved)
    out.rebuilt = bool(at_work.moved)
    return out


def pull(folder, team=None, me=None, runs=(), limit=None):
    """`kb-git pull`: receive all that is new, send nothing -> Sent."""
    return send(folder, team, me=me, runs=runs, limit=limit, may_push=False)


_EXPORTS = [
    "WAIT",
    "Sent",
    "send",
    "pull",
]

__all__ = list(_EXPORTS)
