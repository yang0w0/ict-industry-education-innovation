# MaaS Smart Gateway

用于“中国电子杯”第三届高校 ICT 产教融合创新大赛赛题七的工程仓库。项目目标是构建一个可独立部署的 MaaS 智能网关，提供 OpenAI 兼容接入、动态路由、多级缓存、故障隔离、可观测性与可复现实验能力。

当前仓库处于**工程基线与材料归档阶段**：赛题和首版实施方案已归档，目录、协作约定、配置规范和 AI 读取规则已建立；业务代码、容器编排和自动化流水线将在后续迭代中补充。

## 快速定位

| 内容 | 位置 |
| --- | --- |
| 赛题原文 | `docs/reference/competition-problem-07-maas-smart-routing-and-multilevel-cache.pdf` |
| 当前实施方案 | `docs/deliverables/competition-plan-v1.0.docx` |
| 项目约定 | `docs/governance/project-standards.md` |
| 路径与命名规则 | `docs/governance/path-and-naming-standard.md` |
| AI 协作入口 | `AGENTS.md` |
| 目录说明 | `docs/README.md` |
| 脱敏配置示例 | `config/config.example.yaml` |

## 跨设备路径规则

本仓库禁止把相对路径、个人用户名、盘符或临时目录写入源码、脚本、配置、文档和自动化定义。每个执行环境必须先设置并解析绝对路径环境变量 `MAAS_GATEWAY_PROJECT_ROOT`。详细规则见 `docs/governance/path-and-naming-standard.md`。

PowerShell 示例：

```powershell
$env:MAAS_GATEWAY_PROJECT_ROOT = (Resolve-Path 'D:\your\absolute\repository\path').Path
```

首次运行前，请根据 `config/config.example.yaml` 创建本机私有配置；任何密钥、令牌、真实模型地址和个人路径都不得提交到 Git。

## 计划中的模块

| 模块 | 目录 | 职责 |
| --- | --- | --- |
| 网关入口 | `cmd/gateway` | 服务启动与依赖装配 |
| 核心实现 | `internal` | API、调度、缓存、后端适配、韧性机制 |
| 配套服务 | `services` | Mock 模型、Embedding 等独立服务 |
| 部署 | `deploy` | Docker、Compose、环境与运维定义 |
| 验证 | `tests`、`docs/experiments` | 自动化测试、压测与实验记录 |
| 交付材料 | `docs/deliverables` | 报告、图表、视频脚本的正式版本 |

## 贡献与发布

开始开发前阅读 `CONTRIBUTING.md`、`AGENTS.md` 与 `docs/governance/project-standards.md`。提交前至少完成格式化、静态检查、相关测试和敏感信息检查。版本变化记录在 `CHANGELOG.md`。

本地 Git 已初始化，尚未创建远程仓库、尚未提交、尚未上传。后续创建 GitHub 私有仓库后，只需添加远程地址并推送 `main` 分支。

## 仓库维护基线

项目现已提供代码所有者、Issue 表单和仓库卫生检查工作流。运行前环境与制品位置规则见 `<absolute-project-root>/docs/operations/local-development.md`；上传前检查清单见 `<absolute-project-root>/docs/governance/repository-readiness.md`。
