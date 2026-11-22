# 900-02：放大守卫测试输入修复

状态：**仅一个 `_test.go` 文件变化，联合生产逻辑未改；新revision未运行Go/build/gofmt/public，二进制NOT_BUILT，须新票先定向再完整public。**

900-01、W1原始FAIL与全部旧封包保持不变。W1据协调回报在 `TestAmplificationGuardRequiresBothConditions/并发越拐点但尾延迟正常` 失败：Sleep(1ms)产生的实际tail为22.750ms，超过10×0.85=8.5ms，且inflight8>6，按实际输入触发合法。原测试/control.go与891同字节；本次不把该结果武断归因于调度或三方合并。9e前缀网关是已构建但PUBLIC_FAIL，不是通过。SDK13/四信号及后续public未跑；原actor/finalizer真实归还由验证组负责，本作者不重用W1票。

唯一产品差异为 `source/internal/routing/amplification_guard_test.go`，其余899文件原字节。四份完整功能CFG与900-01原字节相同，功能/工程来源界限不变，仍不得当作G0/R0性能配置。

## 确定性机制

真实 `BeginWork(4096) → StartDecode → Advance(1..4)` 保留，增加LiveWorkSnapshot断言：剩余工作量为原值+4096−4、ActiveDecode增加1、Concurrency不被改变；ticket在测试cleanup释放。真实时钟可能形成的TPOT仍是实际实例观测，不把它改造成指定值。

然后取得真实 `inst.Snapshot()`，仅为返回的局部 `v.Signals.RecentTPOTMS` **新分配**四项数组并填1.0或12.0，交原 `s.controlObserve(v, s.cfgSnapshotForTest(), now.Add(...), true, 0)`。没有调用SetRecentTPOTForTest，没有写真实instance/生产Signals，没有新增生产clock。该边界遵循协调“只改本次快照”的指令；现有setter虽也为测试而设，本revision不实现第二条路径。

原两个四次连续窗口循环原样保留，每次另核实际cv.TailMS为指定1/12（浮点读数比较容差1e-9，**不是守卫阈值变化**）、baseline为10且值有限。全部原测试root、原11条失败断言及条件原样保留；knee6、trigger0.85、recovery0.70、WorsenWindows2、Hold60000与ampGuardCfg均不变。

## 原断言与组合

| 原用例 | 输入与保留的结果断言 |
|---|---|
| EntersAndPinsSlotsToKnee | inflight8/tail12：四次真实controlObserve；进入守卫、slots6、原因含拐点、生效预算6、真实inflight仍8全部保留。 |
| RequiresBoth：未越拐点/高tail | inflight4/tail12：四次观察，最终不得进入守卫，原断言保留。 |
| RequiresBoth：越拐点/低tail | inflight8/tail1：四次观察，最终不得进入守卫，原失败用例的名称/断言保留，消除Sleep输入污染。 |
| 新增双false表项 | inflight4/tail1，沿同一四窗/原最终拒入断言补全两条件真假组合，不删减原用例。 |
| OffLeavesSlotsUntouched | 即便inflight8/tail12、knee1/trigger0.01，关闭时不入守卫、Enabled=false、Slots0、预算0全保留。关闭分支不伪造已读tail。 |
| KneeIsReportedEvenWhenGuardOff | 默认拐点读数原测试整段保持。 |

定向静态名单为4个原top、6个叶（原5叶加一个双false），不是已运行/通过计数。该修复验证控制器对确定窗口的判据，并保留真实工作量路径；不声称测试了真实时钟TPOT采样精度或整条集成时序。

入口 `FINAL-CANDIDATE-RECEIPT.json`；新源码ZIP/map在delivery，唯一差异patch为 `TEST-INPUT-FIX.patch`，断言/阈值保留证据见 `ASSERTION-PRESERVATION.json`、`SOURCE-DELTA.json`。parent-reference仅为旧01历史材料，不是新revision运行绑定；E2E须重新绑定900-02的源、四CFG、新票和后续实建binary。旧P06/组件/public资格均不转移。
