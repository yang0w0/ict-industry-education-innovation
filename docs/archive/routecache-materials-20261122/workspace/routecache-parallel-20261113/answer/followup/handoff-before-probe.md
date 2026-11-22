# 命中归因后续线

状态：公开方法复核、工程161请求归因已完成；独立Go探针 **NOT_RUN，等待明确窗口票**。同一缺票阻塞已连续三轮核实，Goal登记blocked；目标未完成，不能写为功能验收完成。前序整数合同/共享证明产品修复归缓存主线单一写入，本线不重复修改。原答案/SSE已完工交付保持不变。

## 已确认的统计边界

已读且仅复制泛化线public方法/聚合附录，未读private、生成器、题目、GT、映射或逐题数据。附录与SHA在public-evidence/。

- G0的60/60与guard的12/60是ValidateCacheAnswer去重准入判决。原源码夹具没有StoreSemantic、worker、真实接口Put或后台ready观测。
- 每条观察新建实例，允许时私有map注入一条entry并同步index.load；只直接LookupSemantic一次。6/60是同文L3控制，不是L1/L2精确层命中率。
- 同文控制G0为accepted6/missing_slot54；guard为accepted6/missing_slot6/no_fence_entries48。最终reason是互斥聚合，但没有每条槽值，不能把54全部归于task_relation='?'。
- 固定3维[1,0,0]使任何取得该向量的文本cosine=1，rerank固定logit8。0/180不能据此解释为真实BGE召回差。真实槽位、作用域、目标或上下文门可在重排前拒绝；未执行阶段的score零值不等于测得低cosine。
- 原生公开开发反例是另一类更强证据：883/2af71实际4点持久化、重启索引ready4，尺寸交换改写仍0/4。其整数输出/共享证明衔接由缓存负责人修复，不把旧受控集的全部拒绝直接归到这个新反例。元数据绑定见public-evidence/native-integer-control.json。

## 独立探针与冻结

输入为v7-repro-02 ZIP SHA `3abed1fb949873c15c65d8723bb68ab4a32b4589538a53fee2d79bfc4706f8f3`。829生产文件零修改，只追加 `source/internal/cache/answer_followup_diagnostic_test.go`。测试没有文件数据读取，也不导入评测器。

四个自有公开样例对比：带单位的矩形、未完整消费前缀的矩形、L2 TTL、长度换算。对比constant3/logit8与独立hash32消融、guard开关、每seed新实例/持续库。真实RunSemantic worker执行StoreSemantic队列和计数Put；独立等待实际写入及索引包含新条目，再记录同文L3、改写、数值/目标负例与跨租户；读取内存后端核对完整响应。后端是实现semanticStore接口的内存夹具，不是Qdrant持久化或真实BGE。

L1/L2精确控制使用另一个Orchestrator，防止LookupSemantic内置exactGate把exact_backfill误算为L3。每个L3 HIT必须确实Layer=L3。另用同一已学开发entry做公开方法式单种子map/index注入对照，记录槽值、具体mismatch返回码、实际候选cosine和原生trace。队列长度只是瞬时快照，不能替代profile_enqueue事件、Put和store计数。

按新增暴露工程摘要，另加同一探针内的reuse控制：完整候选+equivalent/unknown协议回复，以及已写入但缺完整回答envelope的候选；负例不能因固定equivalent回复而复用。这是独立功能控制，不以GT、Mock前缀或题号做线上选择，不推断历史158条逐项归因。

入口（**只有取得新有效票后**）：

```powershell
python -B run_probe.py --grant-file <新有效开跑票> --go <Go1.27.4>
python -B summarize.py --run <刚生成的runs目录>
```

运行前冻结全部源码图、Go工具SHA、测试原件、有效配置与窗口票；运行后核对源码未变。Go结束保持HELD_FOR_REVIEW，核对自有子进程/httptest收尾再正式RELEASED。本线排在联合E2E及holdout-native-v1之后、投机取消计量之前；WINDOW-ORDER-01.md仅为排期，不授予开跑。

## 已完成的161请求轻量核查

工程公开历史3376成功请求中741超258.3390486ms；扣除570慢NEW后171，慢REPEAT MISS为161（81+80）。全局request ID无重缺关联：reuse_unproved158，stage2_admission_rejected3。161均joined、未abandoned、未discard已命中结果、最终采用upstream。cache_stored=true仅证明精确响应Store/Complete，不证明此前候选已完成L3画像。

这些历史两臂reuse_shadow=enforce且未配置answer_guard，不能归咎新guard。Lean日志缺候选数/ID、score/margin和l3_trace；候选资格、reuse_unproved细分、3次准入拒绝的具体资源/截止原因及可挽回命中数量均UNKNOWN。完整结果和复算入口见engineering-repeat-miss/HANDOFF.md；派生summary新增字段的SHA变化已单列，原log/config/audited SHA均未改。

## 尚未交付的实测项

独立开发探针尚未获票执行，因此没有本线实际Put/ready/候选漏斗的通过结论；不得引用准备代码为实测。原生Qdrant/BGE完整链、最终新组合、盲测和正式D/G性能均不属于这里已完成的测量。当前无生产补丁、无新二进制、无新性能结论。轮到本线后必须运行并更新本交接与TASK-STATE.json，才可关闭本Goal。
