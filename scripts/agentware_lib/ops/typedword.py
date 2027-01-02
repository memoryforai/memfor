"""agentware_lib.ops.typedword — what `kb-git pull` and `kb-git push` do beside sending (layer: ops).

Owns: receive() and push(), the two words behind their commands, and received() and
pushed(), the same for a caller that has no person in front of it; what both bring back
first, the files of a folder that has lost its id and the notes whose deletion waits
(bring_back), and the caller's own folder (folder_again); finish_move(), which puts a
cut move right before a command reads a note; and what_waits(), the news that wait in
this folder, for `kb-git status`.
Does NOT own: sending and receiving (agentware_lib.ops.savesend); the save
(agentware_lib.ops.saver); the sentences (agentware_lib.core.say); the parser and the
target of a word (agentware_lib.ops.kbsync, agentware_lib.ops.kbpull).
Layer deps: ops -> core (orgkeys, say, wholefile) and ops (fetchedlook, gitenv,
gitobjects, saveadded, saveanswer, savebranch, saveindex, savelist, savelists, savemove,
saver, saverundo, savesend, staging).
Fan-in: 0 (modules that import this; see catalog/modules.json depended_on_by; regen: python3 tests/_manifest_gen.py --write).

A typed word waits as long as it takes. It never ends with an error because something
was laid aside or could not be sent: a loop that has done its work would then be
called failed. What did not go out is said, with the reason.
"""

import collections
import contextlib
import json
import os
import sys

import agentware_lib.core.orgkeys as orgkeys
import agentware_lib.core.say as say
import agentware_lib.core.wholefile as wholefile
import agentware_lib.ops.fetchedlook as fetchedlook
import agentware_lib.ops.gitenv as gitenv
import agentware_lib.ops.gitobjects as gitobjects
import agentware_lib.ops.saveadded as saveadded
import agentware_lib.ops.saveanswer as saveanswer
import agentware_lib.ops.savebranch as savebranch
import agentware_lib.ops.saveindex as saveindex
import agentware_lib.ops.savelist as savelist
import agentware_lib.ops.savelists as savelists
import agentware_lib.ops.savemove as savemove
import agentware_lib.ops.saver as saver
import agentware_lib.ops.saverundo as saverundo
import agentware_lib.ops.savesend as savesend
import agentware_lib.ops.staging as staging

WAIT = 45       # seconds for a save that is at work
#: Then the reason is all there is to say; a pull has no note that waits.
_ONLY_WAITING = ("waiting", "too slow")

#: What became of a word. line: the last line for the person. went: the news could come,
#: or all that is in git here is on the server. why: the reason if not, in one sentence.
#: said: all sentences for the error output. fault: memfor itself has failed.
Word = collections.namedtuple("Word", "line went why said fault")


# --- before anything is sent or received -------------------------------------
def _deleted(clone, *folders):
    """The files that git has here and the folder has not."""
    return gitenv.names(clone.top, savelist.LITERAL, "ls-files", "-z", "-d", "--",
                        *folders)


def bring_back(clone, say_):
    """Each team that git has and whose folder has lost its .team-id gets back what is
    missing in it, also if the whole folder is gone; and so do the notes whose deletion
    waits. git writes over nothing that is there -> the files that are back.
    """
    lost = [t.name for t in fetchedlook.teams(clone, clone.head())
            if savelist.lost_id(clone, t.name)]
    rows = [("folder is back", dict(path="teams/" + team), _deleted(
        clone, clone.folder(team))) for team in lost]
    waiting = set(savelist._waiting_list(clone))
    if waiting:
        rows.append(("notes are back", {}, [
            f for f in _deleted(clone, *clone.mem)
            if f in waiting and clone.team_of(f) not in lost]))
    back = []
    for situation, parts, files in rows:
        if files:
            saverundo.run(clone, "checkout-index", "-q", "-u", "-z", "--stdin",
                          inp=gitenv.feed(files))
        here = [f for f in files if os.path.lexists(clone.on_disk(f))]
        if here:
            say_(situation, n=len(here), **parts)
        back += here
    still = [f for f in waiting if not os.path.lexists(clone.on_disk(f))]
    if waiting:
        wholefile.write_whole(clone.missing, json.dumps(sorted(still)))
    return back


