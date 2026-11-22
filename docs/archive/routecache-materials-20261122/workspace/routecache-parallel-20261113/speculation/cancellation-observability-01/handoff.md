# 取消、真实停止与槽位释放：独立计量交接

本线结论状态：完整对齐功能探针完成，详见下方边界与原始证据。

旧 `../HANDOFF.md`、旧 0/100ms 结论及原始十臂证据保留。业务策略仍为 0ms；P100 已淘汰，本线不调整路由权重、不优化或改变 Mock sleep，不声明真实 GPU 成本或正式 D/G 通过。

## 关闭数据复核

- 14 个关闭臂、23084 请求：旧十臂输入重新验 SHA，新增 WC08 已关闭四臂按 request ID 复核原始 Mock 终态/单位。`evidence/closed-alignment/SUMMARY.json` 与额外输入 SHA 可复算。
- 独立恢复 33 个正常关闭 gateway 臂的 telemetry：`routing-effective-02/02-M20T` 的四节点采样和最大 38；`independent-route-spec-01/02-R0` 最大 39，HTTP 配置均为 C32。38 确有记录，但这些分别查询节点的和不是原子同时峰值。完整分母、采样数、配置二进制 SHA 在 `ALL-CLOSED-SAMPLED-PEAKS.csv`，每个输入 SHA 另存。
- 旧日志有网关 Do 开始/取消发起/本地释放，以及 Mock 的相对接收阶段时长和终态；缺少共享时钟的实际接收、取消观测、停止、槽位释放。旧数据不能补出这些缺失事件。1150 HIT / 564 个丢弃 Mock 单位的原结论不改写，564 不是取消后的单位数。

## 最小观测补丁

9 个文件变化：Mock main、生命周期实现/测试、三个适配器诊断时钟文件、一个 API 私有探针测试、Mock 契约文档及新增计量契约。生产 API、路由、P100 和业务适配器 Do 逻辑没有变化。

`--lifecycle-trace` 默认 false；开启后独立记录接收、取消**观测**、生成停止、槽位原子增减前/后、实际原子操作返回的 inflight 值，以及 decode 单位开始/完成的总数和取消观测时快照。所有 sleep 表达式和容量/调度参数保持。终态队列有界非阻塞，丢日志计数单列。

