"""agentware_lib.ops.saver — save: what a team has written goes into git, on this computer (layer: ops).

Owns: save(), one save under the clone's save lock, and its Answer; what has to
leave git first (_tidy); and lies(), the sentence about the shelf that ends every answer.
Does NOT own: which files go and which deletions wait (agentware_lib.ops.savelist);
what is written and cannot go into git now, asked without a lock
(agentware_lib.ops.savewaits); the look for keys (agentware_lib.ops.savekeys); what a hook adds to a commit
(agentware_lib.ops.saveadded), refuses, or does after it (agentware_lib.ops.hookadds); what waits for a person's word (agentware_lib.ops.savehidden);
the copy of what git may throw away (agentware_lib.ops.savecopy); on which branch
the memory is kept (agentware_lib.ops.savebranch); sending and receiving; the
sentences (agentware_lib.core.say); the lock of the index, which the writer holds.
Layer deps: ops -> core (kblayout, notenames, paths) and ops (emptymerge, fetchedlook, gitenv,
gitobjects, hookadds, keyscan, saveadded, savebranch, savecopy, savehidden, savehome, saveindex,
savekeys, savelist, savemove, saverundo, shelf, shelfcopy).
Fan-in: 0 (modules that import this; see catalog/modules.json depended_on_by; regen: python3 tests/_manifest_gen.py --write).

A save never raises for something that git, a hook or the disk says no to: the note
is written, and the answer says where it is and why it is not further. Nothing is
guessed: where two things could be meant, a person is asked once.
"""

import os
import re
import time
import traceback

import agentware_lib.core.kblayout as kblayout
import agentware_lib.core.notenames as notenames
import agentware_lib.core.paths as paths
import agentware_lib.ops.emptymerge as emptymerge
import agentware_lib.ops.fetchedlook as fetchedlook
import agentware_lib.ops.gitenv as gitenv
import agentware_lib.ops.gitobjects as gitobjects
import agentware_lib.ops.keyscan as keyscan
import agentware_lib.ops.saveadded as saveadded
import agentware_lib.ops.savebranch as savebranch
import agentware_lib.ops.savecopy as savecopy
import agentware_lib.ops.hookadds as hookadds
import agentware_lib.ops.savehidden as savehidden
import agentware_lib.ops.savehome as savehome
import agentware_lib.ops.saveindex as saveindex
import agentware_lib.ops.savekeys as savekeys
import agentware_lib.ops.savelist as savelist
import agentware_lib.ops.savemove as savemove
import agentware_lib.ops.saverundo as saverundo
import agentware_lib.ops.shelf as shelf
import agentware_lib.ops.shelfcopy as shelfcopy
from agentware_lib.ops.gitenv import FED, NotYet, feed
from agentware_lib.ops.savelist import LITERAL

WAIT = 45           # seconds for another save that is at work
LOOKS = 5           # so often a list is made again because a file has gone
_NOTHING = re.compile(rb"^(nothing to commit|nothing added|no changes added)", re.M)
FAULT = "memfor itself has failed"
#: [(kind of error, its trace)] of this process, for whoever writes it into the log.
FAULTS = []


class Refused(Exception):
    """This save must not be made at all; the text says why."""


class _GoneAgain(Exception):
    """A listed file is no longer there."""


class _Begun(NotYet):
    """A person has begun something in the middle of this save."""

    def __init__(self):
        super().__init__("not in git", reason=saverundo.BUSY)


class Answer:
    """What became of a save.

    state   "here" (in git on this computer), "folder" (only written) or "refused"
    notes   [(situation, parts)] for core.say.saved, what a person has to know
    commit  the commit that holds it, None if there is none
    new     True if this save has made a commit
    failed  True if something of it could not be committed and should have been
    aside   (situation, parts): the sentence about the shelf, None if nothing lies
            there. It is said last, whatever became of the save

    For the send that comes after it:
    wrote   {git's name of a file: the text that the command wrote, None: deleted}
    out     the files that are not in git with their text, `stays` {file: why}
    began   when the save began, in the numbers of the shelf
    came    the files of the others that a cut move has brought after all
    team    whose save it was: the team can have another name by now
    """

    def __init__(self, state, notes=(), commit=None, new=False, failed=False):
        self.state, self.notes = state, list(notes)
        self.commit, self.new, self.failed = commit, new, failed
        self.aside, self.added = None, ()  # added: the new files that a person has staged
        self.wrote, self.out, self.stays, self.began = {}, set(), {}, 0
        self.came, self.team = [], None


