"""`scripts/aw-record` and `core.mayuse` give one answer for one set of files.

Two readers ask the start record: the engine, and the shell programs that every hook
goes through. If they disagree, a hook logs into another memory than the one that the
chat works in, and nothing turns red. So each case here is asked twice, in bash and in
Python, and both the answer and the sentence have to be the same. What bash looks at
itself is asked once more alone, because the question to Python would hide a hole in it.

To start programs is slow on Windows. So one bash answers all cases of a test, one after
the other. It starts a real Python for the first case of each situation and variable;
for its repetitions it is told what `may_use` has said to this program about the case.
"""

from tests._paths import HAS_MODE_BITS, REPO_ROOT, link_folder
from tests.unit.core import _whichteam_cases as cases
from tests.unit.core._session_support import Session, in_own_process_list
from tests.unit.core._whichteam_support import WorldTestCase, startrecord

import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest import mock

import agentware_lib.core.livingprocs as livingprocs
from agentware_lib.core.gitio import git_bash

BASH = git_bash() if os.name == "nt" else (
    "/bin/bash" if sys.platform == "darwin" else shutil.which("bash"))  # a Mac's own, 3.2
UTF8 = "en_US.UTF-8" if sys.platform == "darwin" else "C.UTF-8"
TWIN = os.path.join(REPO_ROOT, "scripts", "aw-record").replace("\\", "/")

#: What a hook will do, once for each case: `real` or what Python would say, then the
#: variables that change. The last word of an answer is what bash finds out alone.
ASK = """
set -euo pipefail
. "$1"
. "${1%/*}/hooks/python.sh"
eval "real_$(declare -f aw_find_python)"
python=''
aw_find_python() {
  if [ "$said_before" != real ]; then AW_PYTHON=stand_in; return; fi
  AW_PYTHON=$python
  real_aw_find_python && python=$AW_PYTHON
}
stand_in() { printf '%s' "$said_before"; }
while IFS= read -r -d '' said_before; do
  while IFS= read -r -d '' change && [ -n "$change" ]; do
    case $change in
      +*) export "${change#+}" ;;
      -*) unset "${change#-}" ;;
    esac
  done
  code=0
  aw_record || code=$?
  printf '%s\\0' "$code" "$AW_RECORD_WHY" "$AW_RECORD_MEMORY" "$AW_RECORD_TEAM_ID" "$AW_RECORD_SAYS"
  if [ -n "${MEMFOR_START:-}" ]; then
    _aw_record_trim "$MEMFOR_START"; _aw_record_path "$REPLY"
    LC_ALL=C _aw_record_look "$REPLY" || :
  fi
  printf '%s\\0' "$AW_RECORD_WHY"
done
"""


class Shell:
    """One bash that answers case after case."""

    def __init__(self, test):
        self.test, self.sent = test, {}
        self.errors = tempfile.TemporaryFile()
        self.process = subprocess.Popen(
            [BASH, "-c", ASK, "hook", TWIN], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=self.errors, cwd=test.tmp)
        test.addCleanup(self.end)

    def ask(self, said_before, env):
        """The six words of its answer. `env`: the variables that this case adds."""
        changes = []
        for name in sorted(set(self.sent) | set(env)):
            value = env.get(name, os.environ.get(name))
            if value is None:
                changes.append("-" + name)
            elif self.sent.get(name) != value:
                changes.append("+%s=%s" % (name, value))
        self.sent = dict(env)
        self.process.stdin.write(os.fsencode("\0".join([said_before] + changes + ["", ""])))
        self.process.stdin.flush()
        said, watch = b"", threading.Timer(60, self.process.kill)
        watch.start()
        try:
            while said.count(b"\0") < 6:
                more = self.process.stdout.read1(65536)
                if not more:
                    break
                said += more
        finally:
            watch.cancel()
        self.errors.seek(0)
        self.test.assertEqual((self.errors.read(), said.count(b"\0")), (b"", 6), said)
        return [os.fsdecode(word) for word in said.split(b"\0")[:-1]]

    def end(self):
        """It ends by itself when nothing more can come. To kill it is the last way: on
        Windows that hits only the program in front of the real bash.
        """
        try:
            self.process.stdin.close()
            self.process.wait(20)
        except (OSError, subprocess.TimeoutExpired):
            self.process.kill()
            self.process.wait()
        self.process.stdout.close()
        self.errors.close()
