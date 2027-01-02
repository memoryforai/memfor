"""One place in the engine says where the logs of a memory lie.

In a session they lie in the private files of its team, else below the memory
(`agentware_lib.core.kblayout`, and for shell programs `scripts/aw-knowledge-dir`). A
file that puts `logs` behind the folder of a memory by itself writes prompts into a
memory that is sent to others, or reads only half of what there is.
"""

from tests._paths import REPO_ROOT

import ast
import glob
import os
import re
import unittest

#: The two that say it. The hooks know the old place too: they copy an older chat.
PYTHON_SAYS = "scripts/agentware_lib/core/kblayout.py"
SHELL_SAYS = ("scripts/aw-knowledge-dir", "scripts/hooks/common.sh")
#: The folder for the logs of somebody who has no memory at all.
NO_MEMORY = ".agentware"

_IS_LOG = re.compile(r"logs($|[/\\])")
_BEHIND = re.compile(r"(%s|%\(\w+\)s|\{\w*\}|^)[/\\]logs($|[/\\])")


def _is_join(node):
    return isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) \
        and node.func.attr == "join" and isinstance(node.func.value, ast.Attribute) \
        and node.func.value.attr == "path"


def _name(node):
    return getattr(node, "id", None) or getattr(node, "attr", None)


def _text(node):
    return node.value if isinstance(node, ast.Constant) and isinstance(node.value, str) \
        else None


def _says_logs(node, names):
    """Is this the name of a log, as a text, as a constant or put together of texts?"""
    if _is_join(node):
        return bool(node.args) and _says_logs(node.args[0], names)
    if isinstance(node, ast.Starred):       # *QUEUE_REL.split("/")
        return _says_logs(node.value, names)
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) \
            and node.func.attr in ("split", "replace"):
        return _says_logs(node.func.value, names)
    return bool(_IS_LOG.match(_text(node) or "")) or _name(node) in names


def constants(trees):
    """The names that stand for a log anywhere: `PREFER_QUEUE_REL = "logs/..."`."""
    names = {"LOGS_REL"}
    for tree in trees:
        for node in tree.body:
            if isinstance(node, ast.Assign) and _says_logs(node.value, names):
                names.update(filter(None, map(_name, node.targets)))
    return names


def joined(tree, names):
    """The lines that put a log behind a folder."""
    documentation = {id(node.value) for node in ast.walk(tree) if isinstance(node, ast.Expr)}
    for node in ast.walk(tree):
        if _is_join(node):
            for before, part in zip(node.args, node.args[1:]):
                if _says_logs(part, names) and _text(before) != NO_MEMORY:
                    yield node.lineno
        elif _text(node) and id(node) not in documentation and _BEHIND.search(node.value):
            yield node.lineno


def _python_files():
    for pattern in ("agentware", "agentware_lib/**/*.py", "agentware_dashboard/**/*.py",
                    "hooks/*.py"):
        for path in glob.glob(os.path.join(REPO_ROOT, "scripts", pattern), recursive=True):
            yield os.path.relpath(path, REPO_ROOT).replace(os.sep, "/")


def _read(rel):
    with open(os.path.join(REPO_ROOT, rel), encoding="utf-8") as f:
        return f.read()


class OneLogsDirTest(unittest.TestCase):

    def test_no_other_python_file_does_it(self):
        trees = {rel: ast.parse(_read(rel)) for rel in _python_files()}
        self.assertGreater(len(trees), 200)
        names = constants(trees.values())
        self.assertIn("PREFER_QUEUE_REL", names)
        self.assertIn("CHECKUP_REPORT_REL", names)
        self.assertTrue(list(joined(trees.pop(PYTHON_SAYS), names)), "the gate is blind")
        self.assertEqual({"%s:%d" % (rel, line) for rel, tree in trees.items()
                          for line in joined(tree, names)}, set())

    def test_no_other_shell_file_does_it(self):
        found = set()
        for pattern in ("agentware.sh", "scripts/aw-*", "scripts/hooks/*.sh",
                        "scripts/loop/*.sh"):
            for path in glob.glob(os.path.join(REPO_ROOT, pattern)):
                rel = os.path.relpath(path, REPO_ROOT).replace(os.sep, "/")
                if any(re.search(r"/logs\b", re.sub(r"(^|\s)#.*", "", line))
                       for line in _read(rel).split("\n")):
                    found.add(rel)
        self.assertEqual(found, set(SHELL_SAYS))

    def test_the_gate_sees_each_form(self):
        names = {"QUEUE_REL"}
        for line in ('os.path.join(kdir, "logs", "metrics.jsonl")',
                     'os.path.join(kdir, "logs/steering")', 'os.path.join(kdir, QUEUE_REL)',
                     'os.path.join(kdir, queue.QUEUE_REL)', 'x = "%s/logs/x" % kdir',
                     'x = f"{kdir}/logs"', 'x = kdir + "/logs"',
                     'os.path.join(kdir, os.path.join("logs", "x"))',
                     'os.path.join(kdir, *queue.QUEUE_REL.split("/"))',
                     'os.path.join(kdir, QUEUE_REL.replace("/", os.sep))'):
            self.assertTrue(list(joined(ast.parse(line), names)), line)
        for line in ('kblayout.log_file(kdir, "logs/x")', 'X = os.path.join("logs", "x")',
                     'os.path.join(home, ".agentware", "logs")', 'print("see logs/x")',
                     '"""It lies in %s/logs."""'):
            self.assertFalse(list(joined(ast.parse(line), names)), line)


if __name__ == "__main__":
    unittest.main()
