"""配对分析页面，入口为 show(data)。"""

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from lens.lineage import compare, summarize, trajectory


LABELS = {"changed": "指标变化", "stable": "指标相同", "added": "新增",
          "removed": "移除", "moved": "疑似迁移", "ambiguous": "匹配歧义"}
FIELDS = {"complexity": "圈复杂度", "length": "长度（行）", "depth": "嵌套深度", "params": "参数数"}
JADE = "#08786B"


def _location(group):
    return " / ".join(f"{f['path']}:{f['line']}" for f in group)


def _record(row, start, end):
    out = {"分类": LABELS[row["status"]], "函数": row["name"],
           "基准版本": start, "对比版本": end,
           "基准位置": _location(row["before"]), "对比位置": _location(row["after"])}
    for key, field in FIELDS.items():
        for side, label in (("before", "原"), ("after", "现")):
            group = row[side]
            out[label + field] = group[0][key] if len(group) == 1 else None
        out["Δ" + field] = row["delta"][key]
    return out


def _plot(points, field):
    values = [point["fn"][field] if point["fn"] else None for point in points]
    if all(value is None for value in values):
        st.info("各版本均缺少唯一匹配的定义。请在下表核对重名位置。")
        return
    fig = go.Figure(go.Scatter(
        x=[p["tag"] for p in points], y=values, mode="lines+markers", connectgaps=False,
        line=dict(color=JADE, width=2.5), marker=dict(size=8, color=JADE),
        customdata=[_location([p["fn"]]) if p["fn"] else "" for p in points],
        hovertemplate="%{x}　" + FIELDS[field] + " %{y}<br>%{customdata}<extra></extra>",
    ))
    fig.update_layout(
        height=245, template="plotly_white", margin=dict(l=0, r=10, t=12, b=8),
        font=dict(family="Segoe UI, Microsoft YaHei, sans-serif", color="#173733"),
        plot_bgcolor="rgba(0,0,0,0)", paper_bgcolor="rgba(0,0,0,0)",
    )
    fig.update_xaxes(type="category", tickangle=-25, showgrid=False, automargin=True)
    fig.update_yaxes(gridcolor="#E6ECE9", rangemode="tozero", tickformat="d", automargin=True,
                     dtick=1 if max(v or 0 for v in values) <= 8 else None)
    st.plotly_chart(fig, theme=None, config={"displaylogo": False, "scrollZoom": False},
                    alt=f"所选函数的{FIELDS[field]}随采样版本变化，无唯一匹配的版本留空")
    gaps = [str(p["tag"]) for p in points if p["count"] != 1]
    if gaps:
        st.caption("以下快照无定义或存在多个候选，图中留空：" + "、".join(gaps))


def show(data):
    snapshots = data.get("snapshots", [])
    if len(snapshots) < 2:
        st.info("至少需要两个包含函数明细的版本快照，请重新采集。")
        return
    tags = [s["tag"] for s in snapshots]
    a, b = st.columns(2)
    base = a.selectbox("基准版本", tags, key="lineage_base")
    end = b.selectbox("对比版本", tags, index=len(tags) - 1, key="lineage_end")
    rows = compare(snapshots[tags.index(base)], snapshots[tags.index(end)])
    if not rows:
        st.info("排除重载声明后，两版均无函数定义。")
        return
    summary = summarize(rows)
    counts = summary["counts"]
    for column, (key, label) in zip(st.columns(4), [
        ("pairs", "唯一配对"), ("increased", "复杂度上升"),
        ("unchanged", "复杂度持平"), ("decreased", "复杂度下降"),
    ]):
        column.metric(label, summary[key])
    if summary["pairs"]:
        a, b = summary["before"], summary["after"]
        st.html(f'<div class="note">同一批函数的平均圈复杂度从 <b>{a:.3f}</b> 变为 '
                f'<b>{b:.3f}</b>（{b-a:+.3f}）。其中 {counts["changed"]} 个函数至少有一项指标变化。</div>')
    else:
        st.info("没有可严格配对的函数。仍可查看新增、移除、疑似迁移及重名情况。")
    st.caption("　 · 　".join(f"{label} {counts[key]}" for key, label in LABELS.items()))
    with st.expander("如何匹配函数和处理同名定义"):
        st.write("先排除重载声明，去掉路径开头的 src/，再按模块路径和限定名匹配。"
                 "两端均只有一个定义时，比较圈复杂度、函数长度、嵌套深度和参数数。"
                 "指标相同仍可能有代码变化。")
        st.write("跨模块且两端各自唯一的同名定义标记为疑似迁移。属性读写方法等同名重复定义、"
                 "多对多候选均归入歧义，按候选组计数。上述两类不计算差值，也不进入配对均值。"
                 "改名可能表现为移除和新增，路径与名称相同也不能证明实现连续。")
    a, b = st.columns([1, 1.6])
    status = a.selectbox("比较结果", ["全部分类"] + [v for k, v in LABELS.items() if counts[k]])
    query = b.text_input("搜索函数或文件路径", placeholder="输入限定名或路径片段").strip().casefold()
    filtered = [r for r in rows if (status == "全部分类" or LABELS[r["status"]] == status)
                and (query in r["name"].casefold()
                     or any(query in f["path"].casefold() for f in r["before"] + r["after"]))]
    if not filtered:
        st.info("没有匹配结果，请调整分类或关键词。")
        return
    filtered.sort(key=lambda row: -abs(row["delta"]["complexity"] or 0))
    with st.container(border=True):
        st.subheader("单个函数的版本轨迹")
        a, b = st.columns([2.7, 1])
        options = [f'{r["name"]}　·　{_location(r["before"] or r["after"])}' for r in filtered]
        selected = a.selectbox("选择函数", options)
        field = b.selectbox("观察指标", list(FIELDS), format_func=lambda k: FIELDS[k])
        row = filtered[options.index(selected)]
        if row["status"] == "ambiguous":
            st.info("存在重名歧义，已停止自动追踪。明细保留各候选位置。")
        else:
            if row["status"] == "moved":
                st.caption("疑似迁移按两个候选路径追踪，需人工确认是否同一函数。")
            _plot(trajectory(snapshots, row), field)
        st.caption("横轴为全部采样版本，按采样顺序等距排列。上方两个版本决定配对和差值。")
    st.subheader(f"函数比较明细　{len(filtered):,} 组")
    st.caption("按圈复杂度变化绝对值降序排列。Δ 为对比值减基准值，空白表示无法计算。")
    frame = pd.DataFrame([_record(r, base, end) for r in filtered]).convert_dtypes()
    st.dataframe(frame, hide_index=True, width="stretch", height=min(395, 39+35*len(frame)), alt="两版函数配对结果及各项指标差值")
    safe = frame.copy()
    for col in safe.select_dtypes(include=["object", "string"]):
        safe[col] = safe[col].astype("string").str.replace(r"^(\s*[=@+\-]|\t|\r|\n)", r"'\1", regex=True)
    st.download_button("导出配对明细 CSV", safe.to_csv(index=False).encode("utf-8-sig"),
                       file_name="function_comparison.csv", mime="text/csv", icon=":material/download:")
