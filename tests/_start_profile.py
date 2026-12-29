"""The profile `start`: which test modules must hold on macOS, Linux and Windows.

`tests/_ci_gate.py` makes one stage of each module here, and `start.yml` runs them in
one job per system, on Windows in three (START_PARTS). The table grows with every new test
module, the runner does not: so it is a file of its own. `_ci_gate` hands all these names on.
"""

import sys

SYSTEMS = ("macos", "linux", "windows")

#: THE PROFILE `start`: (module, systems, reason). A module that has a meaning on
#: some systems only names them, with the reason; an empty reason means all three.
#: No module here may skip a test: `tests/gates/test_ci_gate_stages.py`.
START_MODULES = (
    ("tests.e2e.test_read_wall", SYSTEMS, ""),
    ("tests.gates.test_ci_parts", SYSTEMS, ""),
    ("tests.gates.test_clean_wrapper", SYSTEMS, ""),
    ("tests.gates.test_one_git_writer", SYSTEMS, ""),
    ("tests.gates.test_stage_limit", SYSTEMS, ""),
    ("tests.integration.test_harness_present", SYSTEMS, ""),
    ("tests.integration.test_lock_matrix", SYSTEMS, ""),
    ("tests.integration.test_lock_reading", SYSTEMS, ""),
    ("tests.integration.test_new_person", SYSTEMS, ""),
    ("tests.integration.test_no_lock_no_write", SYSTEMS, ""),
    ("tests.integration.test_older_engine", SYSTEMS, ""),
    ("tests.integration.test_printed_lines", SYSTEMS, ""),
    ("tests.integration.test_private_logs", SYSTEMS, ""),
    ("tests.integration.test_record_twin", SYSTEMS, ""),
    ("tests.integration.test_night", SYSTEMS, ""),
    ("tests.integration.test_run_begin", SYSTEMS, ""),
    ("tests.integration.test_run_record", SYSTEMS, ""),
    ("tests.integration.test_session_lookup", SYSTEMS, ""),
    ("tests.integration.test_session_save", SYSTEMS, ""),
    ("tests.integration.test_setup", SYSTEMS, ""),
    ("tests.integration.test_setup_before", SYSTEMS, ""),
    ("tests.integration.test_setup_harness", SYSTEMS, ""),
    ("tests.integration.test_setup_session", SYSTEMS, ""),
    ("tests.integration.test_start", SYSTEMS, ""),
    ("tests.integration.test_start_gate", SYSTEMS, ""),
    ("tests.integration.test_start_harness", SYSTEMS, ""),
    ("tests.integration.test_start_real", SYSTEMS, ""),
    ("tests.integration.test_start_status", SYSTEMS, ""),
    ("tests.integration.test_start_ways", SYSTEMS, ""),
    ("tests.integration.test_start_windows", ("windows",),
     "Only Windows starts our programs through .cmd files, in PowerShell and in cmd."),
    ("tests.integration.test_two_clones", SYSTEMS, ""),
    ("tests.integration.test_wall_trial", ("windows",),
     "Only Windows has permissions that can lock a session out of a folder "
     "without an administrator."),
    ("tests.integration.test_writers_save", SYSTEMS, ""),
    ("tests.integration.test_wrong_place", SYSTEMS, ""),
    ("tests.unit.core.test_cmdline", SYSTEMS, ""),
    ("tests.unit.core.test_jobrecord", SYSTEMS, ""),
    ("tests.unit.core.test_kblayout", SYSTEMS, ""),
    ("tests.unit.core.test_linkedpath", SYSTEMS, ""),
    ("tests.unit.core.test_livingprocs", SYSTEMS, ""),
    ("tests.unit.core.test_mayuse", SYSTEMS, ""),
    ("tests.unit.core.test_mayuse_start", SYSTEMS, ""),
    ("tests.unit.core.test_mysettings", SYSTEMS, ""),
    ("tests.unit.core.test_notenames", SYSTEMS, ""),
    ("tests.unit.core.test_oldplace", SYSTEMS, ""),
    ("tests.unit.core.test_personterminal", SYSTEMS, ""),
    ("tests.unit.core.test_placecheck", SYSTEMS, ""),
    ("tests.unit.core.test_placewords", SYSTEMS, ""),
    ("tests.unit.core.test_say", SYSTEMS, ""),
    ("tests.unit.core.test_saysetup", SYSTEMS, ""),
    ("tests.unit.core.test_saystart", SYSTEMS, ""),
    ("tests.unit.core.test_sayteam", SYSTEMS, ""),
    ("tests.unit.core.test_sessionplace", SYSTEMS, ""),
    ("tests.unit.core.test_startrecord", SYSTEMS, ""),
    ("tests.unit.core.test_teamid", SYSTEMS, ""),
    ("tests.unit.core.test_teamname", SYSTEMS, ""),
    ("tests.unit.core.test_typedline", SYSTEMS, ""),
    ("tests.unit.core.test_whichteam", SYSTEMS, ""),
    ("tests.unit.core.test_whichteam_before", SYSTEMS, ""),
    ("tests.unit.core.test_wholefile", SYSTEMS, ""),
    ("tests.unit.features.test_aftercommand", SYSTEMS, ""),
    ("tests.unit.features.test_dreamgit", SYSTEMS, ""),
    ("tests.unit.features.test_placesetup", SYSTEMS, ""),
    ("tests.unit.features.test_setupcopy", SYSTEMS, ""),
    ("tests.unit.features.test_setupfound", SYSTEMS, ""),
    ("tests.unit.features.test_setupharness", SYSTEMS, ""),
    ("tests.unit.features.test_setuprepo", SYSTEMS, ""),
    ("tests.unit.features.test_skillowner", SYSTEMS, ""),
    ("tests.unit.features.test_stephealthgate", SYSTEMS, ""),
    ("tests.unit.features.test_stepindexrebuild", SYSTEMS, ""),
    ("tests.unit.features.test_stepkbgit", SYSTEMS, ""),
    ("tests.unit.features.test_stepkbpull", SYSTEMS, ""),
    ("tests.unit.ops.test_asideword", SYSTEMS, ""),
    ("tests.unit.ops.test_asking", SYSTEMS, ""),
    ("tests.unit.ops.test_branchword", SYSTEMS, ""),
    ("tests.unit.ops.test_closedplaces", SYSTEMS, ""),
    ("tests.unit.ops.test_codexopts", SYSTEMS, ""),
    ("tests.unit.ops.test_codexrules", SYSTEMS, ""),
    ("tests.unit.ops.test_fetchedlook", SYSTEMS, ""),
    ("tests.unit.ops.test_fleetshard", SYSTEMS, ""),
    ("tests.unit.ops.test_gate", SYSTEMS, ""),
    ("tests.unit.ops.test_gitenv", SYSTEMS, ""),
    ("tests.unit.ops.test_gitlogin", SYSTEMS, ""),
    ("tests.unit.ops.test_gitobjects", SYSTEMS, ""),
    ("tests.unit.ops.test_harnessopts", SYSTEMS, ""),
    ("tests.unit.ops.test_keyscan", SYSTEMS, ""),
    ("tests.unit.ops.test_memorymake", SYSTEMS, ""),
    ("tests.unit.ops.test_namedplaces", SYSTEMS, ""),
    ("tests.unit.ops.test_programrun", SYSTEMS, ""),
    ("tests.unit.ops.test_nightround", SYSTEMS, ""),
    ("tests.unit.ops.test_runstart", SYSTEMS, ""),
    ("tests.unit.ops.test_saveagain", SYSTEMS, ""),
    ("tests.unit.ops.test_saveanswer", SYSTEMS, ""),
    ("tests.unit.ops.test_savebranch", SYSTEMS, ""),
    ("tests.unit.ops.test_savecopy", SYSTEMS, ""),
    ("tests.unit.ops.test_savekeys", SYSTEMS, ""),
    ("tests.unit.ops.test_savelist", SYSTEMS, ""),
    ("tests.unit.ops.test_savelists", SYSTEMS, ""),
    ("tests.unit.ops.test_savelook", SYSTEMS, ""),
    ("tests.unit.ops.test_savemerge", SYSTEMS, ""),
    ("tests.unit.ops.test_savemove", SYSTEMS, ""),
    ("tests.unit.ops.test_saver", SYSTEMS, ""),
    ("tests.unit.ops.test_saver_stopped", SYSTEMS, ""),
    ("tests.unit.ops.test_saverundo", SYSTEMS, ""),
    ("tests.unit.ops.test_savesend", SYSTEMS, ""),
    ("tests.unit.ops.test_saveserver", SYSTEMS, ""),
    ("tests.unit.ops.test_savewritten", SYSTEMS, ""),
    ("tests.unit.ops.test_shelf", SYSTEMS, ""),
    ("tests.unit.ops.test_shelfcopy", SYSTEMS, ""),
    ("tests.unit.ops.test_shelllock", SYSTEMS, ""),
    ("tests.unit.ops.test_startcmd", SYSTEMS, ""),
    ("tests.unit.ops.test_statuscmd", SYSTEMS, ""),
    ("tests.unit.ops.test_team_made", SYSTEMS, ""),
    ("tests.unit.ops.test_teamsave", SYSTEMS, ""),
    ("tests.unit.ops.test_typedword", SYSTEMS, ""),
)

