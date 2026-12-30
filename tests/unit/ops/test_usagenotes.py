"""Owning unit file for `agentware_lib.ops.metrics.usagenotes` (R-MOD-06).

Which notes were found and opened, which searches found nothing and which skills were
used, read from made-up logs through the one walk of `usagechats.chats()`.
"""

import argparse
import contextlib
import datetime
import io
import json
import os
import unittest

from tests.unit.ops.test_usagechats import ChatsTestCase, moment, prompts, reviews, user
from tests.unit.ops.test_usagefailures import (
    DAY, FOUND, FOUND_JSON, FOUND_PLANS, NEXT, call, result, search,
    stop)

import agentware_lib.core.paths as paths  # noqa: E402
import agentware_lib.ops.metrics.usagechats as usagechats  # noqa: E402
import agentware_lib.ops.metrics.usagefailures as usagefailures  # noqa: E402
import agentware_lib.ops.metrics.usagenotes as usagenotes  # noqa: E402
import agentware_lib.retrieval.recallcmd as recallcmd  # noqa: E402

OLD, NEW, PAGE = "learnings/old.md", "learnings/new.md", "projects/web/index.md"
CREATED = {OLD: "2026-12-28", NEW: DAY, PAGE: "2026-12-01",
           "decisions/rm-on-windows.md": "2026-12-01",
           "skills/mine/SKILL.md": "2026-12-01",
           "skills-proposed/next/SKILL.md": "2026-12-01"}
SHIPPED = {"onboarding", "frontend-design"}
KB = "/home/x/kb/"
SKILL = ".claude/skills/onboarding/SKILL.md"
UTC = datetime.timezone.utc


def answered(*paths, text=FOUND):
    """The answer of a search that shows `paths`."""
    return "\n".join([text] + ["  [9.1] id\n    " + KB + path for path in paths])


def printed(results=0, overflow=0, as_json=False):
    """What `recall` itself prints."""
    skipped = [{"score": 1.0, "id": "a", "estimated_tokens": 5000, "path": OLD}] * overflow
    out = io.StringIO()
    if as_json:
        out.write(json.dumps({"query": "x", "strategy": "bm25", "count": results,
                              "results": [], "overflow": skipped,
                              "overflow_count": overflow}, indent=2) + "\n")
    else:
        with contextlib.redirect_stdout(out):
            recallcmd._print_recall_text(argparse.Namespace(
                query="x", top_k=5, token_budget=1500, category=None),
                "bm25", [], skipped, 0)
    return out.getvalue()


class NotesTestCase(ChatsTestCase):

    def log(self, *lines, **where):
        """A real log is written after its last line, also if that is from tomorrow."""
        path, later = super().log(*lines, **where), moment("2027-01-01T00:00:00").timestamp()
        os.utime(path, (later, later))
        return path

    def read(self, *lines, day=DAY, since="2026-12-01T00:00:00", created=None):
        """The chats as the walk hands them on until the end of `day`."""
        if lines:
            self.log(*lines)
        collector = usagefailures.Collector(usagenotes.looker(
            CREATED if created is None else created, SHIPPED))
        until = moment(day + "T00:00:00") + datetime.timedelta(days=1)
        usagechats.chats(self.kdir, moment(since), until, collector)
        return collector.chats

    def memory(self, *lines, day=DAY, since="2026-12-01T00:00:00", zone=UTC, **how):
        """What memory() says about `day`, without what is 0."""
        found = usagenotes.memory(self.read(*lines, day=day, since=since, **how),
                                  CREATED, moment(since), day, zone)
        return {name: value for name, value in found.items() if value}

    def skills(self, *lines, day=DAY, since="2026-12-01T00:00:00"):
        return usagenotes.skills(self.read(*lines, day=day, since=since),
                                 moment(since), day)

    def opened(self, command, tool="Bash", **given):
        """The notes that one action opened."""
        given = dict(given, command=command) if command else given
        [chat] = self.read(call("a", "10:00:00", tool, **given), result("a", "10:00:01"))
        return sorted(chat.logs[0][0].used.opened)

    def used(self, command):
        """The skills that one command opened."""
        return self.skills(call("a", "10:00:00", command=command), result("a", "10:00:01"))