#: The same without any help: the twin finds its Python itself.
ALONE = """
set -euo pipefail; . "$1"; code=0; aw_record || code=$?
printf '%s\\0' "$code" "$AW_RECORD_WHY" "$AW_RECORD_MEMORY" "$AW_RECORD_TEAM_ID" "$AW_RECORD_SAYS"
"""
#: The situations that bash has to find without Python.
OWN = ("lost start", "newer record", "id gone", "other engine")
CODEX = "0a1b2c3d-1111-7222-8333-444455556666"


class TwinTestCase(WorldTestCase):
    """This test program is the harness of a session of work/ops."""

    def setUp(self):
        super().setUp()
        self.build("memories", "work")
        self.shell, self.asked = None, set()
        self.begin()

    def begin(self, **how):
        self.inside = self.session(cases.ALIVE, **how)
        self.path = self.inside["MEMFOR_START"]
        self.data = self.read(self.path)
        self.ops = self.inside["AGENTWARE_KNOWLEDGE_DIR"]

    def put(self, data):
        with open(self.path, "wb") as f:
            f.write(data)

    def bash(self, env, code, **how):
        """The words that a bash of its own prints."""
        with mock.patch.dict(os.environ, env):
            done = subprocess.run([BASH, "-c", code, "hook", TWIN], stdout=subprocess.PIPE,
                                  stderr=subprocess.PIPE, timeout=120, cwd=self.tmp, **how)
        self.assertEqual((done.returncode, done.stderr), (0, b""), done)
        return [os.fsdecode(part) for part in done.stdout.split(b"\0")]

    def twin(self, env, said_before="real"):
        if self.shell is None:
            self.shell = Shell(self)
        return self.shell.ask(said_before, env)

    def python(self, env):
        """(code, situation, memory, id, sentence) of may_use for reading."""
        here = os.getcwd()
        os.chdir(self.tmp)
        try:
            with mock.patch.dict(os.environ, env):
                record = startrecord.may_use(None, False)
        except startrecord.Refused as refused:
            return "125", refused.situation, "", None, str(refused)
        finally:
            os.chdir(here)
        if record is None:
            return "1", "", "", None, ""
        return "0", "", record["MEMORY"].replace(os.sep, "/"), record["TEAM_ID"], ""

    def same(self, want, more=None, inside=None, alone=None):
        """Both say `want`: "session", "plain" or a situation. `alone`: what bash finds
        without Python, if that is something else.
        """
        env = dict(self.inside if inside is None else inside, **(more or {}))
        theirs = self.python(env)
        said_before = {"0": "session", "1": "plain"}.get(
            theirs[0], "refused %s\n%s" % (theirs[1], theirs[4]))
        changed_by_bash = [v for v in (more or {}).values() if v.startswith("/no")]
        first = (want, tuple(more or ()), *changed_by_bash)
        code, why, memory, number, says, found = self.twin(
            env, said_before if first in self.asked else "real")
        self.asked.add(first)
        self.assertEqual({"0": "session", "1": "plain"}.get(theirs[0], theirs[1]), want)
        self.assertEqual((code, why, memory), theirs[:3])
        if os.name == "nt" and any(v.startswith("/") for v in (more or {}).values()):
            # Git Bash hands /x to a program as C:/Program Files/Git/x: one folder.
            self.assertEqual(says.split("\n")[1:], theirs[4].split("\n")[1:])
        else:
            self.assertEqual(says, theirs[4])
        if want == "session":
            self.assertEqual(number, theirs[3])
        ours = want in OWN or any(
            name.startswith("AGENTWARE_") for name in more or ()) and want != "session"
        if want not in ("plain", "ended", "elsewhere"):
            self.assertEqual(found, (want if ours else "") if alone is None else alone,
                             "what bash finds alone")
        return says


