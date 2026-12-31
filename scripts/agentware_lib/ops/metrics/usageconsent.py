"""agentware_lib.ops.metrics.usageconsent — what a yes and a no about the usage numbers do (layer: ops).

Owns: switch_on(), which saves the yes and makes its proof, the file state.json; switch_off(),
which saves the no and deletes everything that was counted; clean_up(), which finishes a no that
was typed into the file; after a new yes, ending the stop of the server.
Does NOT own: what counts as a yes, the folder, its lock and its files (the sibling usageswitch);
the question (agentware_lib.features.usagenotice); the option `config --set-usage-metrics`
(agentware_lib.features.configcmd); the writer of config.env (agentware_lib.core.config).
Layer deps: ops -> core (config, dates, filelock), DOWNWARD; the sibling usageswitch, same layer.
Fan-in: 0 (modules that import this; see catalog/modules.json depended_on_by; regen: python3 tests/_manifest_gen.py --write).

A no has to hold in every case. So switch_off() does both things, each also if the other one
fails, and says in a sentence what it could not do. Nothing is ever written or deleted in a
folder that memfor did not make (usageswitch.trouble()).
"""

import contextlib
import os
import uuid

import agentware_lib.core.config as config
import agentware_lib.core.dates as dates
import agentware_lib.core.filelock as filelock
import agentware_lib.ops.metrics.usageswitch as usageswitch


# --- deleting ----------------------------------------------------------------
def _forget(proof_first=False, seconds=usageswitch.CLEAR_SECONDS):
    """Delete everything that was counted; True if nothing of it is left. Only if there is no
    usageswitch.trouble().

    The proof goes last: if this is stopped half way, the next command goes on. It goes first
    if the no does not stand in the file. Without the lock it deletes too: a promise to delete
    does not depend on it.
    """
    folder, proof = usageswitch.folder(), usageswitch._state_path()
    if not os.path.isdir(folder) or not os.listdir(folder):
        return True
    done = True
    with usageswitch.held(seconds):
        for path in sorted(usageswitch._files(usageswitch._NUMBERS),
                           key=lambda path: (path == proof) != proof_first):
            try:
                filelock.retry_busy(os.remove, path)
            except FileNotFoundError:
                pass
            except OSError:
                done = False
    try:
        with contextlib.suppress(FileNotFoundError):
            filelock.retry_busy(os.remove, os.path.join(folder, usageswitch._LOCK_NAME))
        os.rmdir(folder)
    except OSError:
        pass  # something that is not ours lies there, or somebody waits for the lock
    return done


def numbers_left():
    """Does something that was counted still lie in our folder?"""
    return bool(usageswitch._files(usageswitch._NUMBERS)) and not usageswitch.trouble()


def clean_up():
    """After a no that was typed into the file: delete what is left of before."""
    if usageswitch.own_choice() == usageswitch.NO and numbers_left():
        _forget(seconds=usageswitch.LOCK_SECONDS)


# --- the choice --------------------------------------------------------------
def _not_now(why=""):
    return "%s cannot be used now%s." % (usageswitch.folder(), why and " (%s)" % why)


def _save(word):
    """Write the choice; '' or why it does not stand in the file now."""
    try:
        config._set_config_value(usageswitch.CHOICE_KEY, word)
    except (OSError, ValueError) as exc:  # ValueError: a byte that is no text
        return "%s could not be written (%s)." % (config.HOME_CONFIG, type(exc).__name__)
    if usageswitch.own_choice() != word:
        return "%s holds another line with %s that says something else." % (
            config.HOME_CONFIG, usageswitch.CHOICE_KEY)
    return ""


def _prove():
    """Make the state, the proof of the yes, unless there is one; '' or why there is none."""
    with usageswitch.held(usageswitch.CLEAR_SECONDS, make=True) as ours:
        if ours and usageswitch._read_state() is None:
            usageswitch._write_state({
                "since": dates.utc_now_iso(), "key": os.urandom(32).hex(),
                "id": str(uuid.uuid4()), "memories": {}})
    return "" if ours else _not_now()


def _go_on():
    """A new yes of the person ends the stop of the server; '' or why it did not."""
    if not usageswitch._stopped():
        return ""
    with usageswitch.held(usageswitch.CLEAR_SECONDS) as ours:
        if ours:
            saved = usageswitch.read_sent()
            saved.pop(usageswitch.STOP, None)
            usageswitch.write_sent(saved)
    return "" if ours else _not_now()


def switch_on():
    """Save the yes and make its proof; '' or a sentence that says why it is not on.

    A new yes begins anew; one that was there only ends a stop of the server. While the main
    switch is closed there is no proof: nobody has seen yet what is counted, so the question
    comes when it is open.
    """
    wrong = usageswitch.trouble()
    if wrong:
        return wrong
    try:
        if usageswitch.own_choice() == usageswitch.YES and usageswitch.saved_state():
            return _go_on()
        if not _forget():
            return "Older numbers in %s could not be deleted." % usageswitch.folder()
        return _save(usageswitch.YES) or (_prove() if usageswitch.gate_open() else "")
    except OSError as exc:
        return _not_now(type(exc).__name__)


def switch_off():
    """Save the no and delete the numbers, each also if the other fails; '' or a sentence
    that says what is still there."""
    if not os.path.isabs(config.HOME_CONFIG):
        return usageswitch.trouble()  # never into a folder of the project
    left = [_save(usageswitch.NO)]
    wrong = usageswitch.trouble()
    if wrong:
        left.append(wrong)
    elif not _forget(proof_first=bool(left[0])):
        left.append("Not all numbers could be deleted. Run the command again, or delete "
                    "this folder: %s" % usageswitch.folder())
    return " ".join(filter(None, left))


_EXPORTS = [
    "numbers_left",
    "clean_up",
    "switch_on",
    "switch_off",
]
__all__ = list(_EXPORTS)
