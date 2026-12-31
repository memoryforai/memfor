"""Shared base for the tests of the usage counter: a home of its own.

Underscore-prefixed so `unittest discover` never collects it. HOME, USERPROFILE and
`config.HOME_CONFIG` point into a temporary folder, and every variable the counter
reads is taken away, so no test sees or changes the settings of the real person. No counted
command starts the sending: a test of it takes RUNNING_KEY away itself.
"""

from tests._paths import REPO_ROOT

import functools
import os
import sys
import tempfile
import unittest
from unittest import mock

SCRIPTS = os.path.join(REPO_ROOT, "scripts")
if SCRIPTS not in sys.path:
    sys.path.insert(0, SCRIPTS)

import agentware_lib.core.config as config  # noqa: E402
import agentware_lib.ops.metrics.usageconsent as usageconsent  # noqa: E402
import agentware_lib.ops.metrics.usagedue as usagedue  # noqa: E402
import agentware_lib.ops.metrics.usagesource as usagesource  # noqa: E402
import agentware_lib.ops.metrics.usageswitch as usageswitch  # noqa: E402


def link_folder(target, link):
    """A link to a folder; on Windows a junction, which needs no special right."""
    if os.name == "nt":
        import _winapi
        _winapi.CreateJunction(target, link)
    else:
        os.symlink(target, link, target_is_directory=True)


@functools.lru_cache(maxsize=None)
def names_on_disk():
    """The names of our source as if all of it was public: a checkout that runs the tests may
    have no public main branch. What is public is tested in test_usagesource.py."""
    package = os.path.join(SCRIPTS, "agentware_lib")

    def files():
        for folder, _folders, names in os.walk(package):
            for name in names:
                path = os.path.join(folder, name)
                with open(path, "rb") as f:
                    yield os.path.relpath(path, package).replace(os.sep, "/"), f.read()

    return usagesource._names_in(files())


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
                mock.patch.object(usagesource, "names", lambda _target: names_on_disk()),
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
        """The main switch open, a yes, and its proof; a state that is there stays."""
        self.write(self.home_config, "%s=1\n%s=yes\n"
                   % (usageswitch.GATE_KEY, usageswitch.CHOICE_KEY))
        self.assertEqual(usageconsent._prove(), "")

    def state(self):
        """What an event gets: the state."""
        with usageswitch.held() as ours:
            self.assertTrue(ours)
            return usageswitch.current_state()
