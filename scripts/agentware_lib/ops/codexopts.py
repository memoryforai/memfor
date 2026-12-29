"""agentware_lib.ops.codexopts — the words with which a start opens Codex (layer: ops).

Owns: argv(), all arguments for Codex; the permission profile, which closes the other
memories by the operating system; which chat may go on in a session; what Codex's own
settings say about it.
Does NOT own: which places are closed (ops.closedplaces); the variables of the program
itself (ops.harnessopts); the rule file with the saving words (ops.codexrules).
Layer deps: ops -> core (linkedpath, paths, saystart, startrecord) and ops.closedplaces.
Fan-in: 0 (modules that import this; see catalog/modules.json depended_on_by; regen: python3 tests/_manifest_gen.py --write).

Everything is a `-c` option behind the person's own words, so ours counts last. No file of
Codex is written. A person who has chosen a sandbox keeps it, and then there is no wall and
the engine folder is not protected either. Only a leading chat (role `plan`) is always
closed: it may never write, whatever was chosen.

On Linux every open path is one mount for every command: 400 of them cost a second, a
usual home folder a tenth. Measured with Codex 0.180.0.
"""

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading

import agentware_lib.core.linkedpath as linkedpath
import agentware_lib.core.paths as paths
import agentware_lib.core.saystart as saystart
import agentware_lib.core.startrecord as startrecord
import agentware_lib.ops.closedplaces as closedplaces

#: Options of Codex that take a word of their own, so that the word is no subcommand.
_WITH_VALUE = ("-c", "--config", "--enable", "--disable", "--remote", "--env",
               "--remote-auth-token-env", "-m", "--model", "--local-provider", "-p",
               "--profile", "-s", "--sandbox", "-C", "--cd", "--add-dir", "-a",
               "--ask-for-approval", "--output-schema", "-o", "--output-last-message",
               "--color")
WINDOWS = os.name == "nt"
MAC = sys.platform == "darwin"
_IMAGES = ("-i", "--image")         # takes all words up to the next option
_FULL_ACCESS = ("--dangerously-bypass-approvals-and-sandbox", "--yolo")
#: Subcommands that open a chat which they do not name before.
_ANY_CHAT = ("fork", "agents", "queue")
#: Words with which another program runs the commands of the chat: one that is there
#: already, or one that others can ask. It knows neither this start nor its profile.
_ELSEWHERE = ("--remote", "--cloud", "app-server", "remote-control", "exec-server")
NO_LOCK = "such a chat opens without the lock of this start"
#: Folders for passing files, by the words of Codex. A leading chat has none.
_TEMPORARY = {":tmpdir": tempfile.gettempdir}
if os.name != "nt":
    _TEMPORARY[":slash_tmp"] = lambda: "/tmp"
_GLOB = re.compile(r"[*?\[\]]")     # these signs make a path in a profile a pattern
#: On a Mac Codex writes each folder that is open for writing into a program for Seatbelt.
#: Behind this sign its path is read as code there, and no command runs at all. A path that
#: is open only for reading is handed over beside the program (0.180.0).
_CODE = '"'


def argv(record, project, role, words, settings, persona, environ):
    """(all arguments, lines for the person, "wall" or the name of a guard in
    saystart.told()). `settings`: None without another memory.
    `environ`: what the commands of the chat must find in their environment."""
    project = os.path.realpath(project) if project else ""
    skills, closed = {}, []
    if settings is not None:
        _opens_here(words)
        _chat_is_ours(record, words)
        skills = closedplaces.foreign_skills(record)
        closed = closedplaces.closed(record, settings, (record["ENGINE"], project)) + sorted(
            skills.values()) + _chats()
        _opens_nothing(words, closed, record["ENGINE"])
    own = _own_settings(record, words)
    ours = _handed_over(own, dict(environ, PATH=os.pathsep.join(
        filter(None, (os.path.join(record["ENGINE"], "scripts"), os.environ.get("PATH"))))))
    ours += _set("memories.use_memories", False) + _set("memories.generate_memories", False)
    ours += _set("developer_instructions", _instructions(record, project, persona, own))
    if skills:      # Codex adds this list to the one of the person
        ours += _set("skills.config", [
            {"path": os.path.join(f, "SKILL.md"), "enabled": False}
            for f in sorted(skills.values())])
    permission, words, says, lock = _permission(record, project, role, words, own, closed)
    cut = words.index("--") if "--" in words else len(words)
    return words[:cut] + ours + permission + words[cut:], says, lock


def lock_of(record):
    """What a chat without words of its own would have: see argv()."""
    own = _own_settings(record, ())
    return _lock(_own_sandbox(own, [], record["ROLE"])[0], _too_weak(own))


def _lock(chosen, weak):
    return "guard, own sandbox" if chosen else "guard, Codex on Windows" if weak else "wall"


