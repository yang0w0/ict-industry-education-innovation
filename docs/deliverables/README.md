# 对外交付产物（deliverables）

## 职责与边界

- 本目录存放**对外提交的正式产物**及其生成物同步清单，并在本文件中逐类登记 7 类交付物：①设计报告 ②测试报告 ③PPT ④讲稿 ⑤二进制 ⑥配置 ⑦部署包。
- 二进制产物（`.docx`）是 `../../tools/documents/` 的**生成物**，**禁止手工编辑**（见 `../../AGENTS.md` 高危红线：下次运行生成器会覆盖）；内容变更必须改生成脚本或脚本内的结构化数据后重新生成。
- 交付版本的选取只以生成脚本当前指向的产物为准，不以文件名的新旧感觉为准。本文件只为每类交付物登记**实际存在的候选及其验证状态**，不指认「唯一正式版本」。
- 仓库外的材料只登记**文件名与类别**，统一写作「项目外交付目录（路径不写入仓库）」；本文件不写入盘符、个人目录或任何绝对路径（`../../AGENTS.md` 跨设备路径要求）。
- 登记口径：**「未找到」**表示本轮已按上述来源检索但未在仓库内找到该文件；**「待核实」**表示文件存在但本轮未打开、未校验内容，不得当作已验收结论。

> **时效说明（2026-10-31 项目卫生审计补充，不改写原结论）**：下文的「仓库内未找到」是 **2026-10-03** 的审计快照，检索范围是 `docs/deliverables/` 与 `docs/`。2026-10-05 起仓库根多了一个**历史快照目录** `../../deliverables/交付物/`（Git 跟踪、25 个文件，含 `设计报告.md`、`测试报告.md`、`讲稿.md` 与多个 PPTX/PDF）。该目录**不是本目录的规范交付入口**，也未参与本轮验证；两者的迁移或合并须由维护者确认并逐文件比对，不得据此把「未找到」改写成「已验收」。

## 交付物分类登记

### ① 设计报告

- **实际位置**：仓库内**未找到**正式设计报告（`docs/deliverables/` 只含 DOCX 生成物，`docs/` 下只有过程记录与归档）。候选在项目外交付目录（路径不写入仓库）：`设计报告.md`、`网关报告_20261001-02.zip`、`网关报告_20261001-02_全部.zip`、`语义缓存-借鉴落地与验证报告.md`、`cache-hit-repeat-semantics-audit.md`。根 `README.md:321-323` 另记载同竞赛 `tjs` 仓库的 `docs/deliverables/` 存在《性能分析报告》《答辩实验表》《实施方案》，本仓库内不存在。
- **候选版本**：`设计报告.md`（276941 B，2026-10-02 22:34）；`网关报告_20261001-02.zip`（22834 B，2026-10-02 09:44）与 `网关报告_20261001-02_全部.zip`（92877 B，2026-10-02 09:48）；`语义缓存-借鉴落地与验证报告.md`（22781 B，2026-10-02 22:55）。三者关系未核实。
- **生成方式**：仓库内无生成脚本；根 `README.md:485-486` 明确《设计报告》的 Word/PDF 与 PDF 转换脚本尚未入库。可复用的图件：`tools/documents/make_report_figures.py` 产出 `assets/figures/fig-01-request-paths…fig-05-multilevel-cache-flow`（PNG+SVG 共 10 个，内容取自 `docs/INTERFACES.md` 与 `docs/interfaces/*.md`），`tools/documents/make_result_figures.py` 由 `artifacts/load_<label>.csv` 逐行重算产出 `fig-06-latency-comparison…fig-11-request-fate`（PNG+SVG 共 12 个），`tools/documents/make_contact_sheets.py` 生成渲染校样拼版。
- **验证状态**：**待核实**——本轮未打开上述 `.md`/`.zip`，未核对其结论与本次交付口径（根 `README.md` 记载 87.5%/63.6% 属已作废旧口径）；`tjs` 仓库中的材料本轮未核实。

### ② 测试报告

