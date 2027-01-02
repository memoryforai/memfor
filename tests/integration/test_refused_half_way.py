"""Something ends a command that has written its note already: the chat is closed, its start
record is gone, or a lock is not to be had. "Nothing was saved" would be wrong then, and
whoever believes it writes the note twice.

Each case happens right before one step of a command that saves a note; what was said is
compared with what is on the disk and on the server.
"""

import io
import os
import sys
import unittest
from unittest import mock

from tests.integration._chat_support import ChatTestCase

import agentware_lib.cli as cli  # noqa: E402
import agentware_lib.core.config.sessionplace as sessionplace  # noqa: E402
import agentware_lib.core.filelock as filelock  # noqa: E402
import agentware_lib.core.frontmatter as frontmatter  # noqa: E402
import agentware_lib.core.placecheck as placecheck  # noqa: E402
import agentware_lib.core.startrecord as startrecord  # noqa: E402
import agentware_lib.core.wholefile as wholefile  # noqa: E402
import agentware_lib.features.aftercommand as aftercommand  # noqa: E402
import agentware_lib.features.curationcmd as curationcmd  # noqa: E402
import agentware_lib.knowledge.index as index  # noqa: E402
import agentware_lib.knowledge.index.indexlock as indexlock  # noqa: E402
import agentware_lib.ops.gitenv as gitenv  # noqa: E402
import agentware_lib.ops.savelists as savelists  # noqa: E402
import agentware_lib.ops.saver as saver  # noqa: E402
import agentware_lib.ops.savesend as savesend  # noqa: E402
import agentware_lib.ops.savewritten as savewritten  # noqa: E402

LOCK = (indexlock, "_acquire_flock")
#: What stands behind every one of them.
BEHIND = [(aftercommand, "after"), (aftercommand, "_all"), (saver, "save"),
          (savelists, "renew"), (savesend, "send"), (savewritten.saveanswer, "lines")]
#: {a command: (its words, its note, its own steps in their order)}. The lock comes first.
COMMANDS = {
    "learn": (
        ("learn", "--topic", "tea", "--summary", "s", "--tags", "a", "--content", "c"),
        "teams/ops/learnings/tea.md",
        [LOCK, (curationcmd, "_render_learning"), (curationcmd, "_finish_curation_write"),
         (curationcmd, "_emit_curation_entry")]),
    "decide": (
        ("decide", "--topic", "tea", "--summary", "s", "--options", "a, b", "--choice", "a",
         "--rationale", "r", "--reversible", "yes"),
        "teams/ops/decisions/tea.md",
        [LOCK, (frontmatter, "build_entry_frontmatter"),
         (curationcmd, "_finish_curation_write"), (curationcmd, "_emit_curation_entry")]),
    # The person has written this note already, and the command puts a head in front of it.
    "index add": (
        ("index", "add", "--id", "ref-tea", "--title", "Tea", "--category", "references",
         "--path", "references/tea.md", "--tags", "a", "--summary", "s"),
        "teams/ops/references/tea.md",
        [LOCK, (index, "_do_add"), (frontmatter, "ensure_entry_frontmatter"),
         (index, "save_index"), (wholefile, "stands_for")]),
}
LEARN, NOTE, LEARN_STEPS = COMMANDS["learn"]
HALF = "The rest of this command was not done."


class RefusedHalfWayTest(ChatTestCase):

    def setUp(self):
        super().setUp()
        self.addCleanup(placecheck._FOUND.clear)
        patch = mock.patch.object(sessionplace, "KEEP_SECONDS", 0)
        patch.start()
        self.addCleanup(patch.stop)

    # --- what happens
    def ended(self):
        """The program of the chat, for which this one stands, is not there any more."""
        patch = mock.patch.object(startrecord, "alive", lambda _record: startrecord.ENDED)
        patch.start()
        self.addCleanup(patch.stop)

    def record(self):
        os.unlink(self.given_record.path)

    def lock(self):
        """Whoever asks for the lock of the team from now on gets none."""
        self.no_lock = True

    def type_until(self, words, step, act):
        """-> (exit code, all it says) of a command in a chat; `act` comes before `step`."""
        module, name = step
        real, done, self.no_lock = getattr(module, name), [], False
        flock = indexlock._acquire_flock

        def first(*words, **more):
            if not done:
                done.append(act())
            return (acquire if real is flock else real)(*words, **more)

        def acquire(path, seconds):
            if self.no_lock:
                raise filelock.NoLock("not writable", os.path.dirname(path), reason="gone")
            return flock(path, seconds)
        self.given_record = startrecord.write(self.given, pid=os.getpid())
        out = io.StringIO()
        with mock.patch.object(sys, "stdout", out), mock.patch.object(sys, "stderr", out), \
                mock.patch.dict(os.environ, startrecord.handover(self.given_record)), \
                mock.patch.object(indexlock, "_acquire_flock", acquire), \
                mock.patch.object(module, name, first):
            code = cli.main(list(words))
        self.assertTrue(done, "%s was never called: %s" % (name, out.getvalue()))
        return code, out.getvalue()

    def text(self, note):
        """The text of a note on the disk, None without one."""
        return self.read(note) if os.path.exists(self.path(note)) else None

    def is_so(self, note, before, code, said):
        """What was said of the note, compared with where its text is."""
        text = self.text(note)
        here = text != before
        there = here and self.there(note) == text
        self.assertEqual("Nothing was saved." in said, not here, said)
        self.assertNotIn("itself has failed", said)
        self.assertLessEqual(said.count("start again:") + said.count("Or open a new"), 1, said)
        self.assertEqual(code == 125, not here, said)
        self.assertEqual("saved and sent: " + note in said, there, said)
        if here and not there:
            self.assertRegex(said, "Not (in git|sent) yet: ")
            self.assertEqual(code, 1, said)
        return here

    def at_each_step(self, command):
        words, note, own = COMMANDS[command]
        for act in (self.ended, self.record, self.lock):
            seen = []
            for step in own + BEHIND:
                with self.subTest(act=act.__name__, before=step[1]):
                    if command == "index add":
                        self.put(note, "The tea stands on the left.\n")
                    before = self.text(note)
                    seen.append(self.is_so(note, before, *self.type_until(words, step, act)))
                self.tearDown()
                self.doCleanups()
                self.setUp()
            self.assertEqual(set(seen), {False, True})

    def test_learn_at_each_step(self):
        self.at_each_step("learn")

    def test_decide_at_each_step(self):
        self.at_each_step("decide")

    def test_index_add_at_each_step(self):
        self.at_each_step("index add")

    def test_files_of_an_engine_that_is_newer_are_no_half_of_the_command(self):
        """The first command after an update writes some of its own before it begins."""
        code, said = self.type_until(LEARN, LOCK, self.lock)
        self.assertEqual(code, 125, said)
        self.assertIn("Nothing was saved.", said)

    def test_a_command_that_is_cut_is_not_called_done(self):
        """And the next one saves its note."""
        code, said = self.type_until(LEARN, LEARN_STEPS[2], self.record)
        self.assertEqual(code, 1, said)
        self.assertIn("written: %s and 3 more. Not in git yet: this command was refused." % NOTE, said)
        self.assertTrue(said.endswith(HALF + "\n"), said)
        self.assertNotIn("Type the same line again", said)
        code, said = self.type("learn", "--topic", "next", "--summary", "n", "--tags", "a",
                               "--content", "c")  # in a new chat
        self.assertEqual(code, 0, said)
        self.assertIsNotNone(self.there(NOTE))


if __name__ == "__main__":
    unittest.main()
