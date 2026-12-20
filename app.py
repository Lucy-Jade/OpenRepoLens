"""OpenRepoLens dashboard. Runs entirely from the local experiment snapshot."""
import json
from html import escape
from pathlib import Path

import graphviz
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st
import community_view
import lineage_view
import report_view
import study_view
import projects_view


RESULT = Path(__file__).parent / "data" / "results.json"
JADE, ORANGE, INK = "#08786B", "#CF642C", "#173733"
COLORS = [JADE, ORANGE, "#5275A3", "#64ACA1", "#AE82AE", "#D3B25B", "#708576", "#EA9C88", "#495E77"]
PAGES = ("项目概览", "提交历史", "开发者贡献", "版本演化", "函数复杂度", "模块依赖",
         "共同修改网络", "函数演化", "源码与测试", "相关性复核", "跨项目对比", "报告中心", "项目管理")

st.set_page_config(page_title="OpenRepoLens · 软件演化分析", page_icon="🔎", layout="wide")
st.html("""
<style>
.stApp, .stApp button, .stApp input, .stApp textarea, .stApp h1, .stApp h2, .stApp h3 {
    font-family: "Segoe UI","Microsoft YaHei","PingFang SC",sans-serif;
}
.stMainBlockContainer { padding-top: 3.7rem; max-width: 1480px; }
/* The whole right end of a selectbox is one target, including the SVG paths. */
.stSelectbox button[aria-haspopup="listbox"] { min-width: 2.5rem; padding-inline: .5rem; }
.stSelectbox button[aria-haspopup="listbox"] svg { pointer-events: none; }
.st-key-repo input:not(:focus) { text-overflow: ellipsis; }
.stApp h1 { font-size: 2rem; letter-spacing: .01em; padding: 0 0 .25rem; }
.stApp h3 { font-size: 1.10rem; padding: .18rem 0 .12rem; }
[data-testid="stSidebar"] [role="radiogroup"] { gap: .10rem; }
[data-testid="stSidebarUserContent"] { padding-top: 2.4rem; }
[data-testid="stSidebar"] [role="radiogroup"] label {
    padding: .31rem .8rem; border-radius:.62rem; margin:0;
}
[data-testid="stSidebar"] [role="radiogroup"] label:has([aria-checked="true"]),
[data-testid="stSidebar"] [role="radiogroup"] label:has(input:checked) {
    background:#D3E9E1; color:#066155;
}
[data-testid="stMetric"], [data-testid="stVerticalBlockBorderWrapper"] {
    background:#fff; border-radius:.75rem;
}
[data-testid="stMetric"] { border:1px solid #DCE5DE; padding:.84rem 1rem; }
[data-testid="stMetricValue"] { font-size:1.68rem; font-weight:650; color:#07675D; }
.brand { font-size:1.36rem; font-weight:750; margin-bottom:.55rem; }
.brand i { display:inline-block; padding:.16rem .49rem; background:#08786B;
           color:white; border-radius:.55rem; margin-right:.45rem; font-style:normal; }
.eyebrow { font-size:.78rem; font-weight:700; letter-spacing:.075em; color:#08786B; }
.note { background:#E6F2EC; padding:.88rem 1.1rem; border-radius:.65rem;
        color:#20544D; font-size:.95rem; line-height:1.7; }
</style>
""")


@st.cache_data(show_spinner=False)
def load_snapshot(path, timestamp):
    """Changing the experiment output invalidates the cached snapshot."""
    with path.open(encoding="utf-8") as source:
        return json.load(source)


def metrics(*pairs):
    for column, (label, value) in zip(st.columns(len(pairs)), pairs):
        column.metric(label, f"{value:,}" if isinstance(value, int) else str(value))


def note(message):
    st.html(f'<div class="note">{escape(message)}</div>')


def plot(fig, height=290, legend=False):
    donut = fig.data[0].type == "pie"
    fig.update_layout(
        template="plotly_white", height=height, showlegend=legend,
        font=dict(family="Segoe UI, Microsoft YaHei, sans-serif", size=12, color=INK),
        margin=dict(l=4, r=12, t=16, b=6),
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        legend=(dict(orientation="v", x=1, y=.5, yanchor="middle") if donut else
                dict(orientation="h", x=0, y=-.17, title_text="")),
        hoverlabel=dict(bgcolor="white", font_size=13),
    )
    fig.update_xaxes(automargin=True, showgrid=False, zeroline=False)
    fig.update_yaxes(automargin=True, gridcolor="#E6ECE9", zeroline=False)
    series = "、".join(str(t.name) for t in fig.data if t.name)
    st.plotly_chart(fig, theme=None, config={"displaylogo": False, "scrollZoom": False},
                    alt=f"{st.session_state.get('page','项目')}，{series or '当前筛选范围的统计分布'}")


