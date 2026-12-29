"""agentware_lib.features.setupcopy — the second copy of a memory begins (layer: features).

Owns: fill(), which brings the memory to the address that a person has typed, only if
nothing else lies there, and notes that it is kept there from now on; the question to a
server whether it answers without a login; a folder on another drive that is made ready
for it.
Does NOT own: every later sending (agentware_lib.ops.kbsync); the note of the branch and
its place (agentware_lib.ops.savebranch); why a login fails (agentware_lib.ops.gitlogin);
the sentences (agentware_lib.core.saysetup).
Layer deps: features -> core, ops.
Fan-in: 0 (modules that import this; see catalog/modules.json depended_on_by; regen: python3 tests/_manifest_gen.py --write).

What was sent cannot be taken back. So the server is looked at first, and it gets exactly
one branch, the noted one, whichever is open here.
"""

import os
import re
import shutil
import tempfile

import agentware_lib.core.say as say
import agentware_lib.ops.gitenv as gitenv
import agentware_lib.ops.gitlogin as gitlogin
import agentware_lib.ops.savebranch as savebranch
from agentware_lib.core.saysetup import Stop

_WAIT = 30
#: git's answers of a server that wants to know who asks.
_WANTS_LOGIN = re.compile(r"could not read (Username|Password)|Authentication failed|"
                          r"\b(401|403)\b", re.I)
#: What `git init --bare` puts into a folder: only that, and it was cut before its end.
_BARE = frozenset(("HEAD", "config", "description", "hooks", "info", "objects", "refs",
                   "branches", "config.lock", "HEAD.lock"))


# --- the address ----------------------------------------------------------------------
def _is_folder(address):
    """`/Volumes/stick/notes`, `~/copy`, `D:\\copy`; not `git@host:a/b` nor `https://…`."""
    if "://" in address:
        return False
    if os.name == "nt" and re.match(r"[A-Za-z]:([/\\]|$)", address):
        return True
    return re.match(r"[^/\\]*:", address) is None


def place(clone, address):
    """The address as git takes it, and as it is noted: a folder with its full path."""
    if not _is_folder(address):
        return address
    folder = os.path.expanduser(address)
    if not os.path.isdir(folder):
        raise Stop("no such folder", path=folder)
    folder = os.path.realpath(folder)
    top = os.path.realpath(clone.top)
    if (folder + os.sep).startswith(top + os.sep) or (top + os.sep).startswith(
            folder + os.sep):
        raise Stop("copy inside", path=folder)
    return folder.replace(os.sep, "/")


def _made_ready(folder, goal):
    """An empty folder becomes a git repository without files of its own."""
    names = set(os.listdir(folder))
    bare = gitenv.git(folder, "rev-parse", "--is-bare-repository", ok=False)
    if bare.returncode == 0 and bare.stdout.strip() == b"true" and "HEAD" in names:
        return
    written = [f for part in ("objects", "refs") for _h, _d, files in os.walk(
        os.path.join(folder, part)) for f in files]
    if names - _BARE or written:
        raise Stop("copy not empty", address=folder)
    gitenv.git(folder, "init", "-q", "--bare", "--template=")
    gitenv.git(folder, "symbolic-ref", "HEAD", goal)


# --- the server -----------------------------------------------------------------------
def _refs(clone, address):
    """{name of a branch or tag there: its commit}."""
    done = gitenv.git(clone.top, "ls-remote", "--", address, ok=False, limit=_WAIT)
    if done.returncode:
        reach = gitlogin.can_reach(address, _WAIT)
        if reach.works_in_terminal and not reach.ok:
            raise Stop("copy needs a login", needs=say.login_needs(
                address, reach.names).partition(": ")[2])
        raise Stop("copy unreadable", address=address,
                   reason=gitenv.why(done).rstrip("."))
    rows = [row.split("\t", 1) for row in os.fsdecode(done.stdout).split("\n") if row]
    return {name: commit for commit, name in rows if name != "HEAD"}


def _without_login(address, limit=_WAIT):
    """Ask once as somebody whom the server does not know -> None if it answers, else
    git's reason. The person's proxies and other ways to the server stay."""
    empty = tempfile.mkdtemp()
    home = os.path.expanduser("~")
    env = dict(gitenv.environment(), HOME=empty, GIT_ASKPASS="", SSH_ASKPASS="")
    for path in (os.path.join(home, ".gitconfig"),
                 os.path.join(home, ".config", "git", "config")):
        if os.path.isfile(path):
            env["GIT_CONFIG_GLOBAL"] = path
            break
    bare = re.sub(r"^(\w+://)[^/@]*@", r"\1", address)
    try:
        done = gitenv.git(
            empty, "-c", "credential.helper=", "-c", "core.askPass=",
            "-c", "http.extraHeader=", "-c", "http.%s.extraHeader=" % bare,
            "ls-remote", "--", bare, ok=False, limit=limit, env=env)
    finally:
        shutil.rmtree(empty, ignore_errors=True)
    return None if done.returncode == 0 else gitenv.why(done)


