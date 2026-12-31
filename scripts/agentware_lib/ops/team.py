"""agentware_lib.ops.team -- the org `team` domain: registry.json access + onboarding.

Owns: (1) the org team-membership registry primitives -- the registry path resolver
(registry_path), the tolerant read-only parser (load_registry), the O5 membership
validation (registry_membership_errors: well-formed + UNIQUE (user, team) rows +
known-team refs), and the idempotent member-add mutation (_registry_add_member); and
(2) the team onboarding surface (moved in wave-6 seam 17, once NON_INDEXED_DIRS/
_ensure_kb_gitignore landed in core.kblayout): the canonical-structure scaffolder
_scaffold_team_dir, its `team list|create|register` handler cmd_team, and the `team`
parser registrar register_team.

Does NOT own: what makes a new team ready for its first chat, `.initialized`, its id and
its templates (ops.memorymake, which `team create` calls); the org-invariant lint (lint_org / cmd_org_lint, still RESIDENT in
scripts/agentware -- a later seam); the fleet telemetry/reporter + org/template lint +
the fleet org-root resolver _fleet_org_root (ops.fleet); and fleet provenance emit
(emit_onboarding_metric -> ops.metrics).

Layer deps: ops.team -> core (config/dates/filelock/kblayout/orgkeys/placecheck/routing/sayteam/startrecord/
teamname/wholefile) DOWNWARD +
knowledge.index (index_path/save_index/_index_lock/KNOWLEDGE_SUBDIRS) DOWNWARD + the SAME-LAYER
ops.fleet (imported as _fleet, for _fleet._fleet_org_root -- acyclic: fleet does NOT
import team) and ops.teamsave (the id, the save and the send of the two commands). Nothing above ops imports team.

Determinism: read-only parse (INV-2 tolerant) for the readers; _registry_add_member is
an idempotent JSON mutation of teams/registry.json (deterministic, sort_keys writes);
_scaffold_team_dir is idempotent (makedirs exist_ok, never clobbers).

_EXPORTS is imported BY NAME onto the scripts/agentware facade so the resident org-lint
consumer + the moved cmd_team/_scaffold_team_dir resolve the registry names as bare names
and load_cli tests reach them as CLI.<name>. register_team is NOT exported (it is declared
in this module's `__verbs__`).
Fan-in: 1 (modules that import this; see catalog/modules.json depended_on_by; regen: python3 tests/_manifest_gen.py --write).
"""

import contextlib
import hashlib
import json
import os
import sys
import time

import agentware_lib.core.config as config
import agentware_lib.core.config.mysettings as mysettings
import agentware_lib.core.dates as dates
import agentware_lib.core.filelock as filelock
import agentware_lib.core.kblayout as kblayout
import agentware_lib.core.orgkeys as orgkeys
import agentware_lib.core.placecheck as placecheck
import agentware_lib.core.routing as routing
import agentware_lib.core.say as say
import agentware_lib.core.saystart as saystart
import agentware_lib.core.sayteam as sayteam
import agentware_lib.core.startrecord as startrecord
import agentware_lib.core.teamname as teamname
import agentware_lib.core.wholefile as wholefile
import agentware_lib.knowledge.index as index
import agentware_lib.ops.fleet as _fleet
import agentware_lib.ops.teamsave as teamsave


def registry_path(org_root):
    """Absolute path to teams/registry.json under org_root."""
    return os.path.join(org_root, orgkeys.ORG_REGISTRY_REL)


def load_registry(org_root):
    """Parse teams/registry.json -> dict, or a fresh empty registry. Tolerant.

    Returns {"version":1, "teams":[...], "members":[...]}. A missing/invalid file
    yields the empty shape so callers can create the first team. Read-only.
    """
    p = registry_path(org_root)
    try:
        # Waits out a concurrent replace: read as "missing", a merely busy registry
        # would be overwritten with a near-empty one by the next member added.
        with filelock.retry_busy(open, p, "r", encoding="utf-8") as f:
            d = json.load(f)
        if isinstance(d, dict):
            d.setdefault("version", 1)
            d.setdefault("teams", [])
            d.setdefault("members", [])
            return d
    except (OSError, ValueError):
        pass
    return {"version": 1, "teams": [], "members": []}


