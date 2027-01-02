"""agentware_lib.core.saystart — the sentences about team, harness and memory (layer: core).

Owns: why a command, a session or a start does not go on (refused(), the table
_REFUSED, and asked_for() and locked_to(), two of its parts); the start line of a chat
(start_line, notes_line, REASONS) and what else is told (told); and retyped(), which
changes one word of the line that was typed.
Does NOT own: which answer is true (the caller names it; core.startrecord.Refused
carries the parts until the sentence is printed); the answers after a save
(agentware_lib.core.say); the quoting of a line (agentware_lib.core.typedline); and the
words that memfor keeps for itself (agentware_lib.core.teamname).
Layer deps: core -> core only (say).
Fan-in: 0 (modules that import this; see catalog/modules.json depended_on_by; regen: python3 tests/_manifest_gen.py --write).

One situation has one wording, in one table. A refusal says what is wrong, gives the
line that puts it right, and ends with what did not happen. That line is the one the
person typed, with only the wrong word changed.

For a person with one memory no sentence holds the word "team": they have never heard
of one. And inside a session no sentence names another team than the word just typed.
"""

import os
import re

import agentware_lib.core.say as say

HARNESSES = {"claude": "Claude Code", "codex": "Codex"}

#: What a command does, and so how its refusal ends.
#: ASK is the hook that stops a prompt, TOOL the one that stops a tool.
START, RUN, READ, SAVE, ASK, TOOL = "start", "run", "read", "save", "ask", "tool"
HALF = "half"  # refused after it has written something
HALF_DONE = "The rest of this command was not done."
WOULD = "would"  # nobody has asked for it: a status says what a start would answer
SETUP = "setup"
_ENDS = {START: "Nothing was started.", RUN: "Nothing was started.",
         READ: "Nothing was read.", SAVE: "Nothing was saved.",
         ASK: "The model was not asked.", TOOL: "The tool did not run.",
         SETUP: "Nothing was changed.", HALF: HALF_DONE, WOULD: ""}

#: Lines that do not come from what was typed. `{value}` is one value of the part.
_LINES = {
    "setup": ("memfor", "setup"),
    "setup_yes": ("memfor", "setup", "--yes", "--me", "HANDLE"),
    "setup_harness": ("memfor", "setup", "harness", "{value}"),
    "setup_repo": ("memfor", "setup", "repo", "NAME", "FOLDER"),
    "enter": ("memfor", "setup", "repo", "NAME", "{root}"),
    "moved_repo": ("memfor", "setup", "repo", "{repository}", "NEW-FOLDER"),
    "known_repo": ("memfor", "setup", "repo", "{repository}", "{path}"),
    "moved_old": ("agentware", "config", "{option}", "NEW-FOLDER"),
    "moved_name": ("export", "{name}=NEW-FOLDER"),
    "create": ("agentware", "team", "create", "{value}"),
    "own_id": ("agentware", "team", "register", "{copy}", "--new-id"),
    "pull": ("agentware", "kb-git", "pull"),
    "start": ("memfor",),
    "start_team": ("memfor", "--team", "{team}"),
    "history": ("git", "-C", "{path}", "log", "--", "teams/{team}"),
    "unlock": ("agentware", "memory", "unlock"),
    "free_skill": ("agentware", "skill", "sync", "--uninstall", "{word}"),
    "git_init": ("git", "init"),
    "setup_codex": ("memfor", "setup", "harness", "codex"),
    "own_history": ("git", "-C", "{memory}", "log", "-p", "--", "NOTE.md"),
    "status": ("memfor", "status"),
    "tmux": ("tmux", "set-environment", "-gu", "MEMFOR_START"),
}

_EDITOR = ("In an editor: close it completely and open it again from the Dock or the "
           "start menu.")
_MOVED = "On a drive that is not connected? Then connect it.\nIf it moved:  "
_AGAIN = "Close this chat and start again:  {again}"
_TYPED = "typed"  # a row whose line is the typed one, with the options in its part
_WORDS = "words"  # a row whose line is its part: all the words of it