class _Job:
    """One save at work."""

    def __init__(self, clone, team, area, title, beside=()):
        self.team, self.title, self.beside = team, title, beside
        savebranch.narrow(clone)
        # Not only a part of the team's folder, nor all teams at once.
        self.whole = area is None and bool(team or clone.flat)
        self.area = (clone.folder(team) if self.whole
                     else clone.pre + (area.strip("/") + "/" if area else ""))
        self.on = None        # the memory's branch, None in a larger repository
        self.opened = None    # the branch that is open
        self.notes = []
        self.wrote, self.before = {}, {}  # {file: its text}, by the command; in git
        self.commit, self.new, self.failed = None, False, False
        self.out = set()      # files that are not in git with their text
        self.stays = {}       # {file: why it cannot go into git}
        self.waits, self.his, self.shut = None, {}, {}  # see savehidden.Waits
        self.forced = set()   # staged against an ignore list: savehidden.against_a_list
        self.held, self.came, self.added = {}, [], ()  # {new file: its text}; see Answer
        self.after = None     # the person's post-commit hook, if this save commits

    def say(self, situation, **parts):
        self.notes.append((situation, parts))

    def no_copy(self, without):
        """`without`: [(file that git may throw away, why it has no copy)]."""
        if without:
            self.say("no copy", file=[f for f, _ in without], why=without[0][1])


# --- the steps of git --------------------------------------------------------
def _stage(clone, files, front):
    done = saverundo.run(clone, LITERAL, *front, "add", "-f", *FED, inp=feed(files))
    if b"did not match any" in done.stderr:
        raise _GoneAgain()
    # Below 0 git was killed: no file is to blame, and none for another git.
    if saverundo.is_busy(done) or done.returncode < 0:
        raise NotYet("not in git", reason=gitenv.why(done))
    return gitenv.why(done) if done.returncode else None


def _committer(clone, job, made, front, look):
    """The function that makes one commit with these files, for hookadds.sift(). Its title names
    only what goes: a hook may have refused a file for its name. And no key: a file can
    have an old name that looks like one, and the title goes to everybody.

    Without LITERAL: git would hand it on to the hooks, and a hook that asks for
    `'*.md'` would see no note at all.
    """
    hooks = clone.for_my_text()
    job.after = after = hookadds.PostCommit(clone, hooks)
    front = (*clone.who(), *hooks, *front, "-c", "core.logAllRefUpdates=always", *after.front)

    def go(files):
        if len(files) < len(made.files):
            made.begin(files)
        title = keyscan.without(job.title(sorted(files)))
        for _ in range(LOOKS):
            if saverundo.opened(clone) and not emptymerge.ended(clone):
                raise _Begun()
            saveindex.alone(clone)
            with saverundo.own_words(clone):
                done = saverundo.run(
                    clone, *front, "commit", "-q", "-m", title, "-m", gitobjects.MARK, *FED,
                    inp=feed(files, b":(literal)"), env={**made.environment(), **after.env})
            if done.returncode in (0, 1) or not emptymerge.ended(clone):
                break  # else a merge has met our lock right before the commit
        if done.returncode == 1 and _NOTHING.search(done.stdout):
            return None
        if not done.returncode:
            after.made()
            made.one_more(look)
        return _refusal(clone, done)

    return go


def _refusal(clone, done):
    """Why a hook says no, None if git has made the commit. git ends with 1 for a hook; all
    else is no matter of the text, and nothing goes now.
    """
    if done.returncode not in (0, 1) or saverundo.is_busy(done):
        if saverundo.opened(clone):
            raise _Begun()
        raise NotYet("not in git", reason=gitenv.why(done))
    return gitenv.why(done) if done.returncode else None


# --- before anything is added ------------------------------------------------
def _forced(clone, job):
    """The files that a person has staged against an ignore list, each named once."""
    forced, new = savehidden.against_a_list(clone, job.added)
    job.forced = set(forced)
    for f in new:
        job.say("left out, ignored", file=f, path=f, folder=savebranch.where(clone))


