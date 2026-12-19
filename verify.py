"""Independent cross-check of saved data against Git and a second AST traversal."""
import argparse
import ast
import io
import json
import sqlite3
import subprocess
import tarfile
from pathlib import Path
from contextlib import closing
from statistics import correlation, mean
from unittest import TestCase


def rank(v):
    return [sum(x < k for x in v) + .5*sum(x == k for x in v) + .5 for k in v]


def verify(repo, data):
    def git(*args):
        return subprocess.check_output(["git", "-C", str(repo), *args])

    eq = TestCase().assertEqual
    r = json.loads((data/"results.json").read_text("utf8"))
    with closing(sqlite3.connect((data/"analysis.sqlite").resolve().as_uri()+"?mode=ro", uri=True)) as db:
        eq(db.execute("PRAGMA integrity_check").fetchone(), ("ok",))
        eq(db.execute("PRAGMA foreign_key_check").fetchall(), [])
        for table in ("commits", "modules", "versions", "functions"):
            eq(db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0], len(r[table]))
        eq(len(r["versions"]), len(r["snapshots"]))
        eq(r["snapshots"][-1]["functions"], r["functions"])
        for v, s in zip(r["versions"], r["snapshots"]):
            eq((s["tag"], s["sha"]), (v["tag"], v["sha"]))
            expected = sorted((f["path"], f["line"], f["name"], f["complexity"], f["length"],
                               f["depth"], f["params"], f["overload"]) for f in s["functions"])
            saved = db.execute("SELECT path,line,name,complexity,length,depth,params,overload "
                               "FROM function_history WHERE tag=? ORDER BY path,line", (v["tag"],))
            eq(expected, list(saved))
            eq(len(expected), v["functions"])
            eq(round(mean(f[3] for f in expected), 4) if expected else 0, v["mean_cc"])
            adjusted = [f[3] for f in expected if not f[7]]
            eq(round(mean(adjusted), 4) if adjusted else None, v["adjusted_cc"])
    eq(set(git("rev-list", r["sha"]).decode().split()), {c["sha"] for c in r["commits"]})
    eq(int(git("rev-list", "--count", "--merges", r["sha"])), sum(c["merge"] for c in r["commits"]))
    for v in r["versions"]:
        eq(git("rev-list", "-n1", v["tag"]).decode().strip(), v["sha"])
        totals = dict(loc=0, test_loc=0, files=0, functions=0, classes=0, tests=0, overloads=0)
        package = r["package"] + "/"
        with tarfile.open(fileobj=io.BytesIO(git("archive", "--format=tar", v["sha"]))) as tar:
            for file in tar:
                name = file.name
                if not file.isfile() or not name.endswith(".py"):
                    continue
                test = name.startswith(("tests/", "test/")) or name in ("test.py", "tests.py")
                if not test and not name.startswith((package, "src/"+package)):
                    continue
                src = tar.extractfile(file).read()
                nodes = list(ast.walk(ast.parse(src)))
                defs = [d for d in nodes if isinstance(d, (ast.FunctionDef, ast.AsyncFunctionDef))]
                if test:
                    totals["test_loc"] += len(src.splitlines())
                    totals["tests"] += sum(d.name.startswith("test_") for d in defs)
                else:
                    totals["files"] += 1
                    totals["loc"] += len(src.splitlines())
                    totals["functions"] += len(defs)
                    totals["classes"] += sum(isinstance(d, ast.ClassDef) for d in nodes)
                    totals["overloads"] += sum(any(ast.unparse(x).split(".")[-1] == "overload"
                                                   for x in d.decorator_list) for d in defs)
        for key in totals:
            eq(totals[key], v[key], f"{v['tag']} {key}")
        print(v["tag"], v["sha"][:10], "OK")

    for adjusted in (False, True):
        x, y = [], []
        for m in r["modules"]:
            cc = [f["complexity"] for f in r["functions"]
                  if f["path"] == m["path"] and not (adjusted and f["overload"])]
            if cc:
                x.append(m["changes"])
                y.append(round(mean(cc), 4))
        rho = round(correlation(rank(x), rank(y)), 6) if len(set(x)) > 1 and len(set(y)) > 1 else None
        if not adjusted:
            eq(rho, r["rho"])
        print("adjusted:", adjusted, "n:", len(x), "rho:", rho)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("repo", type=Path)
    parser.add_argument("--data", type=Path, default=Path("data"))
    args = parser.parse_args()
    verify(args.repo, args.data)
