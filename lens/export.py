"""Portable, script-free reports from one OpenRepoLens snapshot. No third-party imports."""
import argparse
from collections import Counter
import csv
from html import escape
import io
import json
from pathlib import Path
import re
from zipfile import ZipFile, ZIP_DEFLATED


CSS = """
*{box-sizing:border-box}body{font:15px/1.65 'Segoe UI','Microsoft YaHei',sans-serif;
 color:#193b37;background:#e9efeb;margin:0;padding:12px;font-variant-numeric:tabular-nums}
section{background:white;padding:5%;max-width:940px;margin:12px auto 28px;
 border-top:5px solid #08786b;box-shadow:0 8px 24px #143f3512}
header{display:flex;justify-content:space-between;color:#067365;letter-spacing:.08em;
 font-weight:bold;font-size:.83em}h1{line-height:1.25;letter-spacing:-.02em;
 font-size:2em;margin:.6em 0 .3em}h2{font-size:1.18em;margin:1.25em 0 .2em}
p{margin:.45em 0}aside{background:#e8f5f0;padding:.75em 1em;border-left:3px solid #08786b;
 margin:1em 0}footer,small{color:#526b65;font-size:.88em}footer{margin-top:1.2em;
 border-top:1px solid #d5e3db;padding-top:.9em}a{color:#056c60}
b,strong{color:#08786b}strong{font-size:1.5em;display:block}
.stats{display:grid;grid-template-columns:repeat(4,1fr);gap:10px;margin:1.2em 0}
.stats div{border:1px solid #dce6de;border-radius:8px;padding:.6em .85em}
svg{display:block;width:100%;height:auto}text{fill:#47635d;font-size:13px}
table{border-collapse:collapse;width:100%;font-size:.9em;margin:.7em 0}
th,td{border-bottom:1px solid #dce6de;text-align:right;padding:.35em .5em}
th{background:#eaf1ed}td:first-child,th:first-child{text-align:left}
code,h1,td,footer{overflow-wrap:anywhere}
@media screen and (max-width:600px){body{padding:0;font-size:13px}
section{padding:4%}.stats{grid-template-columns:1fr 1fr}.wide{overflow-x:auto}
svg{min-width:590px}table{min-width:540px}}
@page{size:A4;margin:15mm}
@media print{body{background:white;padding:0;font-size:10pt;line-height:1.45;print-color-adjust:exact}
section{margin:0;box-shadow:none;padding:0}section+section{break-before:page}
tr,svg,aside{break-inside:avoid}h2{break-after:avoid;margin-top:.9em}
th,td{padding:.25em .4em}footer{margin-top:.9em}}
"""
JADE = "#08786b"
AMBER = "#c45424"


def _e(value):
    return escape(str(value))


