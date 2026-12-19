"""Reproduce all cross-project exhibits from the two frozen JSON files."""
import json
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
from matplotlib import font_manager
import matplotlib.pyplot as plt
import numpy as np
from lens.study import activity, annual, sensitivity
from lens.lineage import compare, summarize
from lens.community import aggregate


ROOT = Path(__file__).resolve().parent
OUT = ROOT / "figures"
OUT.mkdir(exist_ok=True)
data = [json.loads((ROOT / p).read_text("utf8")) for p in ("data/results.json","data/flask/results.json")]
labels = ["Requests", "Flask"]
colors = ["#027468", "#BA5627"]
for font in ("Microsoft YaHei", "Noto Sans CJK SC", "SimHei", "PingFang SC"):
    if font in font_manager.get_font_names():
        plt.rcParams["font.family"] = font
        break
plt.rcParams.update({"axes.unicode_minus":False, "font.size":11, "text.color":"#203A43",
                     "axes.labelcolor":"#203A43", "ytick.color":"#203A43", "xtick.color":"#203A43"})


def new(unit, h=3.6):
    fig, ax = plt.subplots(figsize=(9,h), layout="constrained")
    ax.spines[:].set_visible(False)
    ax.tick_params(length=0,pad=7)
    ax.set_axisbelow(True)
    ax.grid(axis="y",color="#DCE6E6",lw=.8)
    ax.set_ylabel(unit)
    return ax


def save(ax, name):
    ax.margins(y=.16)
    ax.legend(loc="lower left", bbox_to_anchor=(0,1), ncol=3, frameon=False)
    plt.savefig(OUT/(name+".png"), dpi=210)
    plt.close()


def grouped(names, vals, unit, file):
    ax = new(unit)
    x = np.arange(len(names))
    for i,(label,color) in enumerate(zip(labels,colors)):
        bars = ax.bar(x+(i-.5)*.35,vals[i],.33,label=label,color=color)
        ax.bar_label(bars,padding=4,fontsize=10)
    ax.set_xticks(x,names)
    save(ax,file)


years = range(2020,2026)
series = [annual(activity(d,2020,2025),2020,2025) for d in data]
for key,title in [("commits","非合并提交次数"),("pct","源码与测试同改率（%）")]:
    grouped(years, [[r[key] for r in a] for a in series],title,"time_"+key)

pair = [summarize(compare(d["snapshots"][0], d["snapshots"][-1])) for d in data]
grouped(["复杂度上升","复杂度不变","复杂度下降"],
        [[s[k] for k in ["increased","unchanged","decreased"]] for s in pair],
        "严格配对函数数","pairs")

ax = new("共同修改的署名对数")
for d,label,c in zip(data,labels,colors):
    stats = aggregate(d)
    ax.plot(range(1,16),[len(stats.network(8,i)) for i in range(1,16)],marker="o",label=label,color=c,lw=2)
ax.set_xticks(range(1,16))
ax.set_xlabel("至少共同涉及的模块数")
save(ax,"ties")

ax = new("Spearman ρ")
for i,(d,label,c) in enumerate(zip(data,labels,colors)):
    points=[]
    for adj,since in [(False,None),(True,None),(False,"2020-01-01"),(True,"2020-01-01")]:
        orig, rows = sensitivity(d,adj,since)
        loo=[r["leave_out"] for r in rows]
        points.append((orig,min(loo),max(loo)))
    vals,low,high = np.array(points).T
    ax.errorbar(np.arange(4)+(i-.5)*.15,vals,yerr=[vals-low,high-vals],
                fmt="o",color=c,capsize=7,ms=7,lw=2,label=label)
ax.axhline(0,color="#658280",lw=.9)
ax.set_xticks(range(4),["全历史\n全部定义","全历史\n排除重载","2020 年起\n全部定义","2020 年起\n排除重载"])
save(ax,"sensitivity")

ax = new("平均圈复杂度",3.1)
v = data[0]["versions"]
snap = data[0]["snapshots"]
pair = summarize(compare(snap[-3],snap[-2]))
for vals, label,c,offset in [([v[-3]["mean_cc"],v[-2]["mean_cc"]],"全部定义",colors[1],-.012),
                             ([v[-3]["adjusted_cc"],v[-2]["adjusted_cc"]],"去除重载",colors[0],0),
                             ([pair["before"],pair["after"]],"固定配对","#3F6499",.012)]:
    ax.plot([0,1],vals,marker="o",lw=2.3,label=label,color=c)
    ax.text(1.02,vals[1],f"{vals[1]:.4f}",va="center",color=c)
ax.set_xlim(-.1,1.16)
ax.set_xticks([0,1],[v[-3]["tag"],v[-2]["tag"]])
save(ax,"contrast")
