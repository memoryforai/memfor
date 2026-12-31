"""Windows: `scripts/memfor.cmd` and `scripts/agentware.cmd`, typed in PowerShell and in
`cmd`, by a person and by the real Claude Code and the real Codex.

PowerShell hands a line to such a file as one raw text. So a note comes from a file, and
arrives byte by byte; the same note on the line itself is refused.
"""

from tests.integration.test_harness_present import LIMIT
from tests.integration.test_start_real import TypedLineTestCase

import ensurepip
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
import zipfile

from _ci_gate import leave_to_start_yml as load_tests  # noqa: F401

#: What is cut off, replaced or lost on the way through a .cmd file.
TEXT = 'first "line" ^ and \'one\'\nsecond %PATH% & more | > x\nthird: \u00e4\u00f6\u00fc \u00e9 \u2713'
#: The stand-in for a harness: it takes its time, says what it got, and ends with 7.
GOT = """import json, os, sys, time
time.sleep(1)
print(json.dumps(dict(os.environ)), flush=True)
sys.exit(7)
"""


def windows_program(text):
    """A real .exe that runs this Python text: the small starter that pip puts in front of
    its own programs. It lies in the wheel that comes with Python."""
    folder = os.path.join(os.path.dirname(ensurepip.__file__), "_bundled")
    wheel = next(n for n in os.listdir(folder) if n.startswith("pip-"))
    with zipfile.ZipFile(os.path.join(folder, wheel)) as f:
        starter = f.read("pip/_vendor/distlib/t64.exe")
    code = io.BytesIO()
    with zipfile.ZipFile(code, "w") as f:
        f.writestr("__main__.py", text)
    return starter + ('#!"%s"\r\n' % sys.executable).encode() + code.getvalue()


def quoted(word):
    """One word for PowerShell."""
    return "'%s'" % word.replace("'", "''")


class CmdFileTestCase(TypedLineTestCase):

    def args_file(self, topic):
        """The words of a note, as an agent or a person writes them into a file."""
        fd, path = tempfile.mkstemp(prefix="memfor-args-", suffix=".json")
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as f:
            json.dump(["--topic", topic, "--summary", "s", "--tags", "a",
                       "--content", TEXT], f, ensure_ascii=False)
        self.addCleanup(lambda: os.path.exists(path) and os.unlink(path))
        return path

    def on_the_line(self, topic):
        return "learn --topic %s --summary s --tags a --content %s" % (topic, quoted(TEXT))

    def saved(self, topic, path):
        with open(self.ops + "/learnings/%s.md" % topic, "rb") as f:
            self.assertIn(TEXT.encode("utf-8"), f.read())
        self.assertFalse(os.path.exists(path), "memfor deletes the file")

    def refused(self, topic, said):
        # A harness may break a line of an answer anywhere.
        self.assertIn("takes its words from a file here", " ".join(said.split()))
        self.assertFalse(os.path.exists(self.ops + "/learnings/%s.md" % topic))


class StarterTest(unittest.TestCase):
    """The other tests are for Windows only. What they plant there is checked everywhere."""

    def test_the_program_holds_the_text(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "python.exe")
            with open(path, "wb") as f:
                f.write(windows_program("print('planted')\n"))
            with open(path, "rb") as f:
                self.assertEqual(f.read(2), b"MZ")
            # The text lies behind the starter as an archive, and Python runs that too.
            self.assertEqual(subprocess.check_output([sys.executable, path]).strip(),
                             b"planted")


