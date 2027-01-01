"""Owning unit file for `agentware_lib.core.wholefile` (R-MOD-06).

A file is written whole or not at all: the arms stop a writer at the worst
moment, for real (a process that is killed) and by a failure put in. The second
half looks at the WRITERS: every command that writes into a memory is run, each
move it makes is written down, and its side file must fit the one name pattern,
else a save could take half a note along.
"""

from tests._paths import HAS_MODE_BITS, REPO_ROOT

import ast
import os
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

SCRIPTS = os.path.join(REPO_ROOT, "scripts")
if SCRIPTS not in sys.path:
    sys.path.insert(0, SCRIPTS)

import agentware_lib.core.filelock as filelock  # noqa: E402
import agentware_lib.core.notenames as notenames  # noqa: E402
import agentware_lib.core.pkghome as pkghome  # noqa: E402
import agentware_lib.core.wholefile as wholefile  # noqa: E402
import agentware_lib.ops.planauthor.workstamp as workstamp  # noqa: E402
import agentware_lib.ops.team as team  # noqa: E402
from tests._fixtures import build_synthetic_kb, run_cli  # noqa: E402

#: The only modules that move a file into place. Another one is a new writer: it
#: calls write_whole, or its side files join the pattern and it stands here.
MOVERS = {
    "core/wholefile.py",
    "core/pkghome.py",          # settings and trust list, private from the start
    "retrieval/bm25.py",        # the search cache, never in git
    "features/skillsync.py",    # moves a whole folder into the skill cache
}


class Folder(unittest.TestCase):

    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="aw-wholefile-")
        self.addCleanup(tmp.cleanup)
        self.dir = os.path.realpath(tmp.name)
        self.path = os.path.join(self.dir, "note.md")

    def read(self, path=None):
        with open(path or self.path, "rb") as f:
            return f.read()

    def put(self, data, path=None):
        with open(path or self.path, "wb") as f:
            f.write(data)

    def mode(self):
        return stat.S_IMODE(os.stat(self.path).st_mode)


