"""Integration tests against small, local repositories created from scratch."""

import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from lens.history import commits, resolve, snapshot


class HistoryTests(unittest.TestCase):
    @classmethod
    def git(cls, *args):
        env = {
            **os.environ,
            "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_CONFIG_GLOBAL": os.devnull,
            "GIT_AUTHOR_NAME": "Dev",
            "GIT_AUTHOR_EMAIL": "dev@example.org",
            "GIT_AUTHOR_DATE": "2023-03-08T22:10:00+0800",
            "GIT_COMMITTER_NAME": "Editor",
            "GIT_COMMITTER_EMAIL": "editor@example.org",
            "GIT_COMMITTER_DATE": "2024-01-01T00:10:00+0800",
        }
        return subprocess.run(
            ["git", "-C", str(cls.repo), *args], check=True, env=env,
            capture_output=True,
        ).stdout.strip().decode("utf-8")

    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.repo = Path(tmp.name) / "demo repo"
        cls.repo.mkdir()
        cls.bare = Path(tmp.name) / "demo.git"
        cls.git("init", "-b", "main")
        (cls.repo / "README").write_bytes(b"one\ntwo\n")
        cls.git("add", ".")
        cls.git("commit", "-m", "root")
        cls.git("tag", "-a", "v1", "-m", "tag")
        cls.git("switch", "-c", "feature")
        (cls.repo / "文件 A.py").write_bytes(b"raise AssertionError\n")
        (cls.repo / "img.bin").write_bytes(b"hello\0world")
        cls.git("add", ".")
        cls.git("commit", "-m", "二进制和源代码")
        cls.git("mv", "文件 A.py", "B.py")
        cls.git("commit", "-m", "rename")
        cls.git("switch", "main")
        (cls.repo / ".mailmap").write_bytes(b"Canonical <dev@example.org>\n")
        cls.git("add", ".")
        cls.git("commit", "-m", "mailmap")
        cls.git("merge", "--no-ff", "feature", "-m", "merge")
        cls.git("commit", "--allow-empty", "--allow-empty-message", "-m", "")
        # Mirror the object database locally, with no transport process.
        shutil.copytree(cls.repo / ".git", cls.bare)
        cls.git("--git-dir", str(cls.bare), "config", "core.bare", "true")
        cls.git("switch", "-c", "outside")
        cls.git("commit", "--allow-empty", "-m", "unmerged")
        cls.git("switch", "main")
        (cls.repo / "B.py").write_bytes(b"uncommitted content")
        cls.rows = commits(cls.repo, "main")
        cls.by_name = {row["subject"]: row for row in cls.rows}

    def test_reachability_and_tags(self):
        self.assertEqual(resolve(self.repo, "v1"), self.git("rev-list", "--max-parents=0", "HEAD"))
        self.assertEqual(len(self.rows), 6)
        self.assertEqual(self.rows[0]["subject"], "")
        self.assertNotIn("unmerged", self.by_name)
        self.assertEqual(self.by_name["root"]["added"], 2)
        self.assertEqual(self.by_name["root"]["author"], "Canonical")
        self.assertEqual(self.by_name["root"]["date"], "2023-12-31")

    def test_diff_rules(self):
        self.assertTrue(self.by_name["merge"]["merge"])
        self.assertEqual(self.by_name["merge"]["files"], [])
        change = self.by_name["二进制和源代码"]
        self.assertFalse(change["merge"])
        self.assertEqual(change["added"], 1)
        self.assertCountEqual(change["files"], ["文件 A.py", "img.bin"])
        rename = self.by_name["rename"]
        self.assertCountEqual(rename["files"], ["文件 A.py", "B.py"])
        self.assertEqual((rename["added"], rename["deleted"]), (1, 1))

    def test_read_only_committed_blobs(self):
        self.assertEqual(snapshot(self.repo, "v1"), {})
        self.assertEqual(snapshot(self.repo, "feature~1"),
                         {"文件 A.py": b"raise AssertionError\n"})
        self.assertEqual(snapshot(self.repo, "HEAD"), {"B.py": b"raise AssertionError\n"})
        self.assertEqual((self.repo / "B.py").read_bytes(), b"uncommitted content")

    def test_bare_repository(self):
        self.assertEqual(commits(self.bare, "HEAD"), self.rows)
        self.assertEqual(snapshot(self.bare, "HEAD"), snapshot(self.repo, "HEAD"))

    def test_bad_ref(self):
        with self.assertRaises(ValueError):
            resolve(self.repo, "--not-a-revision")
