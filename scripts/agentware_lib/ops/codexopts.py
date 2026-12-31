"""agentware_lib.ops.codexopts — the words with which a start opens Codex (layer: ops).

Owns: argv(), all arguments for Codex; the permission profile, which closes the other
memories by the operating system; which chat may go on in a session; what Codex's own
settings say about it; lock_of(), what closes the other memories to a chat: a wall, or
which guard.
Does NOT own: which places are closed (ops.closedplaces); the variables of the program
itself, and the words that save (ops.harnessopts).
Layer deps: ops -> core (linkedpath, paths, saystart, startrecord) and ops (closedplaces,
gitenv, gitlists).
Fan-in: 0 (modules that import this; see catalog/modules.json depended_on_by; regen: python3 tests/_manifest_gen.py --write).

Nearly everything is a `-c` option behind the person's own words, so ours counts last. No
file of Codex is written. A sandbox that the person has chosen stays. If our profile can say
the same (Codex's own `read-only` and `workspace-write` from a settings file), it does and
closes the other memories, too. Else there is no wall, and the engine folder is not
protected. Only a leading chat (role `plan`) is always closed: it may never write, whatever
was chosen.

On Linux every open path is one mount for every command: 400 of them cost a second, a
usual home folder a tenth. Measured with Codex 0.180.0.
"""

import collections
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
import agentware_lib.ops.gitenv as gitenv
import agentware_lib.ops.gitlists as gitlists

#: Options of Codex that take a word of their own, so that the word is no subcommand.
#: test_start_harness compares them with the help of the real Codex.
WITH_VALUE = frozenset((
    "-c", "--config", "--enable", "--disable", "--remote", "--remote-auth-token-env",
    "--env", "-m", "--model", "--local-provider", "-p", "--profile", "-s", "--sandbox",
    "-C", "--cd", "--add-dir", "-a", "--ask-for-approval", "--output-schema", "-o",
    "--output-last-message", "--color", "--web-search", "--approvals-reviewer",
    "--service-tier", "--reasoning-summary", "--verbosity", "--effort", "--thread-source",
    "--cyber-access-program", "--base", "--commit", "--title"))
IMAGES = ("-i", "--image")          # takes all words up to the next option
WINDOWS = os.name == "nt"
MAC = sys.platform == "darwin"
#: Words with which every command runs, without a sandbox and without a question.
_NO_QUESTIONS = ("--dangerously-bypass-approvals-and-sandbox", "--yolo")
#: Words that choose a sandbox. The last one takes `workspace-write` and lets a model
#: approve what leaves it.
_OWN_SANDBOX = ("-s", "--sandbox") + _NO_QUESTIONS + ("--approve-for-me",)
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
#: How long the list of what is open may be. Codex hands it to its sandbox in one word of a
#: command line, and Linux takes 131,072 bytes for a word (tried: a list just below this starts).
#: Windows takes 32,767 signs for all words, macOS a million bytes for all words and variables;
#: both are from the source of 0.180.0, and not tried.
_LONGEST = 30000 if WINDOWS else 600000 if MAC else 125000


def argv(record, project, role, words, settings, persona, environ):
    """(all arguments, lines for the person, what closes the other memories: see lock_of()).
    `settings`: None without another memory.
    `environ`: what the commands of the chat must find in their environment."""
    project = linkedpath.real(project) if project else ""
    skills, closed = {}, []
    if settings is not None:
        _opens_here(words)
        _chat_is_ours(record, words)
        skills = closedplaces.foreign_skills(record)
        closed = closedplaces.closed(record, settings, (record["ENGINE"], project)) + sorted(
            skills.values()) + _chats()
        _opens_nothing(words, closed, record["ENGINE"])
    own = _own_settings(record, words)
    ours = _handed_over(own, dict(
        {name: os.environ[name] for name in gitlists.PLACES if name in os.environ}, **environ,
        PATH=os.pathsep.join(filter(None, (
            os.path.join(record["ENGINE"], "scripts"), os.environ.get("PATH"))))))
    ours += _set("memories.use_memories", False) + _set("memories.generate_memories", False)
    ours += _set("developer_instructions", _instructions(record, project, persona, own))
    if skills:      # Codex adds this list to the one of the person
        ours += _set("skills.config", [
            {"path": os.path.join(f, "SKILL.md"), "enabled": False}
            for f in sorted(skills.values())])
    lock = _lock(own, words, role)
    permission, words, says = _permission(record, project, role, words, own, closed)
    cut = len(_before(words))
    return words[:cut] + ours + permission + words[cut:], says, lock


def lock_of(record):
    """"wall" or the name of a guard in saystart.told(), for a chat of this record that is
    opened now, without words of its own."""
    return _lock(_own_settings(record, ()), [], record["ROLE"])


def _lock(own, words, role):
    if _too_weak(own):
        return "guard, Codex on Windows"
    if role != "plan" and (_typed_sandbox(words, role)[0] or _set_sandbox(own) == "own"):
        return "guard, own sandbox"
    return "guard, reviewer" if _asks_a_model(own, words) else "wall"