class WriteWholeTest(Folder):

    def test_text_and_bytes_are_written_as_they_are(self):
        wholefile.write_whole(self.path, "one\r\ntwö\n")
        self.assertEqual(self.read(), "one\r\ntwö\n".encode("utf-8"))
        wholefile.write_whole(self.path, b"\xff\x00\r\n")
        self.assertEqual(self.read(), b"\xff\x00\r\n")
        self.assertEqual(os.listdir(self.dir), ["note.md"])

    def test_a_missing_folder_is_made(self):
        path = os.path.join(self.dir, "a", "b", "note.md")
        wholefile.write_whole(path, "x")
        self.assertEqual(self.read(path), b"x")

    def test_a_name_of_250_bytes_is_written_and_changed(self):
        path = os.path.join(self.dir, "n" * 247 + ".md")
        for text in ("first", "second"):
            wholefile.write_whole(path, text)
            self.assertEqual(self.read(path), text.encode())

    def test_a_writer_killed_before_the_move_leaves_the_old_file_whole(self):
        self.put(b"old and whole")
        code = ("import os, sys; sys.path.insert(0, sys.argv[1])\n"
                "import agentware_lib.core.filelock as f\n"
                "import agentware_lib.core.wholefile as w\n"
                "f.retry_busy = lambda *a, **k: os.kill(os.getpid(), 9)\n"
                "w.write_whole(sys.argv[2], 'new ' * 9999)\n"
                "print('still here')\n")
        done = subprocess.run([sys.executable, "-c", code, SCRIPTS, self.path],
                              stdout=subprocess.PIPE)
        self.assertNotEqual(done.returncode, 0)
        self.assertEqual(done.stdout, b"")
        self.assertEqual(self.read(), b"old and whole")
        left = [n for n in os.listdir(self.dir) if n != "note.md"]
        self.assertEqual([wholefile.is_side_file(n) for n in left], [True])
        self.assertEqual(self.read(os.path.join(self.dir, left[0])), b"new " * 9999)

    def test_a_failure_at_any_step_leaves_the_old_file_and_no_side_file(self):
        self.put(b"old")
        for owner, name in ((wholefile, "_flush"), (wholefile.os, "chmod"),
                            (filelock, "retry_busy")):
            for error in (OSError(28, "No space left on device"), KeyboardInterrupt()):
                with self.subTest(step=name, error=type(error).__name__):
                    with mock.patch.object(owner, name, side_effect=error), \
                            self.assertRaises(type(error)):
                        wholefile.write_whole(self.path, "new")
                    self.assertEqual(self.read(), b"old")
                    self.assertEqual(os.listdir(self.dir), ["note.md"])

    def test_the_writer_says_how_long_a_busy_file_is_waited_for(self):
        self.put(b"old")
        for more, tries in (({}, 3), ({"waits": None}, 3), ({"waits": (0,)}, 2),
                            ({"waits": ()}, 1)):
            with mock.patch.object(filelock, "BUSY_WAITS", (0, 0)), \
                    mock.patch.object(wholefile.os, "replace",
                                      side_effect=PermissionError) as move, \
                    self.assertRaises(PermissionError):
                wholefile.write_whole(self.path, "new", **more)
            self.assertEqual(move.call_count, tries, more)
            self.assertEqual(os.listdir(self.dir), ["note.md"])

    def test_a_text_that_is_no_utf8_changes_nothing(self):
        self.put(b"old")
        with self.assertRaises(UnicodeEncodeError):
            wholefile.write_whole(self.path, "\udcff")
        self.assertEqual(self.read(), b"old")
        self.assertEqual(os.listdir(self.dir), ["note.md"])

    def test_it_is_on_the_drive_before_it_is_moved(self):
        steps = []
        flush, move = wholefile._flush, os.replace
        with mock.patch.object(wholefile, "_flush",
                               lambda fd: (steps.append("flush"), flush(fd))), \
                mock.patch.object(wholefile.os, "replace",
                                  lambda *a: (steps.append("move"), move(*a))):
            wholefile.write_whole(self.path, "x")
        self.assertEqual(steps, ["flush", "move"])

    def test_the_flush_is_a_real_one(self):
        """macOS: F_FULLFSYNC, and fsync where the drive does not know it."""
        with open(self.path, "wb") as f, \
                mock.patch.object(wholefile.os, "fsync") as fsync:
            with mock.patch.object(wholefile.sys, "platform", "linux"):
                wholefile._flush(f.fileno())
            self.assertEqual(fsync.call_count, 1)
            for answer, further in ((None, 0), (OSError(45, "not supported"), 1)):
                fsync.reset_mock()
                fake = mock.Mock(F_FULLFSYNC=51)
                fake.fcntl.side_effect = [answer]
                with mock.patch.object(wholefile.sys, "platform", "darwin"), \
                        mock.patch.object(wholefile, "fcntl", fake):
                    wholefile._flush(f.fileno())
                fake.fcntl.assert_called_once_with(f.fileno(), 51)
                self.assertEqual(fsync.call_count, further)

    def test_permission_bits(self):
        wholefile.write_whole(self.path, "x")
        if not HAS_MODE_BITS:  # Windows has only "read only", which it keeps off
            self.assertTrue(os.access(self.path, os.W_OK))
            return
        mask = os.umask(0)
        os.umask(mask)
        self.assertEqual(self.mode(), 0o666 & ~mask, "a new file: the file mask")
        os.chmod(self.path, 0o640)
        wholefile.write_whole(self.path, "y")
        self.assertEqual(self.mode(), 0o640, "a known file keeps its own")
        wholefile.write_whole(self.path, "z", 0o600)
        self.assertEqual(self.mode(), 0o600, "asked for")

    def test_nothing_is_written_through_a_link(self):
        if not HAS_MODE_BITS:  # an ordinary Windows user may not make links
            return
        target = os.path.join(self.dir, "elsewhere.md")
        self.put(b"not mine", target)
        os.symlink(target, self.path)
        wholefile.write_whole(self.path, "mine")
        self.assertEqual(self.read(target), b"not mine")
        self.assertFalse(os.path.islink(self.path))
        self.assertEqual(self.read(), b"mine")


class SideFileNameTest(unittest.TestCase):

    def test_ours_and_those_of_older_engines(self):
        for name in (".tmp-0a1b2c3d", "work/x/.tmp-0a1b2c3d", "work\\x\\.tmp-0a1b2c3d",
                     ".index.k3_x.tmp", ".bm25.k3_x.tmp", "plan.md.tmp.4711",
                     "registry.json.tmp.0", "a-note.md.tmp",
                     "a-note.md.tmp-0a1b2c3d"):
            self.assertTrue(wholefile.is_side_file(name), name)

    def test_a_note_is_none(self):
        for name in ("note.md", "tmp-0a1b2c3d", ".tmp-notes.md", ".tmp-0a1b2c3d.md",
                     "about.tmp.files.md", "x.tmp", ".tmp-0a1b2c3d/note.md",
                     "index.json", ".index.lock"):
            self.assertFalse(wholefile.is_side_file(name), name)


