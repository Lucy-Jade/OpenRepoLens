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
        self.assertEqual(len(app.sidebar.radio[0].options), 13)
        for page in app.sidebar.radio[0].options:
            with self.subTest(page=page):
                app.sidebar.radio[0].set_value(page).run()
                self.assertFalse(app.exception)
                self.assertEqual(app.title[0].value, page)
                if page == "项目概览":
                    self.assertEqual(app.metric[0].value, f"{len(self.data['commits']):,}")
                elif page == "函数复杂度" and not self.data["functions"]:
                    self.assertTrue(app.info)
                elif page == "项目管理":
                    self.assertTrue(app.button)
                elif page == "报告中心":
                    self.assertEqual(len(app.get("download_button")), 2)
                    self.assertTrue(app.get("iframe"))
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
        next(w for w in app.selectbox if w.label == "检查规则").select_index(1).run()
        self.assertFalse(app.exception)
        expected = sum(f["complexity"] >= 10 for f in self.data["functions"])
        self.assertEqual(len(app.dataframe[0].value), expected)

    def test_flask_navigation(self):
        app = self.launch()
        app.sidebar.selectbox[0].select("pallets/flask").run()
        self.assertEqual(app.metric[0].value, "5,463")
        for page in app.sidebar.radio[0].options:
            app.sidebar.radio[0].set_value(page).run()
            self.assertFalse(app.exception, page)
            self.assertEqual(app.title[0].value, page)

    def test_aligned_window(self):
        app = self.launch()
        app.sidebar.radio[0].set_value("跨项目对比").run()
        self.assertEqual([m.value for m in app.metric], ["343","231","31.03%","966","385","33.33%"])
        app.slider[0].set_value((2025, 2025)).run()
        self.assertEqual(app.metric[0].value, "40")
        self.assertEqual(len(app.dataframe[0].value), 2)

    def test_diagnostics(self):
        app = self.launch()
        app.sidebar.radio[0].set_value("相关性复核").run()
        self.assertEqual(app.metric[1].value, "0.147")
        next(w for w in app.selectbox if w.label == "函数口径").select_index(1).run()
        self.assertEqual(app.metric[1].value, "0.325")
        app.number_input[0].set_value(999).run()
        self.assertTrue(app.info)

    def test_switch_while_tracking(self):
        app = self.launch()
        app.sidebar.radio[0].set_value("函数演化").run()
        app.sidebar.selectbox[0].select("pallets/flask").run()
        self.assertFalse(app.exception)
        next(w for w in app.selectbox if w.label == "比较结果").select("匹配歧义").run()
        self.assertEqual(len(app.dataframe[0].value), 13)
        app.text_input[0].set_value("definitely_not_present").run()
        self.assertTrue(app.info)

    def test_coedit_evidence(self):
        app = self.launch()
        app.sidebar.radio[0].set_value("源码与测试").run()
        next(w for w in app.selectbox if w.label=="提交范围").select("同改测试").run()
        self.assertEqual(len(app.dataframe[-1].value), 36)
        next(w for w in app.selectbox if w.label=="逻辑路径").select("requests/utils.py").run()
        self.assertEqual(len(app.dataframe[-1].value), 15)

    def test_community_threshold(self):
        app = self.launch()
        app.sidebar.radio[0].set_value("共同修改网络").run()
        self.assertEqual(app.metric[-1].value,"15")
        app.number_input[0].set_value(1).run()
        self.assertEqual(app.metric[-1].value,"28")

    def test_report_customization(self):
        app = self.launch()
        app.sidebar.radio[0].set_value("报告中心").run()
        app.checkbox[0].set_value(True)
        app.number_input[0].set_value(22)
        next(w for w in app.selectbox if w.label=="版本趋势起点").select_index(11).run()
        self.assertFalse(app.exception)
        self.assertEqual(len(app.get("download_button")),2)