def never_asks(words, role):
    """Has the person typed that every command runs, without a sandbox and a question? A
    leading chat does not get such a word."""
    return role != "plan" and any(name in _NO_QUESTIONS for name, _, _ in _typed(words))


def _asks_a_model(own, words):
    """May another model than that of the chat let commands out of the sandbox? The person
    then sees no question. `user` is what Codex does by itself."""
    who = own.get("approvals_reviewer")
    for name, value, _taken in _typed(words):
        key, is_, given = value.partition("=")
        if name == "--approvals-reviewer":
            who = value
        elif name in ("-c", "--config") and is_ and key.strip() == "approvals_reviewer":
            who = given.strip().strip("\"'")
    return who not in (None, "user")


# --- the typed words ---------------------------------------------------------------
def _typed(words):
    """[(option, its value, the words it was typed with)] up to a bare `--`. A word that is
    no option has the name "". `-s X`, `-sX`, `-s=X`, `--sandbox X` and `--sandbox=X` are
    one thing to Codex, and here.
    """
    out, rest = [], _before(words)
    while rest:
        word = rest.pop(0)
        name, is_, value = _parted(word)
        taken = [word]
        if name in IMAGES and not is_:
            while rest and not rest[0].startswith("-"):
                taken.append(rest.pop(0))
        elif name in WITH_VALUE and not is_ and rest:
            value = rest.pop(0)
            taken.append(value)
        out.append((name, value, taken))
    return out


def _before(words):
    """The words up to a bare `--`: behind it all is text for the model."""
    return list(words[:words.index("--")] if "--" in words else words)


def _parted(word):
    """(option or "", does its value stand in this word too, the value)"""
    if not word.startswith("-") or word == "-":
        return "", True, word
    name, is_, value = word.partition("=")
    if len(name) > 2 and name[:2] in WITH_VALUE:    # never of a `--` word
        return word[:2], True, word[2:]
    return name, bool(is_), value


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
    """(the options for what the chat may do, the words that go on, lines to say).

    `exec resume`, `exec fork` and `exec review` know no `--sandbox` and no `--add-dir`.
    In front of all words Codex takes them, and there they count for each of these, too.
    """
    typed, words = _typed_sandbox(words, role)
    choice, weak = _set_sandbox(own), _too_weak(own)
    if role == "plan" and (weak or not closed):
        return [], ["--sandbox", "read-only"] + words, []
    if role != "plan" and (typed or weak or choice == "own"):
        return [], (["--add-dir", project] if project else []) + words, []
    writes, says = False, []
    if role != "plan" and choice != "read":
        writes = _may_be_written(project)
        says = [] if writes else _about_git(record, project)
    return _set("default_permissions", "memfor") + _set("permissions.memfor", _profile(
        record, project, writes, closed)), words, says


def _typed_sandbox(words, role):
    """(has the person typed a sandbox, the words that go on). For a leading chat such
    words are taken out: Codex takes only one of them."""
    left, found = [], False
    for name, value, taken in _typed(words):
        one = name in _OWN_SANDBOX or name in ("-c", "--config") and value.partition(
            "=")[0].strip() in ("sandbox_mode", "default_permissions")
        found = found or one
        left += [] if one and role == "plan" else taken
    return found, left + words[len(_before(words)):]


def _set_sandbox(own):
    """What the settings files choose: "read" or "write" (the project), "own" for what our
    profile cannot say, None for nothing. There are two keys for it, an older and a newer.
    """
    found = {{"read-only": "read", ":read-only": "read", "workspace-write": "write",
              ":workspace": "write"}.get(str(own[key]), "own")
             for key in ("sandbox_mode", "default_permissions") if own.get(key) is not None}
    if "write" in found and own.get("sandbox_workspace_write"):    # more folders, a network
        return "own"
    return next((word for word in ("own", "read", "write") if word in found), None)


def _too_weak(own):
    """Windows only: `unelevated` cannot close a folder for reading, and without a sandbox
    Codex asks for each command. With a profile it would run nothing at all."""
    return WINDOWS and _table(own, "windows").get("sandbox") not in ("elevated", "mxc")


def _profile(record, project, writes, closed):
    """The permission profile.

    With another memory it names what is open, not what is closed: as soon as Codex has
    one `deny` line for reading, no command leaves the sandbox any more, not even one
    that a rule allows, and `agentware learn` could save nothing (0.180.0, on purpose:
    `sandbox_override_for_first_attempt`). It has no third word, and a pattern only closes.
    So the list grows with the names beside a closed place, and _must_fit() looks at it.
    """
    engine, sign = record["ENGINE"], bool(_GLOB.search(project))
    kept = [linkedpath.real(folder) for folder in (
        engine, record["MEMORY"], paths.memfor_home(), closedplaces.harness_home("codex"))]
    if closed:
        profile = {}
        # A project with a sign can be opened only as a whole.
        writes = writes and not (sign and any(
            closedplaces.below(place, project) for place in closed))
        files, roots = _open(closed, project if writes else "", kept)
    else:
        profile = {"extends": ":workspace" if writes else ":read-only"}
        files, roots = _readable(kept[1:])
        roots += [project] if project else []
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
    if not project or not gitenv.below_a_repository(project):
        return False
    if _is_code(project):
        raise startrecord.Refused("sign in a path", sign=_CODE, path=project)
    return True


