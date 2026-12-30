"""agentware_lib.ops.metrics.usagefailures — what the agent did, and what failed (layer: ops).

Owns: Collector, which is given each line of the one walk through the chats and keeps of
each action only what is needed; which tool belongs to which group; how an answer of
Claude Code says that an action failed, that a person or a rule refused it, or that the
chat was stopped from outside; when a failure is the same again; what the agent did next;
searches(), which knows the answer of a search in the memory and whether it found nothing;
failures(), which adds all of it up for one day; the exit code of a failed command.
Does NOT own: the walk through the logs and which chat is a review (the sibling
usagechats); which line of an answer names the error, and what in it changes each time
(ops.sessionparse.minererrors); which command is a search, and which notes and skills an
action used (the sibling usagenotes, whose looker() the Collector is given); which program a
command calls (the sibling usagecards, whose program() it is given too); the crashes of
memfor itself (the siblings usagecount and usageday); the proposing of lessons, which reads another log and is not touched.
Layer deps: ops.sessionparse.minererrors and the siblings usagechats and usagenotes, same
layer; nothing upward.
Fan-in: 3 (modules that import this; see catalog/modules.json depended_on_by; regen: python3 tests/_manifest_gen.py --write).

It only reads, and nothing it keeps is ever written to a file. No text of a command, an
answer or an error stays: two of them are compared by their fingerprints. failures() gives
numbers and words from the fixed lists of this module.

The sentences of Claude Code can change with a version. Then `other` rises, nothing breaks,
and KINDS, REFUSED and STOPS are the only places to repair: each row has its example.
"""

import bisect
import collections
import hashlib
import json
import re

import agentware_lib.ops.metrics.usagechats as usagechats
import agentware_lib.ops.metrics.usagenotes as usagenotes
import agentware_lib.ops.sessionparse.minererrors as minererrors

#: What an unknown tool, sentence or word is counted as.
OTHER = usagechats.OTHER

#: The names of Claude Code's tools. The name of an MCP server can say where somebody works.
_TOOLS = {
    "Bash": "command", "PowerShell": "command", "Read": "read",
    "Write": "edit", "Edit": "edit", "MultiEdit": "edit", "NotebookEdit": "edit",
    "Grep": "search", "Glob": "search", "WebSearch": "web", "WebFetch": "web"}
_MCP = "mcp__"

#: (kind, how the answer begins, an example). The first row that fits counts.
KINDS = (
    # Git Bash gives 127 also for a Windows program that ended with -1, without a word.
    ("not-found", r"Exit code 127\b(?=.*?(?:not found|No such file))",
     "Exit code 127\nbash: jqq: command not found"),
    ("not-found", r"Exit code \d+\b"
     r"(?=.*?is\s+not\s+recognized\s+as\s+(?:the|an?)\s+(?:name|internal))",
     "Exit code 1\njqq : The term 'jqq' is not recognized as the name of a cmdlet, function"),
    ("timeout", r"(?:Exit code \d+\s+)?Command timed out after ",
     "Command timed out after 2m 0s"),
    ("exit-code", r"Exit code \d+", "Exit code 2\nmake: *** No rule to make target"),
    ("missing-file", r"(?:File|Path|Directory) does not exist",
     "File does not exist. Note: your current working directory is /x."),
    ("edit-conflict", r"String to replace not found",
     "<tool_use_error>String to replace not found in file.\nString: x</tool_use_error>"),
    ("edit-conflict", r"File has not been read yet",
     "<tool_use_error>File has not been read yet. Read it first.</tool_use_error>"),
    ("edit-conflict", r"File has been (?:unexpectedly )?modified since",
     "File has been modified since read, either by the user or by a linter."),
    ("edit-conflict", r"Found \d+ matches of the string",
     "Found 2 matches of the string to replace, but replace_all is false."),
    ("bad-input", r"InputValidationError|Input validation error",
     "<tool_use_error>InputValidationError: Read failed</tool_use_error>"),
)
_KINDS = [(kind, re.compile(begins, re.S)) for kind, begins, _example in KINDS]

