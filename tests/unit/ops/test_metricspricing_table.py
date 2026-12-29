"""PricingPublishedPricesTest, PricingUnpricedTest, PricingLoadPriceTableTest,
PricingContextWindowTest, PricingExportsTest — the TABLE-AND-SIZING half of the `agentware_lib.ops.metrics.metricspricing` owning
suite (task 99 wave 18).

Split by ADDITION from `test_metricspricing.py` when the owning file crossed the
600-line `tests/**` cap. The seam is the module's own two obligations: the file
it left behind asserts what a token COSTS, and this one asserts where the price
table and the context window it is measured against COME FROM. Ownership is
unaffected: a module is owned by exactly one file, and that file is still
`test_metricspricing.py`.

See `tests.unit.ops._metricspricing_support` for the shared header.
"""

from tests.unit.ops._metricspricing_support import (  # noqa: F401
    _row, _usage, json, os, pricing, shutil, sys, tempfile, unittest)


# USD per 1M tokens, as published: input, cache write 5 min, cache write 1 h,
# cache read, output. Written out a second time on purpose: a slip in the built-in
# table cannot repeat itself here.
PUBLISHED = {
    "claude-fable-5-2": (8, 10, 16, 0.20, 40),
    "claude-fable-5-1": (10, 12.50, 20, 0.25, 50),
    "claude-fable-5": (10, 12.50, 20, 1, 50),
    "claude-opus-5-6": (4, 5, 8, 0.20, 20),
    "claude-opus-5-5": (4, 5, 8, 0.20, 20),
    "claude-opus-5": (5, 6.25, 10, 0.50, 25),
    "claude-opus-4-8": (5, 6.25, 10, 0.50, 25),
    "claude-opus-4-7": (5, 6.25, 10, 0.50, 25),
    "claude-opus-4-6": (5, 6.25, 10, 0.50, 25),
    "claude-opus-4-5": (5, 6.25, 10, 0.50, 25),
    "claude-opus-4-1": (15, 18.75, 30, 1.50, 75),
    "claude-opus-4": (15, 18.75, 30, 1.50, 75),
    "claude-sonnet-5-6": (2, 2.50, 4, 0.10, 10),
    "claude-sonnet-5-5": (2, 2.50, 4, 0.10, 10),
    "claude-sonnet-5": (2, 2.50, 4, 0.20, 10),
    "claude-sonnet-4-6": (3, 3.75, 6, 0.30, 15),
    "claude-sonnet-4-5": (3, 3.75, 6, 0.30, 15),
    "claude-sonnet-4": (3, 3.75, 6, 0.30, 15),
    "claude-haiku-5-5": (0.10, 0.125, 0.20, 0.01, 0.50),
    "claude-haiku-4-5": (1, 1.25, 2, 0.10, 5),
}

HAIKU_5_5_LONG = (0.50, 0.625, 1, 0.05, 2.50)


def _columns(price):
    return tuple(price[k] for k in (
        "input", "cache_creation_input_tokens", "cache_creation_1h",
        "cache_read_input_tokens", "output"))


class PricingPublishedPricesTest(unittest.TestCase):
    """Every published model finds its OWN row, not the one of a relative."""

    def test_mpricing_each_model_has_its_published_price(self):
        for model, want in PUBLISHED.items():
            for mid in (model, model + "-20261201", model + "[1m]",
                        "us.anthropic." + model + "-v1:0"):
                with self.subTest(model=mid):
                    price = pricing._price_for(mid, pricing._DEFAULT_PRICES)
                    self.assertEqual(_columns(price), want)
                    self.assertFalse(
                        pricing._is_unpriced(mid, pricing._DEFAULT_PRICES))

    def test_mpricing_only_haiku_5_5_has_a_long_prompt_price(self):
        long_rows = {k: v["long_prompt"]
                     for k, v in pricing._DEFAULT_PRICES.items()
                     if "long_prompt" in v}
        self.assertEqual(list(long_rows), ["claude-haiku-5-5"])
        self.assertEqual(_columns(long_rows["claude-haiku-5-5"]),
                         HAIKU_5_5_LONG)

    def test_mpricing_the_older_rows_are_unchanged(self):
        want = {"claude-3-5-haiku": (0.8, 1.0, 0.08, 4.0),
                "claude-3-5-sonnet": (3.0, 3.75, 0.3, 15.0),
                "claude-haiku-4": (1.0, 1.25, 0.1, 5.0),
                "gpt-5-codex": (1.25, 1.25, 0.125, 10.0),
                "gpt-5-mini": (0.25, 0.25, 0.025, 2.0),
                "gpt-5": (1.25, 1.25, 0.125, 10.0),
                "default": (3.0, 3.75, 0.3, 15.0)}
        for key, row in want.items():
            entry = pricing._DEFAULT_PRICES[key]
            self.assertEqual(
                (entry["input"], entry["cache_creation_input_tokens"],
                 entry["cache_read_input_tokens"], entry["output"]), row, key)


