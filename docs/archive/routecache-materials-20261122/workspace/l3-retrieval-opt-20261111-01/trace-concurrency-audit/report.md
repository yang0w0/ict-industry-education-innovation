# AIPerf v3 并发离线审计

结论：原 baseline 的 trace wall-clock 峰值 65 是独立 wall/perf anchor 造成的事件顺序伪重叠。没有发现应用请求/输出并发超过 64；公共 monotonic 时钟的保守应用包络两臂均为 64。不能将这些导出物解释为已测得 packet、HTTP EOF 或 TCP 物理连接并发。没有放宽 64 阈值，也没有重跑负载。

| 计算口径 | baseline（1208条，4 workers） | gateway（2009条，4 workers） |
| --- | ---: | ---: |
| 原 trace headers callback → 最后 body chunk（各记录独立 wall anchor） | 65 | 64 |
| 原 trace 超过64的连续区间数量 / 总时长 | 1 / 1400 ns | 0 / 0 ns |
| trace request_send_start → 最后 body chunk | 65，1段，74000 ns | 64 |
| raw.start_perf_ns → 最后 SSE [DONE].perf_ns（公共QPC应用包络） | 64 | 64 |
| metadata.request_start_ns → request_end_ns（仅佐证） | 64 | 64 |

全部 3217 条记录的 raw response 时间有序，末条包含 SSE `[DONE]`，interval 有效、终态 active=0。native/raw 的 request ID、metadata 完全对应且无重复。每条都精确满足 `metadata.request_end_ns - metadata.request_start_ns == raw.responses[-1].perf_ns - raw.start_perf_ns`。

## 唯一超峰与反证

原 trace 唯一 65 区间为 `[1794437080385420400, 1794437080385421800)`，持续 1400 ns。65 条 active 记录及文件行号完整保存在 `overlap-records.json`，不含问题、答案或 payload。

| 边界记录 | 完成旧请求 | 进入新请求 |
| --- | --- | --- |
| session | NEW-00373 | REPEAT-00426 |
| client request ID | dc807455-1df9-4954-a0e5-cc94d50431a4 | 45589d5d-47ab-4eb6-80ba-d396a4d2489d |
| worker | worker_a9be3461 | worker_a9be3461 |
| native / raw JSONL行号（1起） | 790 / 395 | 812 / 406 |
| trace wall端点 | response_receive_end=1794437080385421800 | request_headers_sent=1794437080385420400 |
| raw monotonic端点 | 最后SSE=173430993769300 | predispatch start=173430994599600 |

两边界来自同一 worker。公共 perf 时间里，旧请求完整应用输出收到后 **830300 ns** 新请求才进入 predispatch；新 header callback 实际还会更晚。原 wall trace 却显示 header callback 提前 1400 ns，二者至少有 **831700 ns** 的相对时轴失真。这排除了该 trace 65 代表这两条应用请求真实重叠的解释。它不是“trace 收尾回调比完整输出更晚”的证据：本次 SSE 路径没有用 cleanup callback 给 response_receive_end 赋值。

`metadata.request_end_ns - trace.response_receive_end_ns` 在 baseline 有1132/1208条为负（范围 -84400..1108500 ns），gateway 有1839/2009条为负（-358100..1479200 ns）。metadata end 和 trace end不是可任意拼接的同一原始时轴。导出物未包含 trace reference pair，无法精确还原 header 对应的原始perf时间，也无法区分wall采样延迟、wall调整等具体误差贡献；本报告只认定独立anchor的未对齐误差，不臆测其子原因。

## 安装代码中的字段语义

本报告核对的是该机器实际安装文件，SHA256保存在 `summary.json/source_sha256`；不是仅按版本号推断上游实现。

