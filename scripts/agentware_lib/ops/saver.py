"""agentware_lib.ops.saver — save: what a team has written goes into git, on this computer (layer: ops).

Owns: save(), one save under the clone's save lock, and its Answer; what has to
leave git first (_tidy); the refusal of a hook, looked for by halves (sift);
waiting(), what is written and cannot go into git now, asked without a lock; and
lies(), the sentence about the shelf that ends every answer.
Does NOT own: which files go and which deletions wait (agentware_lib.ops.savelist);
the look for keys (agentware_lib.ops.savekeys);
the copy of what git may throw away (agentware_lib.ops.savecopy); on which branch
the memory is kept (agentware_lib.ops.savebranch); sending and receiving; the
sentences (agentware_lib.core.say); the lock of the index, which the writer holds.
Layer deps: ops -> core (kblayout, notenames, paths) and ops (gitenv, gitobjects,
savebranch, savecopy, savekeys, savelist, savemove, saverundo, shelf, shelfcopy).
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
import agentware_lib.ops.gitenv as gitenv
import agentware_lib.ops.gitobjects as gitobjects
import agentware_lib.ops.savebranch as savebranch
import agentware_lib.ops.savecopy as savecopy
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
_REFUSALS = 15      # so many and no success: it is no matter of one file
_NOTHING = re.compile(rb"^(nothing to commit|nothing added|no changes added)", re.M)
FAULT = "memfor itself has failed"
#: [(kind of error, its trace)] of this process, for whoever writes it into the log.
FAULTS = []


class Refused(Exception):
    """This save must not be made at all; the text says why."""


class _GoneAgain(Exception):
    """A listed file is no longer there."""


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
    """

    def __init__(self, state, notes=(), commit=None, new=False, failed=False):
        self.state, self.notes = state, list(notes)
        self.commit, self.new, self.failed = commit, new, failed
        self.aside = None
        self.wrote, self.out, self.stays, self.began = {}, set(), {}, 0
        self.came = []


class _Job:
    """One save at work."""

    def __init__(self, clone, team, area, title, beside=()):
        self.team, self.title, self.beside = team, title, beside
        # Not only a part of the team's folder, nor all teams at once.
        self.whole = area is None and bool(team or clone.flat)
        self.area = (clone.folder(team) if self.whole
                     else clone.pre + (area.strip("/") + "/" if area else ""))
        self.on = None        # the memory's branch, None in a larger repository
        self.notes = []
        self.wrote, self.before = {}, {}  # {file: its text}, by the command; in git
        self.commit, self.new, self.failed = None, False, False
        self.out = set()      # files that are not in git with their text
        self.stays = {}       # {file: why it cannot go into git}
        self.came = []        # see Answer

    def say(self, situation, **parts):
        self.notes.append((situation, parts))

    def no_copy(self, without):
        """`without`: [(file that git may throw away, why it has no copy)]."""
        if without:
            self.say("no copy", file=[f for f, _ in without], why=without[0][1])


# --- the steps of git --------------------------------------------------------
def sift(files, go):
    """go(files) -> None or the reason of a refusal; -> [(file, reason)].

    What is refused is looked for by halves, the large ones first, so that one
    text does not hold up the others.
    """
    todo, no, passed = [files], [], False
    while todo:
        part = todo.pop(0)
        bad = go(part) if part else None
        if not bad:
            passed = passed or bool(part)
        elif len(part) == 1:
            no.append((part[0], bad))
        elif not passed and len(no) + len(todo) >= _REFUSALS - 1:
            raise NotYet("hook refuses", reason=bad)
        else:
            middle = len(part) // 2
            todo += [part[:middle], part[middle:]]
    return no


def _stage(clone, files):
    done = saverundo.run(clone, LITERAL, "add", "-f", *FED, inp=feed(files))
    if b"did not match any" in done.stderr:
        raise _GoneAgain()
    # Below 0 git was killed: no file is to blame, and none for another git.
    if saverundo.is_busy(done) or done.returncode < 0:
        raise NotYet("not in git", reason=gitenv.why(done))
    return gitenv.why(done) if done.returncode else None