#: situation: (sentence, rows, what stands below them). A row is (label, line, part):
#: one line for each value of the part, and none without a value. In a sentence a
#: word in braces is a part or a line; `{by}` names the variable that said it,
#: `{again}` is the line that opens this memory anew, `{another}` "another team", or
#: "another memory" for a person who is alone. None below: the sentence says itself
#: what did not happen (`{nothing}`), and nothing is put behind it.
_REFUSED = {
    # --- the team
    "no team": ('there is no team "{word}" on this computer{by}.', (
        ("Did you mean:", _TYPED, "near"), ("Your teams:", "", "teams"),
        ("New team:", "create", "new"), ("Made elsewhere:", "pull", "elsewhere")), ""),
    "which team": ("you have {n} teams. Say which one:", (("", _TYPED, "each"),), ""),
    "which team there": ('you have {n} teams in "{repository}". Say which one:',
                         (("", _TYPED, "each"),), ""),
    "no team there": ('none of your teams is in "{repository}"{by}.',
                      (("Your teams:", "", "teams"),), ""),
    "where to save": ("you have {n} teams. Say where this goes:",
                      (("", _TYPED, "each"),), ""),
    "one name twice": ('you have {n} teams called "{word}"{by}. Say which one:',
                       (("", _TYPED, "each"),), ""),
    "default gone": ("your default is not among your teams any more. Say which one:",
                     (("", _TYPED, "each"),), ""),
    "two answers": ("{one} says {first}, {other} says {second}. Say it once:",
                    (("", _TYPED, "ways"),), ""),
    # --- the harness
    "harness not set up": ("{harness} is not set up for memfor{by}.", (
        ("Set it up:", "setup_harness", "word"), ("Or start:", _TYPED, "near")), ""),
    "no harness": ('there is no harness "{word}"{by}.', (
        ("Did you mean:", _TYPED, "near"), ("You can say:", _TYPED, "each")), ""),
    "program gone": (
        "{harness} is set up, but the program is not at {path} any more.",
        (("Look for it again:", "setup_harness", "word"),), ""),
    "which harness": ("you have {n} harnesses. Say which one:", (("", _TYPED, "each"),),
                      ""),
    "no harness yet": ("no harness is set up for memfor.",
                       (("Set it up:", "setup_harness", "harnesses"),), ""),
    # --- the words of the line
    "no name": ("{option} needs a name.", (), ""),
    "no args file": ("--args-file needs a file.", (), ""),
    "two args files": ("--args-file can stand only once in a line.", (), ""),
    "args file": ("{path} cannot be used for --args-file: {reason}.\nNothing in it was "
                  "changed. It has to be a file memfor-args-NAME.json in the folder for "
                  "temporary files, with a list of texts in JSON.", (), ""),
    "text through cmd": (
        "agentware {word} takes its words from a file here. PowerShell and cmd can cut or "
        "change a text on its way to memfor, and nobody would see it.\nWrite the words behind "
        "{word} into a file memfor-args-NAME.json in the folder for temporary files, as one "
        "list of texts in JSON and in UTF-8.", (("Then type:", _WORDS, "way"),),
        "A chat that may write no file cannot save a note on Windows yet. It tells the person "
        "what the note was to hold."),
    "no option": ("there is no option {option}.", (
        ("Did you mean:", _WORDS, "meant"), ("For the harness:", _WORDS, "passed_on")), ""),
    "no word": ('there is no command "{word}".', (
        ("The folder:", _WORDS, "as_folder"), ("The team:", _WORDS, "as_team"),
        ("The harness:", _WORDS, "as_harness"), ("Did you mean:", _WORDS, "meant")), ""),
    "nothing of this name": (
        'there is no command, no team and no folder "{word}". A folder is written with '
        "a slash, for example shop/.", (), ""),
    "not a sentence": (
        "the words after memfor are a folder or a command; you talk in the chat.", (
            ("Open this folder:", _WORDS, "open"),
            ("With a first message:", _WORDS, "message")), ""),
    "team or folder": ('"{word}" is the name of a team, and it can be a folder.', (
        ("The team:", _WORDS, "as_team"), ("The folder:", _WORDS, "as_folder")), ""),
    "is set elsewhere": ('"{word}" is no command.', (("This does it:", _WORDS, "does"),),
                         ""),
    "not yet": ("{word} comes with a later version.", (), ""),
    "no role": ('there is no role "{word}".', (("You can say:", _TYPED, "each"),), ""),
    "plan outside": ('"{word}" is no name of a plan: it leads out of the folder of the '
                     "plans.", (), ""),
    "no folder": ("there is no folder {path}.",
                  (("With a first message:", _WORDS, "message"),), ""),
    # --- what a start needs
    "no jq": ("memfor needs the program jq, and it is not on the PATH.",
              (("Install it:", _WORDS, "install"),), ""),
    "project elsewhere": ("{path} belongs to {another}. A chat of {team} cannot work "
                          "there.", (), ""),
    "sign in a path": (
        "on a Mac Codex cannot work in a folder with the sign {sign} in its path: {path}\n"
        "Give the folder another name.", (), ""),
    "too many names": (
        "Codex cannot open here. Another memory is on this computer, and to keep it closed "
        "Codex needs a list of all that is open. That list is too long for it: {n} of the names "
        "lie directly in {path}.\nPut most of them into one folder there, and start again. "
        "Claude Code needs no such list.", (), ""),
    "no record": ("the record of this start cannot be written: {reason}.", (), ""),
    "not opened": ("{harness} could not be opened: {reason}.", (), ""),
    # --- the repository, the folder, the files
    "no repository": ('there is no repository "{word}" on this computer{by}.', (
        ("Did you mean:", _TYPED, "near"), ("Your repositories:", "", "repositories"),
        ("Add one:", "setup_repo", "add")), ""),
    "which repository": ("you have {n} repositories. Say which one:",
                         (("", _TYPED, "each"),), ""),
    "repository gone": ('the repository "{repository}" is not at {path}. ' + _MOVED
                        + "{moved_repo}", (), ""),
    "memory gone": ("your memory {repository} is not at {path}. " + _MOVED
                    + "{moved_repo}", (), ""),
    "old memory gone": ("your memory is not at {path}. " + _MOVED + "{moved_old}",
                        (), ""),
    "old name wrong": ("there is no memory at {path}{by}. " + _MOVED + "{moved_name}", (), ""),
    "team gone": ("no folder in {path} carries the id of {team} any more. Somebody may "
                  "have taken it out. This says who:\n{history}", (), ""),
    "none of its teams": ("no folder in {path} carries the id of {team} any more. Does another "
                          "memory lie there now, for example since a drive was connected or taken "
                          "away? To use the one that lies there:\n{known_repo}\nOr has somebody "
                          "taken {team} out? This says who:\n{history}", (), ""),
    "one id twice": ("these folders have the same id:\n{folders}\n{copy} is the copy? "
                     "This gives it an id of its own:\n{own_id}", (), ""),
    "folder removed": ("the folder in which this terminal stands has been removed. Go to another "
                       "one with cd, and type the line again.", (), ""),
    "file unreadable": ("{path} cannot be read: {reason}.", (), ""),
    "file unreadable, several": (
        "{path} cannot be read: {reason}. Other repositories go on working.", (), ""),
    "settings unreadable": ("{path} cannot be read: {reason}.\nPut it right in an editor. "
                            "Until then memfor changes nothing in it.", (), ""),
    "newer settings": ("{path} was made by a newer memfor. Update this one.", (), ""),
    "nothing set up": ("nothing is set up on this computer yet.\nType:  {setup}", (), ""),
    "nothing set up, no terminal": (
        "nothing is set up on this computer yet.\n"
        "Type:  {setup}          (without a terminal:  {setup_yes})", (), ""),
    "set up already": (
        "your memory is set up, at {path}. This chat was not opened with memfor, so it has "
        "none.", (("In a terminal:", _WORDS, "opens"),), ""),
    "set up already, several": (
        "{n} memories are set up on this computer. This chat was not opened with memfor, so it "
        "has none.", (("In a terminal:", _WORDS, "opens"),), ""),
    "not entered": ("the memory at {path} is not entered on this computer{by}.\n"
                    "Enter it:  {enter}", (), ""),
    "flat": ("your memory at {path} is of the old kind. It goes on working as today.\n"
             "memfor cannot open it yet. Moving it comes with a later version.", (), ""),
    "moved": ("this memory was moved to {path}. Close this chat and start:  {start}",
              (), ""),
    "moved, several": (
        "this memory was moved to {path}. Close this chat and start:  {start_team}",
        (), ""),
    # --- inside a session: no other team is named, only the word that was typed
    "locked": ("this session is locked to {lock}.\nYou asked for {asked}. Open a new "
               "terminal and type this line there:", (("  ", _TYPED, "elsewhere"),), ""),
    "variable inside": (
        "{name}={value} is set inside this session, but the session belongs to {team}.\n"
        "It was probably set in ~/.zshenv or a project file. Remove it there and open "
        "the chat again.", (), ""),
    "ended": ("this terminal was opened by a session that has ended.",
              (("Say which team you mean:", _TYPED, "near"),),
              "Or open a new terminal.\n" + _EDITOR),
    "elsewhere": (
        "this terminal belongs to another session that is still open, or to a job it "
        "left behind.\nOpen a new terminal.\n" + _EDITOR + "\nIn tmux: close this window, "
        "type  {tmux}  and open a new window.", (), ""),
    "lost start": ("this chat has lost its start record. Close it and start again:  "
                   "{again}", (), ""),
    "newer record": ("the start record of this session was made by a newer memfor. "
                     + _AGAIN, (), ""),
    "bad value": ("{field} holds a sign that cannot be seen, for example a line break: "
                  "{value}\nGive it another name.", (), ""),
    "id gone": ("the folder of {team} at {path} does not carry the id of {team} any "
                "more.\n" + _AGAIN, (), ""),
    "other chat": ("this chat ({chat}) belongs to {another}.\nClose it. Go on with it in "
                   "a terminal of that {kind}.", (), ""),
    "chat not noted": ("memfor cannot note that this chat ({chat}) belongs to {team}: "
                       "{reason}.", (), ""),
    "no hook": ("the hook of memfor did not run in this chat. {nothing} Open it with "
                "memfor, not with {program}.", (), None),
    "no hook, run": ("the hook of memfor did not run in Claude Code. No task was "
                     "started.\nLook for \"disableAllHooks\" in your settings, or ask who "
                     "manages this computer.", (), None),
    "no hook, run ends": ("the hook of memfor did not run in Claude Code. The run ends after "
                          "this step. No note of it was saved.\nLook for \"disableAllHooks\" in your settings, or ask "
                          "who manages this computer.", (), None),
    "other engine": ("this command belongs to another copy of memfor. This session uses "
                     "the one in {engine}.", (), ""),
    "other memory": ("{path} belongs to {another}. This session is locked to {team}.",
                     (), ""),
    "outside my memory": ("{path} is not in the memory of this session, {memory}.", (), ""),
    "unknown chat": ("memfor does not know to which {kind} this chat ({chat}) belongs.\n"
                     + _AGAIN, (), ""),
    # --- what the gate stops before a tool runs
    "gate broken": ("the check of memfor before this step has failed: {reason}.", (), ""),
    "above a memory": (
        "{path} also holds notes of {another}, and this session is locked to {team}. Name "
        "the folder that you mean. Your notes are in {memory}.", (), ""),
    "history of all": (
        "git keeps the notes of every team there in one history, and this session is "
        "locked to {team}. Name the files that you mean, for example:  {own_history}",
        (), ""),
    "chats of all": (
        "{path} is not known as a chat of {team}. This session is locked to {team}.",
        (), ""),
    "file of memfor": (
        "{path} belongs to memfor itself, and the lock of this session hangs on it. What "
        "it says is told by:  {status}", (), ""),
    "program outside": (
        "{word} starts a program that does not belong to this session. If you need it, "
        "type the line in a terminal of your own.", (), ""),
    "settings inside": (
        "`{word}` changes the settings of this computer, and a session cannot do that.\n"
        "Type the line in a terminal of your own.", (), ""),
    "network path": (
        "{path} is a network path to this same computer. Take the ordinary path.", (), ""),
    # --- words for the harness that a start does not pass on
    "word not passed on": ("{word} does not go to {harness}: {reason}.", (), ""),
    "chat of nobody": ("memfor cannot see to which {kind} the chat of \"{word}\" belongs.",
                       (("Go on with a chat by its number:", _WORDS, "way"),), ""),
    # --- the skills of a team
    "skill taken": (
        'the skill "{word}" was not taken over: a skill of {another} on this computer has '
        "this name. Until memfor can keep two apart, a name belongs to one {kind}: give "
        "this skill another name.", (), None),
    "skill unclear": (
        'the skill "{word}" was not taken over: one of this name is approved here from '
        "before skills belonged to a team, and its text is not the one in this memory. If it is "
        "yours, type:  {free_skill}  and approve it again.", (), None),
    "no member": ("you are no longer a member of {team}. Ask who has changed the member "
                  "list.", (), ""),
    "memory locked": ("{team} is locked by {who} ({computer}) since {since}: \"{why}\".\n"
                      "{nothing} This memfor is too old to end it. Update it, then a person can "
                      "type in a terminal:  {unlock}", (), None),
}
#: Here the suggestion stands behind the sentence, not below it.
_ONE_LINE = ("no harness",)