def table(frame, filename):
    st.dataframe(frame, hide_index=True, width="stretch", height=min(395, len(frame) * 35 + 39),
                 alt=f"共 {len(frame)} 条记录，包含{'、'.join(map(str,frame.columns[:4]))}等字段")
    # Protect untrusted Git text from formula interpretation in spreadsheet software.
    safe = frame.copy()
    for col in safe.select_dtypes(include=["object", "string"]):
        safe[col] = safe[col].astype("string").str.replace(
            r"^(\s*[=@+\-]|\t|\r|\n)", r"'\1", regex=True
        )
    st.download_button(
        "导出表格 CSV", safe.to_csv(index=False).encode("utf-8-sig"),
        file_name=f"{filename}.csv", mime="text/csv", icon=":material/download:",
    )


def history_chart(commits):
    monthly = commits.groupby(commits.date.str[:7]).size()
    months = pd.period_range(monthly.index.min(), monthly.index.max(), freq="M").astype(str)
    monthly = monthly.reindex(months, fill_value=0)
    fig = go.Figure(go.Scatter(
        x=monthly.index + "-01", y=monthly, mode="lines" if len(monthly) > 1 else "markers",
        line=dict(color=JADE, width=2), fill="tozeroy", fillcolor="rgba(8,120,107,.12)",
        hovertemplate="%{x|%Y-%m}　%{y:,} 次提交<extra></extra>",
    ))
    fig.update_xaxes(type="date", tickformat="%Y-%m" if len(monthly) < 36 else "%Y",
                     dtick="M1" if len(monthly) <= 10 else None)
    fig.update_yaxes(rangemode="tozero")
    plot(fig, 235)
    st.caption(f"提交最多的月份为 {monthly.idxmax()}，共 {monthly.max():,} 次。按 UTC 提交日期统计，空月份补零。")


def bars(series, unit, color=JADE, limit=10):
    values = series.nlargest(limit).sort_values()
    fig = go.Figure(go.Bar(
        x=values, y=values.index, orientation="h", marker_color=color,
        text=values, textposition="outside", cliponaxis=False,
        hovertemplate="%{y}　%{x:,} " + unit + "<extra></extra>",
    ))
    fig.update_xaxes(range=[0, max(values.max() * 1.22, 1)], visible=False)
    fig.update_yaxes(type="category", showgrid=False)
    plot(fig, max(165, len(values) * 30))


def format_cc(value):
    return "无有效样本" if pd.isna(value) else f"{value:.3f}"


def overview(commits, versions, modules):
    last = versions.iloc[-1]
    metrics(("历史提交", len(commits)), ("作者署名", commits.author.nunique()),
            ("版本快照", len(versions)), ("末版源码行数", int(last["loc"])))
    with st.container(border=True):
        st.subheader("每月提交次数")
        history_chart(commits)
    if last.overloads:
        note(f"{last.tag} 有 {int(last.overloads)} 个重载声明。排除这些声明后，平均圈复杂度从"
             f" {last.mean_cc:.3f} 变为 {format_cc(last.adjusted_cc)}。可在「版本演化」中对照两种口径。")
    left, right = st.columns([1.2, 1])
    with left.container(border=True):
        st.subheader("历史修改次数最多的模块")
        bars(modules.set_index("path").changes, "次修改", limit=7)
        st.caption("仅列出末版仍存在的源码模块，排除合并提交。")
    with right.container(border=True):
        st.subheader("提交类型构成")
        counts = commits.kind.value_counts()
        fig = go.Figure(go.Pie(
            labels=counts.index, values=counts, hole=.68, marker_colors=COLORS,
            textinfo="none", hovertemplate="%{label}　%{value:,} 次 · %{percent}<extra></extra>",
        ))
        fig.add_annotation(text=f"{len(commits):,}", font_size=21, showarrow=False)
        plot(fig, 210, legend=True)
        st.caption("按提交标题和合并标记分类。标题未必能反映全部修改内容。")


