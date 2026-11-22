# 对外交付产物与答辩材料

## 当前保留材料

本目录登记实际保留的候选，不以文件名或历史通过记录认定当前提交已验收。赛题与评分要求见 [赛题原文](../../../../../../reference/competition-problem-07-maas-smart-routing-and-multilevel-cache.pdf)。

| 类别 | 实际位置 | 状态与用途 |
| --- | --- | --- |
| 竞赛方案 | [competition-plan-v1.3.docx](https://github.com/yang0w0/ict-industry-education-innovation/blob/59734f085fee3d23ca20729aedc66e39b7a5e815/docs/deliverables/competition-plan-v1.3.docx) 与 [同步清单](https://github.com/yang0w0/ict-industry-education-innovation/blob/970edd4ddaa3aff29a09a8329159953066c6bf10/docs/deliverables/competition-plan-v1.3.sync.json) | 当前生成器指向的方案版本；提交前核对来源同步与版面 |
| 设计报告 | [设计报告.md](../../../../../../../deliverables/%E4%BA%A4%E4%BB%98%E7%89%A9/%E8%AE%BE%E8%AE%A1%E6%8A%A5%E5%91%8A.md) | 历史候选，内容与当前实现的一致性待核对 |
| 测试报告 | [测试报告.md](../../../../../../../deliverables/%E4%BA%A4%E4%BB%98%E7%89%A9/%E6%B5%8B%E8%AF%95%E6%8A%A5%E5%91%8A.md)、[测试报告.pdf](../../../../../../../deliverables/%E4%BA%A4%E4%BB%98%E7%89%A9/%E6%B5%8B%E8%AF%95%E6%8A%A5%E5%91%8A.pdf) | 历史候选，两份是否同源及数字是否仍适用待核对 |
| PPT | [决赛答辩-30页精简版-终稿.pptx](../../../../../../../deliverables/%E4%BA%A4%E4%BB%98%E7%89%A9/%E5%86%B3%E8%B5%9B%E7%AD%94%E8%BE%A9-30%E9%A1%B5%E7%B2%BE%E7%AE%80%E7%89%88-%E7%BB%88%E7%A8%BF.pptx) | 保留的一套答辩候选；“终稿”文件名不表示已按当前提交重新验收 |
| 讲稿 | [讲稿.md](../../../../../../../deliverables/%E4%BA%A4%E4%BB%98%E7%89%A9/%E8%AE%B2%E7%A8%BF.md) | 历史候选，须与所用 PPT 及有效证据逐项对应 |
| 二进制 | 源码构建产物或已核验部署包 | 仓内不跟踪本机构建二进制；实际包须另记构建提交、SHA256 与运行回执 |
| 配置 | `config/`，用法见 [部署接口](../interfaces/deploy.md) | 按实际演示路径选择并核对，不把实验配置默认当作交付配置 |
| 部署包 | [部署说明](../../deploy/README.md)及其容器、本地启动文件 | 包存在或脚本存在不等于实际部署通过 |

补充审计材料：[缓存重复语义审计](../../../../../../../deliverables/%E4%BA%A4%E4%BB%98%E7%89%A9/cache-hit-repeat-semantics-audit.md)、[语义缓存借鉴与验证报告](../../../../../../../deliverables/%E4%BA%A4%E4%BB%98%E7%89%A9/%E8%AF%AD%E4%B9%89%E7%BC%93%E5%AD%98-%E5%80%9F%E9%89%B4%E8%90%BD%E5%9C%B0%E4%B8%8E%E9%AA%8C%E8%AF%81%E6%8A%A5%E5%91%8A.md)。既有报告图件保留在 `deliverables/交付物/figures/`；可再生成的结构和结果图件见 `assets/figures/` 与 `tools/documents/`。

## 证据边界

PPT、讲稿和报告是既有历史候选，本次文件清理未重新验证其中的性能主张。Mock 工作单位、真实模型 token、接收时序估算及缓存回放必须分别说明；旧百分比、少量样本或不同环境的结果不能直接作为当前竞赛达标结论。当前实验方案与证据索引见 [实验目录](../../../../../../../experiments/README.md)和 `docs/experiments/`。

旧 DOCX 版本、旧 PPT、过时答辩入口及旧性能结果已移出当前项目，保存在项目外清理备份中。原始结果和失败证据按清理回执的路径映射保留，不通过删旧材料改变历史有效性。

## DOCX 生成与校验

`competition-plan-v1.3.docx` 由 [build_project_plan.py](../../../../../../../tools/documents/build_project_plan.py)生成；修改内容须改生成源，禁止手工编辑生成物。生成器同时写出 `competition-plan-v1.3.sync.json`，记录来源文件与 DOCX 可见正文的 SHA256。

```powershell
python tools/documents/build_project_plan.py
python tools/documents/verify_project_plan_sync.py
git diff --check
```

同步校验覆盖生成源指纹、DOCX 正文指纹及缓存语义断言；它不替代版面检查、运行测试或性能验收。固定依赖、图件工具和生成约定见 [材料工具说明](../../../../../../../tools/documents/README.md)。
