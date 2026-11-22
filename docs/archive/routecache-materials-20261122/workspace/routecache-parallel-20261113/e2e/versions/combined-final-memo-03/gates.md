# 合并版功能门与关闭判定表

复算：`python -B gate_table.py`。当前原生状态：**NOT_RUN**。

本版运行资格：**KNOWN_INTEGER_HTTP_FAILURE_WAIT_NEW_CANDIDATE**；完整Go/vet与公共套件只依据本版实际RESULT认定。

实际Gateway SHA：`2af71c8e520cd682669afcd3a1b7fa4811276ec64920f2e52856a894b6a15c07`；最终883文件ZIP：`f368513a3d3e130459b7876548e3b7de33440a24d61a56132443542463206b37`。

499项Go/模块与BUILD完全一致，全部883源码与合格构建源图零差异。构建/结构和指定真实窄race已经通过，未重编二进制；这不包含完整Go/vet、整数HTTP或公共E2E。

| 门 | 真正通过条件 | 当前结果 | 能力边界 |
| --- | --- | --- | --- |
| P1 | selected slowAfter < slowBefore; all 60 BYPASS; 900ms; 20/phase; original waits | NOT_RUN | healthy-node dominance and recovery remain observations/WARN; no C32 or performance claim |
| P2 | all executed Check calls pass; script exit0; MISS/HIT/body, key parameters, tenant isolation, BYPASS, SSE and cache statistics | NOT_RUN | L3 disabled; parallel singleflight is a separate required suite |
| P2-singleflight | HTTP/SSE cross-mode checks and known status; MISS<=2 PASS, 3..5 WARN but original exit0, >5 FAIL | NOT_RUN | preserve original threshold; script success is not proof of exactly one origin execution |
| P4 | all executed Check calls pass; metrics, histograms, 429/Retry-After, tenant/dimension labels, cardinality<3000, admin stats/global_inflight0 | NOT_RUN | metric presence is not a performance gain; identity remains trusted-loopback fixture |
| SDK | script exit0 plus all 13 runtime checks PASS; models, HTTP, usage, SSE, finish, 401, 404, client cancellation | NOT_RUN | AST includes exception alternatives, so static call-site count is not the runtime denominator |
| 同binary整数HTTP/L3 | 四改写必须正确HIT/L3；8精确命中正确；4类负例MISS；坏源不得复用 | FAIL：L3 0/4，精确8正确、负例4 MISS、坏复用0 | 独立开发夹具24条，不是性能或通用泛化结论 |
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
