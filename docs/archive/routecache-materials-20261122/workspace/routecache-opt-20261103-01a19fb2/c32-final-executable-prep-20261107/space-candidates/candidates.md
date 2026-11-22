# 原owned清单的剩余空间候选：不足以GO

只读现成27份候选记录，排除已归档23份后，仅有以下4份；当前原件size/mtime/FileID/SHA、原闭合窗口SHA全部定向核对。没有全盘/目录遍历，没有再次压缩，没有创建归档、删除原件或修改恢复映射。

| 候选 | 原件字节 | FileID | 已测净safe释放字节 | 现身份/闭合证据 |
|---|---:|---:|---:|---|
| workspace/aiperf-openloop-r128-4096-20261103-111500\batches\c1024-l3\artifacts\profile_export_raw.jsonl | 77839561 | 3096224744513239 | 72654291 | PASS；原window complete/exit0/no live children |
| workspace/aiperf-baseline-l3-c2-4096-20261103-100101\attempts\c4096-baseline-unbounded\native\mock.stderr.log | 74873451 | 2251799814378653 | 67272704 | PASS；原window complete/exit0/no live children |
| workspace/aiperf-baseline-l3-c2-4096-20261103-100101\batches\c4096-baseline\native\mock.stderr.log | 74588489 | 562949954115046 | 66931147 | PASS；原window complete/exit0/no live children |
| workspace/aiperf-openloop-r128-4096-20261103-111500\batches\c4096-baseline\native\mock.stderr.log | 73651397 | 562949954117843 | 66194598 | PASS；原window complete/exit0/no live children |

现严格布局最少需释放 **1118221233字节**（沿用主控当前评估，非本次重扫）。四份历史已测净safe合计 **273052740字节**，即使全部另获授权并成功原件替换，仍至少缺 **845168493字节**，未计新增映射/报告/归档瞬时开销。因此**不能据此给出满足当前24GiB门的具体可执行释放方案，也不建议把仅批准这四份当作解锁方案**。

这四份来自已封存的历史native导出或Mock stderr，不是模型、cache或WIP；均不在原101保护引用内。已有原始plain路径读者被列出，若未来另获授权归档，必须保留逐源精确恢复映射、原mtime、全字节SHA/长度与无覆盖恢复，不能改写旧失败或清理旧证据。当前读取不证明现在没有任何只读句柄；真正归档前仍须重新作同handle独占检查及全范围瞬时/终态准入。

具体当前SHA、卷序号/FileID、原closed window、已测gzip SHA/长度、旧引用及**未执行**的候选目的路径/恢复条目见`CANDIDATES.json`。新目的路径只作为提案文字，未创建其目录或归档。原23份归档及恢复映射不列为操作对象、不改动。

现有有限候选不足。剩余条件是另提供足额且明确owned/closed/非WIP的可审阅对象清单，或对资源方案作新的明确决定；本次不扩扫描、不杜撰释放来源、不提高容量门。预算和管理员卷许可单独通过也不能解除这个空间阻断。
