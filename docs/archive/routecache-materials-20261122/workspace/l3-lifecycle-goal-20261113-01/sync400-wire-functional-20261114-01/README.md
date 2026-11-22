# 同源 400ms 真实 wire 功能请求

这是原L3作者的隔离配套包。旧900-01、900-02产品封包和49项sync候选封条均不改。本包没有Go overlay、额外Go根或产品改动；使用W1R2实际fresh build的网关可执行文件，通过**正常HTTP Handler**和已有 `/__test/cache/seed` 入口验证，避免typed SemanticLookupResult、ResponseRecorder、HIT header代替完整交付。

## 当前事实

- 新900-02源ZIP724d72ab…/map6014f354…已获W1R2 PUBLIC_PASS并正常归还，协调回执29151093…绑定实际target4root/6leaf、public10/10、SDK13/13、fullGo/vet和四信号预期分支。BUILD a27c2b95…中5条target/build/buildinfo命令exit0，原runner/finalizer实退、Job0、无强制。
- 本包已核2个实际二进制SHA、关键当前build源码与冻结map一致及实际结果/返回链。网关是W1R2目录里的9e0e…；其字节与旧失败构建相同，资格属于本次900-02构建及返回，不能把旧W1失败转成PASS，也不能把旧失败推广为“此binary永远失败”。
- **400ms实际功能、G0物理银行/性能配置准入、新资源门及新票仍未满足。** 本包功能wire执行0。W1R2原票已消费，不能复用。没有重新build、Go或重复公共测试请求。

## 实物与场景

`wire_fixture.py` 是可运行driver；`fixture_protocol.py` 是同进程受控HTTP依赖；`wire_oracles.py` 核验实际完整SSE、同请求ID、最终source、预算、join及完整缓存写回。`CASES.json` 固定公开fixture问句、具体输入及oracle，`REQUEST.json` 给原E2E runner组合；`RUN-BINDING.template.json` 是其运行时身份接口，模板不授权执行。

根名 `Sync400WireGate`，policy根 CONTROL/EXPERIMENT；每侧8个case，共16个**Python wire叶项，新增Go根/叶为0**：

1. 同事实异表述真正确HIT，真实StoreSemantic建立锚点，真实enforce verifier HTTP有证据，最终完整L3回放。
2. late422、late427：在真实向量请求进入且实际上游写出headers后，分别真实hold422/427ms。CONTROL预期正确HIT，400预期timeout→同次已有Do的完整回源；保持正文/状态/来源，迟到锚点不能翻回或污染写入。
3. 既有“异常场景”公开负例，以及认证tenant不同的scope负例；实际guard/作用域拒绝，不能靠timeout/dependency error蒙混通过。
4. 真正MISS但body延后600ms，实际客户端首content时间≥600ms，证明headers就绪不能替代正文或400ms首token保证。
5. lookup真实pending时调用管理Reset，之后才释放旧锚点，安全回源且不能仅靠timeout通过；另有真实pending时主动断开客户端，实际499、lookup joined，不能当成功交付。

14次初始成功、2次明确主动取消；10次MISS后再发相同请求，必须在L1/L2取得**同一完整回源body**，不能拿L3/HIT header替代完整精确写入，共26次business attempts、24次完整成功、2次预期取消。seed16/Reset2及实际health/readiness探测另记，不混入业务分母。每叶全新网关进程和全新受控点库，既有正例才预置，绝不将性能原池未来答案预填。

422/427是本fixture的向量响应hold时间，**不是**精确回放两条历史请求的L3总耗时；实际handler elapsed、Do返回/lookup完成顺序及客户端contentTTFT都会测量。本包任何功能时间均不作为native收益。既有异常上游/部分body/TTL等源码覆盖引用仅有W1R2公共package级PASS，逐根实际执行在原报告未暴露则UNKNOWN；不另开Go轮补根名。若a285判定适用覆盖不足，沿既有W2/public组合补明确范围，不能据本8场景声称全部guard路径已动态证明。

## 配置及证明范围

两份完整JSON在 `configs`。相对原已冻G0派生CONTROL的**14处共同差异**逐字段列于 `CFG-DIFF.json`：仅loopback监听、8个原endpoint URL映射到受控HTTP（保持8个id/权重）、embedding/rerank/judge endpoint、vector地址/collection。该文件另列相对原始冻结G0的**全部16处**差异，包含先前共同显式关闭phase/capacity的2处。CONTROL/EXPERIMENT之间只有 `/cache/l3/sync_budget_ms`1000/400。staged+overlap、query1000/acquire25、并发、0.7/0.06、reuse enforce、cache读写、G0六权重、TTL与现有fence均不改。原PUBLIC HANDLER的legacy/reuseOFF配置不用于此门。

