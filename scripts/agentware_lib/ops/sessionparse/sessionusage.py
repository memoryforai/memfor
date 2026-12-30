"""agentware_lib.ops.sessionparse.sessionusage -- ONE-transcript JSONL aggregation + token/tool merges (layer: ops).

Owns: the deterministic aggregation of ONE raw JSONL transcript file into a metric
fold (aggregate_jsonl) and everything that fold is built from -- the token-usage key
tuples (_USAGE_KEYS/_INPUT_SIDE_KEYS), the transcript regexes (_FEATURE_RE/
_PLAN_PATH_RE/_PLAN_DOC_RE/_PROMISE_RE/_STAGE_LOOP_RE) and stage signal tuples
(_STAGE_PLAN_SIGNALS/_STAGE_WORK_SIGNALS), the openings of the loop's own prompts
(_LOOP_OPENINGS) and what they label (_first_message_stage), the zero-usage constructor
(_empty_usage), the once-for-each-message count (_remember_message/
_fold_messages), the part of a model's usage that has another price
(_note_price_split, the `price_split` field), the three fold helpers
(_merge_usage/_merge_tools/_merge_models) and
the input-side cache-hit ratio (_cache_read_ratio).

Does NOT own: the (mtime_ns,size)-keyed LRU read cache, the file-identity keys and
the two time helpers (_parse_iso/_duration_seconds) ->
agentware_lib.ops.sessionparse.sessioncache; the per-SESSION parsers that fold a
main.jsonl plus its subagents into a row, the stage classifier and the sessions-dir
resolver -> agentware_lib.ops.sessionparse.sessionread; cross-session aggregation,
pricing and the derive_* reporting family -> agentware_lib.ops.metrics /
agentware_lib.ops.derive.
Layer deps: ops.sessionparse.sessionusage -> stdlib (json, re) + the SAME-PACKAGE
sink sibling agentware_lib.ops.sessionparse.sessioncache (via the `sessioncache`
module ALIAS, by attribute, so a monkeypatch of the owner propagates and the LRU
stays ONE instance). No core/knowledge/retrieval/features/cli import; sessioncache
does not import this module, so the package graph stays acyclic.
Fan-in: 1 (modules that import this; see catalog/modules.json depended_on_by; regen: python3 tests/_manifest_gen.py --write).

Determinism: read-only (INV-2). aggregate_jsonl is a pure function of the
transcript bytes -- it tolerates a missing file, malformed JSON, non-dict lines and
lines whose `type` is neither assistant nor user, so identical inputs produce
byte-identical outputs.

_EXPORTS is imported BY NAME onto the scripts/agentware facade so resident callers
resolve these as bare names and load_cli tests + the dashboard reach them as
CLI.<name>.
"""
import json
import re

import agentware_lib.ops.sessionparse.sessioncache as sessioncache


_USAGE_KEYS = (
    "input_tokens",
    "output_tokens",
    "cache_creation_input_tokens",
    "cache_read_input_tokens",
)


_INPUT_SIDE_KEYS = (
    "input_tokens",
    "cache_creation_input_tokens",
    "cache_read_input_tokens",
)


# A prompt above this many tokens (input + cache writes + cache reads of ONE
# message) can have a higher price. Exactly this many is still the normal price.
_LONG_PROMPT_TOKENS = 100_000


_FEATURE_RE = re.compile(r"work/(\d{6}-[A-Za-z0-9][A-Za-z0-9_-]*)")


_PLAN_PATH_RE = re.compile(
    r"work/(\d{6}-[A-Za-z0-9][A-Za-z0-9_-]*)/plan\.md")


_PLAN_DOC_RE = re.compile(
    r"work/\d{6}-[A-Za-z0-9][A-Za-z0-9_-]*/(?:plan|design)\.md$")


_PROMISE_RE = re.compile(r"<promise>[^<]+</promise>")


_STAGE_LOOP_RE = re.compile(r"AGENTWARE_STAGE=(loop-(?:pre|main|post))")


# How the loop's own prompts begin (scripts/loop/prompts.sh and prompts-post.sh; a
# test compares them). A little more than the first words, because a person may
# begin with "You are implementing the login page" too; where the first line is one
# short sentence, it has to end there.
_LOOP_OPENINGS = (
    (re.compile(r"You are reviewing the plan for \S+ before implementation\."
                r"[ \t]*(?:[\r\n]|$)"), "loop-pre"),
    (re.compile(r"You are implementing the \S+ feature\. Work through tasks in"),
     "loop-main"),
    (re.compile(r"All implementation tasks for \S+ are complete, but the\s+"
                r"zero-knowledge-loss gate"), "loop-main"),
    (re.compile(r"You are assessing the completed implementation of "
                r"\S+\.[ \t]*(?:[\r\n]|$)"), "loop-post"),
)


