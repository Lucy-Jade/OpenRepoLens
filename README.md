# OpenRepoLens

基于 Git 与 AST 的开源软件演化及代码质量分析系统，以 [Requests](https://github.com/psf/requests/tree/v2.34.2) 为主案例，引入 [Flask](https://github.com/pallets/flask/tree/3.1.3) 作对照。两个项目共有 11,929 次提交、24 个版本、7,245 条历史函数记录。重点检验目录迁移、重载签名、配对样本和观察窗口如何改变结论。

没有 Python 环境时，直接用浏览器打开 [Requests 离线报告](docs/Requests.html) 和 [Flask 离线报告](docs/Flask.html)。每份含独立的图形与明细，按 Ctrl+P 可打印。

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

## 分析自己的 Python 仓库

打开 **导入与管理仓库**，选择 GitHub 公开仓库并粘贴 https://github.com/Lucy-Jade/OpenRepoLens ，或选择本地 Git 仓库，填写完整路径。需安装 Git。普通 ZIP 解压目录没有历史，无法直接分析。只在本机运行，使用可信的仓库。

默认自动选择包，最多采样 8 个版本，含当前提交。多包项目可指定目标包，例如本项目用 lens。检查概览中的版本和哈希，再到跨项目对比选择第二个项目。没有共同完整年份时对比快照。线上缓存需要时可强制刷新，本地 HEAD 变化会在再次导入时触发更新。移除只影响 data/imports 下的分析缓存。

## 十三个页面

| 页面 | 典型操作 |
|---|---|
| 项目管理 | 导入、刷新和移除自定义项目 |
| 项目概览 | 读取目标哈希、提交峰值和文件修改排名 |
| 提交历史 | 日期、类型、作者、标题或哈希组合检索，导出当前结果 |
| 开发者贡献 | 查看提交分布、洛伦兹曲线和首次出现年份 |
| 版本演化 | 比较 v2.33.0 与 v2.34.0，查看排除重载前后的均值 |
| 函数复杂度 | 选择 models.py，按复杂度、参数数、长度、深度或重载筛选 |
| 模块依赖 | 选择 sessions.py，追踪包内直接导入与被导入关系 |
| 共同修改网络 | 展开署名之间的共同模块，按年份和门槛重算，查看热力图 |
| 函数演化 | 对任意两个版本比较同名函数，追踪 CC、嵌套、长度与参数数 |
| 源码与测试 | 查看同次修改测试和源码的比例，下钻模块与提交 |
| 相关性复核 | 更换时间起点、重载口径和最少函数数，逐一剔除模块 |
| 跨项目对比 | 在两边共同完整年份中比较活动量和测试同改率 |
| 报告中心 | 下载独立 HTML 与多表 ZIP，提交明细默认为关闭状态 |

## 复算与验证

需要 Git（本次为 2.54.0.windows.1）。仅在 work 中缺少对应仓库时才执行克隆。只分析自己信任的仓库。无需执行目标项目代码。请勿使用浅克隆。默认将结果写到 data/，会覆盖同名实验文件；仅做对照时通过 --out 指定独立文件夹。

```powershell
git clone --bare https://github.com/psf/requests.git work/requests.git
git clone --bare https://github.com/pallets/flask.git work/flask.git
& $py reproduce.py --requests work/requests.git --flask work/flask.git
```

如需另外保存两个 SQLite 数据库，再运行以下命令。这会重新写入 data/ 下的快照和数据库。

```powershell
& $py -m lens.pipeline work/requests.git
& $py -m lens.pipeline work/flask.git --preset flask
& $py verify.py work/requests.git
& $py verify.py work/flask.git --data data/flask
```

若已有裸仓库与虚拟环境，可用以下命令，不重复克隆或改写提交用数据。

```powershell
$py = "./.venv/Scripts/python.exe"
& $py reproduce.py --requests work/requests.git --flask work/flask.git
```

只需重画统计图、导出 HTML 并运行测试时，安装锁定清单后执行 `python reproduce.py` 即可。程序会更新 figures/ 和 docs/ 下的图表及 HTML，不覆盖冻结的输入。带两个仓库参数时还会在临时目录重建完整数据与数据库，逐字段核对并执行两次 verify.py。若要检验原版的可复现性，先运行带两个仓库参数的命令，再选择是否覆盖 data/。首个安装示例中的「requirements.txt」只支持应用与测试，不含绘图模块。

Requests 默认取 v2.24.0 至 v2.34.0 每个次版本的 .0 标签，再加入 v2.34.2。末版哈希为 `6e83187b8feb273ed4c6cdab5efd8d54901dfab3`。以 data/results.json 的 versions 数组核查所有 SHA。verify.py 从 git archive 重新统计代码结构，核对版本哈希、可达提交集合、合并数、表行数、外键以及 Spearman 系数。默认完整样本应有 6,466 条提交，1,612 次合并，12 个版本，19 个末版模块，267 个函数定义；16 个含函数模块的 ρ 为 0.146780，排除重载后为 0.324696。

Flask 使用 1.1.2 至 3.1.3 的 12 个可达标签，末版哈希为 22d924701a6ae2e4cd01e9a15bbaf3946094af65。共 5,463 条提交，1,688 次合并，24 个末版模块，367 个函数定义。20 个含函数的模块中 ρ 为 0.196992，排除重载后为 0.242105。版本列表见 lens/pipeline.py。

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
- lens/pipeline.py 生成 data/results.json 和 data/analysis.sqlite。SQLite 由流水线生成，Git 不跟踪数据库。表包括 commits、touches、versions、modules、functions、function_history。Flask 的同名文件在 data/flask/。原始文件路径和跨目录归一化修改计数分别保留。
- app.py 读取本地 JSON，展示和导出。figures.py 与 extended_figures.py 生成 18 张统计图，需要中文字体。verify.py 进行独立检查。tests/ 含 68 项测试，docs/coverage.txt 记录本次语句覆盖率。
- 数据源为公开的 psf/requests、pallets/flask 提交与版本，附带的是统计结果、作者显示名及提交摘要，未打包目标源码或完整仓库。项目使用 Codex 辅助开发和测试。课堂脚本作为实验输入另行提供，不在本项目内分发。

- lens/lineage.py 比较两端的逻辑路径与限定名。疑似迁移、歧义、新增与移除不进入均值；四项指标相同不能保证源码相同。
- lens/study.py 区分所有包文件和末版仍存在的模块，计算共同完整年度的提交构成和逐模块剔除结果。区间只表示样本敏感性。
- lens/community.py 用署名触及模块的交集定义共同修改，不推断真实交流。lens/export.py 生成无脚本的 HTML 和 UTF-8 CSV 压缩包。
- .github/workflows/tests.yml 在 GitHub 推送和 PR 时运行本地快照测试，覆盖率门槛为 90%。无需访问 Requests、Flask 仓库。测试中的冻结数据验收要求保留本实验两个快照。其他仓库请使用独立输出目录。
