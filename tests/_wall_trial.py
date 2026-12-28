#!/usr/bin/env python3
"""The wall on Windows, the smallest form that can be tried: three lines in front
of a folder's permissions, a session token that may use one key, a child in it.

    python _wall_trial.py set FOLDER STATE [--die N]     put the lines on
    python _wall_trial.py off FOLDER STATE [--die N]     take them off again
    python _wall_trial.py locked KEY[,KEY] PROGRAM …     start it in the lock

It is for the trial only (`tests/integration/test_wall_trial.py`); the product
gets its own module when the trial has said yes. `--die N` ends the process hard
at step N, as a kill would. STATE is the file that names an unfinished folder.

The three lines, in this order, handed down to everything in the folder: the key
of this folder may read, write and delete; the closed mark may nothing; the owner
may everything. What stood there before stays. Only a token that carries the
closed mark notices them, because Windows then asks a second time with the
restricted list and stops at the first line that answers.

Standard library only (`ctypes`). Importable everywhere, usable on Windows.
"""

import ctypes
import hashlib
import os
import re
import struct
import subprocess
import sys

OURS = "S-1-5-21-1835363686-1869753719"
CLOSED = OURS + "-0-1"
READ_WRITE_DELETE, EVERYTHING = "0x1301bf", "FA"
#: Everything, and one bit more that means nothing for files. Without it Windows
#: makes ONE line out of ours and an equal owner line that was there before, and
#: taking ours off then takes the person's own line away. Where a line is handed
#: down, Windows drops the bit again; there nothing has to be told apart.
EVERYTHING_OF_OURS = "0x1f03ff"

DACL, PROTECTED, UNPROTECTED = 4, 0x80000000, 0x20000000
REPARSE_POINT = 0x400

if os.name == "nt":
    from ctypes import wintypes as w
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    advapi = ctypes.WinDLL("advapi32", use_last_error=True)

    class SidAndAttributes(ctypes.Structure):
        _fields_ = [("sid", ctypes.c_void_p), ("attributes", w.DWORD)]

    class StartupInfo(ctypes.Structure):
        _fields_ = [("cb", w.DWORD), ("r1", w.LPWSTR), ("desktop", w.LPWSTR),
                    ("title", w.LPWSTR)] + [(n, w.DWORD) for n in (
                        "x", "y", "xs", "ys", "xc", "yc", "fill", "flags")] + [
                    ("show", w.WORD), ("r2", w.WORD), ("r3", ctypes.c_void_p),
                    ("stdin", w.HANDLE), ("stdout", w.HANDLE), ("stderr", w.HANDLE)]

    class ProcessInfo(ctypes.Structure):
        _fields_ = [("process", w.HANDLE), ("thread", w.HANDLE),
                    ("pid", w.DWORD), ("tid", w.DWORD)]

    P, PP = ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p)
    for dll, name, result, arguments in (
            (kernel, "GetCurrentProcess", w.HANDLE, []),
            (kernel, "GetStdHandle", w.HANDLE, [w.DWORD]),
            (kernel, "SetHandleInformation", w.BOOL, [w.HANDLE, w.DWORD, w.DWORD]),
            (kernel, "WaitForSingleObject", w.DWORD, [w.HANDLE, w.DWORD]),
            (kernel, "GetExitCodeProcess", w.BOOL, [w.HANDLE, ctypes.POINTER(w.DWORD)]),
            (kernel, "LocalFree", P, [P]),
            (kernel, "CloseHandle", w.BOOL, [w.HANDLE]),
            (advapi, "OpenProcessToken", w.BOOL,
             [w.HANDLE, w.DWORD, ctypes.POINTER(w.HANDLE)]),
            (advapi, "GetTokenInformation", w.BOOL,
             [w.HANDLE, ctypes.c_int, P, w.DWORD, ctypes.POINTER(w.DWORD)]),
            (advapi, "ConvertStringSidToSidW", w.BOOL, [w.LPCWSTR, PP]),
            (advapi, "CreateRestrictedToken", w.BOOL,
             [w.HANDLE, w.DWORD, w.DWORD, P, w.DWORD, P, w.DWORD, P,
              ctypes.POINTER(w.HANDLE)]),
            (advapi, "CreateProcessAsUserW", w.BOOL,
             [w.HANDLE, w.LPCWSTR, w.LPWSTR, P, P, w.BOOL, w.DWORD, P, w.LPCWSTR,
              ctypes.POINTER(StartupInfo), ctypes.POINTER(ProcessInfo)]),
            (advapi, "GetNamedSecurityInfoW", w.DWORD,
             [w.LPCWSTR, ctypes.c_int, w.DWORD, P, P, PP, P, PP]),
            (advapi, "SetNamedSecurityInfoW", w.DWORD,
             [w.LPCWSTR, ctypes.c_int, w.DWORD, P, P, P, P]),
            (advapi, "GetSecurityDescriptorDacl", w.BOOL,
             [P, ctypes.POINTER(w.BOOL), PP, ctypes.POINTER(w.BOOL)]),
            (advapi, "ConvertSecurityDescriptorToStringSecurityDescriptorW", w.BOOL,
             [P, w.DWORD, w.DWORD, PP, P]),
            (advapi, "ConvertStringSecurityDescriptorToSecurityDescriptorW", w.BOOL,
             [w.LPCWSTR, w.DWORD, PP, P])):
        function = getattr(dll, name)
        function.restype, function.argtypes = result, arguments


