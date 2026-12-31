"""The curated parity rows of memfor's count of its own use.

Split out of `tests/_parity_curated.py`, which takes them into `CURATED_ROWS` and stays
the ONE name every consumer imports. The modules of this feature are changed together;
their probes stand in `_parity_usage_probes.py`. A new module of the feature gets its row
here, and `agentware scaffold new` goes on appending to `_parity_curated.py`.
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))

from _parity_merge_rows import LOCAL, _row  # noqa: E402

USAGE_ROWS = [
    _row("mod:unit:usageswitch", "modularity",
         "The switches of memfor's count of its own use own their module "
         "(`agentware_lib.ops.metrics.usageswitch`): shipped off, only a yes with its "
         "proof counts, no variable and no file of a checkout can switch it on, and a "
         "folder that memfor did not make is never used",
         LOCAL, 73, "tests.unit.ops.test_usageswitch",
         "ship the main switch on: people would be counted who were never asked"),
    _row("mod:unit:usageconsent", "modularity",
         "What a yes and a no about the usage numbers do owns its module "
         "(`agentware_lib.ops.metrics.usageconsent`): a no holds wherever it stands and "
         "whatever goes wrong while it is saved, only a clear no deletes, and only what "
         "memfor made",
         LOCAL, 73, "tests.unit.ops.test_usageconsent",
         "delete although no clear no stands there: a slip in the file would cost the "
         "numbers"),
    _row("mod:unit:usagecount", "modularity",
         "The counter of memfor's own use owns its module "
         "(`agentware_lib.ops.metrics.usagecount`): one line for each command that "
         "counts, no word of the person in it, and a command ends the same way "
         "whether it was counted or not",
         LOCAL, 73, "tests.unit.ops.test_usagecount",
         "write the path of a plan in place of its fingerprint: names of projects "
         "would lie in the folder"),
    _row("mod:unit:usageday", "modularity",
         "The summary of a day of memfor's own use owns its module "
         "(`agentware_lib.ops.metrics.usageday`): it only reads, breaks of more than "
         "five minutes are no time of a plan, and a day with a line missing is not "
         "called complete",
         LOCAL, 73, "tests.unit.ops.test_usageday",
         "count the breaks too: a plan left open over lunch would take hours"),
    _row("mod:unit:usageloops", "modularity",
         "How the loops of a memory went owns its module "
         "(`agentware_lib.ops.metrics.usageloops`): each loop that was counted is one "
         "run with one end, a loop refused before it begins never closes another run, "
         "and nothing that happened after the day is looked at",
         LOCAL, 73, "tests.unit.ops.test_usageloops",
         "let a refused loop end an open run: a loop that went well would be counted "
         "as refused"),
    _row("mod:unit:usagechats", "modularity",
         "Which chat is what owns its module "
         "(`agentware_lib.ops.metrics.usagechats`): a step of a loop is known by the "
         "loop's own prompt and the plan named in it, each message counts once with "
         "the helpers included, and no private name of a model comes out",
         LOCAL, 73, "tests.unit.ops.test_usagechats",
         "take a chat for a step of a loop although it names no plan: a person who "
         "types the same first words would be counted as a loop"),
    _row("mod:unit:usageplans", "modularity",
         "What became of the plans owns its module "
         "(`agentware_lib.ops.metrics.usageplans`): each plan is decided once, on one "
         "day, by what had happened until then, and its tasks count once however many "
         "loops worked on it",
         LOCAL, 73, "tests.unit.ops.test_usageplans",
         "take the status a plan has today: a plan cancelled later would change a day "
         "that is over"),
    _row("mod:unit:usagefailures", "modularity",
         "What the agent did and what failed owns its module "
         "(`agentware_lib.ops.metrics.usagefailures`): each action counts once, a no of "
         "the person or of a rule is no failure, what the agent sent before it knew of a "
         "failure is not what it did next, and no text is kept",
         LOCAL, 73, "tests.unit.ops.test_usagefailures",
         "count a refusal as a failure: a person who says no would look like an agent "
         "that makes mistakes"),
    _row("mod:unit:usagenotes", "modularity",
         "Which notes and skills were used owns its module "
         "(`agentware_lib.ops.metrics.usagenotes`): a note counts as opened only by a "
         "piece of a command that reads and does not write, as found only if the agent "
         "knew the answer of the search, and no name of a note or of an own skill comes "
         "out",
         LOCAL, 73, "tests.unit.ops.test_usagenotes",
         "take a command that writes a note for one that reads it: a memory that is "
         "only filled would look like one that is used"),
    _row("mod:unit:usagejoined", "modularity",
         "The numbers that need two parts of the metrics own their module "
         "(`agentware_lib.ops.metrics.usagejoined`): a learning of a loop counts as "
         "opened later only in a chat that began after it was saved, once, on the first "
         "day, and no name of a note comes out",
         LOCAL, 73, "tests.unit.ops.test_usagejoined",
         "count the chat that saved the learning: a loop that reads its own note again "
         "would look like a memory that helps later"),
    _row("mod:unit:usagecards", "modularity",
         "The card of a loop that did not finish owns its module "
         "(`agentware_lib.ops.metrics.usagecards`): one card for each such loop, a failed "
         "action stands on it only if the loop ended right after it, and every value is a "
         "number or a word from a fixed list",
         LOCAL, 73, "tests.unit.ops.test_usagecards",
         "name the last failure however long ago it was: the card would give a wrong "
         "reason for a loop that had repaired it"),
    _row("mod:unit:usagemessage", "modularity",
         "What a daily message may hold owns its module "
         "(`agentware_lib.ops.metrics.usagemessage`): every key, word and number stands in "
         "one closed form, and a message with anything else is refused as a whole",
         LOCAL, 73, "tests.unit.ops.test_usagemessage",
         "leave a key that is not in the form alone: a name could leave the PC in it"),
    _row("mod:unit:usagesource", "modularity",
         "What of a copy of memfor is public owns its module "
         "(`agentware_lib.ops.metrics.usagesource`): a name or a number leaves the PC only "
         "if it stands in a commit of our public main branch, whatever the person changed, "
         "added or tagged",
         LOCAL, 73, "tests.unit.ops.test_usagesource",
         "look for the address of our repository only at the beginning: the names of a "
         "private one that is called alike would leave the PC"),
    _row("mod:unit:usagedue", "modularity",
         "Which day is sent and when owns its module (`agentware_lib.ops.metrics.usagedue`): "
         "a day is over on both clocks, the sending starts at most once a day, and after a no "
         "no answer is written",
         LOCAL, 73, "tests.unit.ops.test_usagedue",
         "forget the clock of the PC: west of UTC-6 each day would wait until the next one"),
    _row("mod:unit:usagesend", "modularity",
         "Making the daily messages and handing them over owns its module "
         "(`agentware_lib.features.usagesend`): right before each message the switches and "
         "the id are asked again",
         LOCAL, 73, "tests.unit.features.test_usagesend",
         "do not ask for the id again: a message could leave after a no and a new yes"),
    _row("mod:unit:usagenotice", "modularity",
         "The question about the usage numbers owns its module "
         "(`agentware_lib.features.usagenotice`): only a line that a person typed at a "
         "terminal is an answer, and nobody is asked while the main switch is off",
         LOCAL, 73, "tests.unit.features.test_usagenotice",
         "take the end of the input for Enter: a run without a person would say yes"),
]