_PART_RE = re.compile(r"\{(\w+)\}")


def _ours(line):
    """How many words from the left are ours to change: those before `--`, which belong
    to the harness. In a line of agentware only those before the command: behind it
    `--repo` is a folder (`fanout`), and `--team` only sorts what `recall` finds.
    """
    end = line.index("--") if "--" in line else len(line)
    if _own("agentware", line) != line[0]:
        return end
    at = 1
    while at < end and line[at].startswith("-"):
        at += 1 if "=" in line[at] else 2
    return min(at, end)


def retyped(line, change):
    """The words of `line` with other values for the options in `change`.

    None takes an option out. One that was not typed goes in front of the other
    words, where both programs take it, and behind the plan of ./agentware.sh. Words that are not ours stay (_ours).
    """
    line = list(line)
    end = _ours(line)
    words, left, place = [line[0]], dict(change), {}
    rest = iter(line[1:end])
    for word in rest:
        option, is_, _value = word.partition("=")
        if option not in change:
            words.append(word)
            continue
        if not is_:
            next(rest, None)
        if option in left:
            place[option] = len(words)
            words += [option, left.pop(option)]
        # typed once more: the last one would count, so only one may stay
    for option in place:
        if change[option] is None:
            words[place[option]] = None
    front = [w for option, value in left.items() if value is not None
             for w in (option, value)]
    at = 2 if os.path.basename(line[0]) == "agentware.sh" else 1    # the plan stands first
    return [w for w in words[:at] + front + words[at:] if w is not None] + line[end:]