def _tidy(clone, job):
    """What must leave git leaves it, and nothing that lies staged in the memory is
    taken along -> all that git has of the memory.

    In this order: until the commit is there, what a person has taken out stays so in
    git's index, or a kill in between would put it back.
    """
    head = clone.head()
    rows = gitenv.names(clone.top, "diff-index", "--cached", "-z", "--name-status",
                        "--no-renames", head or gitobjects.nothing(clone.top), "--",
                        *clone.mem)
    staged, by_kind = rows[1::2], {}
    for kind, f in zip(rows[0::2], staged):
        by_kind.setdefault(kind, []).append(f)
    job.added, gone = by_kind.get("A", ()), by_kind.pop("D", [])
    job.waits = savehidden.Waits(clone, head)
    # What waits for a person's word stays staged: that is his word, and he can take it
    # back. Nothing goes along with it, for each commit names its files.
    job.his = job.waits.hold(sum(by_kind.values(), []), word=False)
    by_hand, half = savehidden.taken_out(clone, gone)
    local = sorted(f for f in job.waits.tracked() if notenames.local(clone.inner(f)))
    old = local + by_hand
    if old:
        commit = gitobjects.make(clone, head, dict.fromkeys(old), [head],
                                 "chore(kb): files leave git, they stay in the folder")
        saverundo.unstage(clone, old, commit)
        saveindex.place(clone)
        saverundo.must(clone, "update-ref", "-m", "memfor save", "HEAD", commit, head)
        job.new = True
    if by_hand:
        job.say("out of git", file=by_hand)
    _forced(clone, job)
    stay = {*half, *old, *job.his, *job.forced}
    saverundo.unstage(clone, [f for f in staged if f not in stay])
    mine = clone.folder(job.team) if job.team or clone.flat else job.area
    if any(f.startswith(mine) for f in local):  # else each git status shows them
        kblayout._ensure_kb_gitignore(clone.on_disk(mine))
    return [f for f in gitenv.names(clone.top, "ls-files", "-z", "--", *clone.mem)
            if f not in job.forced]


# --- one save ----------------------------------------------------------------
def _emptied(clone, job, go, known):
    """The deletions that wait because all notes of the team are gone at once."""
    hold = savelist.emptied(clone, job.team, job.area, go, known, job.wrote,
                            job.whole)
    if hold and job.team and not clone.flat:
        job.say("notes gone", n=len(hold), path="teams/" + job.team,
                folder=savebranch.where(clone))
    elif hold:
        job.say("notes gone, all", n=len(hold), path=".",
                folder=savebranch.where(clone))
    return hold


def _nothing_open(clone, job):
    """NotYet if a person has something open; what this save has goes to the shelf then."""
    emptymerge.ended(clone)
    work = saverundo.opened(clone)
    if work:
        refusal, without = savecopy.meanwhile(clone, job.team, job.area, work)
        job.no_copy(without)
        raise refusal


def _ready(clone, job):
    """Nothing stands in the way -> the memory's branch, None in a larger repository."""
    _nothing_open(clone, job)
    opened = job.opened = clone.branch()
    if opened is None:
        raise savebranch.elsewhere(clone, None, None)
    job.came = savemove.settle(clone, job.say)
    hookadds.settle(clone)
    if not savebranch.larger(clone):
        job.on = savebranch.noted(clone)["branch"]
        if opened != job.on:
            raise savebranch.elsewhere(clone, opened, job.on)
    saveadded.settle(clone, job.say)
    savehome.bring(clone, job)
    if savelist.lost_id(clone, job.team):
        raise NotYet("lost folder", path="teams/" + job.team,
                     folder=savebranch.where(clone))


