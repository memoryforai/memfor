"""The parity probes of SAVING: one change to the saver for each row of
`_parity_saving_rows.py`, which its test has to notice.

`_parity_mutation_rows.py` merges this table into `MUTATION_PROBES`. Same grammar, same
rule: `python3 tests/_parity_sweep.py --row <id>` must print `PASS`.
"""

SAVING_PROBES = {
    "kb:every-note-is-written-whole": {
        "kind": "replace",
        "path": "scripts/agentware_lib/core/wholefile.py",
        "find": "    side = os.path.join(folder, \".tmp-\" + uuid.uuid4().hex[:8])",
        "replace": "    side = \"%s.tmp-%s\" % (path, uuid.uuid4().hex[:8])"
    },
    "kb:git-gets-only-the-listed-variables": {
        "kind": "replace",
        "path": "scripts/agentware_lib/ops/gitenv.py",
        "find": "    env = {n: look(n) for n in names if look(n) is not None}",
        "replace": "    env = dict(source)"
    },
    "kb:one-table-of-sentences": {
        "kind": "replace",
        "path": "scripts/agentware_lib/core/typedline.py",
        "find": "+ [quote(w) for w in others])",
        "replace": "+ others)"
    },
    "kb:no-lock-no-write": {
        "kind": "replace",
        "path": "scripts/agentware_lib/knowledge/index/indexlock.py",
        "find": "        raise filelock.NoLock(\"no locks\", folder, "
                "reason=\"this Python has none\")",
        "replace": "        return None"
    },
    "kb:a-local-file-never-goes-out": {
        "kind": "replace",
        "path": "scripts/agentware_lib/core/notenames.py",
        "find": "    if any(_NOT_ON_WINDOWS.search(p) for p in parts):",
        "replace": "    if False:"
    },
    "kb:a-team-has-one-id-everywhere": {
        "kind": "replace",
        "path": "scripts/agentware_lib/core/teamid.py",
        "find": "    if shallow:\n"
                "        raise Shallow()\n",
        "replace": ""
    },
    "kb:a-save-takes-one-team-and-stops-for-no-file": {
        "kind": "replace",
        "path": "scripts/agentware_lib/ops/hookadds.py",
        "find": "            todo += [part[:middle], part[middle:]]",
        "replace": "            no += [(name, bad) for name in part]"
    },
    "kb:a-note-never-vanishes-for-the-others": {
        "kind": "replace",
        "path": "scripts/agentware_lib/ops/savelist.py",
        "find": "                out.setdefault(note, path)",
        "replace": "                pass"
    },
    "kb:a-memory-has-one-branch": {
        "kind": "replace",
        "path": "scripts/agentware_lib/ops/savebranch.py",
        "find": "    return (fresh[\"goal\"], spot(fresh[\"place\"])) == (\n"
                "        noted_[\"goal\"], spot(noted_[\"place\"]))",
        "replace": "    return fresh[\"goal\"] == noted_[\"goal\"]"
    },
    "kb:the-word-for-the-branch-brings-nothing-back": {
        "kind": "replace",
        "path": "scripts/agentware_lib/ops/branchword.py",
        "find": "    if not holds_all(clone, old, branch):\n",
        "replace": "    if False:\n"
    },
    "kb:open-work-of-a-person-is-never-ended": {
        "kind": "replace",
        "path": "scripts/agentware_lib/ops/saverundo.py",
        "find": "        if time.monotonic() - start > LEFT_OVER and not (there and there & living(clone)):",
        "replace": "        if time.monotonic() - start > LEFT_OVER:"
    },
    "kb:a-cut-move-is-put-right-before-anything-is-saved": {
        "kind": "replace",
        "path": "scripts/agentware_lib/ops/saverundo.py",
        "find": "            raise _stuck(min(differ))",
        "replace": "            pass"
    },
    "kb:what-git-may-throw-away-has-a-second-place": {
        "kind": "replace",
        "path": "scripts/agentware_lib/ops/savecopy.py",
        "find": "        if not why or path in know and why != \"behind a link\":",
        "replace": "        if not why:"
    },
    "kb:a-commit-is-made-beside-the-folder": {
        "kind": "replace",
        "path": "scripts/agentware_lib/ops/gitobjects.py",
        "find": "        out.append(said[at:at + size] if head[-2] == b\"blob\" else None)",
        "replace": "        out.append(said[at:at + size])"
    },
    "kb:a-login-that-needs-more-is-named": {
        "kind": "replace",
        "path": "scripts/agentware_lib/ops/gitlogin.py",
        "find": "        return Reach(False, gitenv.why(first), True, _needed(works, sorted(more)))",
        "replace": "        return Reach(False, gitenv.why(first), True, [])"
    },
    "kb:a-new-entry-knows-its-team": {
        "kind": "replace",
        "path": "scripts/agentware_lib/knowledge/index/indexwrite.py",
        "find": "        entry[\"team\"] = team\n",
        "replace": "        pass\n"
    },
    "kb:a-key-is-known-by-its-form": {
        "kind": "replace",
        "path": "scripts/agentware_lib/ops/keyscan.py",
        "find": "     r\"~sk-(?=[A-Za-z0-9_-]{32})(?:[A-Za-z0-9_-]*[A-Za-z0-9]{20}\"",
        "replace": "     r\"~sk-(?=[A-Za-z0-9_-]{32})(?:[A-Za-z0-9_-]*\""
    },
    "kb:a-key-stays-out-of-git": {
        "kind": "replace",
        "path": "scripts/agentware_lib/ops/savekeys.py",
        "find": "        return self._judge({path: text or b\"\" for path, text in texts}, before)",
        "replace": "        return set()"
    },
    "kb:what-the-person-ignores-everywhere-stays-here": {
        "kind": "replace",
        "path": "scripts/agentware_lib/ops/gitlists.py",
        "find": "    if not own and not more:",
        "replace": "    if True:"
    },
    "kb:a-new-file-goes-by-itself-only-from-memfor-s-folders": {
        "kind": "replace",
        "path": "scripts/agentware_lib/core/notenames.py",
        "find": "    return first in (kblayout.OWN_DIRS if below else kblayout.OWN_FILES)",
        "replace": "    return True"
    },
    "kb:a-hook-adds-nothing-that-nobody-has-seen": {
        "kind": "replace",
        "path": "scripts/agentware_lib/ops/saveadded.py",
        "find": "            if self.made == 1 and not away and not self._suspicious(look, rows):",
        "replace": "            if True:"
    },
    "kb:a-text-that-git-does-not-have-lies-on-the-shelf": {
        "kind": "replace",
        "path": "scripts/agentware_lib/core/teamid.py",
        "find": "    if _PLAIN.fullmatch(number) and not notenames.bad_name(number):",
        "replace": "    if True:"
    },
    "kb:a-copy-goes-when-the-server-has-its-text": {
        "kind": "replace",
        "path": "scripts/agentware_lib/ops/shelfcopy.py",
        "find": "           and _covers(s, files, new, stop)]",
        "replace": "           ]"
    },
    "kb:nothing-that-lies-nowhere-else-goes-without-a-yes": {
        "kind": "replace",
        "path": "scripts/agentware_lib/ops/asideword.py",
        "find": "        elif which == ALL and entry.lost and entry.folder not in sure:",
        "replace": "        elif False:"
    },
    "kb:a-team-is-found-by-its-id-in-the-news": {
        "kind": "replace",
        "path": "scripts/agentware_lib/ops/fetchedlook.py",
        "find": "        if not (new and now is None and base is not None):",
        "replace": "        if True:"
    },
    "kb:a-merge-never-loses-a-text": {
        "kind": "replace",
        "path": "scripts/agentware_lib/ops/savemerge.py",
        "find": "                log = path.endswith(_LOGS) and all(only_added(old, t)\n"
                "                                                   for t in (here, there))",
        "replace": "                log = path.endswith(_LOGS)"
    },
    "kb:the-folder-gets-all-the-news-or-none": {
        "kind": "replace",
        "path": "scripts/agentware_lib/ops/savemove.py",
        "find": "        if here(path):  # a missing file has no text, it comes back",
        "replace": "        if True:"
    },
    "kb:the-server-is-asked-for-one-branch": {
        "kind": "replace",
        "path": "scripts/agentware_lib/ops/saveserver.py",
        "find": "    if up and not gitobjects.contains(clone.top, new, up):",
        "replace": "    if False:"
    },
    "kb:what-was-taken-out-never-comes-back": {
        "kind": "replace",
        "path": "scripts/agentware_lib/ops/savelook.py",
        "find": "    if back and up:",
        "replace": "    if False:"
    },
    "kb:a-file-that-may-not-go-out-stays-here": {
        "kind": "replace",
        "path": "scripts/agentware_lib/ops/saveagain.py",
        "find": "    if found:",
        "replace": "    if False:"
    },
    "kb:sent-is-only-said-of-what-is-there": {
        "kind": "replace",
        "path": "scripts/agentware_lib/ops/savesend.py",
        "find": "        if self.pushed.rows and self._has_come(ours, up):",
        "replace": "        if False:"
    },
    "kb:a-note-that-came-is-found-at-once": {
        "kind": "replace",
        "path": "scripts/agentware_lib/ops/savelists.py",
        "find": "        if kind in kblayout.KNOWLEDGE_SUBDIRS:",
        "replace": "        if False:"
    },
    "kb:a-note-is-saved-and-sent-by-itself": {
        "kind": "replace",
        "path": "scripts/agentware_lib/features/aftercommand.py",
        "find": "    return (func in migratecmd._kb_writer_funcs()",
        "replace": "    return (False"
    },
    "kb:every-writer-names-its-files": {
        "kind": "replace",
        "path": "scripts/agentware_lib/core/wholefile.py",
        "find": "    os.remove(path)\n    _note(path, None)\n",
        "replace": "    os.remove(path)\n"
    },
    "kb:sent-is-not-said-of-a-text-that-lies-aside": {
        "kind": "replace",
        "path": "scripts/agentware_lib/ops/saveanswer.py",
        "find": "        gone = [f for f in here if f not in sent.out and f not in laid]",
        "replace": "        gone = [f for f in here if f not in sent.out]"
    },
    "kb:a-lost-folder-comes-back-with-one-word": {
        "kind": "replace",
        "path": "scripts/agentware_lib/ops/typedword.py",
        "find": "            if savelist.lost_id(clone, t.name)]",
        "replace": "            if False]"
    },
    "kb:only-a-person-names-the-branch": {
        "kind": "replace",
        "path": "scripts/agentware_lib/core/personterminal.py",
        "find": "            and not any(os.environ.get(mark) for mark in CHAT_MARKS))",
        "replace": "            )"
    },
    "kb:one-place-writes-git": {
        "kind": "replace",
        "path": "scripts/loop/hooks.sh",
        "find": "    scripts/agentware kb-git pull || true",
        "replace": "    git pull || true"
    },
    "kb:the-night-goes-through-the-saver": {
        "kind": "replace",
        "path": "scripts/agentware_lib/features/dreamsteps/stepkbgit.py",
        "find": "    result[\"pushed\"] = word.went",
        "replace": "    result[\"pushed\"] = True"
    },
    "kb:a-wrong-name-makes-nothing": {
        "kind": "replace",
        "path": "scripts/agentware_lib/core/placecheck.py",
        "find": "                    and not notenames.local(front + name)):",
        "replace": "                    ):"
    },
    "kb:a-refused-name-is-followed-by-the-line-that-helps": {
        "kind": "replace",
        "path": "scripts/agentware_lib/core/sayteam.py",
        "find": "    if wrong.by_env:",
        "replace": "    if False:"
    },
    "kb:a-new-team-has-a-name-for-every-system": {
        "kind": "replace",
        "path": "scripts/agentware_lib/core/teamname.py",
        "find": "    if name in RESERVED:",
        "replace": "    if False:"
    },
    "kb:the-member-list-goes-along": {
        "kind": "replace",
        "path": "scripts/agentware_lib/ops/savewritten.py",
        "find": "title=self.title or _title(clone), beside=self.beside)",
        "replace": "title=self.title or _title(clone))"
    },
    "kb:two-teams-of-one-name-never-share-a-folder": {
        "kind": "replace",
        "path": "scripts/agentware_lib/ops/teamsave.py",
        "find": "        if ids_there.get(team, made) != made:",
        "replace": "        if False:"
    },
    "kb:git-s-own-lock-is-held-while-memfor-works": {
        "kind": "replace",
        "path": "scripts/agentware_lib/ops/saveindex.py",
        "find": "        fd = os.open(self.lock, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o666)",
        "replace": "        fd = os.open(self.lock, os.O_WRONLY | os.O_CREAT, 0o666)"
    },
    "kb:a-merge-that-merged-nothing-is-closed": {
        "kind": "replace",
        "path": "scripts/agentware_lib/ops/emptymerge.py",
        "find": "    if not others or others.intersection(here):",
        "replace": "    if True:"
    },
    "kb:a-hook-gives-no-word-for-a-person": {
        "kind": "replace",
        "path": "scripts/agentware_lib/ops/hookadds.py",
        "find": "    saverundo.unstage(clone, sorted(set(now) - set(before)))",
        "replace": "    saverundo.unstage(clone, [])"
    },
    "kb:a-foreign-folder-keeps-what-its-git-ignores": {
        "kind": "replace",
        "path": "scripts/agentware_lib/core/foreignfolder.py",
        "find": "    stay = {name for name in names if name in no or links.get(name) in no}",
        "replace": "    stay = set()"
    },
    "kb:git-s-calls-work-in-the-copy": {
        "kind": "replace",
        "path": "scripts/agentware_lib/ops/gitindex.py",
        "find": "    return path if folder and top and _one(folder) == _one(top) else None",
        "replace": "    return None"
    },
    "kb:a-hook-after-the-commit-sees-the-ordinary-state": {
        "kind": "replace",
        "path": "scripts/agentware_lib/ops/hookadds.py",
        "find": "        if hooks or self._file or self._listed:",
        "replace": "        if False:"
    },
    "kb:a-project-that-was-there-first-is-no-memory": {
        "kind": "replace",
        "path": "scripts/agentware_lib/ops/savebranch.py",
        "find": "    clone.mem = [name for name in _OWN if name not in have]",
        "replace": "    del have"
    },
    "kb:a-team-s-new-name-goes-to-the-others": {
        "kind": "replace",
        "path": "scripts/agentware_lib/ops/savelook.py",
        "find": "    if not look.called or gitobjects.contains(clone.top, ours, up):",
        "replace": "    if look:"
    },
    "kb:memfor-s-own-staging-is-no-word": {
        "kind": "replace",
        "path": "scripts/agentware_lib/ops/hookadds.py",
        "find": "    saverundo.unstage(clone, sorted(_own(clone).intersection(new)))",
        "replace": "    del new"
    },
    "kb:a-merge-that-git-told-him-to-commit-is-undone": {
        "kind": "replace",
        "path": "scripts/agentware_lib/ops/emptymerge.py",
        "find": "        if _brings_nothing(clone.top, commit, *parents):",
        "replace": "        if False:"
    },
    "kb:the-status-says-what-waits": {
        "kind": "replace",
        "path": "scripts/agentware_lib/ops/savewaits.py",
        "find": "        return (bad, files) if files else None",
        "replace": "        return None"
    },
    "kb:what-others-made-private-does-not-come-back": {
        "kind": "replace",
        "path": "scripts/agentware_lib/ops/savelook.py",
        "find": "    return sorted(files - _named(clone, look.ours, new) - _named(clone, look.base, new))",
        "replace": "    return []"
    },
    "kb:a-folder-of-teams-alone-makes-no-teams": {
        "kind": "replace",
        "path": "scripts/agentware_lib/core/kblayout.py",
        "find": "    return not any(os.path.lexists(os.path.join(teams, name, mark))",
        "replace": "    return False and not any(os.path.lexists(os.path.join(teams, name, mark))"
    },
    "kb:a-plan-that-git-ignores-is-not-named": {
        "kind": "replace",
        "path": "scripts/loop/kbsync.sh",
        "find": "  git -C \"$DOCS_DIR\" check-ignore -q plan.md 2>/dev/null",
        "replace": "  false"
    },
    "kb:a-rebase-never-meets-the-lock": {
        "kind": "replace",
        "path": "scripts/agentware_lib/ops/saveindex.py",
        "find": "        if work and work.work != \"merge\":",
        "replace": "        if False:"
    },
    "kb:a-note-follows-its-team": {
        "kind": "replace",
        "path": "scripts/agentware_lib/ops/fetchedlook.py",
        "find": "    if not number:\n        return team",
        "replace": "    if True:\n        return team"
    },
}
