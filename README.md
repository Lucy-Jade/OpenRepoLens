# OpenRepoLens

基于 Git 与 AST 的开源软件演化及代码质量分析系统，以 [Requests](https://github.com/psf/requests/tree/v2.34.2) 为例。用一个本地仪表盘追查两个现象：移动目录如何放大增删行数，重载签名如何改变平均复杂度。

![12 个版本的平均复杂度，末两个版本的两种统计口径出现分歧](figures/overload.png)

## 启动

Windows 上解压后双击 **run.bat**，保留命令窗口。可直接用随附快照浏览，无需先下载 Git 历史。首次在新电脑运行需要 Python 3.11、Windows Python 启动器和联网安装依赖。若未自动打开浏览器，请访问窗口中的本地网址。用 Ctrl+C 停止。

手动安装以下命令使用 PowerShell。完整锁定清单来自 Windows x64 / Python 3.11.4，包含重新绘图需要的 Matplotlib。只运行应用与测试时可改装 requirements.txt。

```powershell
py -3.11 -m venv .venv
$py = ".\.venv\Scripts\python.exe"
& $py -m pip install -r requirements-lock.txt
& $py -m streamlit run app.py --server.address 127.0.0.1
```

若端口被占用，末尾增加 `--server.port 8510`。以下命令均从本项目根目录执行，使用上面的 $py。macOS/Linux 可将 `& $py` 换成当前 Python 3.11 虚拟环境的 `python`。页面通过 Streamlit 渲染依赖图，无需在系统里另装 dot。

## 六个页面

| 页面 | 典型操作 |
|---|---|
| 项目概览 | 读取目标哈希、提交峰值和文件修改排名 |
| 提交历史 | 日期、类型、作者、标题或哈希组合检索，导出当前结果 |
| 开发者贡献 | 查看提交分布、洛伦兹曲线和首次出现年份 |
| 版本演化 | 比较 v2.33.0 与 v2.34.0，查看排除重载前后的均值 |
| 函数复杂度 | 选择 models.py，按复杂度、参数数、长度、深度或重载筛选 |
| 模块依赖 | 选择 sessions.py，追踪包内直接导入与被导入关系 |

## 复算与验证

需要 Git（本次为 2.54.0.windows.1）。完整克隆一次即可。只分析自己信任的仓库。无需执行目标项目代码。请勿使用浅克隆。默认将结果写到 data/，会覆盖同名实验文件；仅做对照时通过 --out 指定独立文件夹。

```powershell
git clone --bare https://github.com/psf/requests.git ../requests.git
& $py -m lens.pipeline ../requests.git
& $py verify.py ../requests.git
& $py figures.py
& $py -m coverage run --source=lens,app -m unittest discover
& $py -m coverage report -m
```

原开发目录已经有裸仓库与虚拟环境。直接在本机原项目目录中可用以下命令，不重复克隆或改写提交用数据。

```powershell
$py = "../../work/env/Scripts/python.exe"
& $py -m lens.pipeline ../../work/requests.git --out ../../work/check-results
& $py verify.py ../../work/requests.git --data ../../work/check-results
```

默认取 v2.24.0 至 v2.34.0 每个次版本的 .0 标签，再加入 v2.34.2。末版哈希为 `6e83187b8feb273ed4c6cdab5efd8d54901dfab3`。以 data/results.json 的 versions 数组核查所有 SHA。verify.py 从 git archive 重新统计代码结构，核对版本哈希、可达提交集合、合并数、表行数、外键以及 Spearman 系数。默认完整样本应有 6,466 条提交，1,612 次合并，12 个版本，19 个末版模块，267 个函数定义；16 个含函数模块的 ρ 为 0.146780，排除重载后为 0.324696。

### 改用其他仓库或课堂示例

```powershell
& $py -m lens.pipeline ../demo --package src --project course-demo --refs v0.1.0 --out ../demo-out
& $py verify.py ../demo --data ../demo-out
```

课堂示例由课程提供的 populate.sh 在新目录生成。v0.1.0 应有 6 次可达提交，其中 1 次合并。支持包目录为 包名/ 或 src/包名/ 的 Python 项目。参数 --refs 后按旧到新列出版本，所有标签须可从最后一项到达。版本不兼容当前 Python 语法时停止并报告路径。自定义输出不会改变仪表盘，若希望显示新仓库应先备份原始 data/，再将结果生成至默认目录。figures.py 的散点标注和报告文字针对本次 Requests 样本。

## 代码与数据

- lens/history.py 通过 git log、ls-tree、cat-file 批量读取对象。日期取 UTC 提交者日期，署名为 mailmap 映射后的作者显示名。历史包含合并，差异不含合并。重命名按删加处理，二进制仅记路径。路径迁移可能放大增删量。
- lens/metrics.py 遍历 AST 并使用 icontract 检查约束。函数从 1 起算，分支、循环、异常处理、短路连接符、条件表达式、推导式迭代与过滤、非兜底匹配分支各增加决策点。阈值 10 只用于浏览。装饰器末名 overload 的定义用于对照分析。
- lens/analysis.py 汇总版本、归一化 src/ 前缀，按并列平均秩计算相关系数。只比较末版含函数文件。标题规则首个匹配生效，不代表真实缺陷。测试定义按 test_ 前缀匹配，物理行包括空行和注释。
- lens/pipeline.py 生成 data/results.json 和 data/analysis.sqlite。SQLite 由流水线生成，Git 不跟踪数据库。表包括 commits、touches、versions、modules、functions。原始文件路径和跨目录归一化修改计数分别保留。
- app.py 读取本地 JSON，展示和导出。figures.py 用同一数据生成 12 张 PNG，需要中文字体。verify.py 进行独立检查。tests/ 含 28 项测试，docs/coverage.txt 记录本次语句覆盖率。
- 数据源为公开的 psf/requests 提交与版本，附带的是统计结果、作者显示名及提交摘要，未打包目标源码或完整仓库。项目使用 Codex 辅助开发和测试。课堂脚本作为实验输入另行提供，不在本项目内分发。
