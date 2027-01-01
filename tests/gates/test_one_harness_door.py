"""On Windows one place in the engine opens a chat: `startcmd.open_child`.

It waits until Claude Code or Codex has ended, and a wall by Windows, if there will be one,
is set there. So a new line that starts a program is red until somebody has said here what
it starts. A harness belongs through the door. The places that open one without it are
older or answer no person, and each says why.
"""

from tests._paths import REPO_ROOT

import ast
import glob
import os
import re
import unittest

LIB = "scripts/agentware_lib/"
DOOR = LIB + "ops/startcmd.py open_child"

#: What can open a harness, and why that is not the door.
HARNESS = {
    LIB + "ops/startcmd.py open_harness": "macOS and Linux; on Windows it calls the door",
    LIB + "features/setupharness.py _version": "asks for the version, opens no chat",
    LIB + "ops/codexopts.py _read_with_codex": "asks Codex for its settings, opens no chat",
    LIB + "ops/codexrules.py _allows": "asks Codex about a rule, opens no chat",
    LIB + "features/setupharness.py _try_chat": "one question of `memfor setup`, with a "
                                                "record; it is stopped after some seconds",
    LIB + "features/reviewagent.py _review_spawn_once": "the review of a run; the line is "
                                                      "from ops/runstart.py helper",
    LIB + "retrieval/bench/benchswe.py _run_swe_task": "a measurement in an empty copy",
}
#: What never is a harness: git, the scheduler, Python with a script of ours, a shell.
OTHER = {
    LIB + "core/foreignfolder.py": {"_ask_git"},
    LIB + "core/gitio.py": {"_git_capture", "_git", "git_bash", "_kill_tree", "_git_timed"},
    LIB + "core/livingprocs.py": {"_ask"},
    LIB + "features/dreamsched.py": {"_dream_install_schedule", "_dream_uninstall_schedule"},
    LIB + "features/dreamsteps/stephealthgate.py": {"_dream_hg_check_cron"},
    LIB + "features/fanout.py": {"_run_gate"},
    LIB + "features/graphdag/graphlane.py": {"_graph_spawn"},
    LIB + "features/installrecord.py": {"_ask_sender"},     # Python with our sender
    LIB + "features/pkgapply.py": {"_pkg_run_bounded", "_pkg_git_process_live",
                                   "_pkg_migrate_after_apply"},
    LIB + "knowledge/privacy.py": {"_package_files"},
    LIB + "ops/audit.py": {"_audit_tests_check", "_audit_gate_check"},
    LIB + "ops/fleet/fleetshard.py": {"resolve_steering_sha"},
    LIB + "ops/gitenv.py": {"git"},
    LIB + "ops/metrics/usagedue.py": {"start"},            # our own command, for the metrics
    LIB + "ops/metrics/usagesource.py": {"_ask"},          # git
    LIB + "ops/metricscmd.py": {"cmd_dashboard"},
    LIB + "ops/nightround.py": {"_visit"},
    LIB + "ops/programrun.py": {"_started"},      # who calls it stands in these lists too
    LIB + "ops/releasegate.py": {"_gate4_swe_task"},
    LIB + "ops/releasepreflight.py": {"_pkg_preflight_selftest", "g"},
    LIB + "ops/reviewremediate.py": {"_review_subprocess_rc"},
    LIB + "ops/hookadds.py": {"_start"},                   # a hook of the person
    LIB + "ops/saverundo.py": {"living", "_of_memfor"},
    LIB + "ops/scaffoldwire.py": {"regenerate"},
    LIB + "ops/shelllock.py": {"_broken"},
    LIB + "ops/tickcmd.py": {"_tick_install_schedule", "_tick_uninstall_schedule"},
    LIB + "retrieval/bench/benchswe.py": {"swe_score_task"},
    LIB + "retrieval/ledger.py": {"_record_test_passrate_detail"},
    LIB + "retrieval/regressiongate/abgate.py": {"_extract_head_scripts", "_ab_head_recall"},
    "scripts/hooks/codex-stream.py": {"_resolve_log_dir"},
}
#: The one shell file of a run that opens a harness (task 41).
SHELL = "scripts/loop/spawn.sh"

_SUBPROCESS = {"run", "Popen", "call", "check_call", "check_output", "getoutput",
               "getstatusoutput"}
