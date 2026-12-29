"""agentware_lib.ops.savelines — the lists that say what git ignores and encrypts, as one list (layer: ops).

Owns: rows(), all lines of the files .gitignore and .gitattributes of a folder in the
order in which git reads them; with_text(), the same list if one of the files had another
text; renamed(), if a team had another name too; and News, what has happened to these
files between two commits, and what a person has taken out of git there by hand.
Does NOT own: what a line means (agentware_lib.ops.gitrules); which of the old lists
still count here (agentware_lib.ops.savehidden).
Layer deps: ops -> core (teamid) and ops (fetchedlook, gitenv, gitobjects, gitrules).
Fan-in: 0 (modules that import this; see catalog/modules.json depended_on_by; regen: python3 tests/_manifest_gen.py --write).

A line says something only in its place: a later one goes before an earlier one, and one
further down before one further up. So an old list is kept whole and in its own order,
and its lines are never mixed with those of today.

A row is [the line as it holds from the top, the line as it stands there, its file]. The
line in the middle is None if nobody has written it: memfor has, for a new name.
"""

import os
import re

import agentware_lib.core.teamid as teamid
import agentware_lib.ops.fetchedlook as fetchedlook
import agentware_lib.ops.gitenv as gitenv
import agentware_lib.ops.gitobjects as gitobjects
import agentware_lib.ops.gitrules as gitrules

READ = {gitrules.IGNORE: gitrules.ignoring, gitrules.ATTRIBUTES: gitrules.giving}
#: git's own words in its log for a commit that was made in this clone.
_MADE_HERE = re.compile(r"commit\b|(rebase|pull)\b.*\((pick|reword|edit|squash|fixup|"
                        r"continue)\)|cherry-pick\b|am\b|revert\b")


# --- one list -----------------------------------------------------------------
def where(path):
    """(which of the two files it is or None, its folder)."""
    folder, _, name = path.rpartition("/")
    return name if name in READ else None, folder + "/" if folder else ""


def _place(row):
    return row[2].count("/"), row[2]


def _of_one(kind, path, text):
    return [[anew, line, path] for anew, line in
            READ[kind](text or b"", where(path)[1]).items()]


def rows(kind, texts):
    """The rows of these files {path: text}, those further up first."""
    return sorted((row for path, text in texts.items() if where(path)[0] == kind
                   for row in _of_one(kind, path, text)), key=_place)


def with_text(kind, old, path, text):
    """The list `old` if the file `path` had this text."""
    return sorted([row for row in old if row[2] != path] + _of_one(kind, path, text),
                  key=_place)


def renamed(old, names):
    """The list `old`, and behind each row that names an old folder of `names` the same
    with the new one.
    """
    out = []
    for row in old:
        new = gitrules.renamed(row[0], names)
        out += [row, [new, None, row[2]]] if new else [row]
    return out


# --- between two commits ------------------------------------------------------
def _log(clone):
    """[(commit, git's own words)] of all that was open in this clone, the newest first."""
    said = gitenv.asked(clone.top, "reflog", "show", "--format=%H %gs", "HEAD", "--")
    return [tuple(row.partition(" ")[::2]) for row in (said or "").split("\n") if row]


def oldest(clone):
    """The first commit that was open here, as far as git knows."""
    log = _log(clone) if clone.head() else []
    return log[-1][0] if log else None


class News:
    """What has come between two commits, whoever has brought it.

    texts   [(file, its text)], each that one of the lists had on the way
    names   {the old folder of a team: its new one}
    gone    the files that were taken out of git by a commit that was made here by hand
    """

    def __init__(self, clone, before, now):
        self.clone, self.texts, self.gone, self.names = clone, [], [], {}
        steps = self._steps(before, now) if before and before != now else None
        if steps is None:
            return
        steps = list(dict.fromkeys(row for row in steps if where(row[0])[0]))
        self.texts = list(zip([path for path, _ in steps], gitobjects.blobs(
            clone.top, [number for _, number in steps])))
        if any(path.endswith("/" + teamid.FILE)
               for path in gitobjects.changed(clone.top, before, now)):
            self.names = {clone.folder(old): clone.folder(new) for old, new in
                          fetchedlook.moved(fetchedlook.teams(clone, before),
                                            fetchedlook.teams(clone, now)).items() if new}

    def _steps(self, before, now):
        """[(file, the id of its text)], what each commit has found and what it has left.
        None: git does not have the first commit any more.
        """
        said = gitenv.git(
            self.clone.top, "log", "-z", "--raw", "--no-renames", "--no-abbrev", "--root",
            "--format=%x01%H%n%(trailers:key=Saved-by,valueonly,separator=%x2C)",
            before + ".." + now, ok=False)
        if said.returncode:
            if gitenv.asked(self.clone.top, "rev-parse", "-q", "--verify",
                            before + "^{commit}") is None:
                return None
            raise gitenv.GitError(gitenv.why(said))
        out, commit, words = [], None, map(os.fsdecode, said.stdout.split(b"\0"))
        gone = []
        for word in words:
            word = word.lstrip("\n")
            if word.startswith("\x01"):
                commit, _, saved = word[1:].partition("\n")
                commit = None if "memfor" in saved else commit
            elif word.startswith(":"):
                path, (_, _, old, new, kind) = next(words), word[1:].split()
                out += [(path, number) for number in (new, old) if number.strip("0")]
                if kind == "D" and commit:
                    gone.append((commit, path))
        self.gone = self._by_hand(gone, now) if gone else []
        return out

    def _by_hand(self, gone, now):
        """Those of [(commit, file)] whose commit was made in this clone: git's own log says
        it. No name and no e-mail does, for both can stand where memfor does not look.
        Without a log that goes up to the last commit nobody knows, and then it was here.
        """
        log = _log(self.clone)
        here = {commit for commit, words in log if _MADE_HERE.match(words)}
        sure = bool(log) and log[0][0] == now
        return [path for commit, path in gone if commit in here or not sure]


_EXPORTS = [
    "READ",
    "where",
    "rows",
    "with_text",
    "renamed",
    "oldest",
    "News",
]

__all__ = list(_EXPORTS)
