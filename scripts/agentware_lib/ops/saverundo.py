"""agentware_lib.ops.saverundo — what a killed git or a killed save leaves behind (layer: ops).

Owns: living(), whether a git runs in this clone; free(), the way past the lock file of
a dead git, and run() and must(), a git call that goes it; own_words(), the words of a person's commit
that memfor's own would write over; opened(), in_steps(), stop() and stopped(), what a person
has open in git here and why nobody may commit now; cut(), the move of the folder that a kill
has cut, and put_back(), which gives its files the text of the branch again.
Does NOT own: the person's open work itself, which nothing here ends or changes;
the copy of what is written meanwhile (agentware_lib.ops.saver); the move and when a
cut one is put right (agentware_lib.ops.savemove); how git is called
(agentware_lib.ops.gitenv).
Layer deps: ops -> core (filelock, wholefile) and ops (gitenv, gitobjects, savelist,
savemerge).
Fan-in: 0 (modules that import this; see catalog/modules.json depended_on_by; regen: python3 tests/_manifest_gen.py --write).

memfor leaves no open merge behind. So whatever is open here belongs to the person
and is never touched, whatever its message says.
"""

import collections
import contextlib
import json
import os
import re
import subprocess
import sys
import time

import agentware_lib.core.filelock as filelock
import agentware_lib.core.wholefile as wholefile
import agentware_lib.ops.gitenv as gitenv
import agentware_lib.ops.gitobjects as gitobjects
import agentware_lib.ops.savelist as savelist
import agentware_lib.ops.savemerge as savemerge
from agentware_lib.ops.savelist import LITERAL

#: The signs that git leaves in its folder, the more exact ones first.
OPEN = (("rebase-merge", "rebase"), ("rebase-apply/applying", "am"),
        ("rebase-apply", "rebase"), ("MERGE_HEAD", "merge"),
        ("CHERRY_PICK_HEAD", "cherry-pick"), ("REVERT_HEAD", "revert"),
        ("sequencer", "cherry-pick"))
_LOCKED = re.compile(r"Unable to create '(.+?\.lock)': File exists")
BUSY = "another git command is running in this folder"
WAIT = 10       # seconds for a git that is at work
LEFT_OVER = 1.5  # so long a lock file must stay the same before it counts as one

#: refusal: why nobody may commit now (gitenv.NotYet). work: its name, None for a
#: clash. sign: tells this open work from the next one.
Opened = collections.namedtuple("Opened", "refusal work sign")

#: A move of the folder from commit `before` (None: there was none) to `to`; `here`:
#: the files that lay in its way, which git did not touch.
Cut = collections.namedtuple("Cut", "before to here")
_COMMIT = re.compile(r"[0-9a-f]{40,64}")
_CUT = "a move of this folder was cut, and "


