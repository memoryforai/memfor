"""agentware_lib.ops.shelfcopy — copies on the shelf of what git may throw away (layer: ops).

Owns: copy(), which lays the newest text of each file into the entry of the open
work, or into one of its own if an older text would be covered; look(), which finds
out whether git has the text by now or has thrown it away; and sent(), after which
a copy is no longer needed.
Does NOT own: the shelf (agentware_lib.ops.shelf); which files are copied
(agentware_lib.ops.savecopy); the person's open work, which is never ended
(agentware_lib.ops.saverundo); the sentences (agentware_lib.core.say).
Layer deps: ops -> ops (gitenv, gitobjects, savebranch, savelist, saverundo, shelf).
Fan-in: 0 (modules that import this; see catalog/modules.json depended_on_by; regen: python3 tests/_manifest_gen.py --write).

Two rules. Nothing is covered that lies nowhere else: a newer text takes the place
of an older one only if it still holds every line that was new in it. And no copy
goes while something is open, because after `--continue` a person can still type
`--abort`; nor before the server has the text, because `git pull --rebase` drops a
merge commit with all that stands only in it.
"""

import hashlib
import json
import os
import re

import agentware_lib.ops.gitenv as gitenv
import agentware_lib.ops.gitobjects as gitobjects
import agentware_lib.ops.savebranch as savebranch
import agentware_lib.ops.savelist as savelist
import agentware_lib.ops.saverundo as saverundo
import agentware_lib.ops.shelf as shelf

#: git's own lines between the two texts of a clash are no text of the person.
_SIGNS = (b"<<<<<<<", b"=======", b">>>>>>>", b"|||||||")
_COMMIT = re.compile(r"[0-9a-f]{40}(?:[0-9a-f]{24})?")
#: What was going on, in words, where it is not "you had an open <work>".
_WHAT = {"another branch": "another branch was opened", "clash": "a clash was open"}


def _mark(line):
    return hashlib.sha256(line).hexdigest()[:16]


def holds(text, copied, new):
    """Does `text` hold what is worth keeping in the copy: the same text, or every
    line that was new in it? `new`: the marks of those lines.
    """
    if text is None:
        return False
    return gitobjects.same(text) == gitobjects.same(copied) or bool(new) and (
        set(new) <= {_mark(line) for line in gitobjects.lines(text)})


def _part_of(clone, rev, commit):
    """Is this commit part of `rev`?"""
    return gitenv.asked(clone.top, "merge-base", "--is-ancestor", commit, rev) is not None


def copies(clone, team):
    """The slips of the copies that were made for this clone, the oldest first."""
    slips = [shelf.slip(folder) for folder in shelf.lying(clone, team)]
    return [s for s in slips if s and s["clone"] == clone.top]


# --- making one --------------------------------------------------------------
def _only_here(files, known, settled):
    """{file: the marks of its new lines} for each text that git does not have."""
    out = {}
    for path, text in files.items():
        old = [version[path] for version in known if version.get(path) is not None]
        if text is None or any(gitobjects.same(text) == gitobjects.same(t) for t in old):
            continue
        have = {line for t in old for line in gitobjects.lines(t)}
        new = [_mark(line) for line in gitobjects.lines(text)
               if line.strip() and line not in have and line[:7] not in _SIGNS]
        if new or path not in settled:
            out[path] = new
    return out


def _covers(slip, files, new, stop):
    """May these texts take the place of the older ones in this entry?"""
    for path in new:
        marks = slip["files"].get(path)
        if marks is None:  # the entry has no older one
            continue
        # A text without a new line has only lost some: nobody can find it in a
        # later one, so it gives way at the same stop only.
        if not (holds(files[path], None, marks) if marks
                else slip["stops"].get(path) == stop):
            return False
    return True


def copy(clone, team, work, sign, files, known, settled=(), stop=""):
    """Keep these texts as long as git may throw them away -> the folder of the
    entry, or None if git has it all.

    work     its name: rebase, merge, …, "clash" or "another branch"
    sign     tells this open work from the next one: one entry for each
    files    {file: text}
    known    [{file: text}], every version of them that git has
    settled  the files of which git has this very text, but may lose it
    stop     at which stop of the open work this was written
    """
    new = _only_here(files, known, settled)
    if not new:
        return None
    fit = [s for s in copies(clone, team) if s["of"] == sign and not s["closed"]
           and _covers(s, files, new, stop)]
    slip = fit[-1] if fit else {
        "clone": clone.top, "of": sign, "files": {}, "lost": [], "past": [],
        "what": _WHAT.get(work, "you had an open %s" % work),
        "closed": False, "stops": {}, "in": {}, "folder": shelf.new_entry(
            shelf.place(clone, clone.folder(team) + "x" if team
                        else clone.pre + "shared/x"))}
    slip["files"].update(new)
    slip["stops"].update(dict.fromkeys(new, stop))
    slip["at"] = None
    for path in new:  # it is another text now
        slip["in"].pop(path, None)
    # First what it is, then the text: a kill in between leaves the older text, and
    # the next save lays the new one.
    try:
        shelf.put_slip(slip)
    except OSError:
        if not fit:
            shelf.clear(slip["folder"])
        raise
    for path in new:
        if shelf.text_of(slip["folder"], path) != files[path]:
            shelf.lay(clone, path, files[path], into=slip["folder"])
    return slip["folder"]


