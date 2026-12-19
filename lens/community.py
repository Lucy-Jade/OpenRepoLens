"""以末版模块为固定观察对象，统计署名之间的共同修改范围。"""

from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date
from itertools import combinations


@dataclass
class Activity:
    commits: Counter = field(default_factory=Counter)
    paths: dict = field(default_factory=lambda: defaultdict(Counter))
    # 行为周一到周日，列为 1 到 12 月。跨年时按自然月累计。
    calendar: list = field(default_factory=lambda: [[0] * 12 for _ in range(7)])

    def ranked(self):
        """同一提交只记一次，同次数按署名的 Unicode 顺序排列。"""
        return sorted(self.commits, key=lambda a: (-self.commits[a], a))

    def network(self, limit=8, minimum=1):
        """取最活跃的作者两两求路径交集。每条边保留模块清单便于追溯。"""
        edges = []
        for a, b in combinations(self.ranked()[:limit], 2):
            shared = sorted(self.paths[a].keys() & self.paths[b].keys())
            if shared and len(shared) >= minimum:
                edges.append((a, b, shared))
        return sorted(edges, key=lambda edge: -len(edge[2]))

    def neighbors(self, author):
        """指定署名与所有其他署名的交集，不受网络展示人数限制。"""
        rows = []
        own = self.paths.get(author, {})
        for name in self.ranked():
            shared = sorted(own.keys() & self.paths[name].keys())
            if name != author and shared:
                rows.append((name, shared))
        return sorted(rows, key=lambda pair: -len(pair[1]))


def aggregate(data, years=None):
    """UTC 年份闭区间。删除、添加同一逻辑模块时只计一次触及。"""
    current = {m["path"].removeprefix("src/") for m in data["modules"]}
    activity = Activity()
    for row in data["commits"]:
        if row["merge"]:
            continue
        when = date.fromisoformat(row["date"])
        if years and not years[0] <= when.year <= years[1]:
            continue
        touched = {p.removeprefix("src/") for p in row["files"]} & current
        if touched:
            author = row["author"]
            activity.commits[author] += 1
            activity.paths[author].update(touched)
            activity.calendar[when.weekday()][when.month - 1] += 1
    return activity
