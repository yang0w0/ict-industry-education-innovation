# 本组aggregate early 26GiB提案：未生效

结论：在本次核查的原比赛PDF、原用户需求文件、owning计划和生成源中，24GiB是历史工程冻结的aggregate early配额，未找到它属于比赛规定或不可修改的外部磁盘上限的证据。它仍是现行有效门，不能自行改动。26GiB应作为本组独立、明示的新配额修订审阅，不能写成原来就允许，也不能据此把旧失败改成通过。

来源不是当前README：

- 最早本次可直接定位的`workspace/extreme-load-20261101-084255-7e42\budget-plan.json`第2–5行写明per-cell admission、early `25769803776`、hard `34359738368`；第27行原文为“requires measured growth evidence and separately frozen supplement; historical limits never edited”。SHA256：`ffd86f3c8355e572d0810492b1f724a3174faabb019d992cb0673967c4d655f0`。
- 原生成源`workspace/ict-industry-education-innovation-develop\tests\l3-acceptance\extreme_load.py`第193–208行直接生成budget-plan，第196行写`aggregate_hard_bytes=32*GIB, aggregate_early_bytes=24*GIB`，第208行保留独立补充/不改历史规则。当前文件SHA256：`88523c60a16687009a0d4dc2aca989f05c9ec35bcfafc312a10fd78e0ac6c586`。没有把该当前源码自称为已证明与首次冻结时完全相同；冻结JSON已独立保留这些数值。
- owning `workspace/cl10-20261102-7e42\protocol.json`第153–166行及`budget-plan.json`第2–4行继续冻结24/32；SHA256分别为`ee418366d6cb39a0fbd3b911741dce6e329710a29638b7b2819362a89d946884`、`2c11da26aa3861debe6920f171077385a89f4a8a40cca4a65919f0ec67df2b9b`。实际门的`entry/closed_loop_load_v300.py`第426–429行用`max(logical, allocated)+prediction >= aggregate_early_bytes`阻断。
- 原比赛`competition-problem-07-maas-smart-routing-and-multilevel-cache.pdf`八页全文提取未见24/32GiB磁盘配额；唯一相关数字匹配为第7页“32K上下文”，并非磁盘上限。PDF SHA256：`a7dbf90c6ced2e3aa9ddcd623b858d2c82b91cca072887a935b57731eaf8b6a9`。原`user-time-scale-revision.txt`第3行保留资源保护，第36行的“24小时”是负载时间预算；原`user-full-range-requirement.txt`第3/50/57行继续要求资源保护，没有给出24GiB数值。此结论仅覆盖已提供且本次逐项核查的材料，不对未提供的外部合同作断言。

## 提案差异与影响

仅拟应用于`final-executable-prep-20261107`的既定9phase/18卷完整组，session nonce为`a867a926cc5e5d5f98c62edee6f4c205`；不覆盖旧组、其他任务或未来未冻结组。

| 项目 | 现行 | 拟议本组 |
|---|---:|---:|
| aggregate early | 24GiB＝25769803776 B | 26GiB＝27917287424 B |
| aggregate hard | 32GiB＝34359738368 B | 不变 |
| early至hard间隔 | 8GiB | 6GiB，减少2GiB |
| 保存的完整规划投影 | 26888025008 B | 同一投影，不重算库存 |
| 相对early名义规划余量 | 超出1118221232 B | 1029262416 B |

门保持严格`<`，因此规划投影不变时最多还能增加`1029262415 B`才仍满足26GiB；名义差额`1029262416 B`不是可以全部花完的余额。24GiB原严格门所需最小释放量仍为`1118221233 B`，其历史NO_GO不改写。

这是增加本组工程配额2GiB，减少early/hard缓冲的明确取舍，不是修复采集算法或发现了真实空闲容量。投影来自已保存`layout/LAYOUT.json`，不是新鲜库存，也不是业务实际需求或连续峰值证明。即使同意此提案，也不能代替一次完整新鲜库存、全部backing计入、176MiB剩余增长预留、内存门、真实卷/token/ACL/停止、实际增长/容量与性能验收。

32GiB aggregate hard、32GiB宿主可用磁盘保留、诊断data256/report32MiB、formal每phase合768MiB early/1GiB hard、18卷固定几何/写入约束、metadata边界、既定RAM门及全部库存范围/物理ID去重/排除规则均不变。不得忽略临时文件，不得拼接扫描、清缓存、扩大归档或干预MC；原23归档及恢复映射全部保留。

本轮已实现`executor/resource_policy.py`的最小条件分支并完成六项新增离线正负例，`admit.bind`先校验实际finance链，再解析本组门限。默认仍为24GiB；只有真实用户决定原件与proof/approval同一ref、out-of-band SHA、session/package/初始账本/budget/provider/18卷计划/本提案SHA全部吻合，且实际转拨行绑定同一authorization/package、明确选择26GiB时才返回26。模板、test-only记录、缺失授权或任一来源漂移均不能提高门限。

目前没有批准该条件分支所需的真实用户决定，因此当前仍是24GiB，26GiB未生效。后续批准对象必须是包含本轮实现和当前全部SHA的完整封存包；不是批准后才补实现。过去24GiB证据不迁移为新协议验收成绩，本文件和离线receipt不授予管理员、预算或运行许可。原storage计量源码和历史protocol均未改。

## 计量算法核对

当前继承的显式根采集器确实为：对物理文件ID集合U去重后，`L=sum(logical_i), A=sum(allocated_i), gate_bytes=max(L,A)`；不是`sum(max(logical_i,allocated_i))`，也不是把logical与allocated相加。

- `storage_inventory.py`第99行跨全部roots共用seen；第120–127行按`(st_dev,st_ino)`去重并分别累计；第130–140行合并后取一次max。SHA256：`29f28ddbf9b9d7a0503acdd904aa90ca55e481f468f1d9323489139dbec68105`。
- v3第137–138、193–195、235、245行沿用此结构。SHA256：`4a11059ef0c78c73864bef2b91bf2c426b75a3ba377b5ba0b12a0cc0d0902ebc`。
- 当前冻结v5第109行的identity为volume＋128bit FileID；第160–163行跨根共用seen/totals；第255–257行只将首次物理ID加入own logical/allocated；第339、359–360行分别合计后取`max(totals)`。SHA256：`96d97a8fd637420fbe214728e1cc68b2222440f8ddb09b982e0b6db849d80e7e`。失败时完整总数为null，partial仍不构成完整快照或连续上界。

不要把这一去重语义倒写为所有最早历史：旧`semantic_perf.py`第433–447行虽记录file_id，但直接对路径条目求和，没有seen去重。该版本SHA256：`36e3a16d8319ecbc528900b210c75d207cd6726ab08651f36f42302923ec4a82`。

还要区分计量与规划：`layout/build_layout.py`第196、203、226行用保存stock gate再加各行保守增长及未来预留；它可以比“重新对当前全部文件去重后的max(sum,sum)”更保守，不能把规划公式写成旧采集器的实测算法，也不能因此降低本组完整规划预留。

来源核查时的原文片段、19份文件SHA、PDF逐页提取摘要及源文件前后字节不变证明见`SOURCE-RECEIPT.json`；该历史核查之后获明确授权的最小条件实现与六项新测试见`CONDITIONAL-POLICY-RECEIPT.json`。没有库存调用、API/HTTP、服务、真实账本写入或旧测试。