class ListTest(Folder):
    """What this process has written, for the save that comes after a command."""

    def setUp(self):
        super().setUp()
        self.addCleanup(wholefile.begin)
        wholefile.begin()

    def inside(self, *names):
        return os.path.join(self.dir, *names)

    def test_the_text_of_the_command_and_not_what_lies_there_later(self):
        wholefile.write_whole(self.path, "one\n")
        wholefile.write_whole(self.path, "two\n")
        self.put(b"somebody else\n")
        self.assertEqual(wholefile.written(), {self.path: b"two\n"})
        wholefile.written().clear()
        self.assertTrue(wholefile.written())
        wholefile.begin()
        self.assertEqual(wholefile.written(), {})

    def test_a_write_that_failed_is_not_on_it(self):
        with mock.patch.object(os, "replace", side_effect=OSError("full")), \
                self.assertRaises(OSError):
            wholefile.write_whole(self.path, "x")
        with self.assertRaises(OSError):
            wholefile.remove(self.path)
        self.assertEqual(wholefile.written(), {})

    def test_append_copy_remove(self):
        self.put(b"one\n")
        wholefile.append(self.path, "zw\u00f6lf\n")
        self.assertEqual(self.read(), "one\nzw\u00f6lf\n".encode())
        self.assertEqual(wholefile.written(), {self.path: self.read()})
        os.utime(self.path, (1000, 1000))
        wholefile.copy(self.path, self.inside("b.md"))
        self.assertEqual(os.stat(self.inside("b.md")).st_mtime, 1000)
        wholefile.remove(self.path)
        self.assertFalse(os.path.exists(self.path))
        self.assertEqual(wholefile.written(), {
            self.path: None, self.inside("b.md"): "one\nzw\u00f6lf\n".encode()})

    def test_whole_folders(self):
        os.makedirs(self.inside("a", "deep"))
        for name in ("x.md", os.path.join("deep", "y.md")):
            self.put(b"text", self.inside("a", name))
        wholefile.move_tree(self.inside("a"), self.inside("b"))
        self.assertFalse(os.path.exists(self.inside("a")))
        gone = {self.inside("a", "x.md"): None, self.inside("a", "deep", "y.md"): None}
        self.assertEqual(wholefile.written(), dict(gone, **{
            self.inside("b", "x.md"): b"text", self.inside("b", "deep", "y.md"): b"text"}))
        wholefile.remove_tree(self.inside("b"))
        self.assertEqual(set(wholefile.written().values()), {None})
        wholefile.remove_tree(self.inside("b"), ignore_errors=True)
        with self.assertRaises(OSError):
            wholefile.remove_tree(self.inside("b"))

    def test_a_file_that_the_command_only_registers(self):
        self.put(b"by hand\n")
        wholefile.stands_for(self.path)
        wholefile.stands_for(self.inside("not-there.md"))
        self.assertEqual(wholefile.written(), {self.path: b"by hand\n"})