- `aiperf/transports/aiohttp_trace.py:99–103`：独立采样 `(reference_perf_ns, reference_time_ns)`，由 `trace_models.py:465–481` 计算 `trace_wall = reference_time + event_perf - reference_perf`；export 在504附近排除 reference pair。
- `aiohttp_trace.py:208–214`：`request_send_start` 来自 aiohttp `on_request_start`，早于连接等待、header/body写出，不是首字节已发送。
- `aiohttp_trace.py:269–276`：`request_headers_sent` 是header trace callback。`aiohttp/http_writer.py:214–224` 实际先 await `_on_headers_sent`、随后才序列化/缓存header；`send_headers` 在226起才写出。因此字段名不能被当成socket写出完成的精确物理端点。
- `aiperf/transports/aiohttp_client.py:152–159`：重配 `record.start_perf_ns` 与 `record.timestamp_ns`，随后进入 `session.request`。raw start 是在HTTP请求发送前的保守起点，其wall/perf anchor独立于trace的anchor。
- `aiohttp_client.py:183–208`：SSE 使用 `response.content.iter_any()`，直接为每个body chunk采perf；`response_receive_end_perf_ns` 是最后body chunk进入tracked iterator时刻，不是EOF或session cleanup回调。232附近的 `record.end_perf_ns` 在SSE循环结束之后，且未包含在raw导出中。
- `aiperf/transports/sse_utils.py:131–133,180`：每个chunk进入SSE reader后再采perf，形成 `raw.responses[].perf_ns`；同chunk多个事件共享这个采样。它代表内容chunk已收到、SSE事件可解析的时间，不是token实际生成时间，也不是HTTP EOF。
- `aiperf/records/record_processor_service.py:532–535,453–472`：先捕获最后raw response perf，再以 `record.controller_timestamp_ns + last_response_perf - record.start_perf_ns` 计算 `metadata.request_end_ns`；metadata start取record controller wall anchor。本次每条导出均验证该算式精确相等。
- 本机Python 3.12.14 的 `time.get_clock_info('perf_counter')` 为 `QueryPerformanceCounter()`、monotonic=true、adjustable=false、resolution=1e-7秒。Python官方3.12文档明确Windows从3.10起perf counter在所有进程使用共同clock；Microsoft说明QPC适合同一系统高精度事件时间间隔，独立于UTC。依据：[Python 3.12 time](https://docs.python.org/3.12/library/time.html#time.perf_counter)、[Microsoft QPC](https://learn.microsoft.com/en-us/windows/win32/sysinfo/acquiring-high-resolution-time-stamps)。不同机器的perf值不能直接合并。

Mock在 `[DONE]` 后没有额外应用body写出，来源与hash见独立只读审计 `MOCK-TERMINAL.md`。因此本次 `raw.start_perf_ns → 最后[DONE].perf_ns` 覆盖从HTTP发送前到完整应用输出收到，是请求/输出并发的保守区间；传输层结束标志、TCP存活及cleanup持续时间仍不在该定义内。

## 最小修正与离线复算

原执行脚本先复制为 `../aiperf_compare.v3-executed.py`，SHA256为 `f41b09a32f80840b6d7e6b3b630b33684f2710200de40e105ebff100903c51a9`。修正的外部 `../aiperf_compare.py` 使用同机公共QPC应用包络，并严格保持64；原trace峰值、超64区间及持续时间以独立诊断字段保留。旧检查 `valid_http_intervals`、`actual_http_peak_at_most64` 明确迁移为 `valid_application_intervals`、`actual_application_peak_at_most64`，避免误称测得wire并发。保留的 `http_concurrency` 历史容器字段具有完整basis说明。

复算命令（纯离线）：

```powershell
& 'workspace/aiperf-mock-c200-60s-20261103-002925-0bb14c\venv\Scripts\python.exe' 'workspace/l3-retrieval-opt-20261111-01\trace-concurrency-audit\audit.py'
```

离线脚本以AST仅提取修正脚本的两个纯函数，不import benchmark harness。9个回归通过：独立wall anchor伪65而raw64通过；真实raw65拒绝；半开区间端点相等不产生瞬间65；缺DONE、缺responses、boolean/缺失perf、end<start、response乱序拒绝；空输入不通过并发阈值。

`reanalyzed/baseline.analysis.json`、`gateway.analysis.json`、`summary.json` 是单独结果；`verification-receipt.json` 为修正后离线核验收据，两臂应用包络peak=64且重分析检查全通过。除并发派生字段、检查名称和离线来源外，其他质量/计数/性能字段从原analysis原样承接，未重新判断问题或答案。原 `summary/analysis/receipt/exports` 的11份证据在复算前后SHA256一致，原失败结果仍保留；没有运行HTTP、Go或benchmark，没有改生产源、Mock参数或10k holdout，没有将Mock结果提升为真实模型性能结论。