# --- values ------------------------------------------------------------------------
def _toml(value):
    """A value in TOML on one line. A text of JSON is one of TOML too, but for DEL."""
    if isinstance(value, dict):
        return "{%s}" % ",".join("%s=%s" % (_toml(k), _toml(v)) for k, v in value.items())
    if isinstance(value, list):
        return "[%s]" % ",".join(map(_toml, value))
    return json.dumps(value, ensure_ascii=False).replace("\x7f", "\\u007f")


def _set(key, value):
    return ["-c", "%s=%s" % (key, _toml(value))]


# --- hand-over ---------------------------------------------------------------------
def _handed_over(own, environ):
    """The environment of the commands, name by name: what the person has set there stays.

    `include_only` of the person would take our names away again, and a command without
    MEMFOR_START decides as in a plain terminal.
    """
    environ = {name: value for name, value in environ.items() if value is not None}
    out = []
    for name, value in environ.items():
        out += _set("shell_environment_policy.set." + name, value)
    only = _table(own, "shell_environment_policy").get("include_only")
    if isinstance(only, list) and only:
        out += _set("shell_environment_policy.include_only", only + sorted(environ))
    for name, server in _table(own, "mcp_servers").items():
        if _is_our_server(server) and re.fullmatch(r"[\w-]+", name):
            out += _set("mcp_servers.%s.env.%s" % (name, startrecord.VARIABLE),
                        environ[startrecord.VARIABLE])
    return out


def _is_our_server(server):
    """Codex gives a server few variables, so ours has to be told its session."""
    if not isinstance(server, dict) or not isinstance(server.get("command"), str):
        return False
    words = [server["command"]] + [str(a) for a in server.get("args") or []]
    return "mcp" in words and any(re.split(r"[/\\]", w)[-1] in ("agentware", "agentware.cmd")
                                  for w in words)


def _instructions(record, project, persona, own):
    """What Claude Code learns from its persona and our hook. The texts themselves are
    read from their files: a command line on Windows holds 32,767 signs."""
    own = own.get("developer_instructions")
    persona = os.path.join(record["ENGINE"], ".claude", "agents", persona + ".md")
    steering = os.path.join(record["ENGINE"], "steering")
    lines = [
        "Read %s first and be that agent. Then read the files in %s." % (persona, steering),
        "Your memory is the folder %s." % record["MEMORY"],
        "To save or to look something up type `agentware ...` with this bare name, never "
        "scripts/agentware and never a path: only the bare name may write there."]
    if project:
        lines.insert(1, "You work on the project in %s." % project)
    if WINDOWS:
        with open(os.path.join(paths.REPO_ROOT, "scripts", "hooks", "saving-on-windows.txt"),
                  encoding="utf-8") as f:
            lines.append(f.read().rstrip("\n"))
    skills = _skills(record)
    if skills:
        lines.append("Skills of this team, to be read when one fits the task:")
        lines += ["- " + path for path in skills]
    return "\n".join(([own.rstrip("\n"), ""] if isinstance(own, str) and own else []) + lines)


def _skills(record):
    """The approved skills of my team, each by its file."""
    return [os.path.join(folder, "SKILL.md")
            for _name, folder in sorted(closedplaces.own_skills(record).items())]


# --- the permission ----------------------------------------------------------------
def _permission(record, project, role, words, own, closed):
    """(the options for what the chat may do, the words that go on, lines to say, what
    closes the other memories)."""
    chosen, words = _own_sandbox(own, words, role)
    weak = _too_weak(own)
    lock = _lock(chosen, weak)
    if role == "plan" and (weak or not closed):
        return ["--sandbox", "read-only"], words, [], lock
    if chosen or weak:
        return (["--add-dir", project] if project else []), words, [], lock
    writes, says = role == "work" and _may_be_written(project), []
    if role == "work" and project and not writes and not _said_before(record):
        says = [saystart.told("no git")]
    return _set("default_permissions", "memfor") + _set("permissions.memfor", _profile(
        record, project, writes, closed)), words, says, lock


def _own_sandbox(own, words, role):
    """(has the person chosen a sandbox, the words that go on).

    For a leading chat the choice does not count, and its words are taken out: Codex
    takes `--sandbox` only once.
    """
    left, chosen = [], own.get("sandbox_mode") is not None
    rest = iter(words)
    for word in rest:
        if word == "--":
            left += [word] + list(rest)
            break
        # `-s X`, `-sX`, `-s=X`, `--sandbox X` and `--sandbox=X` are one thing.
        name, value = re.fullmatch(
            r"(--[^=]*|-[cs](?!$)|.*)=?(.*)", word, re.S).groups()
        taken = [word]
        if name in ("-c", "--config", "-s", "--sandbox") and not value:
            value = next(rest, "")
            taken.append(value)
        typed = name in _FULL_ACCESS + ("-s", "--sandbox") or name in ("-c", "--config") \
            and value.partition("=")[0].strip() == "sandbox_mode"
        chosen = chosen or typed
        left += [] if typed and role == "plan" else taken
    return chosen and role != "plan", left


