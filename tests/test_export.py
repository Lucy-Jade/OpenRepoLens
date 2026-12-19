"""Regression checks for portable charts, optional detail records and CSV safety."""
import csv
import io
import json
from pathlib import Path
import re
import unittest
from xml.etree import ElementTree
from zipfile import ZipFile

from lens.export import csv_zip, render_html, main
from unittest.mock import patch
from tempfile import TemporaryDirectory


SNAPSHOT = Path(__file__).resolve().parents[1] / "data" / "results.json"


@unittest.skipUnless(SNAPSHOT.exists(), "先生成实验快照")
class ExportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = json.loads(SNAPSHOT.read_text(encoding="utf-8"))

    def test_baseline_cli(self):
        with TemporaryDirectory() as work:
            dest = Path(work)/"doc"/"demo.html"
            with patch("sys.argv", ["export",str(SNAPSHOT),str(dest),"--baseline","v2.31.0"]):
                main()
            self.assertEqual(dest.read_text("utf8"), render_html(self.data,7))

    def test_reject_overwrite_input(self):
        with patch("sys.argv", ["export",str(SNAPSHOT),str(SNAPSHOT)]), patch("sys.stderr"):
            with self.assertRaises(SystemExit) as err:
                main()
            self.assertEqual(err.exception.code,2)

    def test_unknown_baseline(self):
        with TemporaryDirectory() as work:
            dest = Path(work)/"doc.html"
            with patch("sys.argv", ["export",str(SNAPSHOT),str(dest),"--baseline","missing"]), patch("sys.stderr"):
                with self.assertRaises(SystemExit):
                    main()
            self.assertFalse(dest.exists())

    def test_html(self):
        html = render_html(dict(self.data, project="<script>alert(1)</script>"))
        self.assertNotIn("<script", html)
        self.assertIn("&lt;script&gt;", html)
        self.assertIn("排除重载声明", html)
        charts = re.findall("<svg .*?</svg>", html, re.DOTALL)
        self.assertEqual(len(charts), 3)
        for chart in charts:
            self.assertEqual(ElementTree.fromstring(chart).tag, "svg")

    def test_zip(self):
        data = self.data
        start = len(data["versions"]) - 1
        with ZipFile(io.BytesIO(csv_zip(data, start, threshold=99999))) as bundle:
            self.assertNotIn("commits.csv", bundle.namelist())
            self.assertIn("scope.csv", bundle.namelist())
            self.assertIn("monthly_by_kind.csv", bundle.namelist())
            self.assertIn("functions.csv", bundle.namelist())

            def rows(name):
                return list(csv.DictReader(io.StringIO(bundle.read(name).decode("utf-8-sig"))))
            self.assertEqual(len(rows("versions.csv")), 1)
            self.assertEqual(rows("review.csv"), [])
            self.assertEqual(len(rows("modules.csv")), len(data["modules"]))
            if data.get("snapshots"):
                self.assertEqual(len(rows("function_history.csv")), len(data["functions"]))

    def test_detail_opt_in(self):
        row = dict(self.data["commits"][0], author="  +1", subject="=1+1")
        raw = csv_zip(dict(self.data, commits=[row]), details=True)
        with ZipFile(io.BytesIO(raw)) as bundle:
            text = bundle.read("commits.csv").decode("utf-8-sig")
            entry = next(csv.DictReader(io.StringIO(text)))
            self.assertEqual(entry["author"], "'  +1")
            self.assertEqual(entry["subject"], "'=1+1")

    def test_filters(self):
        for start, threshold in ((0, 0), (-1, 1), (len(self.data["versions"]), 10)):
            with self.assertRaises(ValueError):
                render_html(self.data, start, threshold)
        html = render_html(self.data, len(self.data["versions"]) - 1, threshold=99999)
        self.assertIn("末版没有函数达到所选阈值", html)