#: The modules of START_MODULES that open the real Claude Code and Codex. Only
#: `start.yml` installs those, so every collection by folder leaves these out
#: (`leave_to_start_yml`) and a run of the suite prints their names.
NEEDS_REAL_PROGRAMS = (
    "tests.e2e.test_read_wall",
    "tests.integration.test_harness_present",
    "tests.integration.test_run_record",
    "tests.integration.test_start_gate",
    "tests.integration.test_start_status",
    "tests.integration.test_start_ways",
    "tests.integration.test_start_harness",
    "tests.integration.test_setup_harness",
    "tests.integration.test_start_real",
    "tests.integration.test_start_windows",
    "tests.integration.test_wall_trial",
)

#: Nothing runs beside these on Windows. They leave the lock file of a dead git, or a
#: cut move, and the saver puts it right only while no git runs in the folder. Windows
#: cannot say in which folder a process works, so there every `git.exe` of the computer
#: counts (`saverundo.living`), and beside other stages there always is one.
ALONE_ON_WINDOWS = (
    "tests.integration.test_two_clones",
    "tests.unit.features.test_aftercommand",
    "tests.unit.ops.test_savemove",
    "tests.unit.ops.test_saver_stopped",
    "tests.unit.ops.test_typedword",
)


def system_name(platform=None):
    """This computer in the words of START_MODULES."""
    return {"darwin": "macos", "win32": "windows"}.get(
        sys.platform if platform is None else platform, "linux")


