"""agentware_lib.ops.metrics.usagesource — what of this copy of memfor is public (layer: ops).

Owns: which address is our public repository; the last commit of this copy that git brought
from its main branch; version(), what the record of the installation says; release(), what a daily
message says: a release number or `unreleased`; names(), the functions and classes of our own
source at that commit; asking git about this copy.
Does NOT own: what a message may hold (the sibling usagemessage); the record of the
installation (agentware_lib.features.installrecord); what counts as a version tag for an
update, and its signature (agentware_lib.core.pkgchannel).
Layer deps: stdlib only; no sibling import.
Fan-in: 0 (modules that import this; see catalog/modules.json depended_on_by; regen: python3 tests/_manifest_gen.py --write).

A PERSON'S OWN CODE LEAVES NO TRACE. Somebody can add a module to a copy, change a function in
one of our files, or make a tag, with any name. So nothing is taken from the files on the disk:
names and numbers count only if they stand in a commit that everybody can read already.
"""

import ast
import functools
import os
import re
import subprocess
import tempfile

UNRELEASED = "unreleased"

#: `X.Y.Z`, or `X.Y.Z-N` for a test version. Not longer than ours ever are: a copy of somebody
#: else has its own file VERSION, and another number can stand in it.
NUMBER = re.compile(r"[0-9]{1,3}(?:\.[0-9]{1,3}){2}(?:-[0-9]{1,5})?")

#: The whole address, in each way git can write it: a private repository of ours can have a
#: name that begins the same way.
_PUBLIC = re.compile(
    r"(?:(?:https?|git|ssh)://)?(?:[^@/]+@)?(?:www\.|ssh\.)?github\.com(?::[0-9]+)?[:/]+"
    r"memoryforai/memfor(?:\.git)?/*")
#: What git writes down about a commit that it brought from somewhere: the last fetch
#: (FETCH_HEAD), and the clone (the first line about HEAD).
_FETCHED = re.compile(r"^([0-9a-f]{40,64})\t(?:not-for-merge)?\tbranch 'main' of (\S+)$",
                      re.MULTILINE)
_CLONED = re.compile(r"^0+ ([0-9a-f]{40,64}) .*\tclone: from (\S+)$", re.MULTILINE)
_PACKAGE = "scripts/agentware_lib/"
_RELEASED = re.compile(r"^## \[([0-9.]+)\]", re.MULTILINE)
_SECONDS = 60
#: No program that somebody set for his checkout is started. An empty word switches it off in
#: old versions of git too.
_GIT = ("git", "-c", "core.fsmonitor=")


# --- git ---------------------------------------------------------------------
def _ask(target, *words, given=b""):
    """The bytes that git says about the checkout `target`, or None. `given` is for its input.

    Without the variables of another project (a git hook sets GIT_DIR), without looking in
    the folders above, without a replaced commit, and never over the network: old versions
    know only the word about the protocols. Files and no pipes, because on Windows a pipe
    stays open in the real git after its `git.exe` was stopped.
    """
    env = {name: value for name, value in os.environ.items()
           if not name.upper().startswith("GIT_")}
    env.update(GIT_CEILING_DIRECTORIES=os.path.dirname(os.path.abspath(target)),
               GIT_NO_REPLACE_OBJECTS="1", GIT_NO_LAZY_FETCH="1", GIT_ALLOW_PROTOCOL="none",
               GIT_OPTIONAL_LOCKS="0", GIT_TERMINAL_PROMPT="0")
    try:
        with tempfile.TemporaryFile() as question, tempfile.TemporaryFile() as answer:
            question.write(given)
            question.seek(0)
            done = subprocess.run([*_GIT, "-C", target, *words], env=env, timeout=_SECONDS,
                                  stdin=question, stdout=answer, stderr=subprocess.DEVNULL)
            answer.seek(0)
            return answer.read() if done.returncode == 0 else None
    except (OSError, subprocess.SubprocessError):
        return None


def _line(target, *words):
    return (_ask(target, *words) or b"").decode("utf-8", "replace").strip()


def _is_checkout(target):
    return os.path.exists(os.path.join(target, ".git"))


def _is_ours(address):
    return _PUBLIC.fullmatch(address.lower()) is not None


def _brought(target, for_names):
    """The commits that git brought from our main branch, by what it wrote down: the one of
    the last fetch, then the one of the clone, but that one never `for_names`.

    The mark `origin/main` is no proof. A push moves it too, also one to a private address,
    and a private copy that gets our address later keeps it. The line of a clone has the
    address that was typed, and a rule of git (`insteadOf`) can have led it to a private
    copy; the line of a fetch has the real one.
    """
    folder = os.path.join(target, _line(target, "rev-parse", "--git-common-dir"))
    kinds = (("FETCH_HEAD", _FETCHED), (os.path.join("logs", "HEAD"), _CLONED))
    for name, brought in kinds[:1] if for_names else kinds:
        try:
            with open(os.path.join(folder, name), encoding="utf-8", errors="replace") as f:
                yield from (commit for commit, address in brought.findall(f.read())
                            if _is_ours(address))
        except OSError:
            continue


