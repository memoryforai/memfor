"""agentware_lib.core.saysetup — the sentences of `memfor setup` (layer: core).

Owns: what a person reads and is asked while memfor is set up on a computer (told(), the
table _TOLD, and HELP); Stop, the refusal that says one of them; and short(), a folder
as a person writes it.
Does NOT own: which of them is true (agentware_lib.features.placesetup and the modules it
calls); the refusals that a start says too (agentware_lib.core.saystart); what is said
of a save, and the quoting of a line (agentware_lib.core.say).
Layer deps: core -> core only (say).
Fan-in: 0 (modules that import this; see catalog/modules.json depended_on_by; regen: python3 tests/_manifest_gen.py --write).

One situation has one wording, in one table. A sentence that refuses says what is wrong,
gives the line that puts it right, and ends with what did not happen. For a person with
one memory no sentence holds the word "team".
"""

import os
import re

import agentware_lib.core.say as say

_USAGE = (
    "setup [--yes] [--me HANDLE] [--harness claude|codex]",
    "setup repo NAME [FOLDER] [--me HANDLE] [--address ADDRESS] [--public] [--as-one]",
    "setup default [--team TEAM] [--harness claude|codex]",
    "setup harness claude|codex",
    "setup wall on|off [FOLDER]",
)
HELP = "usage: " + "\n       ".join("memfor " + row for row in _USAGE) + """

Sets memfor up on this computer. It can be typed again at any time: it does only what is
missing, and never deletes a memory.

  setup          makes your memory, or enters the one that is there; asks once
  setup repo     enters a memory that lies in FOLDER, or the new folder of a known one
  setup default  which team and which program a new chat takes if you say nothing
  setup harness  tries one program and makes it ready for memfor
  setup wall     only on Windows, and not in this version

  --yes          asks nothing
  --me           your name in the memory
  --address      where the second copy goes: a git address, or a folder on another drive
  --public       send it there although everybody can read that place
  --as-one       send the notes as they are now, without the commits before
"""

#: The lines a person types. A word may hold a part.
_LINES = {
    "setup": ("memfor", "setup"),
    "setup_yes": ("memfor", "setup", "--yes", "--me", "{me}"),
    "setup_me": ("memfor", "setup", "--me", "HANDLE"),
    "start": ("memfor",),
    "clone": ("git", "clone", "ADDRESS", "FOLDER"),
    "enter_clone": ("memfor", "setup", "repo", "NAME", "FOLDER", "--me", "{me}"),
    "enter": ("memfor", "setup", "repo", "NAME", "{path}"),
    "enter_known": ("memfor", "setup", "repo", "{repository}", "{path}"),
    "register": ("agentware", "--repo", "{path}", "team", "register", "{one}", "--handle",
                 "{me}"),
    "say_me": ("memfor", "setup", "repo", "{repository}", "{path}", "--me", "HANDLE"),
    "complete": ("git", "-C", "{path}", "fetch", "--unshallow"),
    "public": ("memfor", "setup", "repo", "{repository}", "--address", "{address}",
               "--public", "{also}"),
    "last_texts": ("memfor", "setup", "repo", "{repository}", "--address", "{address}",
                   "--as-one", "{also}"),
    "all_hooks": ("git", "-C", "{path}", "config", "memfor.hooks", "true"),
    "pushes": ("git", "-C", "{path}", "config", "--show-origin", "--get-regexp", "pushinsteadof"),
    "default_team": ("memfor", "setup", "default", "--team", "{one}"),
    "harness_claude": ("memfor", "setup", "harness", "claude"),
    "launch": ("memfor", "--role", "work"),
    "launch_team": ("memfor", "--team", "{one}", "--role", "work"),
    "update_engine": ("git", "-C", "{path}", "pull"),
}

_NOTHING = "\nNothing was changed."
_NOT_SENT = "\nNothing was sent."
#: Behind a team of before that memfor cannot go on with.
_TAKE = (" Your teams there: {teams}. Type the one you mean, and after it the same line again:  "
         "{take}" + _NOTHING)
