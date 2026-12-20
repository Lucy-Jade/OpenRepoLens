"""Time-aligned studies, commit-level evidence and leave-one-out diagnostics."""
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from lens.study import activity, annual, by_module, full_years, sensitivity, summary


TEAL, RUST = "#00796B", "#C45E2C"
FIELDS = dict(year="年份", commits="非合并提交", authors="署名数", active_days="活跃日",
              source="涉及源码", both="同改测试", tests_only="仅测试侧", pct="同改率（%）")


def pct(value):
    return "无样本" if value is None else f"{value:.2f}%"


def period(*projects):
    years = full_years(*projects)
    if not years:
        if len(projects)==1:
            dates=[r["date"] for r in projects[0]["commits"]]
            st.caption("历史较短，以下统计包含不完整年份。")
            return int(min(dates)[:4]),int(max(dates)[:4])
        st.info("没有共同的完整自然年，仅对照各自末版的代码结构。")
        return None
    if len(years) == 1:
        st.caption(f"完整自然年为 {years[0]} 年。")
        return years[0], years[0]
    return st.slider("统计区间（UTC 完整自然年）", years[0], years[-1],
                     (max(years[0], years[-1]-5), years[-1]), key="period_"+str(len(projects)))


def compare_projects(projects, plot, table, note):
    if len(projects) < 2:
        st.info("需要同时提供两份项目快照。")
        return
    bounds = period(*projects)
    if bounds is None:
        st.subheader("末版快照对照")
        table(pd.DataFrame([{"项目":d["project"],"版本":v["tag"],"日期":v["date"],
                             "源码行":v["loc"],"函数":v["functions"],"平均 CC":v["mean_cc"],
                             "测试定义":v["tests"]} for d in projects for v in d["versions"][-1:]]),
              "snapshot-comparison")
        return
    series = []
    for data, col in zip(projects, st.columns(2)):
        rows = activity(data, *bounds)
        stats = summary(rows)
        yearly = pd.DataFrame(annual(rows, *bounds))
        yearly.insert(0, "项目", data["project"])
        series.append(yearly)
        with col.container(border=True):
            st.subheader(data["project"])
            a, b, c = st.columns(3)
            a.metric("非合并提交", stats["commits"])
            b.metric("活跃日", stats["active_days"])
            c.metric("测试同改率", pct(stats["pct"]))
            st.caption(f"共 {stats['authors']} 个署名。涉及包源码的 {stats['source']} 次提交中，"
                       f"{stats['both']} 次同时修改了测试目录下的 Python 文件或根测试文件。")
    note("两边使用同一时间区间，首尾不完整年份不参与。导入项目还识别嵌套测试与测试文件名。"
         "同改率的分母是涉及包源码的非合并提交数，不能据此比较测试质量。")
    for col, key in zip(st.columns(2), ("commits", "pct")):
        with col.container(border=True):
            st.subheader(FIELDS[key])
            fig = go.Figure()
            for frame, color in zip(series, (TEAL, RUST)):
                fig.add_bar(name=frame["项目"].iat[0], x=frame.year.astype(str), y=frame[key],
                            marker_color=color, hovertemplate="%{x} 年　%{y}<extra>%{fullData.name}</extra>")
            fig.update_xaxes(type="category")
            if key == "pct":
                fig.update_yaxes(range=[0, 100], ticksuffix="%")
            plot(fig, 300, True)
    st.subheader("年度统计")
    table(pd.concat(series, ignore_index=True).rename(columns=FIELDS), "comparison")
    st.caption("仅测试侧指修改测试 Python 文件但未改包源码，仍可能修改文档或配置。无源码提交时同改率留空。")


