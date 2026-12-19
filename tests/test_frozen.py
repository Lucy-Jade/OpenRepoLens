"""Acceptance tests for the distributed 24-tag research dataset."""
import json
from pathlib import Path
from unittest import TestCase
from lens.study import activity, summary, sensitivity
from lens.community import aggregate
from lens.lineage import compare, summarize


class FrozenExperiments(TestCase):
    @classmethod
    def setUpClass(cls):
        base = Path(__file__).resolve().parents[1]/"data"
        cls.datasets = [json.loads(f.read_text("utf8")) for f in
                        (base/"results.json", base/"flask"/"results.json")]

    def test_all_directed_pairs_conserve_definitions(self):
        for data in self.datasets:
            self.assertEqual(len(data["snapshots"]), 12)
            for start in data["snapshots"]:
                for end in data["snapshots"]:
                    rows = compare(start, end)
                    for snap, key in [(start, "before"), (end, "after")]:
                        ids = [id(f) for f in snap["functions"] if not f["overload"]]
                        self.assertCountEqual(ids, [id(f) for row in rows for f in row[key]])

    def test_headline_values(self):
        for d, expected in zip(self.datasets, [(230,18,9,203,116,36,15),(197,24,26,147,372,124,24)]):
            rows = compare(d["snapshots"][0], d["snapshots"][-1])
            stats = summarize(rows)
            window = summary(activity(d, 2020, 2025))
            self.assertEqual((stats["pairs"],stats["increased"],stats["decreased"],stats["unchanged"],
                              window["source"],window["both"],len(aggregate(d).network(8, 5))),expected)

    def test_alternative_sensitivity(self):
        for d, adj in zip(self.datasets, [.324696,.242105]):
            self.assertEqual(sensitivity(d)[0], d["rho"])
            self.assertEqual(sensitivity(d, True)[0], adj)
