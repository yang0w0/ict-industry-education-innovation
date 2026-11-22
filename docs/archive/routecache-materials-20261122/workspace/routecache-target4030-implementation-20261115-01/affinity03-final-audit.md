# affinity03 最终只读审计

**4/4闭合；启动准入硬门4/4 PASS。仅为C128 CPU竞争诊断，两个配对不称稳定。最新C64 40/30目标未在本轮验证。**

| 窗口 | profile | 请求/错误 | HIT | TTFT P99/P95 ms | TPOT全部/回源 ms/模拟单位 | RPS |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| W1 | shared | 1463/0 | 0 | 1583.660/1460.581 | 34.386/34.386 | 22.500 |
| W2 | disjoint | 1620/0 | 0 | 1523.848/1405.190 | 30.182/30.182 | 25.360 |
| W3 | disjoint | 1631/0 | 6 | 1571.584/1373.146 | 30.108/30.219 | 25.405 |
| W4 | shared | 1433/0 | 0 | 1630.739/1460.283 | 35.017/35.017 | 22.378 |

| pooled profile | 请求 | HIT | P99/P95 ms | TPOT全部/回源 | RPS |
| --- | ---: | ---: | ---: | ---: | ---: |
| shared | 2896 | 0 | 1609.443/1460.581 | 34.698/34.698 | 22.439 |
| disjoint | 3251 | 6 | 1538.373/1386.973 | 30.145/30.201 | 25.383 |

分位数从成功请求原始raw TTFT合并后按精确nearest-rank重算；不平均窗口P99。TPOT是逐请求均值，全部口径包含缓存回放零值；RPS为请求数之和除native benchmark耗时之和。

| 描述性相邻对（shared→disjoint） | P99降低 | P95降低 | TPOT全部降低 | TPOT回源降低 | RPS提高 |
| --- | ---: | ---: | ---: | ---: | ---: |
| W1 → W2 | 3.78% | 3.79% | 12.23% | 12.23% | 12.71% |
| W4 → W3 | 3.63% | 5.97% | 14.02% | 13.70% | 13.53% |

两对只描述本次shared/disjoint差异，不给稳定达标结论，也不把historical unaffinitized当因果对照。实际HIT总数为6（W3 disjoint 6，其余0），不能写成全HIT0，也不能将HIT次数等同免掉后端生成次数。

实际绑定36个role-root，最终成功Set读回全部匹配各profile；采样227次、role机会2043，OBSERVED 2039、UNKNOWN 4。进程mask观察6608次，精确全组6608、子集0、越组0。UNKNOWN明细保留在JSON，不能称全生命周期100%证明。

A/B来自真实Windows物理核/SMT/EfficiencyClass拓扑；每组10个物理核、14逻辑处理器，类别配比一致。shared两角色均A；disjoint语义角色A、网关/Mock/AIPerf角色B。完整plan及每个实例实际mask保留在JSON。

四窗所有已记录工具Set/rollback均在首个AIPerf请求之前；缺证时没有填0。启动重捕获仅在既有Popen内，未重启窗口。各role/process实例mask、启动attempt/readback与来源SHA均在JSON。

processes/closures逐窗9/9配对，共36个登记Popen，均有exit code且无forced kill。Qdrant/embedding/reranker的非0控制退出码如实保留，未写成全部exit0。结束receipt全部端口free，当前OS无实验端口Listen，global/local lock均不存在。未登记child的完整物理退出不由root closure账推定。

纯CPU计算耗时、未采样child/thread完整生命周期、真实后端物理远端终态仍UNKNOWN；模型后端是Mock，不是真实生成模型性能。host CPU没有独占保证。源/旧冻结/原input不变，本审计不生成新方案、不继续调参。

本代理写入在handoff marker生成后冻结；最新C64目标仅作为交接上下文，不能用本C128结果宣称C64达标。
