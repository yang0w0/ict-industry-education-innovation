# A1启动失败：Qdrant创建集合返回HTTP500，所有后续臂已停止

**直接确认的失败点**是`PUT http://127.0.0.1:53385/collections/jm_c032_gateway_61a0cedaca81`。Qdrant原始110字节响应为`Service internal error: 系统找不到指定的路径。(os error 3)`，SHA `a09ba88fa054850ea38af42c6fdb3706a772c175b8303b84eeb71b54591783bf`；完整原始响应保留于`a01/c032/nt/aux-http-errors/000005.body`。不是网关推理失败，也不是online guard结果；A1尚未启动网关或原生AIPerf。

较早的四条HTTP503是reranker健康检查返回Loading model，随后依赖ready通过；它们与最终Qdrant HTTP500分开记录，不归并为同一故障。

## 长路径解释的证据等级

**源码支持的强推断，尚无实际失败OS调用/路径trace**：新storage root长124字符，旧有效l32fx为84字符，增加40。实际部分segment已创建，`payload_storage`目录长229字符；bitmask/gaps/page_0/tracker已存在，`config.json`缺失。

与日志版本一致的Qdrant v1.15.1源码先创建这些数据文件，最后才通过`atomic_save_json`保存config作为成功标记；该函数使用atomicwrites。[Qdrant gridstore](https://raw.githubusercontent.com/qdrant/qdrant/v1.15.1/lib/gridstore/src/gridstore.rs)、[原子JSON写入](https://raw.githubusercontent.com/qdrant/qdrant/v1.15.1/lib/common/io/src/file_operations.rs)

同版本Cargo.lock绑定atomicwrites0.4.4、tempfile3.20.0。前者在目标父目录建`.atomicwrite`＋6位随机字符目录，再写`tmpfile.tmp`，后者默认随机长度6。由**实际229字符目录**推导临时目录248字符、临时文件260字符（不含NUL），恰越过传统MAX_PATH包含NUL的边界；旧等价临时文件约220字符。[依赖锁](https://raw.githubusercontent.com/qdrant/qdrant/v1.15.1/Cargo.lock)、[atomicwrites0.4.4](https://raw.githubusercontent.com/untitaker/rust-atomicwrites/0.4.4/src/lib.rs)、[tempfile3.20.0](https://raw.githubusercontent.com/Stebalien/tempfile/v3.20.0/src/lib.rs)

Windows长路径行为还取决于API、应用manifest和系统设置，因此不能只见260就宣布具体OS调用已被追踪；本轮没有创建边界文件、启动Qdrant或再次发RPC验证。旧有效集合更深payload-index文件249字符，换成新根将变289字符，也显示新布局存在后续路径兼容风险，但这些旧后期文件不是本次HTTP500实际失败路径的直接证据。[Windows官方说明](https://learn.microsoft.com/en-us/windows/win32/fileio/maximum-file-path-limitation)

明确结论：依赖collection setup的OS路径失败已证实；新长路径触发内部原子写限制是最有根据的具体解释。随机临时名、实际调用点以及该二进制的完整源码/长路径manifest映射仍UNKNOWN，不把推导写成实际trace。

## 运行边界、清理与账本

`window.json` traceback停在第一步`stack.start_arm`内创建集合。保留controller源码明确在该步骤返回后才执行四初始化、snapshot(before)、CLI生成和AIPerf Popen。因此初始化请求=0、原生发出请求=0属于**源码推导NOT_RUN**；独立native计数器根本未创建，不伪造counter观测。`launch.json/artifacts/native ready/prime/gateway logs`均缺失，与此边界一致；生命周期`native_begin_monotonic=null`是额外直接证据。

实际启动的是**五个**角色：qdrant、embedding、reranker、mock、mock-slow。没有gateway的PID，不能虚构第六个“已关闭网关”。关闭回执记录五角色stopped，诊断另按每个记录PID/create_time核查服务及archive/reserve/A1各级控制器/重定向器，见`startup-cleanup-receipt.json`。只核对已记录归属身份，不操作其它进程。

独立stop阶段双节点实际探测`passed=true`、`before_Mock_stop=true`，两节点completed/failed/inflight/waiting/decoding_tokens全0；这是后台无工作、在停止前实际排空的直接证据。generic role-closed仍为`semantic_drained=unverified`，window仍有snapshot_failure/cost_incomplete/forced_or_unverified_terminal_cost；全部原值保留，不用空工作排空证明将失败测量追认为完整成功。Qdrant由原CTRL_BREAK关闭，退出码`0xc000013a`不冒充正常0退出；PID归属退出与业务运行成功分开。

A1已记1300秒失败启动成本，累计62862；未花组预留3900已释放，remaining_reserved=0。B1/B2/A2均未dispatch；本诊断没有修改冻结准备文件或重试。

## 离线fixture缺口与最小后续方向

离线fixture真实执行旧装配代码，但把`_json`集合创建设为成功，且禁止实际服务/网络；因此没有覆盖Qdrant真实嵌套目录和原子写临时路径。较长新根未被这一预检检出，是fixture覆盖缺口。之前的离线PASS与race PASS保持各自范围，不能当作依赖启动成功证据。

最小可审阅后续修复应仅缩短本组**全新、自有**campaign物理根，并保留在同一库存根下；通过manifest映射回交付目录，保持配置/算法/Mock/cache/binary/source身份不变。需要先证明内部临时文件及更深索引路径有足够余量，并在另获授权的依赖启动验证后决定是否允许新的计费组。本轮不实施、不更换失败目录、不移动/覆盖失败证据，也不自动重试A1。
