# AIPerf客户端读流结束核查

现有004两臂8192/8192完整请求均不能提供真实完整HTTP body读流结束时刻。Γ=Σ(完整readstream-end−最后非空正文)的全请求总和保持null，完整read-end并发及client reissue gaps也保持null。原主TTFT/全请求TPOT和失败结论不变，原成功响应区间并发保留原定义、单列proxy。

## 源码调用链

- transport `aiohttp_client.py:232`确有内存中的end_perf_ns：完整SSE reader迭代及残余解析后取样，仍在HTTP response和ClientSession的asyncwith内部，早于context清理/connector释放；不是导出处理时间，也不等于OS socket EOF。
- SSE reader逐chunk迭代并yield所有消息，收到[DONE]不提前break；随后继续读到底层HTTP body iterator耗尽并处理残余消息。HTTP body耗尽与TCP连接关闭不同。
- `aiohttp_trace.on_request_end`仅记录响应头；trace.response_receive_end是最后iter_any chunk。
- `record_processor_service.py:533`取最后SSE perf并在574传给metadata；463优先它而非真实record.end_perf_ns。故metadata.request_end_ns名字虽含end，实际是末SSE事件的wall映射。
- RawRecordInfo/RawRecordWriter只保留start_perf_ns和responses，丢掉真实transport end字段。RequestLatencyMetric则特意使用最后非空正文−start；HTTP total是分阶段耗时之和，到末chunk，均不能冒充全流结束。

|臂|精确UUID/标签覆盖|metadata end=末SSE覆盖|真实read-end覆盖|Σ末SSE−末正文proxy 秒|真实Γ总秒|
|---|---:|---:|---:|---:|---|
|control-2ms|8192/8192|8192/8192|0/8192|None|null|
|treatment-8ms|8192/8192|8192/8192|0/8192|None|null|

最后正文戳尝试由原生逐请求request_latency的ms值精确转整数ns，加已封存start_perf_ns重建；不重解任何SSE packet正文。严格Decimal转换覆盖control5770/8192、treatment5839/8192；其余导出浮点显示值不能直接精确转整数，保守记null，未四舍五入凑值。因此连完整末SSE−末正文proxy总和也记null，不将部分已测之和冒充8192总和。残差负值不裁掉。末SSE戳与raw最后response.perf_ns、scalar end、metadata wall差的perf还原逐条完全一致。全ID、两种末时刻、proxy及null覆盖在JSON保存。

## 并发和补发边界

- control-2ms原proxy均931.7389930209085、峰1024、跨度20.7881357秒，持续分布{'1000': {'duration_seconds': 17.6528526, 'fraction_of_full_span': 0.849179207541925, 'longest_continuous_seconds': 17.6528526}, '1024': {'duration_seconds': 9.5820847, 'fraction_of_full_span': 0.4609400688104994, 'longest_continuous_seconds': 0.3707667}}；这是start→final SSE event，实际完整read-end/credit占用并发未测。
- treatment-8ms原proxy均928.568407025335、峰1024、跨度20.1760001秒，持续分布{'1000': {'duration_seconds': 16.9897986, 'fraction_of_full_span': 0.8420796250888203, 'longest_continuous_seconds': 16.9897986}, '1024': {'duration_seconds': 9.2632982, 'fraction_of_full_span': 0.4591246111264641, 'longest_continuous_seconds': 0.3542316}}；这是start→final SSE event，实际完整read-end/credit占用并发未测。

每个worker同时复用多个credit；现有UUID/correlation在单turn请求中没有稳定并发槽身份，导出也没有credit-return发送时刻。credit_issued→request_start可单列，但不能按worker内顺序配成client reissue gaps。

Γ严格是整个scope逐请求残差之**总和**，此处scope各8192；不能把均值误称总和，也不能扩成65536。即使末SSE proxy很小，后续HTTP body终结、context退出、worker最终处理或credit返回仍可能有未导出的等待，不能用proxy给真实Γ补0或宣称小上界。120秒timeout配置也不是完整收尾时间的硬保证。

## 最小兼容观察方案（未实施）

原生RAW+HTTP trace两个flag已经启用，没有发现可证明导出真实post-reader marker的现成额外flag。下一步仅设计并独审外置、有界native record observer/postprocessor：在原RequestRecord仍存在时，按UUID旁录已有start/end_perf_ns及error/来源标记，区分真实transport字段与ParsedResponseRecord fallback；不覆盖原导出、不改变native统计/发压逻辑，两臂完全一致，需资源预测和observer开销核验。若要精确补发间隙，还需真实credit-return及后续issue的可验证关联，不能从worker ID推断。

本核查不安装hook、不修改venv、不授权新压力。仅当它能区分一个有机制依据的真实策略与指标外等待，root才评估最小诊断。独立owner另审原生hook能力；当前Γ未知不能补成0来闭合可行性证明。
