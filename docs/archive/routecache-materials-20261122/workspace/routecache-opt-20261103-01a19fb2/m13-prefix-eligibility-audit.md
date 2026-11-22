# M13 prefix eligibility audit — 2026-11-03

结论：固定 Mock 原本已支持自动前缀缓存，且两面已开启；没有发现能在不改变冻结输入/后端条件的前提下，让当前 NEW 获得 prefill 复用的未用接口。本结论不证明任意网关优化不能达标。

## 范围与出处

只读 M13 owning 实现 `services/mock-backend/main.go`、M13/M9 接口文档、总纲和既有证据；未读其他模块实现。源码 SHA256 为 `249dee8be2ee35164b4bfc9c1d87998e48dff118de201095ffa28a7a2411ddaa`，与 `mock-curve-bound-audit.json` 记录一致。源码当前未修改；工作树中其他模块已有改动保留。

以下行号相对集成仓库；证据路径相对本文件目录。没有网络、服务操作、测试、构建或压力；仅新建本报告。

## 原始支持与限制

- `main.go:404–449`：`prefixOf` 只拼接除最后一条消息以外的字符串内容并加换行，哈希后查本实例 FIFO 缓存。容量非正或 key 为空则直接返回，且不增加 queries。单消息请求必为空；同一条 user 文本的子串不会被独立复用。
- `main.go:642–653,668–683`：默认 prefill 为 `base + floor(prompt_units/100)*base/4`；有效 prefix hit 才乘 factor，然后真实等待该模拟 prefill 时长。因此有效命中减少的是后端模拟 prefill 等待，不是提前伪发正文。它不是实际模型 KV 计算证据。
- `main.go:291–297,550,1366–1369`：请求只解析 model/messages/stream/temperature/max_tokens；读取的请求头为关联用 `X-Request-Id`。未提供 prefix ID、KV 导入、prefill-only、显式命中或单消息子前缀 API。响应阶段头只遥测既有等待，不启动缓存或减少等待。
- `main.go:1284–1287` 与 M13 参数契约：原始默认 capacity=64、factor=0.25；冻结两面命令亦为这两个值，不是 O 可单边启用的新能力。`/admin/config` 不提供 prefix 预填充；reset 同时清缓存和统计，有在途时拒绝。
- M9 契约只提供提取、亲和目录和软提示；目录记录不能把不存在的后端可复用前缀变成命中。M13 的简化提取与 M9 完整规则并非所有输入上逐字等价，不能扩大源码注释中的“一致”保证。

## 当前证据与缺失

`mock-curve-bound-audit.json` 已闭合 NEW 32768 条，全部 MISS、prefill_rule=120ms。直接复核 `round-001/screen/batches/c1024-l3/native-snapshots/after/mock-metrics.txt`：queries=0、hits=0；文件 SHA256=`ff148fd2f86c7ee1ff55f2aff6b16a56445e100688f051938ac106bb837fa28d`。结合 capacity=64，说明本闭合面没有进入非空前缀查询；“原始已支持”不等于“当前工作负载可用”。

本审计未读取网关亲和实现/配置，不据此断言其关闭或存在实现缺陷；未重新逐条解析冻结 payload，也未重新建立源码到二进制构建证明，后者沿用既有 manifest 审计。快照零命中不代表其他工作负载永远不能命中。

## 公平性与可检验机会

合法机会仅限冻结输入本来含共享历史、既有同一实例已自然服务过它，网关在相同后端资源/初态下改善亲和路由；无需修改 Mock。但当前冻结 NEW 无此证据，单节点也没有跨实例亲和选择收益，故不建议以 prefix 为当前新候选发压。

增加 system/历史、拆分重排 messages、伪造共享前缀、改变输入或输出、单边预热/容量/factor/延迟公式、开启新的单边 Mock feature，均改变本轮冻结条件，不合规。不得把提前合成 SSE、答案回放、L1/L2/MERGED 混入 NEW 当成后端生成加速。

即便其他合法输入上 hit 将120ms降至30ms，直接作用也只减少90ms prefill；不直接改变 queue 或每步 decode。在既有高在途轨迹下，首正文仍含约800ms queue和首8步约256ms。该比较只在固定轨迹假设下成立；网关改变在途会使假设失效，不能据此宣称所有候选不可能。prefix 本身不缩短 NEW 首末正文 decode 窗口；任何间接占用变化都需新证据。

未证明 TTFT P99≥50%、all-request mean TPOT≥20%、NEW 首末正文 P99≥30% 中任一目标达成；R2 失败结论不被本报告覆盖。