def _first(clone, team):
    """What a typed word does before it sends or receives -> [(situation, parts)].

    What lies staged in the memory, or was taken out of it, is treated as before a
    save. If the folder is not ready for that, the sender says why.
    """
    if not clone.known:
        return []
    job, back = saver._Job(clone, team, None, None), []
    try:
        with gitenv.Lock(clone.save_lock, WAIT), saveindex.held(clone):
            if not clone.head() or saverundo.stopped(clone):
                return []
            back = savemove.settle(clone, job.say)
            # Beside other work too: the answer of a save says that this word does it.
            if not savebranch.larger(clone):
                if savebranch.noted(clone)["branch"] != clone.branch():
                    raise gitenv.NotYet("not in git")  # the sender names the branch
                saveadded.settle(clone, job.say)
                saver._tidy(clone, job)
            back = back + bring_back(clone, job.say)
    except (gitenv.Busy, gitenv.NotYet, gitenv.GitError, OSError):
        pass
    return job.notes + savelists.renew(clone, savelists.touched(clone, back))


def folder_again(kdir):
    """The whole folder of the caller's team is gone, and git has it: it comes back
    before anybody asks for the memory. A person who has deleted the team in git too
    has no such folder there.
    """
    above = os.path.dirname(kdir or "")
    top = os.path.dirname(above)
    if (os.path.basename(above) != orgkeys.ORG_TEAMS_DIR or os.path.isdir(kdir)
            or not os.path.isdir(top)):
        return
    clone = gitenv.Clone(top)
    if clone.known:
        # Without `teams/` it looks like another kind of memory.
        clone.flat = False
        clone.mem = [clone.pre + orgkeys.ORG_TEAMS_DIR,
                     clone.pre + orgkeys.ORG_SHARED_DIR]
        _print(_first(clone, os.path.basename(kdir)))


@contextlib.contextmanager
def teams_to_come(root):
    """This memory has teams, also if nothing of them is in the folder yet: a clone from
    before the first team would look like a flat memory. An empty folder says so, and it
    goes again if no team has come.
    """
    folder = os.path.join(root, orgkeys.ORG_TEAMS_DIR)
    new = not os.path.isdir(folder)
    if new:
        with contextlib.suppress(OSError):  # then the news cannot come either
            os.mkdir(folder)
    try:
        yield
    finally:
        if new:
            with contextlib.suppress(OSError):  # it is not empty any more
                os.rmdir(folder)


def finish_move(target):
    """A kill has cut the last move of this memory: put it right before a command reads
    a note there, or it reads half of one. If that cannot be now, the save says so.
    """
    folder, _team, _area = staging._memory_of(target)
    clone = gitenv.Clone(folder)
    if not clone.known or not os.path.exists(clone.moving):
        return
    notes, came = [], []
    try:
        with gitenv.Lock(clone.save_lock, WAIT):
            came = savemove.settle(clone, lambda s, **p: notes.append((s, p)))
    except (gitenv.Busy, gitenv.NotYet, gitenv.GitError, OSError):
        pass
    _print(notes + savelists.renew(clone, savelists.touched(clone, came)))


# --- what is said ------------------------------------------------------------
def _sentences(notes):
    """Each one once."""
    return list(dict.fromkeys(say.saved(s, **p) for s, p in notes))


def _print(notes):
    """Sentences for a person: they go to the error output."""
    _write(_sentences(notes))


def _write(lines):
    for line in lines:
        sys.stderr.write(line + "\n")


def _reason(sent):
    """Why nothing went or came, in one line."""
    if sent.why[0] in _ONLY_WAITING:
        return sent.why[1].get("reason") or "no answer in time"
    return "see the line above"


def _word(line, went, sent, said):
    """The answer of a word -> Word."""
    held = sent.why or sent.news
    if not held:
        return Word(line, went, "", said, False)
    why = _reason(sent) if held[0] in _ONLY_WAITING else say.saved(held[0], **held[1])
    return Word(line, went, "" if went else why, said, saveanswer.is_fault(*held))