def registry_membership_errors(reg):
    """O5 validation: well-formed + UNIQUE (user, team) rows. Returns [errors]."""
    errs = []
    seen = set()
    for m in reg.get("members") or []:
        if not isinstance(m, dict) or "user" not in m or "team" not in m:
            errs.append("malformed member row: %r" % (m,))
            continue
        key = (m["user"], m["team"])
        if key in seen:
            errs.append("duplicate (user, team) row: %s" % (key,))
        seen.add(key)
    team_names = {t.get("name") for t in (reg.get("teams") or []) if isinstance(t, dict)}
    for m in reg.get("members") or []:
        if isinstance(m, dict) and m.get("team") and m["team"] not in team_names:
            errs.append("member %s references unknown team %s"
                        % (m.get("user"), m.get("team")))
    return errs


def _registry_lock_dir(org_root):
    """The machine-local folder whose lock guards this org root's registry.

    Beside config.env, never in the org root: that is a git repo with no ignore
    rule for a lock, and one untracked file there makes every `kb-git pull` skip.
    """
    root = os.path.normcase(os.path.realpath(org_root))
    name = "org-" + hashlib.sha256(root.encode("utf-8", "replace")).hexdigest()[:16]
    return os.path.join(os.path.dirname(config.HOME_CONFIG), "locks", name)


@contextlib.contextmanager
def _registry_lock(org_root):
    """Hold this org root's registry, or NoLock names the org root.

    The lock itself makes no folder; this one is ours, so it is made here.
    """
    folder = _registry_lock_dir(org_root)
    os.makedirs(folder, exist_ok=True)
    try:
        with index._index_lock(folder):
            yield
    except filelock.NoLock as refused:
        if refused.folder == folder:
            refused.folder = org_root
        raise


def _registry_add_member(org_root, user, team, max_retries=8):
    """Append a UNIQUE (user, team) row to teams/registry.json (idempotent).

    The whole load -> append -> save runs under one lock per org root, so one
    user's concurrent joins on one host all land. Others meet in git.
    """
    with _registry_lock(org_root):
        return _registry_add_member_locked(org_root, user, team, max_retries)


def _registry_add_member_locked(org_root, user, team, max_retries):
    """_registry_add_member's body: a failed write is retried with exponential
    backoff + jitter. Returns (ok, note). Deterministic jitter (index-derived, no
    RNG)."""
    for attempt in range(max_retries):
        reg = load_registry(org_root)
        as_it_was = json.dumps(reg, sort_keys=True)
        # Ensure the team is listed.
        if not any(t.get("name") == team for t in reg["teams"]):
            reg["teams"].append({"name": team,
                                 "path": "%s/%s" % (orgkeys.ORG_TEAMS_DIR, team),
                                 "created": dates._today()})
        # Idempotent membership.
        known = any(m.get("user") == user and m.get("team") == team
                    for m in reg["members"])
        note = "already a member" if known else "registered"
        if not known:
            reg["members"].append({"user": user, "team": team})
        _name_the_ids(org_root, reg)
        if json.dumps(reg, sort_keys=True) == as_it_was:
            return True, note
        errs = registry_membership_errors(reg)
        if errs:
            return False, "; ".join(errs)
        p = registry_path(org_root)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        try:
            # Whole or not at all, so a concurrent reader never sees half a list.
            wholefile.write_whole(p, json.dumps(reg, indent=2, sort_keys=True) + "\n")
            return True, note
        except OSError as e:
            # Backoff + deterministic jitter (attempt-derived), then retry.
            time.sleep(min(0.05 * (2 ** attempt) + 0.01 * attempt, 1.0))
            last = str(e)
    return False, "registry write failed after %d attempts: %s" % (max_retries, last)


def _name_the_ids(org_root, reg):
    """Every member row says which team it means: a name can go to another team."""
    ids = teamsave.ids(org_root)
    for row in reg["members"]:
        if isinstance(row, dict) and row.get("team") in ids:
            row["team_id"] = ids[row["team"]]


