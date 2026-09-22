# Contributing

## 开始前

阅读 `AGENTS.md`、`README.md`、`docs/governance/project-standards.md` 和 `docs/governance/path-and-naming-standard.md`。本项目采用 GitHub Flow：从 `main` 创建短生命周期分支，通过 Pull Request 审核后合并回 `main`。

建议分支格式：`type/issue-or-scope-summary`，例如 `feat/smart-router`、`docs/deployment-guide`、`fix/cache-key`。

## 提交约定

提交信息采用 Conventional Commits：`feat:`、`fix:`、`docs:`、`test:`、`refactor:`、`chore:`。一次提交只解决一个可审查的逻辑单元；不要混入格式化噪音、二进制临时文件或无关重排。

## Pull Request 要求

Pull Request 必须说明目标、实现范围、验证结果、配置影响、性能或安全影响，以及回滚方式。涉及实验数据时，记录数据生成命令、环境版本、随机种子和指标口径；原始大文件使用受控存储，不直接提交。

## 必做检查

提交前检查：代码格式化、语言静态检查、相关单元测试、集成或 Mock 验证、配置脱敏检查、跨设备路径检查和文档同步。新代码尚未接入统一命令前，在 PR 中明确写出实际执行的命令和结果。