def _is_code(path):
    return MAC and _CODE in path


def _readable(folders):
    """({path: "read"}, roots). A path with a sign of a pattern is refused as a path, so it
    becomes a root of the chat: for reading that is the same."""
    signs = [path for path in folders if _GLOB.search(path)]
    return {path: "read" for path in folders if path not in signs}, signs


def _open(closed, project, kept):
    """({path: access}, roots) of all that is not closed. `project`: "" if nobody writes."""
    files, roots = {":minimal": "read"}, []
    if project:
        files.update((name, "write") for name, folder in _TEMPORARY.items() if not (
            _is_code(folder()) or any(
                closedplaces.below(c, linkedpath.real(folder())) for c in closed)))
    for path in closedplaces.all_but(closed):
        if _GLOB.search(path):
            roots.append(path)
            continue
        files[path] = "write" if project and _is_of_project(path, project, kept) else "read"
        inside, signs = _readable([
            k for k in kept if k != path and closedplaces.below(k, path)])
        files.update(inside)
        roots += signs
        if project and project != path and closedplaces.below(project, path):
            files[project] = "write"
    _must_fit(list(files.items()) + [(path, "read") for path in roots])
    return files, roots


def _must_fit(entries):
    """Refused if Codex could not hand this list to its sandbox: it would end with "Argument
    list too long", or the start itself would. The list is as long here as Codex writes it."""
    text = json.dumps([{"path": {"type": "path", "path": path}, "access": access}
                       for path, access in entries], ensure_ascii=False, separators=(",", ":"))
    if len(subprocess.list2cmdline([text]) if WINDOWS else os.fsencode(text)) > _LONGEST:
        (folder, count), = collections.Counter(
            os.path.dirname(path) for path, _access in entries).most_common(1)
        raise startrecord.Refused("too many names", path=folder, n=count)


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


def _about_git(record, project):
    """Said once for each project: was Codex opened here before, the person has read it."""
    before = any(r["HARNESS"] == "codex" and r["ROLE"] == "work"
                 and r["PROJECT"] == record["PROJECT"] and r["ID"] != record["ID"]
                 for r in startrecord.records())
    return [saystart.told("no git")] if project and not before else []


def _opens_nothing(words, closed, engine):
    """Refused if the person has typed a folder that would open another memory again."""
    typed = [(name, value) for name, value, _taken in _typed(words)
             if name in ("--add-dir", "-C", "--cd")]
    # Where a relative name begins, `-C` may have changed.
    begins = [engine] + [os.path.join(engine, value) for name, value in typed
                         if name != "--add-dir"]
    for _name, value in typed:
        for place in {linkedpath.real(os.path.join(folder, value)) for folder in begins}:
            if any(closedplaces.below(place, c) or closedplaces.below(c, place)
                   for c in closed):
                raise startrecord.Refused("other memory", path=value)


# --- chats -------------------------------------------------------------------------
def _said(words):
    """The words that are neither an option nor its value."""
    return [value for name, value, _taken in _typed(words) if not name]


def _chat_is_ours(record, words):
    """Refused if the words go on with a chat that is not known as one of my team."""
    said = _said(words)
    last = "--last" in [name for name, _value, _taken in _typed(words)]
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
    for word in _said(words)[:1] + [name for name, _value, _taken in _typed(words)]:
        if word in _ELSEWHERE:
            raise startrecord.Refused("word not passed on", word=word, harness="Codex",
                                      reason=NO_LOCK)


# --- what Codex's own settings say -------------------------------------------------
def _table(own, name):
    return own[name] if isinstance(own.get(name), dict) else {}


def _own_settings(record, words):
    """The settings of the computer, of the person and of the typed profile, joined as
    Codex joins them. One that cannot be read stops the start: it may name a sandbox."""
    home, typed = closedplaces.harness_home("codex"), _typed(words)
    files = [] if os.name == "nt" else ["/etc/codex/config.toml"]
    if not any(name == "--ignore-user-config" for name, _value, _taken in typed):
        files.append(os.path.join(home, "config.toml"))
    files += [os.path.join(home, value + ".config.toml") for name, value, _taken in typed
              if name in ("-p", "--profile")]
    own = {}
    for path in files:
        if os.path.exists(path):
            try:
                own = _joined(own, _read(path, record["PROGRAM"]))
            except (OSError, ValueError) as exc:
                raise startrecord.Refused("file unreadable", path=path, reason=getattr(
                    exc, "strerror", None) or str(exc)) from None
    return own


def _joined(under, over):
    """Two settings files: tables key by key, everything else as the later one says."""
    if not (isinstance(under, dict) and isinstance(over, dict)):
        return over
    return dict(under, **{k: _joined(under.get(k), v) for k, v in over.items()})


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
    "WITH_VALUE",
    "IMAGES",
    "argv",
    "lock_of",
    "never_asks",
]

__all__ = list(_EXPORTS)
