# 最终888 memo原池pilot4请求（仅离线，待签票）

当前包 `native-plan-v12-03`。v11、v12-01/02原样保留；本次没有Go/编译、启动服务、发压或读取盲测题/GT/生成器。memo默认关闭；功能完成不等于原生性能完成。

## exact绑定与完整配置

源ZIP（888文件）`cee94168d49b1dbe9afa262c215d87419668d36e92fde8a52116f36513cbef51`。
Gateway `d05564b1e59aecfb18ee092b2a735d7c5897767816e6ca5d6efeb563a885e996`。
新Mock `28ea7e8989df5a69216199d68466ab87065b913eb5fc9ffb084a9d7ed676681a`。
路径索引 `native-plan-v12-03/BINDINGS.json`；包索引 `native-plan-v12-03/FILES-SHA256.json`，SHA256 `7d90961dd903f6fb1bd0252d72aded39a51bed29ddc076c90ee7391b2d20e02f`。

| 完整CFG（controls/） | SHA256 |
|---|---|
| guard-only.json | 91a5d4773356583b3afd25de3d278fe2c536875df388dbbcb40c5e6c4c3d300c |
| memo-only.json | 53dc1ed25e7e9dd303c51d3f28444ec249e87817c483dbe6bf9038a0ec27b2c7 |
| Gref.json | 29a0d0f7caed5ec9b3686707636201de698e5d751b87aee78092a57b79a0c52e |
| Gref-memo.json | 0800a9182ddb5ed60dc9b308a6f72e475aba822a28f390703f3d6a55ad45fddc |

`PAIR-MATRIX.json`记录四臂及两对；guard-only↔memo-only、Gref↔Gref-memo各自仅`/cache/l3/query_memo/enabled`不同。memo容量1024、16MiB、正TTL500ms/负TTL100ms；Gref仍是负责人冻结的idle_ratio D=.30/L=.65/H=.8，不搜参数。

## 实际公共门禁与执行阻断

实际门禁是 `../e2e/versions/final-drain-mock-v12-06/FINAL-RECEIPT.json`，不是`FUNCTIONAL-GATE.json`；其SHA256为`febad7e5515e9536af5bee09b850cbe572bd5457e9210dcc573d311d13642424`。只读核验本次新receipt；未继承v11通过，也未重跑E2E。

执行器兼容此receipt的实际字段：status须为`FINAL888_PUBLIC_FUNCTIONAL_PASS`，exit_code=0，all_10_suites_passed=true，source_zip_sha256及binaries中的两项SHA须与绑定一致，source_all888_post_exact/two_binaries_post_exact/all_resource_handles_terminal均true；随后须匹配封存receipt字节SHA。缺失、不兼容、旧源/旧Mock、未完成或receipt改变均阻断`--execute`。本包读取结果PASS，但它仅证明公共功能，不证明memo原生收益。

不带`--execute`只返回`BOUND_NOT_RUN`及门禁状态。真正执行另须总协调`01a1d26f-bfb4-7330-a17d-5cbcddcda329`签发、组长转交的新单次票：正确owner、唯一phase scope、有限有效期、独占确认、三项源/二进制SHA、PLAN SHA和四CFG SHA、臂数/C32/60秒预算均匹配。预备请求的state不是GRANTED，时限/签发字段为空，不能运行。JSON字段校验不能代替实际签发和转交。

## 待签请求与预算

待签文件：`native-plan-v12-03/NATIVE-TICKET-REQUEST.json`，当前`REQUESTED_NOT_AUTHORIZED`。
scope=`memo-native-v12-pilot4-01`，owner=`01a1d356-96c4-7391-b186-323efaafefe2`。
四臂顺序guard-only、memo-only、Gref、Gref-memo；每臂C32/60秒，发压共240秒；申请窗口1200秒（包括私有副本、预热和真实清退），严格网关停止预算8000ms。排序由组长交总协调安排，不占当前他线窗口，ETA不是归还。

confirm8须另票`memo-native-v12-confirm8-01`，申请2100秒，其中发压480秒。它仅在完整888源、两二进制、四CFG、原池/控制器字节、C32/时序、重置/预热及采样边界全部不变时，与pilot拼成每种比较三个独立反转配对。任一候选、时序或配置变动，旧pilot不得计入；须新冻结并申请每种比较三对的新执行，单独confirm8不足。

## 可辨识性与指标口径

原池65536条、完整身份34768个、重复余量46.948242%；同身份重访最小隔4000行，前4000条全唯一，首次重复第4002行。行距不等于时间；60秒不能假设发完整池。L1/L2在memo前，且TTL很短；画像Put在同一写门内两次清memo形成一个可观察失效区间，任一租户发布/模糊删除/Reset等均可使全局memo失效。实际准入、时间戳、精确层命中和失效频率决定机会；全量准入LRU推演不是选择性准入的实际上界。详见`ORIGINAL-POOL-IDENTIFIABILITY-v11.md`及`original-pool-analysis-v11-02/SUMMARY.json`。

pilot只用于机会、健康及局部复用/RPC成本观察，可否决当前启用建议，不能确认可复现CPU/P99收益或正式40/30；本池无机会也不能否定所有工作负载。Gref无负载内删除暴露时，不声称已测生命周期稳态组合。

CPU分母为测量负载窗口内完整成功的业务HTTP/SSE请求数；检索服务集合明确为gateway/Qdrant/embedding/reranker/judge。RPC分子是lookup/background各自实际client attempt差值，包含失败/取消，以同一业务成功数为分母；预热由before快照排除，停止尾部单列，缺失为UNKNOWN。memo probe命中分母为hits+misses，后续取消仍可能计数，不能当成功交付命中率；错误率另以全部发出请求为分母。未覆盖的CPU区间/进程、远端前后台lane及停止尾部保持UNKNOWN，不按RPC比例分摊或当0。主测量不启用绕过memo的observer。

离线证据：`OFFLINE-VALIDATION-v12-03.json`；validate-only及7项门禁/票据测试PASS。全部原生CPU/RPC/P99结果仍NOT_RUN。