- **实际位置**：仓库内**未找到**正式测试报告；测试资产在仓库内 `tests/`（32 个文件）、`artifacts/`（`load_a-direct.csv`、`load_b-baseline.csv`、`load_c-optimized.csv`、`load_c-semantic.csv` 及同名 `*_summary.json`，另有 `gateway-visual-test/`、`preliminary/`、`logs/`、`run-20260928-1652/`，该目录不入 Git）、`tools/documents/templates/preliminary-report-template.html`（初赛报告模板）。候选在项目外交付目录（路径不写入仓库）：`测试报告.md`、`测试报告.pdf`。
- **候选版本**：`测试报告.md`（309162 B，2026-10-02 22:34）；`测试报告.pdf`（9879541 B，2026-09-27 23:19，时间早于同目录 md）。两份是否同源未核实。
- **生成方式**：仓库内无 Word/PDF 生成脚本；数据面由 `tools/loadgen` 写 `artifacts/load_<label>.csv`，`tools/documents/make_result_figures.py` 从原始行重算每个数字出图；功能与压测入口为 `tests/run-all.ps1`（`-IncludeBenchmark` 附带压测资产）。
- **验证状态**：**待核实**——本轮未打开 `.md`/`.pdf`，未校验其数字与 `artifacts/` 原始 CSV 的一致性。

### ③ PPT

- **实际位置**：仓库内**未找到**（无任何 `.pptx`，也无 PPT 生成脚本）。候选在项目外交付目录（路径不写入仓库）：`决赛答辩.pptx`、`决赛答辩-背景改版.pptx`、`决赛答辩-背景改版规格.md`、`决赛答辩-30页精简版.pptx`、`决赛答辩-30页精简版-终稿.pptx`；项目外构建产物目录另有 `决赛答辩-答辩前置精修版.pptx`、`决赛答辩-最终校订版.pptx`、`决赛答辩-最终校订版-v2.pptx`，以及构建中间件 `candidate.pptx` 与已渲染校样 `slide-*.png`、`montage.png`。
- **候选版本**：按修改时间列出（时间先后不代表版本权威）：`决赛答辩-30页精简版-终稿.pptx`（171506 B，2026-09-30 20:41）、`决赛答辩-30页精简版.pptx`（170742 B，2026-09-30 20:34）、`决赛答辩-背景改版.pptx`（329667 B，2026-09-30 20:13）、`决赛答辩.pptx`（324853 B，2026-09-30 19:51）与项目外构建产物目录的 `决赛答辩-答辩前置精修版.pptx`（324853 B，2026-09-30 19:51）字节数与时间相同，是否同一文件未核实。
- **生成方式**：仓库内无生成脚本（未找到）；构建记录在项目外构建产物目录（Node 脚本 `build_final.mjs` 与已渲染 `slide-*.png` 校样），该脚本不在本仓库内。
- **验证状态**：**待核实**——本轮未打开任何 `.pptx`，未做渲染或内容核对；文件名中的「精简版 / 终稿 / 最终校订版」不构成版本权威性。

### ④ 讲稿

- **实际位置**：仓库内**未找到**（`docs/deliverables/` 与 `docs/` 下无讲稿/答辩稿文件）。候选在项目外交付目录（路径不写入仓库）：`讲稿.md`。
- **候选版本**：仅见一份 `讲稿.md`（20263 B，2026-09-29 17:56），未发现其他候选。
- **生成方式**：仓库内无生成脚本（未找到）。
- **验证状态**：**待核实**——本轮未打开该文件，未核对它与 PPT、报告的口径一致性。

### ⑤ 二进制

- **实际位置**：仓库内 `bin/`（被 `.gitignore:15` 忽略，构建产物不入 Git）：`gateway.exe`（30637568 B，2026-10-02 23:15）、`baseline.exe`（9578496 B，2026-09-28 22:55）、`loadgen.exe`、`mock-backend.exe`、`gateway-audit.exe`、`gateway-cap.exe`、`gateway-cap-2FD114CD.exe`、`gateway-cap-fix-6B2AB440.exe`，另有 `gateway-cap.exe~`、`loadgen.exe~` 两个编辑器残留文件；该目录**没有** `go.exe`。项目外交付目录的源码与部署压缩包内亦含二进制，本轮未解包比对。
- **候选版本**：`bin/gateway.exe`（时间最新）；`gateway-audit.exe` 与 `gateway-cap*.exe` 为审计/实验分支候选，其差异与用途本轮未核实。
- **生成方式**：源码构建——`go build -o bin/gateway.exe ./cmd/gateway`；容器路径为 `deploy/Dockerfile` 多阶段构建（产出静态二进制 `gateway` / `mock-backend` / `loadgen` / `baseline`，运行镜像不含 Go 工具链）。本机 Go 由环境变量 `MAAS_GATEWAY_GO_BIN` 指定（仓库内不记录本机路径）。
- **验证状态**：**待核实**——本轮未运行这些二进制，未做校验和或构建来源比对；`bin/` 不入 Git，二进制本身没有版本承载。

