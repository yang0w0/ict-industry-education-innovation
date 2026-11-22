# canonical891 查询memo同源准备包

**最新准入状态：HOLD。** 当前只收口控制器修订。891资格仅属于原891，不证明正在独立实现的新七scope诊断树；等待组长收到该树source/接口/SHA后统一确定同一对off/on完整冻结及必要新资格。本线未自行换source/binary/CFG，也未申请/消费票。下列891草稿保留为可复核准备材料，不能直接当新诊断树门槛。

仅准备，原生NOT_RUN，memo默认off。未向总协调申请、签发或消费任何票。新目录保留旧v12-03全部原件；SSE892、792盲测/私有GT/生成器不在本包范围。

源891 ZIP `2ad1e77f4defb4d18b8f7365885acf3c5ae457fb45b1d826d0bbbdfef17709d0`；Gateway `c439f485d1c7f8e7a272d823cffcf694f4ced6b7aaf8f2bc1d477f2702d01cf7`；Mock `28ea7e8989df5a69216199d68466ab87065b913eb5fc9ffb084a9d7ed676681a`。所有实际路径及public/race RESULT→WINDOW-RETURN链在BINDINGS.json；组长工程基线绑定SHA `8ba1e6f819472353d8a2d22303c67c6ed94ed296a06120badb77219ba60118cd`。检查实际RESULT顶层门禁与binary，保留嵌套SOURCE-IDENTITY的旧NOT_RUN/null，不修改收据或造PASS替身。仅公共功能及CGO1定向112叶race已过；不是全程序race、Redis、真实模型或性能验收。

## 最小问题与四份CFG

先只申请交付物pilot2：guard-only→memo-only，每臂C32/60秒，原公开池65536条原字节/顺序/hash不变，不插入近邻高重复。它回答实际memo probe/失效/驻留、局部复用与CPU/RPC开销、正确性/健康；单对不能确认稳定收益。Gref-memo→Gref仅作另票gref2组合诊断；无负载内删除/热度暴露时不声称测得生命周期稳态。

四份完整配置由v12-03逐字节复制：guard-only `91a5d477…`、memo-only `53dc1ed2…`、Gref `29a0d0f7…`、Gref-memo `0800a918…`。完整SHA在PAIR-MATRIX.json和PLAN.json。每对唯一差异为`cache.l3.query_memo.enabled`；四backend、其他路由/检索/守卫配置保持冻结，Gref仍是idle_ratio D=.30/L=.65/H=.8，非最终最优候选。运行配置先全对象相等检查，再记录实际文件SHA和固定环境/命令。

原TTL500/100ms、容量1024、payload16MiB不是总Go heap/RSS上界。记录驻留值、进程RSS/出生身份及Go heap前后指标；缺失指标UNKNOWN。4000行重访/前4000唯一、旧visible重复0只是描述，不能替代实际Go key与publish时间。891无逐键probe时序导出时该项UNKNOWN；只报告真实aggregate probe/失效和请求时序，不能分清精确层前置、TTL、容量/准入、取消和全局画像发布/删除/Reset等失效原因，也不能由无命中推出所有负载无收益。

## 新总窗口控制器

`controller.py`默认只读元数据/哈希，返回BOUND_NOT_RUN，不导入服务harness、不探测端口。`--execute`要求总协调新签、组长转交的单次票和其字节SHA，以及整个包索引SHA。票绑定唯一owner、scope/run_id/phase、nonce、有限期限、完整源/两binary/四CFG/PLAN/controller/工具输入清单、预算与顺序、协调者完整peer registry SHA。草稿不能执行；实际签发和转交不能用JSON字段自称代替。

独占窗口先验证peer租约、重服务进程、实际端口和磁盘，再以排他创建消费nonce。supervisor保留actor原生进程HANDLE，actor把driver及所有后代放入命名Windows Job；限制4核心、12GiB job private memory并采样总RSS，保留两者区别。父supervisor检查总时限/磁盘/租约，actor检查每臂时限、日志/输出/内存/本机网络及租约。Go/build不在任何scope。

修订后的总预算从execute入口同时记录monotonic及签票wall expiry；最后verify、所有等待、cleanup、RESULT/hash/return/publish后均检查，任一超限FAIL，不延长或重试原生工作。`RETURN-BUDGET-CHECK.json`记录归还写入后的观测；发生末次I/O超限则补记FAIL_TOTAL_BUDGET。父/actor watchdog与每臂双时钟另行约束。

