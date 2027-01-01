"""agentware_lib.core.say — the sentences that memfor says, word for word (layer: core).

Owns: the answers after a save (saved(), the table _SAVED) and the refusal of a
writer that got no lock (no_lock(), the table _NO_LOCK); and how a name or an address
may be shown (shown, without_login).
Does NOT own: which answer is true. The caller names it and hands over the parts; the
lines that a person types (agentware_lib.core.typedline, whose names are handed on here).
Layer deps: core -> core only (typedline).
Fan-in: 0 (modules that import this; see catalog/modules.json depended_on_by; regen: python3 tests/_manifest_gen.py --write).

All sentences stand in one table, so one situation has one wording. A test runs every
suggested line; another one makes sure that none names a git command that destroys work.
"""

import re

from agentware_lib.core.typedline import PROGRAMS, place, program, quote, suggest


def shown(text):
    """`text` as it may be printed: a sign that cannot be seen becomes visible.

    A colleague chooses the names of his files. One with a line break or with
    control signs could else write a sentence of ours, or steer the terminal.
    """
    return "".join(c if c.isprintable() else c.encode(
        "unicode_escape", "surrogatepass").decode("ascii") for c in str(text))


def without_login(address):
    """An address, or a text with addresses, without a password or a token."""
    text = re.sub(r"(?i)\b((?:https?|ftps?)://)[^/\s]*@", r"\1", str(address))
    return re.sub(r"(://[^/\s:@]*):[^/\s]*@", r"\1@", text)


# --- after a save ------------------------------------------------------------
#: The beginning of an answer, if a file was written. A typed `kb-git push` or
#: `pull` wrote none; then the answer begins with its second sentence.
_HEADS = {"saved": "saved: {file}. ", "written": "written: {file}. "}

#: The lines a person types. A word may hold a part.
_LINES = {
    "as_one": ("agentware", "kb-git", "push", "--as-one"),
    "push": ("agentware", "kb-git", "push"),
    "pull": ("agentware", "kb-git", "pull"),
    "aside": ("agentware", "kb-git", "aside"),
    "rebuild": ("agentware", "index", "rebuild"),
    "aside_done": ("agentware", "kb-git", "aside", "--done", "{number}"),
    "keep": ("agentware", "kb-git", "branch", "{branch}"),
    "keep_open": ("agentware", "kb-git", "branch", "{open}"),
    "keep_any": ("agentware", "kb-git", "branch", "NAME"),
    "commit_shared": ("agentware", "kb-git", "commit", "--path", "{shared}"),
    "register": ("agentware", "--repo", "{memory}", "team", "register", "NAME", "--handle",
                 "HANDLE"),
    "second_copy": ("memfor", "setup", "repo", "{repository}", "--address",
                    "ADDRESS-OR-FOLDER"),
    "name_any": ("agentware", "config", "{pointer}", "NEW-FOLDER"),
    "name_new": ("agentware", "config", "{pointer}", "{memory}"),
    # The same for a memory that `memfor setup` has entered.
    "enter_any": ("memfor", "setup", "repo", "{repository}", "NEW-FOLDER"),
    "enter_new": ("memfor", "setup", "repo", "{repository}", "{memory}"),
    "fill": ("memfor", "setup", "repo", "{repository}", "--address", "{address}"),
    "clone": ("git", "clone", "-b", "{take}", "{address}", "{fresh}"),
    "bring_back": ("git", "pull", "--no-rebase", "--ff", "--no-edit", "{remote}",
                   "{goal}"),
    "send_back": ("git", "push", "{remote}", "{refs}"),
    "follow": ("git", "config", "branch.{branch}.merge", "refs/heads/{main}"),
    "follow_any": ("git", "config", "branch.{branch}.merge", "refs/heads/NAME"),
    "stay": ("git", "config", "branch.{branch}.remote", "{remote}"),
    "stay_goal": ("git", "config", "branch.{branch}.merge", "refs/heads/{goal}"),
    "set_address": ("git", "remote", "set-url", "{remote}", "{old}"),
    # A pushurl or a pushInsteadOf, and in which file of settings it stands.
    "pushurl": ("git", "config", "--show-origin", "--get-regexp", r"\.push."),
    "addresses": ("git", "remote", "-v"),
    "pushes": ("git", "config", "--show-origin", "--get-regexp", "push"),
    "add_remote": ("git", "remote", "add", "{remote}", "{old}"),
    "track": ("git", "branch", "--track", "{branch}", "{upstream}"),
    "insteadof": ("git", "config", "--get-regexp", "insteadof"),
    "switch": ("git", "switch", "{branch}"),
    "merge": ("git", "merge", "--ff", "--no-edit", "{other}"),
    "gone_for_good": ("git", "commit", "-m", "{path} has gone", "--", "{path}"),
    "added": ("git", "commit", "-m", "added by hand", "--", "{path}"),
    "old_deleted": ("git", "commit", "-m", "old notes deleted", "--", "{path}"),
}

