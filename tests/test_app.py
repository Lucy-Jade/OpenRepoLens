"""Run the dashboard with Streamlit's headless test client and the current snapshot."""
import json
from pathlib import Path
import unittest

from streamlit.testing.v1 import AppTest


ROOT = Path(__file__).resolve().parents[1]
SNAPSHOT = ROOT / "data" / "results.json"


@unittest.skipUnless(SNAPSHOT.is_file(), "先运行 python -m lens.pipeline 生成快照")
class DashboardTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = json.loads(SNAPSHOT.read_text(encoding="utf-8"))

    def launch(self):
        app = AppTest.from_file(str(ROOT / "app.py"), default_timeout=30).run()
        self.assertFalse(app.exception)
        return app

    def test_pages(self):
        app = self.launch()
        self.assertEqual(len(app.sidebar.radio[0].options), 6)
        for page in app.sidebar.radio[0].options:
            with self.subTest(page=page):
                app.sidebar.radio[0].set_value(page).run()
                self.assertFalse(app.exception)
                self.assertEqual(app.title[0].value, page)
                if page == "项目概览":
                    self.assertEqual(app.metric[0].value, f"{len(self.data['commits']):,}")
                elif page == "函数复杂度" and not self.data["functions"]:
                    self.assertTrue(app.info)
                else:
                    self.assertTrue(app.get("download_button"))
                    self.assertTrue(app.dataframe)

    def test_commit_filters(self):
        app = self.launch()
        app.sidebar.radio[0].set_value("提交历史").run()
        first = app.date_input[0].value[0]
        app.date_input[0].set_value((first, first)).run()
        self.assertFalse(app.exception)
        expected = [c for c in self.data["commits"] if c["date"] == first.isoformat()]
        self.assertEqual(len(app.dataframe[0].value), len(expected))
        app.multiselect[0].select(expected[0]["kind"])
        app.text_input[0].set_value(expected[0]["sha"]).run()
        self.assertFalse(app.exception)
        self.assertEqual(app.dataframe[0].value["提交哈希"].tolist(), [expected[0]["sha"]])
        app.text_input[0].set_value("no_matching_" + expected[0]["sha"]).run()
        self.assertFalse(app.exception)
        self.assertTrue(app.info)

    def test_complexity_filter(self):
        if not self.data["functions"]:
            self.skipTest("数据中没有函数")
        app = self.launch()
        app.sidebar.radio[0].set_value("函数复杂度").run()
        app.selectbox[1].select_index(1).run()
        self.assertFalse(app.exception)
        expected = sum(f["complexity"] >= 10 for f in self.data["functions"])
        self.assertEqual(len(app.dataframe[0].value), expected)