# --- the lock file of a dead git ---------------------------------------------
def living(clone):
    """The numbers of the git processes that run in this clone; {None} if nobody can say.

    Linux: /proc. macOS: lsof. Windows cannot read the folder of another process,
    so every git.exe counts there.
    """
    root = os.path.realpath(clone.top) + os.sep
    if os.path.isdir("/proc/self"):
        return {number for number in os.listdir("/proc")
                if number.isdigit() and _works_in(number, root)}
    command = (["tasklist", "/FI", "IMAGENAME eq git.exe", "/FO", "CSV", "/NH"]
               if os.name == "nt" else
               ["lsof", "-w", "-a", "-c", "git", "-d", "cwd", "-Fn"])
    try:
        done = subprocess.run(command, stdin=subprocess.DEVNULL,
                              stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    except OSError:
        return {None}
    if done.returncode not in ((0,) if os.name == "nt" else (0, 1)):
        return {None}
    if os.name == "nt":  # "git.exe","4711","Console","1","9,120 K"
        return set(re.findall(r'"git\.exe","(\d+)"', os.fsdecode(done.stdout), re.I))
    out, number = set(), None
    for row in map(os.fsdecode, done.stdout.splitlines()):
        if row[:1] == "p":
            number = row[1:]
        elif row[:1] == "n" and (row[1:] + os.sep).startswith(root):
            out.add(number)
    return out


def _works_in(number, root):
    """Linux: is process `number` a git whose folder lies below `root`?"""
    try:
        with open("/proc/%s/comm" % number, "rb") as f:
            if not f.read().startswith(b"git"):
                return False
        return (os.readlink("/proc/%s/cwd" % number) + "/").startswith(root)
    except OSError:  # it has ended meanwhile, or belongs to another person
        return False


def _of_memfor(number):
    """Has memfor started this git? Its command line tells, and "yes" if nobody can say."""
    if number is None or os.name == "nt":
        return True
    try:
        with open("/proc/%s/cmdline" % number, "rb") as f:
            said = f.read().replace(b"\0", b" ")
    except OSError:
        if os.path.isdir("/proc/self"):
            return False  # it has just ended
        done = subprocess.run(["ps", "-ww", "-o", "command=", "-p", number],
                              stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                              stderr=subprocess.DEVNULL)
        said = done.stdout
    return " ".join(gitenv.ALWAYS).encode() in said


def _identity(path):
    try:
        s = os.stat(path)
    except OSError:
        return None
    return s.st_ino, s.st_mtime_ns


def free(clone, lock):
    """True if git's lock file is out of the way.

    While a git lives in this clone it is waited for. Without one, a file that
    stays the same is what a dead git has left behind, and goes. Only those count that
    live at the beginning: whoever has made the file does. On Windows a git of any other
    folder counts too, and there may always be a new one.
    """
    first, start, there = _identity(lock), time.monotonic(), living(clone)
    while time.monotonic() - start < WAIT:
        if _identity(lock) != first:
            return True  # gone, or already another one: just try again
        if time.monotonic() - start > LEFT_OVER and not (there and there & living(clone)):
            try:
                if _identity(lock) == first:
                    os.unlink(lock)
            except FileNotFoundError:  # gone at this very moment
                pass
            return True
        time.sleep(0.1)
    return False


def run(clone, *words, **how):
    """git in this clone, never raising for a failure of git.

    If it stumbles over a lock file, that one is judged and git runs once more.
    """
    for _ in range(4):
        done = gitenv.git(clone.top, *words, ok=False, **how)
        said = done.stderr.decode("utf-8", "replace") if done.returncode else ""
        lock = _LOCKED.search(said)
        if lock is None:
            return done
        if not free(clone, lock.group(1)):
            break
    done.stderr = BUSY.encode() + b"\n"
    return done


def must(clone, *words):
    """The same for a call that may not fail: GitError with git's reason."""
    done = run(clone, *words)
    if done.returncode:
        raise gitenv.GitError(gitenv.why(done))


@contextlib.contextmanager
def own_words(clone):
    """In here memfor commits. The words of a commit that a person has open in his editor,
    or that has failed, lie in one file of git, and are there again afterwards.
    """
    path = clone.own + "/COMMIT_EDITMSG"
    before = _read(path)
    try:
        yield
    finally:
        now = _read(path).decode("utf-8", "replace").split("\n")
        if before and gitobjects.MARK in now:  # else the person has written there meanwhile
            with contextlib.suppress(OSError):
                wholefile.write_whole(path, before)


def is_busy(done):
    """Has this answer of run() failed because another git is at work?"""
    return bool(done.returncode) and BUSY.encode() in done.stderr


def unstage(clone, files, to=None):
    """Exactly these: what a person takes out of git at this moment stays out. They get the
    state of the last commit, or of `to`, the one that comes next.
    """
    if files:
        run(clone, LITERAL, "reset", "-q", *([to] if to else []), *gitenv.FED,
            inp=gitenv.feed(files))


# --- what a person has open ---------------------------------------------------
def _read(path):
    try:
        with open(path, "rb") as f:
            return f.read()
    except (FileNotFoundError, NotADirectoryError, IsADirectoryError):
        return b""


def _sign(clone, path, work):
    """What tells this open work from the next: time and number of its first file."""
    places = [path + "/orig-head", path + "/head"]
    if work in ("cherry-pick", "revert"):  # one sign for all commits of a list
        places.append(clone.own + "/sequencer/head")
    for place in [p for p in places if os.path.exists(p)] + [path]:
        try:
            s = os.stat(place)
        except OSError:  # it has just been closed
            continue
        return "%s %d %d" % (os.path.relpath(place, clone.own).replace(os.sep, "/"),
                             s.st_mtime_ns, s.st_ino)
    return None


def _never_begun(path):
    """A rebase that found the index locked ends at once, and leaves this folder with
    nothing in it but its `autostash`: a person can neither go on with it nor abort it.
    """
    try:
        return set(os.listdir(path)) == {"autostash"}
    except OSError:  # a file, or it has just been closed
        return False


def _open_work(work, sign):
    return Opened(gitenv.NotYet(
        "not in git", reason="you have an open %s in this folder" % work), work, sign)


def in_steps(clone):
    """The open work that git does commit by commit, or that waits for a person's commit:
    git leaves a sign of it in its folder (an Opened), or None.
    """
    for name, work in OPEN:
        path = "%s/%s" % (clone.own, name)
        if not os.path.exists(path) or _never_begun(path):
            continue
        # Between two commits git keeps only its list of what is left.
        if name == "sequencer" and _read(path + "/todo").startswith(b"revert"):
            work = "revert"
        sign = _sign(clone, path, work)
        if sign:
            return _open_work(work, sign)
    return None


def opened(clone):
    """What a person has open in git here, or None.

    git's usual way out of it can throw away text that was written meanwhile.
    """
    work = in_steps(clone)
    if work:
        return work
    if os.path.isdir(clone.common + "/reftable"):  # there these two are no files
        for name, work in OPEN[4:6]:
            commit = gitenv.asked(clone.top, "rev-parse", "-q", "--verify", name)
            if commit:
                return _open_work(work, commit)
    # `stash pop`, a pull that stashes by itself and `merge --squash` leave both
    # texts in a file and none of the signs above.
    clash = gitenv.names(clone.top, "ls-files", "-u", "-z")
    if clash:
        return Opened(gitenv.NotYet("a clash", clash=clash[0].split("\t", 1)[1]),
                      None, clash[0])
    return None


def stop(clone):
    """At which stop of the open work we are, beginning with the id of HEAD.

    `--continue`, `--skip` and a commit by hand change it.
    """
    at = [clone.head() or "-"]
    at += [gitenv.asked(clone.top, "rev-parse", "-q", "--verify", name) or "-"
           for name in ("REBASE_HEAD", "CHERRY_PICK_HEAD", "REVERT_HEAD", "MERGE_HEAD")]
    at += [_read("%s/%s" % (clone.own, name)).decode("ascii", "replace").strip() or "-"
           for name in ("rebase-merge/msgnum", "rebase-apply/next")]
    return " ".join(at)


def stopped(clone, branch=False):
    """Why nobody may commit here now (a NotYet), or None. It only looks.
    `branch`: the open one, if somebody has just asked for it.
    """
    work = opened(clone)
    if work:
        return work.refusal
    if (clone.branch() if branch is False else branch) is None:
        return gitenv.NotYet("not in git", reason="no branch is open in this folder")
    return None


# --- a move that was cut ------------------------------------------------------
def cut(clone):
    """The move that was written down and never crossed out (a Cut), or None.

    NotYet if the note of it says nothing: then nobody knows which files are missing
    only because of the kill, and a save would take them for deleted.
    """
    try:
        with filelock.retry_busy(open, clone.moving, "rb") as f:
            said = json.loads(f.read())
    except FileNotFoundError:
        return None
    except (OSError, ValueError):
        said = None
    try:
        found = Cut(said["from"], said["to"], said["here"])
        whole = (all(_COMMIT.fullmatch(at) for at in found[:2] if at is not None)
                 and all(isinstance(path, str) for path in found.here)
                 and gitobjects.contains(clone.top, found.to, found.before or found.to))
    except (KeyError, TypeError):
        whole = False
    if not whole:
        raise gitenv.NotYet("a cut move", path=clone.moving, reason=_CUT
                            + "memfor's note of it cannot be read: " + clone.moving)
    return found


def wait_for_git(clone):
    """A git that has outlived its save still writes: wait for it, else NotYet.

    It lives already, so a new one is not meant, nor one of a person's: a `git log` can
    stand open for hours. On Windows none outlives its save (see programrun._none_outlives_us):
    it only needs a moment to end, and the others there may belong to any folder of the
    computer, for instance one that watches a folder for ever.
    """
    start, there = time.monotonic(), set(filter(_of_memfor, living(clone)))
    while there & living(clone):
        gone_by = time.monotonic() - start
        if os.name == "nt" and gone_by > LEFT_OVER:
            return
        if gone_by > WAIT:
            raise gitenv.NotYet("not in git", reason=BUSY)
        time.sleep(0.1)


def _stuck(path):
    return gitenv.NotYet("a cut move, one file", path=path,
                         reason=_CUT + "%s cannot be written back" % path)


def _of_the_move(text, new):
    """Has git written this: the new text, or only its beginning?

    On Windows a line end is two signs, and the kill can come between them.
    """
    if text is None or new is None:
        return False
    text, new = gitobjects.same(text), gitobjects.same(new)
    return new.startswith(text) or text[-1:] == b"\r" and new.startswith(text[:-1])


def _half(clone, files, old, new):
    """{file: its text} of those that hold the beginning of the new text, and neither the
    whole new one nor the old one: git was killed there, or a person has shortened the
    text since. Nobody can tell.
    """
    out = {path: _text(clone, path) for path in files}
    return {path: text for path, text in out.items() if _of_the_move(text, new[path])
            and gitobjects.same(text) not in map(gitobjects.same, (old[path], new[path]))}


def put_back(clone, found, came, head, lay=None):
    """git was stopped while it moved the folder: a file of the move that is missing,
    or holds the new text or its beginning, gets the text of the branch again.

    `came`: the files that differ between the two commits. `head`: the last commit
    here, which need not be `found.before`: the person may have committed something
    else meanwhile. None of the files was open before. What somebody has written since
    is joined, or stays as it is. NotYet if a file cannot be written back whole: the
    next save would take a missing one for deleted, and send half a text to everybody.

    lay({file: text}) keeps a copy of each text that is written over and that may be a
    person's. None: git was stopped just now, so nobody has had the time.
    """
    files = [path for path in came if path not in set(found.here)]
    old = gitobjects.texts(clone.top, head, files)
    # What a person has taken out of git since is his alone now.
    have = set(gitenv.names(clone.top, "ls-files", "-z"))
    files = [path for path in files if old[path] is None or path in have
             or not os.path.lexists(clone.on_disk(path))]
    if not files:
        return
    new = gitobjects.texts(clone.top, found.to, files)
    done = run(clone, LITERAL, "reset", "-q", *gitenv.FED, inp=gitenv.feed(files))
    if done.returncode:
        raise gitenv.NotYet("not in git", reason=gitenv.why(done))
    half = _half(clone, files, old, new) if lay else None
    if half:
        lay(half)
    _as_they_were(clone, files, old, new)


def _as_they_were(clone, files, old, new):
    """The files of a cut move get their `old` text again; what was new there goes."""
    # New names first: one of them may lie where a folder was, or be the same file
    # as an old one that differs only in case.
    for path in [path for path in files if old[path] is None]:
        if _of_the_move(_text(clone, path), new[path]):
            _take_away(clone, path)
    again = [path for path in files if old[path] is not None
             and _needs_git(clone, path, old[path], new[path])]
    if again:
        run(clone, "checkout-index", "-q", "-f", "-u", "-z", "--stdin",
            inp=gitenv.feed(again))
        # git compares: so line ends and filters count as they should.
        differ = set(gitenv.names(clone.top, "diff", "-z", "--name-only",
                                  "--no-renames", "HEAD")).intersection(again)
        if differ:
            raise _stuck(min(differ))


def _text(clone, path):
    try:
        return savelist.read(clone.on_disk(path))
    except OSError:
        raise _stuck(path) from None


def _take_away(clone, path):
    """The file goes, and each folder that is empty then."""
    try:
        filelock.retry_busy(os.unlink, clone.on_disk(path))
    except OSError:
        raise _stuck(path) from None
    prune(os.path.dirname(clone.on_disk(path)), clone.top)


def prune(folder, end):
    """`folder` goes if it is empty, and each one above it, up to and with `end`."""
    with contextlib.suppress(OSError):  # something still lies there
        while len(folder) >= len(end):
            os.rmdir(folder)
            folder = os.path.dirname(folder)


def _needs_git(clone, path, old, new):
    """True if git has to write the file `path` again; what somebody has written into
    it since is joined with the text of the branch.
    """
    now = _text(clone, path)
    if now is None:
        return not os.path.lexists(clone.on_disk(path))  # else a folder lies there
    if gitobjects.same(now) == gitobjects.same(old):
        return False
    if _of_the_move(now, new):
        return True
    if new is not None:
        both, clean = savemerge.join(clone, *map(gitobjects.same, (now, new, old)))
        if clean:
            try:
                wholefile.write_whole(clone.on_disk(path), both)
            except OSError:
                raise _stuck(path) from None
    return False


_EXPORTS = [
    "BUSY",
    "Opened",
    "living",
    "free",
    "run",
    "must",
    "own_words",
    "is_busy",
    "unstage",
    "in_steps",
    "opened",
    "stop",
    "stopped",
    "Cut",
    "cut",
    "wait_for_git",
    "put_back",
    "prune",
]

__all__ = list(_EXPORTS)
