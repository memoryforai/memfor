"""The load programs with `--chats`: every writer that names a team sits in a chat.

A chat has a real start record. The load program stands for its harness, so each command
that it starts is a command of that chat. A chat lives on while the defaults change; it
ends when its team gets a new name (`close`). The settings of memfor lie on each computer too.
A command that names no team is to them a program whose chat has lost its record:
it is refused.
"""

import json
import os
import subprocess
import sys
import threading

#: Set for the program and for the processes that it hands its series to.
SWITCH = "LOAD_CHATS"
_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.realpath(__file__))))
_OPEN = {}
_LOCK = threading.Lock()

#: Runs in the home of that computer.
_CHAT = r"""
import json, os, sys
sys.path.insert(0, sys.argv[1])
import agentware_lib.core.config.mysettings as mysettings
import agentware_lib.core.startrecord as startrecord
pid, clone, id_ = int(sys.argv[2]), sys.argv[3], sys.argv[4]
name, teams = os.path.basename(clone), {}
for team in os.listdir(os.path.join(clone, "teams")):
    try:
        with open(os.path.join(clone, "teams", team, ".team-id")) as f:
            teams[f.read().strip()] = team
    except OSError:
        pass
def edit(data):
    data["repositories"].setdefault(name, {"folder": clone, "me": "ana", "teams": teams})
    data.setdefault("harnesses", {})["claude"] = {"program": sys.executable}
    data.setdefault("default", {}).setdefault("harness", "claude")
    if id_ and pid < 0:
        mysettings.choose_default(data, id_)
mysettings.change(edit, create=True)
if pid > 0:
    record = startrecord.write({
        "TEAM_ID": id_, "TEAM": teams[id_], "REPO_NAME": name, "REPO": clone,
        "MEMORY": os.path.join(clone, "teams", teams[id_]), "ME": "ana",
        "HARNESS": "claude", "PROGRAM": sys.executable, "SWITCHES": "", "WHY": "typed",
        "KIND": "chat", "ROLE": "work", "PROJECT": ""}, pid=pid)
    print(json.dumps(startrecord.handover(record)))
"""


def wanted():
    return bool(os.environ.get(SWITCH))


def _helper(env, pid, clone, id_):
    done = subprocess.run(
        [sys.executable, "-c", _CHAT, os.path.join(_ROOT, "scripts"), str(pid), clone, id_],
        env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    if done.returncode:
        raise RuntimeError("no chat for %s: %s" % (id_, done.stderr.decode()[-600:]))
    return done.stdout


def id_of(clone, team):
    """The id that `_load_support.Server` has given. No later name of a team changes it."""
    return "id-%s-%s" % (os.path.basename(clone), team.split("-")[0])


def opened(env, clone, team):
    """The variables of the chat of this team on this computer; the first one opens it."""
    key = (os.getpid(), env["HOME"], clone, id_of(clone, team))
    with _LOCK:
        if key not in _OPEN:
            _OPEN[key] = json.loads(_helper(env, os.getpid(), clone, key[-1]))
    return _OPEN[key]


def close(env=None):
    """This chat ends, or all. The next command for its team opens another one."""
    with _LOCK:
        for key in [k for k, given in _OPEN.items() if env is None
                    or given["MEMFOR_START"] == env.get("MEMFOR_START")]:
            del _OPEN[key]


def new_default(env, clone, team):
    """What `memfor setup default --team` writes: the settings change beside open chats."""
    with _LOCK:
        _helper(env, -1, clone, id_of(clone, team))