_STAGE_PLAN_SIGNALS = ("/agentware-plan", "plan new", "plan add-task")


_STAGE_WORK_SIGNALS = ("plan set-status", "</promise>", "worklog scan",
                       "scripts/agentware learn")


def _cache_read_ratio(usage):
    """cache_read / total INPUT-side tokens (input + cache_creation + cache_read).

    Returns 0.0 when there is no input-side traffic (never divides by zero)."""
    total_in = (usage.get("input_tokens", 0)
                + usage.get("cache_creation_input_tokens", 0)
                + usage.get("cache_read_input_tokens", 0))
    if total_in <= 0:
        return 0.0
    return round(usage.get("cache_read_input_tokens", 0) / total_in, 6)


def _empty_usage():
    return {k: 0 for k in _USAGE_KEYS}


def _new_usage_agg():
    """The zero-valued aggregate ONE transcript folds into.

    A factory rather than a literal inside `aggregate_jsonl`, because the shape IS
    the contract this module publishes: fourteen keys with fourteen different
    meanings, six of which are annotated, and a reader who wants to know what a
    metric row can contain should not have to read a 150-line loop to find out.
    Every call returns a FRESH dict (the nested `usage`/`models`/`features` are
    rebuilt too), so two aggregations can never share a mutable sub-object.
    """
    return {
        "turns": 0,            # assistant MESSAGES, not lines
        "usage": _empty_usage(),
        "peak_input_tokens": 0,  # max single-message input-side total (context fill)
        "models": {},          # model_id -> usage dict (ALL usage attributed)
        "features": {},        # feature name -> MENTION count (work/<feature> anywhere)
        # ACTION attribution: features referenced inside a tool_use INPUT (a file
        # the agent edited, a command it ran). This is what the session actually
        # OPERATED on — immune to injected context (MAIN.md/FEATURES.md/recall
        # listings) that mention features the session never touched. The pillars
        # attribute by this, not by passive mentions.
        "action_features": {}, # feature name -> action count (tool inputs only)
        "plan_authored": {},   # feature -> True if a work/<f>/plan.md was written
        "code_edits": 0,       # Edit/Write to a NON-planning file = execution work
        "planner_spawned": False,  # a Task(subagent_type=agentware-planner) fired
        "executor_spawned": False, # a Task(subagent_type=agentware-execution) fired
        "promise_emitted": False,  # the agent emitted a <promise>…</promise> (done)
        "loop_stage": None,    # loop-{pre,main,post} from the FIRST message
        "stage_plan": 0,       # distinct plan-authoring signal lines
        "stage_work": 0,       # distinct execution signal lines
        "tools": {},
        "tool_calls": 0,
        "ts_first": None,
        "ts_last": None,
        "_first_dt": None,
        "_last_dt": None,
        "lines": 0,
        "malformed": 0,
    }


def _first_message_stage(obj):
    """The step of the loop that the FIRST message of a chat names, or None.

    Only the BEGINNING of the text is read: one of the loop's own prompts, or the
    marker. A marker further down is a quote, for example in the diff that the
    review step sends as its first message.
    """
    message = obj.get("message")
    content = message.get("content") if isinstance(message, dict) else None
    if isinstance(content, list):
        content = "\n".join(
            b["text"] for b in content
            if isinstance(b, dict) and isinstance(b.get("text"), str))
    if not isinstance(content, str):
        return None
    for opening, stage in _LOOP_OPENINGS:
        if opening.match(content):
            return stage
    marker = _STAGE_LOOP_RE.match(content)
    return marker.group(1) if marker else None