#: (how the answer begins, an example) if a person, a rule or a hook said no, or if the
#: action was stopped before it was done. That is no failure. From the program of Claude Code
#: 2.1.358 and from real logs.
REFUSED = (
    (r"The user doesn't want to ", "The user doesn't want to take this action right now."),
    (r"\[Request interrupted by user", "[Request interrupted by user for tool use]"),
    (r"\[Tool call (?:skipped|interrupted|not completed|did not complete|not made)\b",
     "[Tool call skipped: your task was stopped before this call ran. Run it only if"),
    (r"Permission (?:to use|for this) ",
     "Permission for this action was denied by the Claude Code auto mode classifier."),
    (r"Claude requested permissions to ",
     "Claude requested permissions to write to /x, but you haven't granted it yet."),
    (r"This command requires approval", "This command requires approval"),
    (r"This command passes ", "This command passes a shell -c script that"),
    (r"Dangerous (?:rm|rmdir) operation ", "Dangerous rm operation detected: '/x'"),
    (r"PreToolUse:\S+ hook error: ", "PreToolUse:Bash hook error: [guard.py]: no"),
    (r"File is covered by a Read deny rule ",
     "File is covered by a Read deny rule in your permission settings and cannot be edited."),
    (r"File is in a directory that is denied by your permission settings",
     "File is in a directory that is denied by your permission settings."),
    (r"[^\n]{1,500} was blocked\. For security, Claude Code may only ",
     "cd to '/x' was blocked. For security, Claude Code may only access files in the"),
)
_REFUSED = re.compile("|".join(begins for begins, _example in REFUSED))
_WRAPPED = re.compile(r"(?:\s*<tool_use_error>\s*(?:Error: )?)?")

#: The word in the field `error` of what stands in place of an answer -> what it was.
STOPS = {
    "rate_limit": "limit", "billing_error": "limit",
    "authentication_failed": "login", "oauth_org_not_allowed": "login",
    "cloud_credential_error": "login", "account_on_hold": "login",
    "overloaded": "network", "server_error": "network"}

#: How the answer to a command names its exit code, and the greatest one there is.
_EXIT = re.compile(r"Exit code (-?\d+)")
_LAST_CODE = 255

#: Of a longer line the search for the error takes seconds, and it keeps less than this.
_LINE = 500

#: What `recall` prints: where an answer begins, as text and in its JSON form, and how many
#: notes it shows. A search in the folder of the plans finds no notes: its text begins in
#: another way, and its JSON form has no such number here.
_ANSWER = re.compile(r'^(?:recall: |  "strategy": )', re.M)
_FOUND = re.compile(r'recall: query=[^\n]* -> (\d{1,9}) entr(?:y|ies)\b'
                    r'|  "strategy": (?:(?!^  "scope": "work").)*?^  "count": (\d{1,9})\b',
                    re.M | re.S)
#: What it prints last, with the number of the notes that were left out because they were
#: too long, and what the text says of them.
_END = re.compile(r'^  (?:point-in-time values may be stale|"overflow_count": 0\b)', re.M)
_OVER = re.compile(r'^  note: \d+ ranked entr', re.M)

#: `tool` is the group and `call` the fingerprint of the action. `sent` and `answered` are
#: lines of its log, `came` the time of the answer; both are None if there is none.
#: `refused` is True or False. `kind` and `error`, a fingerprint too, are None if it did not
#: fail. `searched` is what searches() says of the answer, and `used` what the looker says.
#: `ended` is (exit code, program) of a command that failed, else None. `asked` is the time
#: of the call.
Action = collections.namedtuple(
    "Action", "tool call message sent answered came refused kind error searched used ended "
    "asked", defaults=(None, None))
#: `part` and `begun` are those of usagechats. `logs` has the actions of each log in the
#: order in which they were sent, and `stops` is [(time, what it was)]. `folder` is the name
#: of its folder, never printed: usagechats has it for the same chat too.
Chat = collections.namedtuple("Chat", "part begun logs stops folder", defaults=(None,))


# --- one action --------------------------------------------------------------
def _tool(name):
    return "mcp" if name.startswith(_MCP) else _TOOLS.get(name, OTHER)