class FileTest(TwinTestCase):
    """Check 1: the record is whole, mine and in my folder."""

    def test_a_good_one(self):
        self.same("session")
        self.same("session", {"LC_ALL": UTF8})
        self.same("plain", inside={})
        self.same("plain", inside={"MEMFOR_START": "  "})
        self.same("session", {"MEMFOR_START": " %s " % self.path})

    def test_cut_off_at_any_place(self):
        for length in list(range(0, len(self.data), 41)) + [len(self.data) - 1]:
            with self.subTest(length=length):
                self.put(self.data[:length])
                self.same("lost start")

    def test_each_line_is_needed_and_each_value_too(self):
        """This also ties the two lists of names in bash to those of the module."""
        names = startrecord.GIVEN + startrecord.FOUND
        for name in names + ("ID", "FORMAT", "END"):
            line = re.compile(rb"(?m)^%s=.*\n" % name.encode())
            with self.subTest(missing=name):
                self.put(line.sub(b"", self.data))
                self.same("lost start")
            with self.subTest(empty=name):
                self.put(line.sub(name.encode() + b"=\n", self.data))
                self.same("session" if name in startrecord.MAY_BE_EMPTY else "lost start")

    def test_a_number_of_the_computer_that_is_another_one(self):
        self.put(re.sub(rb"(?m)^MACHINE=.*$", b"MACHINE=0123456789abcdef", self.data))
        self.same("ended")

    def test_changed_lines(self):
        end = b"END=1\n"
        for old, new, want in (
                (end, end + b"TEAM_ID=other\n", "lost start"),
                (end, b"COLOUR=red\n" + end, "session"),
                (end, b"COLOUR=\n" + end, "session"),
                (end, b"COLOUR\n" + end, "lost start"), (end, b"=red\n" + end, "lost start"),
                (end, b"\n" + end, "lost start"), (end, b"END=2\n", "lost start"),
                (end, end + b"\0", "lost start"), (end, end + b"\0\n", "lost start"),
                (end, end + b"\n", "lost start"), (end, b"END=1", "lost start"),
                (b"TEAM_ID=", b"TEAM_ID=id-work-ops\nTEAM_ID=", "lost start"),
                (b"KIND=chat", b"KIND=talk", "lost start"),
                (b"KIND=chat", b"KIND=run", "session"), (b"KIND=chat", b"KIND=job", "session"),
                (b"ROLE=work", b"ROLE=plan", "session"),
                (b"ROLE=work", b"ROLE=wor?", "lost start"),
                (b"HARNESS=claude", b"HARNESS=claudex", "lost start"),
                (b"WHY=typed", b"WHY=guess", "lost start"),
                (b"\nPID=", b"\nPID=x", "lost start"), (b"\nBEGAN=", b"\nBEGAN=-", "lost start"),
                (b"FORMAT=1\n", b"FORMAT=0\n", "lost start"),
                (b"FORMAT=1\n", b"FORMAT=01\n", "lost start"),
                (b"FORMAT=1\n", b"\nFORMAT=1\n", "lost start"),
                (b"\nID=", b"\nID=0", "lost start"), (b"\n", b"\r\n", "lost start")):
            with self.subTest(old=old, new=new):
                self.assertIn(old, self.data)
                self.put(self.data.replace(old, new, -1 if new == b"\r\n" else 1))
                self.same(want)
        for why in startrecord.ONE_OF["WHY"]:
            self.put(self.data.replace(b"WHY=typed", b"WHY=" + why.encode()))
            self.same("session")

    def test_a_higher_format(self):
        for text, want in ((b"FORMAT=2\nWHATEVER\n", "newer record"),
                           (b"FORMAT=2\n\0\x1b\n", "newer record"),
                           (b"FORMAT=010\n", "newer record"),
                           (b"FORMAT=999999999\n", "newer record"),
                           (b"FORMAT=2", "lost start"), (b"FORMAT=9999999999\n", "lost start"),
                           (b"FORMAT=2x\n", "lost start"), (b"FORMAT=\n", "lost start")):
            with self.subTest(text=text):
                self.put(text)
                said = self.same(want)
                self.assertEqual("made by a newer memfor" in said, want == "newer record")

    def test_control_characters(self):
        for sign in (b"\0", b"\x01", b"\t", b"\v", b"\r", b"\x1b", b"\x1f", b"\x7f"):
            for place in (b"\nTEAM=", b"\nPROJECT=", b"\nCOLOUR="):
                with self.subTest(sign=sign, place=place):
                    data = self.data.replace(b"END=1\n", b"COLOUR=red\nEND=1\n")
                    self.put(data.replace(place, place + b"x" + sign, 1))
                    self.same("lost start")

    def test_signs_that_are_no_control_characters(self):
        # No name on Windows holds bytes that are no text, so no start has written them:
        # there Python refuses the record, which is what counts.
        no_text = ("lost start", "") if os.name == "nt" else ("session", None)
        for text, want, alone in (
                ("\u00fc \u65e5".encode(), "session", None), (b"\xff\xfe", *no_text),
                ("\u0085\u00a0".encode(), "session", None),
                (b"it's \"$(touch boom)\" `touch boom` $HOME * \\ %PATH% =", "session", None)):
            for language in ({}, {"LC_ALL": UTF8}, {"LC_ALL": "C"}):
                with self.subTest(text=text, language=language):
                    self.put(re.sub(rb"(?m)^PROJECT=.*$", lambda _: b"PROJECT=/" + text,
                                    self.data))
                    self.same(want, language, alone=alone)
        self.assertFalse(os.path.exists(os.path.join(self.tmp, "boom")))

    def test_the_mode_of_the_file_and_of_its_folder(self):
        for mode in (0o644, 0o640, 0o602, 0o400, 0o700, 0o4600, 0o1600):
            with self.subTest(mode=oct(mode)):
                os.chmod(self.path, mode)
                self.same("lost start" if HAS_MODE_BITS else "session")
        os.chmod(self.path, 0o600)
        folder = startrecord.starts()
        for mode, want in ((0o755, "session"), (0o770, "lost start"), (0o702, "lost start"),
                           (0o1777, "lost start"), (0o700, "session")):
            with self.subTest(folder=oct(mode)):
                os.chmod(folder, mode)
                self.same(want if HAS_MODE_BITS else "session")

    def test_a_file_of_somebody_else(self):
        """Nobody can give a file away without being root, so the question who I am gets
        another answer: in Python here, in bash by a function in the place of `ls`."""
        if not HAS_MODE_BITS:  # Windows has no numbers for persons
            self.same("session")
            return
        with mock.patch.object(startrecord.os, "getuid", lambda: 4242):
            self.assertEqual(self.python(self.inside)[1], "lost start")
        for whose, want in (("*.env", "lost start"), ("*/.", "lost start"), ("no", "")):
            look = ('. "$1"; command() { shift; case "$*" in %s) "$@" | sed "s/ $UID / 4242 /" '
                    ';; *) "$@" ;; esac; }\n_aw_record_look "$MEMFOR_START" || :\n'
                    'printf "%%s\\0" "$AW_RECORD_WHY"' % whose)
            self.assertEqual(self.bash(self.inside, look)[0], want, whose)

    def test_another_place(self):
        name = os.path.basename(self.path)
        starts = os.path.dirname(self.path)
        planted = os.path.join(self.folder("shop", "starts"), name)
        os.chmod(os.path.dirname(planted), 0o700)
        shutil.copy2(self.path, planted)
        other = os.path.join(starts, "261226-3a0c07f00019.env")
        shutil.copy2(self.path, other)  # whole and mine, but it calls itself otherwise
        strange = os.path.join(starts, "261226-3A0C07F00019.env")
        shutil.copy2(self.path, strange)
        # They call themselves so, but no start does.
        odd = ["notes", "x61226-3a0c07f00019", "261226-3a0c07f0001", "261226-3a0c07f0001g"]
        for number, strange_name in enumerate(odd):
            odd[number] = os.path.join(starts, strange_name + ".env")
            with open(odd[number], "wb") as f:
                f.write(re.sub(rb"(?m)^ID=.*$", b"ID=" + strange_name.encode(), self.data))
            os.chmod(odd[number], 0o600)
        for path, want in (
                *((path, "lost start") for path in odd), (planted, "lost start"), (other, "lost start"), (strange, "lost start"),
                (self.path + "x", "lost start"), (self.path[:-4], "lost start"),
                (self.path[:-4] + ".claude.json", "lost start"), (starts, "lost start"),
                (name, "lost start"), ("/" + name, "lost start"), ("/", "lost start"),
                (os.path.join(starts, "x", "..", "..", "shop", name), "lost start"),
                (os.path.join(starts, "..", "starts", name), "session"),
                (os.path.relpath(self.path, self.tmp), "session"),
                (self.path + "\n", "session"), (self.path + "\nx", "lost start")):
            with self.subTest(path=path):
                self.same(want, {"MEMFOR_START": path})

    def test_something_else_in_its_place(self):
        kept = os.path.join(self.folder("shop"), "kept.env")
        os.replace(self.path, kept)
        self.same("lost start")
        os.mkdir(self.path)
        self.same("lost start")
        os.rmdir(self.path)
        if HAS_MODE_BITS:
            os.symlink(kept, self.path)
            self.same("lost start")
            os.unlink(self.path)
            os.mkfifo(self.path, 0o600)  # it would wait for a writer for ever
            self.same("lost start")
            os.unlink(self.path)
        os.replace(kept, self.path)
        # A person may keep the whole folder on another drive.
        starts, away = startrecord.starts(), os.path.join(self.tmp, "away")
        os.rename(starts, away)
        link_folder(away, starts)
        self.same("session")


    def test_the_way_that_bash_goes_on_windows(self):
        """Paths with `\\`, neither owner nor mode; asked on every system."""
        look = 'OSTYPE=msys; . "$1"; _aw_record_path "$MEMFOR_START"\n' \
               '_aw_record_look "$REPLY" || :; printf "%s\\0" "$AW_RECORD_WHY"'
        os.chmod(self.path, 0o644)
        env = {k: v.replace("/", "\\") for k, v in self.inside.items()}
        for name in (b"MEMORY", b"REPO", b"ENGINE"):
            self.data = re.sub(rb"(?m)^%s=.*$" % name, lambda m: m.group().replace(
                b"/", b"\\"), self.data)
        self.put(self.data)
        self.assertEqual(self.bash(env, look)[0], "")
        os.unlink(self.path)
        os.mkdir(self.path)
        self.assertEqual(self.bash(env, look)[0], "lost start")


