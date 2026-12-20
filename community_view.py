"""共同修改范围与 UTC 提交分布。全部计算均来自当前项目快照。"""
from math import cos, pi, sin

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from lens.community import aggregate


JADE, ORANGE, INK = "#08786B", "#CF642C", "#173733"


def _chart(fig, height):
    fig.update_layout(
        template="plotly_white", height=height, showlegend=False,
        font=dict(family="Segoe UI, Microsoft YaHei, sans-serif", size=12, color=INK),
        margin=dict(l=6, r=6, t=6, b=6), plot_bgcolor="rgba(0,0,0,0)",
        paper_bgcolor="rgba(0,0,0,0)", hoverlabel=dict(bgcolor="white"),
    )
    st.plotly_chart(fig, theme=None, config={"displayModeBar": False, "scrollZoom": False},
                    alt="按月与星期汇总的提交次数" if fig.data[0].type=="heatmap" else "前八个活跃署名之间达到所选门槛的共同模块关系")


def _network(stats, names, edges):
    # 数字与右侧排名对应，避免长署名互相覆盖。
    fig = go.Figure()
    angles = [2*pi*(i+.5)/len(names) for i in range(len(names))]
    xy = {n: (sin(t), cos(t)) for n, t in zip(names, angles)}
    biggest = max((len(shared) for _, _, shared in edges), default=1)
    for a, b, shared in reversed(edges):
        size = len(shared)
        fig.add_scatter(
            x=[xy[a][0], xy[b][0]], y=[xy[a][1], xy[b][1]], mode="lines",
            line=dict(color=ORANGE if size == biggest else "#81BBAF", width=1+5*size/biggest),
            hoverinfo="skip", opacity=.82,
        )
    fig.add_scatter(
        x=[xy[n][0] for n in names], y=[xy[n][1] for n in names],
        mode="markers+text", text=list(range(1, len(names)+1)), textfont=dict(color="white", size=14),
        marker=dict(color=JADE, size=34, line=dict(width=2, color="white")),
        customdata=[[n, stats.commits[n], len(stats.paths[n])] for n in names],
        hovertemplate="%{customdata[0]}<br>%{customdata[1]} 次提交 · %{customdata[2]} 个模块<extra></extra>",
    )
    fig.update_xaxes(visible=False, range=[-1.25, 1.25], fixedrange=True)
    fig.update_yaxes(visible=False, range=[-1.25, 1.25], fixedrange=True, scaleanchor="x")
    _chart(fig, 322)


def _csv(frame, name):
    safe = frame.copy()
    for column in safe.select_dtypes(include=["object", "string"]):
        safe[column] = safe[column].astype("string").str.replace(
            r"^(\s*[=@+\-]|\t|\r|\n)", r"'\1", regex=True
        )
    st.download_button("导出表格 CSV", safe.to_csv(index=False).encode("utf-8-sig"),
                       file_name=name+".csv", mime="text/csv", icon=":material/download:")


