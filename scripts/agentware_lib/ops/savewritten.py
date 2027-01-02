"""agentware_lib.ops.savewritten — one save and one send of what a command has written (layer: ops).

Owns: files_for_git(), the files that this process has written into a memory, as git
names them; Save, the save and the send of one team, with what is said and the exit
code; note_first(), the order in which files are named; stopped(), what is true of files whose
save was refused.
Does NOT own: which commands do this, and which files belong to which team
(agentware_lib.features.aftercommand; `team create` and `team register` do it by
themselves: agentware_lib.ops.teamsave); the save, the send and the sentences
(agentware_lib.ops.saver, agentware_lib.ops.savesend, agentware_lib.ops.saveanswer).
Layer deps: ops -> core (config, kblayout, say, saystart, startrecord, wholefile) and ops (gitenv, saveanswer,
savelists, saver, savesend, staging).
Fan-in: 0 (modules that import this; see catalog/modules.json depended_on_by; regen: python3 tests/_manifest_gen.py --write).

Whatever goes wrong in here, the note is written and the command has done its work: the
answer says what is true of it.
"""

import argparse
import os

import agentware_lib.core.config as config
import agentware_lib.core.kblayout as kblayout
import agentware_lib.core.say as say
import agentware_lib.core.saystart as saystart
import agentware_lib.core.startrecord as startrecord
import agentware_lib.core.wholefile as wholefile
import agentware_lib.ops.gitenv as gitenv
import agentware_lib.ops.saveanswer as saveanswer
import agentware_lib.ops.savelists as savelists
import agentware_lib.ops.saver as saver
import agentware_lib.ops.savesend as savesend
import agentware_lib.ops.staging as staging

ASIDE = 1  # the exit code: saved, but this text lies on the shelf


# --- the files ---------------------------------------------------------------
def files_for_git(clone, folder):
    """{the name git has for it: its text} of all that the command wrote for git."""
    top = os.path.realpath(clone.top if clone.known else folder)
    out = {}
    for path, text in wholefile.written().items():
        above, name = os.path.split(path)
        full = os.path.join(os.path.realpath(above), name)
        if full.startswith(top.rstrip(os.sep) + os.sep):
            out[os.path.relpath(full, top).replace(os.sep, "/")] = text
        elif clone.known and path.startswith(os.path.join(os.path.abspath(folder), "")):
            # Behind a link that leads out of the memory: git cannot have it, and the save
            # says so.
            out[clone.pre + os.path.relpath(
                path, os.path.abspath(folder)).replace(os.sep, "/")] = text
    return out


def note_first(files):
    """It is what the person has just written; the lists of the memory come after it."""
    return sorted(files, key=lambda path: (
        os.path.basename(path).startswith("."),
        path.split("/")[-2:][0] not in kblayout.KNOWLEDGE_SUBDIRS, path))


# --- the save ----------------------------------------------------------------
def _title(clone):
    def title(files):
        return staging._kb_commit_subject(
            argparse.Namespace(), [clone.inner(f) or f for f in files]
            if clone.known else files) or "chore(kb): save"
    return title


def stopped(folder, wrote):
    """A refusal has come after the writing of {file: its text}, and before the save or in
    the middle of it -> the sentence about the files. That of the refusal comes behind it."""
    situation = {"saved and sent": "sent", "saved": "waiting for the next"}.get(
        saveanswer.in_git(folder, wrote), "not in git")
    return say.saved(situation, file=note_first(wrote), reason="this command was refused")


class Save:
    """One save and one send. What is known of them stays here if either fails.

    title, beside: as for saver.save. me: who sends, a fetchedlook.Me; without one it is
    asked of the settings.
    """

    def __init__(self, folder, team, wrote, title=None, beside=(), me=None):
        self.folder, self.team, self.wrote = folder, team, wrote
        self.title, self.beside, self.me = title, beside, me
        self.answer, self.sent = None, None

    def go(self):
        # Asked first: in a chat, the save itself can bring a new name of the team, and
        # after that this chat has no place any more.
        self.me = self.me or saveanswer.me()
        clone = gitenv.Clone(self.folder)
        self.answer = saver.save(self.folder, self.team, wrote=self.wrote,
                                 title=self.title or _title(clone), beside=self.beside)
        self.team = self.answer.team or self.team
        self.answer.notes += savelists.renew(
            clone, savelists.touched(clone, self.answer.came))
        # A save that has made no commit says why. Then there is nothing to send.
        if config.resolve_kb_push() != "0" and not (
                self.answer.failed and self.answer.commit is None):
            self.sent = savesend.send(self.folder, self.team, self.answer, self.me)

    def files(self):
        return note_first(self.answer and self.answer.wrote or self.wrote)

    def run(self, code):
        """-> (the lines for the person, the exit code)."""
        try:
            self.go()
            lines = saveanswer.lines(self.folder, self.team, self.answer, self.sent,
                                     self.files())
            laid = saveanswer.aside(self.answer, self.sent, self.files())
            return lines, ASIDE if laid and not code else code
        except startrecord.Refused as refused:  # the record of the chat is gone by now
            refused.doing = saystart.HALF
            return [stopped(self.folder, self.wrote), str(refused)], code or 1
        except Exception as exc:  # the note is written, and the command has done its work
            saver.reason_of(exc)
            return saveanswer.faults(
                saveanswer.memory_of(self.folder, self.team), saveanswer.true_of(
                    self.folder, self.answer, self.sent, self.files()),
                self.files()), code


_EXPORTS = [
    "ASIDE",
    "files_for_git",
    "note_first",
    "stopped",
    "Save",
]

__all__ = list(_EXPORTS)