def _own(name, line):
    """Our program `name` as it was called just now, else its name for the full path."""
    called = re.sub(r"\.(cmd|exe|py)$", "", os.path.basename(line[0]))
    return line[0] if called == name else name


def _suggest(words, line, elsewhere=False):
    words = list(words)
    if not elsewhere:
        words[0] = _own(words[0], line)
        return say.suggest(words, elsewhere=words[0] != line[0])
    words[0] = next((p for p in say.PROGRAMS if _own(p, line) == line[0]), words[0])
    return say.suggest(words)


def _values(value):
    if value is None:
        return []
    return list(value) if isinstance(value, (list, tuple)) else [value]


def _rows(rows, line, parts):
    """[(label, the lines)] of the rows that have something to say."""
    out = []
    for label, kind, part in rows:
        values = _values(parts.get(part))
        if kind == _TYPED:
            lines = [_suggest(retyped(line, v), line, part == "elsewhere") for v in values]
            if part == "ways":
                lines = ["    or    ".join(lines)] if lines else []
        elif kind == _WORDS:
            lines = [_suggest(value, line) for value in values]
        elif kind:
            lines = [_line(kind, line, dict(parts, value=v)) for v in values]
        else:
            lines = [", ".join(say.shown(v) for v in values)] if values else []
        if lines:
            out.append((label, lines))
    return out


