import subprocess
import tempfile
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

from lens.importer import choose_package, import_project, remove_project, source_info
from streamlit.testing.v1 import AppTest


class Imports(TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.repo = Path(temp.name)/"demo"
        self.repo.mkdir()
        self.root = Path(temp.name)/"imports"
        self.git("init", "-b", "main")
        (self.repo/"main.py").write_text("def a(): return 1")
        (self.repo/"test_a.py").write_text("def test_a(): pass")
        self.commit()

    def git(self, *args):
        subprocess.run(["git","-C",str(self.repo),"-c","user.name=Test","-c","user.email=a@example.org",
                        "-c","commit.gpgsign=false",*args],check=True,capture_output=True)

    def commit(self):
        self.git("add",".")
        self.git("commit","-m","sample")

    def run_import(self,**kw):
        return import_project(str(self.repo),False,root=self.root,**kw)

    def test_local_cache_and_remove(self):
        key, data, hit = self.run_import()
        self.assertFalse(hit)
        self.assertEqual(data["package"], ".")
        self.assertEqual(data["versions"][0]["tests"],1)
        self.assertTrue(self.run_import()[2])
        (self.repo/"main.py").write_text("def a(): return 3")
        self.commit()
        self.assertFalse(self.run_import()[2])
        remove_project(key,self.root)
        self.assertTrue((self.repo/"main.py").exists())
        with self.assertRaises(ValueError):
            remove_project("../demo",self.root)

    def test_tag_and_head(self):
        self.git("tag","v1")
        (self.repo/"main.py").write_text("def f(x): return x or 0")
        self.commit()
        self.assertEqual([v["tag"] for v in self.run_import()[1]["versions"]],["v1","HEAD"])
        self.assertEqual(len(self.run_import(limit=1)[1]["versions"]),1)
        with self.assertRaises(ValueError):
            self.run_import(limit=25)

    def test_incompatible_tag(self):
        self.git("tag","v1")
        (self.repo/"pkg").mkdir()
        (self.repo/"pkg/lib.py").write_text("def f(): pass")
        self.commit()
        data=self.run_import(package="pkg")[1]
        self.assertEqual(len(data["skipped"]),1)
        self.assertEqual(len(data["versions"]),1)

    def test_invalid_input(self):
        for value in ["http://github.com/me/demo","https://example.org/a/b","https://github.com/a/..",
                      "https://github.com/a/b/tree/main","https://github.com/a/b?token=abc"]:
            with self.assertRaises(ValueError):
                source_info(value,True)
        with self.assertRaises(ValueError):
            source_info(str(self.repo.parent),False)
        with self.assertRaises(ValueError):
            self.run_import(package="not found")
        with self.assertRaises(ValueError):
            self.run_import(package="missing")

    def test_structure(self):
        self.assertEqual(choose_package(["src/demo/core.py","docs/conf.py","tests/t.py"],"demo"),"demo")
        self.assertEqual(choose_package(["src/main.py"],"name"),"src")
        with self.assertRaises(ValueError):
            choose_package(["README.md","tests/foo.py"],"demo")

    def test_github_clone_flow(self):
        url="https://github.com/example/demo"
        real=subprocess.run
        def local_clone(cmd,**kwargs):
            if "clone" in cmd:
                self.assertEqual(cmd[-2],url+".git")
                import shutil
                shutil.copytree(self.repo/".git",cmd[-1])
                return real(["git","--git-dir",cmd[-1],"config","core.bare","true"],capture_output=True)
            return real(cmd,**kwargs)
        with patch("lens.importer.subprocess.run",side_effect=local_clone):
            key,report,_=import_project(url,True,root=self.root)
            self.assertEqual(report["project"],"example/demo")
            self.assertTrue(import_project(url+".git",True,root=self.root)[2])
        with patch("lens.importer.subprocess.run",return_value=subprocess.CompletedProcess([],1)):
            with self.assertRaises(ValueError):
                import_project(url,True,root=self.root,refresh=True)
        self.assertTrue((self.root/key/"results.json").exists())

    def test_manager_errors(self):
        page=Path(__file__).resolve().parents[1]/"app.py"
        app=AppTest.from_file(str(page),default_timeout=30).run()
        app.button(key="manage").click().run()
        app.text_input(key="source_url").set_value("wrong")
        app.button(key="analyze").click().run()
        self.assertFalse(app.exception)
        self.assertTrue(app.error)

    def test_manager_local(self):
        page=Path(__file__).resolve().parents[1]/"app.py"
        def local(*a,**kw):
            return import_project(*a,**kw,root=self.root)
        with patch("projects_view.import_project",side_effect=local),patch("projects_view.remove_project",
                side_effect=lambda k: remove_project(k,self.root)),patch("pathlib.Path.glob",autospec=True,
                side_effect=self._list_imports):
            app=AppTest.from_file(str(page),default_timeout=30).run()
            app.button(key="manage").click().run()
            app.segmented_control[0].set_value("本地 Git 仓库").run()
            app.text_input(key="source_path").set_value(str(self.repo))
            app.button(key="analyze").click().run()
            self.assertFalse(app.exception)
            self.assertEqual(app.metric[0].value,"1")
            for page in app.sidebar.radio[0].options:
                app.sidebar.radio[0].set_value(page).run()
                self.assertFalse(app.exception,page)
            next(w for w in app.checkbox if w.key.startswith("confirm_")).check().run()
            self.assertIn("移除项目",[w.label for w in app.button],(app.exception,app.title[0].value,[(w.key,w.value) for w in app.checkbox]))
            next(w for w in app.button if w.label=="移除项目").click().run()
            self.assertFalse(app.exception)
            self.assertEqual(len(app.sidebar.selectbox[0].options),2)

    _glob=staticmethod(Path.glob)
    def _list_imports(self,path,pat):
        return self._glob(self.root if pat=="*/results.json" else path,pat)
