"""agentware_lib.ops.keyscan — does a text hold a key or a password? (layer: ops).

Owns: scan(), which names the lines that hold one, in two strengths; new_lines(), which
of its lines a note has gained; and in_name() and without(), the same for a file's name.
Does NOT own: which files are asked about and what follows (agentware_lib.ops.savekeys);
the patterns of what only may be a password: those of the redaction of chats
(agentware_lib.ops.sessionparse.minerextract), used here as they are.
Layer deps: ops -> ops (sessionparse.minerextract).
Fan-in: 0 (modules that import this; see catalog/modules.json depended_on_by; regen: python3 tests/_manifest_gen.py --write).

Pure: text in, line numbers and kinds out. What is found is never handed back, not
even a part of it, so no message and no log can hold it.
"""

import base64
import html
import re

from agentware_lib.ops.sessionparse.minerextract import _transcript_redact_secrets

#: Forms that nothing else has. `sk-` alone stands in links (`sk-hynix-says-...`) and
#: in names of branches: so 20 letters or digits in a row, or a capital and a digit.
#: `~` is where such a key may begin: not inside a word, but also behind what only looks
#: like the end of one: `\n` and `\u003d` in a JSON line, `%3D` in a link, `=3D` in the
#: source of a mail, a colour. Most of GitHub's and Slack's may begin anywhere: no word holds
#: them. `ghs_` with other signs and `xapp-` may not: `walkthroughs_for_...`, `fluxapp-...`.
#: Amazon's stands behind a small letter too, and one of a named kind of `sk-` anywhere.
#: `!` is the end of a key of one length. An underscore ends it too: `__KEY__` is bold.
_BEGINS = (r"(?:(?<![A-Za-z0-9])|(?<=\\[abefnrtv0])|(?<=\\x[0-9A-Fa-f]{2})"
           r"|(?<=\\u[0-9A-Fa-f]{4})|(?<=[%=][0-9A-Fa-f]{2})|(?<=[\[;0-9]m))")
_ENDS = r"(?![0-9A-Za-z])"
#: Between the words of a first line: a page has other blanks too, and a web form a `+`.
_BLANK = "[ \\t+\u00a0\u2000-\u200a\u202f\u205f\u3000]"
#: The first line of a private key block in base64, as a kubeconfig holds it. That of a
#: certificate or of a public key begins in the same way: so the whole words.
_WRAPPED = "|".join(re.escape(base64.b64encode(
    ("-----BEGIN %sPRIVATE KEY" % kind).encode())[:-4].decode()) for kind in (
        "", "RSA ", "EC ", "DSA ", "OPENSSH ", "ENCRYPTED ", "PGP "))
_EXACT = tuple((kind, re.compile(form.replace("!", _ENDS).replace("~", _BEGINS), re.ASCII))
               for kind, form in (
    ("a private key", r"-----BEGIN_(?:[A-Z]+_)*PRIVATE_KEY(?:_BLOCK)?-----".replace("_", _BLANK)
     + r"|PuTTY-User-Key-File-[0-9]:|(?:" + _WRAPPED + r")[A-Za-z0-9+/]*={0,2}"),
    ("an AWS key", r"(?:~|(?<=[a-z]))A[KS]IA[0-9A-Z]{16}!|~ABSK[A-Za-z0-9+/]{60,}"
     r"|~bedrock-api-key-[A-Za-z0-9+/]{40,}"),
    ("a GitHub token", r"gh[pousr]_[A-Za-z0-9]{36,}"
     r"|~ghs_(?=[a-z0-9._-]*[A-Z])(?=[A-Za-z._-]*[0-9])[A-Za-z0-9._-]{36,}"
     r"|github_pat_[A-Za-z0-9_]{50,}"),
    ("an OpenAI or Anthropic key",
     r"~sk-(?=[A-Za-z0-9_-]{32})(?:[A-Za-z0-9_-]*[A-Za-z0-9]{20}"
     r"|(?=[a-z0-9_-]*[A-Z])(?=[A-Za-z_-]*[0-9])[A-Za-z0-9_-]{32})"
     r"|sk-(?:ant|proj)-[A-Za-z0-9_-]*[A-Za-z0-9]{20}"),
    ("a Slack token", r"xox[a-z]-[A-Za-z0-9%+/=-]{20,}|~xapp-[0-9][A-Za-z0-9%+/=-]{19,}"
     r"|hooks\.slack\.com/(?:services|workflows|triggers)/[TE][A-Z0-9]{6,}/[A-Za-z0-9]{6,}/[A-Za-z0-9]{16,}"),
    ("a Google key", r"~AIza[0-9A-Za-z_-]{35}!|~GOCSPX-[A-Za-z0-9_-]{28}!"
     r"|~ya29\.(?:[a-z]{1,3}\.)?[A-Za-z0-9_-]{40,}"
     r"|~1//0[A-Za-z0-9_-]{30,}"
     r"|~AQ\.(?=[a-z0-9_-]*[A-Z])(?=[A-Za-z_-]*[0-9])[A-Za-z0-9_-]{35,}"),
    ("a Stripe key", r"~(?:[sr]k|sk_org)_live_[0-9A-Za-z]{20,}|~whsec_[A-Za-z0-9+/]{32,}"),
    ("an npm token", r"~npm_[A-Za-z0-9]{36}!"),
))
#: In a private key block each line of the key itself counts, not only the first one:
#: whoever puts a new key between two old lines has a new one in the note all the same. It
#: may stand in quotes, in a table or in front of a backslash, as in the text of a program.
_BLOCK, _BODY = _EXACT[0], re.compile(
    r"(?<![A-Za-z0-9+/])[A-Za-z0-9+/]{40,}={0,2}(?![A-Za-z0-9+/=])", re.ASCII)