def _committer(clone, title):
    """The function that makes one commit with these files, for sift().

    Without LITERAL: git would hand it on to the hooks, and a hook that asks for
    `'*.md'` would see no note at all.
    """
    front = (*clone.who(), *clone.for_my_text())

    def go(files):
        done = saverundo.run(clone, *front, "commit", "-q", "-m", title, "-m",
                             gitobjects.MARK, *FED, inp=feed(files, b":(literal)"))
        if done.returncode == 1 and _NOTHING.search(done.stdout):
            return None
        # git ends with 1 if a hook says no. All else is no matter of the text.
        if done.returncode not in (0, 1) or saverundo.is_busy(done):
            raise NotYet("not in git", reason=gitenv.why(done))
        return gitenv.why(done) if done.returncode else None

    return go


def unstage(clone, files):
    """Exactly these: what a person takes out of git at this moment stays out."""
    if files:
        gitenv.git(clone.top, LITERAL, "reset", "-q", *FED, inp=feed(files), ok=False)


# --- before anything is added ------------------------------------------------
def _taken_out(clone, gone):
    """The files that a person has taken out of git by hand, among `gone`.

    `git rm --cached` and a line in .gitignore: the last commit has them, the index
    does not, they lie here and git ignores them. Without an index file nobody has
    taken out anything.
    """
    def here(path):  # not behind a link: there git gives no answer at all
        full = clone.on_disk(path)
        folder = os.path.join(os.path.realpath(clone.top), os.path.dirname(path))
        return (os.path.isfile(full) and os.path.realpath(os.path.dirname(full))
                == os.path.normpath(folder))

    out = [f for f in gone if here(f)]
    if not out or not os.path.exists(clone.own + "/index"):
        return []
    have = gitenv.names(clone.top, "ls-files", "-z", "--", *clone.mem)
    out = [f for f, spelled in zip(out, clone.spelled(out, have))
           if f == spelled and not notenames.local(clone.inner(f))]
    if not out:
        return []
    done = gitenv.git(clone.top, "check-ignore", "-z", "--stdin", inp=feed(out), ok=False)
    if done.returncode not in (0, 1):  # no answer is no "no"
        raise gitenv.GitError(gitenv.why(done))
    return [os.fsdecode(f) for f in done.stdout.split(b"\0") if f]


def _tidy(clone, job):
    """What must leave git leaves it, and nothing that lies staged in the memory is
    taken along -> all that git has of the memory.

    In this order: the commit comes before anything touches git's index, or a kill
    in between would put back what a person has taken out.
    """
    head = clone.head()
    rows = gitenv.names(clone.top, "diff-index", "--cached", "-z", "--name-status",
                        "--no-renames", head or gitobjects.nothing(clone.top), "--",
                        *clone.mem)
    staged = rows[1::2]
    by_hand = _taken_out(clone, [f for kind, f in zip(rows[0::2], staged) if kind == "D"])
    tracked = gitenv.names(clone.top, "ls-tree", "-r", "-z", "--full-tree",
                           "--name-only", head) if head else []
    local = [f for f in tracked if notenames.local(clone.inner(f))]
    old = local + by_hand
    if old:
        commit = gitobjects.make(clone, head, dict.fromkeys(old), [head],
                                 "chore(kb): files leave git, they stay in the folder")
        gitenv.git(clone.top, "update-ref", "-m", "memfor save", "HEAD", commit, head)
        job.new = True
    if by_hand:
        job.say("out of git", file=by_hand)
    unstage(clone, staged + old)
    mine = clone.folder(job.team) if job.team or clone.flat else job.area
    if any(f.startswith(mine) for f in local):  # else each git status shows them
        kblayout._ensure_kb_gitignore(clone.on_disk(mine))
    return gitenv.names(clone.top, "ls-files", "-z", "--", *clone.mem)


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


def _ready(clone, job):
    """Nothing stands in the way -> the memory's branch, None in a larger repository."""
    work = saverundo.opened(clone)
    if work:
        refusal, without = savecopy.meanwhile(clone, job.team, job.area, work)
        job.no_copy(without)
        raise refusal
    opened = clone.branch()
    if opened is None:
        raise savebranch.elsewhere(clone, None, None)
    job.came = savemove.settle(clone, job.say)
    if not savebranch.larger(clone):
        job.on = savebranch.noted(clone)["branch"]
        if opened != job.on:
            raise savebranch.elsewhere(clone, opened, job.on)
    if savelist.lost_id(clone, job.team):
        raise NotYet("lost folder", path="teams/" + job.team,
                     folder=savebranch.where(clone))


