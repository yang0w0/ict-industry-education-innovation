# Architecture Records

在此处保存架构图、接口契约、数据流和架构决策记录。每个重要决策使用 `adr-YYYYMMDD-short-title.md` 命名，并说明目标、约束、决策、替代方案、影响、迁移和回滚。

## 决策记录（ADR）

| 文件 | 决策 | 状态 |
| --- | --- | --- |
| [adr-20261029-metric-scope.md](./adr-20261029-metric-scope.md) | 裁定 TPOT 与 TTFT 的验收口径（采用全量平均客户端 TPOT，撤回 NEW P99 与整体 P99 两种自行加限定的口径） | 已采纳 |
| [adr-20261029-first-token-routing.md](./adr-20261029-first-token-routing.md) | 首字优先调度作为可选策略 `routing.strategy: first_token`，默认仍为加权策略 | 已采纳 |

## 其他记录

| 文件 | 内容 |
| --- | --- |
| [2026-09-22-competition-plan-alignment.md](./2026-09-22-competition-plan-alignment.md) | 实施方案与赛题的对齐记录 |
| [config-schema-planned-v0.yaml](./config-schema-planned-v0.yaml) | 规划中的配置 schema |
