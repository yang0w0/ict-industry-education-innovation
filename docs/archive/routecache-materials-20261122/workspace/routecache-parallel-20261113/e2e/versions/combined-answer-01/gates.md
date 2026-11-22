# 合并版功能门与关闭判定表

复算：`python -B gate_table.py`。当前原生状态：**NOT_RUN**。

本版运行资格：**SUPERSEDED_DO_NOT_RUN**；881/909d只保留准备证据，待新v9组合重新绑定后实际运行。

实际Gateway SHA：`909d475b76a16017fd8ac45b65b715c80f8d78bb05a721f6c307bcd93fd2f3d0`；最终881文件ZIP：`912c065cd42289fd6c11b08a363dc2b8b2ec632b08fb633db4368e820939a5cd`。

497项Go/模块与BUILD完全一致，最终ZIP与构建源码仅相差缓存侧正式封存的测试/文档两项；这是不可变构建收据与真实二进制SHA绑定，本线未重编二进制。

| 门 | 真正通过条件 | 当前结果 | 能力边界 |
| --- | --- | --- | --- |
| P1 | selected slowAfter < slowBefore; all 60 BYPASS; 900ms; 20/phase; original waits | NOT_RUN | healthy-node dominance and recovery remain observations/WARN; no C32 or performance claim |
| P2 | all executed Check calls pass; script exit0; MISS/HIT/body, key parameters, tenant isolation, BYPASS, SSE and cache statistics | NOT_RUN | L3 disabled; parallel singleflight is a separate required suite |
| P2-singleflight | HTTP/SSE cross-mode checks and known status; MISS<=2 PASS, 3..5 WARN but original exit0, >5 FAIL | NOT_RUN | preserve original threshold; script success is not proof of exactly one origin execution |
| P4 | all executed Check calls pass; metrics, histograms, 429/Retry-After, tenant/dimension labels, cardinality<3000, admin stats/global_inflight0 | NOT_RUN | metric presence is not a performance gain; identity remains trusted-loopback fixture |
| SDK | script exit0 plus all 13 runtime checks PASS; models, HTTP, usage, SSE, finish, 401, 404, client cancellation | NOT_RUN | AST includes exception alternatives, so static call-site count is not the runtime denominator |
| 配置 | CONFIG-PREPARED.json字节SHA一致；仅listen改变；可信代理/管理员身份不降级；L3关闭；Mock指标model=mock | PREPARED，未启动 | 完整配置SHA `5b0e53704d3f510a2b5fac91067638fb2c1e2548e3b89b5435b82622d6378f8c` |
| 关闭 | 原始run-all退出0且10套件完整；SDK13通过；四服务exit0/forced=false；四端口空闲；实际资源进程清空；源码/二进制后验一致 | NOT_RUN | L3关闭，不能证明启用L3的后台排空 |

ASSERTIONS-POWERSHELL.json与GATES.json保存P2/P4每个Check的原始文件、行号、条件及SDK异常分支call sites；静态分支数不作实际执行分母。P1四项离线正负例仅验证探针，历史P2/P4/SDK通过仅属于原v7收据，不冒称新组合通过。

夹具/平台失败由本线修复并另封存，产品失败保留最小复现交单一模块所有者；任何失败原件不覆盖。后续业务Go变更必须换取新构建身份，不能只换源码沿用909d；先重验受影响路径，最终提名版本再收口完整门。原始run-all自带Go/vet/结构步骤照常执行，入口之外不另重复native build/race。

后续增量复验选择（最小集合，不是已通过声明）：

| 变化 | 优先复验路径 |
| --- | --- |
| routing/collector | P1, P3, P4 route/instance metrics |
| cache/API HTTP or SSE | P2, P2-singleflight, SDK, P4 cache metrics |
| auth/ratelimit/config | smoke, P2 tenant isolation, P4, SDK error paths |
| metrics | P4 |
| test fixture/dependencies | changed suite and identity/config/closure checks |
| nominated final version | full original run-all plus exact source/binary/config and clean closure |