#: Behind a line that names a team which nobody has chosen.
EXAMPLE = "\n{one} stands there as an example. Put the team there that you mean."
_LATER = ("\nIf it starts processes that save later, they have to drop MEMFOR_*, "
          "CLAUDE_CODE_SESSION_ID and CODEX_THREAD_ID and keep the old variables.")

#: situation: the sentence. In it a word in braces is a part or a line of _LINES.
_TOLD = {
    # --- the questions
    "make it?": "I make your memory in {path}, your name in it is {me}, with {harness}. OK?\n"
                "You already have a memory? Then type n.",
    "which program?": "both programs are on this computer. Which one do you want to use?\n"
                      "  1  Claude Code\n  2  Codex",
    "do it?": "{list}\nOK?",
    "do it, from before?": "memfor is in use on this computer. This is what is there, and what "
                           "is still to be done:\n{list}\n"
                           "No file of your shell and no config.env is changed. OK?",
    "which branch?": "on which branch is the memory in {path} kept?\n{list}",
    "which place?": "branch {branch} of the memory in {path} was kept on {old}, branch {goal} "
                    "there. git sends it to {new}, branch {main} there now. Which one is "
                    "meant?\n  1  {old}\n  2  {new}",
    "yes or no": "Type y or n: ",
    "a number": "Type a number from 1 to {n}: ",
    # --- what did not happen
    "no": "nothing was changed.",
    "no, a memory is there": (
        "nothing was made. If your memory lies on a server, type these two lines:\n"
        "  {clone}\n  {enter_clone}"),
    "no terminal": "a setup asks one question, and there is no terminal here to answer "
                   "it. Without a question:  {setup_yes}" + _NOTHING,
    "in a chat": "this is a chat, and only a person sets memfor up. Type it in a terminal of "
                 "your own:  {typed}" + _NOTHING,
    "at work": "another setup of memfor is at work ({holder})." + _NOTHING,
    "no such word": 'the setup of memfor knows no word "{word}". It knows: {words}.' + _NOTHING,
    "too many words": 'the word "{word}" is one too many.' + _NOTHING,
    "say which default": "say what the default is:  --team TEAM  or  --harness NAME, or "
                         "both." + _NOTHING,
    "bad name": "a repository cannot be called {word}." + _NOTHING,
    "bad handle": "{word} cannot be your name in a memory. It needs a letter or a digit."
                  + _NOTHING,
    "no name for you": "memfor cannot see how you are called here. Say it:  {setup_me}"
                       + _NOTHING,
    "no program": "neither Claude Code nor Codex is on the PATH of this terminal. Install one "
                  "of them, then type:  {setup}" + _NOTHING,
    "program missing": "{harness} is not on the PATH of this terminal. Install it, then type "
                       "the same line again.",
    "no git": "memfor keeps your notes in git, and git is not on the PATH of this terminal. "
              "Install it, then type:  {setup}" + _NOTHING,
    "not empty": "{path} is there already, and it is not empty. If it is your memory, enter "
                 "it:  {enter}" + _NOTHING,
    "inside git": "{path} lies inside the git folder of something else. A memory needs a "
                  "folder of its own." + _NOTHING,
    "git fails": "{reason}." + _NOTHING,
    "git fails, begun": "{reason}.\nThe folder {path} has been begun, and there is no memory "
                        "in it yet. Put that right, then type the same line again.",
    "newer memory": "{path} was made by a newer memfor. Update this one." + _NOTHING,
    "no memory there": "there is no memory in {path}. A memory has a folder teams/ with a "
                       "member list." + _NOTHING,
    "not in the list": (
        "{me} is not in the member list of the memory in {path}. The names there: {names}.\n"
        "One of them is you? Then type:  {say_me}\n"
        "You are new there? Then type this, and after it the same line again:  "
        "{register}" + _NOTHING),
    "shallow": "the clone in {path} has no full history, so memfor cannot give your notes "
               "their number. This completes it:  {complete}" + _NOTHING,
    "another memory": 'the repository "{repository}" is another memory, in {old}. Give this '
                      "one another name." + _NOTHING,
    "another one there": 'the memory in {path} is another one than the repository "{repository}", '
                         "which was entered there. Is it on a drive that is connected again, or "
                         "was it put there? To use this one from now on:  {enter_known}"
                         + _NOTHING,
    "entered already": 'the memory in {path} is entered already, as repository '
                       '"{repository}".' + _NOTHING,
    "memory not there": "there is no memory at {path}. On a drive that is not connected? Then "
                        "connect it, and type the same line again.\n"
                        "If it moved:  {moved}\n"
                        "You want to begin a new one? Type this, and after it the same line "
                        "again:  {anew}" + _NOTHING,
    "today's memory": "your commands work in the memory in {path}, and then they would go into "
                      "this one. Enter that one first:  {setup}" + _NOTHING,
    "today's team": "your commands work in the team {one} of the memory in {path}, and {me} is "
                    "not in its member list. Type this, and after it the same line again:  "
                    "{register}" + _NOTHING,
    "today's team gone": "your settings name the team {one}, and it has no folder in the memory "
                         "in {path}." + _TAKE,
    "today's team, no such one": "your settings name the team {one}, and the member list of the "
                                 "memory in {path} has no such team. Somebody may have given it "
                                 "another name." + _TAKE,
    "nothing entered": "nothing was changed. Until this is right, your commands go on where "
                       "they work today.",
    "entered elsewhere": 'this memory is entered already, as repository "{repository}" in '
                         "{old}. If {path} is its new folder:  {enter_known}" + _NOTHING,
    # --- what has happened
    "another one before": 'repository "{repository}" was another memory in the same folder until '
                          "now. memfor has deleted nothing of it.",
    "made": "your memory is {path}. To open a chat, go to the folder of a project and type:"
            "  {start}",
    "entered, alone": "your memory is {path}. Your name in it is {me}.",
    "entered": 'your memory is {path}, repository "{repository}". Your name in it is {me}.',
    "entered, several": 'the memory in {path} is entered as repository "{repository}". Your '
                        "name in it is {me}, your teams: {teams}.",
    "moved from": "The old folder {old} stays as it is.",
    "say a default": "You have {n} teams, and no default yet. With this line a new chat takes "
                     "one of them:  {default_team}{example}",
    "no harness yet": "no program is set up for memfor yet:  {setup}",
    "links": "these links in {path} are not followed by memfor if they lead out of the "
             "memory: {files}.",
    "hooks left out": (
        "for the notes in {path} memfor leaves out what you have set for all your "
        "repositories: {what}. It could stop every note. To have it here too:  {all_hooks}"),
    "server silent": "the server {address} could not be read: {reason}. What is saved waits "
                     "here until it can.",
    "default is": "a new chat takes {what}, if you say nothing else.",
    "sessions stay": "{n} open [session stays|sessions stay] as [it is|they are].",
    # --- the program
    "trust": "the first time, {harness} asks whether you trust the folder {engine}. Say yes: "
             "the rules of memfor lie there, and only with them a chat opens and saves.",
    "Claude too old": "Claude Code {found} is too old for memfor. It needs {wanted} or a later "
                      "one. Update it, then type the same line again.",
    "no version": "the program on the PATH of this terminal does not say its version: "
                  "{reason}. It was not set up.",
    "memory of Claude": "In memfor chats, memfor remembers for you; Claude Code's own memory "
                        "is off there.",
    "tried later": "no chat was tried yet, because memfor knows no memory here. Set one up "
                   "first, then a chat is tried:  {setup}",
    "not signed in": "Claude Code is not signed in. Type claude once, sign in, and repeat:  "
                     "{harness_claude}",
    "no mark": "a chat was tried, and the hook of memfor did not run in it. In such a chat "
               "nothing can be saved. The usual reasons are the settings disableAllHooks and "
               "allowManagedHooksOnly, yours or those of your company. Then try again:  "
               "{harness_claude}",
    "no answer": "a chat was tried, and Claude Code did not answer: {reason}. Try again:  "
                 "{harness_claude}",
    "rules of Codex": "These words now run without a question in every Codex chat on this "
                      "computer, also in one that memfor did not open: {words}.\n"
                      "They stand in {path}. Delete that file to end it.",
    "rules not tried": "Codex does not take the rules of memfor: {reason}. It will ask before "
                       "each save.",
    "rules of somebody": "{path} is not from memfor. Give it another name, then type the same "
                         "line again.",
    "notes in Codex": "In Codex, memfor keeps the notes you save, not the conversation. Go on "
                      "with a chat from the same terminal.",
    # --- from before
    "flat stays": "Commands without --team go on in your old memory, {flat}.",
    "flat stays, by a variable": "your old memory, {flat}, stays as it is. Only what names it "
                                 "in AGENTWARE_KNOWLEDGE_DIR goes on there.",
    "flat, more": "{path} is an old memory too. memfor can note only one of them here, and "
                  "that is {flat}.",
    "flat, default": "from now on this terminal and ./agentware.sh use {team} if nothing is "
                     "typed, and no longer your old memory in {flat}.",
    "gone": "there is no memory at {path} any more, but config.env or a variable still names "
            "it. It was left out.",
    "messages stop": "there is more than one memory here now, so chats that memfor opens take "
                     "no messages from other chats, not even from those of the same team.",
    "name the team": "you have {n} teams. A command that saves a note outside of a chat has to "
                     "name one of them, or it saves nothing. That holds for scheduled lines "
                     "and scripts too, but not for the nightly job: `agentware dream` and "
                     "`agentware tick` go to each team by themselves. Put it right behind "
                     "agentware:  --team {one}{example}",
    "plan runs": "the plan {plan} is running in {path}. It goes on to its end as it began.",
    "old engine": "the nightly job starts an older memfor, in {path}. It knows neither the "
                  "lock nor the new settings. This updates it:  {update_engine}",
    "aliases": "chats still open the old way from {files}. Put this in the place of the old "
               "lines there:\n{list}",
    "aliases, nowhere": "to open chats with memfor, put this into the file of your shell, in "
                        "the place of the old lines:\n{list}",
    "launcher": "you have a launcher of your own? Let it call:  {launch}" + _LATER,
    "launcher, several": "you have a launcher of your own? Let it call:  {launch_team}{example}"
                         + _LATER,
    "only Windows": "Only Windows has this.",
    "no wall yet": "other memories are closed to chats by a guard only, not by Windows: not in "
                   "this version. There is nothing to switch.",
    # --- the second copy
    "no such folder": "there is no folder {path}. Make it first, or connect the drive."
                      + _NOT_SENT,
    "copy inside": "{path} and the memory lie in each other. A second copy belongs on "
                   "another drive or on a server." + _NOT_SENT,
    "copy needs git": "there is no git repository in {path}, so there is nothing to send.",
    "copy of other work": "the repository in {path} also holds {more}, which is no memory. "
                          "memfor sends nothing from there: give the memory a repository of "
                          "its own." + _NOT_SENT,
    "copy needs a note": "nothing is in git here yet." + _NOT_SENT,
    "copy needs a branch": "first it has to be clear on which branch the memory is kept. "
                           "Then type the same line again." + _NOT_SENT,
    "copy, save at work": "another save is at work ({holder})." + _NOT_SENT,
    "copy needs a login": "{needs}" + _NOT_SENT,
    "copy unreadable": "{address} could not be read: {reason}." + _NOT_SENT,
    "copy not empty": "{address} is not empty and holds no copy of this memory. memfor "
                      "fills only an empty place." + _NOT_SENT,
    "copy is public": "everybody can read {address} without a login." + _NOT_SENT
                      + "\nIf that is what you want:  {public}",
    "copy maybe public": "memfor cannot see whether everybody can read {address}: {reason}."
                         + _NOT_SENT + "\nIf it is the right place for your notes:  "
                         "{public}",
    "copy holds a key": "a commit of this memory holds what looks like a key: {place} "
                        "({what}). What is sent once cannot be taken back." + _NOT_SENT
                        + "\nTake it out, if it still stands there. Then this "
                        "sends the notes as they are now, without the commits before:\n"
                        "  {last_texts}",
    "copy has no name": "git could not enter {address} here: {reason}." + _NOT_SENT,
    "copy refused": "{address} does not take the memory: {reason}." + _NOT_SENT,
    "copy elsewhere": "git sends what is meant for {address} to {other}, and that is another "
                      "place. memfor notes no second copy. This shows the setting, take it "
                      "out or name the right place:\n  {pushes}",
    "copy not noted": "your memory is on {address} now, but memfor could not note that here: "
                      "{reason}. So what is saved from now on does not go there yet. Put "
                      "that right, then type the same line again.",
    "copy is there": "your memory is on {address} too. What is saved from now on goes "
                     "there.",
}
#: Where a key stands, by what savekeys says of it.
KEY_PLACES = {
    "a key waits": "{file}, line {line}",
    "a key waits, a name": "the name of {file}",
    "a key waits, a message": "the message of commit {commit}, line {line}",
}
#: What the question lists, one row for each thing that is still missing.
_ROWS = {
    "enter": 'enter the memory in {path} as repository "{repository}". Your name in it: '
             "{me}. Your notes there: {teams}",
    "ids": "give {teams} in {path} an id, put it into git and send it, so that every "
           "computer knows them by it",
    "initialized": "note in {path} that {teams} needs no onboarding any more",
    "symlinks": "set core.symlinks to false in the git settings of {path}, so that a link "
                "somebody pushes stays a text",
    "claude": "set up Claude Code. One short chat is tried",
    "codex": "set up Codex. It gets one file, {path}: with it your notes are saved without a "
             "question",
    "flat": "keep the old memory in {flat} as it is. Commands without --team go on there, and "
            "no other memory becomes the default",
    "flat, by a variable": "keep the old memory in {flat} as it is, for what names it in "
                           "AGENTWARE_KNOWLEDGE_DIR",
    "switches": "take the settings and approved skills in {switches} along into every chat",
}
#: Parts that are lines of ours, and stay as they are.
_OURS = ("typed", "list", "example", "moved", "anew", "take")
_ADDRESSES = ("address", "old", "new", "other")
_PART_RE = re.compile(r"\{(\w+)\}")