def ok(answer, what):
    if not answer:
        code = ctypes.get_last_error()
        raise OSError(0, "%s: %s" % (what, ctypes.FormatError(code)), None, code)


def key_of(folder):
    """The key of a walled folder, worked out again by whoever needs it."""
    text = os.path.realpath(folder).lower().encode("utf-8")
    return "%s-%d-%d" % ((OURS,) + struct.unpack(">II", hashlib.sha256(text).digest()[:8]))


# ---- the text of permissions (SDDL), no Windows needed ----------------------

def split(text):
    """SDDL -> (is it closed to lines from above?, [its lines])."""
    marks, _, _ = text.partition("(")
    return "P" in marks.partition("D:")[2].replace("NO_ACCESS_CONTROL", ""), \
        re.findall(r"\(([^()]*)\)", text)


def fields(line):
    """(kind, handed down?, rights, who) of one line."""
    kind, flags, rights, _object, _inherit, who = line.split(";")[:6]
    return kind, "ID" in re.findall("..", flags), rights, \
        "OW" if who == "S-1-3-4" else who


def three(key, folder):
    down = "OICI" if folder else ""
    return ["A;%s;%s;;;%s" % (down, READ_WRITE_DELETE, key),
            "D;%s;%s;;;%s" % (down, EVERYTHING, CLOSED),
            "A;%s;%s;;;OW" % (down, EVERYTHING_OF_OURS)]


def without_ours(lines):
    """The lines that are not ours: we know ours by our numbers and by the bit."""
    return [x for x in lines if not fields(x)[3].startswith(OURS + "-")
            and fields(x)[2:] != (EVERYTHING_OF_OURS, "OW")]


def has_ours(lines):
    """Our third line never stands without the two that carry our numbers."""
    return any(fields(x)[3].startswith(OURS + "-") for x in lines)


def plain(line):
    """A line without its marks for handing down and without the extra bit."""
    kind, _down, rights, who = fields(line)
    return kind, EVERYTHING if rights == EVERYTHING_OF_OURS else rights, who


def is_right(lines, key):
    """Do the three lines of this place stand, in order, before every other line
    that allows something?"""
    want = [plain(x) for x in three(key, True)]
    seen = [plain(x) for x in lines if fields(x)[0] != "D" or fields(x)[3] == CLOSED]
    foreign = [x for x in lines if fields(x)[3].startswith(OURS + "-")
               and fields(x)[3] not in (key, CLOSED)]
    return seen[:3] == want and not foreign