_WHERE = "in a terminal, in the folder {folder}"
_CLONE_ANEW = (
    "Clone anew and copy over only what you have written since. What is missing "
    "there may have been taken out on purpose. {fits?}To clone, type, " + _WHERE + ":\n"
    "  {clone}\nthen, to name the new folder to memfor:\n  {ways}")
_NO_BEGINNING = (
    "somebody has made this memory anew, or this folder was begun on its own. Ask "
    "who did it, and do not mix the two, or all that was taken out comes back. ")
_HOOK = ("Not in git: the git hook of this memory refuses it: {reason}\n"
         "Change the text; the next save takes it along.")
_LEFT_OUT = "left out: {file}: {why}. It stays only in this folder."
_ALSO_HOLDS = "this repository also holds {path}, which is no memory"
_BESIDE_WORK = _ALSO_HOLDS + ": memfor commits its files on the open branch and sends nothing."
_UNTIL = " Until then {notes} [stays|stay] for the others."
_TAKEN_BACK = "somebody has taken back what this clone had received from the server ({commit})."
_BRING_OVER = "To bring them along, type, " + _WHERE + ":  {switch}  then  {merge}"
_ON_PURPOSE = ("What is missing here may have been taken out on purpose. Copy over "
               "only what you have written since.")
_WHICH_BRANCH = ("Not in git yet: memfor does not know on which branch this memory is "
                 "kept")
_SAY_IT_ONCE = ("Say it once, " + _WHERE + ":\n  {keep_any}      (here: {branches})")
_BRING_IT = "\nBranch {branch} is not here. This brings it:  {track}  then  {switch}"
_NO_END = "This does not end by itself: "
_KEPT_ELSEWHERE = "branch {open} is open, and this memory is kept on branch {branch}"
_NEWS_FILE = "news of the others wait: {file} {how}. "
_KEPT_WHOLE = "Yours is kept whole:\n  {shelf}\n"
_PUT_BACK = "Put what is missing into the note, then:  {aside_done}"
_BRANCH_HOLDS = ("branch {other} holds notes that are not on the server and not on "
                 "branch {branch}: {notes}. ")
_BRANCH_HAS_MORE = "branch {other} holds notes that are not on branch {branch}: {notes}. "
_ALSO = "The same holds for: {branches}. "
_MADE_ANEW = ("branch {goal} on the server have no common beginning: " + _NO_BEGINNING
              + _CLONE_ANEW)
_TWO_BEGINNINGS = ("The two have no common beginning: " + _NO_BEGINNING
                   + "Clone anew and copy over only what you have written since. "
                   "What is missing there may have been taken out on purpose.")
_TWO_PLACES = ("Not sent: memfor has kept branch {branch} on {old}, branch {goal} "
               "there, and git sends it ")
_WHAT_GIT_SAYS = ("Nothing goes out until a person says which one is meant. For what "
                  "git says now, type, " + _WHERE + ":\n  {keep}\nTo stay with {old}:  ")

