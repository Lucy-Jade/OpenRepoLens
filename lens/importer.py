"""Import trusted local Python repositories and public GitHub projects without checkout."""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
from collections import Counter
from datetime import datetime, timezone
from .history import _git, resolve, snapshot, commits
from .analysis import classify, changes_by_path, correlate, measure
from .pipeline import EMAIL, save

ROOT = Path(__file__).resolve().parents[1]/"data"/"imports"
EXCLUDED = {"tools","example","examples","docs","doc","scripts","benchmark","benchmarks","build",
            "dist","node_modules","venv","__pycache__","site-packages","vendor","third_party"}


def source_info(value, online):
    value = value.strip()
    if online:
        name = value.removesuffix("/").removesuffix(".git")
        match = re.fullmatch(r"https://github\.com/([a-zA-Z0-9][a-zA-Z0-9-]{0,38})/([a-zA-Z0-9_.-]{1,100})", name)
        if not match or match[2] in (".", ".."):
            raise ValueError("请填写公开仓库首页，如 https://github.com/Lucy-Jade/OpenRepoLens")
        return name+".git", match[1]+"/"+match[2]
    if not value or not Path(value).is_absolute() or value.startswith(("\\\\", "//")):
        raise ValueError("需要本机 Git 根目录的绝对路径。普通 ZIP 解压目录没有提交历史。")
    p = Path(value).resolve()
    if not (p/".git").exists() and not ((p/"HEAD").is_file() and (p/"objects").is_dir()):
        raise ValueError("未发现 Git 元数据，请选择含 .git 的项目根目录或裸仓库。")
    return str(p), p.name.removesuffix(".git")


def choose_package(paths, name):
    from .study import is_test
    votes = Counter()
    packages = set()
    for p in paths:
        if is_test(p,True) or not p.endswith(".py"):
            continue
        parts = p.removeprefix("src/").split("/")
        if parts[0] in EXCLUDED or parts[0].startswith("."):
            continue
        key = parts[0] if len(parts)>1 else ("src" if p.startswith("src/") else ".")
        votes[key] += 1
        if parts[-1] == "__init__.py" and len(parts)==2:
            packages.add(key)
    if not votes:
        raise ValueError("HEAD 中没有可分析的 Python 文件。")
    target = name.split("/")[-1].lower().replace("-","_")
    return max(votes, key=lambda k: (k.lower()==target, k in packages, votes[k], k))


def samples(repo, tip, limit):
    if not 1 <= limit <= 20:
        raise ValueError("版本数量应为 1 到 20。")
    # git tag --merged restricts the set to commits reachable from the fixed tip.
    raw = _git(repo, "tag", "--merged", tip, "--sort=-creatordate",
               "--format=%(refname:short)%09%(objectname)%09%(*objectname)")
    selected, seen = [], set()
    for line in raw.decode("utf8","replace").splitlines():
        tag,obj,peeled = line.split("\t")
        sha = peeled or obj
        if sha not in seen:
            selected.append((tag,sha))
            seen.add(sha)
    current = next((tag for tag,sha in selected if sha==tip), "HEAD")
    return list(reversed([(current,tip)]+[(t,s) for t,s in selected if s!=tip][:limit-1]))


def inspect_repo(repo, name, package, limit, progress):
    if _git(repo,"rev-parse","--is-shallow-repository").strip()==b"true":
        raise ValueError("这是浅克隆，请改用完整仓库。")
    tip = resolve(repo,"HEAD")
    progress(22,"读取 HEAD，识别源码目录和历史标签")
    files = snapshot(repo,tip)
    package = package.strip().strip("/") or choose_package(files,name)
    if package != "." and not re.fullmatch(r"[\w.-]+(?:/[\w.-]+)*",package):
        raise ValueError("源码目录应使用仓库相对路径。")
    refs = samples(repo,tip,limit)
    progress(32,"采集提交记录与文件变更")
    rows = commits(repo,tip)
    dates = {r["sha"]:r["date"] for r in rows}
    for r in rows:
        r["kind"] = classify(r["subject"],r["merge"])
        for k in ("subject","author"):
            r[k] = EMAIL.sub("[email]",r[k])
    counts = changes_by_path(rows,package)
    versions, snapshots, skipped = [], [], []
    for i,(tag,sha) in enumerate(refs):
        progress(45+int(i*45/len(refs)),f"分析 {tag}（{i+1}/{len(refs)}）")
        try:
            if sha not in dates:
                raise ValueError("该标签未直接指向可达提交")
            summary,modules,functions = measure(files if sha==tip else snapshot(repo,sha),
                                               package,counts,discover=True)
            if summary["adjusted_cc"] is None:
                raise ValueError("未发现可度量的非重载函数，请检查源码目录。")
        except (SyntaxError,ValueError,RecursionError) as exc:
            if sha==tip:
                raise ValueError(f"当前版本无法分析：{exc}") from exc
            skipped.append(f"{tag}：{exc}")
            continue
        versions.append(dict(tag=tag,sha=sha,date=dates[sha],**summary))
        snapshots.append(dict(tag=tag,sha=sha,functions=functions))
    return dict(project=name,package=package,ref=versions[-1]["tag"],sha=tip,commits=rows,
                versions=versions,snapshots=snapshots,modules=modules,functions=functions,
                rho=correlate(modules),skipped=skipped,discovered=True,
                created=datetime.now(timezone.utc).isoformat(timespec="seconds"))


def import_project(value, online, limit=8, package="", refresh=False,
                   progress=lambda n,msg:None, root=ROOT):
    source,name = source_info(value,online)
    signature = json.dumps([source,limit,package.strip()],ensure_ascii=False)
    key = hashlib.sha256(signature.encode()).hexdigest()[:20]
    root.mkdir(parents=True, exist_ok=True)
    cached = root/key/"results.json"
    progress(5,"检查本地缓存")
    if not refresh and cached.is_file():
        old = json.loads(cached.read_text("utf8"))
        if online or old["sha"]==resolve(source,"HEAD"):
            progress(100,"已读取缓存")
            return key,old,True
    with tempfile.TemporaryDirectory(dir=root) as temp:
        repo = Path(temp)/"repo.git" if online else Path(source)
        if online:
            progress(12,"下载公开 Git 历史，首次获取可能需要几分钟")
            res = subprocess.run(["git","-c","credential.helper=","-c","http.followRedirects=false",
                                  "clone","--bare","--quiet","--",source,str(repo)],
                                 capture_output=True,timeout=300,env={**os.environ,
                                 "GIT_TERMINAL_PROMPT":"0","GIT_ALLOW_PROTOCOL":"https"})
            if res.returncode:
                raise ValueError("GitHub 下载失败。请确认链接、公开权限和网络，或改用本地仓库。")
        report = inspect_repo(repo,name,package,limit,progress)
        progress(94,"写入本地分析结果")
        save(report,Path(temp)/"build")
        cached.parent.mkdir(exist_ok=True)
        for file in ("analysis.sqlite","results.json"):
            (Path(temp)/"build"/file).replace(cached.parent/file)
    progress(100,"分析完成")
    return key,report,False


def remove_project(key, root=ROOT):
    if not re.fullmatch("[0-9a-f]{20}",key) or (root/key).resolve().parent!=root.resolve():
        raise ValueError("无效项目编号")
    for filename in ("analysis.sqlite","results.json"):
        (root/key/filename).unlink(missing_ok=True)
    (root/key).rmdir()