def _staged(clone, job, known):
    """List the files, look for keys in them and add them
    -> (go, no, the title of the commit, the Look).
    """
    for _ in range(LOOKS):
        go, no = savelist.listed(clone, job.area, known, job.beside)
        look = savekeys.look(clone, go)
        no += [(f, savekeys.WHY) for f in look.keys]
        go = [f for f in go if f not in look.keys]
        title = job.title(sorted(go)) if go else ""
        try:
            return go, no + sift(go, lambda part: _stage(clone, part)), title, look
        except _GoneAgain:
            pass  # look again
    raise NotYet("not in git", reason="files come and go in %s" % (job.area or "."))


def _committed(clone, title, go, held, no):
    """The commits -> [(file, reason)] of what the hook refuses.

    `held` grows by the deletions that wait because the hook refuses the new name.
    """
    commit = _committer(clone, title)
    gone = savelist.missing(clone, go)
    if not gone:
        return sift(go, commit)
    if commit(go) is None:
        return []
    # Refused: first what is there, then the deletions, without those of a note
    # whose new name was refused.
    bad = sift([f for f in go if f not in set(gone)], commit)
    held.update(savelist.only_renamed(clone, gone, bad))
    return bad + sift([f for f in gone if f not in held], commit)


def _waiting_deletions(clone, job, go, no, known):
    """({note: the left-out file it waits for}, the notes that wait because all are
    gone at once).
    """
    gone = savelist.missing(clone, go)
    held = dict(savelist.named_badly(clone, gone, no, known))
    held.update(savelist.only_renamed(clone, gone, no))
    return held, set() if held else _emptied(clone, job, go, known)


def _tip(clone, job):
    """The last commit of the memory's branch; in a larger repository, of the open one."""
    return (gitenv.asked(clone.top, "rev-parse", "-q", "--verify", job.on)
            if job.on else clone.head())


def _commit(clone, job):
    """All that this team has changed goes into git. The save lock is held."""
    _ready(clone, job)
    known = _tidy(clone, job)
    was = _tip(clone, job)  # HEAD can be another branch by now
    go, no, title, look = _staged(clone, job, known)
    held, empty = _waiting_deletions(clone, job, go, no, known)
    go = [f for f in go if f not in held and f not in empty]
    no += [(f, savelist.IGNORED) for f in savelist.hidden(
        clone, job.area, savelist.missing(clone, go))]
    there = set(gitenv.names(
        clone.top, "diff", "--cached", "-z", "--name-only", "--no-renames",
        was or gitobjects.nothing(clone.top), "--", *clone.mem))
    have = there | set(known)
    go = sorted(set(clone.spelled(go, have)) & there
                - set(clone.spelled([f for f, _ in no], have)))
    refused = _committed(clone, title, go, held, no)
    unstage(clone, [f for f, _ in refused] + list(held) + sorted(empty))
    job.commit = _tip(clone, job)
    done = [f for f in go if f not in dict(refused) and f not in held]
    if job.on and (clone.branch() != job.on or done and job.commit == was):
        refusal, without = savecopy.landed(clone, job.team, job.on, was, done)
        job.no_copy(without)
        if refusal:
            raise refusal
    no += _look_back(clone, job, was, title, look, done)
    job.new = job.new or job.commit != was
    _tell_all(job, look, done, no, refused, held)
    job.failed = bool(refused)
    job.out = set(clone.spelled([f for f, _ in no + refused], have)) | set(held) | empty
    job.stays = dict(no + refused)
    _check_written(clone, job, have)


def _look_back(clone, job, was, title, look, done):
    """`git commit` reads the files once more, and a hook can add others. If one was
    written since the look and has a key now, or if there are others, the commit is made
    anew without them: nobody has seen it yet -> [(file, why)].
    """
    if job.commit == was or not gitobjects.contains(clone.top, job.commit, was):
        return []  # the other one: a person has just taken something back
    more = savelist.added(clone, was, job.commit, done)
    if look.again(done, was, job.commit) is None and not more:
        return []
    rows = {f: now for f, (_, now)
            in gitobjects.changed(clone.top, was, job.commit).items()
            if f not in more and f not in look.keys}
    new = was if was and not rows else gitobjects.make(
        clone, was, rows, [was] if was else [], title)
    gitenv.git(clone.top, "update-ref", "-m", "memfor save", job.on or "HEAD", new,
               job.commit)
    job.commit = new
    late = [f for f in done if f in look.keys]
    unstage(clone, late)
    return [(f, savekeys.WHY) for f in late]


def _tell_all(job, look, done, no, refused, held):
    """Keys first: whoever has written one has to act."""
    job.notes += look.key_notes() + look.password_notes(done)
    _tell(job, "left out", [row for row in no if row[0] not in look.keys], held)
    _tell(job, "hook refuses", refused, held)


