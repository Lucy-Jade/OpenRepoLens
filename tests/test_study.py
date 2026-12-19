from unittest import TestCase
from lens.study import activity, summary, by_module, annual, full_years, sensitivity, is_test


def sample():
    def row(day, paths, merge=False):
        return dict(sha=day, author="Dev", date=day, kind="功能", files=paths, merge=merge)
    return dict(package="p", commits=[
        row("2018-11-01", ["p/a.py"]),
        row("2020-01-02", ["p/a.py", "src/p/a.py", "tests/x.py"]),
        row("2020-02-01", ["src/p/b.py", "src/p/c.py", "test/data.json"]),
        row("2020-03-01", ["test.py"]),
        row("2020-04-01", ["src/p/a.py", "tests/x.py"], True),
        row("2022-01-02", ["docs/p/a.py", "p/no.txt"])],
        modules=[dict(path="src/p/"+m+".py", loc=12) for m in "abc"],
        functions=[dict(path="src/p/"+m+".py", complexity=i+1, overload=i==0)
                   for i,m in enumerate("abc")])


class StudyTests(TestCase):
    def test_window(self):
        data = sample()
        self.assertEqual(full_years(data), [2019, 2020, 2021])
        self.assertEqual(full_years(data, {"commits": []}), [])
        self.assertEqual(full_years(data, dict(commits=data["commits"][1:])), [2021])
        with self.assertRaises(ValueError):
            activity(data, 2022, 2018)

    def test_coedit(self):
        rows = activity(sample(), 2020, 2020)
        self.assertEqual(summary(rows), dict(commits=3, authors=1, active_days=3,
                         source=2, both=1, tests_only=1, pct=50.0))
        self.assertEqual(by_module(rows)[0], dict(path="p/a.py", source=1, both=1, pct=100))
        self.assertEqual(len(by_module(rows)), 3)
        self.assertTrue(is_test("tests.py"))
        self.assertFalse(is_test("examples/test.py"))

    def test_no_data(self):
        self.assertIsNone(summary([])["pct"])
        self.assertEqual(annual([], 2001, 2002)[-1]["source"], 0)

    def test_sensitivity(self):
        d = sample()
        r, rows = sensitivity(d)
        self.assertEqual(r, -.866025)
        self.assertIsNone(rows[0]["leave_out"])
        self.assertEqual(rows[1]["leave_out"], -1)
        self.assertEqual(sensitivity(d, min_functions=2), (None, []))
        self.assertIsNone(sensitivity(d, adjusted=True)[0])
        self.assertIsNone(sensitivity(d, since="2020-01-01")[0])