def history(commits):
    a, b, c = st.columns([1.25, 1, 1])
    dates = pd.to_datetime(commits.date).dt.date
    bounds = a.date_input("提交日期（UTC）", (dates.min(), dates.max()),
                          min_value=dates.min(), max_value=dates.max())
    kinds = b.multiselect("提交类型", sorted(commits.kind.unique()), placeholder="全部类型")
    query = c.text_input("检索记录", placeholder="作者、标题或提交哈希").strip()
    if len(bounds) != 2:
        st.info("请选择起止日期。")
        return
    result = commits[dates.between(*bounds)]
    if kinds:
        result = result[result.kind.isin(kinds)]
    if query:
        matches = lambda s: s.str.contains(query, case=False, regex=False, na=False)
        result = result[matches(result.author) | matches(result.subject) | matches(result.sha)]
    if result.empty:
        st.info("这个范围没有匹配的提交，请调整日期、类型或关键词。")
        return
    metrics(("筛选后提交", len(result)), ("合并提交", int(result["merge"].sum())),
            ("新增行", int(result.added.sum())), ("删除行", int(result.deleted.sum())))
    with st.container(border=True):
        st.subheader("筛选后的活跃度")
        history_chart(result)
    with st.container(border=True):
        st.subheader("逐年代码增删")
        changes = result.groupby(result.date.str[:4])[["added", "deleted"]].sum()
        fig = go.Figure()
        for col, name, color in (("added", "新增", JADE), ("deleted", "删除", ORANGE)):
            fig.add_bar(x=changes.index, y=changes[col], name=name, marker_color=color)
        fig.update_xaxes(type="category")
        plot(fig, legend=True)
        st.caption("增删行数覆盖整个仓库。合并提交不重复累计差异，二进制文件不计行数。")
    st.subheader("提交明细")
    details = result.sort_values("date", ascending=False).copy()
    details["paths"] = details.files.map(lambda items: "\n".join(items))
    columns = dict(date="日期", author="作者", kind="类型", subject="标题", added="新增",
                   deleted="删除", sha="提交哈希", paths="变更路径")
    table(details[list(columns)].rename(columns=columns), "commits")


def authors(commits):
    stats = commits.groupby("author").agg(
        提交次数=("sha", "size"), 首次提交=("date", "min"), 最近提交=("date", "max"),
        新增行=("added", "sum"), 删除行=("deleted", "sum"),
    ).sort_values("提交次数", ascending=False)
    counts = stats["提交次数"]
    n = len(counts)
    top = (n + 9) // 10
    share = counts.iloc[:top].sum() / len(commits)
    y = [0.0, *(counts[::-1].cumsum() / len(commits))]
    gini = 1 - sum(a + b for a, b in zip(y, y[1:])) / n
    metrics(("作者署名", n), ("仅提交一次", int((counts == 1).sum())),
            ("前 10% 提交占比", f"{share:.1%}"), ("基尼系数", f"{gini:.3f}"))
    note(f"提交次数最多的 {top} 个署名（前 10% 向上取整）贡献了 {share:.1%} 的提交。"
         "署名可能包含机器人、别名或同名作者。提交数量无法衡量工作难度。")
    left, right = st.columns(2)
    with left.container(border=True):
        st.subheader("提交次数排名")
        bars(counts, "次提交")
    with right.container(border=True):
        st.subheader("洛伦兹曲线")
        fig = go.Figure(go.Scatter(x=[0, 1], y=[0, 1], mode="lines", line=dict(color="#B7C5BD", dash="dot")))
        fig.add_scatter(x=[i/n for i in range(n+1)], y=y, mode="lines", line_color=ORANGE,
                        hovertemplate="累计署名 %{x:.1%}<br>累计提交 %{y:.1%}<extra></extra>")
        fig.update_xaxes(tickformat=".0%", title="按提交次数升序排列的累计作者占比")
        fig.update_yaxes(tickformat=".0%", title="累计提交占比")
        plot(fig, 300)
    with st.container(border=True):
        st.subheader("每年首次出现的署名")
        yearly = stats["首次提交"].str[:4].value_counts().sort_index()
        plot(go.Figure(go.Bar(x=yearly.index, y=yearly, marker_color=JADE)).update_xaxes(type="category"), 205)
    st.subheader("作者明细")
    table(stats.rename_axis("作者").reset_index(), "authors")