def _tell(job, situation, files, held):
    """The first file that stays out, and how many more; one that holds the text of
    a missing note comes first, with the names that stay for the others.
    """
    files = sorted(files, key=lambda row: row[0] not in held.values())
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
    wrote, before = _as_git(clone, job.wrote, have), _as_git(clone, job.before, have)
    now = gitobjects.texts(clone.top, job.commit, wrote)
    for path, text in wrote.items():
        if (path not in job.out and now[path] == before[path]
                and gitobjects.same(now[path]) != gitobjects.same(text)):
            job.out.add(path)
            ignored = gitenv.asked(clone.top, "check-ignore", "--no-index", "--", path)
            job.say("left out", file=path,
                    why=savelist.IGNORED if ignored else "it has gone from the folder")
    job.wrote = wrote


def _as_git(clone, texts, have):
    """{git's name: text}. A command that renames only the case hands over both
    names: the text counts, not the deletion of the other one.
    """
    out = {}
    for path, spelled in zip(texts, clone.spelled(texts, have)):
        out[spelled] = out.get(spelled) if texts[path] is None else texts[path]
    return out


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
    if team and not os.path.isdir(os.path.join(folder, "teams", team)):
        raise FileNotFoundError("no team folder %s" % team)
    clone = gitenv.Clone(folder)
    if clone.broken:
        return Answer("folder", [("not in git", {"reason": clone.broken})], failed=True)
    if not clone.known:  # no git, or no repository: on this computer only
        return Answer("here")
    if is_engine(clone):
        return Answer("refused", failed=True)
    began = time.time_ns()
    job = _Job(clone, team, area, title or _plain_title(team), beside)
    answer = _saved(clone, job, wrote, limit)
    answer.wrote, answer.out, answer.stays = job.wrote, job.out, job.stays
    answer.began, answer.aside, answer.came = began, _lies(clone, team), job.came
    return answer


def _commit_and_look(clone, job):
    """The commit, then the copies on the shelf: has git their text by now?"""
    late = None
    try:
        _commit(clone, job)
    except NotYet as exc:
        late = exc
    try:
        shelfcopy.look(clone, job.team, job.say)
    except Exception as exc:  # whatever it is, the commit is made all the same
        job.say("shelf fails", reason=reason_of(exc))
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
                job.wrote = _as_git(clone, wrote, have)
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


def waiting(folder, team, area=None):
    """What is written and cannot go into git now: (NotYet, [files]), or None.

    It asks no server, takes no lock and changes nothing. No files: git itself
    gives no answer.
    """
    clone = gitenv.Clone(folder)
    if not clone.known:
        return (NotYet("not in git", reason=clone.broken), []) if clone.broken else None
    try:
        bad = _stands_in_the_way(clone)
        if bad is None:
            return None
        job = _Job(clone, team, area, None)
        known = gitenv.names(clone.top, "ls-files", "-z", "--", *clone.mem)
        files = savelist.listed(clone, job.area, known)[0]
        return (bad, files) if files else None
    except (gitenv.GitError, OSError) as exc:
        return NotYet("not in git", reason=reason_of(exc)), []


def keys_waiting(folder, team, area=None):
    """The notes that stay out because they look like a key -> [(situation, parts)].
    Like waiting(): no server, no lock, no change.
    """
    clone = gitenv.Clone(folder)
    if not clone.known:
        return []
    try:
        known = gitenv.names(clone.top, "ls-files", "-z", "--", *clone.mem)
        files = savelist.listed(clone, _Job(clone, team, area, None).area, known)[0]
        return savekeys.look(clone, files).key_notes()
    except (gitenv.GitError, OSError):  # waiting() has told the reason
        return []


def _stands_in_the_way(clone):
    bad = saverundo.stopped(clone)
    if bad:
        return bad
    try:
        saverundo.cut(clone)  # one that can be read is put right by the next save
    except NotYet as exc:
        return exc
    kept, opened = savebranch.home(clone).get("branch"), clone.branch()
    if kept == opened or savebranch.larger(clone):
        return None
    return (savebranch.elsewhere(clone, opened, kept) if kept
            else savebranch.unknown(clone))


_EXPORTS = [
    "FAULT",
    "Refused",
    "Answer",
    "sift",
    "is_engine",
    "unstage",
    "reason_of",
    "save",
    "lies",
    "waiting",
    "keys_waiting",
]

__all__ = list(_EXPORTS)