def _line(name, line, parts):
    return _suggest([_PART_RE.sub(lambda m: str(parts[m.group(1)]), w)
                     for w in _LINES[name]], line)


def asked_for(words, alone=False):
    """`team "ops", Codex`: words that somebody has typed, as M7 repeats them."""
    out = []
    for kind, word in words.items():
        known = HARNESSES.get(word) if kind == "harness" else None
        before = {"team": "" if alone else "team ", "repo": "repository "}.get(
            kind, kind + " ")
        out.append(known or '%s"%s"' % (before, word))
    return ", ".join(out)


def locked_to(team, harness=None):
    """`ops, Claude Code`: what a session is locked to."""
    return ", ".join(filter(None, (team, HARNESSES.get(harness, harness))))


def refused(situation, command, line=("memfor",), alone=False, **parts):
    """The refusal, ready to be printed to the error output.

    `command` is START, RUN, READ, SAVE, ASK, TOOL or SETUP; `line` the words as they were typed, the
    program first, as it was called. A part that the sentence needs and nobody gave
    raises KeyError here, never a sentence with a hole; a row without a value is left
    out. `by` is the name of the variable that said the wrong word. `alone`: a person
    with one memory, who never reads the word "team".
    """
    text, rows, below = _REFUSED[situation]
    kind = "memory" if alone else "team"
    parts.update(by=" (%s)" % parts["by"] if parts.get("by") else "",
                 nothing=_ENDS[command], kind=kind, another="another " + kind)

    said = _filled(text, line, parts, alone)
    found = _rows(rows, line, parts)
    if situation in _ONE_LINE:
        said += "".join(" %s  %s" % (label, "  or  ".join(lines))
                        for label, lines in found[:1])
        found = []
    wide = max([len(label) for label, _ in found] or [0])
    for label, lines in found:
        first = label.ljust(wide) + "  " if label.strip() else label
        said += "".join("\n%s%s" % (first if i == 0 else " " * len(first), one)
                        for i, one in enumerate(lines))
    if below is not None:
        said += "".join("\n" + more for more in (below, _ENDS[command]) if more)
    return _printed(said)


