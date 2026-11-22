# 答案写入与再次命中闭环交付

2026-11-13。结果：**显式启用 answer_guard 的开发功能闭环通过**。封存 v7 仍有可复现的 SSE 错误写入和再次命中；本交付修复原始 SSE 在归一化前丢失完成/错误依据的问题。原库、缓存主线和路由主线均未修改。窗口已归还，见 `WINDOW-RETURN-01.md`。

## 版本与补丁

| 项目 | SHA256 |
| --- | --- |
| 输入 v7-repro-02 source.zip，829 文件 | `3abed1fb949873c15c65d8723bb68ab4a32b4589538a53fee2d79bfc4706f8f3` |
| 输入 v7 二进制（历史绑定，本线不以它代替源码重测） | `a5fe0bc09ae6a2456d6fb9dba8425e332b7c4288ae23e7ad925d154e80c5673b` |
| 交付 `delivery/source.zip`，831 文件 | `63f4d5ae6d031f31d88277a79cbb0b8d1c86aa18b01222749ac07e366b20b3d9` |
| `delivery/changes.patch` | `fc98778027de71cdadd9f7a4b693a70b97f75ecfd593bfd3c58e3e02c3aec66a` |
| 本线新构建 `delivery/gateway.exe` | `0b2c6ea297845cd0e48ae37d0667e507bbbc62933183ced98cf973aab22d892e` |

这是封存源码 SHA 版本，无新 Git commit。`delivery/EXPORT.json` 记录全部文件 SHA、8 个变更文件及换行恢复；完整测试、race 与交付 ZIP 的 831 文件 SHA 图完全一致。补丁在第二个干净 v7 副本上应用后逐文件全部复现。首次补丁校验遗漏 cache.md 的 CRLF 恢复而失败，副本保留，`apply_delivery.py` 已补全显式恢复。

生产改动仅 M11 的 `cache_handler.go`、`cache_stream_envelope.go`、`server.go`，以及 M8 `semantic_answer_guard.go` 的只读开关 accessor；另外是开发回归、两份契约和 CHANGELOG。无阈值、输出答案、题号、GT 或 Mock 前缀特判，无依赖或路由算法修改。

## v5/v7 与原始失败链复核

已核对 v5 source.zip 的 SHA `f17a09ea15efbe2f85a2460a3bc09a453ae67672bcbfb89abfe4bd1b370c9801`、既有回归收据与选定源码 SHA；v5 的 HTTP/SSE 守卫测试在 v7 中字节相同。v7 已将守卫私有单位语法与共享检索隔离，并增加整数格式限制。复核绑定及历史原件副本见 `evidence/context/REVIEW.json`、`v5-results.json`、`v7-EXPORT.json`。

`original-FAILURE-ANALYSIS.json` 仍是 REPEAT-00774 因 lifecycle_mutation 回源并写入非答案，REPEAT-00954 之后 L3 重放同一正文；当轮删除为 0，不能归因于淘汰改变 margin。本线沿封存的公开开发反例重放，未读独立盲测。v7 既有 M8 单测证明关闭守卫时坏链可复现、启用时坏写入/旧坏项读取被拒绝，合法项可重用；本线补上实际 gateway HTTP→普通 HTTP Adapter→origin HTTP 的完整链，并运行真实 M8 异步画像及真实检索/评分流程，依赖为确定性开发 HTTP 夹具。

## 基线失败与修复行为

正确夹具的基线 `evidence/baseline-20261113-133457/` 实证：

- 13 个 SSE 反例在首次回源后被写入、第二次精确重放：缺 finish、错误帧、stop 后错误、非法 JSON、length 后覆盖成 stop、工具字段、错误角色、错误 index、先 stop 后正文、多 choice、重复正文键，以及 HTTP 500/403 携带看似正常 SSE。
- 不完整 SSE 还被发布给 complete_replay 等待者。
- 合法无空格 data/DONE 与多行 data 原先不能再次命中。
- HTTP 格式/数值/单位/错误反例、原始坏链拒绝、合法原始题→改写 L3，以及请求取消恢复在 v7 已通过；没有把已有通过项宣称为新增漏洞。

修复在守卫启用时，先按 SSE 事件合并 data，校验单普通文本 choice、index=0、assistant 角色、明确唯一 stop→DONE、元数据一致性与字段无歧义。错误/非法/不支持的回答字段、工具、多 choice、缺终止或结束后正文不写任何缓存，也不 Complete 给等待者；源响应继续交付当前请求。不会将缺 finish 合成为可通过守卫的 stop。合法 CRLF、注释、usage 尾帧、finish-only、无空格及多行 data 保留；M11 识别无空格 DONE。

非 2xx SSE 在所有模式禁止写缓存。complete_replay 的已取消请求不写入；live_fanout 保留独立 producer 的取消语义。严格原始帧检查通过 M8 `AnswerGuardEnabled()` 只读 accessor 限定在启用守卫的模式，默认关闭仍保留原提取兼容行为。初版误将严格模式作用于默认关闭/live 路径的失败已保留，随后完整回归通过。