# --- is it still needed ------------------------------------------------------
def _older(clone, rev, stop, path, text, new):
    """The commit that took the text along when the open work went on, although a
    later one has changed the note again; between the stop at which it was written
    and the branch now. None: git has thrown it away there.
    """
    head = stop.split(" ")[0]
    if not _COMMIT.fullmatch(head) or not rev or not _part_of(clone, rev, head):
        return None
    return next((c for c, t in gitobjects.versions(clone.top, rev, [path], since=head)
                 if holds(t, text, new)), None)


class _Look:
    """One look at the copies of a clone, the newest first."""

    def __init__(self, clone):
        self.clone = clone
        self.open = saverundo.stopped(clone) is not None
        larger, note = savebranch.larger(clone), savebranch.note(clone)
        self.rev = "HEAD" if larger else note.get("branch")
        self.sends = not larger and bool(note.get("remote"))
        self.newest = {}  # {(open work, stop, file): has git its newest text?}

    def _in_branch(self, commit):
        return bool(commit and self.rev) and _part_of(self.clone, self.rev, commit)

    def _settled(self, slip, path, there, text, new):
        """Has git the text, or a newer one with all its new lines?"""
        if text is None or holds(there, text, new):
            return True
        if self.open:
            return False
        if path not in slip["in"]:  # looked for once, at the first look after the end
            slip["in"][path] = _older(self.clone, self.rev, slip["stops"].get(path) or "",
                                      path, text, new)
        return self._in_branch(slip["in"][path])

    def _passed(self, slip, path, settled):
        """Is there a newer text of the same stop, and that one is in git? Then this one
        is a step on the way. Between two stops git may have thrown it away.
        """
        return self.newest.setdefault((slip["of"], slip["stops"].get(path), path),
                                      settled and not self.open)

    def _waiting(self, slip):
        """The texts of this copy that git does not have: [(file, text, new lines)]."""
        there = gitobjects.texts(self.clone.top, self.rev, slip["files"])
        waiting = []
        for path, new in slip["files"].items():
            text = shelf.text_of(slip["folder"], path)
            settled = self._settled(slip, path, there[path], text, new)
            passed = self._passed(slip, path, settled)
            if not settled:
                waiting.append((path, text, new))
                if passed and path not in slip["past"]:
                    slip["past"].append(path)
        return waiting

    def one(self, slip):
        """Bring this slip up to date -> the files that lie nowhere else since now."""
        if self._in_branch(slip.get("at")):
            for path in slip["files"]:
                self._passed(slip, path, True)
            return []
        was, waiting = json.dumps(slip), self._waiting(slip)
        if not waiting and not self.open and not self.sends:
            shelf.clear(slip["folder"])
            return []
        slip["at"] = (gitenv.line(self.clone.top, "rev-parse", self.rev)
                      if self.rev and not waiting and not self.open else None)
        lost = self._lost(slip, waiting)
        if json.dumps(slip) != was:
            shelf.put_slip(slip)
        return lost

    def _lost(self, slip, waiting):
        """Neither in the branch nor in the folder -> those that are new there."""
        gone = [path for path, text, new in waiting
                if path not in slip["past"] and not holds(
                    savelist.read(self.clone.on_disk(path)), text, new)]
        before, slip["lost"] = slip["lost"], gone
        slip["closed"] = slip["closed"] or bool(gone)
        return [path for path in gone if path not in before]


def look(clone, team, say, slips=None):
    """In each save, for its team: does git have the text of the copies by now?

    If so its commit is written down, and the entry goes when the server has that
    commit (sent), without a server at once. If a text is neither in the branch nor
    in the folder, `say(situation, **parts)` tells it once; from then on it counts
    in the sentence about the shelf. The save lock is held.
    """
    slips = copies(clone, team) if slips is None else slips
    if not slips:
        return
    at_work = _Look(clone)
    for slip in reversed(slips):
        lost = at_work.one(slip)
        if lost:
            say("lost then", file=lost, when=slip["what"], shelf=slip["folder"],
                number=os.path.basename(slip["folder"]))


def sent(clone, team):
    """After a send: the copies of which the server has the commit go."""
    for slip in copies(clone, team):
        if slip.get("at") and _part_of(clone, savebranch.SERVER, slip["at"]):
            shelf.clear(slip["folder"])


_EXPORTS = [
    "holds",
    "copies",
    "copy",
    "look",
    "sent",
]

__all__ = list(_EXPORTS)
