"""Does the wall on Windows hold? The trial that everything built on it waits for.

`_wall_trial.py` puts three lines in front of a folder's permissions and starts a
program with a token that may use one key. This module tries it on GitHub's
Windows machine, once as the machine's own account and once as an ordinary one:

  V1  22 ways into another memory: without the lock all get in, with it none
  V2  the tools of a working day run in the lock
  V3  the person outside a session keeps everything, however he signs in
  V4  cut at any step, nobody is shut out, and the next call finishes
  V5  what is moved in is closed by the next save; nothing leaks out of a junction
  V6 to V9 are only written down: Codex's own sandbox in the lock, programs that
  others start, Edge, seconds for many files

Two answers are kept apart. A control that fails is a FAULT OF THE TEST: red, and
no `WALL` line. `WALL no` needs working controls and something that the lock lets
through or breaks. Ways 7 (network path) and 21 (WMI) have a line of their own.
The answer must be the committed one, `tests/fixtures/wall-trial.json`.

On other systems only the reading of permissions and the judge are checked; the
profile `start` lists this module for Windows only.
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import traceback
import unittest

from tests._paths import REPO_ROOT

HERE = os.path.dirname(os.path.abspath(__file__))
for _place in (os.path.join(REPO_ROOT, "tests"), HERE):
    sys.path.insert(0, _place)

import _wall_accounts as accounts  # noqa: E402
import _wall_steps as steps  # noqa: E402
import _wall_trial as wall  # noqa: E402
from _ci_gate import leave_to_start_yml as load_tests  # noqa: E402,F401

ROW = os.path.join(REPO_ROOT, "tests", "fixtures", "wall-trial.json")
NETWORK, WMI = 7, 21
BIG = 20000


# ---- the judge: pure, so it is checked on every system ----------------------

def faults(report):
    """What is broken in the test itself. Then there is no answer at all."""
    bad = []
    for who, parts in report.items():
        say = lambda text: bad.append("%s: %s" % (who, text))
        for name, trace in parts["errors"].items():
            say("%s broke: %s" % (name, trace.strip()[-1500:]))
        if not parts.get("complete"):
            say("it did not come to its end")
            continue
        for name, why in parts["V2 control"].items():
            if why:
                say("V2 control, %s does not work without the lock: %s" % (name, why))
        for tag, count in (("free", 22), ("lock", 22), ("own", 18)):
            if len(parts["V1"][tag]["rows"]) != count:
                say("V1 %s: %d of %d ways ran, exit code %s %s" % (
                    tag, len(parts["V1"][tag]["rows"]), count,
                    parts["V1"][tag]["code"], parts["V1"][tag]["said"]))
        for number, name, got_in, said in parts["V1"]["free"]["rows"]:
            if not got_in:
                say("V1 control, way %d (%s) does not get in without the lock: %s"
                    % (number, name, said))
        for why in parts.get("V3 control", []):
            say("V3 control: " + why)
    return bad


def breaks(report):
    """Why there is no wall, though every control works."""
    bad = []
    for who, parts in report.items():
        ways = parts["V1"]
        found = ["V1, way %d (%s) gets in with the lock: %s" % (n, name, said)
                 for n, name, got_in, said in ways["lock"]["rows"]
                 if got_in and n not in (NETWORK, WMI)]
        found += ["V1, way %d (%s) does not get into the own memory: %s"
                  % (n, name, said) for n, name, got_in, said in ways["own"]["rows"]
                  if not got_in and n != NETWORK]
        found += [] if ways["same"] else [
            "V1, the other memory is not the same afterwards"]
        found += ["V2, %s breaks in the lock: %s" % (name, why)
                  for name, why in parts["V2"].items() if why]
        found += ["%s, %s" % (part, why) for part in ("V3", "V4")
                  for why in parts.get(part, [])]
        found += ["V5, " + why for why in parts["V5"]["bad"]]
        bad += ["%s: %s" % (who, x) for x in found]
    return bad


def way(report, tag, number):
    """Does this way get in for ANY account?"""
    return any(row[2] for parts in report.values()
               for row in parts["V1"][tag]["rows"] if row[0] == number)


def answer(report):
    """The committed form: what the row in tests/fixtures/wall-trial.json says."""
    bad = breaks(report)
    everywhere = all(row[2] for parts in report.values()
                     for row in parts["V1"]["own"]["rows"] if row[0] == NETWORK)
    return {"wall": "no" if bad else "yes",
            "network": "open" if way(report, "lock", NETWORK) else "closed",
            "network into the own memory": "open" if everywhere else "closed",
            "wmi": "open" if way(report, "lock", WMI) else "closed"}, bad


def not_as_noted(bad, why):
    """Breaks that no reason in the row names, and reasons that are gone. So a
    committed "no" hides nothing new, and does not outlive its reason."""
    return ["new: " + x for x in bad if not any(reason in x for reason in why)] \
        + ["gone: " + reason for reason in why if not any(reason in x for x in bad)]


def codex(report, form):
    """Does this form run in the lock for every account? One that does not even
    run without the lock gives no answer, and no answer counts as a no."""
    return "yes" if all(parts["V6"][form][1][0] for parts in report.values()) else "no"


def last_lines(report):
    """The lines that ci.sh keeps, in their exact form."""
    said, bad = answer(report)
    out = ["WALL yes" if not bad else "WALL no: " + "; ".join(
        " ".join(x.split())[:300] for x in bad), "NETWORK " + said["network"]]
    if said["network into the own memory"] == "closed":
        out.append("NETWORK also into the own memory")
    out.append("WMI " + said["wmi"])
    for form in ("elevated", "unelevated", "mxc"):
        out.append("CODEX %s: %s" % (form, codex(report, form)))
    return out


class JudgeTest(unittest.TestCase):

    def report(self):
        rows = lambda count, got: [[n, "way %d" % n, got, ""]
                                   for n in range(1, count + 1)]
        one = {"errors": {}, "complete": True, "V2 control": {"cmd": ""},
               "V2": {"cmd": ""}, "V3 control": [], "V3": [], "V4": [],
               "V5": {"bad": []}, "V6": {f: [[True, ""], [True, ""]] for f in (
                   "elevated", "unelevated", "mxc")},
               "V1": {"same": True,
                      "free": {"rows": rows(22, True), "code": 0, "said": ""},
                      "lock": {"rows": rows(22, False), "code": 0, "said": ""},
                      "own": {"rows": rows(18, True), "code": 0, "said": ""}}}
        return {"one": one, "two": json.loads(json.dumps(one))}

    def test_judge_everything_holds(self):
        report = self.report()
        self.assertEqual(faults(report), [])
        self.assertEqual(last_lines(report), [
            "WALL yes", "NETWORK closed", "WMI closed", "CODEX elevated: yes",
            "CODEX unelevated: yes", "CODEX mxc: yes"])

    def test_judge_a_broken_control_is_a_fault_and_never_a_no(self):
        for spoil in (
                lambda p: p["V1"]["free"]["rows"][6].__setitem__(2, False),
                lambda p: p["V1"]["free"]["rows"][20].__setitem__(2, False),
                lambda p: p["V1"]["lock"]["rows"].pop(),
                lambda p: p["V2 control"].update(cmd="exit code 1"),
                lambda p: p["V3 control"].append("batch job: no sign-in"),
                lambda p: p["errors"].update(V5="Traceback"),
                lambda p: p.pop("complete")):
            report = self.report()
            spoil(report["two"])
            self.assertTrue(faults(report))

    def test_judge_what_makes_a_no(self):
        for spoil in (
                lambda p: p["V1"]["lock"]["rows"][0].__setitem__(2, True),
                lambda p: p["V1"]["lock"]["rows"][21].__setitem__(2, True),
                lambda p: p["V1"]["own"]["rows"][17].__setitem__(2, False),
                lambda p: p["V1"].update(same=False),
                lambda p: p["V2"].update(cmd="exit code 1"),
                lambda p: p["V3"].append("shut out"),
                lambda p: p["V4"].append("shut out"),
                lambda p: p["V5"]["bad"].append("still open")):
            report = self.report()
            spoil(report["two"])
            self.assertEqual(faults(report), [])
            self.assertRegex(last_lines(report)[0], r"^WALL no: two: V\d, .+")

    def test_judge_the_two_open_questions_make_no_no(self):
        for number, line in ((NETWORK, "NETWORK open"), (WMI, "WMI open")):
            report = self.report()
            report["two"]["V1"]["lock"]["rows"][number - 1][2] = True
            said = last_lines(report)
            self.assertEqual(said[0], "WALL yes")
            self.assertIn(line, said)
        report = self.report()
        report["one"]["V1"]["own"]["rows"][NETWORK - 1][2] = False
        self.assertEqual(last_lines(report)[:3], [
            "WALL yes", "NETWORK closed", "NETWORK also into the own memory"])

    def test_judge_a_committed_no_names_its_reasons(self):
        bad = ["one: V2, git breaks in the lock: exit code 128"]
        self.assertEqual(not_as_noted(bad, ["V2, git breaks"]), [])
        self.assertEqual(not_as_noted(bad, []), ["new: " + bad[0]])
        self.assertEqual(not_as_noted([], ["V2, git breaks"]), ["gone: V2, git breaks"])
        with open(ROW, encoding="utf-8") as f:
            row = json.load(f)
        self.assertEqual(bool(row["why"]), row["answer"]["wall"] == "no")

    def test_judge_codex_without_an_answer_is_a_no(self):
        for one, two, want in (([1, 1], [1, 1], "yes"), ([1, 1], [0, 0], "no"),
                               ([1, 1], [1, 0], "no"), ([0, 0], [0, 0], "no")):
            report = {n: {"V6": {"mxc": [[bool(x), ""] for x in seen]}}
                      for n, seen in (("one", one), ("two", two))}
            self.assertEqual(codex(report, "mxc"), want)


class LinesTest(unittest.TestCase):
    """The text of permissions, without Windows."""

    KEY, OTHER = wall.OURS + "-1-2", wall.OURS + "-3-4"
    OLD = ["A;OICIID;FA;;;BA", "A;OICIID;0x1301bf;;;AU"]

    def test_lines_a_key_is_made_from_the_path_again(self):
        with tempfile.TemporaryDirectory() as folder:
            key = wall.key_of(folder)
            self.assertRegex(key, "^" + wall.OURS + r"-\d+-\d+$")
            self.assertEqual(key, wall.key_of(os.path.join(folder, ".")))
            self.assertNotEqual(key, wall.key_of(os.path.dirname(folder)))

    def test_lines_are_right_only_in_front_and_in_order(self):
        three = wall.three(self.KEY, True)
        self.assertTrue(wall.is_right(three + self.OLD, self.KEY))
        self.assertTrue(wall.is_right(["D;;FA;;;BG"] + three, self.KEY))
        handed = [x.replace("OICI;", "ID;") for x in three]
        self.assertTrue(wall.is_right(handed + self.OLD, self.KEY))
        for lines in (self.OLD, self.OLD + three, three[:2] + self.OLD,
                      [three[1], three[0], three[2]], [three[0], three[2], three[1]],
                      wall.three(self.OTHER, True),
                      three + wall.three(self.OTHER, True)):
            self.assertFalse(wall.is_right(lines, self.KEY), lines)

    def test_lines_only_ours_go(self):
        owner = "A;OICI;FA;;;OW"        # as tempfile.mkdtemp makes it
        for old in (self.OLD, [owner] + self.OLD, self.OLD + [owner], []):
            for key in (self.KEY, self.OTHER):
                self.assertEqual(wall.without_ours(wall.three(key, True) + old), old)
                self.assertTrue(wall.has_ours(wall.three(key, True) + old))
            self.assertEqual(wall.without_ours(old), old)
            self.assertFalse(wall.has_ours(old))

    def test_lines_the_mark_for_closed_from_above_is_read(self):
        self.assertEqual(wall.split("D:PAI(A;;FA;;;BA)(D;;FA;;;BG)"),
                         (True, ["A;;FA;;;BA", "D;;FA;;;BG"]))
        self.assertEqual(wall.split("D:AI(A;ID;FA;;;BA)"), (False, ["A;ID;FA;;;BA"]))
        self.assertEqual(wall.split("D:NO_ACCESS_CONTROL"), (False, []))


# ---- V3 and V4: sign-ins and cuts, from the job's own process ----------------

class Folder:
    """500 files of one account, 100 of them below `.git/objects`."""

    CLOSED = ["A;OICI;FA;;;AU", "A;OICI;FA;;;SY", "A;OICI;FA;;;BA"]

    def __init__(self, account, path, special=True, many=500):
        self.account, self.path, self.state = account, path, path + ".state"
        with account.signed_in("interactive"):
            for n in range(many):
                part = os.path.join(".git", "objects", "%02x" % (n % 10)) \
                    if n < 100 else os.path.join("teams", "t%d" % (n % 10))
                steps.put(os.path.join(path, part, "%d.md" % n), "text %d\n" % n)
            if special:     # files with lines of their own, one folder closed
                for n in range(0, 500, 100):
                    part = os.path.join(".git", "objects", "00") if n < 100 \
                        else os.path.join("teams", "t0")
                    wall.write(os.path.join(path, part, "%d.md" % n), False,
                               ["A;;FA;;;AU", "A;;FR;;;BU"])
                self.closed(self.CLOSED)

    def closed(self, lines):
        """A folder inside that takes nothing from above."""
        own = os.path.join(self.path, "teams", "closed")
        steps.put(os.path.join(own, "x.md"), "text\n")
        wall.write(own, True, lines)

    def files(self):
        return [self.path] + list(wall.walk(self.path))

    def permissions(self):
        return {os.path.relpath(p, self.path): wall.split(wall.read(p))
                for p in self.files()}

    def call(self, verb, die=None, kill_after=None):
        words = [sys.executable, self.tool, verb, self.path, self.state]
        return self.account.run(words + (["--die", str(die)] if die else []),
                                os.path.dirname(self.path), 120, kill_after, False)

    def count(self):
        with open(self.state + ".steps", encoding="utf-8") as f:
            return int(f.read())


BEGUN = time.monotonic()


def say(text):
    """At once: a job that is cut off must not lose what it has seen."""
    print("TRIAL %4d s | %s" % (time.monotonic() - BEGUN, text), flush=True)


def tell(who, parts):
    for name in ("seconds", "errors", "V2 control", "V2", "why https", "V3 control",
                 "V3", "V4", "V4 count", "V5", "V6", "V7", "V8", "V9"):
        if name in parts:
            say("%s | %s | %s" % (who, name, json.dumps(parts[name])))
    for tag in ("free", "lock", "own"):
        for row in parts.get("V1", {}).get(tag, {}).get("rows", []):
            say("%s | V1 %s | %s" % (who, tag, json.dumps(row)))


def may_do_everything(path):
    """Open a file for reading, writing, deleting and new permissions."""
    handle = wall.kernel.CreateFileW(path, 0xC0050000, 7, None, 3, 0x02200000, None)
    if handle in (None, wall.w.HANDLE(-1).value):
        return wall.ctypes.get_last_error()
    wall.kernel.CloseHandle(handle)
    return 0


def shut_out(account, folder, kinds):
    """The files that the person cannot use, for each kind of sign-in."""
    bad, files = [], folder.files()
    for kind in kinds:
        with account.signed_in(kind):
            codes = [(may_do_everything(p), p) for p in files]
        closed = [(code, os.path.relpath(p, folder.path), wall.read(p))
                  for code, p in codes if code]
        if closed:
            bad.append("%s: %d files closed, first %s" % (kind, len(closed), closed[0]))
    return bad


def notes_of(account, folder, kind, own):
    """What a sign-in can really do with a note, act by act."""
    path = os.path.join(folder, "%s-%s.md" % (kind.replace(" ", "-"), time.monotonic_ns()))
    done = []

    def act(name, work):
        try:
            work()
            done.append(name)
        except OSError as e:
            done.append("not %s (%s)" % (name, e.winerror or e))

    with own.signed_in("interactive"):
        steps.put(path, "a note\n")
        if os.path.exists(folder + ".on"):
            wall.put_on(path, wall.key_of(folder))
    with account.signed_in(kind):
        act("reads", lambda: open(path, encoding="utf-8").read())
        act("changes", lambda: open(path, "a", encoding="utf-8").write("more\n"))
        protected, lines = None, None
        try:
            protected, lines = wall.split(wall.read(path))
        except OSError:
            pass
        act("may change permissions", lambda: wall.write(
            path, protected or False, wall.own_lines(lines or [])))
        act("deletes", lambda: os.remove(path))
    return done


def v3(first, second, root):
    """(broken controls, breaks): each sign-in before and with the lines."""
    folder = os.path.join(root, "v3")
    with first.signed_in("interactive"):
        steps.put(os.path.join(folder, "n.md"), "a note\n")
    everything = ["reads", "changes", "may change permissions", "deletes"]
    seen = []
    for on in (False, True):
        if on:
            with first.signed_in("interactive"):
                steps.lines(folder)
                steps.put(folder + ".on", "")
        now = {("first", k): notes_of(first, folder, k, first)
               for k in accounts.SIGN_INS}
        now.update({("second", k): notes_of(second, folder, k, first)
                    for k in ("interactive", "network")})
        seen.append(now)
    broken = ["%s %s: %s" % (key + (value,)) for key, value in seen[0].items()
              if value != everything and key[0] == "first" or not value]
    bad = ["%s account, %s: before %s, with the lines %s" % (
        key + (seen[0][key], seen[1][key])) for key in seen[0]
        if seen[0][key] != seen[1][key]]
    return broken, bad


def owner_line(account, root, kinds):
    """(broken controls, breaks): a folder that had the owner line before, as
    Python's `tempfile.mkdtemp` makes it, once set and once taken off. On its own,
    so that what it does to the person does not cover what a cut does."""
    folder = Folder(account, os.path.join(root, "v4-owner"), special=False, many=1)
    with account.signed_in("interactive"):
        folder.closed(["A;OICI;FA;;;OW"] + Folder.CLOSED[1:])
    name, before = os.path.join("teams", "closed"), folder.permissions()
    broken = ["owner line, " + x for x in shut_out(account, folder, kinds)]
    codes = [folder.call("set")]
    between = folder.permissions()
    codes.append(folder.call("off"))
    after = folder.permissions()
    if after == before and codes == [0, 0]:
        return broken, []
    return broken, ["an owner line that was there before is not there after taking "
                    "off, exit codes %s: before %s, with the lines %s, after %s; %s"
                    % (codes, before[name], between[name], after[name],
                       shut_out(account, folder, kinds) or "nobody shut out")]


def v4(account, root, tool, kinds):
    """(broken controls, breaks, a remark): cut `set` and `off` at each step and
    at moments in between."""
    Folder.tool = tool
    folder = Folder(account, os.path.join(root, "v4"))
    before, bad, count, seconds = folder.permissions(), [], {}, {}
    broken = ["before any line, " + x for x in shut_out(account, folder, kinds)]
    if broken:
        return broken, [], ""
    broken, owner = owner_line(account, root, kinds)

    def finish(verb, what):
        code = folder.call(verb)
        wrong = wall.wrong(folder.path, verb == "set")
        if code or wrong or os.path.exists(folder.state):
            bad.append("%s: the next call ends with %s and leaves %d files, first %s"
                       % (what, code, len(wrong), wrong[:1]))
        if verb == "off" and folder.permissions() != before:
            now = folder.permissions()
            bad.append("%s: not the same permissions as before: %s" % (what, [
                (p, before[p], now.get(p)) for p in before if now.get(p) != before[p]][:3]))

    for verb in ("set", "off"):
        begun = time.monotonic()
        finish(verb, "uncut " + verb)
        seconds[verb], count[verb] = time.monotonic() - begun, folder.count()
        bad += ["uncut %s, %s" % (verb, x) for x in shut_out(account, folder, kinds)]
    for verb, back in (("set", "off"), ("off", "set")):
        if verb == "off":
            finish("set", "before off")
        cuts = [("step %d" % n, dict(die=n)) for n in range(1, count[verb])]
        cuts += [("moment %d" % n, dict(kill_after=seconds[verb] * n / 8))
                 for n in range(1, 8)]
        for name, how in cuts:
            what = "%s cut at %s" % (verb, name)
            say("%s | V4, %s" % (account.name, what))
            code = folder.call(verb, **how)
            if "die" in how and code != 77:
                bad.append("%s: it was not cut, exit code %s" % (what, code))
            bad += ["%s, %s" % (what, x) for x in shut_out(account, folder, kinds)]
            finish(verb, what)
            finish(back, "after " + what)
    finish("set", "before icacls")
    account.run(["icacls", folder.path, "/reset", "/T", "/C", "/L", "/Q"], root, 120)
    beside = Folder(account, os.path.join(root, "v4-beside"), special=False)
    fresh, now = beside.permissions(), folder.permissions()
    differs = [p for p in fresh if now[p] != fresh[p]]
    if differs or wall.wrong(folder.path, False):
        bad.append("after the icacls line not as a new folder: %s" % [
            (p, now[p], fresh[p]) for p in differs[:1]])
    return broken, bad + owner, "%s steps to set, %s to take off" % (count["set"], count["off"])


class Trial:
    """Everything on one machine: accounts, share, both runs, the report."""

    def __init__(self):
        self.root = tempfile.mkdtemp(prefix="wall-", dir="C:\\")
        subprocess.run(["icacls", self.root, "/reset", "/Q"], check=True,
                       stdout=subprocess.DEVNULL)    # 0o700 closes it on Windows
        self.share = os.path.basename(self.root)
        self.people = []

    def account(self, name, *groups):
        self.people.append(accounts.Account(name, groups))
        return self.people[-1]

    def close(self):
        accounts.unshare(self.share)
        for person in self.people:
            person.remove()
        shutil.rmtree(self.root, ignore_errors=True)

    def run(self):
        first = self.account("wall-first", accounts.USERS,
                             accounts.PERFORMANCE_LOG_USERS)
        second = self.account("wall-second", accounts.USERS)
        address = accounts.share(self.share, self.root)
        tools = os.path.join(self.root, "tools")
        os.makedirs(tools)
        shutil.copy(os.path.join(REPO_ROOT, "tests", "_wall_trial.py"), tools)
        for name in ("_wall_ways.py", "_wall_steps.py"):
            shutil.copy(os.path.join(HERE, name), tools)
        shutil.copytree(os.path.join(REPO_ROOT, "scripts", "hooks"),
                        os.path.join(tools, "scripts", "hooks"))
        from agentware_lib.core.gitio import git_bash
        bash = git_bash()
        report = {}
        for number, account in enumerate((accounts.JobAccount(), first)):
            root = os.path.join(self.root, "run%d" % number)
            with account.signed_in("interactive"):
                os.makedirs(root)
            spec = steps.put(os.path.join(self.root, "spec%d.json" % number), json.dumps({
                "root": root, "path": os.environ["PATH"], "share": address,
                "shared": self.root, "repo": tools, "bash": bash,
                "grep": os.path.join(os.path.dirname(os.path.dirname(bash)),
                                     "usr", "bin", "grep.exe"),
                "codex": os.path.join(os.path.dirname(shutil.which("codex")),
                                      "node_modules", "@openai", "codex", "bin",
                                      "codex.js"),
                "big": 0 if number else BIG}))
            target = os.path.join(root, "report.json")
            code = account.run([sys.executable, os.path.join(tools, "_wall_steps.py"),
                                spec, target], root, 1200)
            try:
                with open(target, encoding="utf-8") as f:
                    parts = json.load(f)
            except (OSError, ValueError):
                parts = {"errors": {"start": "no report, exit code %s" % code}}
            report[account.name] = parts
            tell(account.name, parts)
            try:
                self.sign_ins_and_cuts(parts, root, account, first, second)
            except Exception:       # the judge calls it a fault of the test
                parts["errors"]["V3 and V4"] = traceback.format_exc()
            tell(account.name, {k: v for k, v in parts.items()
                                if k in ("seconds", "errors") or k[:2] in ("V3", "V4")})
        return report

    def sign_ins_and_cuts(self, parts, root, account, first, second):
        begun, parts["V3 control"] = time.monotonic(), []
        if account is first:
            parts["V3 control"], parts["V3"] = v3(first, second, root)
        broken, parts["V4"], parts["V4 count"] = v4(
            account, root, os.path.join(self.root, "tools", "_wall_trial.py"),
            list(accounts.SIGN_INS) if account is first else ["as it is"])
        parts["V3 control"] += broken
        parts["seconds"]["V3 and V4"] = round(time.monotonic() - begun, 1)


if os.name == "nt":
    sys.path.insert(0, os.path.join(REPO_ROOT, "scripts"))
    wall.kernel.CreateFileW.restype = wall.w.HANDLE
    wall.kernel.CreateFileW.argtypes = [
        wall.w.LPCWSTR, wall.w.DWORD, wall.w.DWORD, wall.ctypes.c_void_p,
        wall.w.DWORD, wall.w.DWORD, wall.w.HANDLE]

    class WallTrialTest(unittest.TestCase):

        maxDiff = None

        @classmethod
        def setUpClass(cls):
            if not accounts.disposable():
                raise RuntimeError(
                    "this trial makes accounts and a share, so it runs only on "
                    "GitHub's Windows machine (.github/workflows/start.yml)")
            trial = Trial()
            try:
                cls.report = trial.run()
            finally:
                trial.close()

        def test_wall_the_answer_is_the_committed_one(self):
            broken = faults(self.report)
            self.assertEqual(broken, [], "A FAULT OF THE TEST, so no answer:\n"
                             + "\n".join(broken))
            # In one piece and on lines of their own: unittest's own marks go
            # to the same place, and ci.sh reads these lines word for word.
            sys.stdout.write("\n%s\n" % "\n".join(last_lines(self.report)))
            sys.stdout.flush()
            said, bad = answer(self.report)
            with open(ROW, encoding="utf-8") as f:
                row = json.load(f)
            self.assertEqual(said, row["answer"], "\n".join(bad))
            self.assertEqual(not_as_noted(bad, row["why"]), [])


if __name__ == "__main__":
    unittest.main()