### ⑥ 配置

- **实际位置**：仓库内 `config/`（23 个 YAML）：`config.example.yaml`（2026-10-03 19:35）、`config.docker.yaml`（2026-10-03 19:35）、`config.dev.yaml`、`config.preliminary.yaml`、`config.real.yaml`、`config.real.replica.yaml`、`config.capacity.yaml`、`config.capacity.on.yaml`、`config.capacity.off.yaml`、`config.noaffinity.yaml`、`config.nocache.yaml`、`config.nogate.yaml`、`config.routingonly.yaml`、`config.final.servicecurve.yaml`、`config.final.servicecurve.rounda.yaml`、`config.final.baseline.yaml`、`config.prediction-guard-shadow-candidate.yaml`、`config.prediction-guard-enforce-candidate.yaml`、`config.live-fanout-candidate.yaml`（2026-10-03 19:41，git 未跟踪）、`config.live-fanout-minimal.yaml`、`final.example.yaml`、`final.noaffinity.example.yaml`、`final.nocache.example.yaml`。部署环境样例：`deploy/l3-dev.env`。
- **候选版本**：样例基线为 `config/config.example.yaml` 与 `config/config.docker.yaml`；`config.*-candidate.yaml`、`config.capacity.*.yaml`、`config.final.*.yaml` 为实验/候选配置，各自对应的实验轮次与有效性本轮未核实。
- **生成方式**：手工维护（未找到生成脚本）；校验入口 `bin/gateway.exe -config config/config.example.yaml -check-config`；容器与本地启动由 `deploy/start.ps1` / `deploy/start.sh` / `deploy/docker-compose.yml` 引用（Mock 容量参数需三者同步）。
- **验证状态**：**待核实**——本轮未执行 `-check-config`，未核实哪些配置文件与任何交付包内的配置一致。

### ⑦ 部署包

- **实际位置**：仓库内 `deploy/`：`Dockerfile`、`docker-compose.yml`（2026-10-03 19:35）、`start.ps1`、`start.sh`、`prometheus/prometheus.yml`、`grafana/provisioning/`、`grafana/dashboards/`、`l3-dev.env`、`README.md`。候选打包件在项目外交付目录（路径不写入仓库）：`源码与部署.zip`、`源码与部署-交付版本-20261002.zip`、`源码与部署-交付版本-精简-20261002.zip`；项目外构建产物目录另有 `source-and-deploy.zip`（22 B，2026-09-27 20:40，大小相当于空 ZIP，本轮未解包核实）。
- **候选版本**：`源码与部署-交付版本-20261002.zip`（702564663 B，2026-10-02 20:29）、`源码与部署-交付版本-精简-20261002.zip`（34981299 B，2026-10-02 20:48）、`源码与部署.zip`（295586184 B，2026-09-30 19:55）。三者并存，**不作唯一版本断言**——文件大小与时间戳只说明存在三个候选，哪个对应当前交付状态未核实。根 `README.md:326-330` 记载 `源码与部署.zip` 打包内容「不含 `maas-gateway`，也不含任何报告、PPT 或讲稿」，本轮未解包复核。
- **生成方式**：仓库内**未找到**打包脚本；容器环境由 `deploy/docker-compose.yml` 构建（`docker compose -f deploy/docker-compose.yml up --build`，构建上下文相对该文件解析），镜像构建用 `docker build -f deploy/Dockerfile -t routecache-gateway:latest .`（见 `deploy/README.md`）。
- **验证状态**：**待核实**——未解包比对，未核实包内是否含配置样例、图件或报告，也未核实包内容与本仓库工作区未提交改动是否同步。

