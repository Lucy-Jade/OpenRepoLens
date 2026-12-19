import unittest

from lens.community import aggregate


def row(author, date, *paths, merge=False):
    return dict(author=author, date=date, files=paths, merge=merge)


class CommunityTests(unittest.TestCase):
    def setUp(self):
        self.data = {
            "modules": [{"path": "src/pkg/a.py"}, {"path": "src/pkg/b.py"}],
            "commits": [
                row("A", "2024-01-01", "pkg/a.py", "src/pkg/a.py", "pkg/b.py"),
                row("A", "2024-02-29", "src/pkg/a.py"),
                row("B", "2023-12-31", "pkg/a.py", "pkg/b.py"),
                row("C", "2024-01-08", "pkg/b.py"),
                row("D", "2024-01-08", "pkg/deleted.py", "tests/test_foo.py"),
                row("E", "2024-01-08", "pkg/a.py", merge=True),
            ],
        }

    def test_logical_paths_and_eligible_commits(self):
        stats = aggregate(self.data)
        self.assertEqual(stats.commits, {"A": 2, "B": 1, "C": 1})
        self.assertEqual(stats.paths["A"], {"pkg/a.py": 2, "pkg/b.py": 1})
        self.assertEqual(stats.ranked(), ["A", "B", "C"])

    def test_calendar_including_leap_day(self):
        grid = aggregate(self.data).calendar
        self.assertEqual(grid[0][0], 2)
        self.assertEqual(grid[3][1], 1)
        self.assertEqual(grid[6][11], 1)
        self.assertEqual(sum(map(sum, grid)), 4)

    def test_filter_bounds(self):
        self.assertEqual(aggregate(self.data, (2024, 2024)).ranked(), ["A", "C"])
        self.assertFalse(aggregate(self.data, (2020, 2022)).network())
        self.assertFalse(aggregate(self.data, (2023, 2023)).neighbors("B"))

    def test_edges_count_distinct_modules(self):
        stats = aggregate(self.data)
        self.assertEqual(stats.network(minimum=2), [("A", "B", ["pkg/a.py", "pkg/b.py"])])
        self.assertEqual(len(stats.network()), 3)
        self.assertEqual(len(stats.network(limit=2)), 1)
        self.assertEqual(stats.neighbors("C"), [("A", ["pkg/b.py"]), ("B", ["pkg/b.py"])])
        self.assertEqual(stats.neighbors("missing"), [])

    def test_disjoint_paths(self):
        self.data["commits"] = [row("A", "2024-01-01", "pkg/a.py"),
                                row("B", "2024-01-01", "pkg/b.py")]
        self.assertEqual(aggregate(self.data).network(), [])