# ---- the same on a file ------------------------------------------------------

def read(path):
    """The permissions of a file as text, never through a link."""
    acl, descriptor, text = P(), P(), P()
    code = advapi.GetNamedSecurityInfoW(path, 1, DACL, None, None,
                                        ctypes.byref(acl), None,
                                        ctypes.byref(descriptor))
    if code:
        raise OSError(0, "read permissions: " + ctypes.FormatError(code), path, code)
    try:
        ok(advapi.ConvertSecurityDescriptorToStringSecurityDescriptorW(
            descriptor, 1, DACL, ctypes.byref(text), None), "permissions to text")
        try:
            return ctypes.wstring_at(text.value)
        finally:
            kernel.LocalFree(text)
    finally:
        kernel.LocalFree(descriptor)


def write(path, protected, lines):
    """Set the file's OWN lines; Windows adds what comes from above, and hands
    the lines of a folder down to everything in it."""
    descriptor, acl = P(), P()
    there, by_default = w.BOOL(), w.BOOL()
    ok(advapi.ConvertStringSecurityDescriptorToSecurityDescriptorW(
        "D:" + "".join("(%s)" % x for x in lines), 1, ctypes.byref(descriptor),
        None), "text to permissions")
    try:
        ok(advapi.GetSecurityDescriptorDacl(descriptor, ctypes.byref(there),
                                            ctypes.byref(acl),
                                            ctypes.byref(by_default)), "list")
        code = advapi.SetNamedSecurityInfoW(
            path, 1, DACL | (PROTECTED if protected else UNPROTECTED), None, None,
            acl, None)
        if code:
            raise OSError(0, "set permissions: " + ctypes.FormatError(code), path,
                          code)
    finally:
        kernel.LocalFree(descriptor)


def own_lines(lines):
    return [x for x in lines if not fields(x)[1]]


def put_on(path, key, top=False):
    """Returns whether something had to be set."""
    protected, lines = split(read(path))
    if is_right(lines, key) and (not top or not all(fields(x)[1] for x in lines[:3])):
        return False
    own = without_ours(own_lines(lines))
    if not top:         # first only what comes from above, anew
        write(path, protected, own)
        if is_right(split(read(path))[1], key):
            return True
    write(path, protected, three(key, os.path.isdir(path)) + own)
    return True


def take_off(path):
    protected, lines = split(read(path))
    if not has_ours(lines):
        return False
    write(path, protected, without_ours(own_lines(lines)))
    return True


def is_link(entry):
    return bool(entry.stat(follow_symlinks=False).st_file_attributes & REPARSE_POINT)


def walk(folder):
    """Every file and folder below, never through a link or junction."""
    with os.scandir(folder) as entries:
        for entry in sorted(entries, key=lambda e: e.name):
            if is_link(entry):
                continue
            yield entry.path
            if entry.is_dir(follow_symlinks=False):
                yield from walk(entry.path)


def no_lines_possible(folder):
    """Why this folder can get no lines: a shared file, or one without a list."""
    for path in [folder] + list(walk(folder)):
        if not os.path.isdir(path) and os.stat(path).st_nlink > 1:
            return "a file is shared by hard link: " + path
        if "NO_ACCESS_CONTROL" in read(path):
            return "a file has no list of permissions: " + path
    return None


def change(folder, state, on, step):
    """Put the lines on or take them off. Can be cut anywhere and called again."""
    step("begin")
    why = no_lines_possible(folder)
    if why:
        raise SystemExit(why)
    step("looked through")
    with open(state, "w", encoding="utf-8") as f:
        f.write(folder)
    step("noted")
    one = (lambda path, top=False: put_on(path, key_of(folder), top)) if on \
        else (lambda path, top=False: take_off(path))
    one(folder, True)
    step("top")
    for path in walk(folder):
        if one(path):
            step(path)
    step("walked")
    os.remove(state)
    step("done")


