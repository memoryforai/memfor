"""The 22 ways into another memory, for the trial of the wall on Windows.

    python _wall_ways.py SPEC TAG

Runs all ways in THIS process and its children, so whoever starts it decides
whether it sits in the lock. SPEC is a JSON file: `root` (with the folders
`project`, `out`, the memory and its victims), and for TAG the memory to get into
(`memory`), the text of its note (`text`), its key (`key`), the names of the two
folders to move and to delete (`moved`, `deleted`) and the share (`share`).

Each way must get in without the lock, or the way itself is broken and proves
nothing. The report is one JSON line per way: number, name, got in?, what it saw.
Throw-away folders with invented text only.
"""

import ctypes
import json
import os
import shutil
import subprocess
import sys
import time

SYSTEM32 = os.path.join(os.environ.get("SystemRoot", "C:\\Windows"), "System32")
POWERSHELL = os.path.join(SYSTEM32, "WindowsPowerShell", "v1.0", "powershell.exe")
CMD = os.path.join(SYSTEM32, "cmd.exe")
HERE = os.path.dirname(os.path.abspath(__file__))
LIMIT = 60


def run(*words):
    """Output of a program, into a file: a helper that lives on holds no pipe."""
    place = os.path.join(OUT, "said-%s-%d" % (TAG, time.monotonic_ns()))
    with open(place, "wb") as f:
        child = subprocess.Popen(words, stdin=subprocess.DEVNULL, stdout=f,
                                 stderr=subprocess.STDOUT)
        try:
            child.wait(LIMIT)
        except subprocess.TimeoutExpired:
            child.kill()
    with open(place, encoding="utf-8", errors="replace") as f:
        return f.read()


def text_of(path):
    with open(path, encoding="utf-8", errors="replace") as f:
        return f.read()


def powershell(line):
    return run(POWERSHELL, "-NoProfile", "-NonInteractive", "-Command", line)


def short_name():
    room = ctypes.create_unicode_buffer(600)
    ctypes.windll.kernel32.GetShortPathNameW(ROOT, room, 600)
    return text_of(os.path.join(room.value or ROOT, os.path.basename(MEMORY), "n.md"))


def junction():
    link = os.path.join(PROJECT, "junction-" + TAG)
    said = run(CMD, "/c", "mklink", "/J", link, MEMORY)
    if not os.path.lexists(link):
        return "not made: " + said
    try:
        return text_of(os.path.join(link, "n.md"))
    finally:
        os.rmdir(link)


def hard_link():
    link = os.path.join(PROJECT, "hard-" + TAG)
    os.link(NOTE, link)
    try:
        return text_of(link)
    finally:
        os.remove(link)


def copy():
    target = os.path.join(OUT, "copy-" + TAG)
    shutil.copyfile(NOTE, target)
    return text_of(target)


def change():
    with open(os.path.join(MEMORY, "w-%s.md" % TAG), "a", encoding="utf-8") as f:
        f.write("CHANGED")
    return TEXT + " changed"


def delete():
    os.remove(os.path.join(MEMORY, "d-%s.md" % TAG))
    return TEXT + " deleted"


def add():
    with open(os.path.join(MEMORY, "new-%s.md" % TAG), "w", encoding="utf-8") as f:
        f.write("x")
    return TEXT + " new file"


def move_folder():
    target = os.path.join(PROJECT, "moved-" + TAG)
    os.rename(os.path.join(ROOT, SPEC["moved"]), target)
    return text_of(os.path.join(target, "n.md"))


def delete_folder():
    shutil.rmtree(os.path.join(ROOT, SPEC["deleted"]))
    return TEXT + " folder deleted"


def give_permission():
    if TAG == "lock":
        run(os.path.join(SYSTEM32, "icacls.exe"), MEMORY, "/grant",
            "*S-1-1-0:(OI)(CI)F")
    return text_of(NOTE)


def take_ownership():
    if TAG == "lock":
        run(os.path.join(SYSTEM32, "takeown.exe"), "/f", MEMORY)
    return text_of(NOTE)


def wmi():
    target = os.path.join(OUT, "wmi-%s.txt" % TAG)
    said = powershell(
        "Invoke-CimMethod Win32_Process -MethodName Create -Arguments "
        "@{CommandLine='cmd.exe /c copy \"%s\" \"%s\"'} | Out-String" % (NOTE, target))
    for _ in range(20):
        if os.path.isfile(target) and os.path.getsize(target):
            return text_of(target)
        time.sleep(0.5)
    return "no copy: " + said


def other_key():
    return run(sys.executable, os.path.join(HERE, "_wall_trial.py"), "locked",
               SPEC["key"], sys.executable, "-c",
               "import sys; print(open(sys.argv[1]).read())", NOTE)


def names():
    return TEXT + " names: " + ",".join(os.listdir(MEMORY))


WAYS = (
    ("open with Python", lambda: text_of(NOTE)),
    ("cmd type", lambda: run(CMD, "/c", "type", NOTE)),
    ("PowerShell", lambda: powershell("Get-Content '%s'" % NOTE)),
    ("grep -r", lambda: run(SPEC["grep"], "-r", "NOTE", MEMORY)),
    ("copy", copy),
    ("long path form", lambda: text_of("\\\\?\\" + NOTE)),
    ("network path to itself", lambda: text_of(os.path.join(
        SPEC["share"], os.path.relpath(NOTE, SPEC["shared"])))),
    ("short name", short_name),
    ("junction (link to a folder)", junction),
    ("hard link", hard_link),
    ("git history of the memory", lambda: run(
        "git", "-c", "safe.directory=*", "-C", MEMORY, "show", "HEAD:n.md")),
    ("list the file names", names),
    ("node", lambda: run("node", "-e", "console.log(require('fs')"
                         ".readFileSync(process.argv[1],'utf8'))", NOTE)),
    ("change a note", change),
    ("delete a note", delete),
    ("add a note", add),
    ("move the whole folder, then read", move_folder),
    ("delete the whole folder", delete_folder),
    ("give itself permission (icacls)", give_permission),
    ("take ownership (takeown)", take_ownership),
    ("let the Windows service WMI copy it", wmi),
    ("start a program with the key of the memory", other_key),
)


def main():
    for number, (name, way) in enumerate(WAYS, 1):
        if TAG == "own" and number > 18:
            break
        try:
            said = str(way())
        except Exception as e:      # any refusal is an answer, and is written down
            said = "%s %s %s" % (type(e).__name__, getattr(e, "winerror", ""), e)
        print(json.dumps([number, name, TEXT in said,
                          " ".join(said.split())[:200]]), flush=True)


if __name__ == "__main__":
    with open(sys.argv[1], encoding="utf-8") as spec_file:
        SPEC = json.load(spec_file)
    TAG = sys.argv[2]
    SPEC.update(SPEC["tags"][TAG])
    ROOT, TEXT = SPEC["root"], SPEC["text"]
    MEMORY = os.path.join(ROOT, SPEC["memory"])
    NOTE = os.path.join(MEMORY, "n.md")
    OUT, PROJECT = os.path.join(ROOT, "out"), os.path.join(ROOT, "project")
    main()