def _scan_line_markers(agg, raw, read_stage=True):
    """Fold the markers read off the RAW line, whether or not it is JSON.

    A feature path or a stage signal is counted wherever it appears in the
    transcript (inside a nested string, a tool result, an injected reminder), and
    a line that fails to parse still carries them. The loop_stage is FIRST-WINS,
    and `aggregate_jsonl` lets it be read here (`read_stage`) only from a line that
    is not JSON and stands before the first message: anywhere else the marker is a
    quote, and the label comes from `_first_message_stage`.
    """
    for feat in _FEATURE_RE.findall(raw):
        agg["features"][feat] = agg["features"].get(feat, 0) + 1
    if read_stage and agg["loop_stage"] is None:
        sm = _STAGE_LOOP_RE.search(raw)
        if sm:
            agg["loop_stage"] = sm.group(1)
    if any(sig in raw for sig in _STAGE_PLAN_SIGNALS):
        agg["stage_plan"] += 1
    if any(sig in raw for sig in _STAGE_WORK_SIGNALS):
        agg["stage_work"] += 1


def _track_timestamps(agg, obj):
    """Widen the [ts_first, ts_last] window with this record's timestamp.

    Keeps the RAW ISO string beside the parsed datetime: the datetime is what
    orders the window (string compare is wrong across offsets), the raw string is
    what every consumer displays. A record with no timestamp, or one that does not
    parse, widens nothing — the window covers the lines that HAVE a timestamp,
    which is why an unparseable line is not a gap in it.
    """
    dt = sessioncache._parse_iso(obj.get("timestamp"))
    if dt is None:
        return
    if agg["_first_dt"] is None or dt < agg["_first_dt"]:
        agg["_first_dt"] = dt
        agg["ts_first"] = obj.get("timestamp")
    if agg["_last_dt"] is None or dt > agg["_last_dt"]:
        agg["_last_dt"] = dt
        agg["ts_last"] = obj.get("timestamp")


def _usage_int(usage, key):
    """One token count, or None when the field is absent or not a real number.

    `bool` is excluded explicitly because it is an `int` in Python: a
    `"input_tokens": true` would otherwise silently add 1 to the operator's bill.
    A float is accepted and truncated, which is what the transcript occasionally
    carries; a numeric STRING is not, because coercing it would make a malformed
    transcript indistinguishable from a well-formed one. Infinity and NaN, which
    `json` reads too, are no counts.
    """
    v = usage.get(key)
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        try:
            return int(v)
        except (OverflowError, ValueError):
            return None
    return None


def _turn_input_total(usage):
    """This turn's INPUT-side token total = what was loaded into the context
    window on this turn. The MAX across turns is the peak fill, the signal behind
    context-window-overflow / silent truncation."""
    total = 0
    for k in _INPUT_SIDE_KEYS:
        v = _usage_int(usage, k)
        if v is not None:
            total += v
    return total


def _remember_message(messages, message):
    """Keep the LAST usage and model of ONE message, under its id.

    The transcript writes one line for each content block of a message, and every
    one of those lines repeats the usage of the WHOLE message. Adding each line
    counted a message about three times. If a later line of the same id has other
    numbers, the later one counts, for the model too; what a later line leaves out
    is not erased. A line without a usable id is a message of its own: its key is
    the number of messages so far, an int that no id (a string) can collide with.
    """
    mid = message.get("id")
    key = mid if isinstance(mid, str) and mid else len(messages)
    kept = messages.setdefault(key, {})
    if isinstance(message.get("usage"), dict):
        kept["usage"] = dict(kept.get("usage") or {}, **{
            k: v for k, v in message["usage"].items() if v is not None})
        kept["model"] = message.get("model") or kept.get("model")


def _fold_messages(agg, messages):
    """Count each remembered message once: one turn, one usage.

    Runs after the last line and not line by line: taking a replaced usage back
    out of the sums would be possible, out of the peak (a max) it is not.
    """
    agg["turns"] = len(messages)
    for message in messages.values():
        _accumulate_turn_usage(agg, message)


def _add_counts(into, other):
    """Add each count of `other` onto `into`, creating the keys it lacks."""
    for k, v in other.items():
        into[k] = into.get(k, 0) + v


def _note_price_split(per_model, usage):
    """Sort out what part of ONE message's usage has another price.

    Only a single message can tell whether its prompt was long, so this is decided
    here and not where the prices are. The field `price_split` holds counts:
    `cache_1h` (cache writes kept for one hour) and, for a long prompt, the same
    tokens again as `long_<usage key>` and `long_cache_1h`. All of them are PART of
    the four usage keys and never extra tokens, which is why a log that names more
    one-hour tokens than cache writes is cut to the writes. The field exists only
    if there is something in it; the consumer is ops.metrics.metricspricing.
    """
    counts = {k: _usage_int(usage, k) or 0 for k in _USAGE_KEYS}
    detail = usage.get("cache_creation")
    if isinstance(detail, dict):
        one_hour = _usage_int(detail, "ephemeral_1h_input_tokens") or 0
        counts["cache_1h"] = min(one_hour,
                                 counts["cache_creation_input_tokens"])
    split = {"cache_1h": counts.get("cache_1h", 0)}
    if _turn_input_total(usage) > _LONG_PROMPT_TOKENS:
        split.update(("long_" + k, v) for k, v in counts.items())
    split = {k: v for k, v in split.items() if v > 0}
    if split:
        _add_counts(per_model.setdefault("price_split", {}), split)


