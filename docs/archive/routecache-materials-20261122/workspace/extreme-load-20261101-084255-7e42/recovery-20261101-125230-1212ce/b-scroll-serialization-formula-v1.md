# cov-05 O scroll 序列化与条件情景

本说明为离线建模，不是目标窗口放行或严格上界。目标 `f1-l1-cov-05-r1-o` 计划 24 RPS × 60 s，source/warm/formal 共 4/64/1440；单 user、每请求最多一次 StoreSemantic、每成功 profile 一 entry、集合初始为空且无其他写入等条件及其局限见同目录 `cov-05-input-writeback-growth-20261101.md`。在这些条件下，formal 开始前累计写入尝试至多 68，最终至多 1508；异步未完成、更新同一 ID、丢弃和失败均会减少不同已存点数，不能假设每次尝试都生成不同持久点。上述代码行为还依赖目标二进制与当前源码一致；已验证二进制散列不证明构建来源。

## 按点数和刷新建模

令第 j 轮两个请求实际响应 body 字节数分别为 M_j、V_j，则 formal scroll 响应 wire = `Σ_j(M_j+V_j)`。M 包括 JSON 顶层、point ID、字段名、元数据、question、evidence、slots 及其 JSON 编码；V 还包含 512 个数值的 JSON 表示和分隔符。真实响应的候选点集合、scope/ID、slots、数字字面值、序列化和长度尚未逐点测得，不能认为两个请求总是成功、返回同一集合或完整返回。源码中 metadata `with_vector:false`、vector `with_vector:true` 都使用 `/points/scroll`，在现有聚合里不可仅凭 URL 区分。

情景而非实测：假定 formal 开始时恰有 68 个不同点，每个计划到达立即产生一个新点，全部请求不早发，刷新恰在 formal 相对 0、1.5、…、58.5 秒读取。以下脚本读取现有未压缩的目标 trace，不输出请求文本，计算点轮暴露 `ΣN_j=30840`；如果再假定 60 秒整有一轮、已完成全部请求，则加 1508 得 32348。请求排队、异步 writeback、初始点、覆盖、刷新相位与实际点数均可不同；不能据此声称实际刷新次数。

```python
import bisect, json
from pathlib import Path
p = Path(r"workspace/extreme-load-20261101-084255-7e42\main\finite-inputs\l1-cov-05\formal-trace.jsonl")
with p.open(encoding="utf-8") as f:
    arrivals = sorted(json.loads(line)["at_ms"] for line in f)
assert len(arrivals) == 1440
exposure = sum(68 + bisect.bisect_right(arrivals, 1500*j) for j in range(40))
print(exposure, exposure + 1508)  # 30840 32348
```

历史窗口只用于情景敏感度：24 RPS 混合窗口 formal scroll 响应 6,642,567 B，假定 41 轮、94 次 PUT 的点数从 0 均匀递增，代理系数为 `6642567/(41*94/2)=3447.10 B/假设点轮`；600 s 混合窗口 formal scroll 335,260,007 B，假定 400 轮及全部 523 PUT 从 0 均匀递增，代理系数 `335260007/(400*523/2)=3205.16 B/假设点轮`。94/523 为全阶段 PUT 次数，**不是**独特点数或每轮点数；不存在上述匀速假设的验证，因此两系数不是测得的每点字节数。套入 30840 假设点轮得约 106,308,649 / 98,847,214 B wire；套入 32348 得约 111,506,880 / 103,680,599 B。它们不是覆盖目标或资源准入的上限。

## 明确的纯合成 JSON fixture

下例只演示字节口径，数据均为人为构造，不宣称 Qdrant 实际 `slots`、scope 长度、float 值或 JSON 形状完全一致；无服务、无旧数据解压：

```python
import base64, json
p = {"tenant_scope":"a"*64,"model_scope":"b"*64,"revision_scope":"c"*64,
     "knowledge_scope":"d"*64,"constraint_scope":"e"*64,"extra_scope":"f"*64,
     "prompt_scope":"0"*64,"question":"x"*48,"evidence":"","slots":{},
     "stored_at":1793500000,"expires_at":1793586400,"profile_identity_version":"v2"}
def body(with_vector):
    point = {"id":"0"*36,"payload":p}
    if with_vector: point["vector"] = [0.5]*512
    return json.dumps({"result":{"points":[point],"next_page_offset":None},
                       "status":"ok","time":0.0}, ensure_ascii=False,
                      separators=(",",":")).encode("utf-8")
for flag in (False, True):
    b = body(flag)
    print(flag, len(b), len(base64.b64encode(b)))
# False 877 1172
# True 2936 3916
```

空 points 的同格式顶层为 73 B；本造例的单点增量 metadata 804 B、vector 2863 B。若再额外假设每轮两个响应均是上述单点形状的线性扩展，则 `30840*(804+2863)+40*(73+73)=113096120 B`，仅为模型算术示例。真实点的 7 scope 值、profile ID、slots 序列化、向量浮点表示及 Qdrant 顶层 response 尚待观测，不能把 fixture 外推为真实每点硬界。

A 的 `cov-05-mock-output-byte-bounds-20261101.json`（SHA256 `fd5a1c715444bb8bae3fbfee9ada48c67f64895af51f1ec1c92547f6d03a53ee`）在源码与二进制等价及 1508 请求均完整生成等条件下，给出 Mock 20–80 work units 输出文本合计最大 875,691 B、单条最大 632 B。这是文本长度，不含 OpenAI JSON/SSE/使用量等响应包装；profile payload 的 value 是完整缓存响应的 base64，不能直接把该文本上限当完整 response body 或持久化上界。metadata/vector 两种 scroll 指定的 include 字段不含 value，不能把生成文本额外加入 scroll 响应字段；Qdrant Put、WAL/segments、业务日志和 ledger 则需按各自实际结构估算。

每个 captured HTTP body 的 base64 长度精确为 `4*ceil(body_bytes/3)`，然后还有事件 JSON、记录头、请求、关闭事件和其他 RPC。wire、JSONL canonical、gzip 是包含关系，不是三份持久文件。native gzip 增长、Qdrant 实际 allocated、gateway 原日志与 gzip 共存、审计输出 ledger 的时序以及审计/结束预留必须分别核算。具体 gzip 比率、allocation rounding、WAL/segment 增长和高并发工况缺少目标观测；两个历史窗口的比率不可当作未来上限。