def _web_twin(address):
    """The page address of a place that is reached with ssh: a server that shows it to
    everybody shows it there."""
    found = (re.match(r"ssh://(?:[^/@]*@)?([^/:]+)(?::\d+)?/(.+)", address)
             or re.match(r"(?:[^/@:]*@)?([^/:]+):(?!//)/?(.+)", address))
    return "https://%s/%s" % found.groups() if found else None


def _nobody_else_reads(clone, name, address):
    """Stop if the server answers without a login, or if that cannot be seen."""
    real = gitenv.line(clone.top, "ls-remote", "--get-url", address)
    if _is_folder(real) or real.startswith("file://"):
        return
    if re.match(r"(https?|ftps?|git)://", real):
        reason = _without_login(real)
        if reason and not _WANTS_LOGIN.search(reason):
            raise Stop("copy maybe public", address=address, repository=name,
                       reason=reason.rstrip("."))
    else:
        twin = _web_twin(real)
        reason = _without_login(twin, 10) if twin else "no page"
    if reason is None:
        raise Stop("copy is public", address=address, repository=name)


# --- the filling ----------------------------------------------------------------------
def fill(entry, address, public=False):
    """Bring the noted branch of this memory to an empty place, and note that it is kept
    there -> the address. Whoever calls again goes on where a kill has cut."""
    clone = entry.clone
    if not clone.known:
        raise Stop("copy needs git", path=entry.folder)
    if entry.larger:
        raise Stop("copy of other work", path=entry.folder, more=entry.larger)
    try:
        with gitenv.Lock(clone.send_lock, _WAIT), gitenv.Lock(clone.save_lock, _WAIT):
            return _filled(clone, entry.name, place(clone, address), public)
    except gitenv.Busy as exc:
        raise Stop("copy, save at work", holder=str(exc).strip()) from exc
    except gitenv.NotYet as exc:
        raise Stop("copy needs a branch", address=address) from exc


def _filled(clone, name, address, public):
    kept = savebranch.noted(clone)
    branch, goal = kept["branch"], kept["goal"] or kept["branch"]
    commit = savebranch.known(clone, branch)
    if not commit:
        raise Stop("copy needs a note", address=address)
    if _is_folder(address):
        _made_ready(address, goal)
    there = _refs(clone, address)
    mine = there.get(goal)
    if set(there) - {goal} or mine and not _holds(clone, commit, mine):
        raise Stop("copy not empty", address=address)
    if not public:
        _nobody_else_reads(clone, name, address)
    remote = _remote(clone, address)
    if not mine:
        _push(clone, remote, address, commit, goal)
    for key, value in (("remote", remote), ("merge", goal)):
        gitenv.git(clone.top, "config",
                   "branch.%s.%s" % (savebranch.short(branch), key), value)
    now = savebranch.now(clone, branch, [remote, goal])
    if any(savebranch.written(clone).get(k) != v for k, v in now.items()):
        savebranch.begin(clone, now)
    return now["place"]


def _holds(clone, commit, older):
    """Is `older` a state of my own branch? One that this clone does not know is not."""
    return gitenv.git(clone.top, "merge-base", "--is-ancestor", older, commit,
                      ok=False).returncode == 0


def _remote(clone, address):
    """git's name for that place. No address of the person's is given up for it."""
    have = [r for r in gitenv.line(clone.top, "remote").split("\n") if r]
    spot = savebranch.spot
    for remote in have:
        if spot(savebranch.lead(clone, remote)) == spot(gitenv.line(
                clone.top, "ls-remote", "--get-url", address)):
            return remote
    name = next(n for n in ["origin", "memory"] + [
        "memory%d" % i for i in range(2, len(have) + 3)] if n not in have)
    gitenv.git(clone.top, "remote", "add", name, address)
    return name


def _push(clone, remote, address, commit, goal):
    """Exactly this commit, and only while there is no such branch there."""
    done = gitenv.git(
        clone.top, *clone.for_my_text(), "-c", "push.followTags=false",
        "-c", "push.gpgSign=false", "-c", "push.recurseSubmodules=no",
        "-c", "remote.%s.mirror=false" % remote, "push", "--porcelain",
        "--force-with-lease=%s:" % goal, remote, "%s:%s" % (commit, goal), ok=False)
    if done.returncode:
        raise Stop("copy refused", address=address, reason=_reason(done))


def _reason(done):
    """What the server says, or git."""
    said = [ln[len("remote:"):].strip() for ln in
            done.stderr.decode("utf-8", "replace").splitlines()
            if ln.startswith("remote:") and ln[len("remote:"):].strip()]
    return (said[0] if said else gitenv.why(done)).rstrip(".")


_EXPORTS = [
    "place",
    "fill",
]

__all__ = list(_EXPORTS)
