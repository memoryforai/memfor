"""The parity probes of memfor's count of its own use.

Split out of `_parity_mutation_rows.py`, which merges this table into
`MUTATION_PROBES`. The modules of this feature come in several parts, each with a
row of its own, and they are changed together. Same grammar, same rule:
`python3 tests/_parity_sweep.py --row <id>` must print `PASS`.
"""

USAGE_PROBES = {
    "mod:unit:usageswitch": {
        "kind": "replace",
        "path": "scripts/agentware_lib/ops/metrics/usageswitch.py",
        "find": "MAIN_SWITCH = False",
        "replace": "MAIN_SWITCH = True",
    },
    "mod:unit:usageconsent": {
        "kind": "replace",
        "path": "scripts/agentware_lib/ops/metrics/usageconsent.py",
        "find": "usageswitch.own_choice() == usageswitch.NO and numbers_left()",
        "replace": "numbers_left()",
    },
    "mod:unit:usagecount": {
        "kind": "replace",
        "path": "scripts/agentware_lib/ops/metrics/usagecount.py",
        "find": "_fingerprint(event[name], state[\"key\"])",
        "replace": "event[name]",
    },
    "mod:unit:usageday": {
        "kind": "replace",
        "path": "scripts/agentware_lib/ops/metrics/usageday.py",
        "find": "for pause in pauses if pause <= BREAK_SECONDS",
        "replace": "for pause in pauses",
    },
    "mod:unit:usageloops": {
        "kind": "replace",
        "path": "scripts/agentware_lib/ops/metrics/usageloops.py",
        "find": "end.plan == plan and end.outcome not in REFUSED",
        "replace": "end.plan == plan",
    },
    "mod:unit:usagechats": {
        "kind": "replace",
        "path": "scripts/agentware_lib/ops/metrics/usagechats.py",
        "find": "    if label is None or plan is None:",
        "replace": "    if label is None:",
    },
    "mod:unit:usageplans": {
        "kind": "replace",
        "path": "scripts/agentware_lib/ops/metrics/usageplans.py",
        "find": "for at, _old, new in changes if at < moment",
        "replace": "for at, _old, new in changes",
    },
    "mod:unit:usagefailures": {
        "kind": "replace",
        "path": "scripts/agentware_lib/ops/metrics/usagefailures.py",
        "find": "failed = wrong and not refused",
        "replace": "failed = wrong",
    },
    "mod:unit:usagenotes": {
        "kind": "replace",
        "path": "scripts/agentware_lib/ops/metrics/usagenotes.py",
        "find": "bool(_READS.search(piece.bare)) and not _WRITES.search(piece.bare)",
        "replace": "bool(_READS.search(piece.bare))",
    },
    "mod:unit:usagejoined": {
        "kind": "replace",
        "path": "scripts/agentware_lib/ops/metrics/usagejoined.py",
        "find": "if mark in written and chat.begun > written[mark]:",
        "replace": "if mark in written:",
    },
    "mod:unit:usagecards": {
        "kind": "replace",
        "path": "scripts/agentware_lib/ops/metrics/usagecards.py",
        "find": "        if after > NEAR:",
        "replace": "        if False:",
    },
    "mod:unit:usagemessage": {
        "kind": "replace",
        "path": "scripts/agentware_lib/ops/metrics/usagemessage.py",
        "find": "name in form and _fits(form[name], found)",
        "replace": "name not in form or _fits(form[name], found)",
    },
    "mod:unit:usagesource": {
        "kind": "replace",
        "path": "scripts/agentware_lib/ops/metrics/usagesource.py",
        "find": "_PUBLIC.fullmatch(address.lower())",
        "replace": "_PUBLIC.match(address.lower())",
    },
    "mod:unit:usagedue": {
        "kind": "replace",
        "path": "scripts/agentware_lib/ops/metrics/usagedue.py",
        "find": "end.replace(tzinfo=_ZONE).astimezone(_UTC)",
        "replace": "end.replace(tzinfo=_UTC)",
    },
    "mod:unit:usagesend": {
        "kind": "replace",
        "path": "scripts/agentware_lib/features/usagesend.py",
        "find": "usageswitch.sending() and usagedue.known(own_id)",
        "replace": "usageswitch.sending()",
    },
    "mod:unit:usagenotice": {
        "kind": "replace",
        "path": "scripts/agentware_lib/features/usagenotice.py",
        "find": "            print()\n            return None",
        "replace": "            line = \"\"",
    },
}