def _staged(clone, job, known, names):
    """List the files, look for keys in them and add them -> (go, no, the Look, the last
    commit before them). If a person pulls in between, the look begins again.
    """
    for _ in range(LOOKS):
        go, no = savelist.listed(clone, job.area, known, job.beside, names)
        job.shut = shut = job.waits.hold(go)
        look = savekeys.look(clone, [f for f in go if f not in shut])
        no += [*shut.items()] + [(f, savekeys.WHY) for f in look.keys]
        go = [f for f in go if f not in look.keys and f not in shut]
        if go:
            job.title(sorted(go))  # it may say that this save must not be made
        job.held = savecopy.texts(clone, set(go).difference(known))
        try:
            no += hookadds.sift(go, lambda part: _stage(clone, part, savelist.must_work(names)))
            was = _tip(clone, job)  # HEAD can be another branch by now
            if was == job.waits.at:
                job.waits.note(go, names)
                return go, no, look, was
            # Not what a person has added: that it is staged is his word.
            saverundo.unstage(clone, [f for f in go if f not in job.his])
            job.waits = savehidden.Waits(clone)
        except _GoneAgain:
            pass  # look again
    raise NotYet("not in git", reason="files come and go in %s" % (job.area or "."))


def _committed(clone, commit, go, held, no):
    """The commits -> [(file, reason)] of what the hook refuses. `commit`: see _committer.

    `held` grows by the deletions that wait because the hook refuses the new name.
    """
    gone = savelist.missing(clone, go)
    if not gone:
        return hookadds.sift(go, commit)
    if commit(go) is None:
        return []
    # Refused: first what is there, then the deletions, without those of a note
    # whose new name was refused.
    bad = hookadds.sift([f for f in go if f not in set(gone)], commit)
    held.update(savelist.only_renamed(clone, gone, bad))
    return bad + hookadds.sift([f for f in gone if f not in held], commit)


def _waiting_deletions(clone, job, go, no, known):
    """({note: the left-out file it waits for}, the notes that wait because all are
    gone at once). `no` grows by the files of other teams that hold one.
    """
    gone = savelist.missing(clone, go)
    no += savelist.carried_away(clone, job.area, gone)
    held = dict(savelist.named_badly(clone, gone, no, known))
    held.update(savelist.only_renamed(clone, gone, no))
    # That all are gone at once is asked about all of them, whatever holds one or two.
    return held, set() if gone and held.keys() >= set(gone) else _emptied(
        clone, job, go, known)


def _tip(clone, job):
    """The last commit of the memory's branch; in a larger repository, of the open one."""
    return (gitenv.asked(clone.top, "rev-parse", "-q", "--verify", job.on)
            if job.on else clone.head())


def _in_the_index(clone, go, no, known, was):
    """-> (those of `go` that differ from the last commit, those of them that are staged
    with a text, all that git has or gets).
    `no` grows by what a person has begun to take out of git at this moment.
    """
    rows = gitenv.names(clone.top, "diff", "--cached", "-z", "--name-status",
                        "--no-renames", was or gitobjects.nothing(clone.top), "--",
                        *clone.mem)
    there = dict(zip(rows[1::2], rows[0::2]))
    have = set(known).union(there)
    go = sorted(set(clone.spelled(go, have)).intersection(there)
                - set(clone.spelled([f for f, _ in no], have)))
    half = [f for f in go if there[f] == "D" and savelist.is_file(clone, f)]
    if half:
        half = {f for some in savehidden.taken_out(clone, half) for f in some}
        no += [(f, savelist.HALF_OUT) for f in sorted(half)]
    go = [f for f in go if f not in half]
    return go, [f for f in go if there[f] != "D"], have


def _landed(clone, job, was, done, made):
    """The commit is on the memory's branch, or the save ends here with a copy."""
    now = clone.branch()
    job.notes += made.strays() if now != job.opened else []
    if job.on and (now != job.on or done and job.commit == was):
        refusal, without = savecopy.landed(clone, job.team, job.on, was, done)
        job.no_copy(without)
        if refusal:
            raise refusal