#: situation: (beginning, the rest). In the rest a word in braces is a part or a
#: line of _LINES, and [one|many] follows the part `n`.
_SAVED = {
    "sent": (None, "saved and sent: {file}."),
    "no server": (None, "saved: {file}."),
    # --- written, in git, not on the server yet
    "waiting": ("saved", "Not sent yet: {reason}. The next save sends it.\n"
                "What was saved once goes along, also if you change it. To send only "
                "the last state:\n  {as_one}"),
    "unsent": (
        None, "{n} [file is|files are] in git here and not on the server yet: {file}. "
        "The next save sends [it|them]."),
    "waiting for the next": ("saved", "Not sent yet: {reason}. The next save sends it."),
    "too slow": ("saved", "Not sent yet: no answer within {n} [second|seconds]. This "
                 "one waits as long as it takes:  {push}"),
    "not sent, other branch": ("saved", "Not sent yet: " + _KEPT_ELSEWHERE
                               + ". The next save there sends it."),
    "larger repository": (
        "saved", "It is in git on branch {open}, not sent: " + _ALSO_HOLDS + ".\nmemfor "
        "sends and fetches nothing here. Take it out, or give the memory a repository of its own."),
    "larger repository, one person": (
        "saved", "It is in git on branch {open}, not sent: this folder held {path} before the "
        "memory was made in it. Is all of it to go to everybody with the notes? Then say it once, "
        + _WHERE + ":\n  {keep_open}\nElse give the memory a repository of its own."),
    "taken back": (
        "saved", "Not sent: " + _TAKEN_BACK + "\nAsk who did it. Until then nothing "
        "is mixed or sent. If it was meant so: clone the memory again beside this "
        "folder and name the new one to memfor:  {ways}\n"
        "Notes that were not sent yet lie only in this folder: copy them over.\n"
        "If it was a mistake: this clone still has the notes. To bring them back, "
        "type, " + _WHERE + ":\n  {bring_back}  then  {send_back}"),
    "branch gone": (
        "saved", "Not sent: branch {goal} {gone}. Its main branch is {main} now. If "
        "this memory goes on there, type, " + _WHERE + ":\n  {follow}  then  {keep}"),
    "branch gone, no main one": (
        "saved", "Not sent: branch {goal} {gone}. Ask who knows why. It has: "
        "{branches}. If this memory goes on there, type, " + _WHERE
        + ":\n  {follow_any}  then  {keep}"),
    "branch gone, clone anew": (
        "saved", "Not sent: branch {goal} {gone}. {main?}{all?}{anew?}" + _CLONE_ANEW),
    "branch gone, no memory there": (
        "saved", "Not sent: branch {goal} {gone}. {main?}{anew?}No branch there holds a "
        "memory. Ask who knows why."),
    "other name": (
        "saved", "Not sent: nothing here shows that branch {goal} on the server holds "
        "all that this clone has had from a server. " + _CLONE_ANEW),
    "made anew": (
        "saved", "Not sent: this clone and " + _MADE_ANEW),
    "taken back, made anew": (
        "saved", "Not sent: " + _TAKEN_BACK + " This clone and " + _MADE_ANEW),
    "empty server": (
        "saved", "Not sent: the server is empty, it has no branch at all. memfor does "
        "not fill it by itself. If somebody else has emptied it, ask first, or all "
        "that was taken out comes back. If it is your new one, type once, " + _WHERE
        + ":\n  {ways}"),
    "two places": (
        "saved", _TWO_PLACES + "to {new}, branch {main} there now. " + _WHAT_GIT_SAYS
        + "{ways}"),
    "two places, nowhere now": (
        "saved", _TWO_PLACES + "nowhere now. " + _WHAT_GIT_SAYS + "{ways}"),
    "two places, a setting": (
        "saved", _TWO_PLACES + "to {new}, branch {main} there now. " + _WHAT_GIT_SAYS
        + "{insteadof}      (this setting of git leads elsewhere now: take it out)"),
    "pushes elsewhere": (
        "saved", "Not sent: git in this folder pushes to another place than it fetches "
        "from, and what goes there does not arrive here. Nothing more goes there. This "
        "shows the setting, take it out, " + _WHERE + ":\n  {pushurl}"),
    "pushes astray": (
        "saved", "Not sent: git in this folder is told to push this branch to several "
        "places, or to another one than it comes from. Nothing goes out until a person "
        "says which one is meant. These two show the settings, take out what is wrong, "
        + _WHERE + ":\n  {addresses}\n  {pushes}"),
    "other work there": (
        "saved", "Not sent: the server's state also holds {path}, which is no memory. "
        "Until somebody takes it out, nothing is mixed or sent."),
    "nothing there": (None, "nothing is in git yet, neither here nor on the server."),
    "no longer a member": (
        "saved", "Not sent: you are no longer a member of {team}. Somebody has taken "
        "you out of the member list on the server. Nothing is mixed or sent."),
    "locked": (
        None, "{team} is locked by {who} on {computer} since {since}: \"{reason}\".\n"
        "Not sent, only in this folder: {file}. When the lock is gone, the next save "
        "sends it."),
    "locked, own commit": (
        "saved", "Not sent: {team} is locked by {who} on {computer} since {since}: "
        "\"{reason}\". Your commit {commit} waits beside it, so memfor takes nothing "
        "back. When the lock is gone, the next save sends it."),
    "private, own commit": (
        "saved", "Not sent: the others have taken {path} out of git, and a list there names "
        "it. Your commit {commit} waits beside your text, so memfor takes nothing back. "
        "This sends all the rest as one commit, and that file stays here:\n  {as_one}"),
    # --- the server, or a hook before a push, says no
    "server refuses": (
        None, "not sent, only in this folder: {file}. The server refuses it: {reason}"),
    "push hook refuses": (
        None, "not sent, only in this folder: {file}. The hook before a push of this "
        "clone refuses it: {reason}"),
    "old names stay": (None, "{notes} [stays|stay] for the others until then."),
    "no file named": (
        "saved", "Not sent: {who} refuses it: {reason}\nIf something in these notes "
        "must not go out: take it out, then\n  {as_one}\n(it saves, and sends all that "
        "waits as one commit with the last texts)"),
    "own commit": (
        "saved", "Not sent: {who} refuses it: {reason}\nIt names {refused}. Your "
        "commit {commit} waits beside it, so memfor takes nothing back. Put that "
        "right, then:\n  {as_one}"),
    "as-one stops": (
        None, "not sent: {file} has text here that is not in git yet, and an older one would go "
        "out.\nSave it, or copy it elsewhere and then:\n  git restore -SW -- \"{file}\""),
    # --- keys and passwords: file, line and kind, never the text
    "looks like a key": (
        "written", "Not in git: line {line} looks like a key ({what}). Take it out, "
        "then the next save takes the note along. If it is a real one, change it too."),
    "a key waits": (
        None, "not sent: a commit that waits holds what looks like a key: {file}, line "
        "{line} ({what}). Take it out of the note, then:  {as_one}"),
    "a key as a name": (
        None, "left out: {file}: its name looks like a key ({what}). Give it another "
        "name, then the next save takes it along. If it is a real one, change it too."),
    "a key waits, a name": (
        None, "not sent: a commit that waits holds a file whose name looks like a key "
        "({what}): {file}. Give it another name, then:  {as_one}"),
    "a key waits, a message": (
        None, "not sent: the message of commit {commit} holds what looks like a key, "
        "line {line} ({what}). This sends all that waits as one commit with another "
        "message:  {as_one}"),
    "key on a branch": (None, "a hook has put what looks like a key into branch "
                        "{other}: {file}. Do not send that branch as it is."),
    "maybe a password": (
        None, "maybe a password: {file}, line {line}. If it is one, change it and take "
        "it out."),
    # --- written, not in git
    "not in git": (
        "written", "Not in git yet: {reason}. The next save takes it along."),
    "files not in git": (
        None, "{n} [file is|files are] written and not in git yet: {reason}."),
    "other branch": (
        "written", "Not in git yet: " + _KEPT_ELSEWHERE
        + ". The next save there takes it along."),
    "other branch, other folder": (
        "written", "Not in git yet: " + _KEPT_ELSEWHERE + ", which is open in the "
        "folder {there}. From here nothing goes along: put it into that folder and "
        "save there."),
    "other branch, wrong one": (
        None, "is {branch} the wrong one? Type in a terminal:  {keep_open}"),
    "which branch": ("written", _WHICH_BRANCH + ". " + _SAY_IT_ONCE),
    "which branch, noted one gone": (
        "written", _WHICH_BRANCH + ": branch {branch} is no longer here. " + _SAY_IT_ONCE),
    "which branch, bring it": (
        "written", _WHICH_BRANCH + ". " + _SAY_IT_ONCE + _BRING_IT),
    "which branch, bring the noted one": (
        "written", _WHICH_BRANCH + ": branch {branch} is no longer here. " + _SAY_IT_ONCE
        + _BRING_IT),
    "just opened": (
        "written", "Not in git yet: branch {open} was opened during this save, and this "
        "memory is kept on branch {branch}. A copy lies in {shelf}."),
    "just opened, no branch": (
        "written", "Not in git yet: something else was opened in git during this save, "
        "and this memory is kept on branch {branch}. A copy lies in {shelf}."),
    "open work": (
        "written", "Not in git yet: you have an open {work} here. Finish it: if you give it up, "
        "git may throw away all notes since then. Of this save a copy lies in {shelf}."),
    "no copy": (None, "no copy was made of {file}: {why}."),
    "lost then": (
        None, "{first} no longer holds what was written while {when}. It is kept in "
        "{shelf}. " + _PUT_BACK),
    "lost folder": (
        "written", "Not in git yet: {path} has lost its .team-id here, and git still "
        "has it. If the folder was emptied by mistake, this brings back what is "
        "missing:  {pull}\nIf it is meant to go, type, " + _WHERE
        + ":  {gone_for_good}"),
    "team renamed": (
        None, "the folder {old} is {new} now, somebody has renamed it. This "
        "went there."),
    "team renamed, more": (
        None, "the folder {old} is {new} now, somebody has renamed it. What was not saved "
        "in {old} went there too: {file}."),
    "folder is back": (
        None, "{path} had lost its .team-id: {n} missing [file is|files are] back."),
    "a clash": (
        "written", "Not in git yet: git has left both texts of a clash in {clash}. Put "
        "the text right and tell git that it is solved."),
    "a clash, copy": (
        "written", "Not in git yet: git has left both texts of a clash in {clash}. Put "
        "the text right and tell git that it is solved. If you give it up, git may "
        "throw away what was written meanwhile: a copy lies in {shelf}."),
    "a cut move": (
        "written", "Not in git yet: a move of this folder was cut, and memfor's note of "
        "it cannot be read: {path}.\nSee with git status that no file is missing, then "
        "delete that note."),
    "a cut move, one file": (
        "written", "Not in git yet: a move of this folder was cut, and {path} cannot be "
        "written back. The next save tries again."),
    "hook refuses": ("written", _HOOK),
    "hook refuses, renamed": ("written", _HOOK + _UNTIL),
    "notes gone": (
        None, "{n} notes are gone from {path} at once. Their deletion waits, so they "
        "stay for the others. This brings them back:  {pull}\nAre they meant to go? "
        "Then type, " + _WHERE + ":  {old_deleted}"),
    "notes gone, all": (
        None, "{n} notes are gone from this memory at once. Their deletion waits, so "
        "they stay for the others. This brings them back:  {pull}\nAre they meant to "
        "go? Then type, " + _WHERE + ":  {old_deleted}"),
    "notes are back": (None, "{n} missing [note is|notes are] back."),
    "left out": (None, _LEFT_OUT),
    "left out, renamed": (None, _LEFT_OUT + _UNTIL),
    "left out, ignored": (
        None, "left out: {file}: your ignore list names it, and you have added it to git "
        "all the same. If it is for everybody, type, " + _WHERE + ":\n  {added}\n"
        "Then each save takes it along."),
    "made private, renamed": (
        None, _LEFT_OUT + " The next save deletes {notes} for the others: are they to keep "
        "the text, give {file} another name."),
    "out of git": (
        None, "out of git, for everybody: {file}. It stays in this folder. It goes "
        "from the folders of all other computers, yours too; what was sent before "
        "stays in the history."),
    "stays": (None, "{file} stays: somebody has changed it."),
    "stays, last copy": (None, "{file} stays: somebody has deleted its other copy."),
    "stays, plan held": (None, "{file} stays: another run has this plan now."),
    "ignored": (None, "not sent: {file} is ignored by {gitignore}, line {line}."),
    "shared": (
        "written", "It is for all teams, so it is not sent by itself. When it is "
        "reviewed:\n  {commit_shared}"),
    "no member row": (
        None, "you are not in the member list of this memory. To be in it:\n  {register}"),
    # --- the news of the others
    "news, next save": (None, _NEWS_FILE + "The next save tries again."),
    "news, other team": (
        None, _NEWS_FILE + "The next save in team {team} takes it along."),
    "news, no team": (
        None, _NEWS_FILE + "No save takes this file along, because it belongs to no "
        "team. " + _NO_END + "commit it, or move your text out of the memory."),
    "news, alone": (
        None, _NEWS_FILE + "No save takes this file along, because it is not one of "
        "your notes. " + _NO_END + "commit it, or move your text out of the memory."),
    "news, for good": (
        None, _NEWS_FILE + "It cannot go into git: {why}. " + _NO_END
        + "put that right, or move the file out of the memory."),
    "news, git": (
        None, "news of the others wait: {reason}. The next save tries again."),
    "news, others write": (
        None, "news of the others wait: somebody is writing in {n} other "
        "[folder|folders]. The next save tries again."),
    "news, other save": (
        None, "news of the others wait: another save is at work. The next save tries "
        "again."),
    "news, a name": (
        None, "news of the others wait: this computer cannot hold the name {file}. "
        "Somebody must rename it on another computer."),
    "lists fail": (
        None, "the notes of the others are here, but the list of {path} could not be "
        "made anew: {reason}. This makes it:\n  {rebuild}"),
    # --- the shelf
    "lost a conflict": (
        None, "{file}: somebody changed the same line. Their line stands. Your whole "
        "text is kept:\n  {shelf}\n" + _PUT_BACK),
    "nothing merged": (
        None, "git could not merge while memfor worked here, and nothing was merged. Type "
        "your pull or merge once more."),
    "cut move, kept": (
        None, "{file}: a move of this folder was cut, and nobody can tell whether this "
        "text is yours or only half of the new one. The text of git stands. The other "
        "one is kept whole:\n  {shelf}\n" + _PUT_BACK),
    "no text": (
        None, "{file}: somebody changed it too, and git cannot join it line by line. "
        "Theirs stands. " + _KEPT_WHOLE + _PUT_BACK),
    "name taken": (
        None, "{file}: the server has {other}, and not every system can hold both "
        "names. Theirs stands. " + _KEPT_WHOLE
        + "Put it under another name, then:  {aside_done}"),
    "team gone": (
        None, "{file}: somebody has taken the folder of these notes out of this memory. "
        + _KEPT_WHOLE + "Put what you need into another note, then:  {aside_done}"),
    "plan held": (
        None, "{file}: this plan is run by {who} on {computer} now. The text there "
        "stands. " + _KEPT_WHOLE + _PUT_BACK),
    "plan changed": (
        None, "{file}: somebody has changed run.json of this plan and has not taken the "
        "run over. The text there stands. " + _KEPT_WHOLE + _PUT_BACK),
    "aside": (
        None, "{n} [text lies|texts lie] aside, the newest from {file}:  {aside}"),
    "aside, entry": (None, "{number}  {branches}, {why}\n  {shelf}"),
    "aside, only a copy": (None, "{number}  {branches}, {why}, only a copy\n  {shelf}"),
    "aside, nothing": (None, "nothing lies aside."),
    "shelf fails": (None, "what lies aside cannot be read: {reason}."),
    "aside, sure?": (
        None, "{n} of these texts [lies|lie] nowhere else: {file}. Cleared, nobody can "
        "bring [it|them] back. Clear [it|them] too? Type yes:"),
    "aside, cleared": (None, "{n} cleared."),
    "aside, some stay": (
        None, "{done} cleared. {n} [text lies nowhere else and stays|texts lie nowhere "
        "else and stay]. Type the same line in a terminal and say yes, or clear one by "
        "its number."),
    "aside, git has them": (
        None, "{done} cleared. {n} [stays|stay], because git can still throw their "
        "text away: {file}: {why}."),
    "aside, no such entry": (None, "there is no entry {number}. Nothing was changed."),
    # --- kb-git branch
    "kept on": (
        None, "this memory is kept on branch {branch} from now on. It goes to {remote}, "
        "branch {goal} there ({address}). The next save there takes along what waits."),
    "is kept on": (
        None, "this memory is kept on branch {branch}. It goes to {remote}, branch "
        "{goal} there ({address})."),
    "kept on, no server": (
        None, "this memory is kept on branch {branch} from now on. It follows no "
        "server, so nothing is sent. The next save there takes along what waits."),
    "is kept on, no server": (
        None, "this memory is kept on branch {branch}. It follows no server, so nothing "
        "is sent."),
    "other notes wait": (None, _BRANCH_HOLDS + _BRING_OVER),
    "other notes wait, on purpose": (None, _BRANCH_HOLDS + _ON_PURPOSE),
    "other notes wait, two beginnings": (None, _BRANCH_HOLDS + _TWO_BEGINNINGS),
    "other notes": (None, _BRANCH_HAS_MORE + _BRING_OVER),
    "other notes, on purpose": (None, _BRANCH_HAS_MORE + _ON_PURPOSE),
    "other notes, two beginnings": (None, _BRANCH_HAS_MORE + _TWO_BEGINNINGS),
    "other notes wait in several": (None, _BRANCH_HOLDS + _ALSO + _BRING_OVER),
    "other notes wait in several, on purpose": (None, _BRANCH_HOLDS + _ALSO + _ON_PURPOSE),
    "other notes wait in several, two beginnings": (
        None, _BRANCH_HOLDS + _ALSO + _TWO_BEGINNINGS),
    "kept on, larger": (
        None, "this memory is kept on branch {branch} from now on. But " + _BESIDE_WORK),
    "a person says this": (
        None, "only a person says this. Type it in a terminal of your own:  {keep}"),
    "no such branch": (
        None, "there is no branch {branch} here. Nothing was changed. "
        "(here: {branches})"),
    "branch without memory": (None, "branch {branch} holds no memory. Nothing was changed."),
    "branch, save at work": (None, "another save is at work ({holder}). Nothing was changed."),
    "branch with other work": (
        None, "branch {branch} also holds {path}, which is no memory. Nothing was "
        "changed."),
    "branch, larger repository": (None, _BESIDE_WORK),
    "branch refused, notes wait": (
        None, _BRANCH_HOLDS + "Nothing was changed.\n" + _BRING_OVER),
    "branch refused, two beginnings": (
        None, _BRANCH_HOLDS + "Nothing was changed.\n" + _TWO_BEGINNINGS),
    "branch, no repository": (None, "there is no git repository here."),
    "branch, git fails": (None, "{reason}. Nothing was changed."),
    # --- the rest
    "own fault": (
        None, "{done}: {file}. memfor itself has failed: {reason}. The place is in "
        "{log}."),
    "own fault, no file": (
        None, "{done}. memfor itself has failed: {reason}. The place is in {log}."),
    "no second copy": (
        None, "your memory exists only on this computer. A second copy:\n  "
        "{second_copy}"),
}