def _mark(*parts):
    """A fingerprint, so that nothing of the text has to be kept."""
    return hashlib.sha256(json.dumps(parts, sort_keys=True).encode()).digest()


def _begin(text):
    """The answer without what Claude Code puts around some of its sentences."""
    return text[_WRAPPED.match(text).end():]


def _kind(text):
    return next((kind for kind, begins in _KINDS if begins.match(_begin(text))), OTHER)


def _exit_code(text):
    """The exit code that the answer to a command names: 0 to 255, OTHER for any other
    number, None if it names none."""
    code = _EXIT.match(_begin(text))
    if code is None:
        return None
    number = code[1]
    return int(number) if len(number) <= 3 and 0 <= int(number) <= _LAST_CODE else OTHER


def _error(name, given, text):
    """The same for two failures if tool and error are the same, and the file too: an
    answer like "File does not exist" does not name it."""
    short = "\n".join(line[:_LINE] for line in text.splitlines())
    named = minererrors._transcript_err_signature({"response": short})
    return _mark(name, given.get("file_path") or given.get("notebook_path"),
                 minererrors._transcript_mask_volatile(named))


def searches(text):
    """For each search in the memory whose answer stands in `text`: did it surely find
    nothing? Not if a note was too long to be shown, or if the end of the answer is cut."""
    begins = [begin.start() for begin in _ANSWER.finditer(text)]
    empty = []
    for begin, end in zip(begins, begins[1:] + [len(text)]):
        found = _FOUND.match(text, begin, end)
        if found:
            empty.append(int(found[1] or found[2]) == 0
                         and _END.search(text, begin, end) is not None
                         and _OVER.search(text, begin, end) is None)
    return empty


# --- the walk ----------------------------------------------------------------
class Collector:
    """Is given each line by usagechats.chats(), and has the `chats` afterwards.

    Each reading begins with empty(): the same chats can be read again from an earlier
    day on, and only the last reading counts. The `looker` is asked once for each action
    that has an answer, look(tool, input, answer, searches, went well), while its texts are there.
    `program` is asked for each command that failed, program(command), and gives a word from
    a fixed list; without it that word is None.
    """

    def __init__(self, looker=None, program=None):
        self.looker, self.program = looker, program
        self.empty()

    def empty(self):
        self.chats = []
        #: [(from when, until when)]: something of a chat is missing there.
        self.holes = []

    def log(self, own):
        """A log begins: the `own` one of a chat, which is its first, or a helper's."""
        if own:
            self._logs, self._stops, self._ids = [], [], set()
        self._own, self._stopped, self._line, self._waiting = own, False, 0, {}
        self._logs.append([])

    def line(self, line, moment):
        """A line of the log that began last. Other types repeat what stands in these."""
        self._line += 1
        message, kind = line.get("message"), line.get("type")
        if not isinstance(message, dict):
            return
        if kind == "assistant" and self._own:
            self._note_stop(line, moment)
        content = message.get("content")
        for block in content if isinstance(content, list) else []:
            if not isinstance(block, dict):
                continue
            if kind == "assistant" and block.get("type") == "tool_use":
                self._note_call(block, message, moment)
            elif kind == "user" and block.get("type") == "tool_result":
                self._note_answer(block, moment)

    def over(self, part, begun, folder=None):
        """All logs of the chat were read."""
        self.chats.append(Chat(part, begun, self._logs, self._stops, folder))

    def _note_stop(self, line, moment):
        """Several without another answer between them are one stop."""
        stopped = line.get("isApiErrorMessage") is True
        if stopped and not self._stopped:
            word = line.get("error")
            self._stops.append(
                (moment, STOPS.get(word, OTHER) if isinstance(word, str) else OTHER))
        self._stopped = stopped

    def _note_call(self, block, message, moment):
        key, name, given = block.get("id"), block.get("name"), block.get("input")
        if not isinstance(key, str) or not isinstance(name, str) or key in self._ids:
            return
        self._ids.add(key)
        given = given if isinstance(given, dict) else {}
        # The agent words the description of the same command anew each time.
        call = _mark(name, {k: v for k, v in given.items() if k != "description"})
        actions, own_id = self._logs[-1], message.get("id")
        self._waiting[key] = (len(actions), name, given)
        actions.append(Action(_tool(name), call,
                              own_id if own_id and isinstance(own_id, str) else self._line,
                              self._line, None, None, False, None, None, [], None,
                              asked=moment))

    def _ended(self, given, text):
        """(exit code, program) of a command that failed."""
        command = given.get("command")
        return _exit_code(text), self.program and self.program(
            command if isinstance(command, str) else "")

    def _note_answer(self, block, moment):
        key = block.get("tool_use_id")
        if not isinstance(key, str) or key not in self._waiting:
            return
        number, name, given = self._waiting.pop(key)
        text, actions = usagechats.text_of(block), self._logs[-1]
        wrong = block.get("is_error") is True
        refused = wrong and _REFUSED.match(_begin(text)) is not None
        failed = wrong and not refused
        found = searches(text)
        if found and not usagenotes.is_search(name, given):
            found = []  # the same words in a log or a worklog
        actions[number] = actions[number]._replace(
            answered=self._line, came=moment, refused=refused,
            kind=_kind(text) if failed else None,
            error=_error(name, given, text) if failed else None,
            searched=found,
            used=self.looker and self.looker(name, given, text, found, not wrong),
            ended=(self._ended(given, text) if failed and _tool(name) == "command"
                   else None))


