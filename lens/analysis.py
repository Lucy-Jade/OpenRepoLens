"""Join source snapshots to history by logical package-relative paths."""
from collections import Counter
from math import sqrt
import re
from statistics import mean

from .metrics import analyze

RULES = [
    ("回退", r"revert|rollback"),
    ("修复", r"fix(?:e[ds]|ing)?|bug(?:fix)?|hotfix|resolve[ds]?"),
    ("测试", r"tests?|testing|pytest|coverage"),
    ("文档", r"docs?|documentation|readme|typos?|changelog"),
    ("重构", r"refactor(?:ing|ed)?|cleanup|simplify"),
    ("功能", r"feat|features?|add(?:s|ed|ing)?|support"),
    ("维护", r"chore|bump|release|ci|dependencies|build|update[ds]?"),
]


def classify(subject, merge=False):
    """First matching English keyword wins; this is not a bug detector."""
    if merge:
        return "合并"
    for label, expression in RULES:
        if re.search(r"\b(?:" + expression + r")\b", subject, re.I):
            return label
    return "其他"


def ranks(values):
    """Average ranks (one-based) for ties."""
    ordered = sorted(range(len(values)), key=values.__getitem__)
    result = [0.] * len(values)
    i = 0
    while i < len(values):
        j = i + 1
        while j < len(values) and values[ordered[j]] == values[ordered[i]]:
            j += 1
        for idx in ordered[i:j]:
            result[idx] = (i + 1 + j) / 2
        i = j
    return result


def spearman(xs, ys):
    if len(xs) != len(ys):
        raise ValueError("两组样本数量不同")
    center = (len(xs) + 1) / 2
    a, b = ([v - center for v in ranks(seq)] for seq in (xs, ys))
    scale = sqrt(sum(v*v for v in a) * sum(v*v for v in b))
    return round(sum(i*j for i, j in zip(a, b)) / scale, 6) if scale else None


def changes_by_path(rows, package):
    counts = Counter()
    for row in rows:
        if not row["merge"]:
            # A src layout migration may touch both names in one commit.
            counts.update({p[4:] if p.startswith(f"src/{package}/") else p
                           for p in row["files"]})
    return counts


def measure(sources, package, counts, discover=False):
    from .study import is_test, package_path
    modules, functions = [], []
    test_loc = tests = 0
    for path, source in sorted(sources.items()):
        logical = path[4:] if path.startswith(f"src/{package}/") else path
        if is_test(path, discover):
            test = analyze(path, source)
            test_loc += test["loc"]
            tests += test["tests"]
        elif package_path(path,package,discover):
            info = analyze(path, source)
            functions.extend(dict(f, path=path) for f in info["functions"])
            cc = [f["complexity"] for f in info["functions"]]
            modules.append(dict(path=path, loc=info["loc"], classes=info["classes"],
                                functions=len(cc), imports=info["imports"],
                                mean_cc=round(mean(cc), 4) if cc else 0,
                                max_cc=max(cc, default=0), changes=counts.get(logical, 0)))
    if not modules:
        raise ValueError(f"未找到 {package}/ 或 src/{package}/ 下的 Python 模块")
    cc = [f["complexity"] for f in functions]
    high = sum(c >= 10 for c in cc)
    adjusted = [f["complexity"] for f in functions if not f["overload"]]
    summary = dict(loc=sum(m["loc"] for m in modules), tests=tests, test_loc=test_loc,
                   classes=sum(m["classes"] for m in modules), functions=len(cc),
                   mean_cc=round(mean(cc), 4) if cc else 0, max_cc=max(cc, default=0),
                   high=high, high_pct=round(100*high/len(cc), 3) if cc else 0,
                   overloads=len(cc) - len(adjusted),
                   adjusted_cc=round(mean(adjusted), 4) if adjusted else None,
                   files=len(modules))
    return summary, modules, functions


def correlate(modules):
    """Exclude files without functions, whose mean complexity is undefined."""
    sample = [m for m in modules if m["functions"]]
    return spearman([m["changes"] for m in sample], [m["mean_cc"] for m in sample])