#: `{main?}` in a sentence: these words, but only if the part `main` is there.
_SOMETIMES = {
    "main": "Its main branch is {main} now. ",
    "all": "Ask who knows why. It has: {all}. ",
    "anew": "This clone and {anew} there have no common beginning: " + _NO_BEGINNING,
    "fits": "These branches there hold a memory: {fits}. ",
}
#: Parts that are nearly always the same.
_USUAL = {"gone": "is no longer on the server", "who": "the server",
          "pointer": "--set-org-root",
          "how": "has unsaved text here and was changed on the server"}
#: Lists: of branches all are named, of `notes` the first three, else the first one.
_LISTED = {"branches": None, "all": None, "anew": None, "fits": None, "notes": 3}
#: Addresses, never with a password.
_ADDRESSES = ("address", "old", "new")
_PART_RE = re.compile(r"\{(\w+)\}")
_SOMETIMES_RE = re.compile(r"\{(\w+)\?\}")


def _listed(value, most):
    """`a.md, b.md, c.md and 4 more`; `most` names are written out, None: all."""
    value = [shown(v) for v in value]
    most = len(value) if most is None else most
    rest = len(value) - most
    return ", ".join(value[:most]) + (" and %d more" % rest if rest > 0 else "")


def _first(names):
    """One name as the subject of a sentence, so that its verb fits any number."""
    names = [names] if isinstance(names, str) else names
    return shown(names[0]) + (" (and %d more)" % (len(names) - 1) if names[1:] else "")