# --- one day -----------------------------------------------------------------
def _on(moment, day):
    return moment.date().isoformat() == day


class _Next:
    """What the agent did when it knew of a failure: the actions of its next message.

    A log can have thousands of failures, so what is asked of each is in tables: of each
    message what it did, and of each action the first one after it of another message.
    """

    def __init__(self, actions):
        self.actions, self.sent = actions, [action.sent for action in actions]
        self.searched, self.web = set(), set()
        self.calls = {(action.message, action.call) for action in actions}
        for action in actions:
            if action.searched:
                self.searched.add(action.message)
            if action.tool == "web":
                self.web.add(action.message)
        self.other = [len(actions)] * len(actions)
        for number in range(len(actions) - 2, -1, -1):
            same = actions[number].message == actions[number + 1].message
            self.other[number] = self.other[number + 1] if same else number + 1

    def after(self, failed):
        """A message can stand in the log around the answer of its own first action, so the
        others of the failed one's message do not count, wherever they stand."""
        place = bisect.bisect_right(self.sent, failed.answered)
        while place < len(self.actions) and self.actions[place].message == failed.message:
            place = self.other[place]
        if place == len(self.actions):
            return "none"
        message = self.actions[place].message
        if message in self.searched:
            return "note"
        if message in self.web:
            return "web"
        return "same" if (message, failed.call) in self.calls else "other"


def _repeated(failed, day):
    """How many of the failures of a chat, [(time, error)], came again on `day`."""
    seen, count = set(), 0
    for came, error in sorted(failed):
        count += error in seen and _on(came, day)
        seen.add(error)
    return count


def failures(chats, since, day):
    """The numbers of `day` from the `chats` of a Collector. What is from before `since`,
    the switching on, does not count."""
    total = refused = repeated = 0
    kinds, after = collections.defaultdict(collections.Counter), collections.Counter()
    for chat in chats:
        failed = []
        for actions in chat.logs:
            following = _Next(actions)
            for action in actions:
                if action.came is None or action.came < since:
                    continue
                if action.kind is not None:
                    failed.append((action.came, action.error))
                if not _on(action.came, day):
                    continue
                total += 1
                refused += action.refused
                if action.kind is not None:
                    kinds[action.tool][action.kind] += 1
                    after[following.after(action)] += 1
        repeated += _repeated(failed, day)
    stops = collections.Counter(word for chat in chats for came, word in chat.stops
                                if came >= since and _on(came, day))
    return {"total": total, "refused": refused, "repeated": repeated,
            "actions": {tool: dict(count) for tool, count in sorted(kinds.items())},
            "after": dict(after), "stoppedBy": dict(stops)}


_EXPORTS = [
    "Collector",
    "KINDS",
    "OTHER",
    "REFUSED",
    "STOPS",
    "failures",
    "searches",
]
__all__ = list(_EXPORTS)
