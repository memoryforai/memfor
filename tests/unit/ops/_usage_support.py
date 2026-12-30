"""Shared base for the tests of the usage counter: a home of its own.

Underscore-prefixed so `unittest discover` never collects it. HOME, USERPROFILE and
`config.HOME_CONFIG` point into a temporary folder, and every variable the counter
reads is taken away, so no test sees or changes the settings of the real person. No counted
command starts the sending: a test of it takes RUNNING_KEY away itself.
"""

from tests._paths import REPO_ROOT

import os
import sys
import tempfile
import unittest
from unittest import mock

SCRIPTS = os.path.join(REPO_ROOT, "scripts")
if SCRIPTS not in sys.path:
    sys.path.insert(0, SCRIPTS)

import agentware_lib.core.config as config  # noqa: E402
import agentware_lib.ops.metrics.usagedue as usagedue  # noqa: E402
import agentware_lib.ops.metrics.usageswitch as usageswitch  # noqa: E402


def link_folder(target, link):
    """A link to a folder; on Windows a junction, which needs no special right."""
    if os.name == "nt":
        import _winapi
        _winapi.CreateJunction(target, link)
    else:
        os.symlink(target, link, target_is_directory=True)


class UsageHomeTestCase(unittest.TestCase):

    def setUp(self):
        folder = tempfile.TemporaryDirectory(prefix="aw_usage_")
        self.addCleanup(folder.cleanup)
        self.base = os.path.realpath(folder.name)
        self.settings = os.path.join(self.base, ".agentware")
        self.home_config = os.path.join(self.settings, "config.env")
        self.checkout_config = os.path.join(self.base, "checkout", "config.env")
        self.usage = os.path.join(self.settings, "usage")
        for patch in (
                mock.patch.dict(os.environ, {"HOME": self.base,
                                             "USERPROFILE": self.base}),
                mock.patch.object(config, "HOME_CONFIG", self.home_config),
                mock.patch.object(config, "REPO_CONFIG", self.checkout_config),
                mock.patch.object(config, "CONFIG_PATHS",
                                  (self.home_config, self.checkout_config))):
            patch.start()
            self.addCleanup(patch.stop)
        for key in (usageswitch.GATE_KEY, usageswitch.CHOICE_KEY,
                    usageswitch.EMIT_KEY, usageswitch.SERVER_KEY):
            os.environ.pop(key, None)  # mock.patch.dict puts it back
        os.environ[usagedue.RUNNING_KEY] = "1"

    def write(self, path, text):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)
        return path

    def read(self, path):
        with open(path, encoding="utf-8") as f:
            return f.read()

    def both_on(self):
        """Both switches on, the way a trial of ours sets them."""
        self.write(self.home_config, "%s=1\n%s=yes\n"
                   % (usageswitch.GATE_KEY, usageswitch.CHOICE_KEY))

    def state(self):
        """What an event gets: the state, made if it is not there."""
        with usageswitch.held() as ours:
            self.assertTrue(ours)
            return usageswitch.current_state()
