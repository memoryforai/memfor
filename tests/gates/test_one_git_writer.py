"""One place writes git: the saver.

Whoever else commits, merges or sends in a memory can lose a text of a teammate, and
that is how it happened: three places of the engine rebased the open folder. So this
gate reads the source of the engine, Python and shell, and finds every git command that
makes a commit, joins two states or sends. Only the files of the saver may hold one, and
the exceptions below, each with its reason.

It also reads what the engine says. No word of git that destroys text may stand in a
sentence for a person, and nothing in `scripts/` rebases, not even as advice.

The gate reads what stands in the source. A verb that is only put together while the
program runs is not found here; the tests with two clones look at what git really did.
"""

import ast
import os
import re
import tempfile
import unittest

from tests._paths import REPO_ROOT

SCRIPTS = "scripts"
OPS = "scripts/agentware_lib/ops/"
FEATURES = "scripts/agentware_lib/features/"
SAY = "scripts/agentware_lib/core/say.py"

#: The saver: which verbs stand in which of its files. A verb that goes is taken out here.
SAVER = {
    OPS + "emptymerge.py": {"merge", "update-ref"},  # `merge --quit`: it writes no commit
    OPS + "gitobjects.py": {"commit", "commit-tree"},  # `hash-object -t commit`
    OPS + "saveadded.py": {"update-ref"},
    OPS + "saveagain.py": {"update-ref"},
    OPS + "savemove.py": {"merge"},
    OPS + "saver.py": {"commit", "update-ref"},
    OPS + "savesend.py": {"update-ref"},
    OPS + "saveserver.py": {"push"},
}

#: Everything else, with its reason: (file, verbs, why it is no second saver).
EXCEPTIONS = (
    (FEATURES + "fanoutmq/mqintegrate.py", {"commit", "merge"},
     "Joins the branches of its own lanes, in code and in the memory of one person. "
     "Lanes do not start in a memory with several teams."),
    (FEATURES + "graphdag/graphlane.py", {"commit"},
     "Keeps the notes of a lane before its folder goes. The same lanes."),
    (FEATURES + "pkgapply.py", {"merge"},
     "The updater moves the folder of the engine, never a memory."),
    (OPS + "releasepreflight.py", {"commit"},
     "Builds a repository of its own in a folder that it throws away."),
    (SAY, {"commit", "merge", "pull", "push"},
     "Lines that a person can type. This module starts no program."),
    (OPS + "memorymake.py", {"commit"},
     "The first commit of a repository that it has just made and nobody else has."),
    ("scripts/agentware_lib/core/saysetup.py", {"pull"},
     "A line for the folder of memfor itself. This module starts no program either."),
    (OPS + "codexrules.py", {"push"},
     "Words that Codex is asked about: would it run them without a question?"),
)

#: What makes a commit, joins two states or sends. `add`, `fetch`, `tag` and the
#: commands that only read are not here.
VERBS = {"am", "cherry-pick", "commit", "commit-tree", "fast-import", "merge", "pull",
         "push", "rebase", "revert", "send-pack", "update-ref"}
#: Calls in which such a word is a key or a name.
NOT_GIT = {"get", "pop", "setdefault", "getattr", "hasattr", "setattr", "add_parser"}

_IN_SHELL = re.compile(
    r"(?<![\w./-])[\"']?(?:\S*/)?git[\"']?"             # not `kb-git`
    r"(?:\s+(?:-[cC]\s+(?:\"[^\"]*\"|\S+)|--?[\w-]+(?:=\S+)?))*"
    r"\s+[\"']?(%s)(?![\w-])" % "|".join(sorted(VERBS, key=len, reverse=True)))

#: Words that rebase the open folder. `--no-rebase` is the opposite.
REBASES = re.compile(r"(?<!\w)--rebase|--autostash|rebase\s+--|rebase\.autoStash", re.I)
#: Words that throw text away. None stands in a sentence or a line for a person.
DESTROYS = re.compile(r"\b(?:reset|checkout|clean)\b|\bpush\s+(?:-f|--force)\b|--abort"
                      r"|--hard")