Windows 私有测试父子进程在同一主机、同一次系统启动内运行，用共享 QPC ticks/frequency/domain 对齐；不同主机、重启、不同 domain/frequency 或 process-local fallback 禁止相减。相差一 tick 的先后关系不确定。依据：[Microsoft QPC 契约](https://learn.microsoft.com/en-us/windows/win32/sysinfo/acquiring-high-resolution-time-stamps)。这不是对历史日志补造公共起点。

槽位释放被两个 QPC 时刻夹住，返回的 inflight 值直接来自该次 atomic Add；生成停止记录在 decode 循环/非流式既有 bulk wait 结束。回调 join 在生成和 slot 释放后发生，不延长被计量的 slot 生命周期。开启诊断仍有额外开销，禁止把短测当成性能验收。

网关取消发起仍保留网关 elapsed ns。私有适配器记录的是上下文取消**观测**，不是取消发起瞬间；HIT 用触发 lookup 完成的时刻另列，禁止冒充取消发起。若后端取消回调调度晚于停止，停止延迟为 UNKNOWN 并列原因。Mock 已启动但取消前在途的一步可能在取消观测后完成：`completed_after_backend_cancel_observed` 与 `started_after_backend_cancel_observed` 分列。

完整契约：`source/docs/interfaces/mock-lifecycle-trace.md`。

## 四场景回归与测量

固定私有 Mock：base-latency=120ms、tpot=12ms、输出8个模型工作单位、关闭 prefix reuse、seed=20261113、仅 loopback 39190。三轮四场景：真实前端 HTTP 断开（后端仍在 prefill）、真实业务 API 的 HIT 取消（后端已返回 headers/开始 decode）、reranker 故障后的唯一回源复用、上游完整结束后的迟到清理。API 直接复用原 fixture 和实际 HTTPAdapter，未改业务流程。

|场景|请求|已观测单位|有取消工作快照的样本|取消观测后完成单位|观测取消→停止均值 ms|最大 ms|观测取消→slot释放上界最大 ms|
|---|---:|---:|---:|---:|---:|---:|---:|
|client_disconnect_prefill|3|0|3|0|119.132|119.433|119.434|
|hit_cancel_decode|3|3|3|3|10.841|11.006|11.007|
|late_cleanup|3|24|0|未观测取消|未观测取消|未观测取消|未观测取消|
|lookup_failure_fallback|3|24|0|未观测取消|未观测取消|未观测取消|未观测取消|

实际原子 acquire 在途峰值：2；完整性门=True；缺 lifecycle=0，缺 stage=0，显式丢日志=0。



历史失败保留：native-01 的功能通过，但 start/return 指针别名导致整链对齐失败；native-02 在模块缓存只读覆盖处失败，0/12业务、0/4Go。已发布02归还原件保持 SHA `9abe275ec64508ffc9c499ae916603017b82856bc92ac8715ab65f7eb6f7dee4`，增强核查另作引用附件，不改原件。V03新入口只从本线私有种子复制到每run独立新modcache，既有只读文件不覆写，原Go V2源码不变。

本次通过的是 `evidence/native-03`：四个原窄Go命令0、12场景、6取消样本；driver/全部Go/test/Mock及后代、本root/gotmp残留实际查空，39190可绑定，forced=false。归还回执 `evidence/native-03/WINDOW-RETURN.json` 已一次发布 SHA `8f5916790bc138b4c9ff2e2fceb7c40571af4ab3b0a4b0d953ccb281ca7248d5`，不得原地增强。严格统计以外另验原始ID、全部事件先后、工作单位和源ZIP/map，见 `FULL-ALIGNMENT-PROOF.json`。本票禁止race/fullGo/AIPerf/真实模型，均为 NOT_RUN_NOT_AUTHORIZED，不是这些检查通过。没有修改Mock stream03、根排空01、路由权重或0ms策略。

无取消观测的完成请求与丢日志/跨时钟/迟到取消分开；空值不补零。每请求原始 QPC 事件和网关过程字段在 native 目录的 `api-probes.jsonl` / `mock.log`，复算 `requests-aligned.csv` 和 `SUMMARY.json`。只测实际 Mock 工作/槽位，不换算真实 token、GPU 时间或真实 Qwen 行为。单进程小样本无法证明 C32 长负载平台收益。

## 版本与复现

- 原集成源码 map SHA：`f3da6794ce92ac12c7c3bc94471b3358c887e3aff8731f04a2fe799c162ea275`；原缓存 ZIP：`3abed1fb949873c15c65d8723bb68ab4a32b4589538a53fee2d79bfc4706f8f3`。
- 当前私有 source.zip SHA：`1fda6c263718b385f826f0901731072aefbce4dfcdac22c5a2395738f3aca25c`。
- changes.patch SHA：`93469b222775ba2f2fce66f2dbc04bc101b50e3cd75775190e73a50aa42bd4ec`；`PATCH-MANIFEST.json` 逐文件给出原/新 SHA。
- source.zip 是全部 Go 源码加所需 fixture、配置和 Mock 契约的私有快照（539文件），不是原库所有历史文档/产物的副本。原库/两条主线未写入；Go 缓存、临时目录及模块缓存均使用本线副本。
- 该快照基于已封存 v7，不能整树覆盖更新的 v9+ 缓存产品源。实际集成只按九文件差异和原文件 SHA 合并观测/回归，并在最终组合版本重新验证；其余 Go 源码只为复现实验保留。
- `reproduction-v3/REPRODUCTION.json` 已验证对冻结原字节按 manifest 应用九文件替换后，539 文件逐字节复现 archive。diff 供审核；此复现不依赖 Git 的 CRLF 转换。新增源版本若基线 SHA 变化必须重新核对，不能覆盖合并。
- 每次 native 执行在自己的 evidence/native-* 目录保留 source-snapshot.zip、source_sha256、命令、Mock 二进制和原始日志；失败源版本不被后续修复覆盖。
- 当前通过的受测源 snapshot ZIP 为 `981472260f5a3a6545abf3e2e19b0c5d9157ad20bbca9f13b8bb4dcd8ae2fc69`，Mock SHA 为 `362041207ad392f94858c2f3f0c281cffb2cda487a2085dacbd1c73ebe8975ae`。归档压缩设置与source.zip不同；已逐539文件验同一签定V2 map。原V1导出和两次失败都保留。该结果只绑定私有v7诊断源，不外推到最终888/v12平台或后续候选。

```powershell
python -B -m unittest discover -s tools -p test_analysis.py -v
python -B tools/align_closed.py
python -B tools/scan_closed_peaks.py
python -B tools/reproduce.py --out reproduction-new/source
# 现有已关闭数据复算；不重跑已消费票
python -B tools/analyze.py --folder evidence/native-03
# 新原生执行必须另有总协调签发、组长转达的有效新票和实际唤醒
# 已消费01/02/03票均不可复用；本轮无race/fullGo权限
python -B tools/write_handoff.py
```

`WINDOW-REQUEST.md` 和 `TASK-STATE.json` 记录窗口范围/状态；排队消息、RELEASED 文件和本交接均不自行授予窗口。未来集成只需审核并合入默认关闭的 Mock/诊断时钟和回归，不需要改变业务投机策略。原路由主线继续已派发工作，正式性能目标仍由原负责人验证。唯一日常对接为路由与性能组长01a1d4a5-a05f-7281-9ba3-529f05da748f；只转达总协调有效新票，身份和排队信息都不是授权。②有界流走查是另一个仅离线候选任务，记录在analysis/bounded-stream-next，不在本次Native03中夹带。