class MemoryTest(TwinTestCase):
    """Checks 3, 5 and 7."""

    def test_the_id_in_the_folder(self):
        mine = b"id-work-ops"
        for text, want in (
                (mine, "session"), (mine + b"\n", "session"), (mine + b"\r\n", "session"),
                (b"\n\n  " + mine + b" \nmore\n", "session"),
                (mine + b"\nmore\0\n", "session"), (mine + b"\0", "id gone"),
                (mine + b"\0\n", "id gone"), (b"\0\n" + mine + b"\n", "id gone"),
                (b"", "id gone"), (b"\n", "id gone"), (b"id-work-ui\n", "id gone"),
                (mine + b"x\n", "id gone"), (mine + b" x\n", "id gone"),
                (b"more\n" + mine + b"\n", "id gone"), (b"\xef\xbb\xbf" + mine, "id gone"),
                (b"*\n", "id gone"), (None, "id gone")):
            with self.subTest(text=text):
                path = os.path.join(self.ops, ".team-id")
                if text is None:
                    os.unlink(path)
                else:
                    with open(path, "wb") as f:
                        f.write(text)
                self.same(want)
        os.mkdir(path)
        self.same("id gone")
        os.rename(self.ops, self.ops + "2")
        self.same("id gone")

    def test_a_folder_that_a_shell_could_misread(self):
        """A space, both quotes, a command, a star; the rest is not possible on Windows."""
        name = "a b 'c' $(touch boom) `touch boom` & [x] \u00fc" + (
            "" if os.name == "nt" else ' "d" * \\ ?')
        os.rename(os.path.join(self.tmp, "work"), os.path.join(self.tmp, name))
        self.put(self.data.replace(os.fsencode(os.path.join(self.tmp, "work")),
                                   os.fsencode(os.path.join(self.tmp, name))))
        env = {k: v.replace(os.path.join(self.tmp, "work"), os.path.join(self.tmp, name))
               for k, v in self.inside.items()}
        self.same("session", inside=env)
        os.unlink(os.path.join(self.tmp, name, "teams", "ops", ".team-id"))
        self.same("id gone", inside=env)
        self.assertFalse(os.path.exists(os.path.join(self.tmp, "boom")))

    def test_each_variable(self):
        ui = os.path.join(self.tmp, "work", "teams", "ui")
        work = os.path.join(self.tmp, "work")
        for name, value, want in (
                ("AGENTWARE_KNOWLEDGE_DIR", ui, "variable inside"),
                ("AGENTWARE_KNOWLEDGE_DIR", "/nowhere", "variable inside"),
                ("AGENTWARE_KNOWLEDGE_DIR", self.tmp + "/nowhere", "variable inside"),
                ("AGENTWARE_KNOWLEDGE_DIR", self.ops + "/", "session"),
                ("AGENTWARE_KNOWLEDGE_DIR", " %s " % self.ops, "session"),
                ("AGENTWARE_KNOWLEDGE_DIR", ui + "/../ops", "session"),
                ("AGENTWARE_KNOWLEDGE_DIR", "~/../work/teams/ops", "session"),
                ("AGENTWARE_KNOWLEDGE_DIR", "work/teams/ops", "session"),
                ("AGENTWARE_KNOWLEDGE_DIR", "~", "variable inside"),
                ("AGENTWARE_KNOWLEDGE_DIR", "", "session"),
                ("AGENTWARE_KNOWLEDGE_DIR", "  ", "session"),
                ("AGENTWARE_KNOWLEDGE_DIR", "$(touch boom)", "variable inside"),
                ("AGENTWARE_ORG_ROOT", self.tmp, "variable inside"),
                ("AGENTWARE_ORG_ROOT", work + "/.", "session"),
                ("AGENTWARE_TEAM", "ui", "variable inside"), ("AGENTWARE_TEAM", "", "session"),
                ("AGENTWARE_TEAM", "op?", "variable inside"),
                ("AGENTWARE_TEAM", "work/ops", "variable inside"),
                ("AGENTWARE_USER_HANDLE", "bo", "variable inside"),
                ("AGENTWARE_USER_HANDLE", " a.miller ", "session"),
                ("AGENTWARE_CONFIG_HOME", self.tmp, "variable inside"),
                ("MEMFOR_TEAM", "ops", "session"), ("MEMFOR_TEAM", "work/ops", "session"),
                ("MEMFOR_TEAM", "ui", "variable inside"),
                ("MEMFOR_REPO", "memories", "variable inside"),
                ("MEMFOR_HARNESS", "codex", "variable inside")):
            with self.subTest(name=name, value=value):
                self.same(want, {name: value})
        self.assertFalse(os.path.exists(os.path.join(self.tmp, "boom")))

    def test_a_folder_as_git_bash_writes_it(self):
        """/c/x is C:/x for Git Bash, and it says so to the programs that it starts."""
        drive, rest = os.path.splitdrive(self.ops)
        written = ("/" + drive[0].lower() if drive else "") + rest.replace(os.sep, "/")
        code, why, memory = self.twin(dict(self.inside, AGENTWARE_KNOWLEDGE_DIR=written))[:3]
        self.assertEqual((code, why, memory), ("0", "", self.ops.replace(os.sep, "/")))

    def test_what_the_person_has_switched_off(self):
        off = self.folder("off")
        self.put(self.data.replace(b"SWITCHES=\n", b"SWITCHES=" + os.fsencode(off) + b"\n"))
        for value, want in ((off, "session"), (off + "/../off", "session"), ("", "session"),
                            (self.tmp, "variable inside")):
            self.same(want, {"AGENTWARE_CONFIG_HOME": value})

    def test_another_engine(self):
        def engine(folder):
            self.put(re.sub(rb"(?m)^ENGINE=.*$", lambda _: b"ENGINE=" + os.fsencode(folder),
                            self.data))
        for folder, want in ((self.folder("engine2"), "other engine"),
                             ("/nowhere", "other engine"),
                             (os.path.join(REPO_ROOT, "scripts", ".."), "session")):
            engine(folder)
            self.same(want)


