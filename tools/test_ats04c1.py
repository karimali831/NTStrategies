"""Run python tools/test_ats04c1.py ats01 ats04b ats04c1."""
from pathlib import Path
import json
import sys
import unittest

import numpy as np
import pandas as pd

from ats02 import load
from ats04c1 import (MODEL_FEATURES, QUALITY_FEATURES, apply_models, enrich,
                     quality)


ROOTS = list(map(Path, sys.argv[1:]))


class Selectors(unittest.TestCase):
    def test_quality_direction(self):
        columns = sorted(set(QUALITY_FEATURES + ["P60", "ID"]))
        train = pd.DataFrame(0.0, index=range(10), columns=columns)
        for field in QUALITY_FEATURES:
            train[field] = np.linspace(-1, 1, len(train))
        train["ID"] = [str(i) for i in range(10)]
        test = train.iloc[:2].copy()
        test.loc[0, QUALITY_FEATURES] = -.5
        test.loc[1, QUALITY_FEATURES] = .5
        _, scores = quality(train, test)
        self.assertLess(scores[0], scores[1])

    def test_threshold_ignores_test_outcome(self):
        rng = np.random.default_rng(1)
        fields = sorted(set(MODEL_FEATURES + QUALITY_FEATURES))
        train = pd.DataFrame(rng.normal(size=(80, len(fields))), columns=fields)
        train["ID"] = [f"a{i}" for i in range(len(train))]
        train["P60"] = np.where(np.arange(len(train)) % 2, 1, -1)
        test = pd.DataFrame(rng.normal(size=(5, len(fields))), columns=fields)
        test["ID"] = [f"b{i}" for i in range(len(test))]
        test["P60"] = -100
        a, _ = apply_models(train, test)
        test["P60"] = 100
        b, _ = apply_models(train, test)
        pd.testing.assert_frame_equal(a, b)


@unittest.skipUnless(len(ROOTS) == 3, "supply input and output directories")
class Integrated(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        base, prior, output = ROOTS
        cls.calendar, cls.five, cls.minute = load(base)
        cls.raw = pd.read_csv(prior / "events.csv")
        cls.events = pd.read_csv(output / "events.csv.gz")
        cls.performance = pd.read_csv(output / "performance.csv")
        cls.cross = pd.read_csv(output / "cross_expiry.csv")
        cls.meta = json.loads((output / "walk_forward.json").read_text())

    def test_features_are_causal(self):
        sample = self.raw.drop_duplicates("Date").iloc[:8].copy()
        original = enrich(sample, self.minute)
        changed = self.minute.copy()
        for event in sample.itertuples():
            changed[event.i, event.Minute - 570:, :4] += 1000
        rebuilt = enrich(sample, changed)
        pd.testing.assert_frame_equal(original[MODEL_FEATURES + QUALITY_FEATURES],
                                      rebuilt[MODEL_FEATURES + QUALITY_FEATURES])

    def test_walk_forward_order(self):
        for block in self.meta:
            self.assertLess(block["TrainLast"], block["StartDate"])
            self.assertLessEqual(block["StartDate"], block["EndDate"])
        scored = self.events[self.events.Block.notna()]
        self.assertEqual(scored.Date.min(), self.meta[0]["StartDate"])
        self.assertTrue(scored.groupby("Date").Block.nunique().eq(1).all())

    def test_one_primary_candidate(self):
        first = self.events[self.events.Block.notna()].drop_duplicates("Date")
        self.assertTrue(first.Date.is_unique)
        self.assertEqual(len(first), 253)
        for name in ["Quality", "Ridge"]:
            selected = first[first[name]]
            self.assertTrue(selected.Date.is_unique)
            self.assertTrue((selected.Minute <= 900).all())

    def test_fixed_reproduction(self):
        start = self.events[self.events.Block.notna()].Date.min()
        expected = self.raw[(self.raw.Date >= start) & self.raw.Fixed].drop_duplicates("Date")
        row = self.performance.query("Sample=='Fixed' and Scope=='Total' and Size=='ES'").iloc[0]
        self.assertEqual(row.N, len(expected))
        self.assertEqual(row.Net, (expected.P60 * 50 - 30).sum())

    def test_expiry_zeros_and_totals(self):
        rows = self.performance.query("Scope=='Expiry' and Size=='ES'")
        for sample, group in rows.groupby("Sample"):
            self.assertEqual(len(group), 9)
            total = self.performance.query(
                "Sample==@sample and Scope=='Total' and Size=='ES'").iloc[0]
            self.assertEqual(group.N.sum(), total.N)
            self.assertAlmostEqual(group.Net.sum(), total.Net)

    def test_cross_expiry_coverage(self):
        self.assertEqual(self.cross.Contract.nunique(), 13)
        self.assertEqual(self.cross.Date.nunique(), 373)
        for contract, group in self.cross.groupby("Contract"):
            self.assertGreaterEqual(group.Quality.sum(), 3, contract)
            self.assertGreaterEqual(group.Ridge.sum(), 3, contract)

    def test_inference_matches_accuracy(self):
        result = pd.read_csv(ROOTS[2] / "inference.csv").set_index("Comparison")
        first = self.events[self.events.Block.notna()].drop_duplicates("Date")
        relaxed = (first.P60 > 0).mean()
        for name in ["Quality", "Ridge"]:
            selected = first[first[name]]
            observed = (selected.P60 > 0).mean() - relaxed
            self.assertAlmostEqual(result.at[name + "MinusRelaxed", "Difference"], observed)

    def test_no_outcome_predictors(self):
        forbidden = {"P15", "P30", "P60", "ReturnBelow", "TimeLow", "TimePeak"}
        self.assertFalse(forbidden.intersection(MODEL_FEATURES + QUALITY_FEATURES))


if __name__ == "__main__":
    unittest.main(argv=sys.argv[:1])