class OpenedTest(NotesTestCase):

    def test_the_module_publishes_its_docstring_labels(self):
        for label in ("Owns:", "Does NOT own:", "Layer deps:"):
            self.assertIn(label, usagenotes.__doc__)

    def test_with_the_read_tool(self):
        for path in (KB + OLD, "C:\\Users\\John Doe\\kb/" + OLD, OLD, "../kb/" + OLD,
                     "C:\\kb\\learnings\\old.md"):
            with self.subTest(path):
                self.assertEqual(self.opened(None, "Read", file_path=path), [OLD])

    def test_with_each_command_that_reads(self):
        for command in (
                "cat %s", "sed -n 1,40p %s", "sed -n '5,9p' %s", "head -20 %s", "tail %s",
                "less %s", "grep -n x %s", "rg x %s", "awk '{print $1}' %s",
                "Get-Content %s", "cd /x && cat %s", "ls; cat %s", "ls\ncat %s",
                "cat %s | head -5", "(cat %s)", "x=$(cat %s)", "if true; then cat %s; fi",
                "cat %s 2>/dev/null", "cat %s 2>&1", "cat %s 2>$null", "cat %s >/dev/null",
                "cat %s &>/dev/null", "cat %s >&/dev/null", "ls > y\ncat %s",
                "cat x#y %s", "python - <<-'E'\nx\n\tE\ncat %s", "cat \\\n  %s", 'cat "%s"', "cat '%s'",
                'grep "a\\|b" %s', "grep 'a;b' %s", 'grep "a > b" %s', "grep a\\|b %s",
                'grep "say \\"rm x\\"|b" %s', "awk '$1 > 2' %s",
                "ls # don't\ncat %s", "python - <<'E'\ndon't\nE\ncat %s"):
            for path in (KB + OLD, "C:/kb/" + OLD, "$K/" + OLD, "${K}/" + OLD, OLD):
                with self.subTest(command=command, path=path):
                    self.assertEqual(self.opened(command % path), [OLD])

    def test_a_path_with_the_signs_of_windows(self):
        for command in ("Get-Content C:\\kb\\learnings\\old.md",
                        'cat "C:\\Users\\x\\kb/learnings/old.md"',
                        'cat "$K"/learnings/old.md'):
            with self.subTest(command):
                self.assertEqual(self.opened(command), [OLD])

    def test_written_moved_or_only_named(self):
        for command in (
                "cat x > %s", "cat x >> %s", "cat x | tee %s", "mv %s y; cat y",
                "cp %s y", "rm %s", "sed -i 's/a/b/' %s", "sed -i 1d %s; cat y",
                "ls %s", "echo %s", "wc -c %s", "git add %s && cat y", "cat y # %s",
                "Get-Content x | Set-Content %s", "cat x; Remove-Item %s", "concat %s",
                "cat > %s <<'E'\nhead\nE", "python - <<E\ncat %s\nE",
                "python - <<-'E' | cat\ncat %s\n\tE", 'echo "a cat sat" %s'):
            with self.subTest(command):
                self.assertEqual(self.opened(command % (KB + OLD)), [])
        for tool in ("Write", "Edit", "Grep", "Glob", "mcp__x__run"):
            with self.subTest(tool):
                self.assertEqual(
                    self.opened("cat " + OLD, tool, file_path=OLD, path=OLD), [])

    def test_what_a_grep_looks_for_is_no_file_that_it_opens(self):
        for command in (
                "grep -rn '%s' docs/", "rg -l %s .", "cat plan.md | grep %s", "grep %s",
                "grep -e %s docs/x.md", "grep -A 3 -rn %s docs/", "rg -g '*.md' %s",
                "rg --glob '*.md' -C2 %s docs", "grep --include=*.md -r %s .",
                "/usr/bin/grep -c \"%s\" x", "grep -rne %s .", "grep --regexp %s x",
                "rg -tmd -A 2 -- %s x", "grep -m 1 %s x"):
            with self.subTest(command):
                self.assertEqual(self.opened(command % OLD), [])
        for command in (
                "grep -rn x docs/ %s", "rg -l x %s", "grep -A 3 -n x %s", "grep -e x %s",
                "grep -ex %s", "rg -e x -e y %s", "grep --regexp=x %s", "grep -r x %s",
                "grep -nA3 x %s", "rg --max-count 1 x %s", "grep -f words.txt %s",
                "grep --files-with-matches x %s", "grep 'a b' '%s'", "grep -- -x %s"):
            with self.subTest(command):
                self.assertEqual(self.opened(command % OLD), [OLD])

    def test_what_is_no_text_behind_two_signs(self):
        """A shift, a text on the same line, and a beginning without an end."""
        for command in ("echo $((1 << 2)); cat %s", "cat <<< 'x'\ncat %s", "cat <<< x\ncat %s\nx",
                        "echo 'a << b'\ncat %s"):
            with self.subTest(command):
                self.assertEqual(self.opened(command % OLD), [OLD])

    def test_several_notes_in_one_command(self):
        self.assertEqual(self.opened("cat %s %s; cat %s" % (OLD, NEW, OLD)), [NEW, OLD])

    def test_only_what_stands_in_the_index(self):
        for path in ("learnings/none.md", "xlearnings/old.md", "old.md", "MAIN.md",
                     "learnings/old.md.bak", "learnings/old.mdx", "learnings/*.md"):
            with self.subTest(path):
                self.assertEqual(self.opened("cat " + path), [])
        self.assertEqual(self.opened(None, "Read", file_path=None), [])

    def test_a_memory_below_a_folder_with_the_name_of_a_kind(self):
        for path in (OLD, PAGE):
            with self.subTest(path):
                self.assertEqual(
                    self.opened("cat ~/projects/web/references/kb/" + path), [path])

    def test_the_longest_path_that_fits(self):
        [chat] = self.read(call("a", "10:00:00", command="cat kb/" + PAGE),
                           result("a", "10:00:01"), created={PAGE: DAY, "web/index.md": DAY})
        self.assertEqual(chat.logs[0][0].used.opened, {PAGE})

    def test_a_name_that_holds_the_name_of_a_command(self):
        self.assertEqual(self.opened("cat decisions/rm-on-windows.md"),
                         ["decisions/rm-on-windows.md"])

    def test_a_skill_is_no_note(self):
        for path in ("skills/mine/SKILL.md", "skills-proposed/next/SKILL.md"):
            with self.subTest(path):
                self.assertEqual(self.opened("cat " + KB + path), [])

    def test_a_reading_that_failed_opened_nothing(self):
        self.assertEqual(self.memory(
            call("a", "10:00:00", command="cat " + OLD),
            result("a", "10:00:01", "Exit code 1", failed=True)), {"chats": 1})

    def test_long_commands_take_no_time(self):
        begun = datetime.datetime.now()
        for text in ("a" * 300000, "/" * 300000, "a/" * 150000, "cat << x\n" * 30000,
                     "'\"" * 50000 + "\\", "x.md " * 60000):
            self.opened("cat " + text)
        self.assertLess((datetime.datetime.now() - begun).total_seconds(), 20)