#: ops.programrun: with that name nobody else may go past it.
_OUR_RUNNER = {("programrun", "run"), ("programrun", "answer"), ("programrun", "_started")}
_OS = re.compile(r"exec[lv]p?e?|spawn[lv]p?e?|posix_spawnp?|system|popen|startfile")
_RUNS = re.compile(r"(?:^|[|;&(]\s*|\s)(?:exec\s+)?(?:claude|codex|\"?\$\{?(?:R_|\w+_)?CLI\}?\"?)"
                   r"\s+(?:-p\b|--print\b|exec\b)")


def starts(tree):
    """(line, name of the function) of each call that starts a program, also of one that
    has ops.programrun start it."""
    names = {"subprocess": "subprocess", "os": "os"}
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update({a.asname: a.name for a in node.names
                          if a.asname and a.name in ("subprocess", "os")})
        elif isinstance(node, ast.ImportFrom) and node.module == "subprocess":
            yield node.lineno, "import"         # only `subprocess.run` can be counted

    def walk(node, inside):
        for child in ast.iter_child_nodes(node):
            name = child.name if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)) \
                else inside
            func = getattr(child, "func", None)
            if isinstance(child, ast.Call) and isinstance(func, ast.Attribute) \
                    and isinstance(func.value, ast.Name):
                module = names.get(func.value.id)
                if module == "subprocess" and func.attr in _SUBPROCESS \
                        or module == "os" and _OS.fullmatch(func.attr):
                    yield child.lineno, name
                elif (func.value.id, func.attr) in _OUR_RUNNER:
                    yield child.lineno, name
            yield from walk(child, name)
    yield from walk(tree, "")


def read(path):
    with open(os.path.join(REPO_ROOT, path), encoding="utf-8") as f:
        return f.read()


class OneDoorTest(unittest.TestCase):

    def test_every_start_is_known(self):
        found = {}
        paths = glob.glob(os.path.join(REPO_ROOT, "scripts", "**", "*.py"), recursive=True)
        paths += [os.path.join(REPO_ROOT, "scripts", name) for name in ("agentware", "memfor")]
        for path in paths:
            path = os.path.relpath(path, REPO_ROOT).replace(os.sep, "/")
            for line, function in starts(ast.parse(read(path))):
                found.setdefault("%s %s" % (path, function), "%s:%d" % (path, line))
        known = set(HARNESS) | {DOOR} | {
            "%s %s" % (path, function) for path, names in OTHER.items() for function in names}
        self.assertEqual({found[name] for name in set(found) - known}, set(),
                         "it starts a program. Is it a harness? Then through " + DOOR)
        self.assertEqual(known - set(found), set(), "a row without its line")

    def test_a_start_by_our_own_runner_is_seen(self):
        text = ("import agentware_lib.ops.programrun as programrun\n"
                "def a():\n    programrun.answer(['codex'], 5)\n"
                "def b():\n    programrun.run(['codex'], {}, 0, 1, 2, 5)\n"
                "def c():\n    programrun._started(['codex'], {}, 0, 1, 2, 5, None, None)\n")
        self.assertEqual([name for _, name in starts(ast.parse(text))], ["a", "b", "c"])

    def test_a_start_goes_through_the_door(self):
        """On Windows `open_harness` ends in it, before the line for the other two systems."""
        tree = ast.parse(read(DOOR.split()[0]))
        body = next(n for n in tree.body if getattr(n, "name", "") == "open_harness").body
        doors = [n for n, step in enumerate(body) if isinstance(step, ast.If)
                 and ast.unparse(step.test) == "WAITS" and isinstance(step.body[-1], ast.Return)
                 and ast.unparse(step.body[-1].value.func) == "open_child"]
        others = [n for n, step in enumerate(body) if "os.exec" in ast.unparse(step)]
        self.assertEqual((len(doors), len(others)), (1, 1))
        self.assertLess(doors[0], others[0])
        self.assertIn('\nWAITS = os.name == "nt"\n', read(DOOR.split()[0]))

    def test_the_shell_files(self):
        found = set()
        paths = [p for ending in ("scripts/**/*.sh", "*.sh", "scripts/hooks/*") for p in glob.glob(
            os.path.join(REPO_ROOT, *ending.split("/")), recursive=True)]
        for path in {p for p in paths if os.path.isfile(p) and not p.endswith(".pyc")}:
            path = os.path.relpath(path, REPO_ROOT).replace(os.sep, "/")
            lines = [line for line in read(path).splitlines()
                     if not re.match(r"\s*(#|printf|echo)", line)]
            if any(_RUNS.search(line) for line in lines) and not path.endswith(".py"):
                found.add(path)
        self.assertEqual(found, {SHELL})


if __name__ == "__main__":
    unittest.main()