def leave_to_start_yml(loader, tests, pattern):
    """The `load_tests` of a module in NEEDS_REAL_PROGRAMS.

    unittest hands over a file pattern when it collects a folder, and None when
    the module was named. So a folder run on a computer without the programs
    leaves the module out, and naming it always runs it.
    """
    return tests if pattern is None else loader.suiteClass()


#: THE PARTS OF THE PROFILE `start`: on Windows, where one git takes a tenth of a second,
#: each is a job of its own, or the job goes over its limit. A module that nobody has
#: placed stands in `programs` if it opens the real programs, else in `modules`. So a part
#: that gets too long hands some of its modules over, here.
#: Minutes on a slow Windows of GitHub, of commit 6d79ba2 on 29 December 2026: 24, 24, 26.
START_PARTS = ("programs", "modules", "saver")

#: `saver`: what writes, saves and sends, with all that has to run alone for it, and the
#: two that type every command.
_SAVING = (
    "tests.integration.test_lock_matrix",
    "tests.integration.test_lock_reading",
    "tests.integration.test_no_lock_no_write",
    "tests.integration.test_session_save",
    "tests.integration.test_writers_save",
    "tests.unit.features.test_dreamgit",
    "tests.unit.features.test_stepkbgit",
    "tests.unit.features.test_stepkbpull",
    "tests.unit.ops.test_asideword",
    "tests.unit.ops.test_branchword",
    "tests.unit.ops.test_fetchedlook",
    "tests.unit.ops.test_gitenv",
    "tests.unit.ops.test_gitlogin",
    "tests.unit.ops.test_gitobjects",
    "tests.unit.ops.test_keyscan",
    "tests.unit.ops.test_memorymake",
    "tests.unit.ops.test_saveagain",
    "tests.unit.ops.test_saveanswer",
    "tests.unit.ops.test_savebranch",
    "tests.unit.ops.test_savecopy",
    "tests.unit.ops.test_savekeys",
    "tests.unit.ops.test_savelist",
    "tests.unit.ops.test_savelists",
    "tests.unit.ops.test_savelook",
    "tests.unit.ops.test_savemerge",
    "tests.unit.ops.test_saver",
    "tests.unit.ops.test_saverundo",
    "tests.unit.ops.test_savesend",
    "tests.unit.ops.test_saveserver",
    "tests.unit.ops.test_savewritten",
    "tests.unit.ops.test_shelf",
    "tests.unit.ops.test_shelfcopy",
    "tests.unit.ops.test_team_made",
    "tests.unit.ops.test_teamsave",
)
#: What opens the real programs runs alone, one after the other, and all of it is too long
#: for one job: these begin the job of the others.
_BEFORE_THE_MODULES = (
    "tests.e2e.test_read_wall",
    "tests.integration.test_start_gate",
    "tests.integration.test_start_ways",
    "tests.integration.test_start_windows",
)
PLACED = {"saver": ALONE_ON_WINDOWS + _SAVING, "modules": _BEFORE_THE_MODULES}


def part_of(module):
    """The part of the profile `start` in which this module stands: always one."""
    for part, modules in PLACED.items():
        if module in modules:
            return part
    return START_PARTS[module not in NEEDS_REAL_PROGRAMS]


def start_part_errors():
    """What is wrong with PLACED: a module in two places, or a name that is none."""
    names = [module for modules in PLACED.values() for module in modules]
    known = {module for module, _systems, _why in START_MODULES}
    return (["%s is placed %d times" % (name, names.count(name))
             for name in sorted(set(names)) if names.count(name) > 1]
            + ["%s is placed, but is no module of the profile" % name
               for name in sorted(set(names) - known)]
            + ["no part is called " + part for part in PLACED if part not in START_PARTS])


def runs_beside(module, system):
    """May this module of the profile `start` run beside others on this system?"""
    return module not in NEEDS_REAL_PROGRAMS and not (
        system == "windows" and module in ALONE_ON_WINDOWS)