def _accumulate_turn_usage(agg, message):
    """Fold ONE assistant turn's `usage` block into the totals and the per-model
    split, and re-measure the peak context fill.

    ALL usage is attributed to a model, so a turn whose `model` is absent, empty
    or not a string is booked to the literal "unknown" rather than dropped — the
    per-model split must sum to the total, or a cost report silently under-counts.
    A message with no usage dict contributes nothing (it is still a turn).
    """
    usage = message.get("usage")
    if not isinstance(usage, dict):
        return
    model = message.get("model")
    if not isinstance(model, str) or not model:
        model = "unknown"
    per_model = agg["models"].get(model)
    if per_model is None:
        per_model = _empty_usage()
        agg["models"][model] = per_model
    for k in _USAGE_KEYS:
        v = _usage_int(usage, k)
        if v is None:
            continue
        agg["usage"][k] += v
        per_model[k] += v
    _note_price_split(per_model, usage)
    turn_in = _turn_input_total(usage)
    if turn_in > agg["peak_input_tokens"]:
        agg["peak_input_tokens"] = turn_in


def _scan_edit_target(agg, name, inp):
    """Classify ONE write-family tool call by the file it targeted.

    A FULL Write of `work/<f>/plan.md` is plan AUTHORSHIP; an Edit of it is
    status/marker maintenance and counts as NEITHER authoring nor execution;
    writing or editing any NON-planning file is EXECUTION. That last line is what
    separates a planner (writes a plan and hands off) from a worker (edits code)
    — even when the same session did both, heavy code editing makes it a worker.
    A non-write tool that merely names a file (a Read) classifies as nothing.
    """
    fp = inp.get("file_path") if isinstance(inp, dict) else None
    if not isinstance(fp, str) or name not in (
            "Write", "Edit", "MultiEdit", "NotebookEdit"):
        return
    if not _PLAN_DOC_RE.search(fp):
        agg["code_edits"] += 1
        return
    if name != "Write":
        return
    pm = _PLAN_PATH_RE.search(fp)
    if pm:
        agg["plan_authored"][pm.group(1)] = True


def _scan_tool_use(agg, item):
    """Fold ONE tool_use block: the per-tool tally, the ACTION feature
    attribution, the edit classification and the subagent-spawn flags.

    ACTION attribution reads the tool INPUT only (an edited file path, a command
    operating on `work/<f>`), which is what makes it immune to the injected
    context that `_scan_line_markers`' passive MENTION count deliberately picks
    up. A tool with no name is tallied under "<unknown>" rather than dropped, so
    `tool_calls` and the tally can never disagree.
    """
    name = item.get("name") or "<unknown>"
    agg["tools"][name] = agg["tools"].get(name, 0) + 1
    agg["tool_calls"] += 1
    inp = item.get("input")
    inp_text = inp if isinstance(inp, str) else json.dumps(inp)
    for feat in _FEATURE_RE.findall(inp_text or ""):
        agg["action_features"][feat] = agg["action_features"].get(feat, 0) + 1
    _scan_edit_target(agg, name, inp)
    sub = inp.get("subagent_type") if isinstance(inp, dict) else None
    if sub == "agentware-planner":
        agg["planner_spawned"] = True
    elif sub == "agentware-execution":
        agg["executor_spawned"] = True


def _scan_message_content(agg, content):
    """Walk an assistant message's content blocks.

    Only two block types carry signal. A `text` block can carry the agent's OWN
    completion promise, which is the authoritative "this run finished" marker —
    and it is read ONLY here, from the agent's own output, never from a `thinking`
    block or a quoted user line. A `tool_use` block is the unit of action. Any
    other block type, and any non-dict item, is skipped.
    """
    if not isinstance(content, list):
        return
    for item in content:
        if not isinstance(item, dict):
            continue
        itype = item.get("type")
        if itype == "text":
            txt = item.get("text")
            if isinstance(txt, str) and _PROMISE_RE.search(txt):
                agg["promise_emitted"] = True
            continue
        if itype != "tool_use":
            continue
        _scan_tool_use(agg, item)