_BEFORE_BODY = re.compile(r"\W*(?:[A-Za-z-]+: .*)?")
#: `task-key-scan-proposal`, `sk-hynix-says-...`: the redaction of chats hides them, for
#: there one word too many costs nothing. Here a person would be asked about each.
_ORDINARY = re.compile(r"(?<=[A-Za-z0-9])sk-|\bsk(?:-[a-z]{1,19}|-[0-9]{1,8})+(?![\w-])")
PASSWORD = "a password"
#: Stripe's own documents are full of such keys for tests, so nobody is stopped by one.
_FOR_TESTS = re.compile(r"(?<![A-Za-z0-9])[sr]k_test_[0-9A-Za-z]{20,}")
#: `DB_PASSWORD=`, `"password": `, `aws_secret_access_key = `: the redaction only knows the
#: word when it stands alone in front of the sign.
_SETTING = re.compile(
    r"(?:[_.-](password|passwd|pwd|secret|api_?key|access_key)|"
    r"\b(password|passwd|pwd|secret|token|api_?key))[\"']?(?=\s*[:=])", re.ASCII | re.I)
#: A word of so many signs is a picture or data. The redaction begins anew at each of
#: its letters, so at one of 250,000 it would work for minutes.
_ENDLESS = re.compile(r"\S{600,}")
_PIECE, _LAP = 500, 100
#: How a sign is written where it would mean something else, or cannot stand: `\u005f`,
#: `\x5f`, `\137`, `%5F` and `=5F`, `\_`, `&#95;` and `&lowbar;`.
_ESCAPE = re.compile(
    r"\\u([0-9A-Fa-f]{4})|\\x([0-9A-Fa-f]{2})|\\([0-3][0-7]{2})|[%=]([0-9A-Fa-f]{2})"
    r"|\\([^A-Za-z0-9\s])|(&(?:#[0-9]{1,7}|#[xX][0-9A-Fa-f]{1,6}|[A-Za-z]{2,31});)")
_NO_WIDTH = re.compile("[\u00ad\u034f\u200b-\u200f\u202a-\u202e\u2060-\u2064"
                       "\u2066-\u2069\ufe00-\ufe0f\ufeff]")


def plain(data):
    """The text in these bytes, also in UTF-16: whatever cannot be read is replaced."""
    return data.decode("utf-8", "replace").replace("\0", "")


def _views(data):
    """These bytes as text, in each way in which a key can stand in them. All have the same
    lines. In UTF-16 a sign of another script has two bytes, and the one beside a key can look
    like a letter of it: so there each piece of plain letters stands alone, once with the low
    byte first and once with the high one.
    """
    texts = [plain(data)]
    for pair in (rb"(?:[\t-~]\0){8,}", rb"(?:\0[\t-~]){8,}") if b"\0" in data else ():
        texts.append(plain(re.sub(pair, lambda piece: b" %s " % piece.group(), data)))
    return list(dict.fromkeys(view for text in texts for view in (text, _bare(text))))


def _sign(found):
    """The one sign that this escape stands for. No line ends by it."""
    four, two, octal, web, mark, name = found.groups()
    if mark:
        return mark
    text = html.unescape(name) if name else chr(
        int(octal, 8) if octal else int(four or two or web, 16))
    return "".join(sign if sign.isprintable() else " " for sign in text)


def _bare(text):
    """The text as somebody reads it who sees the page: without the escapes of Markdown,
    JSON, links, mails and HTML, and without signs that have no width.
    """
    for _ in range(3):  # an escape can itself be escaped
        before, text = text, _ESCAPE.sub(_sign, _NO_WIDTH.sub("", text))
        if text == before:
            break
    return text


def _exact(line):
    return next((kind for kind, form in _EXACT if form.search(line)), None)


def in_name(path):
    """The kind of key that this file's name is, or None."""
    return _exact(path) or _exact(_bare(path))


def without(path):
    """A name that can be told to a person, without the key in it."""
    for _, form in _EXACT:
        path = form.sub("[...]", path)
    path = "/".join("[...]" if _exact(_bare(part)) else part for part in path.split("/"))
    return "[...]" if _exact(_bare(path)) else path  # one that has a / itself


def _in_pieces(text):
    """The text with each endless word cut by spaces. Each piece begins a little before
    the end of the last one, so no password is lost in a cut. The lines stay the same.
    """
    return _ENDLESS.sub(lambda word: " ".join(
        word.group()[at:at + _PIECE + _LAP]
        for at in range(0, len(word.group()), _PIECE)), text)


def _alone(text):
    """The text with the word for a password alone in front of its sign."""
    return _SETTING.sub(lambda found: " " + (found.group(1) or found.group(2)), text)


def _maybe(line):
    return PASSWORD if _hides(_in_pieces(_alone(_ORDINARY.sub("", line)))) else None


def _hides(text):
    return _transcript_redact_secrets(text) != text or bool(_FOR_TESTS.search(text))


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
    views = _views(data)
    sure = any(form.search(view) for view in views for _, form in _EXACT)
    pieces = [_in_pieces(_alone(view)) for view in views]
    if not sure and not any(map(_hides, pieces)):
        return [], []  # as with nearly every note
    exact, maybe, views = [], [], [view.split("\n") for view in views]
    blocks = set().union(*map(_in_blocks, views)) if sure else ()
    for number, lines in enumerate(zip(*views), 1):
        kind = _BLOCK[0] if number in blocks else next(
            filter(None, map(_exact, lines)), None) if sure else None
        if kind:
            exact.append((number, kind))
        elif any(map(_maybe, dict.fromkeys(lines))):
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
    "in_name",
    "without",
    "scan",
    "new_lines",
]

__all__ = list(_EXPORTS)