class SessionTest(TwinTestCase):
    """Checks 2 and 4, which only Python can answer, and their place in the order."""

    def test_a_session_that_has_ended(self):
        ended = self.session(cases.ENDED)
        self.assertIn("--team ops", self.same("ended", inside=ended))
        os.unlink(os.path.join(self.ops, ".team-id"))
        self.same("ended", {"AGENTWARE_TEAM": "x"}, inside=ended)
        self.build("client", default={"harness": "claude"})
        alone = self.session(cases.ENDED, "client", "ui")
        self.same("plain", inside=alone)
        self.same("plain", {"AGENTWARE_TEAM": "x"}, inside=alone)
        os.unlink(alone["MEMFOR_START"])
        self.same("lost start", inside=alone)

    def test_a_session_of_somebody_else(self):
        harness = Session(self)
        self.put(self.data.replace(b"\nPID=%d\n" % os.getpid(), b"\nPID=%d\n" % harness.pid)
                 .replace(re.search(rb"\nBEGAN=\d+\n", self.data).group(), b"\nBEGAN=%d\n" % (
                     livingprocs.processes()[harness.pid].began)))
        for name in os.listdir(startrecord.starts()):
            if ".live-" in name:
                os.unlink(os.path.join(startrecord.starts(), name))
        self.same("elsewhere")
        startrecord.add_living(startrecord.read(self.path), os.getpid(),
                               livingprocs.processes()[os.getpid()].began)
        self.same("session")  # the session goes on in this process too

    def test_a_sandbox_that_hides_the_processes(self):
        """Only Linux gives a sandbox a process list of its own."""
        if livingprocs.SYSTEM != "linux":
            self.same("session")
            return
        with mock.patch.dict(os.environ, self.inside):
            said = in_own_process_list(
                "import subprocess\nprint(subprocess.run([%r, '-c', '. \"$1\"; aw_record; "
                "echo $? \"$AW_RECORD_TEAM_ID\"', 'hook', %r], stdout=-1).stdout.decode())"
                % (BASH, TWIN))
        self.assertEqual(said, "0 id-work-ops")

    def test_a_chat(self):
        self.same("session", {"CLAUDE_CODE_SESSION_ID": CODEX})  # it may read
        self.same("other chat", {"CLAUDE_CODE_SESSION_ID": "../x"})
        with mock.patch.dict(os.environ, self.session(cases.ALIVE, team="ui")):
            startrecord.note_chat(CODEX, startrecord.current())
        for name in ("CLAUDE_CODE_SESSION_ID", "CODEX_THREAD_ID"):
            self.same("other chat", {name: CODEX})

    def test_bash_notes_a_new_chat_of_codex_too(self):
        self.build("client", default={"harness": "codex"})
        self.begin(repository="client", team="ui", harness="codex")
        self.twin(dict(self.inside, CODEX_THREAD_ID=CODEX))
        self.assertEqual(startrecord.chat(CODEX)["TEAM_ID"], "id-client-ui")

    def test_settings_that_cannot_be_read(self):
        self.write(startrecord.home() + "/settings.json", "{ rubbish")
        self.same("session")
        self.same("ended", inside=self.session(cases.ENDED))


