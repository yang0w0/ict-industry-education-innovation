# ABBA启动失败：没有性能测量

A1在依赖初始化期间HTTP500后停止，分类为**FAILED_STARTUP**；B1、B2、A2均**NOT_RUN**，没有重试。终态window/result的原failed状态完整保留。

原始有界HTTP证据包含4次依赖health HTTP503及1次Qdrant collection PUT HTTP500；这些是依赖setup响应，不是初始化生成请求，更不是AIPerf测量请求。HTTP500的根因与进程清理由guard_source另行审计，本报告不扩大归因。

| arm | 状态 | 原生发出数 | 初始化生成数 | TTFT/TPOT/RPS | 20s/60s guard统计 |
| --- | --- | --- | --- | --- | --- |
| A1 | FAILED_STARTUP | 0（SOURCE_DERIVED_NOT_RUN） | 0（SOURCE_DERIVED_NOT_RUN） | null / NOT_RUN | NOT_RUN |
| B1 | NOT_RUN | 0（SOURCE_DERIVED_NOT_RUN） | 0（SOURCE_DERIVED_NOT_RUN） | null / NOT_RUN | NOT_RUN |
| B2 | NOT_RUN | 0（SOURCE_DERIVED_NOT_RUN） | 0（SOURCE_DERIVED_NOT_RUN） | null / NOT_RUN | NOT_RUN |
| A2 | NOT_RUN | 0（SOURCE_DERIVED_NOT_RUN） | 0（SOURCE_DERIVED_NOT_RUN） | null / NOT_RUN | NOT_RUN |

0请求数来自已审计控制流：集合创建位于gateway启动、prime和原生客户端启动之前，start_arm未成功返回。独立原生计数器未创建，直接观测值保留null/NOT_CREATED；没有将“缺导出”单独解释成计数器观测0。直接文件证据为无launch、无artifacts、无prime、无gateway日志；现存两Mock日志没有生成stage记录。

**裁决为NOT_EVALUATED，不能写成候选REJECT、性能退化或性能成功。** B候选没有被执行；不存在可比较的两对七项保护与3%收益数据。B24保留，本报告不生成虚假的四臂指标，也不重新调用需要原生导出的完整reporter。

冻结reporter/readiness及其工具SHA已核对未变。所有源日志、错误响应原body、失败window/result继续原样保留；本目录只新增失败指标JSON、本文及可复现的只读收集脚本。预算、存储处理及进程退出身份见root/guard_source独立回执。
