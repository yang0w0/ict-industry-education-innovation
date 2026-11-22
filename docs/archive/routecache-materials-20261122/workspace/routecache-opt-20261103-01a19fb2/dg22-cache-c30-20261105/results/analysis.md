# C30 DG22 × 完整缓存

A=B24关缓存；B=B24完整缓存；C=DG22关缓存；D=DG22完整缓存。保留全部原生请求，逐请求等权TPOT；Mock工作单位不是真实模型token。

|臂/配置|成功|TTFT均值/P50/P95/P99 ms|全请求TPOT|HIT N/TPOT|MISS N/TPOT|RPS|真实Do|
|---|---:|---|---:|---|---|---:|---:|

逐对裁决由独立 evaluate.py 读取 SUMMARY.json；未知证据不判胜。所有原生JSON/CSV/CLI和逐请求记录见 evidence-index.json。缓存来源/问题/隔离范围证据不全时，HIT正确性保留UNKNOWN。