def _scaffold_team_dir(org_root, team):
    """Create teams/<team>/ with the canonical KB structure (idempotent).

    Reuses the init subdir set (KNOWLEDGE_SUBDIRS + work/logs/profiles) + prompts/
    references (attach-conformance dirs) + fleet/. NEVER clobbers existing entries.
    Returns the absolute team dir path.
    """
    tdir = os.path.join(org_root, orgkeys.ORG_TEAMS_DIR, team)
    for sub in ("",) + index.KNOWLEDGE_SUBDIRS + kblayout.NON_INDEXED_DIRS + (orgkeys.ORG_FLEET_DIR, "benchmarks"):
        d = os.path.join(tdir, sub) if sub else tdir
        os.makedirs(d, exist_ok=True)
    # Seed a MAIN.md stub if absent (team profile — injected at session start).
    main = os.path.join(tdir, "MAIN.md")
    if not os.path.exists(main):
        wholefile.write_whole(
            main,
            "# %s — Team Knowledge Base (MAIN)\n\n"
            "> Team profile + active-work table. Injected at session start.\n\n"
            "## Team members\n\n| Handle | Role |\n|--------|------|\n\n"
            "## Active work\n\n| Feature | Status | Notes |\n|---------|--------|-------|\n"
            % team)
    kblayout._ensure_kb_gitignore(tdir)
    # Seed an empty index if absent (rebuild will regenerate).
    if not os.path.exists(index.index_path(tdir)):
        index.save_index(tdir, {"entries": [], "tags": {}})
    return tdir


def _with_repository(args):
    """The typed line once more, with the option that was missing."""
    words = ["agentware", "team", args.team_cmd,
             getattr(args, "name", None) or getattr(args, "team_name", None) or "NAME"]
    if getattr(args, "handle", None):
        words += ["--handle", args.handle]
    return say.suggest(words + ["--repo", "NAME"])


def _typed_repository(args):
    """The folder of the repository that `--repo` names, or without it the only one that
    the settings know. In a session it is always its own. None if the settings do not
    decide: this computer has none, or a variable names the memory. teamsave.Refused if
    nobody can say which one is meant.
    """
    typed = getattr(args, "repo", None)
    mine = startrecord.may_use(None, True, typed={"repo": typed})
    if mine is not None:
        return mine["REPO"]
    named = any((os.environ.get(key) or "").strip()
                for key in (orgkeys.ORG_ROOT_KEY, config.CONFIG_KEY))
    if typed is None and (named or not mysettings.is_there()):
        return None
    data = mysettings.load() or {}
    known = data.get("repositories") or {}
    if not known:
        raise mysettings.Unusable("nothing set up")
    if typed is None and len(known) > 1:
        raise teamsave.Refused("which repository", n=len(known), names=", ".join(sorted(known)),
                               again=_with_repository(args))
    repository = mysettings.Repository(data, mysettings.the_repository(data, typed))
    if not os.path.isdir(repository.folder):
        raise mysettings.Unusable("repository gone", repository=repository.name,
                                  path=repository.folder)
    return repository.folder


def _team_org_root():
    """The org root a `team` subcommand acts in, or None when there is none.

    Two sources in one fixed order: the explicit org key first, then the
    fleet resolver walking UP from the caller's knowledge dir — so an operator
    already standing inside a shard does not have to re-export the root. A setting that
    names a team which is not there still names the memory.
    """
    wrong = placecheck.look()
    if wrong and wrong.root:
        return wrong.root
    return config.resolve_org_root() or _fleet._fleet_org_root(
        config.require_knowledge_dir() or "")


def _team_caller_handle(args):
    """The caller handle a `create`/`register` row is written for, or None.

    Three sources in one fixed order (`--handle`, the resolver, `$USER`), then
    the SAME normalisation the registry's own reader applies — so a handle typed
    on the command line and one resolved from the environment can never produce
    two different member rows for one person.
    """
    handle = (getattr(args, "handle", None) or routing.resolve_user_handle()
              or os.environ.get("USER"))
    return routing._normalize_user_handle(handle) if handle else None


