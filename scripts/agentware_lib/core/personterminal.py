"""agentware_lib.core.personterminal — does a person sit in front of this command? (layer: core).

Owns: is_person_terminal(), the one answer to that question; and asked(), which puts a
question to that person.
Does NOT own: what only a person may do (each command says so itself), nor the
sentences (agentware_lib.core.say).
Layer deps: none.
Fan-in: 0 (modules that import this; see catalog/modules.json depended_on_by; regen: python3 tests/_manifest_gen.py --write).

A few things only a person decides, because an agent that decides them can lose notes:
on which branch a memory is kept, or that a text is thrown away that lies nowhere else.
No variable and no option switches this off, or an agent would find it and use it.
"""

import os
import sys

#: What Claude Code and Codex set for every command that a chat starts.
CHAT_MARKS = ("CLAUDE_CODE_SESSION_ID", "CODEX_THREAD_ID")


def _is_terminal(stream):
    try:
        return stream is not None and stream.isatty()
    except ValueError:  # it is closed
        return False


def is_person_terminal():
    """True if input and error output are a terminal, and no chat has started this."""
    return (_is_terminal(sys.stdin) and _is_terminal(sys.stderr)
            and not any(os.environ.get(mark) for mark in CHAT_MARKS))


def asked(question):
    """Put a question to the person -> True only for a typed "yes"."""
    sys.stderr.write(question)
    sys.stderr.flush()
    return sys.stdin.readline().strip().lower() == "yes"


_EXPORTS = [
    "CHAT_MARKS",
    "asked",
    "is_person_terminal",
]

__all__ = list(_EXPORTS)