def trend(versions, pairs, height=240):
    fig = go.Figure()
    for (col, name), color in zip(pairs, COLORS):
        fig.add_scatter(x=versions.tag, y=versions[col], mode="lines+markers",
                        name=name, line=dict(color=color, width=2.4), marker_size=7)
    fig.update_xaxes(type="category", tickangle=-26)
    # Zoom to the observed range to distinguish the two nearly overlapping lines.
    if pairs[0][0] != "mean_cc":
        fig.update_yaxes(rangemode="tozero")
    fig.update_layout(hovermode="x unified")
    plot(fig, height, legend=len(pairs) > 1)


def evolution(versions):
    options = versions.tag.tolist()
    a, b = st.columns(2)
    ref = a.selectbox("基准版本", options)
    tag = b.selectbox("对比版本", options, index=len(options)-1)
    indexed = versions.set_index("tag")
    for col, (key, name) in zip(st.columns(4), [
        ("loc", "源码行数"), ("test_loc", "测试行数"),
        ("functions", "函数总数"), ("tests", "测试函数数"),
    ]):
        start, end = int(indexed.at[ref, key]), int(indexed.at[tag, key])
        col.metric(name, f"{end:,}", f"{end-start:+,}", delta_color="off")
    st.caption("上方显示对比版本的数值和相对基准版本的增减量。下方趋势图按版本采样顺序等距排列。")
    with st.container(border=True):
        st.subheader("源码与测试规模（物理行）")
        trend(versions, [("loc", "包源码"), ("test_loc", "测试代码")], 280)
    a, b = st.columns(2)
    with a.container(border=True):
        st.subheader("每个函数的平均圈复杂度")
        trend(versions, [("mean_cc", "全部定义"), ("adjusted_cc", "排除重载声明")], 275)
    with b.container(border=True):
        st.subheader("高复杂度函数占比（CC ≥ 10，%）")
        trend(versions, [("high_pct", "高复杂度占比")], 275)
    row = indexed.loc[tag]
    note(f"{tag} 中，{int(row.overloads)} 个函数定义使用了末名为 overload 的装饰器。"
         f"全部定义的平均圈复杂度为 {row.mean_cc:.3f}，排除重载声明后为 {format_cc(row.adjusted_cc)}。"
         "对比两条曲线，可以检查均值变化在多大程度上受重载声明影响。")
    st.subheader("全部版本快照")
    columns = dict(tag="版本", date="日期", files="模块", loc="源码行", test_loc="测试行",
                   tests="测试函数", classes="类", functions="函数", mean_cc="平均 CC",
                   overloads="重载声明", adjusted_cc="排除重载后平均 CC", max_cc="最高 CC",
                   high_pct="高复杂度占比（%）", sha="提交哈希")
    table(versions[list(columns)].rename(columns=columns), "versions")
    st.caption("测试函数按名称静态识别，数量不代表实际运行的用例数。测试行数也不代表测试覆盖率。")


