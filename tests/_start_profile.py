"""The profile `start`: which test modules must hold on macOS, Linux and Windows.

`tests/_ci_gate.py` makes one stage of each module here, and `start.yml` runs them in
one job on Linux and in several on macOS and Windows (`START_PARTS`). The table grows with every new test
module, the runner does not: so it is a file of its own. `_ci_gate` hands all these names on.
"""

import sys

SYSTEMS = ("macos", "linux", "windows")

#: THE PROFILE `start`: (module, systems, reason). A module that has a meaning on
#: some systems only names them, with the reason; an empty reason means all three.
#: No module here may skip a test: `tests/gates/test_ci_gate_stages.py`.
START_MODULES = (
    ("tests.e2e.test_first_start_e2e", SYSTEMS, ""),
    ("tests.e2e.test_read_wall", SYSTEMS, ""),
    ("tests.gates.test_ci_parts", SYSTEMS, ""),
    ("tests.gates.test_clean_wrapper", SYSTEMS, ""),
    ("tests.gates.test_facade_names", SYSTEMS, ""),
    ("tests.gates.test_one_git_writer", SYSTEMS, ""),
    ("tests.gates.test_one_harness_door", SYSTEMS, ""),
    ("tests.gates.test_one_logs_dir", SYSTEMS, ""),
    ("tests.integration.test_day_of_change", SYSTEMS, ""),
    ("tests.integration.test_folder_removed", SYSTEMS, ""),
    ("tests.integration.test_harness_present", SYSTEMS, ""),
    ("tests.integration.test_job_places", SYSTEMS, ""),
    ("tests.integration.test_lock_matrix", SYSTEMS, ""),
    ("tests.integration.test_lock_reading", SYSTEMS, ""),
    ("tests.integration.test_lock_servers", SYSTEMS, ""),
    ("tests.integration.test_new_person", SYSTEMS, ""),
    ("tests.integration.test_no_lock_no_write", SYSTEMS, ""),
    ("tests.integration.test_night_keeps_chats", SYSTEMS, ""),
    ("tests.integration.test_older_engine", SYSTEMS, ""),
    ("tests.integration.test_outside_text", SYSTEMS, ""),
    ("tests.integration.test_own_places", SYSTEMS, ""),
    ("tests.integration.test_printed_lines", SYSTEMS, ""),
    ("tests.integration.test_private_inside", SYSTEMS, ""),
    ("tests.integration.test_private_logs", SYSTEMS, ""),
    ("tests.integration.test_private_stays", SYSTEMS, ""),
    ("tests.integration.test_record_twin", SYSTEMS, ""),
    ("tests.integration.test_night", SYSTEMS, ""),
    ("tests.integration.test_refused_half_way", SYSTEMS, ""),
    ("tests.integration.test_renamed_team", SYSTEMS, ""),
    ("tests.integration.test_run_begin", SYSTEMS, ""),
    ("tests.integration.test_run_record", SYSTEMS, ""),
    ("tests.integration.test_session_lookup", SYSTEMS, ""),
    ("tests.integration.test_session_save", SYSTEMS, ""),
    ("tests.integration.test_session_shell", SYSTEMS, ""),
    ("tests.integration.test_setup", SYSTEMS, ""),
    ("tests.integration.test_setup_before", SYSTEMS, ""),
    ("tests.integration.test_setup_halfway", SYSTEMS, ""),
    ("tests.integration.test_setup_harness", SYSTEMS, ""),
    ("tests.integration.test_setup_old_memory", SYSTEMS, ""),
    ("tests.integration.test_setup_session", SYSTEMS, ""),
    ("tests.integration.test_start", SYSTEMS, ""),
    ("tests.integration.test_start_codex", SYSTEMS, ""),
    ("tests.integration.test_start_gate", SYSTEMS, ""),
    ("tests.integration.test_start_harness", SYSTEMS, ""),
    ("tests.integration.test_start_many_names", SYSTEMS, ""),
    ("tests.integration.test_start_real", SYSTEMS, ""),
    ("tests.integration.test_start_status", SYSTEMS, ""),
    ("tests.integration.test_start_terminal", ("macos", "linux"),
     "Python can open no terminal of its own on Windows, and only its screen knows /resume."),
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
    ("tests.unit.core.test_foreignfolder", SYSTEMS, ""),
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
    ("tests.unit.features.test_indexcmd_answers", SYSTEMS, ""),
    ("tests.unit.features.test_placesetup", SYSTEMS, ""),
    ("tests.unit.features.test_setupbefore", SYSTEMS, ""),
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
    ("tests.unit.ops.test_emptymerge", SYSTEMS, ""),
    ("tests.unit.ops.test_fetchedlook", SYSTEMS, ""),
    ("tests.unit.ops.test_fleetshard", SYSTEMS, ""),
    ("tests.unit.ops.test_formerly", SYSTEMS, ""),
    ("tests.unit.ops.test_gate", SYSTEMS, ""),
    ("tests.unit.ops.test_gitenv", SYSTEMS, ""),
    ("tests.unit.ops.test_gitindex", SYSTEMS, ""),
    ("tests.unit.ops.test_gitlists", SYSTEMS, ""),
    ("tests.unit.ops.test_gitlogin", SYSTEMS, ""),
    ("tests.unit.ops.test_gitobjects", SYSTEMS, ""),
    ("tests.unit.ops.test_harnessopts", SYSTEMS, ""),
    ("tests.unit.ops.test_hookadds", SYSTEMS, ""),
    ("tests.unit.ops.test_keyscan", SYSTEMS, ""),
    ("tests.unit.ops.test_memorymake", SYSTEMS, ""),
    ("tests.unit.ops.test_namedplaces", SYSTEMS, ""),
    ("tests.unit.ops.test_programrun", SYSTEMS, ""),
    ("tests.unit.ops.test_nightround", SYSTEMS, ""),
    ("tests.unit.ops.test_runstart", SYSTEMS, ""),
    ("tests.unit.ops.test_saveadded", SYSTEMS, ""),
    ("tests.unit.ops.test_saveagain", SYSTEMS, ""),
    ("tests.unit.ops.test_saveanswer", SYSTEMS, ""),
    ("tests.unit.ops.test_savebranch", SYSTEMS, ""),
    ("tests.unit.ops.test_savecopy", SYSTEMS, ""),
    ("tests.unit.ops.test_savehidden", SYSTEMS, ""),
    ("tests.unit.ops.test_savehome", SYSTEMS, ""),
    ("tests.unit.ops.test_saveindex", SYSTEMS, ""),
    ("tests.unit.ops.test_savekeys", SYSTEMS, ""),
    ("tests.unit.ops.test_savelist", SYSTEMS, ""),
    ("tests.unit.ops.test_savelists", SYSTEMS, ""),
    ("tests.unit.ops.test_savelook", SYSTEMS, ""),
    ("tests.unit.ops.test_savemerge", SYSTEMS, ""),
    ("tests.unit.ops.test_savemove", SYSTEMS, ""),
    ("tests.unit.ops.test_savemove_teams", SYSTEMS, ""),
    ("tests.unit.ops.test_saver", SYSTEMS, ""),
    ("tests.unit.ops.test_saver_places", SYSTEMS, ""),
    ("tests.unit.ops.test_saver_stopped", SYSTEMS, ""),
    ("tests.unit.ops.test_saverundo", SYSTEMS, ""),
    ("tests.unit.ops.test_savesend", SYSTEMS, ""),
    ("tests.unit.ops.test_savesend_shelf", SYSTEMS, ""),
    ("tests.unit.ops.test_saveserver", SYSTEMS, ""),
    ("tests.unit.ops.test_savewaits", SYSTEMS, ""),
    ("tests.unit.ops.test_savewritten", SYSTEMS, ""),
    ("tests.unit.ops.test_shelf", SYSTEMS, ""),
    ("tests.unit.ops.test_shelfcopy", SYSTEMS, ""),
    ("tests.unit.ops.test_shelllock", SYSTEMS, ""),
    ("tests.unit.ops.test_startcmd", SYSTEMS, ""),
    ("tests.unit.ops.test_statuscmd", SYSTEMS, ""),
    ("tests.unit.ops.test_team_made", SYSTEMS, ""),
    ("tests.unit.ops.test_teamsave", SYSTEMS, ""),
    ("tests.unit.ops.test_staging", SYSTEMS, ""),
    ("tests.unit.ops.test_typedword", SYSTEMS, ""),
    ("tests.unit.ops.test_usagecount_session", SYSTEMS, ""),
    ("tests.unit.ops.test_usageday_session", SYSTEMS, ""),
    ("tests.unit.ops.test_usagedue_session", SYSTEMS, ""),
)

