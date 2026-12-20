"""Local import and cache management for OpenRepoLens."""
from pathlib import Path
import subprocess
import streamlit as st
from lens.importer import import_project, remove_project


def open_result(label):
    st.session_state["pending_project"] = label
    st.rerun()


def show(catalog):
    st.caption("导入后可在左侧切换仓库。仅分析已提交的 Python 代码，内置样本保持不变。")
    with st.container(border=True):
        mode=st.segmented_control("导入方式", ["GitHub 公开仓库","本地 Git 仓库"],
                                  default="GitHub 公开仓库", required=True, key="source_mode")
        online=mode=="GitHub 公开仓库"
        if online:
            value=st.text_input("仓库首页地址",placeholder="https://github.com/Lucy-Jade/OpenRepoLens", key="source_url")
            st.caption("首次下载完整历史，完成后清理临时仓库。仅支持公开的 github.com 仓库。")
        else:
            value=st.text_input("本机仓库根目录",value=str(Path(__file__).resolve().parent),key="source_path")
            st.caption("默认路径为当前 OpenRepoLens，可用它分析项目自身。请选择可信的完整 Git 仓库。")
        a,b=st.columns(2)
        limit=a.number_input("最多采样版本（含 HEAD）",1,20,8,key="version_limit")
        package=b.text_input("源码目录（可选）",placeholder="自动识别，如 lens 或 flask", key="package_name")
        st.caption("默认分析一个主包。src/flask 请填 flask，根目录脚本填 . 。无可达标签时只分析 HEAD。")
        refresh=st.checkbox("重新获取并分析，忽略已有缓存",key="refresh_data")
        st.caption("同一链接和参数默认复用上次下载的结果。要获取线上新提交请勾选重新分析。")
        if st.button("开始分析",type="primary",key="analyze"):
            bar=st.progress(0,text="准备分析")
            try:
                key,report,cached=import_project(value,online,int(limit),package,refresh,
                                                lambda n,msg:bar.progress(n,text=msg))
            except (ValueError,OSError,subprocess.SubprocessError,RuntimeError) as exc:
                bar.empty()
                st.error(f"无法完成导入。{exc}")
            else:
                st.session_state["import_notice"]="已使用缓存" if cached else "分析完成"
                open_result(label_for(report,key))

    st.subheader("本地项目")
    st.caption("移除只清除本地生成的分析结果，保留原仓库。分析快照包含公开或本地提交的署名和标题，请勿随意分享。")
    for label, (data,key) in catalog.items():
        with st.container(border=True):
            st.text(label)
            st.caption(f"{len(data['commits']):,} 次提交　{len(data['versions'])} 个版本　"
                       f"源码目录 {data['package']}　{data['sha'][:9]}　"
                       f"{data.get('created','内置样本')}")
            for skip in data.get("skipped",[]):
                st.text("跳过 "+skip)
            if st.button("查看分析",key="open_"+label):
                open_result(label)
            if key and st.checkbox("确认移除此缓存",key="confirm_"+key):
                if st.button("移除项目",key="remove_"+key):
                    remove_project(key)
                    st.session_state["pending_project"]=next(iter(catalog))
                    st.rerun()


def label_for(report,key):
    return f"{report['project']} · {report['package']} · {key[:8]}"