class FoundTest(NotesTestCase):

    def found(self, *later, text=None, first=()):
        """Does the chat count as one in which a found note was opened?"""
        return self.memory(
            *first, search("s", "10:00:00"),
            result("s", "10:00:01", answered(OLD) if text is None else text), *later
        ).get("chatsWithOpenedNote", 0)

    def test_found_and_opened(self):
        later = call("a", "10:00:02", command="cat " + OLD), result("a", "10:00:03")
        for text in (answered(OLD), answered(NEW, OLD), answered(OLD, text=FOUND_JSON),
                     answered(text=FOUND) + "\n    See " + OLD + ".",
                     answered("", text=FOUND_JSON) + json.dumps("C:\\kb\\learnings\\old.md")):
            with self.subTest(text):
                self.assertEqual(self.found(*later, text=text), 1)

    def test_by_the_tool_of_the_memory(self):
        self.assertEqual(self.memory(
            call("s", "10:00:00", "mcp__memory__recall", query="x"),
            result("s", "10:00:01", [{"type": "text", "text": answered(OLD, text=FOUND_JSON)}]),
            call("a", "10:00:02", "Read", file_path=KB + OLD), result("a", "10:00:03")),
            {"chats": 1, "chatsWithOpenedNote": 1, "notesReused": 1})

    def test_only_a_search_itself_is_one(self):
        """The same words in a log, a worklog, a page or the report of a helper."""
        for tool, given, wanted in (
                ("Bash", "scripts/agentware recall x", True),
                ("PowerShell", "python C:\\x\\scripts\\agentware recall x", True),
                ("Bash", 'cd /x && "$ROOT/scripts/agentware" recall "a b" | head -5', True),
                ("Bash", "$AW recall cat photos", True), ("Bash", '"$AW" recall x', True),
                ("Bash", "x=$(agentware.py recall --top-k 10 x)", True),
                ("Bash", "for q in a b; do scripts/agentware recall $q; done", True),
                ("Bash", "cat worklog.md", False), ("Bash", "cat recall.md", False),
                ("Bash", "grep -n recall scripts/agentware", False),
                ("Bash", "cat scripts/agentware recall", False),
                ("Bash", "echo 'scripts/agentware recall x'", False),
                ("Bash", 'echo "scripts/agentware recall x"', False),
                ("Bash", "bash -c 'cd /k && scripts/agentware recall x'", True),
                ("Bash", '/bin/bash -lc "\\"$AW\\" recall x | head -3"', True),
                ("Bash", 'eval "scripts/agentware recall x"', True),
                ("Bash", 'echo "$(scripts/agentware recall x | head -3)"', True),
                ("Bash", 'found="$(cd /k && ./scripts/agentware recall "a b")"', True),
                ("Bash", "echo '$(scripts/agentware recall x)'", False),
                ("Bash", 'git commit -m "scripts/agentware recall x"', False),
                ("Bash", 'bash x.sh "scripts/agentware recall x"', False),
                ("Bash", 'echo "$(cat worklog.md) recall x"', False),
                ("Bash", 'echo "$(grep \'agentware recall x\' worklog.md)"', False),
                ("Bash", "cat <<'E'\nscripts/agentware recall x\nE", False),
                ("Bash", "recall x", False), ("Bash", "scripts/agentware query recall-x", False),
                ("Bash", None, False), ("Bash", ["agentware recall"], False),
                ("Read", "scripts/agentware recall x", False), ("Agent", None, False),
                ("mcp__kb__recall", None, True), ("mcp__kb__query", None, False)):
            with self.subTest(tool=tool, given=given):
                self.assertIs(usagenotes.is_search(tool, {"command": given}), wanted)
        for command, chats in (("scripts/agentware recall x", 1), ("cat worklog.md", 0)):
            self.assertEqual(self.memory(
                call("s", "10:00:00", command=command),
                result("s", "10:00:01", answered(OLD) + "\n" + printed()),
                call("a", "10:00:02", command="cat " + OLD), result("a", "10:00:03")),
                dict({"chats": 1, "notesReused": 1},
                     **({"chatsWithOpenedNote": 1, "emptySearches": 1} if chats else {})))

    def test_found_and_not_opened(self):
        self.assertEqual(self.found(), 0)
        self.assertEqual(self.found(
            call("a", "10:00:02", command="cat " + NEW), result("a", "10:00:03")), 0)

    def test_an_answer_that_is_no_search_in_the_notes(self):
        later = call("a", "10:00:02", command="cat " + OLD), result("a", "10:00:03")
        for text in (answered(OLD, text="We ran recall: query= -> 2 entries"),
                     answered(OLD, text=FOUND_PLANS), KB + OLD, ""):
            with self.subTest(text):
                self.assertEqual(self.found(*later, text=text), 0)

    def test_opened_before_the_search(self):
        self.assertEqual(self.found(first=(
            call("a", "09:00:00", command="cat " + OLD), result("a", "09:00:01"))), 0)

    def test_sent_before_the_answer_was_there(self):
        self.assertEqual(self.memory(
            search("s", "10:00:00"), call("a", "10:00:01", command="cat " + OLD),
            result("s", "10:00:02", answered(OLD)), result("a", "10:00:03")),
            {"chats": 1, "notesReused": 1})

    def test_two_sent_at_once_of_which_the_second_is_a_search(self):
        self.assertEqual(self.memory(
            call("a", "10:00:00", message="m", command="cat " + OLD),
            search("s", "10:00:00", message="m"),
            result("a", "10:00:01"), result("s", "10:00:02", answered(OLD))),
            {"chats": 1, "notesReused": 1})

    def test_a_second_search_of_another_message_counts(self):
        self.assertEqual(self.memory(
            search("s", "10:00:00", message="m"), result("s", "10:00:01", answered(OLD)),
            search("t", "10:00:02", message="n"), result("t", "10:00:03", answered(OLD)),
            call("a", "10:00:04", message="m", command="cat " + OLD),
            result("a", "10:00:05")),
            {"chats": 1, "chatsWithOpenedNote": 1, "notesReused": 1})

    def test_the_same_message_around_the_answer_of_the_search(self):
        self.assertEqual(self.memory(
            search("s", "10:00:00", message="m"), result("s", "10:00:01", answered(OLD)),
            call("a", "10:00:02", message="m", command="cat " + OLD),
            result("a", "10:00:03")), {"chats": 1, "notesReused": 1})

    def test_a_search_of_the_chat_and_an_opening_by_a_helper(self):
        self.log(search("s", "10:00:00"), result("s", "10:00:01", answered(OLD)))
        self.log(call("a", "10:00:02", command="cat " + OLD), result("a", "10:00:03"),
                 file="subagents/agent-1.jsonl")
        self.assertEqual(self.memory(), {"chats": 1, "notesReused": 1})

    def test_the_day_of_the_opening_counts(self):
        self.log(search("s", "23:59:00"), result("s", "23:59:01", answered(OLD)),
                 call("a", "23:59:58", command="cat " + OLD),
                 result("a", NEXT + "T00:00:01"))
        self.assertEqual(self.memory(), {"chats": 1})
        self.assertEqual(self.memory(day=NEXT),
                         {"chats": 1, "chatsWithOpenedNote": 1, "notesReused": 1})
        self.log(search("s", "10:00:00"), result("s", "10:00:01", answered(OLD)),
                 call("a", "10:00:02", command="cat " + OLD), result("a", "10:00:03"),
                 call("b", NEXT + "T10:00:00"), result("b", NEXT + "T10:00:01"))
        self.assertEqual(self.memory(day=NEXT), {"chats": 1})

    def test_a_search_from_before_the_switching_on(self):
        self.assertEqual(self.memory(
            search("s", "10:00:00"), result("s", "10:00:01", answered(OLD)),
            call("a", "10:00:02", command="cat " + OLD), result("a", "10:00:03"),
            since=DAY + "T10:00:02"), {"chats": 1, "notesReused": 1})
        self.assertEqual(self.memory(since=DAY + "T10:00:03"),
                         {"chats": 1, "notesReused": 1})
        self.assertEqual(self.memory(since=DAY + "T10:00:04"), {})