def _team_list(reg, as_json):
    """Render `team list` from an ALREADY-PARSED registry. Returns the exit code.

    Takes the parsed registry rather than the org root because rendering is not
    entitled to decide how the registry is read: `load_registry` is tolerant by
    contract (INV-2), and a renderer that re-read it could disagree with the
    caller about what "the registry" is.
    """
    if as_json:
        json.dump(reg, sys.stdout, indent=2, sort_keys=True)
        sys.stdout.write("\n")
        return 0
    print("teams (%d):" % len(reg.get("teams") or []))
    for t in reg.get("teams") or []:
        members = [m["user"] for m in reg.get("members") or []
                   if m.get("team") == t.get("name")]
        print("  %-20s %s" % (t.get("name"), ", ".join(sorted(members)) or "(no members)"))
    return 0


def _is_listed(org_root, team):
    return any(isinstance(t, dict) and t.get("name") == team
               for t in load_registry(org_root)["teams"])


def _is_known(org_root, team):
    return _is_listed(org_root, team) or team in placecheck.teams_here(org_root)


def _check_registry(org_root):
    """A list that cannot be read is never written anew: every row in it would go."""
    path = registry_path(org_root)
    if os.path.exists(path):
        try:
            with filelock.retry_busy(open, path, "r", encoding="utf-8") as f:
                data = json.load(f)
            if not isinstance(data, dict) or not all(
                    isinstance(data.get(k, []), list) for k in ("teams", "members")):
                raise ValueError("it is no list of teams")
        except (OSError, ValueError) as exc:
            raise teamsave.Refused("unreadable", root=org_root, why=exc) from exc


def _must_be_new(org_root, team, handle):
    """Nobody has a team of this name in the server's state, or it is the caller's."""
    members = [m.get("user") for m in load_registry(org_root)["members"]
               if isinstance(m, dict) and m.get("team") == team]
    if handle not in members:
        raise teamsave.Refused("taken", team=team, who=(members or ["somebody else"])[0])


def _write_team(args, sub, org_root, team, handle, new):
    """All that the two commands write, under the locks -> (the id of a team that is
    made now or None, what became of the member row), or None: there is no such team.
    """
    # The folder too stands under the lock: a refusal leaves none behind.
    with _registry_lock(org_root), teamsave.quiet(org_root):
        _check_registry(org_root)
        if new and _is_known(org_root, team):  # it has just come from the server
            _must_be_new(org_root, team, handle)
        copy = getattr(args, "new_id", False) and team in placecheck.teams_here(org_root)
        if sub == "register" and not copy and not _is_listed(org_root, team):
            return None
        made = _team_folder(args, sub, org_root, team, handle)
        return made, _registry_add_member(org_root, handle, team)


def _team_folder(args, sub, org_root, team, handle):
    """The folder and the id of the team, before the member list names it
    -> the id of a team that `create` puts into the member list, or None.
    """
    listed = _is_listed(org_root, team)
    here = team in placecheck.teams_here(org_root)
    made = not listed and not here
    if not made and not here:
        raise teamsave.Refused("no folder", team=team, root=org_root)
    another = getattr(args, "new_id", False)
    id_ = teamsave.number(org_root, team, made, another)
    creates = sub == "create" and not listed
    if creates:
        # Function-local: memorymake makes the folder with the parts of this module.
        import agentware_lib.ops.memorymake as memorymake
        try:
            memorymake.team_folder(org_root, team, handle, id_)
        except memorymake.NotMade as exc:
            raise teamsave.Refused(exc.situation, team=team) from exc
    elif id_:
        teamsave.write(org_root, team, id_)
    return teamsave.ids(org_root).get(team) if creates else None


def _set_default(org_root, team):
    """Persist the team to the machine-local config so the resolver points here; only if
    this computer has none yet, neither a team nor a folder that is named directly.
    """
    if not (config.resolve_team()
            or config._resolve_key_env_then_config(config.CONFIG_KEY)):
        config._set_config_value(orgkeys.ORG_TEAM_KEY, team)
        config._set_config_value(orgkeys.ORG_ROOT_KEY, org_root)


