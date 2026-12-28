"""agentware_lib.core.saystart — the sentences about team, harness and memory (layer: core).

Owns: the refusals of a command that cannot say which memory it means (refused(),
the table _REFUSED); the start line of a chat (start_line, notes_line, REASONS);
retyped(), which changes one word of the line that was typed; and the words that
memfor keeps for itself (RESERVED, may_be_called).
Does NOT own: which answer is true (agentware_lib.core.config.whichteam); the
answers after a save, and the quoting of a line (agentware_lib.core.say).
Layer deps: core -> core only (notenames, say).
Fan-in: 0 (modules that import this; see catalog/modules.json depended_on_by; regen: python3 tests/_manifest_gen.py --write).

One situation has one wording, in one table. A refusal says what is wrong, gives the
line that puts it right, and ends with what did not happen. That line is the one the
person typed, with only the wrong word changed.
"""

import os
import re

import agentware_lib.core.notenames as notenames
import agentware_lib.core.say as say

#: Words that memfor keeps for itself: the parser, the help and the check of a new
#: team name read this one list.
RESERVED = ("status", "setup", "loop", "resume", "settings", "approve", "doctor",
            "update", "uninstall", "version", "help")

HARNESSES = {"claude": "Claude Code", "codex": "Codex"}

#: What a command does, and so how its refusal ends.
START, RUN, READ, SAVE = "start", "run", "read", "save"
_ENDS = {START: "Nothing was started.", RUN: "Nothing was started.",
         READ: "Nothing was read.", SAVE: "Nothing was saved."}

#: Lines that do not come from what was typed. `{value}` is one value of the part.
_LINES = {
    "setup": ("memfor", "setup"),
    "setup_yes": ("memfor", "setup", "--yes", "--me", "HANDLE"),
    "setup_harness": ("memfor", "setup", "harness", "{value}"),
    "setup_repo": ("memfor", "setup", "repo", "NAME", "FOLDER"),
    "enter": ("memfor", "setup", "repo", "NAME", "{root}"),
    "moved_repo": ("memfor", "setup", "repo", "{repository}", "NEW-FOLDER"),
    "moved_flat": ("agentware", "config", "--set-knowledge-dir", "NEW-FOLDER"),
    "create": ("agentware", "team", "create", "{value}"),
    "own_id": ("agentware", "team", "register", "{copy}", "--new-id"),
    "pull": ("agentware", "kb-git", "pull"),
    "start": ("memfor",),
    "start_team": ("memfor", "--team", "{team}"),
    "history": ("git", "-C", "{path}", "log", "--", "teams/{team}"),
    "tmux": ("tmux", "set-environment", "-gu", "MEMFOR_START"),
}

_EDITOR = ("In an editor: close it completely and open it again from the Dock or the "
           "start menu.")
_MOVED = "Moved? On a drive that is not connected?\nIf it moved:  "
_TYPED = "typed"  # a row whose line is the typed one, with the options in its part

#: situation: (sentence, rows, what stands below them). A row is (label, line, part):
#: one line for each value of the part, and none without a value. In a sentence a
#: word in braces is a part or a line; `{by}` names the variable that said it.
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
    "old memory gone": ("your memory is not at {path}. " + _MOVED + "{moved_flat}",
                        (), ""),
    "old name wrong": ("there is no memory at {path}{by}.\nMoved? On a drive that is not "
                       "connected? If it moved, put the new folder there.", (), ""),
    "team gone": ("no folder in {path} carries the id of {team} any more. Somebody may "
                  "have taken it out. This says who:\n{history}", (), ""),
    "one id twice": ("these folders have the same id:\n{folders}\n{copy} is the copy? "
                     "This gives it an id of its own:\n{own_id}", (), ""),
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
        "{name}={value} is set inside this session, but the session belongs to {lock}.\n"
        "It was probably set in ~/.zshenv or a project file. Remove it there and open "
        "the chat again.", (), ""),
    "ended": ("this terminal was opened by a session that has ended.",
              (("Say which team you mean:", _TYPED, "near"),),
              "Or open a new terminal.\n" + _EDITOR),
    "elsewhere": (
        "this terminal belongs to another session that is still open, or to a job it "
        "left behind.\nOpen a new terminal.\n" + _EDITOR + "\nIn tmux: close this window, "
        "type  {tmux}  and open a new window.", (), ""),
}
#: Here the suggestion stands behind the sentence, not below it.
_ONE_LINE = ("no harness",)

_PART_RE = re.compile(r"\{(\w+)\}")


def retyped(line, change):
    """The words of `line` with other values for the options in `change`.

    None takes an option out. One that was not typed goes in front of the other
    words, where both programs take it. Behind `--` nothing is touched: these words
    belong to the harness.
    """
    line = list(line)
    end = line.index("--") if "--" in line else len(line)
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
    return [w for w in words[:1] + front + words[1:] if w is not None] + line[end:]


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


def refused(situation, command, line=("memfor",), **parts):
    """The refusal, ready to be printed to the error output.

    `command` is START, RUN, READ or SAVE; `line` the words as they were typed, the
    program first, as it was called. A part that the sentence needs and nobody gave
    raises KeyError here, never a sentence with a hole; a row without a value is left
    out. `by` is the name of the variable that said the wrong word.
    """
    text, rows, below = _REFUSED[situation]
    parts["by"] = " (%s)" % parts["by"] if parts.get("by") else ""

    def fill(match):
        name = match.group(1)
        if name in _LINES:
            return _line(name, line, parts)
        if name == "folders":
            return "\n".join("  " + say.shown(f) for f in parts[name])
        return say.shown(parts[name])

    said = _PART_RE.sub(fill, text)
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
    for more in (below, _ENDS[command]):
        said += "\n" + more if more else ""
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


def notes_line(team=None):
    """M2, said by our hook only: so the hook runs, and the notes go there."""
    return "memfor: notes go to %s." % (say.shown(team) if team else "your memory")


# --- names -------------------------------------------------------------------------
def may_be_called(word):
    """True if a new team can have this name: one word that no command, no option and
    no folder can be mistaken for, on every system."""
    return (re.match(r"[a-z][a-z0-9-]{0,39}\Z", word) is not None
            and word not in RESERVED and notenames.bad_name(word) is None)


_EXPORTS = [
    "RESERVED",
    "HARNESSES",
    "START",
    "RUN",
    "READ",
    "SAVE",
    "REASONS",
    "retyped",
    "refused",
    "start_line",
    "notes_line",
    "may_be_called",
]

__all__ = list(_EXPORTS)