def _too_weak(own):
    """Windows only: `unelevated` cannot close a folder for reading, and without a sandbox
    Codex asks for each command. With a profile it would run nothing at all."""
    return WINDOWS and _table(own, "windows").get("sandbox") not in ("elevated", "mxc")


def _profile(record, project, writes, closed):
    """The permission profile.

    With another memory it names what is open, not what is closed: as soon as Codex has
    one `deny` line for reading, no command leaves the sandbox any more, not even one
    that a rule allows, and `agentware learn` could save nothing (0.180.0).
    """
    engine, sign = record["ENGINE"], bool(_GLOB.search(project))
    kept = [os.path.realpath(folder) for folder in (
        engine, record["MEMORY"], paths.memfor_home(), closedplaces.harness_home("codex"))]
    if closed:
        profile = {}
        # A project with a sign can be opened only as a whole.
        writes = writes and not (sign and any(
            closedplaces.below(place, project) for place in closed))
        files, roots = _open(closed, project if writes else "", kept)
    else:
        profile = {"extends": ":workspace" if writes else ":read-only"}
        files, roots = _readable(kept[1:]), [project] if project else []
        files.update({project: "write"} if writes else {})
    if writes and sign:
        # Only as "all roots" is it open for writing. The engine is one of them, so each
        # thing in it is closed again, and no other folder can be a root.
        files.pop(project, None)
        files.update((os.path.join(engine, name), "read")
                     for name in sorted(os.listdir(engine)) if name != ".git")
        roots = [project]
    whole = {".": "write" if writes and sign else "read"}
    return dict(profile, workspace_roots={path: True for path in roots},
                filesystem=dict({":workspace_roots": whole}, **files))


def _may_be_written(project):
    """Codex itself opens no folder for writing that is in no git repository."""
    if _has_git(project) and _is_code(project):
        raise startrecord.Refused("sign in a path", sign=_CODE, path=project)
    return _has_git(project)


def _is_code(path):
    return MAC and _CODE in path


def _readable(folders):
    return {path: "read" for path in folders if not _GLOB.search(path)}


def _open(closed, project, kept):
    """({path: access}, roots) of all that is not closed. `project`: "" if nobody writes.

    A path with a sign of a pattern is refused here, so it becomes a root of the chat:
    for reading that is the same.
    """
    files, roots = {":minimal": "read"}, []
    if project:
        files.update((name, "write") for name, folder in _TEMPORARY.items() if not (
            _is_code(folder()) or any(
                closedplaces.below(c, os.path.realpath(folder())) for c in closed)))
    for path in closedplaces.all_but(closed):
        if _GLOB.search(path):
            roots.append(path)
            continue
        files[path] = "write" if project and _is_of_project(path, project, kept) else "read"
        files.update(_readable(k for k in kept if k != path and closedplaces.below(k, path)))
        if project and project != path and closedplaces.below(project, path):
            files[project] = "write"
    return files, roots


def _is_of_project(path, project, kept):
    """May the chat write here? Only into folders: Codex starts nothing if a file is open
    for writing by its name. Never through a link: behind it may lie the engine."""
    return closedplaces.below(path, project) and os.path.isdir(path) and not (
        linkedpath.is_link(path) or os.path.basename(path) == ".git" or _is_code(path)
        or any(closedplaces.below(path, folder) for folder in kept))


def _chats():
    """Where both programs keep what was said. Codex has it in its databases, too."""
    home = closedplaces.harness_home("codex")
    try:
        found = [os.path.join(home, n) for n in os.listdir(home) if ".sqlite" in n]
    except OSError:
        found = []
    return closedplaces.chat_texts("claude") + closedplaces.chat_texts("codex") + found


def _has_git(folder):
    """Is this folder in a git repository? "" is none."""
    if not folder:
        return False
    while not os.path.lexists(os.path.join(folder, ".git")):
        above = os.path.dirname(folder)
        if above == folder:
            return False
        folder = above
    return True


def _said_before(record):
    """Was Codex opened here before? Then the person has read the line about git."""
    return any(r["HARNESS"] == "codex" and r["ROLE"] == "work" and r["PROJECT"] == record["PROJECT"]
               and r["ID"] != record["ID"] for r in startrecord.records())


def _opens_nothing(words, closed, engine):
    """Refused if the person has typed a folder that would open another memory again."""
    for word, value in zip(words, words[1:] + [""]):
        if word == "--":
            return
        name, is_, typed = word.partition("=")
        name, typed = ("-C", word[2:]) if re.match("-C[^=]", word) else (
            name, typed if is_ else value)
        if name in ("--add-dir", "-C", "--cd"):
            place = os.path.realpath(os.path.join(engine, typed))
            if any(closedplaces.below(place, c) or closedplaces.below(c, place)
                   for c in closed):
                raise startrecord.Refused("other memory", path=typed)


