"""One bash that answers case after case for `test_record_twin.py`."""

from tests._paths import REPO_ROOT
from tests.unit.core import _session_support  # noqa: F401  it finds our modules

import os
import shutil
import subprocess
import sys
import tempfile
import threading

import agentware_lib.core.gitio as gitio  # noqa: E402

BASH = gitio.git_bash() if os.name == "nt" else (
    "/bin/bash" if sys.platform == "darwin" else shutil.which("bash"))  # a Mac's own, 3.2
UTF8 = "en_US.UTF-8" if sys.platform == "darwin" else "C.UTF-8"
TWIN = os.path.join(REPO_ROOT, "scripts", "aw-record").replace("\\", "/")

#: What a hook will do, once for each case: `real` or what Python would say, then the
#: variables that change. The last word of an answer is what bash finds out alone.
ASK = """
set -euo pipefail
. "$1"
. "${1%/*}/hooks/python.sh"
eval "real_$(declare -f aw_find_python)"
python=''
aw_find_python() {
  if [ "$said_before" != real ]; then AW_PYTHON=stand_in; return; fi
  AW_PYTHON=$python
  real_aw_find_python && python=$AW_PYTHON
}
stand_in() { printf '%s' "$said_before"; }
while IFS= read -r -d '' said_before; do
  while IFS= read -r -d '' change && [ -n "$change" ]; do
    case $change in
      +*) export "${change#+}" ;;
      -*) unset "${change#-}" ;;
    esac
  done
  code=0
  aw_record || code=$?
  printf '%s\\0' "$code" "$AW_RECORD_WHY" "$AW_RECORD_MEMORY" "$AW_RECORD_TEAM_ID" "$AW_RECORD_SAYS"
  if [ -n "${MEMFOR_START:-}" ]; then
    _aw_record_trim "$MEMFOR_START"; _aw_record_path "$REPLY"
    LC_ALL=C _aw_record_look "$REPLY" || :
  fi
  printf '%s\\0' "$AW_RECORD_WHY"
done
"""


class Shell:
    """One bash that answers case after case."""

    def __init__(self, test):
        self.test, self.sent = test, {}
        self.errors = tempfile.TemporaryFile()
        self.process = subprocess.Popen(
            [BASH, "-c", ASK, "hook", TWIN], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=self.errors, cwd=test.tmp)
        test.addCleanup(self.end)

    def ask(self, said_before, env):
        """The six words of its answer. `env`: the variables that this case adds."""
        changes = []
        for name in sorted(set(self.sent) | set(env)):
            value = env.get(name, os.environ.get(name))
            if value is None:
                changes.append("-" + name)
            elif self.sent.get(name) != value:
                changes.append("+%s=%s" % (name, value))
        self.sent = dict(env)
        self.process.stdin.write(os.fsencode("\0".join([said_before] + changes + ["", ""])))
        self.process.stdin.flush()
        said, watch = b"", threading.Timer(60, self.process.kill)
        watch.start()
        try:
            while said.count(b"\0") < 6:
                more = self.process.stdout.read1(65536)
                if not more:
                    break
                said += more
        finally:
            watch.cancel()
        self.errors.seek(0)
        self.test.assertEqual((self.errors.read(), said.count(b"\0")), (b"", 6), said)
        return [os.fsdecode(word) for word in said.split(b"\0")[:-1]]

    def end(self):
        """It ends by itself when nothing more can come. To kill it is the last way: on
        Windows that hits only the program in front of the real bash.
        """
        try:
            self.process.stdin.close()
            self.process.wait(20)
        except (OSError, subprocess.TimeoutExpired):
            self.process.kill()
            self.process.wait()
        self.process.stdout.close()
        self.errors.close()
