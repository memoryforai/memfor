#!/usr/bin/env python3
"""Which folders `tests/clean.sh` may hand to a command as home or memory.

    python3 -I tests/_clean_places.py check HOME MEMORY      '' = not given
    python3 -I tests/_clean_places.py scratch SEEN MEMORY HOME

`check` runs in the CALLER's environment, before anything is made. It refuses the
home folder of the person who runs the tests, everything inside `~/.memfor` and
`~/.agentware*`, and every memory that the real settings name. The home comes from
the user database, never from `$HOME`: a caller that has changed `$HOME` is
exactly the one that must not be believed.

`scratch` gets the answer of the engine (SEEN) in the clean environment and
refuses it unless it is empty, the scratch memory, or inside the kept home.

Exit 0, or 2 with one line on stderr that names the folder and the reason. A
settings file that cannot be read is named too, and its folder refused: which
memory stands in it nobody can say. Stdlib only, reads only.
"""

import glob
import json
import os
import sys

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))

#: The keys of `config.env` that name a memory, and the caller's variables.
MEMORY_KEYS = ("AGENTWARE_KNOWLEDGE_DIR", "AGENTWARE_ORG_ROOT")


def real_home():
    """The person's home folder as the system knows it, whatever `$HOME` says."""
    if os.name != "nt":
        import pwd
        return pwd.getpwuid(os.getuid()).pw_dir
    import ctypes
    import uuid
    profile = uuid.UUID("5E6C858F-0E22-4760-9AFE-EA3317B67173")  # FOLDERID_Profile
    found = ctypes.c_wchar_p()
    code = ctypes.windll.shell32.SHGetKnownFolderPath(
        (ctypes.c_byte * 16).from_buffer_copy(profile.bytes_le), 0, None,
        ctypes.byref(found))
    if code or not found.value:
        raise OSError("Windows does not name the profile folder (%s)" % code)
    return found.value


def _chain(path):
    """`path` and every folder above it."""
    while True:
        yield path
        above = os.path.dirname(path)
        if above == path:
            return
        path = above


def _same(one, two):
    try:
        return os.path.samefile(one, two)
    except OSError:       # one of them is not there: only the spelling is left
        return os.path.normcase(one) == os.path.normcase(two)


def inside(path, folder):
    """Is `path` that folder or below it? Links and letter case do not matter."""
    folder = os.path.realpath(folder)
    return any(_same(step, folder) for step in _chain(os.path.realpath(path)))


def _in_private_folder(path, home):
    """Below `~/.memfor` or `~/.agentware*`, also one that is not made yet."""
    for spelling in (os.path.abspath(path), os.path.realpath(path)):
        for step in _chain(spelling):
            name = os.path.basename(step).lower()
            if (name == ".memfor" or name.startswith(".agentware")) \
                    and _same(os.path.dirname(step), home):
                return step
    for folder in [os.path.join(home, ".memfor")] \
            + glob.glob(os.path.join(glob.escape(home), ".agentware*")):
        if os.path.isdir(folder) and inside(path, folder):
            return folder
    return None


def _from_config_env(text):
    for line in text.splitlines():
        key, equals, value = line.strip().partition("=")
        if equals and key.strip() in MEMORY_KEYS:
            yield value.strip().strip('"').strip("'")


def _from_settings_json(text):
    data = json.loads(text)
    yield data.get("flat")
    for repository in (data.get("repositories") or {}).values():
        yield repository.get("folder")
        for old in repository.get("moved_from") or []:
            yield old


def named_memories(home, env):
    """(memories the real settings name, settings files nobody can read)."""
    files = [(path, _from_config_env) for path in
             sorted(glob.glob(os.path.join(glob.escape(home), ".agentware*",
                                           "config.env")))
             + [os.path.join(home, ".agentware", "config.env"),
                os.path.join(REPO_ROOT, ".agentware", "config.env")]]
    if env.get("AGENTWARE_CONFIG_HOME", "").strip():
        files.append((os.path.join(env["AGENTWARE_CONFIG_HOME"].strip(),
                                   "config.env"), _from_config_env))
    files.append((os.path.join(home, ".memfor", "settings.json"),
                  _from_settings_json))
    memories, closed = [], []
    # Inside clean.sh the variables name the scratch memory, not a real one.
    if not env.get("AGENTWARE_TESTS_CLEAN"):
        memories += [env.get(key) for key in MEMORY_KEYS]
    for path, read in files:
        try:
            with open(path, encoding="utf-8-sig") as f:
                memories += list(read(f.read()))
        except (FileNotFoundError, NotADirectoryError):
            continue
        except (OSError, ValueError, AttributeError, TypeError):
            if path not in closed:
                closed.append(path)
    return [_at_home(m, home) for m in memories
            if isinstance(m, str) and m.strip()], closed


def _at_home(path, home):
    """`~` means the REAL home here, not the `$HOME` of whoever called."""
    path = path.strip()
    if path == "~" or path[:2] in ("~/", "~\\"):
        path = os.path.join(home, path[2:])
    return os.path.abspath(path)


def refusal(path, home, memories=(), closed=()):
    """Why `path` may not be handed to a test, or None."""
    if inside(home, path):
        return "that is the real home folder, or holds it"
    private = _in_private_folder(path, home)
    if private:
        return "it lies in %s" % private
    for memory in memories:
        if inside(path, memory) or inside(memory, path):
            return "the real settings name the memory %s" % memory
    for settings in closed:
        if inside(path, os.path.dirname(settings)):
            return "nobody can read the settings beside it, %s" % settings
    return None


def check(given, env):
    """`given`: (word, folder) pairs. Returns the exit code."""
    home = real_home()
    memories, closed = named_memories(home, env)
    for settings in closed:
        sys.stderr.write("clean.sh: cannot read %s, so its folder is closed\n"
                         % settings)
    for word, path in given:
        why = refusal(path, home, memories, closed) if path else None
        if why:
            sys.stderr.write("clean.sh: nothing started, %s %s is refused: %s\n"
                             % (word, path, why))
            return 2
    return 0


def scratch(seen, memory, home):
    """Is the engine's answer nothing, the scratch memory, or in the kept home?"""
    if not seen or (memory and _same(os.path.realpath(seen),
                                     os.path.realpath(memory))) \
            or inside(seen, home):
        return 0
    sys.stderr.write("clean.sh: nothing started, the engine would use %s, "
                     "which is not the scratch memory\n" % seen)
    return 2


def main(argv):
    if len(argv) == 3 and argv[0] == "check":
        return check((("--home", argv[1]), ("--memory", argv[2])), os.environ)
    if len(argv) == 4 and argv[0] == "scratch":
        return scratch(*argv[1:])
    sys.stderr.write(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
