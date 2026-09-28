# Changelog

- 常规运行配置统一默认启用 ECHO-32（L3）`enforce`：真机单/双副本与初赛配置改用必填环境变量提供知识版本、Embedding、Qdrant 和 Reranker，查询预算保持 80ms；只有明确命名的 L1/L2 消融基线仍关闭 L3。

本文件遵循 Keep a Changelog 的结构，并采用语义化版本管理。

## [Unreleased]

### Added

- 新增默认关闭的 TPOT 感知路由实验项：网关仅从成功流式响应的真实 usage 计算并平滑每 Token 时延；配置 `routing.weights.tpot: 0` 保持原调度基线，正权重须先经固定轨迹 A/B 验证。

- 新增 ECHO-32 的受控 576 行验收语料、生成器、结构/槽位自检和支持 calibration/test 分区的 HTTP 黑盒验收器；正式门禁同时检查 recall、precision、错误命中率、查询 P95 与冷态净收益。

- 完成缓存一致性闭环：`models[].cache_revision` 成为版本权威来源；版本切换先安装缓存围栏，拒绝旧在途请求回写；Redis L2 通过 Pub/Sub 定向失效各副本 L1。恢复目标 revision 后 reload 即可安全回滚，并补齐单元与可选真实 Redis 跨副本测试。

- L1 新增有界 TinyLFU 条件准入：推理结果先写 L2，L2 → L1 必须满足近期频率门槛并与 LRU 尾部候选比较；新增可配置开关、最小频率、计数器宽度和老化周期，以及准入/拒绝统计与单元测试。无条件写 L1 保留为显式消融基线。

- 建立 GitHub 仓库基线、工程目录、AI 协作规则、跨设备路径规范、配置模板与交付材料归档。
- 添加代码所有者、Issue 表单、仓库卫生 CI、相对路径优先的本地开发说明和文档工具固定依赖清单。
- 合入 RouteCache Gateway 实现（提交 `cd78c7b` + `1837d9b`）：网关入口、Mock 后端、多级缓存、动态路由、前缀亲和、可观测性、限流与重试，以及压测工具和三套验证脚本。
- 新增 `MAAS_GATEWAY_GO_BIN`、`MAAS_GATEWAY_LLAMA_EXE`、`MAAS_GATEWAY_LLAMA_MODEL` 三个可选绝对路径环境变量，供脚本与真机相位使用。
- 建立「模块边界 + 接口文档」协作体系：新增总纲 `docs/INTERFACES.md`（含模块地图、铁律、任务路由表、数据流、已知契约偏差、文档索引与固定骨架），以及 `docs/interfaces/` 下 17 份模块接口文档（每份固定四段：职责与边界 / 对外接口 / 禁止事项 / 变更记录）。目的是让「只做某一个模块的改动」变成只读自己模块 + 按接口文档调用别的模块，而不必通读全仓源码。
- 补全 agent 入口：`AGENTS.md` 重写为唯一权威入口（模块边界列为第一条规则），并新增 `CLAUDE.md`、`.github/copilot-instructions.md`、`.cursor/rules/module-boundaries.mdc`、`.clinerules`、`.windsurfrules` 五个薄壳，薄壳只放最小规则 + 指向 `AGENTS.md`，不复制规则正文。
- 新增零依赖结构校验工具 `tools/structurecheck`（含 7 个单元测试 `main_test.go`）：校验总纲与各模块接口文档的必需章节、源码边界声明头、agent 薄壳，以及 Markdown 链接与锚点可达；根目录只从 `-root` 或 `MAAS_GATEWAY_PROJECT_ROOT` 取并校验为绝对路径，刻意不提供「从当前目录往上找」的兜底。
- 新增 `tests/structure-gate.ps1`，把结构校验挂进 `tests/run-all.ps1` 的第 1 项（纯静态检查，排在所有需要服务的套件之前）。
- 新增 `tools/README.md` 工具模块说明，并在 `tools/structurecheck`、`deploy/README.md`、`tests/README.md` 顶部补「模块边界声明」头。
- 建立 D1–D11 契约偏差审计记录，后续修复状态与处置依据统一维护在 `docs/INTERFACES.md`。

### Changed

