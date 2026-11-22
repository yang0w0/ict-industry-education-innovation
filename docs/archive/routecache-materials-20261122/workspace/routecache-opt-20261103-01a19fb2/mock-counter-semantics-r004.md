# M13 counter semantics — R004

2026-11-03；只读 M13 owning `services/mock-backend/main.go` 和 M13 接口，未调用 HTTP/启动服务/改 Mock/构建/发压。源码 SHA256 复核仍为 `249dee8be2ee35164b4bfc9c1d87998e48dff118de201095ffa28a7a2411ddaa`。二进制 `9ae942...` 的绑定沿用既有 `mock-curve-bound-audit.json`，本次未重新构建证明。以下行号相对集成仓库。

## 各量实际含义

令 I=`vllm:num_requests_running`，C/F/R 分别为 `mock:requests_completed_total` / `failed_total` / `rejected_total`。

| 量 | 增减时点与包含关系 |
|---|---|
| I | 617–627：解析、基础校验及故障注入之后，**容量检查之前** +1；618 defer 在整个 handler 返回时 -1。含 queue、prefill、decode、响应写出及收尾；容量拒绝也短暂包含。不是仅 decode，也不能与 waiting 相加。 |
| C | 非流式736在模拟生成完成后、JSON 写出前 +1；流式863在生成循环完整且尝试输出结束帧后 +1。均早于 I 的 defer 减少。不是客户端收到完整结果的严格计数：非流式 Encode 错误及流式结束帧写错被忽略。 |
| F | down 分支532；error/overload/unavailable 注入586/592/598；容量拒绝623各 +1。前四种发生于 I 增加之前。**取消/普通网络写失败不自动增加 F**。 |
| R | 仅容量拒绝622 +1，随后同请求 F +1。因此 R 是 F 的容量拒绝子集，不能把 F+R 当互斥终止数。注入429/503不增加 R。 |

其他缺口：405/400等校验失败不计入这些终止 counter；流式不支持 Flusher(758–761)、初始role写失败(790–793)、中途取消/正文写失败(799–829)返回，I 会减少但 C/F/R 均不增。queue/prefill Sleep 不检查取消，取消可能在其后才被发现。非流式不检查请求 context，仍可完成并增加 C。因此 C/F/R 不是所有请求的互斥完备划分。

## 快照并非原子

954–1004：`/metrics` 先独立 atomic Load(I)，随后格式化输出，再分别 Load(C)、Load(F)、Load(R)，**没有跨量锁或同一时刻快照**。同一次 HTTP read 不改变这一点。并发完成时可短暂看到 C 已增加而 I 尚未减少，或新 I 与旧/新 counter 混合；容量拒绝也有 +I、+R、+F、-I 的中间状态。1138–1147 的 reset 分别清零 counter；跨 reset/restart 区间不能差分，不能只把负差截零。

## 可用公式与空值结论

- **真实 backend admitted arrival count/rate：null。** 只有上述四量，未计数的取消/失败退出不可识别，且不能区分瞬时容量检查中的 I；即使 F=R=0 也不能证明无取消。
- 可另报、明确标注条件的 flow-balance **估计**：`estimated_admitted_count = (C2-C1)+(I2-I1)`；rate 再除以采样时间差。仅在无未计数退出、无 reset/restart、拒绝短暂在途和完成后收尾边界误差可忽略时近似 accepted arrivals。不得标成 measured/true arrival；负数或不满足条件保留 null，不截零包装成真实值。
- `+ΔF` 会混入未增加 I 的 down/注入；`+ΔR` 会加入容量拒绝而不是 admitted；`ΔF-ΔR` 也不代表 cancel。它们都不能修复缺口。
- 单独 `ΔC/Δt` 可报 completion-counter event rate，表示后端计数完成事件；不是 admitted arrival，不是 `generation总数/client总时长`，也不证明客户端完整交付。
- 原有 poll begin/end epoch 可保留时间不确定性。用两次 poll 中点之差作估计分母；真实每次 Load 时刻只知在各自 `[begin,end]` 内。若 `begin2>end1`，时间差范围为 `[begin2-end1,end2-begin1]`。这只约束取样时间，**不消除跨量非原子误差或取消缺口**，不能据此构造真实 arrival 的严格置信区间。

本报告未读取/重算 observer rawseries，不替 root 指定候选成绩。建议保持既有真实 arrival=null；若另列条件性估计，同时保留公式、原四量、poll边界和缺失取消计数说明。没有新增 Mock 字段或更改延迟模型的必要授权。