class Stop(Exception):
    """memfor does not do it, and the command ends with `code`. `situation` names the
    sentence in _TOLD, `parts` fill it."""

    code = 125

    #: The last line instead of "Nothing was changed.", where that is not true.
    ending = None

    def __init__(self, situation, **parts):
        super().__init__(situation)
        self.situation, self.parts = situation, parts

    def __str__(self):
        said = told(self.situation, **self.parts)
        if self.ending is None:
            return said
        return said.replace(_indented(_NOTHING),
                            _indented("\n" + self.ending) if self.ending else "")


def short(path):
    """A folder as a person writes it: `~` for the home folder."""
    home = os.path.expanduser("~")
    return "~" + path[len(home):] if (path + os.sep).startswith(home + os.sep) else path


def line(name, **parts):
    """One line of _LINES, ready to be typed in any terminal; no password in it. A word
    that is empty has no place in it."""
    parts = {k: say.without_login(v) if k in _ADDRESSES else v for k, v in parts.items()}
    words = [_PART_RE.sub(lambda m: str(parts[m.group(1)]), word) for word in _LINES[name]]
    return say.suggest([word for word in words if word])


def _filled(text, parts):
    """The text with its parts and lines. A list is written out, a folder is short."""
    def fill(match):
        name = match.group(1)
        if name in _LINES and name not in parts:
            return line(name, **parts)
        value = parts[name]
        if name in _OURS:
            return value
        if name in _ADDRESSES:
            value = say.without_login(value)
        if isinstance(value, (list, tuple)):
            return ", ".join(say.shown(v) for v in value)
        return say.shown(short(str(value)))

    return _PART_RE.sub(fill, text)


def row(kind, **parts):
    """One row of the question "do it?"."""
    return "  - " + _filled(_ROWS[kind], parts)


def told(situation, **parts):
    """The sentence, ready to be printed. A part that is missing raises KeyError here,
    never a sentence with a hole.
    """
    text = re.sub(r"\[([^|\]]*)\|([^\]]*)\]",
                  lambda m: m.group(1 if parts["n"] == 1 else 2), _TOLD[situation])
    return "memfor: " + _indented(_filled(text, parts))


def _indented(text):
    return text.replace("\n", "\n      ")


_EXPORTS = [
    "HELP",
    "Stop",
    "short",
    "line",
    "row",
    "told",
]

__all__ = list(_EXPORTS)
