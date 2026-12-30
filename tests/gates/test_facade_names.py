"""A test that takes a name from the whole CLI gets the function it means.

`tests/_fixtures.load_cli` puts the names of all modules of `agentware_lib` into one
object. If two modules define a name, the first module by the alphabet wins. So a new
private helper called `_git` in one module took the place of the `_git` of another, twelve
old tests called the wrong one, took its answer for a missing git and were skipped.

A name that two modules define may not be taken from there. Import the module that is
meant, or give the new helper a name of its own. `OLD` is what was double before; it may
only get shorter.
"""

import ast
import os
import sys
import unittest

from tests._fixtures import REPO_ROOT, load_cli

#: {double name that tests take: the module whose function they get and mean}
OLD = {
    "_is_ancestor": "core.gitio",
    "_median": "ops.metrics.metricspricing",
    "build_work_corpus": "retrieval.corpus",
    "git_is_clean": "core.gitio",
    "git_is_work_tree": "core.gitio",
}
LOADERS = ("load_cli", "attach_lib_resolver")


def definers():
    """{name: [the modules of agentware_lib that define a function or class of it]}"""
    load_cli()
    found = {}
    for path, module in sorted(sys.modules.items()):
        if path.startswith("agentware_lib.") and module is not None:
            for name, value in vars(module).items():
                if callable(value) and getattr(value, "__module__", None) == path:
                    found.setdefault(name, []).append(path.split(".", 1)[1])
    return found


def facades(tree):
    """What this file calls the whole CLI: `CLI`, `self.mod` and so on."""
    return {ast.unparse(target) for node in ast.walk(tree)
            if isinstance(node, ast.Assign) and isinstance(node.value, ast.Call)
            and ast.unparse(node.value.func).split(".")[-1] in LOADERS
            for target in node.targets}


def taken(tree, names):
    """The names that this file reads, writes or patches on one of its `names` of the CLI."""
    out = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute) and ast.unparse(node.value) in names:
            out.add(node.attr)
        elif (isinstance(node, ast.Call) and len(node.args) > 1
              and ast.unparse(node.args[0]) in names
              and isinstance(node.args[1], ast.Constant)):
            out.add(node.args[1].value)     # patch.object(CLI, "name"), getattr, setattr
    return out


def taken_by_all(trees):
    """{name: [files]} over {path: tree}; a file also has the names of what it imports."""
    own = {path[:-3].replace("/", "."): facades(tree) for path, tree in trees.items()}
    found = {}
    for path, tree in trees.items():
        names = {"load_cli()"} | own[path[:-3].replace("/", ".")]
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module:
                there = own.get(node.module) or own.get("tests." + node.module) or set()
                names |= {x for x in there if x.startswith("self.")}
                names |= {a.asname or a.name for a in node.names if a.name in there}
        for name in taken(tree, names):
            found.setdefault(name, []).append(path)
    return found


class FacadeNamesTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.double = {n: where for n, where in definers().items() if len(where) > 1}
        trees = {}
        for folder, dirs, files in os.walk(os.path.join(REPO_ROOT, "tests")):
            dirs[:] = [d for d in dirs if d not in ("fixtures", "__pycache__")]
            for name in files:
                if name.endswith(".py"):
                    full = os.path.join(folder, name)
                    with open(full, encoding="utf-8") as f:
                        trees[os.path.relpath(full, REPO_ROOT).replace(os.sep, "/")] = (
                            ast.parse(f.read()))
        cls.used = taken_by_all(trees)

    def test_no_test_takes_a_name_that_two_modules_define(self):
        self.assertGreater(len(self.used), 500, "the look found almost no test")
        self.assertEqual({name: (self.double[name], files)
                          for name, files in self.used.items()
                          if name in self.double and name not in OLD}, {})

    def test_the_old_ones_are_still_needed_and_give_the_function_that_is_meant(self):
        self.assertEqual(set(OLD) - (set(self.double) & set(self.used)), set(),
                         "take these out of OLD")
        for name, module in OLD.items():
            self.assertEqual(getattr(load_cli(), name).__module__, "agentware_lib." + module)

    def test_each_way_to_take_a_name_is_seen(self):
        support = ("CLI = _fixtures.load_cli()\n"
                   "class Case:\n    def setUp(self):\n        self.mod = load_cli()\n")
        for line in ("CLI._git('init')", "mock.patch.object(CLI, '_git', x)",
                     "self.mod._git('init')", "load_cli()._git", "CLI._git = x"):
            for source in (support + line, "from tests.a_support import CLI, Case\n" + line):
                with self.subTest(source):
                    trees = {"tests/a_support.py": ast.parse(support),
                             "tests/test_x.py": ast.parse(source)}
                    self.assertEqual(taken_by_all(trees).get("_git"), ["tests/test_x.py"])
        other = {"tests/test_x.py": ast.parse(support + "gitio._git('init')\nself.git._git()")}
        self.assertNotIn("_git", taken_by_all(other))


if __name__ == "__main__":
    unittest.main()