def _told(folder, team, first, sent, done, only_waiting):
    """All that is said of this word -> the sentences. `only_waiting`: also a reason that
    waiting can help stands there; for a pull it stands in the last line alone.
    """
    notes = first + sent.notes
    if sent.why and (only_waiting or sent.why[0] not in _ONLY_WAITING):
        notes = notes + [sent.why]
    notes = [n for n in notes + [sent.news] * bool(sent.news)
             if not saveanswer.is_fault(*n)]
    said = _sentences(saveanswer.without_member_row(folder, notes))
    said += saveanswer.faults(saveanswer.memory_of(folder, team), done)
    last = saver.lies(folder, team)
    return said + _sentences([last] if last else [])


# --- the two words -----------------------------------------------------------
def received(target, limit=None):
    """Bring the news, send nothing -> Word. It prints nothing.

    limit: seconds; without one it takes as long as it takes.
    """
    folder, team, _area = staging._memory_of(target)
    first = _first(gitenv.Clone(folder), team)
    sent = savesend.pull(folder, team, me=saveanswer.me(), limit=limit)
    said = _told(folder, team, first, sent, "the news of the others may be missing", False)
    if sent.why:
        return _word("skipped — %s (offline or diverged; not blocking work)."
                     % _reason(sent), False, sent, said)
    if sent.news:
        return _word("the news wait, see the line above (not blocking work).", False,
                     sent, said)
    line = "%d file%s came" % (sent.came, "" if sent.came == 1 else "s")
    if sent.rebuilt:
        line += " (index rebuilt from pulled frontmatter)"
    return _word(line if sent.came else "up to date", True, sent, said)


def receive(target):
    """`kb-git pull` -> (the last line for the person, whether the server was asked and
    the folder could follow).
    """
    word = received(target)
    _write(word.said)
    return word.line, word.went


def pushed(target, as_one=False, limit=None):
    """Send all that is in git here -> Word. It prints nothing.

    as_one: first the open text of the team goes into git, then all that is unsent goes
    out as one commit with the last texts. limit: seconds; without one it takes as long
    as it takes.
    """
    folder, team, area = staging._memory_of(target)
    clone = gitenv.Clone(folder)
    first = _first(clone, team)
    if as_one:
        # If something stays out here, the sender finds it and sends no older text.
        saved = saver.save(folder, team, area=area)
        first += saved.notes + savelists.renew(
            clone, savelists.touched(clone, saved.came))
    sent = savesend.send(folder, team, me=saveanswer.me(), limit=limit, as_one=as_one)
    done = ("all that is in git here is sent" if sent.state == "sent"
            else "what is in git here is not sent yet")
    said = _told(folder, team, first, sent, done, True)
    went = sent.state == "sent"
    if sent.state == "alone":
        line = "no server, nothing to send (local-only)."
    elif sent.why:
        line = "skipped — %s (not sent; not blocking work)" % _reason(sent)
    else:
        line = "pushed" if sent.pushes else "up to date, the server has all that is in git here"
    return _word(line, went, sent, said)


def push(target, as_one=False):
    """`kb-git push` -> the last line for the person."""
    word = pushed(target, as_one)
    _write(word.said)
    return word.line


# --- for `kb-git status` ------------------------------------------------------
def what_waits(target):
    """What holds up the news of the others, as far as this clone knows without asking
    the server or taking a lock -> [(situation, parts)].
    """
    folder, team, _area = staging._memory_of(target)
    clone = gitenv.Clone(folder)
    if not clone.known or not clone.head():
        return []
    try:
        there = savebranch.known(clone, savebranch.SERVER)
        if not there or gitobjects.contains(clone.top, clone.head(), there):
            return []
        return savemove.held_up(clone, team, there)
    except (gitenv.GitError, OSError):
        return []


_EXPORTS = [
    "bring_back",
    "folder_again",
    "teams_to_come",
    "finish_move",
    "Word",
    "received",
    "receive",
    "pushed",
    "push",
    "what_waits",
]

__all__ = list(_EXPORTS)
