"""用手工快照验证函数配对、歧义和缺失值策略。"""
import unittest

from lens.lineage import compare, summarize, trajectory


def fn(name="f", path="p/api.py", **changes):
    return dict({"path": path, "line": 1, "name": name, "length": 4,
                 "params": 1, "depth": 1, "complexity": 2, "overload": False}, **changes)


def snap(*items, tag="v1"):
    return {"tag": tag, "functions": list(items)}


class TestLineage(unittest.TestCase):
    def test_ignore_overloads_lines_and_src_layout(self):
        rows = compare(snap(fn()), snap(fn(overload=True), fn(path="src/p/api.py", line=9)))
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["status"], "stable")
        self.assertEqual(rows[0]["after"][0]["line"], 9)

    def test_distinguish_cc_and_other_changes(self):
        start = snap(fn(), fn("g"), fn("h"))
        end = snap(fn(complexity=6, length=8, depth=3, params=2),
                   fn("g", complexity=1), fn("h", length=5))
        rows = compare(start, end)
        self.assertEqual(rows[0]["delta"], dict(complexity=4, length=4, depth=2, params=1))
        result = summarize(rows)
        self.assertEqual(result["counts"], {"changed": 3})
        self.assertEqual([result[k] for k in ("increased", "decreased", "unchanged")], [1, 1, 1])
        self.assertEqual([result["before"], result["after"]], [2, 3])
        self.assertEqual(summarize(compare(end, start))["before"], 3)

    def test_property_group_is_not_paired_by_order(self):
        read, write = fn("A.x"), fn("A.x", line=5, params=2)
        rows = compare(snap(read, write), snap(write))
        self.assertEqual(rows[0]["status"], "ambiguous")
        self.assertEqual(rows[0]["before"], [read, write])
        self.assertIsNone(rows[0]["delta"]["complexity"])
        self.assertIsNone(summarize(rows)["after"])
        self.assertEqual(compare(snap(), snap(write, read))[0]["status"], "ambiguous")

    def test_unique_move_is_separate_from_confirmed_pairs(self):
        old, new = fn(), fn(path="p/utils.py", complexity=6)
        rows = compare(snap(old), snap(new))
        self.assertEqual(rows[0]["status"], "moved")
        self.assertEqual(summarize(rows)["pairs"], 0)
        points = trajectory([snap(old), snap(), snap(new, old), snap(new)], rows[0])
        self.assertEqual([p["fn"] for p in points], [old, None, None, new])
        self.assertEqual([p["count"] for p in points], [1, 0, 2, 1])

    def test_exact_keys_take_priority_over_cross_module_names(self):
        a, b, c = fn(), fn(path="p/b.py"), fn(path="p/c.py")
        rows = compare(snap(a, b), snap(a, c))
        self.assertEqual(summarize(rows)["counts"], {"stable": 1, "ambiguous": 1})
        self.assertEqual(summarize(compare(snap(), snap(a, b)))["counts"], {"added": 2})

    def test_rename_and_empty_inputs(self):
        rows = compare(snap(fn()), snap(fn("renamed")))
        self.assertEqual(summarize(rows)["counts"], {"removed": 1, "added": 1})
        self.assertTrue(all(r["delta"]["length"] is None for r in rows))
        self.assertEqual(compare(snap(), snap(fn(overload=True))), [])
        self.assertIsNone(summarize([])["before"])
