"""agentware_lib.ops.metrics.usagenotes — which notes and skills were used (layer: ops).

Owns: looker(), which says of one action which notes its answer showed, which it opened
and which skills it used; what counts as opening a note or a skill, with the Read tool or
with a shell command; how a command is cut into its pieces; SHIPPED, the names of the
skills of memfor; memory() and skills(), which add it up for one day.
Does NOT own: the walk through the logs and which chat is a review (the sibling
usagechats); what an action is, whether it failed and which answer is that of a search
(the sibling usagefailures); the index and the clock of the PC (the caller gives both);
the searches and the saved notes that the counter knows (the siblings usagecount and
usageday).
Layer deps: the sibling usagechats, same layer; nothing upward.
Fan-in: 4 (modules that import this; see catalog/modules.json depended_on_by; regen: python3 tests/_manifest_gen.py --write).

It only reads. The paths of notes stay in the memory of the process: memory() gives
numbers only, and skills() names no skill that memfor does not ship.

EVERY NUMBER IS A LOWER BOUND. `for f in ...; do cat $f` or an unusual command is not
seen. An agent opens notes with shell commands and hardly ever with the Read tool.
"""

import collections
import re

import agentware_lib.ops.metrics.usagechats as usagechats

#: A skill that memfor does not ship. Its name may be private.
OWN = "own"
_OURS = "memfor:"

#: The skills that memfor ships, written down. The folder of a checkout is no list of them:
#: a person can keep an own skill in it.
SHIPPED = frozenset((
    "backend-verification", "ci-cd-security-audit", "dependency-supply-chain-audit",
    "env-doctor", "frontend-design", "git-commit-pr-workflow", "interview",
    "knowledge-base", "modular-development", "onboarding", "safe-migration", "sast-audit",
    "secure-by-design", "self-improvement", "skill-creator", "skill-vetter",
    "systematic-debugging", "test-authoring", "threat-modeling", "ui-verification"))

#: They stand in the index too, but skills are counted by themselves.
_NO_NOTES = ("skills/", "skills-proposed/")

#: Who sees less than this many lines from the first one on did not read the skill.
WHOLE = 50
_ALL = float("inf")

#: The beginning of a text inside a command, `cat > x <<'END'`; not the `<<<` of a word.
_INNER_TEXT = re.compile(r"(?<!<)<<-?\s*(['\"]?)(\w+)\1")
#: What stands in quotes, a comment, a sign behind a backslash, and what ends a piece.
_SIGNS = re.compile(r"""(?P<quoted>'[^']*'|"(?:\\.|[^"\\])*")|(?P<comment>(?<!\S)\#[^\n]*)"""
                    r"""|\\.|(?P<end>&&|\|\||[;\n|])""", re.S)
_READS = re.compile(r"(?:^|[(\s])(?:cat|sed -n|head|tail|less|grep|rg|awk|Get-Content)\b")
_WRITES = re.compile(r">|(?:^|[(\s])(?:tee|mv|cp|rm|sed -i|Set-Content|Add-Content|Out-File"
                     r"|Remove-Item|Move-Item|Copy-Item)\b")
#: Sending to nowhere, or errors to where the answer goes, writes nothing.
_NOWHERE = re.compile(r">>?&?\s*(?:/dev/null|\$null|NUL\b)|>&\d")
_WORD = re.compile(r"[\w./-]+")

_SHOWS_ALL = re.compile(r"\s*(?:cat|Get-Content)\s"
                        r"(?!.*\s-(?:TotalCount|Head|First|Tail|Last)\b)", re.S)
_SHOWS_FIRST = re.compile(r"""\s*(?:sed -n ['"]?1,(\d+)p|head -(?:n ?)?(\d+)\b)""")

#: `shown` and `opened` are sets of paths as in the index, `skills` one of names.
Used = collections.namedtuple("Used", "shown opened skills")
#: `piped`: it gets what the piece before it gives. `bare` is `text` without its quotes.
_Piece = collections.namedtuple("_Piece", "piped text bare")


# --- a shell command ---------------------------------------------------------
def _without_inner_texts(command):
    """The command without the texts written in it: a `cat` in there is not carried out."""
    lines = command.split("\n")
    last = {line.strip(): number for number, line in enumerate(lines)}
    kept, end = [], None
    for number, line in enumerate(lines):
        if end is not None:
            end = None if line.strip() == end else end
            continue
        kept.append(line)
        begin = _INNER_TEXT.search(line)
        if begin and last.get(begin[2], -1) > number:
            end = begin[2]
    return "\n".join(kept)


def _pieces(command):
    """The pieces between `&&`, `||`, `;`, `|` and line ends that do not stand in quotes."""
    command = _without_inner_texts(command)
    pieces, text, bare, piped, at = [], [], [], False, 0

    def close():
        pieces.append(_Piece(piped, "".join(text), _NOWHERE.sub(" ", "".join(bare))))

    for sign in _SIGNS.finditer(command):
        between, at = command[at:sign.start()], sign.end()
        text.append(between)
        bare.append(between)
        if sign["end"]:
            close()
            text, bare, piped = [], [], sign["end"] == "|"
        elif not sign["comment"]:
            text.append(sign[0])
            bare.append('""' if sign["quoted"] else sign[0])
    text.append(command[at:])
    bare.append(command[at:])
    close()
    return pieces


def _reads(piece):
    return bool(_READS.search(piece.bare)) and not _WRITES.search(piece.bare)


# --- notes -------------------------------------------------------------------
def _files(text):
    """Each path in `text`, as the list of its parts."""
    text = text.replace("\\\\", "/").replace("\\", "/")
    return [word.rstrip(".").split("/") for word in set(_WORD.findall(text))]