def quality(modules, functions, rho):
    if functions.empty:
        st.info("此版本没有可分析的函数。")
        return
    sample = modules[modules.functions > 0]
    cc = functions.complexity
    metrics(("函数总数", len(cc)), ("平均 CC", f"{cc.mean():.2f}"),
            ("最高 CC", int(cc.max())), ("CC ≥ 10", int((cc >= 10).sum())))
    with st.container(border=True):
        st.subheader("修改频率与函数复杂度")
        desc = f"Spearman ρ = {rho:.3f}" if rho is not None else "样本不足或存在常量序列，无法计算秩相关"
        st.caption(f"{desc}　·　{len(sample)} 个含函数的模块　·　圆越大表示源码行数越多")
        fig = px.scatter(
            sample, x="changes", y="mean_cc", size="loc", size_max=44,
            color_discrete_sequence=[JADE], hover_name="path", hover_data=["functions", "max_cc"],
            labels=dict(changes="非合并提交中的修改次数", mean_cc="平均圈复杂度",
                        functions="函数数", max_cc="最高 CC", loc="源码行数"),
        )
        plot(fig, 305)
        st.caption("只统计末版含函数的源码模块。合并 src/ 路径迁移前后的记录，其他重命名不追溯。相关性不能证明因果关系。")
    with st.container(border=True):
        st.subheader("圈复杂度分布")
        bins = pd.cut(cc, [0, 1, 4, 9, 19, float("inf")], labels=["1", "2–4", "5–9", "10–19", "20 以上"])
        freqs = bins.value_counts(sort=False)
        fig = go.Figure(go.Bar(x=freqs.index.tolist(), y=freqs, text=freqs,
                               marker_color=[JADE]*3 + [ORANGE]*2))
        fig.update_xaxes(type="category", title="圈复杂度区间")
        fig.update_yaxes(title="函数数")
        plot(fig, 215)
    st.subheader("定位函数")
    a, b = st.columns(2)
    path = a.selectbox("源码文件", ["全部文件", *sorted(functions.path.unique())])
    rule = b.selectbox("检查规则", ["全部函数", "复杂度 ≥ 10", "长度 > 50 行", "参数 > 5 个",
                                "嵌套深度 ≥ 4", "重载声明"])
    subset = functions if path == "全部文件" else functions[functions.path == path]
    masks = {
        "复杂度 ≥ 10": subset.complexity >= 10, "长度 > 50 行": subset.length > 50,
        "参数 > 5 个": subset.params > 5, "嵌套深度 ≥ 4": subset.depth >= 4, "重载声明": subset.overload,
    }
    if rule in masks:
        subset = subset[masks[rule]]
    columns = dict(name="函数", path="文件", line="起始行", complexity="圈复杂度",
                   length="长度", depth="深度", params="参数数", overload="重载声明")
    st.caption(f"匹配 {len(subset)} 个函数。阈值用于辅助阅读，命中不等于存在缺陷。")
    table(subset.sort_values("complexity", ascending=False)[list(columns)].rename(columns=columns), "functions")


def internal_imports(modules):
    """Resolve exact module-level targets only, without importing the analyzed code."""
    names = {}
    for path in modules.path:
        name = path.removeprefix("src/").removesuffix(".py").replace("/", ".")
        names[name.removesuffix(".__init__")] = path
    edges = set()
    for module, path in names.items():
        package = module if path.endswith("/__init__.py") else module.rpartition(".")[0]
        for imp in modules.loc[modules.path == path, "imports"].iloc[0]:
            tail = imp.lstrip(".")
            level = len(imp) - len(tail)
            if level:
                parts = package.split(".")
                if level > len(parts):
                    continue
                imp = ".".join(parts[:len(parts)-level+1] + [tail])
            if imp in names and names[imp] != path:
                edges.add((path, names[imp]))
    return sorted(edges)


def dependencies(modules):
    edges = internal_imports(modules)
    paths = sorted(modules.path)
    stats = modules.copy()
    stats["outgoing"] = stats.path.map(lambda p: sum(src == p for src, _ in edges))
    stats["incoming"] = stats.path.map(lambda p: sum(dst == p for _, dst in edges))
    default = stats.loc[stats.outgoing.idxmax(), "path"]
    selected = st.selectbox("查看模块的一阶依赖", paths, index=paths.index(default))
    targets = [b for a, b in edges if a == selected]
    sources = [a for a, b in edges if b == selected]
    metrics(("源码模块", len(paths)), ("全包内部依赖边", len(edges)),
            ("所选模块导入", len(targets)), ("导入所选模块", len(sources)))
    with st.container(border=True):
        st.subheader("模块之间的直接导入")
        st.caption("箭头从导入方指向被导入方。深绿表示当前模块，橙色表示它导入的模块。")
        if targets or sources:
            graph = graphviz.Digraph(graph_attr={"rankdir": "LR", "bgcolor": "transparent"})
            graph.attr("node", shape="box", style="rounded,filled", fontname="Arial", fontsize="12")
            for p in sorted({selected, *sources, *targets}):
                fill = JADE if p == selected else ("#FFEAD9" if p in targets else "#DCEDE8")
                graph.node(p, label=p.removeprefix("src/"), fillcolor=fill, color=fill,
                           fontcolor="white" if p == selected else INK)
            for src, dst in edges:
                if selected in (src, dst):
                    graph.edge(src, dst, color="#78998F", arrowsize=".7")
            st.graphviz_chart(graph, width="stretch", alt=f"{selected} 导入 {len(targets)} 个模块，被 {len(sources)} 个模块导入")
        else:
            st.info("没有识别出该模块的包内直接依赖。")
    note("依据 AST 中的导入语句匹配包内模块，同向边去重。条件分支中的导入也计入。"
         "动态导入、重导出及部分包级别名可能无法识别。")
    st.subheader("模块清单")
    stats["imports"] = stats.imports.map(", ".join)
    columns = dict(path="路径", outgoing="导入模块", incoming="被导入次数", changes="修改次数",
                   loc="源码行", functions="函数", classes="类", mean_cc="平均 CC", max_cc="最高 CC",
                   imports="全部静态导入目标")
    table(stats.sort_values("incoming", ascending=False)[list(columns)].rename(columns=columns), "modules")