#: The modules of START_MODULES that open the real Claude Code and Codex. Only
#: `start.yml` installs those, so every collection by folder leaves these out
#: (`leave_to_start_yml`) and a run of the suite prints their names.
NEEDS_REAL_PROGRAMS = (
    "tests.e2e.test_first_start_e2e",
    "tests.e2e.test_read_wall",
    "tests.integration.test_harness_present",
    "tests.integration.test_run_record",
    "tests.integration.test_setup_harness",
    "tests.integration.test_start_codex",
    "tests.integration.test_start_gate",
    "tests.integration.test_start_harness",
    "tests.integration.test_start_many_names",
    "tests.integration.test_start_real",
    "tests.integration.test_start_status",
    "tests.integration.test_start_terminal",
    "tests.integration.test_start_ways",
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
    "tests.unit.ops.test_saveindex",
    "tests.unit.ops.test_savemove",
    "tests.unit.ops.test_saver_stopped",
    "tests.unit.ops.test_typedword",
)


#: THE PARTS OF THE PROFILE `start`: on macOS and Windows, where a program starts slowly,
#: each is a job of its own, or the job goes over its limit. A module has its part by a
#: rule, so a new one stands in exactly one by itself.
#: Minutes on GitHub (commits b83d331 and 3d600d5): macOS 12, 27 to 31, 14 and more; Windows
#: 14 to 17, 26 to 29, 27 to 29. On 1 January 2027 a slow Windows needed more than 45 for the
#: modules, which were at 30: since then `setup` is a part. On 2 January one needed more for
#: the real programs, by the 7 to 10 of the newcomer: since then he stands in `setup`, which
#: takes 9 to 14 there.
START_PARTS = ("programs", "modules", "saver", "setup")


def part_of(module):
    """The part of the profile `start` in which this module stands.

    `programs`: what opens the real programs. `saver`: the parts of memfor that write, save
    and send, with all that has to run alone for them. `setup`: what `memfor setup` does, and
    the newcomer, whose way begins with it in the real programs.
    `modules`: everything else, and the wall trial: `ci_jobs.py` of the maintainers reads its
    answer in `start (windows)`.
    """
    if module == "tests.e2e.test_first_start_e2e":
        return "setup"
    if module in NEEDS_REAL_PROGRAMS and module != "tests.integration.test_wall_trial":
        return "programs"
    if module.startswith("tests.unit.ops.") or module in ALONE_ON_WINDOWS:
        return "saver"
    return "setup" if "setup" in module else "modules"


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


def runs_beside(module, system):
    """May this module of the profile `start` run beside others on this system?"""
    return module not in NEEDS_REAL_PROGRAMS and not (
        system == "windows" and module in ALONE_ON_WINDOWS)