def coedit(data, plot, table, note):
    bounds = period(data)
    if bounds is None:
        return
    rows = activity(data, *bounds)
    totals = summary(rows)
    for slot, key in zip(st.columns(4), ("source", "both", "tests_only", "pct")):
        slot.metric(FIELDS[key], pct(totals[key]) if key == "pct" else totals[key])
    note("同改指同一个提交内既触及包源码，又触及测试 Python 文件。"
         "只有测试改动的提交不进入分母。合并提交不计入，删除和移动计入。")
    if not totals["source"]:
        st.info("该时段没有包源码提交。")
        return
    with st.container(border=True):
        st.subheader("每年源码提交的构成")
        stats = pd.DataFrame(annual(rows, *bounds))
        fig = go.Figure()
        for name, vals, color in [("同改测试", stats.both, TEAL),
                                  ("未同改测试", stats.source-stats.both, "#9EC6BF")]:
            fig.add_bar(x=stats.year.astype(str), y=vals, name=name, marker_color=color)
        fig.update_xaxes(type="category")
        plot(fig.update_layout(barmode="stack"), 265, True)
    st.subheader("按模块追查提交")
    modules = pd.DataFrame(by_module(rows))
    st.caption("一次提交可触及多个模块。下表不能跨行相加；同一测试文件可能与其中一些模块无关。")
    table(modules.rename(columns={**FIELDS, "path":"逻辑路径"}), "modules-coedit")
    a,b = st.columns(2)
    mod = a.selectbox("逻辑路径", ["全部模块", *modules.path.tolist()])
    rule = b.selectbox("提交范围", ["全部源码提交","同改测试","未同改测试"])
    records = [{"日期":r["date"],"类型":r["kind"],"提交哈希":r["sha"],
                "源码路径":"\n".join(r["modules"]), "测试路径":"\n".join(r["tests"])}
               for r in rows if r["modules"] and (mod == "全部模块" or mod in r["modules"])
               and (rule == "全部源码提交" or bool(r["tests"]) == (rule=="同改测试"))]
    st.caption(f"共 {len(records)} 次提交。复制哈希，可到提交历史页查看完整路径。")
    if records:
        table(pd.DataFrame(records).sort_values("日期", ascending=False), "evidence")


def robustness(data, plot, table, note):
    a,b,c = st.columns(3)
    adjusted = a.selectbox("函数口径", ["全部定义","排除重载声明"]) == "排除重载声明"
    first = min(r["date"] for r in data["commits"])
    last = max(r["date"] for r in data["commits"])
    since = b.selectbox("累计修改起点", ["全部历史", *[str(y) for y in range(int(first[:4])+1, int(last[:4])+1)]])
    minimum = c.number_input("每模块最少定义数", min_value=1, value=1, step=1)
    rho, records = sensitivity(data, adjusted, None if since == "全部历史" else since+"-01-01", minimum)
    valid = [r for r in records if r["delta"] is not None]
    if rho is None or not valid:
        st.info("有效模块太少，或某列是常量。请降低定义数门槛或扩大时间范围。")
        return
    ordered = sorted(valid, key=lambda r:r["leave_out"])
    for col,(k,v) in zip(st.columns(4), [("模块数",len(records)), ("原样本 ρ",f"{rho:.3f}"),
                                       ("剔除后最低",f"{ordered[0]['leave_out']:.3f}"),
                                       ("剔除后最高",f"{ordered[-1]['leave_out']:.3f}")]):
        col.metric(k,v)
    top = max(valid, key=lambda r:abs(r["delta"]))
    note(f"每次去掉一个模块，重新计算两列的平均秩。去掉 {top['path']} 后变化最大，"
         f"ρ 变为 {top['leave_out']:.3f}（{top['delta']:+.3f}）。极值范围不是置信区间。")
    with st.container(border=True):
        st.subheader("不包含该模块时的秩相关")
        fig = go.Figure(go.Bar(x=[r["leave_out"] for r in ordered],
            y=[r["path"].removeprefix("src/") for r in ordered], orientation="h",
            marker_color=[TEAL if r["delta"]>=0 else RUST for r in ordered]))
        fig.add_vline(x=rho, line_dash="dot", line_color="#193B36")
        plot(fig, max(250,len(ordered)*24))
        st.caption("虚线为原样本值。绿色表示去除后增加或持平，橙色表示减少。无定义的结果仅在下表保留。")
    table(pd.DataFrame(records).rename(columns=dict(path="模块",functions="定义数",changes="修改次数",
                 mean_cc="平均 CC",loc="行数",leave_out="剔除后 ρ",delta="变化量")), "sensitivity")
