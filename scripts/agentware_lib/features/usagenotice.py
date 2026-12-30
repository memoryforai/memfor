"""agentware_lib.features.usagenotice — the question about the usage numbers (layer: features).

Owns: ask(), which shows what memfor counts and asks the person whether that is all right;
the words of it; which typed answer means what; what is shown where nobody can answer.
Does NOT own: whether somebody is still to be asked, and what a yes or a no does
(agentware_lib.ops.metrics.usageswitch and usageconsent); the option that changes the answer later
(agentware_lib.features.configcmd); the record of the installation, which the same yes lets
go (agentware_lib.features.installrecord, which calls this module and is not imported here).
Layer deps: features -> ops.metrics (usageconsent, usageswitch), DOWNWARD.
Fan-in: 1 (modules that import this; see catalog/modules.json depended_on_by; regen: python3 tests/_manifest_gen.py --write).

Yes is preset: Enter means yes. So only a line that a person typed is an answer, and
everything else (no terminal, the end of the input, Ctrl+C, two answers that mean nothing)
leaves the choice at not-asked, which counts nothing.

While the main switch is off nothing here prints or reads anything.
"""

import sys

import agentware_lib.ops.metrics.usageconsent as usageconsent
import agentware_lib.ops.metrics.usageswitch as usageswitch

try:
    import msvcrt as _console
    _terminal = None
except ImportError:  # macOS and Linux
    _console = None
    import termios as _terminal

#: Needs a yes of the makers of memfor, word by word, before the main switch is on. A test
#: holds a copy.
NOTICE = """\
memfor counts how it is used, so that we can make it better: how many searches, notes,
plans and loops, how loops ended, what kind of errors came up, which models and how many
tokens. With it go the version of memfor, the system and how the installation went.
Never your chats, notes, code, commands, file names or your name.
See all numbers: scripts/agentware metrics --summary
Stop at any time: scripts/agentware config --set-usage-metrics off"""
QUESTION = "Is that all right?"

#: For whoever reads it: a person, or an agent that has to ask one.
LATER = """\
Nothing is counted before the person at this computer has answered, with one of these:
  yes: scripts/agentware config --set-usage-metrics on
  no:  scripts/agentware config --set-usage-metrics off"""

_ANSWERS = {"": usageswitch.YES, "y": usageswitch.YES, "yes": usageswitch.YES,
            "n": usageswitch.NO, "no": usageswitch.NO}


def _somebody_there():
    """Input and output both a terminal. The empty device of Windows says so too; its end
    of the input is no answer."""
    try:
        return sys.stdin.isatty() and sys.stdout.isatty()
    except (AttributeError, ValueError):  # there is none, or it is closed
        return False


def _forget_typed():
    """Throw away what was typed before the question stood there: an Enter that was meant for
    something else would be a yes."""
    if _console is not None:
        while _console.kbhit():
            _console.getwch()
        return
    try:
        _terminal.tcflush(sys.stdin.fileno(), _terminal.TCIFLUSH)
    except _terminal.error as exc:  # not an OSError
        raise OSError(str(exc)) from exc


def _typed():
    """yes or no, or None if there is no clear answer. Asks twice at most."""
    for again in (True, False):
        try:
            _forget_typed()
            line = input(QUESTION + " [Y/n] ")
        except (EOFError, KeyboardInterrupt, OSError, ValueError):
            print()
            return None
        answer = _ANSWERS.get(line.strip().lower())
        if answer or not again:
            return answer
        print("Please type y or n.")


def _saved(answer):
    """Save it; True if it holds now: a yes with its proof, a no in the person's file. The
    deleting after a no may fail: nothing is counted any more, and the next command goes on."""
    if answer == usageswitch.YES:
        return usageconsent.switch_on() == ""
    try:
        usageconsent.switch_off()
    except OSError:
        pass
    return usageswitch.own_choice() == answer


def ask():
    """Ask the person if nobody did yet, and save the answer. Returns yes, no or not-asked.

    For whoever has a person in front of him: the setup, and until then `register-install`.
    It never raises because of an answer or a file, so an installation goes on.
    """
    if not usageswitch.to_ask():
        return usageswitch.choice()
    print(NOTICE)
    if not _somebody_there():
        print("%s\n%s\n" % (QUESTION, LATER))
        return usageswitch.NOT_ASKED
    answer = _typed()
    if answer is None:
        print("%s\n" % LATER)
        return usageswitch.NOT_ASKED
    if not _saved(answer):
        print("Your answer could not be saved, so nothing is counted.\n")
        return usageswitch.NOT_ASKED
    print("Thank you, your answer is saved.\n")
    return answer


_EXPORTS = [
    "NOTICE",
    "QUESTION",
    "LATER",
    "ask",
]
__all__ = list(_EXPORTS)