def main():
    if not RESULT.exists():
        st.error("缺少 data/results.json，请先按 README 运行采集分析，或恢复随项目附带的快照。")
        return
    files = [RESULT, RESULT.parent/"flask"/"results.json"]
    catalog = {}
    for file in files + sorted((RESULT.parent/"imports").glob("*/results.json")):
        if not file.is_file():
            continue
        key = None if file in files else file.parent.name
        try:
            item = load_snapshot(file,file.stat().st_mtime_ns)
            label = projects_view.label_for(item,key) if key else item["project"]
            catalog[label] = (item,key)
        except (OSError, KeyError, ValueError):
            st.warning(f"快照读取失败，已跳过 {file.parent.name}")
    if not catalog:
        st.error("未找到完整快照。")
        return
    if "pending_project" in st.session_state:
        st.session_state["repo"] = st.session_state.pop("pending_project")
        st.session_state["page"] = PAGES[0]
    if st.session_state.get("repo") not in catalog:
        st.session_state["repo"] = next(iter(catalog))
    with st.sidebar:
        st.html('<div class="brand"><i>⌘</i>OpenRepoLens</div>')
        project = st.selectbox("研究仓库", list(catalog), key="repo")
        if st.button("导入与管理仓库",key="manage",width="stretch",icon=":material/add:"):
            st.session_state["page"] = "项目管理"
        page = st.radio("分析视图", PAGES, label_visibility="collapsed", key="page")
    if page == "项目管理":
        st.title(page)
        projects_view.show(catalog)
        return
    data = catalog[project][0]
    if "import_notice" in st.session_state:
        st.success(st.session_state.pop("import_notice")+"，已切换到所选项目。")
    if data.get("skipped"):
        st.warning("部分旧标签无法分析，详情见项目管理。")
    commits, versions, modules, functions = [
        pd.DataFrame(data[k]) for k in ("commits", "versions", "modules", "functions")
    ]
    if any(df.empty for df in (commits, versions, modules)):
        st.error("实验快照不完整，请重新生成。")
        return
    with st.sidebar:
        st.code(f"{data['ref']}  /  {data['sha'][:9]}", language=None)
        st.caption(f"历史范围覆盖 {commits.date.min()} 至 {commits.date.max()} 可达的提交。")
    title = "选择两个仓库" if page == "跨项目对比" else f"{project}　/　{data['ref']}"
    st.html(f'<div class="eyebrow">{escape(title)}　　{PAGES.index(page)+1:02} / {len(PAGES)}</div>')
    st.title(page)
    if page == PAGES[0]:
        overview(commits, versions, modules)
    elif page == PAGES[1]:
        history(commits)
    elif page == PAGES[2]:
        authors(commits)
    elif page == PAGES[3]:
        evolution(versions)
    elif page == PAGES[4]:
        quality(modules, functions, data["rho"])
    elif page == PAGES[5]:
        dependencies(modules)
    elif page == "共同修改网络":
        community_view.show(data)
    elif page == "函数演化":
        lineage_view.show(data)
    elif page == "源码与测试":
        study_view.coedit(data, plot, table, note)
    elif page == "相关性复核":
        study_view.robustness(data, plot, table, note)
    elif page == "跨项目对比":
        options = [k for k in catalog if k != project]
        if options:
            other = st.selectbox("对照仓库（左侧为基准仓库）", options, key="other_project")
            study_view.compare_projects([dict(catalog[k][0],project=k) for k in (project,other)], plot, table, note)
        else:
            st.info("请先添加另一个项目。")
    else:
        report_view.show(data)


if __name__ == "__main__":
    main()
    # Static, bundled script only. Never interpolate repository data into it.
    st.html(Path(__file__).with_name("ui_zh.html"), unsafe_allow_javascript=True)
