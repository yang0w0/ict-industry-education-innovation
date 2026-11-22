# B24 双本地有效、忙快节点仍获选的独立复核

|臂|原native/双本地有效|忙a、空闲b、最终a|原tail命中/原tail分母|b出绝对0.02带|双方合格仍选a|
|---|---|---:|---|---:|---:|
|1|1279/1242|134|0/13|104|30|
|4|1346/1293|130|11/14|75|55|

E/ET/ETL在全部B24 native决策逐条一致。134/130条事件按选择时有效占用、可见prompt估计、expected output与strategy分层；使用visible字段，不把事后actual output长度当调度已知。
原记录并发贡献逐条满足0.25×effective_inflight/1024；candidate cost逐条等于全部contributions之和/1.3。绝对候选带为cost≤mincost+0.02，不是2%相对带。idle b在带外对应lowest_cost；双方带内仍选a对应tie_break_weighted_random。随机draw/seed与选b的反事实保持未知。
逐11条A04原tail见original-tail-hits.csv，直接关联同请求Mock queue/prefill/first content；A01原tail0/13对照完整保留，不以空表删除该组。
最多提名一个代表：MX1-REPEAT-000071；完整原decision、来源标志、score及gateway/Mock直接时间见representative.json。
这些是记录字段的描述性选择与结果关联；不称原子占用、不作因果，不扩冷启动、不改原裁决或验收分母。原文件SHA和ledger未变，0新增负载。
