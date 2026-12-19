"""跨版本比较已命名的函数定义，不需要读取源码或重新运行 Git。"""
from collections import Counter, defaultdict
from statistics import mean


FIELDS = ("complexity", "length", "params", "depth")
PAIRED = {"changed", "stable"}


def key_of(fn):
    """src 布局迁移不改变逻辑键。行号只作定位，不参与匹配。"""
    return fn["path"].removeprefix("src/"), fn["name"]


def index(snapshot):
    groups = defaultdict(list)
    for fn in snapshot["functions"]:
        if not fn.get("overload"):
            groups[key_of(fn)].append(fn)
    return groups


def _row(status, before, after):
    # 无法配对时必须保留缺失值，避免把新增或删除编码成从零开始的变化。
    diff = {k: None for k in FIELDS}
    if status in PAIRED:
        diff = {k: after[0][k] - before[0][k] for k in FIELDS}
        status = "changed" if any(diff.values()) else "stable"
    return dict(status=status, name=(before or after)[0]["name"],
                before=before, after=after, delta=diff)


def compare(start, end):
    """每个非重载定义恰好出现一次。仅两端键都唯一的函数进入配对统计。

    同一路径同名多次定义（例如属性的读写方法）保留所有行号并归入歧义。
    跨路径同名仅在两端全局均唯一时标作疑似迁移，其他多对多候选不猜测。
    函数改名无法识别，会显示为逻辑键的新增与移除。
    """
    left, right = index(start), index(end)
    shared = left.keys() & right.keys()
    rows = []
    for key in sorted(shared):
        a, b = left[key], right[key]
        state = "stable" if len(a) == len(b) == 1 else "ambiguous"
        rows.append(_row(state, a, b))

    def pending(groups):
        by_name = defaultdict(list)
        counts = Counter()
        for key in sorted(groups):
            counts[key[1]] += len(groups[key])
            if key not in shared:
                by_name[key[1]].extend(groups[key])
        return by_name, counts

    old, n_old = pending(left)
    new, n_new = pending(right)
    for name in sorted(old.keys() | new.keys()):
        if old[name] and new[name]:
            state = "moved" if n_old[name] == n_new[name] == 1 else "ambiguous"
            rows.append(_row(state, old[name], new[name]))
        else:
            for key in sorted({key_of(f) for f in old[name] + new[name]}):
                a, b = left.get(key, []), right.get(key, [])
                status = "removed" if a else "added"
                rows.append(_row(status if len(a) + len(b) == 1 else "ambiguous", a, b))
    return rows


def summarize(rows):
    """统计严格配对的方向和均值，空集均值保持为空。"""
    pairs = [r for r in rows if r["status"] in PAIRED]
    cc = [r["delta"]["complexity"] for r in pairs]
    return dict(
        counts=Counter(r["status"] for r in rows), pairs=len(pairs),
        increased=sum(v > 0 for v in cc), decreased=sum(v < 0 for v in cc),
        unchanged=cc.count(0),
        before=mean(r["before"][0]["complexity"] for r in pairs) if pairs else None,
        after=mean(r["after"][0]["complexity"] for r in pairs) if pairs else None,
    )


def trajectory(snapshots, row):
    """仅追踪所选逻辑键。疑似迁移允许两端路径，遇到并存或重名则断线。"""
    keys = {key_of(fn) for fn in row["before"] + row["after"]}
    points = []
    for snap in snapshots:
        candidates = [f for f in snap["functions"]
                      if not f.get("overload") and key_of(f) in keys]
        points.append(dict(tag=snap["tag"], count=len(candidates),
                           fn=candidates[0] if len(candidates) == 1 else None))
    return points