class ManyRecordsTest(TwinTestCase):

    def test_ten_sessions_each_find_their_own(self):
        for number in range(10):
            repository, team = (("work", "ops"), ("work", "ui"),
                                ("memories", "personal"))[number % 3]
            self.same("session", inside=self.session(cases.ALIVE, repository, team))


class Manners(TwinTestCase):
    """What a file that every hook sources must not do."""

    def test_it_says_nothing_and_leaves_the_shell_as_it_was(self):
        code = ('set -eu; . "$1"; before=${LC_ALL-unset}\n'
                'aw_record || :\n'
                'printf "%s\\0" "${LC_ALL-unset}" "$before" "$-" "$(cat)"')
        for language in (UTF8, None):
            env = dict(self.inside, **({"LC_ALL": language} if language else {}))
            with mock.patch.dict(os.environ):
                os.environ.pop("LC_ALL", None)
                got = self.bash(env, code, input=b"the payload of a hook")
            self.assertEqual(got[:2], [language or "unset"] * 2)
            self.assertTrue({"e", "u"} <= set(got[2]), got[2])
            self.assertEqual(got[3], "the payload of a hook")

    def test_it_is_only_sourced(self):
        self.assertEqual(self.bash({}, '. "$1"'), [""])

    def test_it_can_be_sourced_by_a_relative_name(self):
        code = ('cd "${1%/*}"; . ./aw-record; cd /; aw_record; printf "%s\\0" "$?"; '
                'cd "${1%/*}/.."; . scripts/aw-record; cd /; aw_record; printf "%s\\0" "$?"')
        self.assertEqual(self.bash(self.inside, code)[:2], ["0", "0"])

    def test_no_program_of_the_project_takes_part(self):
        for name in ("json.py", "os.py", "re.py", "agentware_lib.py", "sitecustomize.py"):
            self.write(os.path.join(self.tmp, name), "raise SystemExit(9)")
        self.same("session", {"PYTHONPATH": self.tmp})
        if HAS_MODE_BITS:
            planted = self.write(os.path.join(self.folder("bin2"), "ls"), "#!/bin/sh\nexit 9\n")
            os.chmod(planted, 0o755)
            self.same("session", {"PATH": os.path.dirname(planted) + ":" + os.environ["PATH"]})

    def test_without_python_it_is_refused(self):
        empty = self.folder("empty")
        broken = self.write(os.path.join(self.folder("broken"), "python3"), "#!/bin/sh\nexit 1\n")
        os.chmod(broken, 0o755)
        for place in (empty, os.path.dirname(broken)):
            code, why, memory, _, says = self.bash(dict(self.inside, PATH=place), ALONE)[:5]
            self.assertEqual((code, why, memory), ("125", "cannot ask", ""))
            self.assertIn("Python 3 does not start here.", says)
            self.assertTrue(says.endswith("Nothing was read."))
        os.unlink(self.path)
        self.assertEqual(self.bash(dict(self.inside, PATH=empty), ALONE)[:2], ["125", "lost start"])

    def test_if_the_two_disagree_the_answer_is_no(self):
        """Python says yes to something that bash has refused, and the other way round."""
        yes = ('. "$1"; aw_find_python() { AW_PYTHON=stand_in; }\n'
               'stand_in() { printf "$ANSWER"; }\naw_record || code=$?\n'
               'printf "%s\\0" "${code:-0}" "$AW_RECORD_WHY" "$AW_RECORD_MEMORY"')
        for answer, spoil, want in (
                ("session", False, "0"), ("plain", False, "1"),
                ("refused ended\\nx", False, "125"), ("", False, "125"),
                ("nonsense", False, "125"), ("session", True, "125"), ("plain", True, "125")):
            self.put(self.data.replace(b"END=1\n", b"") if spoil else self.data)
            code, why, memory = self.bash(dict(self.inside, ANSWER=answer), yes)[:3]
            self.assertEqual(code, want, (answer, spoil))
            self.assertEqual(bool(why), want == "125")
            self.assertEqual(bool(memory), want == "0")

    def test_the_format_is_that_of_the_module(self):
        with open(TWIN, encoding="utf-8") as f:
            text = f.read()
        self.assertIn("\nAW_RECORD_FORMAT=%d\n" % startrecord.FORMAT, text)
        full, empty = (re.search(r'\n%s="(.*)"' % name, text).group(1).split() for name in (
            "AW_RECORD_FULL", "AW_RECORD_MAY_BE_EMPTY"))
        self.assertEqual(set(empty), set(startrecord.MAY_BE_EMPTY))
        self.assertEqual(set(full) | set(empty), set(startrecord.GIVEN + startrecord.FOUND))


if __name__ == "__main__":
    unittest.main()
