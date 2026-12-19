"""Report center for the active project."""
import re

import streamlit as st

from lens.export import csv_zip, render_html


def show(data):
    tags = [v["tag"] for v in data["versions"]]
    with st.container(border=True):
        left, right = st.columns(2)
        first = left.selectbox("版本趋势起点", tags, key=f"baseline_{data['sha']}")
        limit = right.number_input("复核函数的最低圈复杂度", min_value=1, value=10, step=1)
        start = tags.index(first)
        st.caption("起点仅限制版本趋势与函数历史。提交统计覆盖末版可达的全部历史，复核清单只列末版函数。")
        details = st.checkbox("在 ZIP 中加入提交明细（含公开署名、提交标题和变更路径）")
        html = render_html(data, start, limit)
        bundle = csv_zip(data, start, limit, details)
        prefix = re.sub(r"[^\w.-]+", "_", f"{data['project']}_{data['ref']}")
        a, b = st.columns(2)
        a.download_button("下载离线报告 HTML", html.encode("utf-8"), f"{prefix}.html",
                          "text/html", type="primary", icon=":material/download:", width="stretch")
        b.download_button("下载数据表 ZIP", bundle, f"{prefix}.zip", "application/zip",
                          icon=":material/folder_zip:", width="stretch")
        st.caption("ZIP 含分析范围、按月分类统计、版本指标、模块清单、函数明细及复核清单。"
                   "快照提供历史函数时还包含函数历史。为避免公式执行，部分文本字段加了单引号前缀。")
    st.subheader("报告预览")
    st.caption("在浏览器中打开下载的 HTML，按 Ctrl + P 可打印或保存为 PDF。推荐 A4 纵向并关闭浏览器页眉页脚。")
    st.iframe(html, height=740, alt="当前项目的离线分析报告")