def _known_from_now_on(org_root, team, handle, is_default=True):
    """Enter the team into the settings of this computer -> sentences for the person.

    Without settings nobody is switched over: they begin when he types `memfor setup`.
    A chat changes none of them, so there the person gets the line for his terminal.
    The team is made already, so whatever is wrong here is told and is no refusal.
    With `--no-set-default` nothing here leads to the team, so a setup would not find it.
    """
    if not mysettings.is_there():
        return [sayteam.said("next")] if is_default else []
    if startrecord.may_use(None, False) is not None:
        return [sayteam.said("not entered", team=team, root=org_root,
                             why="a chat does not change them")]

    def enter(data):
        name = mysettings.repository_at(data, org_root)
        if name is None:
            raise mysettings.Unusable("not entered", reason="they do not hold this repository")
        me = data["repositories"][name].get("me")
        if not me or routing._normalize_user_handle(str(me)) != handle:
            return  # it is the team of a colleague
        id_ = teamsave.ids(org_root).get(team)
        if not id_:
            raise mysettings.Unusable("not entered", reason="it has no id yet")
        mysettings.enter_team(data, name, id_, team)
    try:
        mysettings.change(enter)
        return []
    except mysettings.Unusable as exc:
        why = exc.parts.get("reason") or "%s was made by a newer memfor" % mysettings.path()
    except filelock.NoLock as exc:
        why = ("another command is changing them" if exc.situation == "held"
               else "they cannot be locked")
    except (OSError, ValueError) as exc:
        why = str(exc)
    return [sayteam.said("not entered", team=team, why=why, root=org_root)]


def _team_join(args, sub, org_root, handle, as_json):
    """The shared `create`/`register` arm: guards, the registry mutation, the save and
    the send, the config persist and the two-mode emit. Returns the exit code.

    `create` and `register` are ONE body because they differ in exactly one
    decision — whether a team that does not exist yet is scaffolded or refused —
    and every other step (the member add, the config persist, the emit) is
    identical. Splitting them would duplicate four steps to avoid one branch.
    """
    team = getattr(args, "name", None) or getattr(args, "team_name", None)
    if not team:
        sys.stderr.write("agentware team %s: --name required\n" % sub)
        return 1
    if not handle:
        sys.stderr.write("agentware team %s: no handle (pass --handle or set "
                         "AGENTWARE_USER_HANDLE)\n" % sub)
        return 1
    try:
        return _team_joined(args, sub, org_root, handle, as_json, team)
    except teamsave.Refused as refused:
        sys.stderr.write("\n".join(refused.more + [
            sayteam.said(refused.situation, **refused.parts)]) + "\n")
        return 125


def _team_joined(args, sub, org_root, handle, as_json, team):
    """_team_join behind its guards; teamsave.Refused if nothing may be made."""
    _check_registry(org_root)
    new = sub == "create" and not _is_known(org_root, team)
    if new and teamname.why_not(team):
        raise teamsave.Refused("bad name", team=team, why=teamname.why_not(team))
    lines = teamsave.news(org_root)
    written = _write_team(args, sub, org_root, team, handle, new)
    if written is None:
        sys.stderr.write("agentware team register: team %r does not exist "
                         "(use `team create`)\n" % team)
        return 1
    made, (ok, note) = written
    if not ok:
        sys.stderr.write("agentware team %s: %s\n" % (sub, note))
        return 1
    more, code = teamsave.send(org_root, team, handle,
                               "chore(%s): team %s" % (team, sub), made)
    lines += more
    if made and len(load_registry(org_root)["teams"]) > 1:
        lines.append(sayteam.said("one more"))
    is_default = getattr(args, "set_default", True)
    if is_default and not mysettings.is_there():
        _set_default(org_root, team)
    lines += _known_from_now_on(org_root, team, handle, is_default)
    if lines:
        sys.stderr.write("\n".join(dict.fromkeys(lines)) + "\n")
    if as_json:
        json.dump({"team": team, "handle": handle, "action": sub, "note": note},
                  sys.stdout)
        sys.stdout.write("\n")
    else:
        print("team %s: %s -> %s (%s)" % (sub, handle, team, note))
    return code


def cmd_team_list(args):
    """`agentware team list` — print the teams/registry.json membership.

    A handler of its own, because cmd_team is a writer: it stands in the list that
    refuses an older engine and takes a lock, and a read needs neither.
    """
    org_root = _team_org_root()
    if not org_root:
        sys.stderr.write("agentware team: no org root (set AGENTWARE_ORG_ROOT)\n")
        return 1
    return _team_list(load_registry(org_root),
                      getattr(args, "format", "text") == "json")