def names_files(situation):
    """Does this sentence begin with the files that a command has written (`file`)?"""
    return _SAVED[situation][0] is not None


def saved(situation, **parts):
    """The answer after a save, ready to be printed to the error output.

    `situation` is a name in _SAVED, `parts` what its braces ask for: a text, a
    number or a list of names. A part that is missing raises KeyError here, never
    a sentence with a hole. Without `file` the beginning is left out.
    """
    head, text = _SAVED[situation]
    if head and parts.get("file") is not None:
        text = _HEADS[head] + text
    text = _SOMETIMES_RE.sub(
        lambda m: _SOMETIMES[m.group(1)] if parts.get(m.group(1)) else "", text)
    parts = dict(_USUAL, **parts)
    parts.update((k, without_login(parts[k])) for k in _ADDRESSES if k in parts)
    text = re.sub(r"\[([^|\]]*)\|([^\]]*)\]",
                  lambda m: m.group(1 if parts["n"] == 1 else 2), text)

    def typed(line):
        return suggest([_PART_RE.sub(lambda m: str(parts[m.group(1)]), word)
                        for word in _LINES[line]])

    def fill(match):
        name = match.group(1)
        if name in _LINES:
            return typed(name)
        if name == "first":
            return _first(parts["file"])
        if name == "ways":  # the lines of this one case, by their names
            return "  then  ".join(typed(line) for line in parts[name])
        value = parts[name]
        if isinstance(value, (list, tuple)):
            return _listed(value, _LISTED.get(name, 1))
        return shown(value)

    text = _PART_RE.sub(fill, text)
    if head and parts.get("file") is None:
        text = text[0].lower() + text[1:]
    return "memfor: " + text.replace("\n", "\n      ")