def _public_commit(target, for_names=False):
    """The last commit of this copy that is known to lie on the public main branch, else ''."""
    if not _is_ours(_line(target, "remote", "get-url", "origin")):
        return ""
    return next(filter(None, (_line(target, "merge-base", "HEAD", commit)
                              for commit in _brought(target, for_names))), "")


# --- the version -------------------------------------------------------------
def _number_in_file(target):
    """The number in the file VERSION of an installed copy, else ''."""
    try:
        with open(os.path.join(target, "VERSION"), encoding="utf-8") as f:
            number = f.read(64).strip()
    except (OSError, ValueError):
        return ""
    return number if NUMBER.fullmatch(number) else ""


def _released(target, commit):
    """The number of the release that is this `commit`, else ''. It has a tag, and it stands
    in the CHANGELOG of the commit: a tag alone can be the person's own."""
    text = (_ask(target, "show", commit + ":CHANGELOG.md") or b"").decode("utf-8", "replace")
    tags = _line(target, "tag", "--points-at", commit).split()
    return next((number for number in _RELEASED.findall(text)
                 if NUMBER.fullmatch(number) and "v" + number in tags), "")


def release(target):
    """The release number of the copy in `target`, or `unreleased`. For a daily message: a
    commit could be matched with the record of the installation."""
    if not _is_checkout(target):
        return _number_in_file(target) or UNRELEASED
    commit = _public_commit(target)
    if not commit or commit != _line(target, "rev-parse", "HEAD"):
        return UNRELEASED
    return _released(target, commit) or UNRELEASED


def version(target):
    """For the record of the installation: a release number, else `main@<commit>`, else
    `changed`; and `unknown` for an installed copy whose number nobody can read.

    An installed copy has no git of its own: its number stands in VERSION. Git is not asked
    there, because it would answer for a home folder that is kept in git.

    The commit of a private copy could point to one person, so a commit is named only when
    it lies on the public main branch and nothing was edited.
    """
    if not _is_checkout(target):
        return _number_in_file(target) or "unknown"
    number = release(target)
    if number != UNRELEASED:
        return number
    commit = _public_commit(target)
    if (not commit or commit != _line(target, "rev-parse", "HEAD")
            or _ask(target, "diff", "--quiet", "HEAD") is None):
        return "changed"
    return "main@" + _line(target, "rev-parse", "--short=7", commit)


# --- our own source ----------------------------------------------------------
_NAMED = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
_INNER = {ast.Lambda: "<lambda>", ast.GeneratorExp: "<genexpr>", ast.ListComp: "<listcomp>",
          ast.DictComp: "<dictcomp>", ast.SetComp: "<setcomp>"}


def _names_in(files):
    """({module:function}, {class}) of `files`, pairs of a path in the package and its bytes,
    named the way a crash names them. A module can be a package itself: its `__init__.py`."""
    found, classes = set(), set()
    for path, text in files:
        parts = path[:-len(".py")].split("/")
        module = ".".join(parts[:-1] if parts[-1] == "__init__" else parts)
        if not path.endswith(".py") or not module:
            continue
        try:
            tree = ast.parse(text)
        except (ValueError, SyntaxError):
            continue
        names = {"<module>"}
        for node in ast.walk(tree):
            if isinstance(node, ast.ClassDef):
                classes.add(node.name)
            if isinstance(node, _NAMED):
                names.add(node.name)
            elif type(node) in _INNER:
                names.add(_INNER[type(node)])
        found.update("%s:%s" % (module, name) for name in names)
    return found, classes


def _files_at(target, commit):
    """[(path in the package, its bytes)] at `commit`, as they lie in git: `git archive` would
    send them through a filter of the person first."""
    listed = _ask(target, "ls-tree", "-r", "-z", "--full-tree", commit, _PACKAGE) or b""
    files = [line.partition(b"\t") for line in listed.split(b"\0") if line]
    answer = _ask(target, "cat-file", "--batch", given=b"".join(
        about.split()[2] + b"\n" for about, _tab, _path in files)) or b""
    found, at = [], 0
    for _about, _tab, path in files:
        head, _end, _rest = answer[at:at + 200].partition(b"\n")
        if not re.fullmatch(rb"[0-9a-f]+ blob \d+", head):  # git does not have it here
            return []
        begin = at + len(head) + 1
        at = begin + int(head.split()[2]) + 1
        found.append((path.decode("utf-8", "replace")[len(_PACKAGE):], answer[begin:at - 1]))
    return found


@functools.lru_cache(maxsize=None)
def names(target):
    """What _names_in() says of our package at the last public commit of the copy in `target`.
    Two empty sets if there is none, in a clone before its first fetch, and in an installed
    copy without git."""
    commit = _public_commit(target, for_names=True) if _is_checkout(target) else ""
    return _names_in(_files_at(target, commit) if commit else ())


_EXPORTS = [
    "UNRELEASED",
    "NUMBER",
    "release",
    "version",
    "names",
]
__all__ = list(_EXPORTS)
