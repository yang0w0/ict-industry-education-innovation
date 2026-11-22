# M8 当前闭合 B 窗口诊断

**仅为闭合 B 窗口描述性诊断，不是缓存稳定性或 40/30 目标验收。**

已读取 8 个 closed B；共 10580 请求。只读取 receipt.state=complete 的目录；所有原始证据只读并记录 SHA-256。

| 窗口 | 请求 | REPEAT缓存命中 | low_margin（全请求） | timeout（全请求） | busy | 后台/前台 embedding RPC | rerank memo H/M/J |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| C128_FULL_CACHE_t16_s16_ABBA_W2_B | 1651 | 32/825 | 202 | 399 | 46 | 853/221 | 0/641/0 |
| C128_FULL_CACHE_t16_s16_ABBA_W3_B | 1634 | 20/817 | 216 | 394 | 46 | 850/218 | 0/638/0 |
| C128_FULL_CACHE_t16_s16_BAAB_W1_B | 1653 | 25/826 | 272 | 348 | 48 | 859/222 | 0/654/0 |
| C128_FULL_CACHE_t16_s16_BAAB_W4_B | 1652 | 22/826 | 239 | 378 | 44 | 858/213 | 0/652/0 |
| C32_ISO_CACHE_t16_s16_ABBA_W2_B | 988 | 35/494 | 286 | 39 | 1 | 506/169 | 0/370/0 |
| C32_ISO_CACHE_t16_s16_ABBA_W3_B | 994 | 44/497 | 283 | 49 | 1 | 508/169 | 0/387/0 |
| C32_ISO_CACHE_t16_s16_BAAB_W1_B | 1006 | 58/503 | 276 | 36 | 1 | 514/172 | 0/379/0 |
| C32_ISO_CACHE_t16_s16_BAAB_W4_B | 1002 | 54/501 | 266 | 38 | 3 | 512/171 | 0/375/0 |

## low_margin 与候选

当前主窗口未采到 margin_audit 时，top2、实际首个不同答案、同答案漏识别/挤占均为 UNKNOWN。C128 FULL 的 gateway访问记录可按request ID给出 semantic_reason/队列群组；C32 ISO 未开启这些访问记录，不能仅由其汇总计数把 low_margin 或 timeout 分配给 REPEAT。普通gateway字段不等于完整Diagnostic或嵌套semantic_observation。模型高分不证明业务答案正确，NEW复用为0也不等于语义误命中率为0。

## embedding 与 memo 分母

profile_embedding 是既有前台→画像 FIFO，分母为自己的 hits+misses；embedding 是另一套 completed/flight memo，其 misses 同时含前台探测及后台 FIFO 未命中后的二次探测。两者分母不能相加当业务请求数。

后台 completed 命中按 profile_embedding.misses−background.embedding RPC 逐窗代数推导；前台 completed hits/misses 再扣除后台部分。RPC是实际 client 调用尝试，不是远端成功收到次数。画像、索引维护和可选投机与前台请求数不一一对应。

| 窗口 | profile FIFO H/M | 后台completed推导命中 | 前台completed推导 H/M | embedding last-waiter cancel | rerank last-waiter cancel |
| --- | ---: | ---: | ---: | ---: | ---: |
| C128_FULL_CACHE_t16_s16_ABBA_W2_B | 560/857 | 4 | 542/222 | 6 | 395 |
| C128_FULL_CACHE_t16_s16_ABBA_W3_B | 547/851 | 1 | 537/218 | 11 | 388 |
| C128_FULL_CACHE_t16_s16_BAAB_W1_B | 493/863 | 4 | 542/220 | 11 | 345 |
| C128_FULL_CACHE_t16_s16_BAAB_W4_B | 529/862 | 4 | 549/211 | 2 | 383 |
| C32_ISO_CACHE_t16_s16_ABBA_W2_B | 161/506 | 0 | 313/170 | 3 | 38 |
| C32_ISO_CACHE_t16_s16_ABBA_W3_B | 159/508 | 0 | 316/170 | 0 | 53 |
| C32_ISO_CACHE_t16_s16_BAAB_W1_B | 158/514 | 0 | 319/173 | 0 | 37 |
| C32_ISO_CACHE_t16_s16_BAAB_W4_B | 170/512 | 0 | 316/174 | 0 | 40 |

## 取消和未知边界

last_waiter_cancels 证明本地最后等待者离开时发出取消；不等于请求 timeout，不证明远端物理结束。cache-after 中 flights/waiters 为0仅指可共享表，无权推断远端残余工作为0。memo miss与RPC的差值可能发生于准入/发起前取消，缺少逐任务证据时归因 UNKNOWN。

组件 P95 是现有环形采样快照，可能含prime/取消/预算截断，不能当作仅成功计算调用的P95。前后计数区间包含原before/after之间后台工作，cache-after不是已验证清空画像积压的最终停机快照。

本轮新可选开关以每窗receipt/config为准；开关关闭的B窗口不能证明该开关收益。未与历史窗口做因果比较，未调低0.92/0.08。业务正确性、真实top2/候选挤占、新知识可见延迟、远端物理取消、各项稳定性能收益仍待独立证据。

完整逐窗数值、验证式和原证据SHA见同名JSON。
