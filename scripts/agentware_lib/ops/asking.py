"""agentware_lib.ops.asking — a question to the person at the terminal (layer: ops).

Owns: can_ask(), whether a person can answer here at all; yes() and number(), one
question and its answer.
Does NOT own: the words of a question (agentware_lib.core.saysetup); what a command does
where nobody can be asked (the command).
Layer deps: ops -> core (personterminal, saysetup).
Fan-in: 0 (modules that import this; see catalog/modules.json depended_on_by; regen: python3 tests/_manifest_gen.py --write).

The question goes to the error output, like every sentence of memfor. Whoever ends the
input or presses Ctrl-C has said no.
"""

import sys

import agentware_lib.core.personterminal as personterminal
import agentware_lib.core.saysetup as saysetup

_TRIES = 3


def can_ask():
    """Is there a person who reads the question and can type an answer?"""
    return personterminal.is_person_terminal()


def _typed(ask):
    """One answer without its spaces, None if there is none."""
    sys.stderr.write(ask)
    sys.stderr.flush()
    try:
        said = sys.stdin.readline()
    except KeyboardInterrupt:
        said = ""
    if not said:
        sys.stderr.write("\n")
        return None
    return said.strip().lower()


def yes(question):
    """Ask; an empty line is no answer. Nothing understood means no."""
    sys.stderr.write(question + "\n")
    for _ in range(_TRIES):
        said = _typed(saysetup.told("yes or no"))
        if said is None or said in ("n", "no"):
            return False
        if said in ("y", "yes"):
            return True
    return False


def number(question, most):
    """Ask for one of `most` rows -> its number from 1 on, None without an answer."""
    sys.stderr.write(question + "\n")
    for _ in range(_TRIES):
        said = _typed(saysetup.told("a number", n=most))
        if said is None:
            return None
        if said.isdecimal() and 1 <= int(said) <= most:
            return int(said)
    return None


_EXPORTS = [
    "can_ask",
    "yes",
    "number",
]

__all__ = list(_EXPORTS)
