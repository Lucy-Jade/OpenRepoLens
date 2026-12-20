"""Shared rules for time-aligned comparisons, test co-edits and sensitivity checks."""
from collections import Counter
from statistics import mean
from .analysis import spearman


def package_path(path, package, discover=False):
    if is_test(path,discover):
        return None
    if package==".":
        return path if "/" not in path and path.endswith(".py") else None
    if path.startswith("src/" + package + "/"):
        path = path[4:]
    return path if path.startswith(package + "/") and path.endswith(".py") else None


def is_test(path, discover=False):
    if discover:
        parts = path.split("/")
        if {"examples","docs","vendor","third_party"} & set(parts):
            return False
        if parts[-1].startswith("test_") or parts[-1].endswith("_test.py") or {"tests","test"} & set(parts[:-1]):
            return path.endswith(".py")
    return path.endswith(".py") and (path.startswith(("tests/", "test/"))
                                     or path in {"test.py", "tests.py"})


def activity(data, first, last):
    """Keep the denominator (non-merge commits touching Python package files) explicit."""
    if first > last:
        raise ValueError("起始年份晚于结束年份")
    result = []
    for row in data["commits"]:
        year = int(row["date"][:4])
        if row["merge"] or not first <= year <= last:
            continue
        modules = sorted({p for path in row["files"]
                          if (p := package_path(path, data["package"],data.get("discovered",False)))})
        tests = sorted(p for p in row["files"] if is_test(p,data.get("discovered",False)))
        result.append(dict(year=year, date=row["date"], sha=row["sha"], author=row["author"],
                           kind=row["kind"], modules=modules, tests=tests))
    return result


def summary(rows):
    pkg = [r for r in rows if r["modules"]]
    both = sum(bool(r["tests"]) for r in pkg)
    return dict(commits=len(rows), authors=len({r["author"] for r in rows}),
                active_days=len({r["date"] for r in rows}), source=len(pkg), both=both,
                tests_only=sum(bool(r["tests"]) and not r["modules"] for r in rows),
                pct=round(100 * both/len(pkg), 2) if pkg else None)


def annual(rows, first, last):
    return [dict(year=y, **summary([r for r in rows if r["year"] == y]))
            for y in range(first, last+1)]


def by_module(rows):
    touches, both = Counter(), Counter()
    for row in rows:
        touches.update(row["modules"])
        if row["tests"]:
            both.update(row["modules"])
    return [dict(path=p, source=n, both=both[p], pct=round(100*both[p]/n, 2))
            for p,n in touches.most_common()]


def full_years(*datasets):
    """Conservative boundary rule: discard the first and last calendar year of each."""
    if not datasets or any(not d["commits"] for d in datasets):
        return []
    years = [[int(c["date"][:4]) for c in d["commits"]] for d in datasets]
    return list(range(max(min(ys)+1 for ys in years), min(max(ys) for ys in years)))


def sensitivity(data, adjusted=False, since=None, min_functions=1):
    """Recompute module means, then omit each module in turn and rerank both variables."""
    counts = Counter()
    for c in data["commits"]:
        if not c["merge"] and (since is None or c["date"] >= since):
            counts.update({p for path in c["files"]
                           if (p := package_path(path, data["package"]))})
    rows = []
    for mod in data["modules"]:
        cc = [f["complexity"] for f in data["functions"]
              if f["path"] == mod["path"] and not (adjusted and f["overload"])]
        if len(cc) < min_functions or not cc:
            continue
        changes = counts[package_path(mod["path"], data["package"])]
        rows.append(dict(path=mod["path"], changes=changes, mean_cc=round(mean(cc), 4),
                         functions=len(cc), loc=mod["loc"]))

    def coefficient(items):
        return spearman([m["changes"] for m in items], [m["mean_cc"] for m in items])

    base = coefficient(rows)
    for i, row in enumerate(rows):
        leave_out = coefficient(rows[:i]+rows[i+1:])
        row["leave_out"] = leave_out
        row["delta"] = (round(leave_out-base, 6)
                        if leave_out is not None and base is not None else None)
    return base, rows
