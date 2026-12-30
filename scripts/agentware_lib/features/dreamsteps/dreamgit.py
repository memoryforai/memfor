"""agentware_lib.features.dreamsteps.dreamgit -- what the dream steps ask git and the saver before they work, and how an answer fits into the journal (layer: features).

Owns: _dream_open_work, the sentence about a rebase, a merge or a clash that a person
has open in the memory; _dream_short_head, the commit a memory stands at; _dream_said,
the sentences of the saver as one-line entries of a step's result.
Does NOT own: any write to git. The night saves, receives and sends through the saver
like everybody else (agentware_lib.ops.staging, agentware_lib.ops.typedword), and
tests/gates/test_one_git_writer.py holds that. The package repository is never asked for
anything here (see the RETIRED note in dreamsteps.stepkbpull); the steps themselves ->
dreamsteps.step<step>. See catalog/modules.json.
Layer deps: core (gitio BY NAME, say) + ops (gitenv, saverundo), all DOWNWARD. No sibling
of the package is imported, so it cannot cycle.
Fan-in: 3 (modules that import this; see catalog/modules.json depended_on_by; regen: python3 tests/_manifest_gen.py --write).
Determinism: it only looks (INV-2). Open work belongs to the person: it is named, and
nothing here ends it or says how to give it up.
"""

import agentware_lib.core.say as say
import agentware_lib.ops.gitenv as gitenv
import agentware_lib.ops.saverundo as saverundo

from agentware_lib.core.gitio import _git


def _dream_open_work(kdir):
    """What a person has open in this memory, in one line, or None.

    Meanwhile nothing can be saved, and the files may be half of one side and half of
    the other.
    """
    clone = gitenv.Clone(kdir)
    work = saverundo.opened(clone) if clone.known else None
    if work is None:
        return None
    return _dream_said([say.saved(work.refusal.situation, **work.refusal.parts)])[0]


def _dream_short_head(kdir):
    """The commit that the memory stands at, short, or "?" if git cannot say."""
    head = _git(kdir, "rev-parse", "--short", "HEAD")
    return head.stdout.strip() if head.returncode == 0 else "?"


def _dream_said(sentences):
    """Sentences of the saver, one line each: a journal entry has one line per step."""
    return [" ".join(sentence.split()) for sentence in sentences]


_EXPORTS = [
    "_dream_open_work",
    "_dream_short_head",
    "_dream_said",
]