# --- reading ------------------------------------------------------------------
def engine_files(root):
    """Every text file of the engine, as a path from `root` with `/`."""
    found = ["agentware.sh"] if os.path.isfile(os.path.join(root, "agentware.sh")) else []
    for base, dirs, files in os.walk(os.path.join(root, SCRIPTS)):
        dirs[:] = sorted(d for d in dirs if d != "__pycache__")
        found += [os.path.relpath(os.path.join(base, f), root).replace(os.sep, "/")
                  for f in sorted(files) if not f.endswith(".pyc")]
    return found


def read(root, name):
    with open(os.path.join(root, *name.split("/")), encoding="utf-8") as f:
        return f.read()


def is_python(name, text):
    return name.endswith(".py") or "python" in text.split("\n", 1)[0]


def docstrings(tree):
    """The nodes that are only read by people."""
    holders = (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)
    return {id(n.body[0].value) for n in ast.walk(tree) if isinstance(n, holders)
            and n.body and isinstance(n.body[0], ast.Expr)}


def _words(nodes):
    """The plain strings of a call or a list, None for everything else."""
    return [n.value if isinstance(n, ast.Constant) and isinstance(n.value, str) else None
            for n in nodes]


def _verb(words):
    """The verb of git among these words, "" without one."""
    before = None
    for word in words:
        if word in VERBS and before not in ("-c", "-C", "-m", "kb-git"):
            return word
        if word is not None and before == "git" and not word.startswith("-"):
            return ""  # another command of git: `git log --grep commit`
        before = word
    return ""


def _written(node, told):
    """The verb of git that this node of the source runs, "" without one."""
    if isinstance(node, ast.Call):
        name = getattr(node.func, "attr", getattr(node.func, "id", ""))
        words = _words(node.args)
        # `_git(folder, "merge", ...)`; a word that stands alone is a name.
        return _verb(words) if name not in NOT_GIT and len(words) > 1 else ""
    if isinstance(node, (ast.List, ast.Tuple)):
        words = _words(node.elts)
        # `["git", "push"]`, or the end of one: `["commit", "-q"]`.
        options = any((w or "").startswith("-") for w in words)
        return _verb(words) if "git" in words or options else ""
    if (isinstance(node, ast.Constant) and isinstance(node.value, str)
            and id(node) not in told):
        hit = _IN_SHELL.search(node.value)
        return hit.group(1) if hit else ""
    return ""


def in_python(text):
    """[(line, verb)] of the git commands in this source."""
    tree = ast.parse(text)
    told = docstrings(tree)
    found = {(node.lineno, _written(node, told)) for node in ast.walk(tree)
             if hasattr(node, "lineno")}
    return sorted(row for row in found if row[1])


def in_shell(text):
    """The same for a shell script; a comment is no command."""
    found, line, first = [], "", 0
    for number, part in enumerate(text.split("\n"), 1):
        part = re.sub(r"(^|\s)#.*$", "", part)
        first = first if line else number
        line += part
        if line.endswith("\\"):
            line = line[:-1] + " "
            continue
        found += [(first, hit.group(1)) for hit in _IN_SHELL.finditer(line)]
        line = ""
    return found


def writers(root):
    """{file: {verb: [lines]}} of every git command that writes."""
    found = {}
    for name in engine_files(root):
        text = read(root, name)
        if name.endswith(".md"):
            continue
        for line, verb in (in_python if is_python(name, text) else in_shell)(text):
            found.setdefault(name, {}).setdefault(verb, []).append(line)
    return found


def allowed():
    rows = dict(SAVER)
    rows.update((name, verbs) for name, verbs, _why in EXCEPTIONS)
    return rows