class PricingUnpricedTest(unittest.TestCase):
    """`_is_unpriced`: which model ids have no row of their own."""

    def _unpriced(self, model, prices=None):
        return pricing._is_unpriced(model, prices or pricing._DEFAULT_PRICES)

    def test_mpricing_a_model_without_any_row_is_unpriced(self):
        for model in ("some-other-vendor", "claude-mythos-5", "unknown", "",
                      None):
            self.assertTrue(self._unpriced(model), model)

    def test_mpricing_a_newer_version_is_named_and_keeps_the_nearest_price(self):
        # How the fault came about: a new version holds the text of an older one
        # and took its price without a word.
        for model, near in (("claude-opus-5-7", "claude-opus-5"),
                            ("claude-opus-5-7-20270101", "claude-opus-5"),
                            ("claude-opus-5.7", "claude-opus-5"),
                            ("claude-opus-4-9", "claude-opus-4"),
                            ("claude-opus-4-10", "claude-opus-4"),
                            ("claude-opus-5-6-1", "claude-opus-5-6"),
                            ("gpt-5.1-codex", "gpt-5")):
            with self.subTest(model=model):
                self.assertTrue(self._unpriced(model))
                self.assertIs(
                    pricing._price_for(model, pricing._DEFAULT_PRICES),
                    pricing._DEFAULT_PRICES[near])

    def test_mpricing_a_date_or_a_zero_is_not_a_newer_version(self):
        for model in ("claude-opus-4-20250514", "claude-opus-4-0",
                      "claude-sonnet-4-0", "claude-opus-4@20250514",
                      "claude-opus-5-6-fast", "gpt-5-mini", "gpt-5-codex",
                      "claude-opus-5-6-1m", "claude-sonnet-4-5-1m"):
            self.assertFalse(self._unpriced(model), model)
        self.assertTrue(self._unpriced("claude-opus-5-7-1m"))

    def test_mpricing_a_key_never_ends_in_the_middle_of_a_number(self):
        # "claude-fable-5-2" stands in this id, but the 2 begins a date.
        prices = pricing._DEFAULT_PRICES
        self.assertIs(pricing._price_for("claude-fable-5-20261201", prices),
                      prices["claude-fable-5"])
        # A price file may cut a date anywhere, that still matches as before.
        cut = {"claude-opus-4-2025": {"input": 7.0}}
        self.assertEqual(
            pricing._price_for("claude-opus-4-20250514", cut)["input"], 7.0)
        self.assertFalse(self._unpriced("claude-opus-4-20250514", cut))

    def test_mpricing_a_key_that_ends_in_a_word_covers_its_versions(self):
        table = {"claude-opus": {"input": 1.0}, "default": {"input": 9.0}}
        self.assertFalse(self._unpriced("claude-opus-5-7", table))