def _notes(text, known, depth):
    """The notes of the index whose path stands in `text`. A memory can lie below a folder
    with the name of one of its own, so each ending of the path is tried."""
    found = set()
    for parts in _files(text):
        endings = ("/".join(parts[-size:]) for size in range(depth, 0, -1))
        found.update([path for path in endings if path in known][:1])
    return found


# --- skills ------------------------------------------------------------------
def _named(name, ships):
    name = name[len(_OURS):] if name.startswith(_OURS) else name
    return name if name in ships else OWN


def _skill_files(text, ships):
    """The skills whose SKILL.md is named in `text`. One of somebody else's plugin can
    have the name of ours."""
    found = set()
    for parts in _files(text):
        if parts[-1] == "SKILL.md" and len(parts) > 2 and parts[-3] == "skills":
            foreign = "plugins" in parts and "memfor" not in parts
            found.add(OWN if foreign else _named(parts[-2], ships))
    return found


def _lines_shown(piece):
    """How many lines from the first one on this piece shows; 0 for any other command."""
    if _SHOWS_ALL.match(piece.bare):
        return _ALL
    first = _SHOWS_FIRST.match(piece.text)
    return int(first[1] or first[2]) if first else 0


def _skills_of_command(pieces, ships):
    found = set()
    for number, piece in enumerate(pieces):
        if piece.piped or _WRITES.search(piece.bare):
            continue
        shown = _lines_shown(piece)
        for later in pieces[number + 1:] if shown else ():
            if not later.piped:
                break
            is_head = later.bare.split()[:1] == ["head"]
            shown = min(shown, _lines_shown(later) if is_head else 0)
        if shown >= WHOLE:
            found |= _skill_files(piece.text, ships)
    return found


def _reads_whole(given):
    """Does the Read tool show the file from its beginning on?"""
    offset, limit = given.get("offset") or 1, given.get("limit") or WHOLE
    return (isinstance(offset, int) and isinstance(limit, int)
            and offset <= 1 and limit >= WHOLE)


# --- one action --------------------------------------------------------------
def looker(created, ships):
    """What a Collector asks about each action. `created` is {path in the index: date} and
    `ships` are the names of our skills, SHIPPED."""
    known = {path for path in created if not path.startswith(_NO_NOTES)}
    depth = max((path.count("/") + 1 for path in known), default=0)

    def opened(name, given):
        """(notes, skills) that this action opened."""
        path, command = given.get("file_path"), given.get("command")
        if name == "Skill":
            return set(), {_named(str(given.get("skill")), ships)}
        if name == "Read" and isinstance(path, str):
            return (_notes(path, known, depth),
                    _skill_files(path, ships) if _reads_whole(given) else set())
        if name in ("Bash", "PowerShell") and isinstance(command, str):
            pieces = _pieces(command)
            read = "\n".join(piece.text for piece in pieces if _reads(piece))
            return _notes(read, known, depth), _skills_of_command(pieces, ships)
        return set(), set()

    def look(name, given, text, searched, went_well):
        return Used(_notes(text, known, depth) if searched else set(),
                    *(opened(name, given) if went_well else (set(), set())))

    return look


# --- one day -----------------------------------------------------------------
def _on(moment, day):
    return moment.date().isoformat() == day


def _counted(actions, since):
    return [action for action in actions
            if action.came is not None and action.came >= since]


def _found_and_opened(actions, day):
    """Was a note opened on `day` by an action that was sent when the agent knew the
    answer of a search that showed it? The others of its message were written before."""
    searches = [action for action in actions if action.searched]
    return any(action.used.opened & search.used.shown
               for action in actions if action.used.opened and _on(action.came, day)
               for search in searches
               if search.answered < action.sent and search.message != action.message)


def _first_times(chat, since, field):
    """{name: when the chat first used it} for `opened` or `skills`."""
    first = {}
    for actions in chat.logs:
        for action in _counted(actions, since):
            for name in getattr(action.used, field):
                first[name] = min(action.came, first.get(name, action.came))
    return first


def memory(chats, created, since, day, zone=None):
    """The use of the memory on `day`, from the `chats` of a Collector with a looker().

    The header of a note has the date of the PC's clock, so the day on which a chat began
    is asked by the same clock; `zone` is another one. Reviews hardly use the memory:
    only their searches count.
    """
    found = collections.Counter(chats=0, chatsWithOpenedNote=0, notesReused=0,
                                emptySearches=0)
    for chat in chats:
        logs = [_counted(actions, since) for actions in chat.logs]
        today = [action for actions in logs for action in actions if _on(action.came, day)]
        found["emptySearches"] += sum(sum(action.searched) for action in today)
        if chat.part == usagechats.REVIEW or not today:
            continue
        begun = chat.begun.astimezone(zone).date().isoformat()
        found["chats"] += 1
        found["chatsWithOpenedNote"] += any(
            _found_and_opened(actions, day) for actions in logs)
        found["notesReused"] += sum(
            _on(came, day) and (created.get(path) or begun) < begun
            for path, came in _first_times(chat, since, "opened").items())
    return dict(found)


def skills(chats, since, day):
    """{name of a skill of memfor, or OWN: in how many chats it was first used on `day`},
    by name: the order in a set is another one in each process."""
    return dict(sorted(collections.Counter(
        name for chat in chats if chat.part != usagechats.REVIEW
        for name, came in _first_times(chat, since, "skills").items()
        if _on(came, day)).items()))


_EXPORTS = [
    "OWN",
    "SHIPPED",
    "Used",
    "WHOLE",
    "looker",
    "memory",
    "skills",
]
__all__ = list(_EXPORTS)