def cmd_team(args):
    """`agentware team create|register` — org team onboarding (Task 6).

    create   — scaffold teams/<name>/ + append a registry row + persist AGENTWARE_TEAM.
    register — add the caller (handle) to an EXISTING team (JOIN); never re-scaffolds.
    Both give the team its id, and save and send it with the member list.

    A DISPATCH and nothing else: it resolves the org root every subcommand needs,
    picks the arm, and returns what the arm returns.
    """
    sub = getattr(args, "team_cmd", None)
    try:
        org_root = _typed_repository(args) or _team_org_root()
    except teamsave.Refused as refused:
        sys.stderr.write(sayteam.said(refused.situation, **refused.parts) + "\n")
        return 125
    except mysettings.Unusable as exc:
        sys.stderr.write(saystart.refused(exc.situation, saystart.SETUP, **exc.parts) + "\n")
        return 125
    if not org_root:
        sys.stderr.write("agentware team: no org root (set AGENTWARE_ORG_ROOT)\n")
        return 1
    as_json = getattr(args, "format", "text") == "json"

    handle = _team_caller_handle(args)

    if sub in ("create", "register"):
        return _team_join(args, sub, org_root, handle, as_json)

    sys.stderr.write("agentware team: unknown subcommand (list|create|register)\n")
    return 1


#: Verb declaration — the ONE place this verb is registered. Discovered by
#: `agentware_lib.verbs`, whose docstring explains the dunder name and the
#: sparse order key (the key IS the top-level --help position).
__verbs__ = (
    ("team", 2500, "register_team"),
)


def _name_arguments(parser, text):
    """NAME, or --name NAME as in older scripts."""
    one = parser.add_mutually_exclusive_group(required=True)
    one.add_argument("team_name", nargs="?", metavar="NAME", help=text)
    one.add_argument("--name", help="the same as NAME")


def _repository_argument(parser):
    parser.add_argument("--repo", default=None,
                        help="which of your repositories, by its name in "
                             "~/.memfor/settings.json (default: the only one)")


def register_team(sub, fmt_parent):
    # team -------------------------------------------------------------------
    # Org team onboarding: list/create/register against the
    # co-resident teams/registry.json.
    p_team = sub.add_parser(
        "team", parents=[fmt_parent],
        help="org team onboarding: list | create | register")
    team_sub = p_team.add_subparsers(dest="team_cmd")
    p_team_list = team_sub.add_parser("list", parents=[fmt_parent],
                                      help="list teams + members from teams/registry.json")
    p_team_list.set_defaults(func=cmd_team_list)
    p_team_create = team_sub.add_parser("create", parents=[fmt_parent],
                                        help="scaffold a NEW team folder + register the caller")
    _name_arguments(p_team_create, "the name of the new team")
    p_team_create.add_argument("--handle", default=None, help="caller handle (default: resolved)")
    p_team_create.add_argument("--no-set-default", dest="set_default",
                               action="store_false", default=True,
                               help="do NOT persist AGENTWARE_TEAM/ORG_ROOT to config")
    _repository_argument(p_team_create)
    p_team_create.set_defaults(func=cmd_team)
    p_team_register = team_sub.add_parser("register", parents=[fmt_parent],
                                          help="JOIN an existing team (adds the caller)")
    _name_arguments(p_team_register, "the name of an existing team")
    p_team_register.add_argument("--new-id", action="store_true", dest="new_id",
                                 help="this team's folder is a copy of another one in "
                                      "the same repository: give it an id of its own")
    p_team_register.add_argument("--handle", default=None, help="caller handle")
    p_team_register.add_argument("--no-set-default", dest="set_default",
                                 action="store_false", default=True,
                                 help="do NOT persist AGENTWARE_TEAM/ORG_ROOT to config")
    _repository_argument(p_team_register)
    p_team_register.set_defaults(func=cmd_team)


_EXPORTS = [
    'registry_path',
    'load_registry',
    'registry_membership_errors',
    '_registry_add_member',
    '_scaffold_team_dir',
    'cmd_team',
]