CreateProcess之前记录创建尝试，成功后实际hp/ht与全部writer/stdin/assignment/Resume/Close都在同一异常事务内。未assign根用其actual HANDLE终止并等待，记录原生身份与wait结果；已assign子树另看Job终态。Job空不能替代未知未assign根。查询、actor JSON、RESULT或publish失败不能跳过独立的actor HANDLE/Job Close；缺失/无法证明的记录保持UNKNOWN/BLOCKED_CLEANUP。

12GiB **JobMemoryLimit为后代aggregate private commit硬限，不是RSS**。actor本身在owned Job外，其RSS与已识别Job成员共同采样并设阈值；supervisor也在owned Job外，未纳入该RSS采样和五检索角色CPU和。采样可能错过进程/瞬时峰值，禁止whole-tree瞬时RSS峰值或全机CPU宣称。

每臂所有embedding/reranker/judge/Qdrant/Gateway/四Mock/AIPerf均新process；独立Qdrant数据目录构成独立bank namespace，集合名/完整CFG不改。每份bank复制后逐文件SHA比较封存BANK-FILES-SHA256，再检查33000点、逻辑TTL覆盖整臂、索引ready/33000、fresh Mock/L1/L2/memo及适用的heat计数。eviction+memo都关的基线lifecycle不存在时明确N/A，不伪造零探针。失效/TTL问题不改日期或工作负载来追收益。

每臂600秒总cap；两臂120秒实际发压。最小单次**总窗口1500秒**＝两臂1200秒cap＋预检/复算180秒＋归还120秒。启动较慢可真实失败；这不是已测完成ETA。请求负载最多120秒drain与Gateway/语义写入严格8秒分开，要求worker_joined、active/pending=0、非forced。不把120秒用于放宽8秒。失败保留全部数据；只有actor实际退出、Job ActiveProcesses=0、端口free才写RELEASED，运行状态仍FAIL；否则BLOCKED_CLEANUP，不能按ETA归还。

`DISK-BUDGET.json`按现有整盘共享used/free、两份完整保留bank、bank增长、raw exports/输入副本/日志、归还空间、共享后续增长余量与安全floor计算，不假设删除历史银行/失败日志。EXTERNAL-FILES逐文件绑定工具/DLL/模型、Python/现有AIPerf环境与公开输入；BANK清单绑定初始数据。运行前和持续检查真实free；后续Gref另两份保留bank不能复用pilot的容量判断。

## 结果与确认

每臂保留correctreuse/NEW/wrong绝对数与分母、全请求TTFT-P99/meanTPOT（回放真实零保留，缺失另计）、origin工作单位TPOT、错误/超时文本分类/取消、RPS。只有完整成功业务HTTP/SSE请求作CPU/RPC共同成功分母；RPC记录lookup/background实际attempt，包括失败/取消，预热后before/after快照区间公开。memo hits/(hits+misses)另算，不能当业务交付率。debug健康探针成功/失败按warm/HTTP区间/尾部分列。HTTP失败/缺失时序会否决健康，不能靠筛掉失败美化延迟。

检索CPU集合gateway/Qdrant/embedding/reranker/judge，用实际HTTP区间的采样内外边界及进程出生身份；Mock/client/helper不在和内，但不是0。远端lookup/background lane CPU不可按RPC比例分摊；最后live快照后的停止尾部RPC/CPU保持UNKNOWN。全请求receive TPOT为可见content跨度/(响应declared completion_units−1)，单包完整回放跨度真实为0；native per-request ITL及origin server-work TPOT另列，单位差异不等于真实模型生成加速。

后续独立归因确认至少三对NEW off/on，AB/BA/AB，每臂独立重置/各票；本次diagnostic pilot不计稳定确认。最终完整组合C/G0另外至少3个独立ABBA块（12臂）；formal40/30、stretch50/40仅同期同最终完整配置D/G三对，均不混用旧工程B。源/CFG/controller/tool/input/reset/timing任何变化须新冻结、新确认，不拼888或旧pilot。无可重复收益时保持关闭并交付实测原因。

待组长复核的精确申请：NATIVE-TICKET-REQUEST.json。它仅是准备交付物。下一步应由组长决定是否向总协调汇总；本线不自行申请或运行。

修复前版本保留于revisions/before-deadline-cleanup-01，checks-891-01是修复前离线证据；新增生命周期故障检查见外部checks-891-02/RESULT.json。所有离线检查仅使用Python元数据/哈希或模拟API；新Windows Job/native路径尚未真实执行，不能写成原生验证通过。
