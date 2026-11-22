# 原生日志能力核查：无可配的逐进程文件或完整 credit 终态导出

只读安装源核查，未发压、未启动服务、未改原生核心/计时/统计、未扣账。本回执不恢复 C8、不补 requests_cancelled=0，也不把共享写文件推测写成已证损坏根因。

## 可配置项与边界

- 安装模型为 aiperf.config.logging.LoggingConfig：logging.level；extra=forbid。当前没有 per_process_log、文件名模板、service/PID 后缀或文件模式字段。
- Environment.LOGGING 的唯一模型字段为 QUEUE_MAXSIZE，对应 AIPERF_LOGGING_QUEUE_MAXSIZE；它只控制日志队列容量，不改文件 sink。
- AIPERF_DEV_DEBUG_SERVICES / AIPERF_DEV_TRACE_SERVICES 可以提高指定服务的级别。common/logging.py:149–158 使用这些字段；并不改变文件路径或提供跨进程文件锁。
- OutputDefaults 在 config/artifacts.py:46–47 固定 LOG_FOLDER=logs、LOG_FILE=aiperf.log。create_file_handler 在 common/logging.py:226–245 对同一目录使用 stdlib logging.FileHandler，默认 append；这里不是 loguru file sink。配置说明中的 loguru-style 只描述级别。
- setup_child_process_logging 在 common/logging.py:123–189 为每个 child 设置 handler，最终仍会新增同路径 FileHandler；即使 dashboard 用 queue 传 UI 日志，也没有取消该文件 handler。

## 父 stdout 与 child stderr 为何没有普通 NOTICE

MultiProcessServiceManager 在 controller/multiprocess_service_manager.py:85–99 构造 multiprocessing.Process，传同一个 BenchmarkRun/log_queue；不是可设置 stdout=PIPE 的 subprocess 配置。

common/bootstrap.py:81–90 在 Windows/macOS child 最早调用 _redirect_stdio_to_devnull。:325–404 实现将 fd0/fd1 重定向至 NUL/devnull，fd2 则重定向到含 PID/UUID 的临时异常日志并重建 Python streams。common/logging.py:51–62 的非 TTY basic handler 使用 sys.stdout，所以普通 NOTICE 不会进入父 stdout，也不会进入仅保存异常 stderr 的临时文件。这是明确源码行为；空 child stderr 不证明没有 credit cancellation。

## PhaseComplete 有结构消息，但当前持久出口不包含完整 credit 计数

- timing/phase/publisher.py:101–119 发布 CreditPhaseCompleteMessage(stats=phase_stats, branch_stats=...) 到 IPC。
- records/records_manager.py:1428–1468 接收终态、更新 records tracker；:1451 的 INFO 日志可输出 phase_stats repr，但当前 NOTICE 级不会保留这条 INFO。即使将级别改 INFO，仍写同一共享文件，不能宣称解决并发写文件损坏。
- exporters/exporter_manager.py:274–294 的 phase manifest 仅输出 phase身份、start/end、was_cancelled(bool)、successful_request_count、error_request_count、二者之和及 error_summary。common/models/record_models.py 的 PhaseProfileResults/ProfileResults 也没有持久化完整 CreditPhaseStats.requests_cancelled。was_cancelled 是整 phase/run 提前取消标记，不是 credit cancellation 总数。
- common/models/credit_models.py:84–107 的 final_requests_sent/completed/cancelled/error 字段存在于原生内存统计模型。这证明源对象有这些字段，不证明本次 artifacts 中存在它们的独立终态持久副本。

因此，现有官方配置未发现无需改核心即可切换为逐进程日志文件或原生完整 credit 终态 JSON 导出的选项。主组可研究 stdlib LogRecordFactory 的受支持被动复制接口，但这是另一个独立适配层，需由 owner 验证其链式工厂、原 Record 返回、bounded/default-off、源码冻结与关停完整性；本子任务未实现或验证该 hook。

## 根因可信度

已证：多个独立进程的 FileHandler 指向同一 aiperf.log；标准 handler 的线程锁不是共享跨进程锁；Windows child stdout 普通日志被 NUL 丢弃；已有原生导出不含完整 credit cancelled 数。

未证：C8 第1133行缺前缀究竟由 Windows append/seek 覆盖、其他 writer 交错、截断/中断、缓存层还是其他因素造成。本次原文件/失败校验保留；不能根据残留 sessions 文本、HTTP200、RequestRecord.was_cancelled=false 或 profile.was_cancelled=false 单独补 credit cancelled=0。

本回执只回答配置/持久化出口能力，C8 是否能由其他完整独立证据恢复由主组另审，不作不可能性结论。
