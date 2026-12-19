"""Build reproducible data for the dashboard. No source checkout is needed."""
import argparse
import json
from pathlib import Path
import re
import sqlite3
from contextlib import closing
from time import perf_counter

from .analysis import changes_by_path, classify, correlate, measure
from .history import commits, resolve, snapshot

DEFAULT_TAGS = [f"v2.{v}.0" for v in range(24, 35)] + ["v2.34.2"]
EMAIL = re.compile(r"[^\s<>@]+@[^\s<>@]+\.[^\s<>@]+")


def build(repo, refs, package="requests", project="psf/requests"):
    if not refs or len(set(refs)) != len(refs):
        raise ValueError("版本列表必须非空且无重复")
    targets = [(r, resolve(repo, r)) for r in refs]
    ref, tip = targets[-1]
    rows = commits(repo, tip)
    dates = {}
    for c in rows:
        dates[c["sha"]] = c["date"]
        c["kind"] = classify(c["subject"], c["merge"])
        for k in ("subject", "author"):
            c[k] = EMAIL.sub("[email]", c[k])
    changes = changes_by_path(rows, package)
    versions = []
    for tag, sha in targets:
        if sha not in dates:
            raise ValueError(f"{tag} 不在 {ref} 的可达历史内，请检查分支或浅克隆")
        summary, modules, functions = measure(snapshot(repo, sha), package, changes)
        versions.append(dict(tag=tag, sha=sha, date=dates[sha], **summary))
    return dict(project=project, package=package, ref=ref, sha=tip, commits=rows,
                versions=versions, modules=modules, functions=functions, rho=correlate(modules))


SCHEMA = """
CREATE TABLE commits(sha TEXT PRIMARY KEY, date TEXT, author TEXT, subject TEXT,
                     kind TEXT, merge INTEGER, added INTEGER, deleted INTEGER);
CREATE TABLE touches(sha TEXT REFERENCES commits, path TEXT, PRIMARY KEY(sha,path));
CREATE INDEX by_path ON touches(path);
CREATE TABLE versions(tag TEXT PRIMARY KEY, sha TEXT REFERENCES commits, date TEXT, loc INTEGER,
                      tests INTEGER, test_loc INTEGER, classes INTEGER, functions INTEGER,
                      mean_cc REAL, max_cc INTEGER, high INTEGER, high_pct REAL, files INTEGER,
                      overloads INTEGER, adjusted_cc REAL);
CREATE TABLE modules(path TEXT PRIMARY KEY, loc INTEGER, classes INTEGER, functions INTEGER,
                     mean_cc REAL, max_cc INTEGER, changes INTEGER, imports TEXT);
CREATE TABLE functions(path TEXT REFERENCES modules, name TEXT, line INTEGER,
                       length INTEGER, params INTEGER, depth INTEGER, complexity INTEGER, overload INTEGER);
"""


def save(report, output):
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    db = output / "analysis.sqlite.tmp"
    view = output / "results.json.tmp"
    # Publish only fully built files so a failed scan doesn't break the UI.
    db.unlink(missing_ok=True)
    with closing(sqlite3.connect(db)) as conn, conn:
        conn.execute("PRAGMA foreign_keys = ON")
        conn.executescript(SCHEMA)
        conn.executemany("INSERT INTO commits VALUES (:sha,:date,:author,:subject,:kind,"
                         ":merge,:added,:deleted)", report["commits"])
        conn.executemany("INSERT INTO touches VALUES (?,?)",
                         ((r["sha"], p) for r in report["commits"] for p in set(r["files"])))
        conn.executemany("INSERT INTO versions VALUES (:tag,:sha,:date,:loc,:tests,:test_loc,"
                         ":classes,:functions,:mean_cc,:max_cc,:high,:high_pct,:files,:overloads,:adjusted_cc)",
                         report["versions"])
        conn.executemany("INSERT INTO modules VALUES (:path,:loc,:classes,:functions,"
                         ":mean_cc,:max_cc,:changes,:imports)",
                         (dict(m, imports=json.dumps(m["imports"])) for m in report["modules"]))
        conn.executemany("INSERT INTO functions VALUES (:path,:name,:line,:length,:params,"
                         ":depth,:complexity,:overload)", report["functions"])
    view.write_text(json.dumps(report, ensure_ascii=False, separators=(",", ":"),
                               allow_nan=False), encoding="utf-8")
    db.replace(output / "analysis.sqlite")
    view.replace(output / "results.json")


def main():
    parser = argparse.ArgumentParser(description="分析本地完整 Git 仓库与多个 Python 快照")
    parser.add_argument("repo", type=Path)
    parser.add_argument("--refs", nargs="+", default=DEFAULT_TAGS, help="按时间从旧到新，最后一项决定历史范围")
    parser.add_argument("--package", default="requests")
    parser.add_argument("--project", default="psf/requests")
    parser.add_argument("--out", default="data", type=Path)
    args = parser.parse_args()
    start = perf_counter()
    try:
        report = build(args.repo, args.refs, args.package, args.project)
        save(report, args.out)
    except (OSError, SyntaxError, ValueError, sqlite3.Error) as exc:
        parser.error(str(exc))
    print(f"{report['project']} @ {report['ref']} | {len(report['commits'])} commits | "
          f"{len(report['versions'])} versions | rho={report['rho']} | {perf_counter()-start:.2f}s")


if __name__ == "__main__":
    main()
