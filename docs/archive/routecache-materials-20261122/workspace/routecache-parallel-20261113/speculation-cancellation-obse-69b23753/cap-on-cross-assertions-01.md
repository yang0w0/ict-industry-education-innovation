# capacity=ON 普通流交叉fixture最小增量计划

仅计划，未写/编译/运行新fixture。待joint最终冻结，由原作者单写一个新同包测试文件；根名、测试名、完整配置及产物名由原E2E控制器统一冻结。原两overlay及P06所有收据不改，原9roots/3handler/4case/12release与新增交叉覆盖分列。

提议新增1root含2串行subcase：ORD01正常DONE、ORD02首Write返回n1/error后真实abort。两次各1真实Do，新增2case/8release-entry，另1交叉关联summary。重用原harness、单reader/transport、双HOLD、observer/Event、quiescence、teardown、账户/wire/logger断言，不改旧ordAssemble。新assembly只负责显式capON配置和Registry.Options、新adapter及额外scalar验证。

新adapter只实现一次实际Do，原样返回同body的Response；可复用旧typed支持统计，但不得wrapper再调用旧ordAdapter.Do，避免形成第二Do。入口先记录实际ctx/request sentinel/httptrace及同代capacity快照，再在无observer锁时同步触发该trace两次WroteRequest模型通知；应只有1个真实D且scalar writes=2。没有HTTP请求，也不读取response body。

两次ctx/trace对象保留至root结束，校验各自request lineage与不同对象身份；不拿函数代码地址证明entry独立。C07的opaque CapacityDoEntry在闭包，Adapter没有token accessor；token本体保持UNKNOWN_NOT_EXPOSED，不把fixture sentinel或ctx地址冒充M4 token。最终源码factory及原M4 entry/idempotency用例承担token证明，M4只读确认范围。

从真实access log gateway_observation关联entry/choice/attempt/identity/A/D/validity：每次1choice/1attempt、AttemptInRequest=1、ChoiceDoOrdinal=1、DoCount=1，同代累计A/D相对初始各+1，trace重通知和cleanup不能改变D/A。累计计数在结束仍1，与终态live并发/work归零区分。跨epoch/两种时钟不做差；所有时间、有效性、UNKNOWN原样保留，缺失/歧义INVALID，不补零。

cap明确ON且Registry.Options实际ON；phases/其他observer/QueryMemo/cache/Queue/pools等提议显式OFF，属功能交叉而非capacity边际成本比较。用原公开fake scrape API建立标注为SYNTHETIC的零Running/Waiting基线，不启动collector/HTTP或后台worker。配置与输出由E2E最后冻结。

不扩到retry/hedge/replay/cache/subscriber；这些仍归最终源码审查及原M4/E2E既有fixtures，不冒称新cross已覆盖。失败/证据IO异常必须走原finally全部解门、abort/cancel、真实join并保留原违例。完整细则与C07已核SHA见CAP-ON-CROSS-PLAN-01.json。
