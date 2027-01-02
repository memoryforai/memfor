"""agentware_lib.ops.gitlists — the person's own lists for git, which memfor's git would miss (layer: ops).

Owns: front(), the words in front of a git call that name the two lists that a person
keeps for all clones, of the files that git ignores and of the attributes of files; and
for_cron() and for_launchd(), which tell a scheduled run where they are.
Does NOT own: what git gets to see of the shell (agentware_lib.ops.gitenv, which calls
this for each git); which files a save takes along (agentware_lib.ops.savelist).
Layer deps: ops -> none.
Fan-in: 0 (modules that import this; see catalog/modules.json depended_on_by; regen: python3 tests/_manifest_gen.py --write).

As a rule git finds both lists by itself. But with $XDG_CONFIG_HOME, or a variable like
$GIT_CONFIG_GLOBAL, they stand in a place of which memfor's git knows nothing, and what
the person's git ignores would go to everybody. Only the two lists are taken from there,
no other setting: those of the server and of the login stay as they are in every call.
"""

import html
import os
import re
import shlex

#: Where the shell of a person says that git's settings lie. A chat gets these too.
PLACES = ("XDG_CONFIG_HOME", "GIT_CONFIG_GLOBAL", "GIT_CONFIG_SYSTEM", "GIT_CONFIG_NOSYSTEM")

_LISTS = (("core.excludesfile", "ignore"), ("core.attributesfile", "attributes"))


#: What was found out in this process: {(folder, home, the variables): the words}.
_KNOWN = {}


def front(folder, env, ask):
    """("-c", "core.excludesFile=...", ...) for this folder, or () without such a list.

    `env`: what git gets to see. `ask(words, env)`: git's answer as bytes. It is asked
    once in each folder, for a setting of the clone goes before one of the person.
    """
    own = os.environ.get("XDG_CONFIG_HOME") or ""
    own = own if os.path.isabs(own) and os.path.isdir(os.path.join(own, "git")) else ""
    more = {name: value for name, value in os.environ.items()
            if name.upper().startswith("GIT_CONFIG")}
    if not own and not more:
        return ()
    if own:
        more["XDG_CONFIG_HOME"] = own
    key = folder, env.get("HOME"), tuple(sorted(more.items()))
    if key not in _KNOWN:
        said = dict(row.split("\n", 1) for row in os.fsdecode(ask(
            ("config", "-z", "--type=path", "--get-regexp",
             r"^core\.(excludesfile|attributesfile)$"),
            dict(env, **more))).split("\0") if "\n" in row)
        _KNOWN[key] = tuple(word for setting, name in _LISTS for word in _named(
            setting, said.get(setting), own and os.path.join(own, "git", name)))
    return _KNOWN[key]


def _named(setting, said, usual):
    """The two words for one list: where a setting has it, else the usual place."""
    path = said or (usual if os.path.isfile(usual) else None)
    return ("-c", "%s=%s" % (setting, path)) if path else ()


# --- a run without a shell ---------------------------------------------------
def _places():
    """{variable: its folder or file}, where this shell keeps the person's settings of git.

    A scheduled run knows nothing of the shell, so what the person's git ignores would go
    to everybody at night. Not $GIT_CONFIG_COUNT and its values: a login can stand there.
    """
    return {name: os.environ[name] for name in ("XDG_CONFIG_HOME", "GIT_CONFIG_GLOBAL")
            if os.path.isabs(os.environ.get(name) or "")
            and not re.search(r"[\x00-\x1f]", os.environ[name])}


def for_cron():
    """What stands before the command in a crontab line, where a bare % would end it."""
    return "".join("%s=%s " % (name, shlex.quote(place).replace("%", "\\%"))
                   for name, place in _places().items())


def for_launchd():
    """The entry of a LaunchAgent, "" without such a place."""
    rows = "".join("    <key>%s</key>\n    <string>%s</string>\n" % (name, html.escape(place))
                   for name, place in _places().items())
    return rows and "  <key>EnvironmentVariables</key>\n  <dict>\n%s  </dict>\n" % rows


_EXPORTS = [
    "PLACES",
    "front",
    "for_cron",
    "for_launchd",
]

__all__ = list(_EXPORTS)
