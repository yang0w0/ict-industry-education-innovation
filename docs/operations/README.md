# Operations Documentation

在此处保存部署前置条件、环境变量、端口清单、启动验证、监控、备份、故障演练和回滚手册。仓库内位置使用可移植的仓库相对路径；项目外位置通过已校验的绝对路径环境变量注入。任何命令都不得依赖调用者的当前工作目录。

| 文档 | 内容 |
| --- | --- |
| [deployment-and-usage.md](deployment-and-usage.md) | **部署与使用指南**：系统组成与端口、环境要求、三条部署路径、配置详解（含 L3 启动门槛）、命令行参数、七层验证、业务与运维接口用法、可观测性、压测工具、六面消融复现、故障排查表、跨机迁移清单、停止与清理 |
| [local-development.md](local-development.md) | 本机开发的环境变量与产物位置约定 |
| [final-competition-runbook.md](final-competition-runbook.md) | 迁移到组委会真实推理集群的现场流程（预检、正式 A/C 对照） |
| [visualization-handoff.md](visualization-handoff.md) | 可视化材料交接说明 |