class PricingLoadPriceTableTest(unittest.TestCase):
    """`load_price_table`: the operator-supplied table, validated."""

    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="aw-mprice-")
        self.addCleanup(shutil.rmtree, self.root, True)
        # `_DEFAULT_PRICES` is MODULE state, and a test that mutates it silently
        # rewrites the fixture of every test that runs after it — which is
        # exactly how the no-mutation assertion below went vacuous: an earlier
        # case in this class had already written the same value, so a body that
        # mutated the builtin produced no visible change. Snapshot and restore.
        self._pristine = {k: dict(v)
                          for k, v in pricing._DEFAULT_PRICES.items()}
        self.addCleanup(self._restore_price_table)

    def _restore_price_table(self):
        pricing._DEFAULT_PRICES.clear()
        pricing._DEFAULT_PRICES.update(self._pristine)

    def _table(self, payload, name="prices.json"):
        path = os.path.join(self.root, name)
        with open(path, "w", encoding="utf-8") as f:
            f.write(payload if isinstance(payload, str) else json.dumps(payload))
        return path

    def test_mpricing_an_absent_file_is_an_error_not_a_crash(self):
        table, err = pricing.load_price_table(
            os.path.join(self.root, "nope.json"))
        self.assertIsNone(table)
        self.assertIn("could not read price table", err)

    def test_mpricing_malformed_json_is_an_error(self):
        table, err = pricing.load_price_table(self._table("{ not json"))
        self.assertIsNone(table)
        self.assertIn("could not read price table", err)

    def test_mpricing_a_non_object_table_is_refused(self):
        table, err = pricing.load_price_table(self._table([1, 2, 3]))
        self.assertIsNone(table)
        self.assertIn("non-empty JSON object", err)

    def test_mpricing_an_empty_table_is_refused(self):
        table, err = pricing.load_price_table(self._table({}))
        self.assertIsNone(table)
        self.assertIn("non-empty JSON object", err)

    def test_mpricing_a_non_object_entry_is_refused(self):
        table, err = pricing.load_price_table(self._table({"m": 3.0}))
        self.assertIsNone(table)
        self.assertIn("price entry for", err)

    def test_mpricing_a_partial_table_merges_over_the_defaults(self):
        table, err = pricing.load_price_table(
            self._table({"claude-opus-4": {"input": 1.0}}))
        self.assertIsNone(err)
        self.assertEqual(table["claude-opus-4"], {"input": 1.0})
        self.assertIn("default", table)
        self.assertEqual(table["default"], pricing._DEFAULT_PRICES["default"])

    def test_mpricing_a_table_naming_default_replaces_the_builtin_set(self):
        payload = {"default": {"input": 1.0, "output": 2.0}}
        table, err = pricing.load_price_table(self._table(payload))
        self.assertIsNone(err)
        self.assertEqual(table, payload)
        self.assertNotIn("claude-opus-4", table)

    def test_mpricing_loading_never_mutates_the_builtin_table(self):
        # The overriding VALUE is one nothing else in this suite writes, so the
        # assertion cannot be satisfied by a mutation an earlier test already
        # made, and the entry is compared against the SNAPSHOT rather than
        # against live module state.
        before = json.dumps(self._pristine, sort_keys=True)
        pricing.load_price_table(
            self._table({"claude-opus-4": {"input": 424242.0}}))
        self.assertEqual(json.dumps(pricing._DEFAULT_PRICES, sort_keys=True),
                         before)
        self.assertNotEqual(
            pricing._DEFAULT_PRICES["claude-opus-4"]["input"], 424242.0)

    def _load(self, payload):
        table, err = pricing.load_price_table(self._table(payload))
        self.assertIsNone(err)
        return table

    def test_mpricing_a_file_row_still_prices_the_newer_versions(self):
        # A file with only `claude-opus-4` priced Opus 4.8 before Opus 4.8 had a
        # built-in row. The longer built-in key must not take that away.
        mine = {"input": 7.0}
        table = self._load({"claude-opus-4": mine})
        for model in ("claude-opus-4", "claude-opus-4-1", "claude-opus-4-8"):
            self.assertEqual(pricing._price_for(model, table), mine, model)
        self.assertEqual(
            pricing._price_for("claude-opus-5-6", table)["input"], 4.0)

    def test_mpricing_a_family_row_in_a_file_beats_the_newer_rows(self):
        for key in ("claude", "claude-opus"):
            table = self._load({key: {"input": 7.0}})
            self.assertEqual(
                pricing._price_for("claude-opus-5-6", table)["input"], 7.0, key)

    def test_mpricing_no_model_falls_back_to_an_older_builtin_row(self):
        # The row of Opus 4.8 gives way to the file. What prices Opus 4.8 then has
        # to be the file, not the built-in row of Opus 4, three times as dear.
        for key in ("claude", "claude-opus", "opus", "opus-4-8"):
            table = self._load({key: {"input": 7.0}})
            for model in ("claude-opus-4-8", "claude-opus-4-8-20261201"):
                self.assertEqual(
                    pricing._price_for(model, table)["input"], 7.0, (key, model))
            self.assertFalse(pricing._is_unpriced("claude-opus-4-8", table), key)

    def test_mpricing_a_file_key_without_claude_prices_its_model(self):
        # 5.7 has no built-in row: the shorter-looking key says more about it than
        # "claude-opus-5" does.
        for key in ("opus-5-6", "sonnet-5-5", "fable-5-2", "opus-5-7"):
            table = self._load({key: {"input": 7.0}})
            self.assertEqual(pricing._price_for(
                "claude-" + key, table)["input"], 7.0, key)

    def test_mpricing_a_file_may_use_the_two_optional_prices(self):
        table = self._load({"claude-x": {
            "input": 1.0, "cache_creation_input_tokens": 2.0,
            "cache_creation_1h": 3.0, "long_prompt": {"input": 10.0}}})
        price = pricing._price_for("claude-x", table)
        usage = dict(_usage(i=2_000_000, cc=2_000_000), price_split={
            "cache_1h": 1_000_000, "long_input_tokens": 1_000_000})
        self.assertAlmostEqual(pricing._usage_cost(usage, price),
                               1.0 + 10.0 + 2.0 + 3.0)

    def test_mpricing_a_wrong_optional_price_is_refused(self):
        for entry, word in (({"long_prompt": 5}, "long_prompt"),
                            ({"long_prompt": {"cache_creation_1h": "2"}},
                             "cache_creation_1h"),
                            ({"cache_creation_1h": None}, "cache_creation_1h"),
                            ({"cache_creation_1h": True}, "cache_creation_1h")):
            with self.subTest(entry=entry):
                table, err = pricing.load_price_table(self._table({"m": entry}))
                self.assertIsNone(table)
                self.assertIn(word, err)

    def test_mpricing_each_kept_row_beats_a_shorter_key(self):
        kept = pricing._ROWS_KEPT_BESIDE_A_FILE - {"default"}
        self.assertEqual(kept, {
            "claude-opus-4", "claude-sonnet-4", "claude-haiku-4",
            "claude-3-5-haiku", "claude-3-5-sonnet",
            "gpt-5-codex", "gpt-5-mini", "gpt-5"})
        table = self._load({"claude": {"input": 7.0}, "gpt": {"input": 7.0}})
        for key in kept:
            self.assertEqual(table[key], self._pristine[key], key)

    def test_mpricing_a_file_row_leaves_the_first_builtin_rows_alone(self):
        # These rows beat a shorter key of a file before, and still do: a file
        # that names `gpt-5` never meant the price of `gpt-5-mini`.
        table = self._load({"gpt-5": {"input": 7.0}, "claude": {"input": 7.0}})
        for key in ("gpt-5-mini", "gpt-5-codex", "claude-3-5-haiku"):
            self.assertEqual(table[key], self._pristine[key], key)

    def test_mpricing_a_file_may_name_the_short_and_the_long_version(self):
        table = self._load({"claude-opus-4": {"input": 7.0},
                            "claude-opus-4-8": {"input": 8.0}})
        self.assertEqual(
            pricing._price_for("claude-opus-4-8", table)["input"], 8.0)