- 按 `docs/governance/project-standards.md` 与 `docs/governance/path-and-naming-standard.md` 归置目录与命名：配置目录 `configs/` 归并为 `config/`；Mock 后端由 `cmd/mock-backend/` 移入 `services/mock-backend/`；看板 JSON 归入 `deploy/grafana/dashboards/`；初赛报告模板移入 `tools/documents/templates/`；`tests/` 下 PowerShell 脚本统一改为小写 kebab-case。
- 网关 `-config` 改为仓库相对路径优先：优先使用 `MAAS_GATEWAY_PROJECT_ROOT`，未设置时从 `bin/` 中的可执行文件位置推导项目根，最后在运行时解析为绝对路径。
- 历史且不兼容当前网关的配置 schema 移至 `docs/architecture/config-schema-planned-v0.yaml`；架构决策记录统一为 `docs/architecture/2026-09-22-competition-plan-alignment.md`。
- 用户面向的文档命令与仓库内引用改为相对项目根的可移植路径；项目外工具、模型和制品根才要求环境变量提供绝对路径。
- 压测工具 `-out-dir` / `-csv` / `-trace` / `-trace-out` 统一落到 `MAAS_GATEWAY_ARTIFACTS_ROOT` 或可执行文件同级的 `artifacts` 绝对目录，不再写入当前工作目录。
- `deploy/docker-compose.yml` 的构建上下文与仓库内挂载源改为相对 Compose 文件位置解析，不再要求每台设备填写仓库绝对路径；`Dockerfile` 与启动脚本的构建目标改用 Go 模块路径 `maas-smart-gateway/...`。
- `go.mod` 的 `go` 指令由 `1.27.1` 放宽为 `1.27`：补丁版本不引入语言特性，钉死补丁会让装有 1.27.0 的机器直接拒绝编译。
- 仓库卫生 CI 增加必需文件清单校验，并新增一条检查：源码、脚本、编排与运行配置中出现本机盘符绝对路径或用户家目录时直接失败。
- 14 个代表性源码文件顶部加入「模块边界声明」头注释（模块 ID / 职责 / 允许与禁止的改动范围 / 接口文档路径 / 改接口需同步哪份文档），让直接打开源码的人也能看到边界与契约入口。
- `docs/README.md` 文档地图增加 `INTERFACES.md` 与 `interfaces/`，并写明协作方式：只改自己模块时读本模块接口文档 + 总纲，不要通读其他模块源码。
- CI 从 4 步增至 5 步：新增 `Set up Go`（`go-version-file: go.mod`，避免 CI 与本机两套 Go 版本）与「结构校验」步；必需文件清单从 18 项增至 21 项（加入 `docs/INTERFACES.md`、`tests/structure-gate.ps1`、`tools/structurecheck/main.go`）。
- `tests/README.md`、`deploy/README.md`、`tools/README.md` 顶部补模块边界声明；`tools/README.md` 增补结构校验的用法。

### Fixed

- L3 语义缓存新增 system/developer `prompt_scope` 双重围栏，并以类型化关键槽位比较金额、日期、单位、版本、层级、接口、型号、产品、等级、实体、专有值和否定；避免将提示词误作证据，或跨关键取值回放答案。
- 调试缓存/实例 reset 改为必须使用管理密钥；Mock 指标标签可由 `collector.metrics_label_filters` 显式对齐，避免默认示例因 `model_name` 不一致而丢弃所有 vLLM 指标。

- 完成 D1–D11 契约偏差修复：补齐配置样例、统一 Go module 命名、记录实例错误、规范 GPU 比例指标与缓存状态枚举、修正上下文预算单位和默认值说明，并统一 Mock 容量参数为 `queue-threshold=16` / `max-inflight=200`；相关看板、脚本、测试和接口文档同步更新。
- 修正文档联系表工具在归档后的默认制品目录，并拒绝相对输入路径。
- 移除 `tests/`、`deploy/` 与 `config/config.real*.yaml` 中写死的本机路径（共 11 个文件、约 30 处），仓库内路径改为从脚本自身推导的项目根解析，换机器、换盘符后行为一致。
- 移除 `tests/` 下对当前工作目录的隐式依赖（`.\bin\...`、`artifacts/...`、`(Get-Location).Path`），改为相对已确定的项目根解析。
- 修正 12 个压测脚本中的 `loadgen.exe` / `gateway.exe` / `baseline.exe` 错误名称，并清理 PowerShell 脚本改名后的过期引用。
- 修正 PowerShell `Start-Process` 在项目路径含空格、中文或括号时拆分 `-config`、CSV 和模型路径的问题。
- 补回 README 中被覆盖掉的「跨设备路径规则」章节，并补齐被误删的环境变量说明。
- 清理误入版本库的 Python 编译产物 `tools/documents/__pycache__/`。