def _commit(clone, job, index):
    """All that this team has changed goes into git. The save lock is held, and the index
    is ours: see saveindex.held().
    """
    _ready(clone, job)
    known = _tidy(clone, job)
    job.beside = [*job.beside, *savelist.old_name(clone, job.team, known)]
    before = hookadds.staged(clone)
    names = savelist.filters(clone)
    go, no, look, was = _staged(clone, job, known, names)
    held, empty = _waiting_deletions(clone, job, go, no, known)
    go = [f for f in go if f not in held and f not in empty]
    no += [(f, savelist.IGNORED) for f in savelist.hidden(
        clone, job.area, savelist.missing(clone, go), job.forced)]
    go, here, have = _in_the_index(clone, go, no, known, was)
    saverundo.unstage(clone, list(held) + sorted(empty))
    made, refused = saveadded.Commits(clone, was, job.opened, job.area, go, here=here), []
    with hookadds.own(clone, set(here).difference(known, job.added)):
        if go:
            made.stays = {f for f, _ in no}
            made.begin()
            index.place()
            refused = _committed(clone, _committer(
                clone, job, made, savelist.must_work(names), look), go, held, no)
        saverundo.unstage(clone, [f for f, _ in refused] + list(held))
        if go:
            hookadds.put_back(clone, before)
        index.keep()
    job.commit = _tip(clone, job)
    done = [f for f in go if f not in dict(refused) and f not in held]
    _landed(clone, job, was, done, made)
    if go:
        stays = {f for f, _ in no + refused} | set(held) | empty
        late, anew = made.look_back(look, stays)
        if anew:
            job.commit = _tip(clone, job)
            job.notes += made.strays()
        no += [(f, savekeys.WHY) for f in late]
        made.end()
    job.new = job.new or job.commit != was
    _tell_all(job, look, done, no, refused, held)
    job.failed = bool(refused)
    job.out = set(clone.spelled([f for f, _ in no + refused], have)) | set(held) | empty
    job.stays = dict(no + refused)
    _check_written(clone, job, have)


def _tell_all(job, look, done, no, refused, held):
    """Keys first: whoever has written one has to act."""
    job.notes += look.key_notes() + look.password_notes(done)
    _tell(job, "left out", [row for row in no if row[0] not in look.keys], held)
    _tell(job, "hook refuses", refused, held)


def _tell(job, situation, files, held):
    """The first file that stays out, and how many more; one that holds the text of
    a missing note comes first, with the names that stay for the others. One that lies
    outside of memfor's folders comes last: it may lie there for ever.
    """
    files = sorted(files, key=lambda row: (
        row[0] not in held.values(), row[1] == savelist.OUTSIDE))
    if not files:
        return
    first, why = files[0]
    parts = dict(file=[f for f, _ in files],
                 **{"why" if situation == "left out" else "reason": why})
    notes = sorted(f for f, holder in held.items() if holder == first)
    if notes:
        job.say(situation + ", renamed", notes=notes, n=len(notes), **parts)
    else:
        job.say(situation, **parts)


def _check_written(clone, job, have):
    """What the command wrote must stand in git, or something newer; not only what
    lies there now.
    """
    wrote, before = (savelist.texts_as_git(clone, texts, have) for texts in (job.wrote, job.before))
    now = gitobjects.texts(clone.top, job.commit, wrote)
    for path, text in wrote.items():
        if (path not in job.out and now[path] in (before[path], None)
                and gitobjects.same(now[path]) != gitobjects.same(text)):
            job.out.add(path)
            if not savecopy.undone(clone, path, text, before[path]):  # else it is kept
                job.say("left out", file=path, why=savelist.not_taken(clone, path, text))
    job.wrote = wrote


def reason_of(exc):
    """The reason in one line. An error that nobody expected is named as memfor's
    own, and its trace is kept in FAULTS.
    """
    if isinstance(exc, OSError):
        return exc.strerror or str(exc)
    if isinstance(exc, (gitenv.GitError, NotYet, gitenv.Busy)):
        return str(exc)
    FAULTS.append((type(exc).__name__, "".join(
        traceback.format_exception(type(exc), exc, exc.__traceback__))))
    return "%s (%s)" % (FAULT, type(exc).__name__)


def is_engine(clone):
    """Is this the engine's own repository? Nothing is ever saved into that."""
    engine = gitenv.Clone(paths.REPO_ROOT)
    return clone.known and engine.known and (
        os.path.realpath(clone.common) == os.path.realpath(engine.common))


def _plain_title(team):
    return lambda files: "chore(%s): save" % (team or "memory")