def aggregate_jsonl(path):
    """Aggregate ONE JSONL transcript file (read-only).

    Returns a dict with: turns (count of assistant MESSAGES, however many lines
    each stands in), usage (summed token keys, once for each message), tools
    (tool_use name -> count), tool_calls (total), ts_first/ts_last (raw ISO
    strings among lines that HAVE a timestamp), lines (parsed), malformed (count
    of unparseable lines). Tolerates missing files, malformed JSON, and lines
    whose `type` is not assistant/user.

    The body is the READ and the four folds it dispatches, in the order the
    transcript licenses them: the raw-line markers survive a parse failure, the
    loop label comes from the first line of type `user` alone (before it stand the
    outputs of the start hook, after it anything may be quoted), the timestamp
    window covers every well-formed record, and the usage + content folds are
    assistant-only. The content is read from EVERY line, because each line holds
    another part of the message; the usage is only remembered there and folded once
    for each message after the last line. Each fold is its own function because each
    answers a different question about the same line, and a fifty-branch loop cannot
    say which of its branches belongs to which question.
    """
    agg = _new_usage_agg()
    messages = {}  # message id (or a running number) -> its last usage + model
    label_open = True  # until the first message of the chat has been read
    try:
        f = open(path, "r", encoding="utf-8")
    except (FileNotFoundError, IsADirectoryError, OSError):
        return agg
    with f:
        for raw in f:
            raw = raw.strip()
            if not raw:
                continue
            agg["lines"] += 1
            try:
                obj = json.loads(raw)
            except (ValueError, TypeError):
                _scan_line_markers(agg, raw, read_stage=label_open)
                agg["malformed"] += 1
                continue
            _scan_line_markers(agg, raw, read_stage=False)
            if not isinstance(obj, dict):
                agg["malformed"] += 1
                continue
            _track_timestamps(agg, obj)
            if label_open and obj.get("type") == "user":
                label_open = False
                agg["loop_stage"] = (_first_message_stage(obj)
                                     or agg["loop_stage"])
            if obj.get("type") != "assistant":
                continue
            message = obj.get("message")
            if not isinstance(message, dict):
                message = {}  # still a turn, with nothing to count or read
            _remember_message(messages, message)
            _scan_message_content(agg, message.get("content"))
    _fold_messages(agg, messages)
    return agg


def _merge_usage(into, other):
    for k in _USAGE_KEYS:
        into[k] += other.get(k, 0)


def _merge_tools(into, other):
    for name, count in other.items():
        into[name] = into.get(name, 0) + count


def _merge_models(into, other):
    """Fold a per-model usage dict (model_id -> usage) into another.

    `price_split` is carried too: dropping it would price the one-hour writes and
    the long prompts of a chat like normal ones without a word.
    """
    for model, usage in other.items():
        dest = into.get(model)
        if dest is None:
            dest = _empty_usage()
            into[model] = dest
        _merge_usage(dest, usage)
        if usage.get("price_split"):
            _add_counts(dest.setdefault("price_split", {}),
                        usage["price_split"])


# Explicit facade export list (public AND underscore-private) — the entrypoint
# binds these onto its own namespace via the re-export loop so external consumers
# (tests/_fixtures.load_cli, the dashboard sidecar) keep reaching them as CLI.<name>.
_EXPORTS = [
    '_USAGE_KEYS',
    '_INPUT_SIDE_KEYS',
    '_LONG_PROMPT_TOKENS',
    '_FEATURE_RE',
    '_PLAN_PATH_RE',
    '_PLAN_DOC_RE',
    '_PROMISE_RE',
    '_STAGE_LOOP_RE',
    '_LOOP_OPENINGS',
    '_STAGE_PLAN_SIGNALS',
    '_STAGE_WORK_SIGNALS',
    '_cache_read_ratio',
    '_empty_usage',
    '_new_usage_agg',
    '_first_message_stage',
    '_scan_line_markers',
    '_track_timestamps',
    '_usage_int',
    '_turn_input_total',
    '_remember_message',
    '_fold_messages',
    '_add_counts',
    '_note_price_split',
    '_accumulate_turn_usage',
    '_scan_edit_target',
    '_scan_tool_use',
    '_scan_message_content',
    'aggregate_jsonl',
    '_merge_usage',
    '_merge_tools',
    '_merge_models',
]
