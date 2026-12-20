"""Offline reproduction entry point: use two existing bare repos or the supplied snapshots."""
from argparse import ArgumentParser
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

from lens.pipeline import build, save, DEFAULT_TAGS, FLASK_TAGS
from verify import verify


ROOT = Path(__file__).resolve().parent


def run(*args):
    subprocess.run([sys.executable, *args], check=True, cwd=ROOT)


def reproduce(requests_repo=None, flask_repo=None):
    if bool(requests_repo) != bool(flask_repo):
        raise ValueError("请同时提供两个本地仓库，或都不提供以使用冻结数据。")
    with TemporaryDirectory() as temp:
        for package, repo, refs, name, folder in (
            ("requests", requests_repo, DEFAULT_TAGS, "psf/requests", ROOT/"data"),
            ("flask", flask_repo, FLASK_TAGS, "pallets/flask", ROOT/"data"/"flask")
        ):
            frozen = json.loads((folder/"results.json").read_text("utf8"))
            if repo:
                data = build(repo, refs, package, name)
                if data != frozen:
                    raise ValueError(f"{name} 的重建结果与冻结数据不同，请检查标签、克隆深度和 Git 配置")
            else:
                data = frozen
            dest = Path(temp)/package
            save(data, dest)
            if repo:
                verify(repo, dest)
            print(name, len(data["commits"]), "commits,", len(data["versions"]), "versions")
            run("-m", "lens.export", str(dest/"results.json"), f"docs/{package.capitalize()}.html")
    run("figures.py")
    run("extended_figures.py")
    run("-m", "coverage", "run", "--source=lens,app,study_view,lineage_view,community_view,report_view,projects_view",
        "-m", "unittest", "discover")
    run("-m", "coverage", "report", "--fail-under=90")


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--requests", type=Path)
    parser.add_argument("--flask", type=Path)
    args = parser.parse_args()
    reproduce(args.requests, args.flask)