def show(data):
    years = [int(c["date"][:4]) for c in data["commits"]]
    if not years or not data["modules"]:
        st.info("没有可分析的提交或源码模块。")
        return
    first, last = min(years), max(years)
    a, b = st.columns([2, 1])
    if first < last:
        bounds = a.slider("提交年份（UTC，含首尾）", first, last, (first, last))
    else:
        a.caption(f"提交年份为 {first} 年（UTC）")
        bounds = (first, last)
    n = len(data["modules"])
    threshold = b.number_input("连线所需的最少共同模块数", 1, n, min(5, n))
    stats = aggregate(data, bounds)
    ranked = stats.ranked()
    if not ranked:
        st.info("当前年份内没有触及末版模块的非合并提交，请调整年份。")
        return
    names = ranked[:8]
    edges = stats.network(minimum=threshold)
    touches = sum(paths.total() for paths in stats.paths.values())
    for col, (label, value) in zip(st.columns(4), [
        ("包内提交", stats.commits.total()), ("作者署名", len(ranked)),
        ("模块触及次数", touches), ("符合门槛的连线", len(edges)),
    ]):
        col.metric(label, f"{value:,}")
    st.caption("只计触及末版包内 Python 文件的非合并提交。迁移到 src/ 前后的同名模块合并计算。"
               "一次提交触及多个模块时，提交数记一次，模块分别计数。")
    with st.container(border=True):
        st.subheader("哪些署名修改过相同的模块？")
        st.caption("节点编号对应提交排名。线越粗，共同修改过的模块越多。橙线标出最高值。"
                   "两人可能在不同年份分别改过同一文件，仅凭连线无法判断他们是否直接合作。")
        left, right = st.columns(2)
        with left:
            if edges:
                _network(stats, names, edges)
            else:
                st.info("没有符合门槛的署名对，可尝试降低共同模块数。")
        rank = pd.DataFrame([(i, a, stats.commits[a], len(stats.paths[a]))
                             for i, a in enumerate(ranked, start=1)],
                            columns=["排名", "署名", "提交次数", "模块数"])
        with right:
            st.dataframe(rank.head(8), width="stretch", hide_index=True, alt="网络节点编号及署名排名")
            st.caption(f"图中列出前 {len(names)} 个署名。提交次数相同时，按署名的 Unicode 顺序排列。")
        if edges:
            a, b, common = edges[0]
            st.text(f"{a} 与 {b} 都修改过 {len(common)} 个模块。")
            with st.expander("查看网络中的连线及共同模块"):
                frame = pd.DataFrame([(p, q, len(s), ", ".join(s)) for p, q, s in edges],
                                     columns=["署名 A", "署名 B", "模块数", "共同模块"])
                st.dataframe(frame, width="stretch", hide_index=True, alt="每对署名共同触及的模块")
                _csv(frame, "community_edges")
    with st.container(border=True):
        st.subheader("按月份和星期统计包内提交")
        st.caption("按 UTC 提交日期跨年累计，每格为提交次数。首尾年份可能只覆盖部分月份。")
        week = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"]
        fig = go.Figure(go.Heatmap(
            x=[f"{i}月" for i in range(1, 13)], y=week, z=stats.calendar, zmin=0,
            colorscale=["#F2F7F4", "#B0DECF", "#56AD98", "#066155"],
            xgap=3, ygap=3, showscale=False, texttemplate="%{z}", textfont_size=11,
            hovertemplate="%{x} · %{y}<br>%{z} 次提交<extra></extra>",
        ))
        fig.update_yaxes(autorange="reversed", automargin=True, fixedrange=True)
        fig.update_xaxes(automargin=True, fixedrange=True)
        _chart(fig, 254)
    st.subheader("按署名追溯共同模块")
    st.caption("下表包含所选年份内的全部活跃署名，不受上方网络人数和连线门槛限制。")
    author = st.selectbox("选择署名，可搜索", ranked)
    neighbors = stats.neighbors(author)
    left, right = st.columns([1, 1.6])
    with left:
        st.caption(f"修改过 {len(stats.paths[author])} 个模块")
        table = pd.DataFrame(sorted(stats.paths[author].items(), key=lambda x: (-x[1], x[0])),
                             columns=["模块", "提交次数"])
        st.dataframe(table, hide_index=True, width="stretch", alt="所选署名逐模块的提交次数")
        _csv(table, "author_modules")
    with right:
        st.caption(f"与 {len(neighbors)} 个其他署名有共同模块")
        if neighbors:
            frame = pd.DataFrame([(name, len(paths), ", ".join(paths)) for name, paths in neighbors],
                                 columns=["其他署名", "模块数", "共同模块"])
            st.dataframe(frame, hide_index=True, width="stretch", alt="其他署名与所选署名的共同模块")
            _csv(frame.assign(所选署名=author), "shared_modules")
    with st.expander("完整排名"):
        st.dataframe(rank, width="stretch", hide_index=True, alt="按提交次数排列的全部署名")
        _csv(rank, "community_rank")