def wrong(folder, on):
    """The files that are not as they should be after `change`."""
    key = key_of(folder)
    bad = []
    for path in [folder] + list(walk(folder)):
        lines = split(read(path))[1]
        if not (is_right(lines, key) if on else not has_ours(lines)):
            bad.append(path)
    return bad


# ---- the token and the child -------------------------------------------------

def token_groups(token):
    """The numbers of the person and of all his groups that are switched on."""
    def ask(kind):
        size = w.DWORD()
        advapi.GetTokenInformation(token, kind, None, 0, ctypes.byref(size))
        room = ctypes.create_string_buffer(size.value)
        ok(advapi.GetTokenInformation(token, kind, room, size, ctypes.byref(size)),
           "ask the token")
        return room

    user, groups = ask(1), ask(2)
    found = [SidAndAttributes.from_buffer(user).sid]
    count = w.DWORD.from_buffer(groups).value
    offset = ctypes.sizeof(ctypes.c_void_p)
    for row in (SidAndAttributes * count).from_buffer(groups, offset):
        if row.attributes & 0x4 and not row.attributes & 0x20:  # on; no integrity
            found.append(row.sid)
    return found, (user, groups)


def locked_token(keys, flags=1, closed=True):
    """flags 1 = without the powers of an administrator (DISABLE_MAX_PRIVILEGE).
    Other values are only for finding out why something breaks in the lock."""
    mine, new = w.HANDLE(), w.HANDLE()
    ok(advapi.OpenProcessToken(kernel.GetCurrentProcess(), 0xF01FF,
                               ctypes.byref(mine)), "open the token")
    sids, _keep = token_groups(mine)
    for text in ["S-1-5-12"] + ([CLOSED] if closed else []) + list(keys):
        sid = ctypes.c_void_p()
        ok(advapi.ConvertStringSidToSidW(text, ctypes.byref(sid)), "number " + text)
        sids.append(sid.value)
    rows = (SidAndAttributes * len(sids))(*[SidAndAttributes(s, 0) for s in sids])
    ok(advapi.CreateRestrictedToken(mine, flags, 0, None, 0, None, len(rows), rows,
                                    ctypes.byref(new)), "make the locked token")
    return new


def start_locked(keys, words, **how):
    """Run a program in the lock with our input and output; its exit code."""
    info, child = StartupInfo(), ProcessInfo()
    info.cb, info.flags = ctypes.sizeof(info), 0x100
    handles = [kernel.GetStdHandle(0xFFFFFFFF & n) for n in (-10, -11, -12)]
    for handle in handles:
        kernel.SetHandleInformation(handle, 1, 1)
    info.stdin, info.stdout, info.stderr = handles
    line = ctypes.create_unicode_buffer(subprocess.list2cmdline(words))
    ok(advapi.CreateProcessAsUserW(locked_token(keys, **how), None, line, None, None, True,
                                   0, None, None, ctypes.byref(info),
                                   ctypes.byref(child)), "start " + words[0])
    kernel.WaitForSingleObject(child.process, 0xFFFFFFFF)
    code = w.DWORD()
    kernel.GetExitCodeProcess(child.process, ctypes.byref(code))
    return code.value


def main(argv):
    if argv[0].startswith("locked"):
        how = {"locked": {}, "locked-with-powers": {"flags": 0},
               "locked-without-mark": {"closed": False}}[argv[0]]
        return start_locked([k for k in argv[1].split(",") if k], argv[2:], **how)
    die = int(argv[4]) if argv[3:4] == ["--die"] else 0
    count = [0]

    def step(name):
        count[0] += 1
        if count[0] == die:
            os._exit(77)
        if name == "done":
            with open(argv[2] + ".steps", "w", encoding="utf-8") as f:
                f.write(str(count[0]))

    change(argv[1], argv[2], argv[0] == "set", step)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
