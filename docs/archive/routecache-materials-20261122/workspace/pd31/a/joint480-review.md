四组 480 条短轮联合复核（不是正式三轮成绩）

| 面 | TTFT P99 ms | NEW240 窗口 TPOT P99 ms/unit | L3 HIT | 回源 queue P99 ms |
|---|---:|---:|---:|---:|
| pdd1 | 1181.4917 | 29.51873077 | 0 | 800.736 |
| pdg1 | 1186.2114 | 29.53112658 | 0 | 800.904 |
| pdo2 | 264.2234 | 12.22205556 | 178 | 0.000 |
| pdo3 | 261.8429 | 12.20568889 | 178 | 0.000 |

全1920条 formal 的 CSV/raw SHA、SSE DONE、usage 与成功终态均核对；G/O逐request_id关联访问日志，D使用原Mock stage header。分位数为nearest-rank。

D/G各480回源，队列均值约701ms、P99约801ms。Ooff/on各302回源，只有一个回源观察到约56ms队列，P99为0；prefill仍约120ms。回源首帧到首正文P99由约261ms降为约117ms，decode wall/N P99由32.46/32.61降为14.06/13.99ms；支持缓存卸载减队列/解码放大，未改Mock曲线。

off/on各244次正式embedding/Qdrant阶段、242次rerank，理由分布完全相同（accepted178、low_margin62、slot_conflict232、其余各2）。Qdrant P99约3.13/3.19ms，rerank P99约58.94/51.01ms。不得把不同总体P99相减称为某阶段成本。

Ooff/on观察器均1137事件、379完整操作、drop0/retry0；逐操作上下游成本见supplement。进程CPU是整runner而非独立代理；retired/refresh无实测计数，保留null。

两组O都完整成功，不能把成功归因于graceful；短轮TTFT约77.6%/77.8%、NEW窗口约58.6%的相对下降仅属此次prefixscreen，不证明600s三轮目标。实际N仍逐请求保留，seed相同不等于跨面逐请求N配对。

window14实际354顶层PASS、14SKIP、249子例PASS、0FAIL；14项清单保存在不可变followup。生产源码未修改，本分析无HTTP/Go/tests。
