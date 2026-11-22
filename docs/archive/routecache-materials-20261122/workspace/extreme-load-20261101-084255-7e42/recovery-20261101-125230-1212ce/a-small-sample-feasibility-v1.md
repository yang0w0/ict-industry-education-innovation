# cov-06 O 1.6 RPS / 60 s 全 NEW 窗口：资格采样预测候选

结论：拟设独立 diagnostic execution_id，1.6 RPS ×60s，使用新冻结的输入身份和单独预算，不占用既有 cov-06 O 或其矩阵预留、不计 144 项矩阵窗口。以同速 O600 已观测较大峰值及原余量构造经验候选有可审查依据，尚待 C 独立裁决及目标运行前逐项资格确认。诊断若获准执行，独立保守计费 60+10=70 s；不是缩短正式观察、不是 cov-05 或 cov-06 的替代，更不构成性能通过。

## 窗口与输入绑定

拟议诊断的 candidate-1、warm/short/steady、O、8/5 RPS、60 s、miss、seed 2026110101 以现有 `main/finite-windows/f1-l1-cov-06-r1-o.json` 作规格参考；不得消费该矩阵执行身份。参考 `main/finite-inputs/l1-cov-06/manifest.json`：4 source +64 warmup +96 formal NEW =164 个物理计划请求。离线逐条比较证实 formal 96 条 prompt 与 cov-05 formal 前 96 条逐字、按序一致，at_ms 重新映射至 1.6 RPS，末条在 59,375 ms；两者 source、warmup trace 分别均绑定 SHA `892e6b75363b11cf36f5ac0bfb8380736b16f5ac0bfb6489df666013c3e6f6e4b028acd1f3704f2`、`d5fbf9fcf6fdfcf5713a8dda0534474871ce6ff7b8b6489df666013c3e6e73de`。formal trace SHA `7d32c6df95804dfa8138e7a7b740f4ea650f700d56e8c37881e3e22bc6272bc1`。参考输入中的 NEW 不证明实际 MISS 或全部完成；96 formal 样本少于 screen 100 的指标最低样本，只用于诊断来源/工具/资源，不可据此宣布性能通过。诊断须以新 execution_id 和新 manifest 单独冻结相同内容及其 hash，不使用 cov-06 运行身份。

## 同速两项比较及预测候选

| 观察范围 | O60 混合 cov-01 | O600 混合 low r1 | 本窗口 |
| --- | --- | --- | --- |
| rate / formal | 1.6 RPS / 60s | 1.6 RPS / 600s | 1.6 RPS / 60s |
| source+warm+formal | 4+64+96=164 | 4+64+960=1028 | 4+64+96=164 |
| formal nominal NEW | 48 | 480 | 96 |
| 完整有效回执 max allocated | 126,548,104 B | 546,658,424 B | 未观测 |
| source audit decoded consumed | 17,372,619 B | 486,735,870 B | 未观测 |

两个参考均为现有闭合结果；`b/low-formal-storage-growth-review.json` 记录 resources/source evidence valid、原实例退出，非实时分配完整轨迹；长窗部分 monitor 快照有扫描错误和空值，不应用其部分值替代完整回执最大样本。O60 cov-01 的 source/warm trace 与本窗哈希相同；两者 formal 条件与实际命中不同。O600 同速但长十倍、混合，目标全 NEW 的新增身份率为其两倍；长窗 NEW 总数为目标五倍。

独立单窗经验保守候选：全目录 allocated 估算 `546,658,424 B`（取同速两个已闭合点的较大整体样本，覆盖其已采到的 startup、native、Qdrant、observer、日志和压缩重叠，不另加其组件）；预留 audit `117,440,512 B` 和 finish `67,108,864 B`，合计 `731,207,800 B`，距单批 768 MiB 预警 `74,098,568 B`。decoded 采用 O600 已观测 `486,735,870 B` 独立估算，距 source decoded cap `805,306,368 B` 余 `318,570,498 B`；decoded 数不是磁盘增长，不另加入 allocated 总额。不能因为 O600 observer 超过 60s cap 就直接扣掉差值。以上估算不是严格界、不是待执行模型文件，也不是授权。