def _chart(labels, series, *, bars=False, zoom=False):
    """A shared coordinate system for annual bars and tag-indexed trajectories."""
    numbers = [v for _, values in series for v in values]
    low = min(numbers) if zoom else 0
    high = max(numbers)
    if low == high:
        low, high = 0, max(high, 1)
    if zoom:
        padding = (high - low) * .1
        low, high = max(0, low - padding), high + padding
    n = len(labels)
    step = 660 / max(n - 1, 1)
    xs = [400] if n == 1 else [70 + i*step for i in range(n)]
    width = min(35, step * .66)
    svg = ['<div class="wide"><svg viewBox="0 0 800 228" role="img">',
           '<title>' + '、'.join(_e(name) for name, _ in series) + '</title>']
    for i in range(5):
        y = 36 + 36*i
        tick = high - (high - low)*i/4
        label = f"{tick:.3f}" if zoom else f"{tick:,.0f}" if high > 5 else f"{tick:.2f}"
        svg.append(f'<path d="M44 {y} H769" stroke="#e0eae4"/>'
                   f'<text x="40" y="{y+4}" text-anchor="end">{label}</text>')
    # Keep x labels legible for long histories or a dense custom selection.
    stride = max(1, (n + (16 if bars else 11)) // (17 if bars else 12))
    for i, (x, label) in enumerate(zip(xs, labels)):
        if i == n-1 or (i % stride == 0 and n-1-i >= stride):
            svg.append(f'<text x="{x:.2f}" y="206" text-anchor="middle">{_e(label)}</text>')
    for j, (name, values) in enumerate(series):
        color = [JADE, AMBER][j]
        x0 = 63 + j*178
        svg.append(f'<circle cx="{x0}" cy="12" r="5" fill="{color}"/>'
                   f'<text x="{x0+12}" y="17">{_e(name)}</text>')
        ys = [180 - 144*(v-low)/(high-low) for v in values]
        if not bars:
            points = " ".join(f"{x:.2f},{y:.2f}" for x, y in zip(xs, ys))
            dash = ' stroke-dasharray="6 4"' if j else ''
            svg.append(f'<polyline fill="none" stroke="{color}" stroke-width="2.7"{dash} points="{points}"/>')
        for x, y, label, value in zip(xs, ys, labels, values):
            title = f"<title>{_e(label)} · {_e(name)}　{_e(value)}</title>"
            if bars:
                svg.append(f'<rect x="{x-width/2:.2f}" y="{y:.2f}" width="{width:.2f}" '
                           f'height="{180-y:.2f}" fill="{color}" rx="2">{title}</rect>')
            else:
                svg.append(f'<circle cx="{x:.2f}" cy="{y:.2f}" r="{4-j}" fill="{color}">{title}</circle>')
    return "".join(svg) + "</svg></div>"


def _table(headers, rows):
    def tr(row, tag):
        return "<tr>" + "".join(f"<{tag}>{_e(v)}</{tag}>" for v in row) + "</tr>"
    return ('<div class="wide"><table><thead>' + tr(headers, "th") + "</thead><tbody>"
            + "".join(tr(row, "td") for row in rows) + "</tbody></table></div>")


def _select(data, start, threshold):
    if not 0 <= start < len(data["versions"]) or threshold < 1:
        raise ValueError("基准版本越界或圈复杂度阈值小于 1")
    versions = data["versions"][start:]
    hits = [f for f in data["functions"] if f["complexity"] >= threshold]
    hits.sort(key=lambda f: (-f["complexity"], f["path"], f["line"]))
    return versions, hits


def render_html(data, start=0, threshold=10):
    """Version range affects trend charts only. Tip and reachable history stay fixed."""
    versions, hits = _select(data, start, threshold)
    first, last = versions[0], versions[-1]
    commits = data["commits"]
    counts = Counter(c["date"][:4] for c in commits)
    years = list(range(int(min(counts)), int(max(counts))+1))
    peak, peak_n = counts.most_common(1)[0]
    authors = Counter(c["author"] for c in commits)
    top_n = (len(authors)+9)//10
    share = sum(n for _, n in authors.most_common(top_n)) / len(commits)
    merges = sum(c["merge"] for c in commits)
    kinds = Counter(c["kind"] for c in commits)
    tags = [v["tag"] for v in versions]
    title = _e(data["project"]) + " 软件演化报告"
    sha = _e(data["sha"])
    tip = _e(data["ref"])
    origin = _e(data["project"])
    if re.fullmatch(r"[\w.-]+/[\w.-]+", data["project"]) and re.fullmatch("[a-f0-9]{40,64}", sha):
        origin = f'<a href="https://github.com/{origin}/tree/{sha}">{origin}</a>'

    def head(i):
        return f'<header><span>OpenRepoLens　/　{_e(data["project"])}</span><span>{tip}　·　0{i} / 03</span></header>'

    def line(a, b, zoom=False):
        return _chart(tags, [(name, [v[key] for v in versions]) for key, name in [a, b]], zoom=zoom)

    version_table = _table(
        ["版本", "源码行", "测试行", "函数", "重载声明", "平均 CC", "排除后 CC"],
        [(v["tag"], f"{v['loc']:,}", f"{v['test_loc']:,}", v["functions"], v["overloads"],
          f"{v['mean_cc']:.3f}", f"{v['adjusted_cc']:.3f}") for v in versions],
    )
    kind_table = _table(["标题分类", "提交次数", "占比"],
                        [(k, f"{n:,}", f"{n/len(commits):.1%}") for k, n in kinds.most_common()])
    module_table = _table(
        ["源码路径", "修改次数", "函数数", "平均 CC", "最高 CC"],
        [(m["path"], m["changes"], m["functions"], f"{m['mean_cc']:.2f}" if m["functions"] else "—",
          m["max_cc"] if m["functions"] else "—")
         for m in sorted(data["modules"], key=lambda m: -m["changes"])[:5]],
    )
    hit_table = _table(
        ["函数名", "文件与起始行", "行数", "深度", "CC"],
        [(f["name"], f"{Path(f['path']).name}:{f['line']}", f["length"], f["depth"],
          f["complexity"]) for f in hits[:8]],
    ) if hits else "<p>末版没有函数达到所选阈值。</p>"
    sample = sum(m["functions"] > 0 for m in data["modules"])
    rho = f"{data['rho']:.3f}" if data["rho"] is not None else "未定义"
    begin, end = min(c["date"] for c in commits), max(c["date"] for c in commits)
    return f"""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>{title}</title>
<style>{CSS}</style></head><body>
<section>{head(1)}<h1>{title}</h1>
<p>从 {begin} 到 {end}，按 UTC 提交日期统计 {tip} 的全部可达历史。</p>
<div class="stats"><div>历史提交<strong>{len(commits):,}</strong></div>
<div>合并提交<strong>{merges:,}</strong></div><div>作者署名<strong>{len(authors):,}</strong></div>
<div>采样版本<strong>{len(tags)}</strong></div></div>
<h2>每年提交次数</h2>
{_chart(years, [("提交次数", [counts[str(y)] for y in years])], bars=True)}
<aside>{peak} 年记录了 <b>{peak_n:,}</b> 次提交，达到样本峰值。首尾年份可能只覆盖部分月份。
提交最多的 {top_n} 个署名（前 10% 向上取整）占全部提交的 <b>{share:.1%}</b>。</aside>
<h2>提交内容分布</h2>{kind_table}
<footer>合并提交单独归类，其余记录按标题关键词首次匹配分类。标题无法代表全部改动。
署名可能重复、同名或包含机器人。提交次数无法衡量开发难度或个人能力。</footer></section>
<section>{head(2)}<h1>源码规模与圈复杂度</h1>
<small>{_e(first['tag'])} 至 {tip} 的 {len(tags)} 个采样版本，横轴按版本等距排列。物理行计入空行和注释。</small>
{line(("loc", "源码行数"), ("test_loc", "测试行数"))}
{line(("mean_cc", "平均 CC · 全部定义"), ("adjusted_cc", "平均 CC · 排除重载声明"), True)}
<aside>相对 {_e(first['tag'])}，末版源码行数变化 <b>{last['loc']-first['loc']:+,}</b> 行。
末版的 {last['functions']} 个函数定义中有 {last['overloads']} 个重载声明。
排除它们后，平均圈复杂度从 <b>{last['mean_cc']:.3f}</b> 变为 <b>{last['adjusted_cc']:.3f}</b>。</aside>
{version_table}
<footer>圈复杂度（CC）以 1 为基数，统计条件、循环、异常分支、布尔短路等决策。
重载声明按装饰器末名 overload 识别。两条曲线重合时仅显示一条轨迹。测试代码行数无法推断覆盖率。</footer></section>
<section>{head(3)}<h1>末版源码复核</h1>
<h2>历史修改次数最多的五个模块</h2>{module_table}
<aside>在 {sample} 个包含命名函数的模块中，历史修改次数与末版平均圈复杂度的 Spearman 秩相关系数
<b>ρ = {rho}</b>。仅分析末版保留的模块，无法由此推断因果关系。</aside>
<p>每次非合并提交中，同一个逻辑路径只计一次。合并 src/ 布局迁移前后的路径，其他重命名不追溯。</p>
<h2>复杂度达到 {threshold} 的函数</h2>
<small>共 {len(hits)} 个，按 CC 降序最多列出 8 个。深度按控制语句块计算。</small>{hit_table}
<p>高复杂度函数适合优先复核。阈值仅用于筛选，无法据此认定存在缺陷。</p>
<h2>数据与方法</h2><p>仓库快照　{origin}　{tip}<br><code>{sha}</code></p>
<p>采集采用 <a href="https://git-scm.com/docs/git-log">Git 日志</a>与版本源码，
静态解析使用 <a href="https://docs.python.org/3/library/ast.html">Python AST</a>。
指标口径见 OpenRepoLens 的 lens/metrics.py 和 lens/analysis.py。</p>
<footer>报告使用本地快照。版本范围只影响第二页的比较，提交历史和末版模块的范围保持不变。
图表已嵌入文件，打开外部参考链接时才需要联网。</footer></section>
</body></html>"""



def _safe(value):
    if isinstance(value, (list, dict)):
        return json.dumps(value, ensure_ascii=False)
    if isinstance(value, str) and re.match(r"^(?:[\s\ufeff]*[=+\-@＝＋－＠]|[\t\r\n])", value):
        return "'" + value
    return value


def csv_zip(data, start=0, threshold=10, details=False):
    """Keep the archive aggregate-only for Git records unless details is enabled."""
    versions, hits = _select(data, start, threshold)
    counts = Counter((c["date"][:7], c["kind"]) for c in data["commits"])
    monthly = [dict(month=m, kind=k, commits=n) for (m, k), n in sorted(counts.items())]
    meta = dict(project=data["project"], sha=data["sha"], ref=data["ref"],
                baseline=versions[0]["tag"], threshold=threshold, rho=data["rho"])
    out = io.BytesIO()
    with ZipFile(out, "w", ZIP_DEFLATED) as z:
        def write(name, rows, columns=None):
            buf = io.StringIO(newline="")
            fields = list(columns or rows[0])
            writer = csv.writer(buf)
            writer.writerow([_safe(c) for c in fields])
            writer.writerows([_safe(row[c]) for c in fields] for row in rows)
            z.writestr(name + ".csv", buf.getvalue().encode("utf-8-sig"))

        write("scope", [meta])
        write("monthly_by_kind", monthly)
        write("versions", versions)
        write("modules", data["modules"])
        fields = ["path", "name", "line", "length", "params", "depth", "complexity", "overload"]
        write("functions", data["functions"], fields)
        write("review", hits, fields)
        if data.get("snapshots"):
            history = (dict(tag=s["tag"], **f) for s in data["snapshots"][start:] for f in s["functions"])
            write("function_history", history, ["tag", *fields])
        if details:
            write("commits", data["commits"])
    return out.getvalue()


def main():
    parser = argparse.ArgumentParser(description="从实验快照导出离线 HTML 报告")
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--baseline", help="版本趋势比较的起始标签")
    parser.add_argument("--threshold", type=int, default=10, help="末版圈复杂度筛选下限")
    args = parser.parse_args()
    try:
        if args.output.suffix.lower() != ".html" or args.source.resolve() == args.output.resolve():
            parser.error("请指定独立的 .html 输出文件")
        data = json.loads(args.source.read_text(encoding="utf-8"))
        tags = [v["tag"] for v in data["versions"]]
        start = tags.index(args.baseline) if args.baseline else 0
        html = render_html(data, start, args.threshold)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(html, encoding="utf-8")
    except (OSError, ValueError, KeyError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
