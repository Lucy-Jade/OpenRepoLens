"""Rebuild the report figures from data/results.json. Requires matplotlib."""
from pathlib import Path
import json
from collections import Counter
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

ROOT = Path(__file__).parent
OUT = ROOT / "figures"
OUT.mkdir(exist_ok=True)
data = json.loads((ROOT / "data/results.json").read_text("utf8"))
cs, vs, ms, fs = [data[k] for k in ("commits", "versions", "modules", "functions")]
ink, teal, orange, blue = "#203A43", "#00766B", "#BD5426", "#376494"
plt.rcParams.update({"font.family": ["Microsoft YaHei", "Noto Sans CJK SC", "DejaVu Sans"],
                     "axes.unicode_minus": False, "font.size": 11,
                     "text.color": ink, "axes.labelcolor": ink,
                     "xtick.color": ink, "ytick.color": ink})
from matplotlib import font_manager
for font in ("Microsoft YaHei", "Noto Sans CJK SC", "SimHei", "PingFang SC"):
    if font in font_manager.get_font_names():
        plt.rcParams["font.family"] = font
        break


def start(height=3.55):
    fig, ax = plt.subplots(figsize=(9, height), layout="constrained")
    ax.spines[:].set_visible(False)
    ax.tick_params(length=0, pad=6)
    ax.set_axisbelow(True)
    ax.grid(axis="y", color="#DCE6E6", lw=.8)
    return fig, ax


def finish(name):
    plt.savefig(OUT / (name+".png"), dpi=210, facecolor="white")
    plt.close()


def trend(keys, labels, name, unit):
    fig, ax = start()
    x = np.arange(len(vs))
    for k, label, color, marker in zip(keys, labels, [teal, orange], ["o", "s"]):
        vals = [v[k] for v in vs]
        ax.plot(x, vals, lw=2.4, marker=marker, color=color, label=label,
                linestyle="--" if marker == "s" else "-",
                markerfacecolor="white" if marker == "s" else color)
        if vals[-1] is not None:
            ax.annotate(f"{vals[-1]:,}", (x[-1], vals[-1]), xytext=(8, -4),
                        textcoords="offset points", color=color)
    ax.set_ylabel(unit)
    ax.set_xticks(x, [v["tag"].lstrip("v") for v in vs], rotation=28, ha="right")
    ax.set_xlim(-.3, len(vs)+.5)
    ax.margins(y=.12)
    ax.legend(loc="lower left", bbox_to_anchor=(0, 1), ncol=2, frameon=False)
    finish(name)


def hbars(pairs, name, unit, color=teal):
    fig, ax = start(3.8)
    ax.grid(False)
    pairs = list(reversed(pairs))
    bars = ax.barh([p[0] for p in pairs], [p[1] for p in pairs], height=.6, color=color)
    ax.bar_label(bars, padding=6)
    ax.set_xlim(0, max(p[1] for p in pairs)*1.16)
    ax.set_xlabel(unit)
    finish(name)


years = sorted(set(c["date"][:4] for c in cs))
x = np.arange(len(years))
annual = [[r for r in cs if r["date"][:4] == y] for y in years]
fig, ax = start()
merges = [sum(r["merge"] for r in rows) for rows in annual]
rest = [len(rows)-m for rows, m in zip(annual, merges)]
ax.bar(x, rest, color=teal, label="非合并")
top = ax.bar(x, merges, bottom=rest, color="#88BEB6", label="合并")
ax.bar_label(top, padding=3, fontsize=9)
ax.set_xticks(x, years, rotation=35)
ax.set_ylabel("提交次数")
ax.legend(frameon=False, ncol=2)
ax.margins(y=.15)
finish("annual")
fig, ax = start()
for key, color, sign, label in [("added", teal, 1, "新增"), ("deleted", orange, -1, "删除")]:
    ax.bar(x, [sign*sum(c[key] for c in rows) for rows in annual], color=color, label=label)
ax.set_xticks(x, years, rotation=35)
ax.set_ylabel("行数（删除以负值展示）")
ax.legend(frameon=False, ncol=2)
finish("churn")
hbars(Counter(c["kind"] for c in cs).most_common(), "kinds", "提交次数", blue)
a = Counter(c["author"] for c in cs)
hbars(a.most_common(8), "authors", "按署名统计的提交次数")
fig, ax = start()
cum = np.array([0, *np.cumsum(sorted(a.values()))]) / len(cs)
ax.plot([0, 1], [0, 1], color="#92A2A3", ls="--", label="均匀分布")
ax.plot(np.linspace(0, 1, len(cum)), cum, color=teal, lw=2.7, label="实际分布")
for axis in (ax.xaxis, ax.yaxis):
    axis.set_major_formatter(matplotlib.ticker.PercentFormatter(1))
ax.set_xlabel("累计署名比例（按提交次数升序）")
ax.set_ylabel("累计提交比例")
ax.legend(frameon=False)
finish("lorenz")
trend(["loc", "test_loc"], ["包源码", "测试目录"], "scale", "物理行数")
trend(["functions", "tests"], ["包内函数定义", "测试函数定义"], "definitions", "定义数量")
trend(["mean_cc", "adjusted_cc"], ["全部函数定义", "排除 @overload 声明"], "overload", "平均圈复杂度")
trend(["high_pct"], ["圈复杂度至少为 10 的函数"], "high", "占比（%）")
hbars(sorted([(m["path"].split("/")[-1], m["changes"]) for m in ms],
             key=lambda p:-p[1])[:8], "modules", "触及文件的非合并提交次数")
fig, ax = start(4.3)
for m in ms:
    if m["functions"]:
        xx, yy = m["changes"], m["mean_cc"]
        ax.scatter(xx, yy, s=40+m["loc"]*.21, c=teal, alpha=.72, edgecolor="white")
        short = m["path"].split("/")[-1]
        if short in ("utils.py","sessions.py","models.py","api.py","cookies.py","auth.py","adapters.py","help.py"):
            ax.annotate(short, (xx, yy), xytext=(-12 if xx > 490 else 7, 7),
                        ha="right" if xx>490 else "left", textcoords="offset points")
ax.set_xlabel("累计修改次数")
ax.set_ylabel("模块平均圈复杂度")
ax.margins(y=.16, x=.05)
finish("scatter")
fig, ax = start(3.1)
bins = [(1,1), (2,4), (5,9), (10,19), (20,float("inf"))]
values = [sum(a<=f["complexity"]<=b for f in fs) for a,b in bins]
bars = ax.bar(["1","2–4","5–9","10–19","≥20"], values, color=[teal]*3+[orange]*2, width=.55)
ax.bar_label(bars, padding=4)
ax.margins(y=.15)
ax.set_xlabel("圈复杂度区间")
ax.set_ylabel("函数定义数")
finish("distribution")
print("Gini", 1-sum(cum[1:]+cum[:-1])/len(a), "one", list(a.values()).count(1), "bins",values)
print("total",len(list(OUT.glob("*.png"))))
