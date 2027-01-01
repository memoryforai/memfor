"""agentware_lib.features.usagenotice — the question about the usage numbers (layer: features).

Owns: ask(), which shows what memfor sends of its own use and asks the person whether that is
all right; the words of it; which typed answer means what; what is shown where no person can
answer.
Does NOT own: whether somebody is still to be asked, and what a yes or a no does
(agentware_lib.ops.metrics.usageconsent); the choice itself (the sibling usageswitch); how a person is told from a program
(agentware_lib.core.personterminal); the option that changes the answer later, which shows the
same words (agentware_lib.features.configcmd); the record of the installation, which the same yes lets
go (agentware_lib.features.installrecord, which calls this module and is not imported here).
Layer deps: features -> core (personterminal) and ops.metrics (usageconsent, usageswitch),
DOWNWARD.
Fan-in: 1 (modules that import this; see catalog/modules.json depended_on_by; regen: python3 tests/_manifest_gen.py --write).

Yes is preset: Enter means yes. So only a line that a person typed is an answer, and
everything else (no terminal, a command that a chat or an automatic build has started, the end
of the input, Ctrl+C, two answers that mean nothing) leaves the choice at not-asked, which
counts nothing.

While the main switch is off nothing here prints or reads anything.
"""

import os
import sys

import agentware_lib.core.personterminal as personterminal
import agentware_lib.ops.metrics.usageconsent as usageconsent
import agentware_lib.ops.metrics.usageswitch as usageswitch

try:
    import msvcrt as _console
    _terminal = None
except ImportError:  # macOS and Linux
    _console = None
    import termios as _terminal

#: Needs a yes of the makers of memfor, word by word, before the main switch is on. A test
#: holds a copy, and wants a word in it for each field that is sent.
NOTICE = """\
memfor sends its makers once a day how it is used, so that they can make it better:
how many chats, searches, notes, plans, tasks and loops, how loops and their reviews
ended, what kind of errors came up, which models and which skills of memfor, how many
tokens, how long things took, and roughly how large your team is (1, 2 to 5, 6 to 20, or
more).
With it go random numbers instead of your name, the version of memfor, the system and the
kind of processor, which agent and which Python you have, when and how memfor was
installed, which programs were missing then, and this answer.
Never your chats, notes, code, what you typed, file names or your name. If a loop failed,
the name of a common program such as npm can be in it.
See exactly what is sent of a day: scripts/agentware register-install --day YYYY-MM-DD
Stop at any time: scripts/agentware config --set-usage-metrics off"""
QUESTION = "Is that all right?"

#: For whoever reads it: a person, or an agent that has to ask one.
LATER = """\
Nothing is counted or sent before the person at this computer has answered, with one of:
  yes: scripts/agentware config --set-usage-metrics on
  no:  scripts/agentware config --set-usage-metrics off"""

#: GitHub and most other automatic builds set it, and some of them have a terminal.
_BUILD_KEY = "CI"

_ANSWERS = {"": usageswitch.YES, "y": usageswitch.YES, "yes": usageswitch.YES,
            "n": usageswitch.NO, "no": usageswitch.NO}


def _somebody_there():
    """Does a person see the words and type the answer? An agent that runs the command in a
    terminal would press Enter for them. The empty device of Windows says that it is a terminal
    too; its end of the input is no answer."""
    try:
        return (personterminal.is_person_terminal() and sys.stdout.isatty()
                and not os.environ.get(_BUILD_KEY))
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
    if not usageconsent.to_ask():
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
        print("Your answer could not be saved, so nothing is counted or sent.\n")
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