class EmptyTest(NotesTestCase):

    def empty(self, text):
        return self.memory(search("s", "10:00:00"), result("s", "10:00:01", text)).get(
            "emptySearches", 0)

    def test_what_the_search_itself_prints(self):
        for as_json in (False, True):
            with self.subTest(as_json=as_json):
                nothing = printed(as_json=as_json)
                self.assertEqual(self.empty(nothing), 1)
                self.assertEqual(self.empty(nothing.replace("\n", "\r\n")), 1)
                self.assertEqual(self.empty(printed(overflow=2, as_json=as_json)), 0)
                self.assertEqual(self.empty(nothing + nothing), 2)
                self.assertEqual(
                    self.empty(nothing + printed(overflow=1, as_json=as_json)), 1)
                self.assertEqual(
                    self.empty(printed(overflow=1, as_json=as_json) + nothing), 1)

    def test_one_and_several(self):
        end = printed().split("\n", 1)[1]
        for many in ("1 entry", "2 entries", "10 entries"):
            with self.subTest(many):
                self.assertEqual(
                    self.empty(FOUND.replace("2 entries", many) + "\n" + end), 0)
        self.assertEqual(self.empty(printed(results=1, as_json=True)), 0)
        self.assertEqual(self.empty(printed(results=10, as_json=True)), 0)

    def test_a_cut_answer_does_not_say_that_nothing_was_found(self):
        self.assertEqual(self.empty(printed().split("\n")[0]), 0)
        self.assertEqual(self.empty(printed(as_json=True).split('  "overflow"')[0]), 0)
        self.assertEqual(self.empty(printed().split("\n")[0] + "\n" + printed()), 1)

    def test_a_search_in_the_plans(self):
        self.assertEqual(self.empty(printed(as_json=True).replace(
            '  "count"', '  "scope": "work",\n  "count"')), 0)
        self.assertEqual(self.empty("recall (scope=work): query='x'  -> 0 entries\n"), 0)

    def test_a_search_in_the_plans_behind_an_empty_one(self):
        """That it left a plan out says nothing about the notes."""
        plans = printed(overflow=1, as_json=True).replace(
            '  "count"', '  "scope": "work",\n  "count"')
        for as_json in (False, True):
            with self.subTest(as_json=as_json):
                self.assertEqual(self.empty(printed(as_json=as_json) + plans), 1)

    def test_searches_of_a_review_count_and_its_chat_does_not(self):
        self.assertEqual(self.memory(
            user(reviews()[0]), search("s", "10:00:01"), result("s", "10:00:02", printed()),
            search("t", "10:00:03"), result("t", "10:00:04", answered(OLD)),
            call("a", "10:00:05", command="cat %s %s" % (OLD, SKILL)),
            result("a", "10:00:06")), {"emptySearches": 1})
        self.assertEqual(self.skills(), {})

    def test_the_day_and_the_switching_on(self):
        self.log(search("s", "23:59:59"), result("s", NEXT + "T00:00:00", printed()))
        self.assertEqual(self.memory(), {})
        self.assertEqual(self.memory(day=NEXT), {"chats": 1, "emptySearches": 1})
        self.assertEqual(self.memory(day=NEXT, since=NEXT + "T00:00:01"), {})