class PricingContextWindowTest(unittest.TestCase):
    """`_model_context_window` / `_context_window_for_rows`: the sizing half."""

    def test_mpricing_an_unknown_model_gets_the_default_window(self):
        self.assertEqual(pricing._model_context_window("some-vendor-model"),
                         pricing._DEFAULT_CONTEXT_WINDOW)

    def test_mpricing_a_claude_4_family_model_gets_the_1m_window(self):
        for model in ("claude-opus-4", "claude-sonnet-4-20250514",
                      "claude-haiku-9"):
            self.assertEqual(pricing._model_context_window(model),
                             pricing._CONTEXT_WINDOW_1M, model)

    def test_mpricing_an_explicit_1m_marker_gets_the_1m_window(self):
        for model in ("some-model[1m]", "vendor-x-1m"):
            self.assertEqual(pricing._model_context_window(model),
                             pricing._CONTEXT_WINDOW_1M, model)

    def test_mpricing_the_lookup_is_case_insensitive(self):
        self.assertEqual(pricing._model_context_window("CLAUDE-OPUS-4"),
                         pricing._CONTEXT_WINDOW_1M)

    def test_mpricing_none_gets_the_default_window(self):
        self.assertEqual(pricing._model_context_window(None),
                         pricing._DEFAULT_CONTEXT_WINDOW)

    def test_mpricing_rows_are_measured_against_the_largest_window_present(self):
        rows = [_row(models={"some-vendor-model": _usage()}),
                _row(models={"claude-opus-4": _usage()})]
        self.assertEqual(pricing._context_window_for_rows(rows),
                         pricing._CONTEXT_WINDOW_1M)

    def test_mpricing_no_rows_means_the_default_window(self):
        self.assertEqual(pricing._context_window_for_rows([]),
                         pricing._DEFAULT_CONTEXT_WINDOW)

    def test_mpricing_a_row_with_no_models_key_does_not_raise(self):
        self.assertEqual(pricing._context_window_for_rows([{}, {"models": None}]),
                         pricing._DEFAULT_CONTEXT_WINDOW)


class PricingExportsTest(unittest.TestCase):
    """The module's published surface."""

    def test_mpricing_every_exported_name_exists(self):
        for name in pricing._EXPORTS:
            self.assertTrue(hasattr(pricing, name),
                            "_EXPORTS names %r, which the module does not define"
                            % name)

    def test_mpricing_every_usage_key_maps_to_a_price_component(self):
        from agentware_lib.ops.sessionparse import _USAGE_KEYS
        self.assertEqual(sorted(pricing._PRICE_COMPONENT), sorted(_USAGE_KEYS))

    def test_mpricing_every_default_entry_prices_every_component(self):
        for model, entry in pricing._DEFAULT_PRICES.items():
            for comp in pricing._PRICE_COMPONENT.values():
                self.assertIn(comp, entry, "%s has no %s price" % (model, comp))


if __name__ == "__main__":
    unittest.main()
