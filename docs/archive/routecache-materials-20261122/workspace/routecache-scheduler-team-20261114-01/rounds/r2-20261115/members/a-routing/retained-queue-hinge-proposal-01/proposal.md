# 有界 last-validated queue hinge 提案（未实施）

源码确认：轴修复候选 `source/internal/routing/servicecurve.go:703–724` 的每次 put 标 dirty；`read:800–816` 在 dirty/TTL等失效后从零创建 agg，`889–892` 用当前 ring 的 queueSamples 重拟合，`911–915` 覆盖缓存。缺严格零/正两侧或压力不可辨识时，fit 返回 `(0,0,false)`，无 last-valid 系数。`1982–2019` 因而回退 legacy queue。默认 ring64，64是原始请求窗口容量，不保证64条都可训练 queue。

已读 `reference/S06-root-review.json`：fast 两格末态 queue_samples64/hinge=false；slow 两格 valid。该末态不能证明 fast 曾有有效模型，也不能证明失效必由零样本被覆盖引起。首128每节点32、超目标211与top17均不在首128，不能归因为初始冷 burst。

建议只在既有 observed/observed_shadow 中增加一份**曾经实际读取并通过原门槛的模型**；当前窗口仍照常重拟合、如实报 invalid，禁止把旧系数塞回当前 agg。

## 最小状态与投影

- 每个 backend×class 新增至多一份 `lastValidatedQueueHinge`：knee、slope、fitSamples、oldestParticipatingAt、fitTTL、basis（身份/配置/窗口的稳定 epoch）。不保存第二份 ring，不存模型历史，不以 fitAt/lastReadAt/lastUsedAt 更新寿命。
- 原 finite、至少现有 min8、真实零/正两侧、跨阈值与正斜率门保持。只在现有 read 确实得到合格模型时替换；当前无效不覆盖历史模型，也不追溯未被 read 验证过的窗口。
- 使用次序为：当前合格模型 → 同 basis 且未过期的历史模型 → 原 legacy fallback。历史只用于 queue 分量；纯 TPOT/Prefill 缺失仍沿用原无效路径。observed_shadow 仅改 shadow 预测，legacy/其他策略的评分与选择不读历史模型。
- 当前 `ServiceCell.QueueHingeValid/QueueModelSamples/knee/slope` 和 score 的 `QueueModel*` 继续描述当前窗口。实际使用历史时，已有 `QueuePredictionSource` 区分 `observed_hinge_retained`（shadow对应后缀），置信度保持 low。历史系数/样本量/时效通过 M7 现有 snapshot 增加独立只读 `retained_queue_hinge` 视图，不新增访问日志键、采样器或 HTTP 路由；不借当前64条冒充旧 fit 的样本数。

## 不能被刷新绕过的时效

`oldestParticipatingAt` 必须取**该次 fit 全部参与 queue 样本**中最早的原始 sample.at（包括零等待、包括平方误差损失中参与的点），不是 agg.SignalAt，也不是最早任意 TPOT 样本。保存当时 TTL；有效至 `oldestParticipatingAt + fitTTL`（边界相等仍有效，严格超出失效）。任何参与样本过 TTL，历史模型立刻不再可用；新 put、重读、dirty、重算相同数据都不得延长。

容量滚动覆盖允许在该固定期限内保留系数，不能增加旧样本寿命；**窗口容量改变**与常规覆盖不同，必须失效。历史到期必须在现有 `read(now,...)` 的 O(1) 检查中处理，即使当前 agg 缓存尚未到期、无新 put，也不能复用。不新增 Now 调用。TTL≤0、参与时间为零/未来、身份未知时不创建或使用历史模型；当前窗口原有 TTL0 语义保持。

## 身份边界：M7-only 的保守限制

当前 cells 仅 key=`backend|class`，`ServiceObservation` 不带请求所属 identityGeneration（原文件463–502）；PredictionGuard 的 identity 窗口是另一个状态，不能借作已证明的 queue 生命周期。

本提案不增加 M11 接线：历史资格限定为**同一新 Scheduler 中、首次样本之前已从原 Pick/Explain InstanceView 绑定且一直稳定的身份/有效配置 epoch**；使用既有完成路径 Snapshot 核对身份，不新增注册中心读取。若先有未知样本、identity 改变、配置/窗口重置或读时钟回退，则清历史并禁用该 cell 的历史保留，直到新 Scheduler 的干净生命周期；不能重贴旧 ring 身份或让迟到旧请求重建历史资格。当前窗口计算保持原样。这一 fail-closed 限制避免为了保留模型扩展成跨模块身份改造；未建立该资格就仍原 fallback。

精确字段与反例测试清单见 `contract-proposal.json`。本次只写提案，不改源码/配置/当前 sealed candidate，不 native，不启用其他 guard；未建立性能收益。