class ReusedTest(NotesTestCase):

    def reads(self, *paths, at="10:00:00"):
        return [text for number, path in enumerate(paths) for text in (
            call("r%d-%s" % (number, at), at, command="cat " + path),
            result("r%d-%s" % (number, at), at))]

    def test_a_note_of_yesterday_and_one_of_today(self):
        self.assertEqual(self.memory(*self.reads(OLD, NEW)), {"chats": 1, "notesReused": 1})

    def test_different_notes_and_each_once_for_a_chat(self):
        self.assertEqual(self.memory(*self.reads(OLD, PAGE, OLD))["notesReused"], 2)
        self.log(*self.reads(OLD), chat="two")
        self.assertEqual(self.memory(), {"chats": 2, "notesReused": 3})

    def test_the_first_day_on_which_the_chat_opened_it(self):
        self.log(*self.reads(OLD), *self.reads(OLD, PAGE, at=NEXT + "T09:00:00"))
        self.assertEqual(self.memory()["notesReused"], 1)
        self.assertEqual(self.memory(day=NEXT), {"chats": 1, "notesReused": 1})

    def test_the_beginning_of_the_chat_counts_and_not_the_day_of_the_opening(self):
        """The chat can have saved it itself."""
        self.log(user("Hello"), *self.reads(NEW, at=NEXT + "T09:00:00"))
        self.assertEqual(self.memory(day=NEXT), {"chats": 1})

    def test_the_beginning_by_the_clock_of_the_pc(self):
        """Saved at 20:00 of the 28th in New York, by the chat that began at 19:30."""
        self.log(user("Hello", DAY + "T00:30:00"), *self.reads(OLD, at="01:30:00"))
        new_york = datetime.timezone(datetime.timedelta(hours=-5))
        self.assertEqual(self.memory(zone=new_york), {"chats": 1})
        self.assertEqual(self.memory(), {"chats": 1, "notesReused": 1})

    def test_an_entry_without_a_date(self):
        found = usagenotes.memory(
            self.read(*self.reads(OLD)), {OLD: None}, moment("2026-12-01T00:00:00"), DAY)
        self.assertEqual((found["chats"], found["notesReused"]), (1, 0))

    def test_the_steps_of_a_loop_are_chats(self):
        self.assertEqual(self.memory(user(prompts()["MAIN_PROMPT"]), *self.reads(OLD)),
                         {"chats": 1, "notesReused": 1})

    def test_a_chat_without_an_action(self):
        self.assertEqual(self.memory(user("Hello"), stop("10:00:00", "rate_limit")), {})
        self.assertEqual(self.memory(user("Hello"), call("a", "10:00:00")), {})

    def test_a_chat_counts_on_each_day_with_an_action(self):
        self.log(call("a", "10:00:00"), result("a", "10:00:01", "Exit code 1", True),
                 call("b", NEXT + "T10:00:00"), result("b", NEXT + "T10:00:01"))
        self.assertEqual(self.memory(), {"chats": 1})
        self.assertEqual(self.memory(day=NEXT), {"chats": 1})
        self.assertEqual(self.memory(day="2026-12-28"), {})

    def test_the_text_of_the_start_is_no_use(self):
        self.assertEqual(self.memory(
            user("SessionStart: " + answered(OLD) + "\ncat " + OLD),
            call("a", "10:00:02", command="ls"), result("a", "10:00:03", "cat " + OLD)),
            {"chats": 1})

    def test_no_logs_as_with_codex(self):
        self.assertEqual(self.memory(), {})
        self.assertEqual(self.skills(), {})


