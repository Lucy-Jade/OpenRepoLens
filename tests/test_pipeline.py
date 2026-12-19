"""End-to-end report checks, independent of the main research repository."""
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import tempfile
from unittest import TestCase
from unittest.mock import patch

from lens.pipeline import build, save, main


class PipelineTests(TestCase):
    def setUp(self):
        self.rows = [dict(sha="123", date="2020-03-01", author="A", kind="",
                          subject="Fix a@b.example", merge=False,
                          files=["pkg/a.py"], added=1, deleted=0)]
        for name, options in [
            ("resolve", dict(side_effect=lambda repo, ref: ref)),
            ("commits", dict(return_value=self.rows)),
            ("snapshot", dict(return_value={"pkg/a.py": b"def f(): return 1"}))
        ]:
            p = patch("lens.pipeline."+name, **options)
            p.start()
            self.addCleanup(p.stop)

    def test_empty_duplicate_or_unreachable(self):
        for refs in ([], ["a", "a"], ["other", "123"]):
            with self.assertRaises(ValueError):
                build("unused", refs, "pkg")

    def test_roundtrip(self):
        result = build("unused", ["123"], "pkg", "sample")
        self.assertEqual(result["commits"][0]["subject"], "Fix [email]")
        with tempfile.TemporaryDirectory() as temp:
            out = Path(temp)
            save(result, out)
            save(result, out)
            self.assertEqual(json.loads((out/"results.json").read_text("utf8")), result)
            with closing(sqlite3.connect(out/"analysis.sqlite")) as db:
                self.assertEqual(db.execute("PRAGMA foreign_key_check").fetchall(), [])
                self.assertEqual(db.execute("SELECT * FROM touches").fetchall(), [("123", "pkg/a.py")])
                self.assertEqual(db.execute("SELECT name FROM functions").fetchone(), ("f",))

    def test_command_line(self):
        with tempfile.TemporaryDirectory() as temp:
            args = ["lens.pipeline", ".", "--package", "pkg", "--refs", "123", "--out", temp]
            with patch("sys.argv", args):
                main()
            self.assertTrue((Path(temp)/"results.json").exists())
            with patch("sys.argv", args + ["--refs", "bad", "123"]), patch("sys.stderr"):
                with self.assertRaises(SystemExit) as error:
                    main()
                self.assertEqual(error.exception.code, 2)
