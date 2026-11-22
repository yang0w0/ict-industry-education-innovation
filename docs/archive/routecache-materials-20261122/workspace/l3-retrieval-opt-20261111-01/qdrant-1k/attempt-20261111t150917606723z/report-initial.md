# 原生 Qdrant 1k / C64 校准微基准

只查询独占向量库；未访问网关、28090 或 heldout-queries。64 条正例从 train-queries 的 calibration/paraphrase 按 10 个家族固定种子抽样，每族 6/7 条，真实 BGE CPU API 生成 512 维 query vectors。保留完整原生八围栏，不加 has_id；这是未经过 Stage1 收窄的 dense 基准。

原生 1000 个 point 的 ID、完整 payload 与 float32 向量位哈希在源文件、源库、indexed 库初次和最终 readback 完全一致。indexed green、indexed_vectors_count=1000；auto 的 indexed count=0。复制与等索引约 1.630s，单独计时，不混入查询延迟。

| 设置 | 成功/失败 | RPS | RPC均值/P95/P99 ms | 服务端time均值/P95/P99 ms | Recall@20均值/最差query | 独立goldID@20 | 实际峰值 |
|---|---:|---:|---:|---:|---:|---:|---:|
| exact-c64 | 4096/0 | 4901.57 | 12.500/22.854/29.195 | 0.306/0.426/0.611 | 1.000000/1.00 | 63/64 (98.4375%) | 64 |
| auto-c64 | 4096/0 | 4944.04 | 12.387/23.151/29.886 | 0.298/0.404/0.564 | 1.000000/1.00 | 63/64 (98.4375%) | 64 |
| ef32-c64 | 4096/0 | 4562.23 | 13.375/24.645/30.928 | 0.274/0.399/0.517 | 0.995313/0.90 | 63/64 (98.4375%) | 64 |
| ef64-c64 | 4096/0 | 4392.16 | 13.798/24.972/32.469 | 0.294/0.456/0.596 | 1.000000/1.00 | 63/64 (98.4375%) | 64 |
| ef128-c64 | 4096/0 | 4387.42 | 14.011/25.603/32.260 | 0.312/0.458/0.557 | 1.000000/1.00 | 63/64 (98.4375%) | 64 |

所有 case 每组 4096 次、围栏违规为 0、配置/点数前后不变。64 个 query 各重复 64 次，goldID 指原生 point.question→anchor.intent 的精确映射，与 ANN exact-oracle 近邻集合独立。

本轮 auto 的客户端 RPS/P99 优于强制 HNSW；ef32 服务端 time 较小但 Recall@20 有少量下降，最差 query 为0.90；ef64/128 恢复 exact-neighbor recall，仍未改善本轮客户端 RPC。因每组窗口不足一秒、仅一轮顺序执行，且客户端 RPC 显著大于服务端 time，不能据此宣称稳定最优或全部差距来自 Qdrant 计算。可保留 auto 与 ef64 进入更长、交错复核及 10k 对比。

独立 goldID@20 的 1 条漏检在 exact 模式同样存在，不能通过增大 ef 修复；它是此种原始 query embedding + broad dense 检索的候选覆盖问题，不能冒充最终 M8/L3 错误回放或质量结论。
校准漏检：a198bc2b-91a0-57cf-bad7-6fab7bd6bc96，family=interval_membership，query=合格范围含下限 23 与上限 33，当前为 26，能通过吗？说明当前值及范围。，gold 在全库 exact dense 的名次=[35]。

auto 与 indexed 的实际 segment 数分别为 1/2；同时改变了构图阈值/分段控制，不能解释成单一参数因果收益。

完整证据：`workspace/l3-retrieval-opt-20261111-01\qdrant-1k\attempt-20261111T150917606723Z`。包含源/目标 readback、原生创建/索引/复制 HTTP 原包、真实 embedding 请求/响应、选例/哈希、oracle、每 case stdout/stderr/退出码、summary-with-gold 与逐请求 CSV。失败尝试不覆盖；未改生产源或停止 root 依赖。