if os.name == "nt":
    # Only there a .cmd file is a program. On other systems nothing could be typed.
    class PersonTest(CmdFileTestCase):
        """Typed in a terminal. The harness is a stand-in."""
        harness = "codex"

        def setUp(self):
            super().setUp()
            self.settings["harnesses"] = {"codex": {"program": os.path.realpath(sys.executable)}}
            self.save_settings()
            # Else memfor puts an option in front there, and Python takes it for its own.
            self.write(os.path.join(self.home, ".codex", "config.toml"),
                       '[windows]\nsandbox = "elevated"\n')
            self.got = self.write(self.tmp + "/got.py", GOT)

        def line(self, shell, name, words):
            """Type a line in PowerShell or `cmd` -> (exit code, output, errors)."""
            path = os.path.join(self.engine, "scripts", name + ".cmd")
            if shell == "cmd":
                typed = 'cmd /d /s /c ""%s" %s"' % (path, words)
            else:
                typed = [shell, "-NoProfile", "-NonInteractive", "-Command",
                         "& %s %s; 'after ' + $LASTEXITCODE; exit $LASTEXITCODE" % (
                             quoted(path), words)]
            done = subprocess.run(typed, cwd=self.shop, stdin=subprocess.DEVNULL,
                                  stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=LIMIT)
            return (done.returncode, done.stdout.decode("utf-8", "replace"),
                    done.stderr.decode("utf-8", "replace"))

        def test_the_prompt_comes_back_after_the_harness(self):
            for shell in ("powershell", "cmd"):
                with self.subTest(shell=shell):
                    code, out, said = self.line(shell, "memfor", "--team ops -- " + self.got)
                    self.assertEqual(code, 7, out + said)
                    env, *after = out.splitlines()
                    self.assertEqual(after, ["after 7"] if shell == "powershell" else [])
                    # What the .cmd file has set for itself does not go on into the chat.
                    names = [name.upper() for name in json.loads(env)]
                    self.assertIn("MEMFOR_START", names)
                    self.assertNotIn("NODEFAULTCURRENTDIRECTORYINEXEPATH", names)
                    self.assertNotIn("AW_PY", names)

        def test_a_note(self):
            for shell in ("powershell", "cmd"):
                with self.subTest(shell=shell):
                    path = self.args_file(shell)
                    code, out, said = self.line(shell, "agentware",
                                                "--team ops learn --args-file " + path)
                    self.assertEqual(code, 0, out + said)
                    self.saved(shell, path)
            code, out, said = self.line("powershell", "agentware",
                                        "--team ops " + self.on_the_line("lost"))
            self.assertEqual(code, 125, out + said)
            self.refused("lost", said)
            code, out, said = self.line("cmd", "agentware", "--team ops prefer list")
            self.assertEqual(code, 0, out + said)

        def test_a_python_in_the_open_folder_is_not_run(self):
            mark = os.path.join(self.tmp, "ran")
            for name in ("python3.exe", "python.exe", "py.exe"):
                with open(os.path.join(self.shop, name), "wb") as f:
                    f.write(windows_program("open(%r, 'w').close()\n" % mark))
            subprocess.run([os.path.join(self.shop, "python.exe")], check=True)
            os.unlink(mark)     # so it would have left its mark
            for shell in ("powershell", "cmd"):
                code, out, said = self.line(shell, "agentware", "--team ops prefer list")
                self.assertEqual(code, 0, out + said)
                self.assertFalse(os.path.exists(mark), shell)

    class ClaudeCodeTest(CmdFileTestCase):
        harness = "claude"

        def stand_in(self, model):
            return dict(model.claude_env(), CLAUDE_CODE_USE_POWERSHELL_TOOL="1")

        def test_a_note_arrives_whole(self):
            path = self.args_file("whole")
            model, _ = self.typed([("PowerShell", {"command": c}) for c in (
                "agentware learn --args-file " + quoted(path),
                "agentware " + self.on_the_line("lost"))],
                "-p", "hi", "--dangerously-skip-permissions")
            self.assertTrue(os.path.exists(self.ops + "/learnings/whole.md"), model.answers())
            self.saved("whole", path)
            self.refused("lost", model.answers()[1])
            self.assertIn("agentware learn --args-file FILE", json.dumps(model.requests))

    class CodexTest(CmdFileTestCase):
        harness = "codex"

        def stand_in(self, model):
            self.write(self.home + "/.codex/config.toml", model.codex_toml())
            return {"CODEX_HOME": self.home + "/.codex"}

        def test_a_note_arrives_whole(self):
            path = self.args_file("whole")
            model, _ = self.typed([
                ("shell", "agentware learn --args-file " + quoted(path)),
                ("shell", "agentware " + self.on_the_line("lost"))],
                "exec", "--json", "hi", "--yolo")
            self.assertTrue(os.path.exists(self.ops + "/learnings/whole.md"), model.answers())
            self.saved("whole", path)
            self.refused("lost", model.answers()[1])
            self.assertIn("agentware learn --args-file FILE", json.dumps(model.requests))


if __name__ == "__main__":
    unittest.main()