## DOCX 生成规则

`docs/deliverables/*.docx` 是 `tools/documents/` 的**生成物**，禁止手工编辑（`../../AGENTS.md` 高危红线：下次运行生成器会覆盖）。仓库内只登记生成源与生成命令，不登记 DOCX 正文内容。

| 产物 | 生成源 | 说明 |
| --- | --- | --- |
| `competition-plan-v1.3.docx` | `tools/documents/build_project_plan.py`（该脚本 `OUT_FILE = OUT / "competition-plan-v1.3.docx"`，见 `../../tools/documents/build_project_plan.py:23`） | 当前生成脚本指向的产物，内容即脚本内的结构化数据 |
| `competition-plan-v1.3.sync.json` | 同一脚本写出 | 记录生成器与 7 份来源文档的 SHA-256 指纹，以及 DOCX 可见正文指纹；由 `tools/documents/verify_project_plan_sync.py` 校验（见 `../../tools/documents/verify_project_plan_sync.py:20`、`../../tools/documents/verify_project_plan_sync.py:21`） |
| `competition-plan-v1.0.docx` / `competition-plan-v1.1.docx` / `competition-plan-v1.2.docx` | 同一脚本的早期产物 | 历史版本，**保留不回删**；无配套同步清单，不作版本权威性判断 |

`tools/documents/verify_project_plan_sync.py` 校验来源指纹、DOCX 可见正文指纹、L1/L2 准入的必要表述与已废弃表述四类断言，任一处单独变更都会失败；CI 也执行这一步（见 `../../tools/documents/README.md` 的「方案同步工作流」）。

## 正式版本声明

- **对外提交的竞赛方案只用 `competition-plan-v1.3.docx`**（生成脚本 `../../tools/documents/build_project_plan.py:23` 的 `OUT_FILE` 当前指向它）。v1.0–v1.2 只作历史保留，不用于提交。
- 上述其余 6 类交付物**不指认唯一正式版本**：各类存在多个候选，验证状态逐条登记在上文，一律为待核实。
- 方案 DOCX 的版本一致性**已通过校验**：2026-10-03 依次执行 `python tools/documents/build_project_plan.py`（退出码 0）与 `python tools/documents/verify_project_plan_sync.py`（退出码 0，输出 `Competition-plan sync check passed.`）。该校验覆盖生成器指纹、7 份来源文档指纹、DOCX 可见正文指纹与 L1/L2 准入／废弃表述断言。
- 本次是**同步清单对齐，不是内容改动**：重新生成前后 DOCX 可见正文指纹均为 `document_text_sha256 = cf702fc0b20f1fc0f5d8f831be701ba2ff36d73aae4027d43cb8aa59927c56da`（816 段）；文件字节数 75274 → 73831，差异来自 python-docx 重写时未保留的冗余部件，不影响正文。
- **版面校样未完成**：本轮只用 Word 自身分页统计做了程序化版面检查，**未做位图目视校样**——本机没有 PDF 转位图工具（`pdftoppm`、`magick` 不存在，Python 的 `pdf2image` 与 `PyMuPDF` 均未安装），无法生成 `tmp/docx_render/page-*.png` 供 `../../tools/documents/make_contact_sheets.py` 拼版。
- 提交前仍需运行 `git diff --check`（见 `../../tools/documents/README.md` 的「方案同步工作流」第 5 步）。

## 生成与校验

```powershell
python tools/documents/build_project_plan.py        # 重新生成 v1.3 与其 sync.json
python tools/documents/verify_project_plan_sync.py  # 校验来源指纹、DOCX 正文指纹与缓存语义断言
python tools/documents/make_report_figures.py       # 结构示意图 fig-01…fig-05
python tools/documents/make_result_figures.py --conditions "<本次实际运行参数>"   # 实测结果图 fig-06…fig-11
```

固定依赖见 `../../tools/documents/requirements.txt`；生成脚本的用法、环境变量与维护要求见 `../../tools/documents/README.md`；文档地图与提交规则见 `../README.md`。