#: Why a command that writes got no lock. {ends}: what is true of its files.
_NO_LOCK = {
    "held": "another save is at work in {folder} and did not end within {seconds} "
            "seconds.\n{ends}{again}",
    "no locks": "files cannot be locked in {folder}: {reason}. Two saves at once "
                "could destroy each other's notes there.\n{ends} Move the "
                "memory to a drive that has locks.",
    "not writable": "memfor cannot write in {folder}: {reason}.\n{ends}",
    "no folder": "there is no folder {folder}.\n{ends}",
}


def no_lock(situation, half=None, **parts):
    """The refusal of a command that writes: it got no lock on the memory. `half`: the last
    sentence, if it had written something before. Typed again, it would write that twice."""
    parts.update(ends=half or "Nothing was saved.",
                 again="" if half else " Type the same line again.")
    text = _PART_RE.sub(lambda m: shown(parts[m.group(1)]) if m.group(1) not in (
        "ends", "again") else parts[m.group(1)], _NO_LOCK[situation])
    return "memfor: " + text.replace("\n", "\n      ")


def login_needs(address, names):
    """git reaches the address in the person's terminal, but not started by memfor."""
    return ("memfor: Git in your terminal can reach %s, memfor cannot. Your login "
            "depends on a variable that memfor does not pass on%s."
            % (shown(without_login(address)), ": " + _listed(names, None) if names else ""))


_EXPORTS = [
    "PROGRAMS",
    "shown",
    "without_login",
    "quote",
    "place",
    "program",
    "suggest",
    "names_files",
    "saved",
    "no_lock",
    "login_needs",
]

__all__ = list(_EXPORTS)