## 通过与未测项

机器可读总收据 `RESULT.json`；逐用例前后结果 `evidence/CASE-MATRIX.json`。矩阵是 Go 断言的实际结果，成功路径不伪造额外原生流量记录或延迟统计。

| 验证 | 结果/证据 |
| --- | --- |
| 新 HTTP/SSE 闭环 | 38 个叶用例，44 个 test/subtest 事件全部通过；`candidate-20261113-133945`，最终版本亦经 full/race 重跑 |
| 原始坏链→合法首次回源→改写 L3 | HTTP、SSE 均通过；断言首次合法回源后画像成功，改写命中 L3 且 origin 总调用保持 3；改数值请求再回源 |
| 合法重复/取消恢复/等待者 | 6 种合法 SSE 格式连续 3 次；HTTP/SSE 取消后拒绝复用并恢复合法命中；4 个完整回放等待者场景通过 |
| 既有守卫定向 | 21 个 test/subtest 事件通过，矩形数值/单位/输出合同/上下文/旧项/版本围栏不变 |
| 全仓 Go | `full-20261113-134033`：3097 pass、23 skip，0 fail（计 test/subtest 事件）；go build ./...、新二进制构建通过 |
| 结构门 | 通过；独立 `structure-source/` 加入已封存的 46 项原文档支持件，原 native 源不变；`STRUCTURE-SUPPORT.json` 记录绑定 |
| Windows race | `race-20261113-134240`：68 个 test/subtest 事件通过；使用原线验证过的 GCC 16.2.0 ASCII 路径与固定链接参数 |
| 补丁复算 | `delivery-apply-check-02/` 全部 831 文件 SHA 与交付一致 |

所有初始/中间失败未删除：首轮取消夹具未读取 HTTP 请求体而超时；第一候选 no-space DONE 失败；首次 full 的默认关闭/live 兼容失败；默认 MinGW 的运行库入口错误，以及展开 GCC junction 为 Unicode 路径的链接错误。详情在 `RESULT.json.retained_failures`。

23 项既有跳过涉及外部 Redis/共享亲和、未配置外部语料及选择性诊断；不冒充这些功能已测。**本线未启动独立 gateway/Qdrant/model 服务或运行原 `tests/run-all.ps1`**，该项应由功能集成线在新组合版本上运行；本交付的 HTTP 测试使用真实网络传输与 handler，但语义依赖是开发夹具。多副本、生产模型事实准确性和真实性能未由本线验收。

守卫仍默认关闭，集成需要显式 `cache.l3.answer_guard.enabled=true`、`max_answer_bytes=4096`、L3 enforce、singleflight complete_replay；独立验证先关闭新 eviction/query_memo，原 score=.7/margin=.06 保持。矩形面积/周长/对角线平方只在完整解析且无未证明上下文时 math_verified；一般事实与整数计算仍可能仅 schema_only，**没有消灭任意上游幻觉的结论**。没有正式 D/G 压测，因此 TTFT P99/平均 TPOT 的 40%/30% 或冲刺 50%/40% 目标在本线均为 NOT_RUN。

## 可重复入口与集成

脚本从自身位置定位私有根；不要把测试收据里的个人路径写回生产源码。只有取得新窗口后才再次编译或启动测试：

```powershell
python -B run_validation.py --phase baseline --grant-file <有效窗口回执> --go <Go1.27.4>
python -B run_validation.py --phase candidate --grant-file <有效窗口回执> --go <Go1.27.4>
python -B prepare_structure.py
python -B run_validation.py --phase full --grant-file <有效窗口回执> --go <Go1.27.4>
python -B run_validation.py --phase race --grant-file <有效窗口回执> --go <Go1.27.4> --gcc-root <已验证ASCII-GCC16.2.0根>
python -B finalize_evidence.py
```

`run_validation.py` 的 baseline 每次展开干净 v7 并仅加入相同新测试，绝不混入候选生产代码；日志和完整源码 SHA 随次封存。批次各阶段保持窗口，最终释放由协调负责人核验后写回执，脚本不操作两条主线的窗口。

直接展开 `delivery/source.zip` 可保留全部字节；或先把 v7-repro-02 解压到一个新的、自己的目录，再运行 `python -B apply_delivery.py <该干净v7目录>`。脚本核对原文件 SHA、规范旧 cache.md 换行、git apply、恢复候选 CRLF，最终核对全部 SHA。不要直接覆盖路由集成树的 server.go：其自有更改与本补丁同文件，须基于封存 v7 做三方合并，绑定新的组合源码/二进制 SHA 后再测。回退使用本线输入 v7 封存件；关闭 answer_guard 会恢复旧内容守卫边界，不能将其视为同等正确性保证。

供原负责人直接执行的后续提示词另见 `NEXT-PROMPT.txt`；此提示词不授予新窗口或发布权限。