def _filled(text, line, parts, alone=False):
    """The sentence with its parts and lines."""
    def fill(match):
        name = match.group(1)
        if name == "again":
            name = "start_team" if parts.get("team") and not alone else "start"
        if name in _LINES:
            return _line(name, line, parts)
        if name == "folders":
            return "\n".join("  " + say.shown(f) for f in parts[name])
        return say.shown(parts[name])

    return _PART_RE.sub(fill, text)


def _printed(said):
    return "memfor: " + said.replace("\n", "\n      ")


# --- the start line --------------------------------------------------------------
#: Why this team: said in the start line, only if there are several memories.
REASONS = {"typed": "you typed it", "default": "your default", "variable": "{by}",
           "chat": "same as this session", "project": "set for {project}"}


def start_line(project, harness, team=None, why=None, **parts):
    """M1. `team` and `why` only if there are several memories; `project` is a folder."""
    name = os.path.basename(re.sub(r"[/\\]+$", "", project)) if project else ""
    said = "memfor: %s, %s" % (say.shown(name) or "no project", HARNESSES[harness])
    if team:
        said += ", team %s" % say.shown(team)
        if why in REASONS:
            said += " (%s)" % say.shown(REASONS[why].format(**parts))
    return said + "."


_FOR_A_WALL = (
    "For a wall, put this into the settings of Claude Code ({path}) and start again:\n"
    '  "sandbox": {"enabled": true, "allowUnsandboxedCommands": false}\n'
    "Then ssh, docker, gh and database programs may fail.")

