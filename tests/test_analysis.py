import unittest
from lens.analysis import (classify, ranks, spearman, changes_by_path, measure, correlate)


class AnalysisTest(unittest.TestCase):
    def test_subject(self):
        for title, expected in [("FIX tests", "修复"), ("adjust prefix", "其他"),
                                ("docs: API", "文档"), ("add caching", "功能")]:
            self.assertEqual(classify(title), expected)
        self.assertEqual(classify("fix", True), "合并")

    def test_ties(self):
        self.assertEqual(ranks([5, 3, 3, 2]), [4, 2.5, 2.5, 1])
        self.assertEqual(spearman([1, 1, 3], [2, 1, 3]), .866025)
        self.assertEqual(spearman([1, 2], [5, 1]), -1)
        self.assertIsNone(spearman([], []))
        self.assertIsNone(spearman([1, 1], [2, 3]))
        with self.assertRaises(ValueError):
            spearman([1], [])

    def test_move_and_merge(self):
        counts = changes_by_path([
            dict(merge=False, files=["pkg/a.py", "src/pkg/a.py"]),
            dict(merge=True, files=["pkg/a.py"]),
            dict(merge=False, files=["pkg/a.py"])], "pkg")
        self.assertEqual(counts, {"pkg/a.py": 2})

    def test_scopes(self):
        sources = {"tests/a.py": b"def test_one(): pass", "docs/example.py": b"invalid!",
                   "src/pkg/empty.py": b"", "src/pkg/a.py": b"def f(x): return x if x else 1"}
        v, m, f = measure(sources, "pkg", {"pkg/a.py": 5})
        self.assertEqual((v["tests"], v["files"], v["functions"]), (1, 2, 1))
        self.assertEqual(m[0]["changes"], 5)
        self.assertEqual(f[0]["complexity"], 2)
        self.assertIsNone(correlate(m))
        with self.assertRaises(ValueError):
            measure({}, "pkg", {})

    def test_threshold(self):
        v, _, _ = measure({"pkg/mod.py": b"def f():\n" + b" if x: pass\n"*9}, "pkg", {})
        self.assertEqual(v["high_pct"], 100)
        self.assertEqual(v["max_cc"], 10)

    def test_course_src_tree(self):
        v, m, _ = measure({"src/greet.py": b"def greet(): pass",
                           "tests/test_greet.py": b"def test_greet(): pass"},
                          "src", {"src/greet.py": 1})
        self.assertEqual((v["files"], v["tests"], m[0]["changes"]), (1, 1, 1))

    def test_overload_adjustment(self):
        v, _, _ = measure({"pkg/mod.py": b"@overload\ndef f(): ...\n@typing.overload\ndef f(x): ...\ndef f(x=1): return x or 0"}, "pkg", {})
        self.assertEqual((v["overloads"], v["mean_cc"], v["adjusted_cc"]), (2, 1.3333, 2))