## 目标特性与残余不确定性

对照 O600 formal 中 native PUT 485 次，source 4、warm 34，整窗合计 523 次（完整操作统计 `native-o600-distribution.json`，outside 阶段按实际记录核对）；与目标在单 user、每物理请求至多一次写回、无额外写入且每 profile 一 entry 的条件下，总 Put 尝试至多 164 次相比，参考点曾经历更多写入；目标仍可能因更高的 NEW 占比在短时间集中写入、并发和异步队列造成不同 WAL/索引/日志瞬态，不能用次数一比一换算 allocated。真实成功数、重复 ID、extra sources 和产物大小未知；`cov-05-input-writeback-growth-20261101.md` 给出 profile 条件和身份局限。

同速 O600 的 formal scroll 800 次、响应总 335,260,007 B、单体最大 1,509,914 B；O60 cov-01 整窗 observer 70 样本、6,801,844 B。目标实际滚动次数和响应大小未知，3s freshness 的 1.5s 半周期仅作 60s 约 40 轮的时间尺度参照；初始化、等待、调度、停止等可能改变数量。若纯作压力对照，假设 40 轮每轮两次、每次响应均等于 O600 实测最大，则 wire 为 `80×1,509,914=120,793,120 B`；假设每个请求变为这个实测最大两倍则为 `241,586,240 B`。它们不是目标预测、上界或已建立的放大系数；wire 不可与 canonical、gzip、allocated 直接相加，也未包括 native 其他操作、Qdrant、observer、log、audit 和 drain。整体样本锚不保证覆盖采样间峰值或非原子扫描时点。

本窗正式 plan、gateway 运行时配置、独立目标日志和观察证据尚不存在。`cov-05-o-target-preview-v1.json` 可参考相同 candidate 源绑定、512 维 collection、observer 60s 20 MiB cap 和捕获 canonical 512 MiB cap，但它是另一窗口的不可执行预览；必须针对本窗核对 v9 assets/config、source/proxy/hash、observer cap、source 限额、diagnostic root 和历史 decoded/allocated 口径。Mock 与 gateway 二进制和当前源码构建身份并未由预览完全证明。保留 source、生成身份和实际 all-MISS 独立审计以及所有失败分母。

## 独立诊断注册与现有 runner 阻碍

诊断目前没有 execution_id、独立输入绑定、预算条目、独立模型、C 审核或签名。`c/finite-admission.json` 对正式 `f1-l1-cov-06-r1-o` 的白名单仅适用于该正式矩阵身份，不能转作诊断。当前 `extreme_load.py:366-479` 强制名称与原矩阵 manifest 的 execution_id、预注册条目和 approved window SHA 完整匹配，未知独立诊断槽会被拒绝；其 `_window_growth` 和 controller 签名还要求逐窗模型、C 审核及签名 SHA 绑定。不能绕开该检查或借用正式 cov-06 名称。

须先由拥有者设计并冻结独立诊断 identity、输入 manifest、执行/预算与不计矩阵槽的注册，并对确切 runner 身份支持做最小必要实现与验证；独立审查目标增长模型并由 C 签署后，才可即时检查可用磁盘、内存、中央与单批 headroom、实际剩余预算、deadline 和完整 112 MiB audit +64 MiB finish。新增 70 s 必须单独从纯负载预算中有依据地预留和计费，现有原计划仅 30 s 未分配，不能假定有 70 s 无主额度或消耗矩阵预留；具体应由预算拥有者按当时账本调整并复核，不得擅自扩容。执行仍需 stop→drain→审计并验证生命周期；失败必须保留，不得自动扩展为 cov-05 的准入。
本方案是供 C 裁决的离线设计；没有启动服务、发请求、运行测试或解压。预测模型文件、C 审核与签名均未写入。