class EveryWriterTest(Folder):
    """Each command runs, and each move that it makes is looked at."""

    def setUp(self):
        super().setUp()
        build_synthetic_kb(self.dir)
        self.moves = []
        move = os.replace

        def replace(source, target, **how):
            self.moves.append((os.path.basename(source), os.path.basename(target)))
            return move(source, target, **how)

        patch = mock.patch.object(os, "replace", replace)
        patch.start()
        self.addCleanup(patch.stop)

    def written(self, target):
        """The side files that became `target`; all others must fit as well."""
        for side, name in self.moves:
            self.assertTrue(wholefile.is_side_file(side), (side, name))
        return [side for side, name in self.moves if name == target]

    def files(self):
        return {path: self.read(path) for path in wholefile._files_below(self.dir)
                if not notenames.local(os.path.relpath(path, self.dir).replace(
                    os.sep, "/"))}

    def run_ok(self, *argv):
        """Whatever the command changed stands in its list too, or no save knows it."""
        before = self.files()
        code, out, err = run_cli(list(argv), self.dir)
        self.assertEqual(code, 0, (argv, out, err))
        after, written = self.files(), wholefile.written()
        for path in before.keys() | after.keys():
            if before.get(path) != after.get(path):
                self.assertIn(path, written, argv)
                self.assertEqual(written[path], after.get(path), path)

    def test_notes_and_the_index(self):
        long = "a" * 247  # with `.md` 250 bytes, and no room for an ending
        self.run_ok("learn", "--topic", long, "--summary", "about long names",
                    "--tags", "names", "--content", "a body of its own")
        self.assertTrue(self.written(long + ".md"))
        self.run_ok("decide", "--topic", "choice", "--summary", "tea instead",
                    "--options", "tea | coffee", "--choice", "tea",
                    "--rationale", "there is more of it", "--reversible", "yes")
        self.assertTrue(self.written("choice.md"))
        self.assertTrue(self.written("index.json"))
        self.run_ok("relate", "learn-" + long, "--relates-to", "decide-choice")
        self.assertEqual(len(self.written(long + ".md")), 2)
        self.run_ok("index", "rebuild")
        self.written("")

    def test_what_is_registered_or_goes_away(self):
        self.put(b"# The pot\n", os.path.join(self.dir, "references", "pot.md"))
        self.run_ok("index", "add", "--id", "ref-pot", "--title", "The pot", "--category",
                    "references", "--path", "references/pot.md", "--tags", "pot",
                    "--summary", "the pot")
        self.assertIn(os.path.join(self.dir, "references", "pot.md"), wholefile.written())
        self.run_ok("prefer", "capture", "--global", "--key", "pot",
                    "always keep the pot blue")
        path = os.path.join(self.dir, "learnings", "pref-global-pot.md")
        self.assertTrue(os.path.exists(path))
        self.run_ok("prefer", "forget", "learn-pref-global-pot")
        self.assertIsNone(wholefile.written()[path])
        with tempfile.TemporaryDirectory(prefix="aw-docs-") as docs:
            self.put(b"# Kettles\n\nThey boil water.\n", os.path.join(docs, "k.md"))
            self.run_ok("ingest", "--source", "docs", "--path", docs)

    def test_plans(self):
        self.run_ok("plan", "new", "demo", "--title", "Demo Feature")
        plan = os.path.join(self.dir, "work", "demo", "plan.md")
        self.put(self.read(plan).replace(
            b"- TODO: replace with the absolute or ~-rooted directory path(s) this "
            b"plan targets", b"- /tmp/demo"), plan)
        self.run_ok("plan", "add-task", "demo", "one more")
        self.run_ok("plan", "set-status", "demo", "1", "wip")
        self.assertGreaterEqual(len(self.written("plan.md")), 3)
        self.moves.clear()
        workstamp._stamp_work_artifact(plan, "ops", "ana")
        workstamp._ensure_work_frontmatter(plan, "ops")
        self.assertEqual(len(self.written("plan.md")), 2)

    def test_the_member_list_and_a_new_team_folder(self):
        with mock.patch.object(team, "_registry_lock_dir",
                               lambda root: os.path.join(self.dir, "locks")):
            self.assertEqual(team._registry_add_member(self.dir, "ana", "ops")[0], True)
        team._scaffold_team_dir(self.dir, "ops")
        for name in ("registry.json", "MAIN.md", ".gitignore"):
            self.assertTrue(self.written(name), name)

    def test_settings(self):
        pkghome._pkg_secure_atomic_write(os.path.join(self.dir, "state.json"), "{}")
        self.assertTrue(self.written("state.json"))

    def test_a_gitignore_keeps_its_text_and_line_ends(self):
        path = os.path.join(self.dir, ".gitignore")
        self.put(b"mine/\r\n", path)
        team.kblayout._ensure_kb_gitignore(self.dir)
        self.assertTrue(self.read(path).startswith(b"mine/\r\n\n# Local-only"))
        self.assertTrue(self.written(".gitignore"))

    def test_nobody_else_moves_a_file_into_place(self):
        lib = os.path.join(SCRIPTS, "agentware_lib")
        found = set()
        for base, _dirs, files in os.walk(lib):
            for name in files:
                path = os.path.join(base, name)
                if name.endswith(".py") and any(
                        isinstance(node, ast.Attribute)
                        and node.attr in ("replace", "rename")
                        and getattr(node.value, "id", None) == "os"
                        for node in ast.walk(ast.parse(self.read(path)))):
                    found.add(os.path.relpath(path, lib).replace(os.sep, "/"))
        # These move no new text into place. Two move something away before they delete
        # it: dreamgate its own lock file, the shelf an entry that a person has cleared.
        # savemove takes a person's own file along to the new folder of its team. saveindex
        # puts git's own index into place, a file of git's that no writer of notes knows.
        self.assertEqual(found - {"features/dreamgate.py", "ops/shelf.py",
                                  "ops/savemove.py", "ops/saveindex.py"}, MOVERS)


if __name__ == "__main__":
    unittest.main()