#: What is no refusal: said below the start line, or by a status.
_TOLD = {
    # Once for each project, because Codex may change nothing in such a folder.
    "no git": "Codex cannot change files here because this folder has no git.\n"
              "To allow it:  {git_init}",
    "Codex asks": "Codex will ask before each save. To stop that:  {setup_codex}",
    "lock missing": "since this chat was opened, another memory has come to this computer. "
                    "This chat is not locked to {team} yet. " + _AGAIN,
    "lock missing, run": "since this step of the run began, another memory has come to this "
                         "computer. The next step is locked to {team}.",
    # --- a chat that memfor did not open, once, where somebody has typed `memfor setup`
    "old start": "old start. Notes go to {memory}. New start:  {line}",
    "old start, not entered": "old start. Notes go to {memory}. memfor cannot open this "
                              "memory yet.",
    # --- memfor status
    "no chat": "this terminal belongs to no chat. {line} opens the one above.",
    "no chat, no start": "this terminal belongs to no chat, and none can be opened here "
                         "yet.",
    "place": "notes go to {memory}, written by {me}.",
    "place, nobody": "notes go to {memory}.",
    "place, several": 'notes go to {memory}, written by {me}, repository "{repository}".',
    "wall": "other memories are closed to {chat} by a wall.",
    "guard, shell": "other memories are closed to {chat} by a guard only: the file tools "
                    "cannot open their notes, but a command that hides the name can still read "
                    "them. " + _FOR_A_WALL,
    "guard, reason": "other memories are closed to {chat} by a guard only: the file tools "
                     "cannot open their notes, but a command that hides the name may still read "
                     "them. The sandbox of Claude Code is on, and {reason}.",
    "guard, Windows": "other memories are closed to {chat} by a guard only, not by "
                      "Windows: not in this version.",
    "guard, Codex on Windows": "other memories are closed to {chat} by a guard only: Codex "
                               "has no sandbox here that can close a folder for reading. "
                               "The folder of memfor itself is not protected either.",
    "guard, own sandbox": "other memories are closed to {chat} by a guard only, because "
                          "you have chosen a sandbox of your own for Codex. The folder of "
                          "memfor itself is not protected either.",
    "guard, reviewer": "other memories are closed to {chat} by a guard only: your Codex is set "
                       "to let another model approve commands that leave its sandbox "
                       "(approvals_reviewer).",
    "guard, run": "other memories are closed to {chat} by a guard only: a run works without "
                  "questions, and the folder of memfor itself is open to it.",
    "guard, unknown": "other memories are closed to {chat} by a guard only.",
}


def told(situation, **parts):
    """One sentence of _TOLD, ready to be printed."""
    return _printed(_filled(_TOLD[situation], ("memfor",), parts))


def notes_line(team=None):
    """M2, said by our hook only: so the hook runs, and the notes go there."""
    return "memfor: notes go to %s." % (say.shown(team) if team else "your memory")


_EXPORTS = [
    "HARNESSES",
    "START",
    "RUN",
    "READ",
    "SAVE",
    "ASK",
    "TOOL",
    "SETUP",
    "REASONS",
    "told",
    "retyped",
    "asked_for",
    "locked_to",
    "refused",
    "start_line",
    "notes_line",
]

__all__ = list(_EXPORTS)