class SkillsTest(NotesTestCase):

    def by_tool(self, name):
        return self.skills(call("a", "10:00:00", "Skill", skill=name), result("a", "10:00:01"))

    def test_the_tool(self):
        for name, word in (
                ("onboarding", "onboarding"), ("memfor:onboarding", "onboarding"),
                ("frontend-design:frontend-design", "own"), ("secret-skill", "own"),
                ("memfor:secret", "own"), ("x:memfor:onboarding", "own"), (None, "own")):
            with self.subTest(name):
                self.assertEqual(self.by_tool(name), {word: 1})

    def test_the_whole_file_with_a_command(self):
        for command in (
                "cat %s", "cat -n %s 2>/dev/null", "cd x && cat %s", "Get-Content %s",
                "cat %s | head -150", "cat %s | head -n 50", "sed -n 1,400p %s",
                "sed -n '1,60p' %s", "head -80 %s", "head -n 80 %s", 'cat "/x/%s"',
                "cat .claude\\skills\\onboarding\\SKILL.md", "test -f x || cat %s", "cat x | wc; cat %s"):
            with self.subTest(command):
                self.assertEqual(self.used(command.replace("%s", SKILL)), {"onboarding": 1})

    def test_a_part_a_search_or_a_change(self):
        for command in (
                "grep -n x %s", "sed -n 50,84p %s", "sed -n 1,400p %s | head -5",
                "sed -n 1,20p %s", "head %s", "head -20 %s", "tail -90 %s",
                "cat %s | grep x", "cat %s | head -90 | grep x", "cat %s > y", "ls %s",
                "sed -n '/a/,/b/p' %s", "cat x | cat %s", "git add %s", "echo cat %s",
                "python - <<'E'\ncat %s\nE", "Get-Content %s -TotalCount 5",
                "cat %s | wc -l", "cat %s | sed -n 1,60p", "sed -i 1,60p %s", "head -c 90 %s"):
            with self.subTest(command):
                self.assertEqual(self.used(command.replace("%s", SKILL)), {})

    def test_the_read_tool(self):
        for given, expected in (
                ({}, 1), ({"offset": 1}, 1), ({"offset": 0, "limit": 50}, 1),
                ({"limit": 2000}, 1), ({"limit": 49}, 0), ({"offset": 2}, 0),
                ({"offset": "x"}, 0)):
            with self.subTest(given):
                self.assertEqual(self.skills(
                    call("a", "10:00:00", "Read", file_path="C:\\p\\" + SKILL, **given),
                    result("a", "10:00:01")).get("onboarding", 0), expected)

    def test_whose_skill_a_path_is(self):
        for path, word in (
                ("/kb/skills/secret/SKILL.md", "own"),
                ("~/.claude/plugins/cache/x/skills/frontend-design/SKILL.md", "own"),
                ("~/.claude/plugins/memfor/skills/frontend-design/SKILL.md",
                 "frontend-design"),
                ("~/.claude/skills/frontend-design/SKILL.md", "frontend-design")):
            with self.subTest(path):
                self.assertEqual(self.used("cat " + path), {word: 1})
        for path in ("skills/SKILL.md", "SKILL.md", "skills/onboarding/README.md",
                     "skills/*/SKILL.md", "other/onboarding/SKILL.md"):
            with self.subTest(path):
                self.assertEqual(self.used("cat " + path), {})

    def test_once_for_each_chat_on_the_first_day(self):
        twice = [call("a", "10:00:00", "Skill", skill="onboarding"), result("a", "10:00:01"),
                 call("b", "10:00:02", command="cat " + SKILL), result("b", "10:00:03"),
                 call("c", NEXT + "T10:00:00", command="cat " + SKILL),
                 result("c", NEXT + "T10:00:01")]
        self.log(*twice)
        self.assertEqual(self.skills(), {"onboarding": 1})
        self.assertEqual(self.skills(day=NEXT), {})
        self.assertEqual(self.skills(day=NEXT, since=NEXT + "T00:00:00"), {"onboarding": 1})
        self.log(*twice, chat="two")
        self.assertEqual(self.skills(), {"onboarding": 2})

    def test_what_failed_was_not_used(self):
        self.assertEqual(self.skills(
            call("a", "10:00:00", "Skill", skill="onboarding"),
            result("a", "10:00:01", "Unknown skill", failed=True)), {})

    def test_the_skills_that_memfor_ships(self):
        """The list is written down: somebody can put an own skill into the folder of a
        checkout, and its name must not get out. A new one of ours has to be added to it."""
        folder = os.path.join(paths.REPO_ROOT, ".claude", "skills")
        self.assertEqual(sorted(usagenotes.SHIPPED), sorted(
            name for name in os.listdir(folder) if os.path.isdir(os.path.join(folder, name))))
        self.assertNotIn("own", usagenotes.SHIPPED)


class CollectorTest(NotesTestCase):

    def test_nothing_of_a_text_is_kept(self):
        chats = self.read(
            call("a", "10:00:00", command="cat %s secret-word" % OLD),
            result("a", "10:00:01", answered(OLD) + " secret-word"),
            call("b", "10:00:02", "Skill", skill="secret-word"),
            result("b", "10:00:03", "secret-word"))
        self.assertNotIn("secret-word", repr(chats))

    def test_only_what_a_search_showed_is_kept(self):
        [chat] = self.read(call("a", "10:00:00"), result("a", "10:00:01", "cat " + OLD),
                           search("s", "10:00:02"), result("s", "10:00:03", answered(OLD)))
        self.assertEqual([action.used.shown for action in chat.logs[0]], [set(), {OLD}])

    def test_without_the_looker_nothing_is_looked_at(self):
        self.log(call("a", "10:00:00", command="cat " + OLD), result("a", "10:00:01"))
        collector = usagefailures.Collector()
        usagechats.chats(self.kdir, moment("2026-12-01T00:00:00"),
                         moment(NEXT + "T00:00:00"), collector)
        self.assertIsNone(collector.chats[0].logs[0][0].used)


if __name__ == "__main__":
    unittest.main()
