"""agentware_lib.features.setupharness — Claude Code or Codex is made ready for memfor (layer: features).

Owns: there(), which of the two are on this computer; set_up(), which enters one in the
settings, and as the default if there is none yet.
Does NOT own: what a start hands over to it (agentware_lib.ops.harnessopts, codexopts);
the settings themselves (agentware_lib.core.config.mysettings); the sentences
(agentware_lib.core.saysetup).
Layer deps: features -> core, ops.
Fan-in: 0 (modules that import this; see catalog/modules.json depended_on_by; regen: python3 tests/_manifest_gen.py --write).
"""

import os

import agentware_lib.core.config.mysettings as mysettings
import agentware_lib.core.saystart as saystart
import agentware_lib.ops.gitenv as gitenv
from agentware_lib.core.saysetup import Stop


def there():
    """{name: full path of its program} for those on the PATH of this terminal."""
    found = {name: gitenv.find_program(name, os.environ) for name in saystart.HARNESSES}
    return {name: path for name, path in found.items() if path}


def set_up(name):
    """Enter this harness, and as the default if there is none -> the texts for the
    person. Stop if its program is not there."""
    program = there().get(name)
    if program is None:
        raise Stop("program missing", harness=saystart.HARNESSES[name])

    def edit(data):
        mysettings.enter_harness(data, name, program)
        if not data.get("default", {}).get("harness"):
            mysettings.choose_default(data, harness=name)

    mysettings.change(edit, create=True)
    return []


_EXPORTS = [
    "there",
    "set_up",
]

__all__ = list(_EXPORTS)