# --- chats -------------------------------------------------------------------------
def _chat_is_ours(record, words):
    """Refused if the words go on with a chat that is not known as one of my team."""
    said, last = _positionals(words)
    if said[:1] in (["exec"], ["e"]):
        said = said[1:]
    command, number = (said + ["", ""])[:2]
    if command in _ANY_CHAT or command == "resume" and (last or not number):
        raise startrecord.Refused("chat of nobody", word=" ".join(filter(None, (
            command, "--last" if last else ""))), way=[("memfor", "--", "resume", "NUMBER")])
    if command == "resume":
        known = startrecord.chat(number)
        if not known or known["TEAM_ID"] != record["TEAM_ID"]:
            raise startrecord.Refused("other chat", chat=number)


def _opens_here(words):
    """Refused if the words open a chat outside of this start."""
    options = words[:words.index("--")] if "--" in words else words
    for word in _positionals(words)[0][:1] + [
            w.partition("=")[0] for w in options if w.startswith("--")]:
        if word in _ELSEWHERE:
            raise startrecord.Refused("word not passed on", word=word, harness="Codex",
                                      reason=NO_LOCK)


def _positionals(words):
    """(the words that are neither an option nor its value, was `--last` typed)."""
    said, last, skip = [], False, ""
    for word in words:
        if word == "--":
            break
        if word.startswith("-"):
            last = last or word == "--last"
            skip = "one" if word in _WITH_VALUE else "all" if word in _IMAGES else ""
        elif not skip:
            said.append(word)
        elif skip == "one":
            skip = ""
    return said, last


# --- what Codex's own settings say -------------------------------------------------
def _table(own, name):
    return own[name] if isinstance(own.get(name), dict) else {}


def _own_settings(record, words):
    """The settings of the computer, of the person and of the typed profile, joined key by
    key at the top. One that cannot be read stops the start: it may name a sandbox."""
    home = closedplaces.harness_home("codex")
    files = [os.path.join(home, "config.toml")]
    if os.name != "nt":
        files.insert(0, "/etc/codex/config.toml")
    for word, value in zip(words, list(words[1:]) + [""]):
        name, is_, typed = word.partition("=")
        if word == "--":
            break
        if name in ("-p", "--profile"):
            files.append(os.path.join(home, "%s.config.toml" % (typed if is_ else value)))
    own = {}
    for path in files:
        if os.path.exists(path):
            try:
                own.update(_read(path, record["PROGRAM"]))
            except (OSError, ValueError) as exc:
                raise startrecord.Refused("file unreadable", path=path, reason=getattr(
                    exc, "strerror", None) or str(exc)) from None
    return own


def _read(path, program):
    """The keys of a TOML file. Python reads TOML from 3.11 on; before that, on a Mac
    without another Python, Codex itself is asked."""
    try:
        import tomllib      # optional: not there before Python 3.11
    except ImportError:
        return _read_with_codex(path, program)
    with open(path, "rb") as f:
        return tomllib.load(f)


def _read_with_codex(path, program):
    """`codex app-server` tells what a config.toml says. It gets a copy in a folder of its
    own, because it fills the folder with its databases. No model is asked."""
    folder = tempfile.mkdtemp(prefix="memfor-codex-")
    try:
        shutil.copyfile(path, os.path.join(folder, "config.toml"))
        server = subprocess.Popen(
            [program, "app-server"], cwd=folder, env=dict(os.environ, CODEX_HOME=folder),
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        stop = threading.Timer(20, server.kill)
        stop.start()
        try:
            for ask in (
                    {"id": 0, "method": "initialize", "params": {"clientInfo": {
                        "name": "memfor", "title": "memfor", "version": "1"}}},
                    {"method": "initialized"},
                    {"id": 1, "method": "config/read", "params": {"includeLayers": False}}):
                server.stdin.write(json.dumps(ask).encode() + b"\n")
            server.stdin.flush()
            for line in server.stdout:
                answer = json.loads(line)
                if answer.get("id") == 1:
                    break
            else:
                raise ValueError("Codex gives no answer about it")
        finally:
            stop.cancel()
            server.kill()
            server.communicate()
    finally:
        shutil.rmtree(folder, ignore_errors=True)
    if "result" not in answer:
        raise ValueError(answer.get("error", {}).get("message", "Codex cannot read it"))
    return {k: v for k, v in answer["result"]["config"].items() if v is not None}


_EXPORTS = [
    "NO_LOCK",
    "WINDOWS",
    "argv",
    "lock_of",
]

__all__ = list(_EXPORTS)