def strangers(found):
    """The commands that no row allows, as `file:line: git verb`."""
    rows = allowed()
    return ["%s:%d: git %s" % (name, line, verb)
            for name, verbs in sorted(found.items()) for verb, lines in sorted(verbs.items())
            if verb not in rows.get(name, ()) for line in lines]


def rebases(root):
    """Every place in the engine that rebases or advises it, comments too."""
    return ["%s:%d: %s" % (name, number, line.strip())
            for name in engine_files(root)
            for number, line in enumerate(read(root, name).split("\n"), 1)
            if REBASES.search(line)]


def destroying_words(text):
    """The words in a message of this source that throw text away."""
    tree = ast.parse(text)
    told, said = docstrings(tree), []
    for node in ast.walk(tree):
        if isinstance(node, (ast.List, ast.Tuple)):  # a line in parts, ("git", "push")
            said.append(" ".join(w or "" for w in _words(node.elts)))
        elif (isinstance(node, ast.Constant) and isinstance(node.value, str)
              and id(node) not in told):
            said.append(node.value)
    return sorted({hit.group(0) for s in said for hit in DESTROYS.finditer(s)})


# --- the engine as it is ------------------------------------------------------
class EngineTest(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.found = writers(REPO_ROOT)

    def test_only_the_saver_writes_git(self):
        self.assertEqual(
            strangers(self.found), [],
            "A git command that writes stands outside the saver. Call "
            "`agentware_lib.ops.saver.save`, `savesend.send` or the commands `kb-git "
            "commit|pull|push`; they lose no text of a teammate.")

    def test_every_row_is_still_needed(self):
        """A row whose command has gone would let the next one in unseen."""
        for name, verbs in allowed().items():
            self.assertEqual(set(self.found.get(name, ())), verbs, name)

    def test_every_exception_says_why(self):
        for name, _verbs, why in EXCEPTIONS:
            self.assertGreater(len(why.split()), 8, name)
            self.assertNotIn(name, SAVER)

    def test_nothing_rebases_and_nothing_advises_it(self):
        self.assertEqual(rebases(REPO_ROOT), [])

    def test_no_message_can_destroy_work(self):
        self.assertEqual(destroying_words(read(REPO_ROOT, SAY)), [])

    def test_the_messages_start_no_program(self):
        tree = ast.parse(read(REPO_ROOT, SAY))
        names = {a.name for n in ast.walk(tree) if isinstance(n, ast.Import)
                 for a in n.names}
        names |= {n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
        self.assertFalse([n for n in names if re.search(r"subprocess|git", n)], names)

    def test_a_push_is_forced_in_one_place_and_only_on_a_condition(self):
        places = [(name, word) for name in engine_files(REPO_ROOT)
                  if name.startswith(OPS) and self.found.get(name, {}).get("push")
                  or name in SAVER or re.match(OPS + r"(save|shelf|git)\w*\.py$", name)
                  for word in re.findall(r"--force[\w-]*=?", read(REPO_ROOT, name))]
        self.assertEqual(places, [(OPS + "saveserver.py", "--force-with-lease=")])
        self.assertNotRegex(read(REPO_ROOT, OPS + "saveserver.py"), r"[\"']-f[\"']")


# --- planted commands: each must be found --------------------------------------
class PlantedTest(unittest.TestCase):

    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="aw-one-writer-")
        self.addCleanup(tmp.cleanup)
        self.root = tmp.name

    def plant(self, name, text):
        path = os.path.join(self.root, *name.split("/"))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(text)

    def test_in_a_script_of_the_loop(self):
        for line, verb in (
                ('git commit -m "x"', "commit"),
                ('git -C "$KDIR" commit -qm x', "commit"),
                ('  if ! git -C "$(kdir)" -c user.name=x push; then :; fi', "push"),
                ('git \\\n  -C "$KDIR" \\\n  merge main', "merge"),
                ('x=$(git pull)', "pull"),
                ('/usr/bin/git rebase main', "rebase"),
                ('"git" push', "push"),
                ('git --no-pager cherry-pick abc', "cherry-pick")):
            with self.subTest(line=line):
                self.plant("scripts/loop/kbsync.sh", "#!/usr/bin/env bash\n" + line + "\n")
                self.assertEqual(strangers(writers(self.root)),
                                 ["scripts/loop/kbsync.sh:2: git " + verb])

    def test_in_python(self):
        for line, verb in (
                ('_git(kdir, "commit", "-m", "x")', "commit"),
                ('_git_timed(kdir, 5, "pull")', "pull"),
                ('gitenv.git(top, "-c", "a=b", "push", "origin")', "push"),
                ('anything(kdir, *front, "merge", other)', "merge"),
                ('subprocess.run(["git", "-C", kdir, "commit"])', "commit"),
                ('run(["git"] + ["push", "-q"])', "push"),
                ('os.system("git -C %s commit -am x" % kdir)', "commit"),
                ('subprocess.run("cd x && git push", shell=True)', "push")):
            with self.subTest(line=line):
                self.plant("scripts/agentware_lib/features/dream.py", line + "\n")
                self.assertEqual(strangers(writers(self.root)),
                                 ["scripts/agentware_lib/features/dream.py:1: git " + verb])

    def test_in_the_starter_and_in_a_hook_without_an_ending(self):
        self.plant("agentware.sh", "git push\n")
        self.plant("scripts/hooks/after", "#!/bin/sh\ngit commit\n")
        self.plant("scripts/tool", '#!/usr/bin/env python3\n_git(k, "push")\n')
        self.assertEqual(strangers(writers(self.root)),
                         ["agentware.sh:1: git push", "scripts/hooks/after:2: git commit",
                          "scripts/tool:2: git push"])

    def test_another_verb_in_an_allowed_file(self):
        self.plant(FEATURES + "pkgapply.py", '_git(kdir, "merge")\n_git(kdir, "push")\n')
        self.assertEqual(strangers(writers(self.root)),
                         [FEATURES + "pkgapply.py:2: git push"])

    def test_what_is_no_command(self):
        self.plant("scripts/loop/a.sh", "# git commit\nscripts/agentware kb-git push\n"
                   "kb-git commit # then git push\ngit log --grep push\ngit merge-base a b\n")
        self.plant(OPS + "a.py", '"""Says git push."""\nrow.get("commit", "?")\n'
                   'p.add_parser("push", help="x")\nE = ["push", "merge"]\n'
                   '_git(k, "merge-base", "a")\nrun(["agentware", "kb-git", "push", "-q"])\n'
                   'run(["git", "log", "--grep", "commit"])\n')
        self.assertEqual(writers(self.root), {})

    def test_a_rebase_or_its_advice(self):
        for text in ("git pull " + "--rebase", "pull " + "--autostash",
                     "# type git rebase " + "--abort", "rebase " + "--continue"):
            with self.subTest(text=text):
                self.plant("scripts/loop/a.sh", text + "\n")
                self.assertEqual(rebases(self.root), ["scripts/loop/a.sh:1: " + text])
        self.plant("scripts/loop/a.sh", "git pull --no-rebase\n")
        self.assertEqual(rebases(self.root), [])

    def test_a_message_that_destroys(self):
        for text, word in (('A = "git reset it"', "reset"), ('A = ("git", "checkout", x)',
                                                             "checkout"),
                           ('A = {"a": ("git", "push", "-f")}', "push -f"),
                           ('A = "git merge --abort"', "--abort"),
                           ('A = "git clean -fd"', "clean")):
            with self.subTest(text=text):
                self.assertIn(word, destroying_words(text))
        self.assertEqual(destroying_words('"""reset"""\nA = "cleaner"\n'), [])


if __name__ == "__main__":
    unittest.main()
