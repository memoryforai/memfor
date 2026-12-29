"""agentware_lib.ops.keyscan — does a text hold a key or a password? (layer: ops).

Owns: scan(), which names the lines that hold one, in two strengths, and new_lines(),
which of its lines a note has gained.
Does NOT own: which files are asked about and what follows (agentware_lib.ops.savekeys);
the patterns of what only may be a password: those of the redaction of chats
(agentware_lib.ops.sessionparse.minerextract), used here as they are.
Layer deps: ops -> ops (sessionparse.minerextract).
Fan-in: 0 (modules that import this; see catalog/modules.json depended_on_by; regen: python3 tests/_manifest_gen.py --write).

Pure: text in, line numbers and kinds out. What is found is never handed back, not
even a part of it, so no message and no log can hold it.
"""

import re

from agentware_lib.ops.sessionparse.minerextract import _transcript_redact_secrets

#: Forms that nothing else has. `sk-` alone stands in links (`sk-hynix-says-...`) and
#: in names of branches: so 20 letters or digits in a row, or a capital and a digit.
#: `~` is where a key may begin: not inside a word, but also behind what only looks like
#: the end of one: `\n` and `\u003d` in a JSON line, `%3D` in a link, a colour.
_BEGINS = (r"(?:(?<![A-Za-z0-9])|(?<=\\[abefnrtv0])|(?<=\\x[0-9A-Fa-f]{2})"
           r"|(?<=\\u[0-9A-Fa-f]{4})|(?<=%[0-9A-Fa-f]{2})|(?<=[\[;0-9]m))")
_EXACT = tuple((kind, re.compile(form.replace("~", _BEGINS), re.ASCII)) for kind, form in (
    ("a private key", r"-----BEGIN [A-Z ]*PRIVATE KEY(?: BLOCK)?-----"),
    ("an AWS key", r"~A[KS]IA[0-9A-Z]{16}\b"),
    ("a GitHub token", r"~gh[pousr]_[A-Za-z0-9]{36,}|~github_pat_[A-Za-z0-9_]{50,}"),
    ("an OpenAI or Anthropic key",
     r"~sk-(?=[A-Za-z0-9_-]{32})(?:[A-Za-z0-9_-]*[A-Za-z0-9]{20}"
     r"|(?=[a-z0-9_-]*[A-Z])(?=[A-Za-z_-]*[0-9])[A-Za-z0-9_-]{32})"),
    ("a Slack token", r"~xox[abprs]-[A-Za-z0-9-]{20,}"),
    ("a Google key", r"~AIza[0-9A-Za-z_-]{35}(?![0-9A-Za-z_-])"),
    ("a Stripe key", r"~[sr]k_live_[0-9A-Za-z]{20,}"),
    ("an npm token", r"~npm_[A-Za-z0-9]{36}\b"),
))
#: In a private key block each line of the key itself counts, not only the first one:
#: whoever puts a new key between two old lines has a new one in the note all the same.
_BLOCK, _BODY = _EXACT[0], re.compile(r"(?:^|\s)[A-Za-z0-9+/]{40,}={0,2}\s*$", re.ASCII)
_BEFORE_BODY = re.compile(r"\W*(?:[A-Za-z-]+: .*)?")
#: `task-key-scan-proposal`, `sk-hynix-says-...`: the redaction of chats hides them, for
#: there one word too many costs nothing. Here a person would be asked about each.
_ORDINARY = re.compile(r"(?<=[A-Za-z0-9])sk-|\bsk(?:-[a-z]{1,19}|-[0-9]{1,8})+(?![\w-])")
PASSWORD = "a password"
#: A word of so many signs is a picture or data. The redaction begins anew at each of
#: its letters, so at one of 250,000 it would work for minutes.
_ENDLESS = re.compile(r"\S{600,}")
_PIECE, _LAP = 500, 100


def plain(data):
    """The text in these bytes, also in UTF-16: whatever cannot be read is replaced."""
    return data.decode("utf-8", "replace").replace("\0", "")


def _exact(line):
    return next((kind for kind, form in _EXACT if form.search(line)), None)


def _in_pieces(text):
    """The text with each endless word cut by spaces. Each piece begins a little before
    the end of the last one, so no password is lost in a cut. The lines stay the same.
    """
    return _ENDLESS.sub(lambda word: " ".join(
        word.group()[at:at + _PIECE + _LAP]
        for at in range(0, len(word.group()), _PIECE)), text)


def _maybe(line):
    line = _in_pieces(_ORDINARY.sub("", line))
    return PASSWORD if _transcript_redact_secrets(line) != line else None


def _in_blocks(lines):
    """The numbers of the lines of key text that stand below the first line of a block."""
    out, state = set(), None
    for number, line in enumerate(lines, 1):
        if _BLOCK[1].search(line):
            state = "begun"
        elif state and _BODY.search(line):
            state = "body"
            out.add(number)
        elif state != "begun" or not _BEFORE_BODY.fullmatch(line):
            state = None
    return out


def scan(data):
    """(exact, maybe), each [(line number, kind)] of these bytes; a line stands in one
    of them at most.
    """
    text = plain(data)
    sure = any(form.search(text) for _, form in _EXACT)
    pieces = _in_pieces(text)
    if not sure and _transcript_redact_secrets(pieces) == pieces:
        return [], []  # as with nearly every note
    exact, maybe, lines = [], [], text.split("\n")
    blocks = _in_blocks(lines) if sure else ()
    for number, line in enumerate(lines, 1):
        kind = _BLOCK[0] if number in blocks else _exact(line) if sure else None
        if kind:
            exact.append((number, kind))
        elif _maybe(line):
            maybe.append((number, PASSWORD))
    return exact, maybe


def new_lines(data, before):
    """The numbers of the lines that `before` does not have; None: all are new."""
    old = set() if before is None else {
        line.rstrip("\r") for line in plain(before).split("\n")}
    return {number for number, line in enumerate(plain(data).split("\n"), 1)
            if line.rstrip("\r") not in old}


_EXPORTS = [
    "PASSWORD",
    "plain",
    "scan",
    "new_lines",
]

__all__ = list(_EXPORTS)