def save(folder, team, wrote=None, area=None, title=None, limit=WAIT, beside=()):
    """Commit what was written in this memory -> Answer.

    folder  the folder of the memory: the one that holds `teams/`, or a flat memory
    team    the name of the team, None for a flat memory, for `shared` and for all
    wrote   {path inside the repository: its bytes, or None for deleted} by the
            command that saves. The writer knows the text, the folder may have
            changed since
    area    only this part of the memory, for instance `teams/ui/fleet`
    title   title(files) -> the first line of the commit; it may raise Refused
    beside  files of no team that go along, as git names them: see savelist.listed
    """
    clone = gitenv.Clone(folder)
    if team and not os.path.isdir(os.path.join(folder, "teams", team)) \
            and fetchedlook.name_now(clone, team) in (team, None):
        raise FileNotFoundError("no team folder %s" % team)
    if clone.broken:
        return Answer("folder", [("not in git", {"reason": clone.broken})], failed=True)
    if not clone.known:  # no git, or no repository: on this computer only
        return Answer("here")
    if is_engine(clone):
        return Answer("refused", failed=True)
    began = time.time_ns()
    job = _Job(clone, team, area, title or _plain_title(team), beside)
    answer = _saved(clone, job, wrote, limit)
    if job.after and job.after.due:  # now that no lock is held any more
        job.after.run(lambda: gitenv.Lock(clone.save_lock, limit))
    answer.wrote, answer.out, answer.stays = job.wrote, job.out, job.stays
    answer.began, answer.aside, answer.came = began, _lies(clone, job.team), job.came
    answer.team = job.team
    answer.added = job.added
    return answer


def _commit_and_look(clone, job):
    """The commit, then the copies on the shelf: has git their text by now?"""
    late = None
    try:
        try:
            with saveindex.held(clone) as index:
                _commit(clone, job, index)
        except (_Begun, saveindex.Open):  # the copy of the index is gone, if there was one
            _nothing_open(clone, job)
            raise
    except NotYet as exc:
        late = exc
    job.no_copy(savecopy.vanished(clone, job.team, {**job.held, **job.wrote}, job.before,
                                  _tip(clone, job)))
    try:
        shelfcopy.look(clone, job.team, job.say)
    except Exception as exc:  # whatever it is, the commit is made all the same
        job.say("shelf fails", reason=reason_of(exc))
    emptymerge.tell(clone, job.say)
    if late:
        raise late


def _lies(clone, team):
    try:
        return shelf.lies(clone, team)
    except Exception as exc:  # a shelf that cannot be read ends no save
        return "shelf fails", dict(reason=reason_of(exc))


def _saved(clone, job, wrote, limit):
    """The save itself, under its lock -> Answer, whatever goes wrong."""
    try:
        if not os.path.exists(clone.branch_note) and (old := gitenv.too_old()):
            raise NotYet("not in git", reason=old)
        with gitenv.Lock(clone.save_lock, limit):
            if wrote:
                have = gitenv.names(clone.top, "ls-files", "-z", "--", *clone.mem)
                job.wrote = savelist.texts_as_git(clone, wrote, have)
                job.before = gitobjects.texts(clone.top, clone.head(), job.wrote)
            _commit_and_look(clone, job)
    except Refused:
        return Answer("refused", job.notes, failed=True)
    except gitenv.Busy as exc:
        job.say("not in git", reason="another save is at work (%s)" % str(exc).strip())
        return Answer("folder", job.notes, failed=True)
    except NotYet as exc:
        job.notes.insert(0, (exc.situation, exc.parts))
        return Answer("folder", job.notes, failed=True)
    except Exception as exc:  # whatever it is, the note is written
        job.say("not in git", reason=reason_of(exc))
        return Answer("folder", job.notes, failed=True)
    out = job.out & set(job.wrote) if job.wrote else job.out
    return Answer("folder" if out else "here", job.notes, job.commit, job.new, job.failed)


# --- asked without a lock ----------------------------------------------------
def lies(folder, team):
    """The sentence about the shelf for the status and the start of a chat:
    (situation, parts), or None. A save has it as `.aside`.
    """
    clone = gitenv.Clone(folder)
    return _lies(clone, team) if clone.known else None


_EXPORTS = [
    "FAULT",
    "Refused",
    "Answer",
    "is_engine",
    "reason_of",
    "save",
    "lies",
]

__all__ = list(_EXPORTS)