每个gateway实际argv为 `[W1R2gateway,-config,本叶完整冻结JSON,-semantic-shutdown-drain,8s]`。两侧共同启用已有测试seed接口，diagnostics=0、GOMAXPROCS=2；禁用的phase/capacity/scalar保持共同值。driver从父环境去除QDRANT__/LLAMA_ARG_/MAAS_GATEWAY_覆盖后显式设置所列值；实际关键env值、全环境SHA、argv、配置SHA、保留HANDLE的PID/原始创建FILETIME及退出均落盘，16叶全环境SHA必须相同。

受控embedding固定3维、reranker固定score4、judge明确固定equivalent；Qdrant只返回**网关真实profile PUT的锚点**并按实际7scope/has_id过滤，不从当前query伪造payload作用域。模型判断和真实向量库性能均不由此证明。改成受控网络依赖与单点bank是双方共同的功能夹具条件，**不是33000物理银行/native性能G0资格**。

Mock准备/写出anchor、gateway实际召回/首次已证拒绝、最终完整交付分开记录。socket write成功不能证明gateway收到；diagnostics关闭时内部候选和首次拒绝缺证即UNKNOWN，不能从最终MISS反推某stage或全库未召回。Observer nil也不由diag0推断。本门Memo一直OFF，不为其造机会。

## 与既有W2 runner的精确接口

唯一fixture作者为f6c；9a61只维护既有runner/composition/请求，a285复核，90d仅在真实产品缺口时归口。提交本包SHA给缓存组长，经既有调度摄入；不得新开线程、作者或机器轮。新票必须把本request SHA和fixture limits列入 `fixture_requests`/`fixture_limits`，同时签署runner request和其support manifest。fixture不会写或消费票/全局登记/nonce。

原runner组合后，创建真实 `outer_claim`（本次新nonce/ticketSHA/output），并写运行时binding，包含原runner保留HANDLE的父PID/创建FILETIME、新grant及不可变GRANTED登记的实际SHA、runner support/request、phase wall/monotonic cutoff。父runner必须为实际直接父进程；fixture检查自身在Job，**exact ownedJob身份/全树账由父runner保留HANDLE与终态证明**，不能以any-Job检查代替。

完整命令为：

```powershell
$env:RC_SYNC400_BINDING_SHA256='<actual-runtime-binding-sha256>'
python -X utf8 -I -B workspace/l3-lifecycle-goal-20261113-01\sync400-wire-functional-20261114-01\wire_fixture.py run --binding '<actual-owned-W2-binding.json>' --binding-sha256 '<same-actual-sha256>'
```

这是签署后的执行接口，当前没有binding或新grant。缺失接口/票/身份会在任何listener或gateway启动前拒绝。`inspect`只读，不开启网络。

本子请求420秒（最多360秒准备/16叶/复核，外留60秒实际返回），每叶20秒含4秒startup、3秒profile、受控请求/回放和**8秒网关停止**；2核、Job私有提交及采样RSS各3GiB，磁盘增量512MiB、日志32MiB，端口48990/48991。估计未实测，不能延长；须由9a61合并进入既有W2总预算，若原票容不下则不能派发。全局资源、peer占用和新票由父级准入；driver额外检查单叶/总wall+mono、磁盘/日志，拒绝下一叶，保留失败/退化。

网关与同进程HTTP依赖同属于父ownedJob；实际8秒stop包括隐藏console信号helper，若强制kill或超预算则FAIL。每叶真实exit0、semantic_shutdown_drained worker_joined/active0/pending0/未强制、所有依赖handler线程退出且端口可复用才PASS。父级实际exit/finalizer/Job0/协调消费前，driver结果只能是 `PASS_FUNCTIONAL_ONLY_PENDING_OUTER_RETURN`，不能默认返回完毕或native性能准入。

## Memo补充摄入

`MEMO-INTAKE-ADDENDUM.json` 已逐SHA核96c18项包和组长独审。指定48K原序任意0≤P≤48000下D(P)=P、H(P)=0；没有首次重访，按项目SHA256假设与once-each/fresh-memo范围。实际P/hits/TTL/publication/LRU仍UNKNOWN，本次不重读48K资产、labels或私有数据。

Memo存的是最终SemanticLookupResult；hit会绕过内部s.lookup/evaluateReuse完整verifier，只有外层ctx/finalFence/delivery再检，不能说“只缓存候选、全guard每次重跑”。此事实单独不证明wrongreuse。Diagnostic非nil或Observer非nil分别旁路，diag0不等于Observer nil。主线MemoOFF，不排零机会ON窗、不粗化key/换池重排/预填；4→1机制不归因161/E2E收益。
