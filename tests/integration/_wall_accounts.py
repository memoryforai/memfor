"""Throw-away accounts, a share and sign-ins, for the trial of the wall on Windows.

The trial makes ordinary accounts and needs an administrator, so it runs only on
a machine that is thrown away afterwards: `disposable()` asks for the mark that
GitHub's machine images carry. Passwords are random, stay in this process, and
stand on no command line and in no output.
"""

import contextlib
import ctypes
import os
import secrets
import subprocess

if os.name == "nt":
    import winreg
    from ctypes import wintypes as w

    import _wall_trial as wall

    net = ctypes.WinDLL("netapi32")
    advapi, kernel = wall.advapi, wall.kernel

    class UserInfo(ctypes.Structure):
        _fields_ = [("name", w.LPWSTR), ("password", w.LPWSTR), ("age", w.DWORD),
                    ("kind", w.DWORD), ("home", w.LPWSTR), ("comment", w.LPWSTR),
                    ("flags", w.DWORD), ("script", w.LPWSTR)]

    class Member(ctypes.Structure):
        _fields_ = [("name", w.LPWSTR)]

    net.NetUserAdd.argtypes = [w.LPCWSTR, w.DWORD, ctypes.c_void_p, ctypes.c_void_p]
    net.NetUserDel.argtypes = [w.LPCWSTR, w.LPCWSTR]
    net.NetLocalGroupAddMembers.argtypes = [w.LPCWSTR, w.LPCWSTR, w.DWORD,
                                            ctypes.c_void_p, w.DWORD]
    advapi.LookupAccountSidW.argtypes = [
        w.LPCWSTR, ctypes.c_void_p, w.LPWSTR, ctypes.POINTER(w.DWORD), w.LPWSTR,
        ctypes.POINTER(w.DWORD), ctypes.POINTER(w.DWORD)]
    advapi.LogonUserW.argtypes = [w.LPCWSTR, w.LPCWSTR, w.LPCWSTR, w.DWORD, w.DWORD,
                                  ctypes.POINTER(w.HANDLE)]
    advapi.ImpersonateLoggedOnUser.argtypes = [w.HANDLE]
    advapi.CreateProcessWithLogonW.argtypes = [
        w.LPCWSTR, w.LPCWSTR, w.LPCWSTR, w.DWORD, w.LPCWSTR, w.LPWSTR, w.DWORD,
        ctypes.c_void_p, w.LPCWSTR, ctypes.POINTER(wall.StartupInfo),
        ctypes.POINTER(wall.ProcessInfo)]
    kernel.TerminateProcess.argtypes = [w.HANDLE, w.UINT]

USERS, PERFORMANCE_LOG_USERS, EVERYONE = "S-1-5-32-545", "S-1-5-32-559", "S-1-1-0"
SIGN_INS = {"interactive": 2, "network": 3, "batch job": 4}


def disposable():
    """Is this a machine image of GitHub? The job's variables do not reach us."""
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet"
                            r"\Control\Session Manager\Environment") as key:
            return bool(winreg.QueryValueEx(key, "ImageOS")[0]
                        and winreg.QueryValueEx(key, "ImageVersion")[0])
    except OSError:
        return False


def name_of(sid_text):
    """The name of a built-in group in the language of this computer."""
    sid = ctypes.c_void_p()
    wall.ok(advapi.ConvertStringSidToSidW(sid_text, ctypes.byref(sid)), sid_text)
    name, domain = (ctypes.create_unicode_buffer(256) for _ in range(2))
    kind = w.DWORD()
    wall.ok(advapi.LookupAccountSidW(
        None, sid, name, ctypes.byref(w.DWORD(256)), domain,
        ctypes.byref(w.DWORD(256)), ctypes.byref(kind)), "name of " + sid_text)
    return name.value


class Account:
    """An ordinary account that lives as long as the trial."""

    def __init__(self, name, groups):
        self.name, self.password = name, "Aa1!" + secrets.token_urlsafe(24)
        info = UserInfo(name, self.password, 0, 1, None, "thrown away", 0x10201, None)
        self._check(net.NetUserAdd(None, 1, ctypes.byref(info), None), "make " + name)
        for sid in groups:
            member = Member(os.environ["COMPUTERNAME"] + "\\" + name
                            if "COMPUTERNAME" in os.environ else name)
            code = net.NetLocalGroupAddMembers(None, name_of(sid), 3,
                                               ctypes.byref(member), 1)
            self._check(0 if code == 1378 else code, "%s into %s" % (name, sid))

    @staticmethod
    def _check(code, what):
        if code:
            raise OSError(0, "%s: %s" % (what, ctypes.FormatError(code)), None, code)

    def remove(self):
        net.NetUserDel(None, self.name)

    @contextlib.contextmanager
    def signed_in(self, kind):
        """This process acts as the account, with that kind of sign-in."""
        token = w.HANDLE()
        wall.ok(advapi.LogonUserW(self.name, ".", self.password, SIGN_INS[kind], 0,
                                  ctypes.byref(token)),
                "%s signs in: %s" % (self.name, kind))
        try:
            wall.ok(advapi.ImpersonateLoggedOnUser(token), "act as " + self.name)
            try:
                yield
            finally:
                advapi.RevertToSelf()
        finally:
            kernel.CloseHandle(token)

    def run(self, words, folder, limit, kill_after=None, profile=True):
        """Run a program as this account. Exit code, or None if it was ended.
        Without `profile` Windows does not load the settings of the account,
        which takes longer than a small program."""
        info, child = wall.StartupInfo(), wall.ProcessInfo()
        info.cb = ctypes.sizeof(info)
        line = ctypes.create_unicode_buffer(subprocess.list2cmdline(words))
        wall.ok(advapi.CreateProcessWithLogonW(
            self.name, ".", self.password, int(profile), None, line, 0x08000400, None, folder,
            ctypes.byref(info), ctypes.byref(child)), "start as " + self.name)
        try:
            wait = limit if kill_after is None else kill_after
            if kernel.WaitForSingleObject(child.process, int(wait * 1000)):
                kernel.TerminateProcess(child.process, 78)
                kernel.WaitForSingleObject(child.process, 10000)
                return None
            code = w.DWORD()
            kernel.GetExitCodeProcess(child.process, ctypes.byref(code))
            return code.value
        finally:
            kernel.CloseHandle(child.process)
            kernel.CloseHandle(child.thread)


class JobAccount:
    """The machine's own account, with the same two verbs. Nobody knows its
    password, so it has no other kind of sign-in."""

    name = "the job's own account"

    @contextlib.contextmanager
    def signed_in(self, _kind):
        yield

    def run(self, words, folder, limit, kill_after=None, profile=True):
        child = subprocess.Popen(words, cwd=folder, stdin=subprocess.DEVNULL,
                                 stdout=subprocess.DEVNULL,
                                 stderr=subprocess.DEVNULL)
        try:
            return child.wait(limit if kill_after is None else kill_after)
        except subprocess.TimeoutExpired:
            child.kill()
            child.wait()
            return None


def share(name, folder):
    """An ordinary share that every account of this machine may use."""
    subprocess.run(["net", "share", "%s=%s" % (name, folder),
                    "/GRANT:%s,FULL" % name_of(EVERYONE)], check=True,
                   stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL)
    return "\\\\localhost\\" + name


def unshare(name):
    subprocess.run(["net", "share", name, "/DELETE", "/Y"],
                   stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                   stderr=subprocess.DEVNULL)
