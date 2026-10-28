# 实时网关项目演示

双击 `Start-Demo.cmd`。脚本编译当前源码，启动三套隔离网关及模拟推理后端、真实 BGE embedding / reranker 和 Qdrant，并自动打开实际空闲地址。模型默认自动检测 CUDA；本机已安装匹配的 CUDA 运行库，有效 GPU 可用时启用，启动失败则回退 CPU，面板和每轮证据显示实际设备。默认负载及复验状态读取 `showcase.json`，1分钟/组、50%语义改写；面板同时保留200/1000 RPS与精确重复版本。每个版本均包含基线、网关关闭L3、网关开启L3三组对照，结果独立保存，顶部标签可切换查看及导出。尚未复验的档位会明确标注，收益始终由本轮真实数据计算。

当前默认3850 RPS / 60秒 / semantic，CUDA真实L3；独立检索32、路由并发上限64，并发负载/TPOT路由权重0.55/0.4。前端HTTP/2、上游HTTP/1，Go并行度16、经典JSON构建，错误级日志。该配置前两轮通过，后续复测失败，目前标记待复验；原始结果及失败记录见[GPU一分钟报告](../../docs/experiments/showcase-minute-20261014.md)。

再次双击时，如果该端口已有支持自动清理的演示服务，会直接打开现有面板，不重复占用端口或重启压测。旧版演示通过自己的停止接口清理后升级启动，历史结果保留；未识别的服务不会被终止。启动失败时 CMD 窗口保留错误，按任意键关闭。PowerShell 入口只使用 ASCII 文本，兼容 Windows PowerShell 5.1 的脚本编码读取。

“50%语义缓存”表示50%请求是唯一语义改写，其余50%为新请求，不表示实际缓存命中率必然50%。每轮重建网关缓存，三组依次回放同一份轨迹，下一轮反转组序。

较长轨迹先按文本去重已有语义改写，再冻结测量输入，避免相同文本的L1/L2命中混入语义召回。长时测试按每60000条请求扩展32个不同主题：4000 RPS、一分钟使用128个预热锚点、120000条唯一语义改写和120000条新请求。逐行解析及输出轨迹，生成及原生回放共享重复system字符串、流式计算输入哈希，避免大文件整读和整数组序列化峰值；不以逐字重复补足语义数量。

开始下一轮前，旧网关停止后清理本工具上一轮的隔离集合。Windows映射文件阻止删除时，只重启本工具持有的Qdrant到新存储目录，保留旧存储及全部测试材料，避免遗留集合与优化任务影响下一轮；清理结果保存为 `vector-retirements.json`。

## 运行依赖

桌面完整交付包已含 Python、PyYAML、三个可执行文件和真实 L3 依赖。解压后双击包根目录 `Start-Demo.cmd`，无需安装 Go、Git 或 Python。源码仍包含在 `routecache/`，修改源码后需重新编译 `runtime/bin/` 的三个程序。源码菜单导出的 ZIP 是开发包，完整离线运行请使用桌面交付 ZIP。

可用 `-ModelThreads`、`-L3Concurrency`、`-QueryBudgetMs` 覆盖演示参数；`server.py` 的对应选项为 `--model-threads`、`--l3-concurrency`、`--query-budget-ms`。`--binaries-dir` 使用预编译文件。调参工具 `tune.py` 先扫描6/8/12线程、2/4并发和50/75/100ms预算，再对200/1000 RPS、两种50%负载各验证3轮。每轮检查全部不同预热锚点实际落库及本地索引条目数，并把L3答案指纹与本轮预热同意图答案核对。预热不计入成绩。参数扫描是探索结果，正式对照单独保存。

`-VectorSearchConcurrency` / `--vector-search-concurrency` 可覆盖独立Qdrant检索并发（0为原共享池，默认8）；`-ReplayConcurrency` / `--replay-concurrency` 默认4096，三组使用相同客户端并发上限。高负载探索用 `python tools/live-demo/benchmark_targets.py --out <新目录> --rps 3500 4000 4500 5000 5500 6000 --seconds 10 --rounds 1 --vector-search-concurrency 8 --replay-concurrency 4096`，固定后端曲线、32工作单位与50%唯一语义改写；再对候选至少复验3轮。每轮保存原始数据和实际参数，全部语义重复命中、错误及NEW误命中为零且派发迟到P99≤10ms才标为有效。均值和P99分开判断，同时检查客户端派发迟到、吞吐和绝对延迟；高负载结果不替代1000 RPS或真实推理模型结论。旧版面板会通过自身停止接口升级，匹配推荐配置的新版继续复用。

完整包根入口传入 `-TuningProfile`，自动按200/1000 RPS选择各自参数。profile优先于该轮的单套参数；手动实验可直接调用源码目录入口，不传profile。调参默认分别扫描两档RPS、6/8/12线程、1/2/4并发与50/75/100ms预算（54组），可用 `--threads 12 --concurrency 1 2` 缩小硬件预选后的扫描（12组）。没有把语义改写占比或缓存命中当作“TTFT/TPOT都降低50%”证明，实际变化见 `validation/REPORT.md`。原始计量记录保存在材料目录的 `raw-evidence.zip`，报告和截图可直接打开。

Python 3.10+、Git、Go（版本见项目 `go.mod`）。首次安装 Python 依赖：

```powershell
python -m pip install -r tools/live-demo/requirements.txt
```

默认使用 PATH 中的 Go，或相邻 `../tools/go127/bin/go.exe`。可设置 `MAAS_GATEWAY_GO_BIN` 和 `MAAS_GATEWAY_PYTHON_BIN`，或传入 `-Go`、`-Python`。原生 L3 依赖默认在相邻 `../tools/l3/`，以下文件须事先安装：

```text
qdrant/qdrant.exe
llamacpp/llama-server.exe       # CPU 版本及对应 DLL
models/bge-small-zh-v1.5-f16.gguf
models/bge-reranker-base-q4_k_m.gguf
```

可以从任意工作目录运行：

```powershell
& '<项目目录>/tools/live-demo/Start-Demo.ps1' -Rps 1000 -Seconds 30 -L3Tools '<真实L3依赖目录>'
# 只测50%语义缓存版本（exact仅测50%精确重复版本）
& '<项目目录>/tools/live-demo/Start-Demo.ps1' -Workload semantic
# 先演示 API，再手工启动压测
& '<项目目录>/tools/live-demo/Start-Demo.ps1' -NoAutoRun
```

端口优先：页面 23880，三个网关 23881–23883；Qdrant HTTP/gRPC 23890/23891，embedding/reranker 23892/23893；三组后端 23980–24027。启动时检查整套端口；任一端口不可用，会以200递增自动选择下一套空闲端口（如页面24080），并打开实际地址。`-Port` 指定优先起始端口，其他服务随之平移。重复启动会查找并复用这些候选地址上的正常演示；失败面板通过自己的停止接口清理后重新选择端口。其他程序不会被终止。真实依赖缺失仍在页面显示错误并保留日志。

关闭最后一个演示标签页或浏览器窗口后，等待约5秒自动停止本次创建的后台进程；刷新页面、切换标签或保留另一个演示页会继续运行。浏览器崩溃或离开通知丢失时，心跳超时120秒后进入同一清理流程。页面“结束演示”或启动终端 Ctrl+C 也可停止。`-NoBrowser` 未打开任何演示页时保留无界面运行行为。Python 入口可用 `--browser-close-grace`（默认5秒）和 `--browser-timeout`（默认120秒）调整等待。运行制品保留于项目 `tmp/live-demo/<时间戳>/`；不会删除历史测试或其他项目文件。Qdrant 的 Windows 映射文件可能使 collection 删除失败，错误保留在 `cleanup.json`，进程仍会停止。

## 对照与指标

`python tools/live-demo/analyze_tail.py <load.csv> --mock-log <mock.log> --gateway-log <gateway.log> --out <新文件.json>` 离线核对 TTFT 尾部；两个日志参数可重复。工具按 request ID 关联，分别输出全部请求和 NEW 请求的最慢1%，保留无效样本计数。后端排队、Prefill、首正文与网关阶段各用自身进程内计时；不跨进程相减。缺失日志/阶段显示 null，重复 ID 或后端不符不强行关联；输出文件禁止覆盖。性能轮访问日志关闭时，网关耗时保持未知。

基线是关闭缓存/前缀亲和的轮询网关，不是直接连接单个后端。两种优化配置均使用同一动态调度、L1/L2 与前缀设置，仅 L3 开关不同。默认每组 16 个后端：固定 20ms 基础延迟、交替 2/3ms TPOT、32 个输出工作单位；排队和批处理曲线在各组完全相同，不修改生产配置文件。实际参数可展开面板快照查看。

演示在运行副本中设置`cache.l3.vector_store.search_concurrency: 8`，将短向量检索与模型/画像工作分开；模型并发默认2，查询预算75ms。一分钟尚未通过完整性能校验；默认保留原检索线程4、每节点准入40和查询预算75ms。可用`-QdrantSearchThreads`、`-RoutingConcurrency`、`-IndexRefreshMs`显式探索；失败结果不得标记有效。动态路由启用现有预测守卫。旧15秒探索仍保留原参数与成绩，不能冒充一分钟验证。生产源配置不变，快照及plan记录实际参数。

预热1600条请求、100 RPS（预热/校准预连接32，计量预连接512），随后用与测量不重合的512条新请求校准路由，并等待6秒，均不计入结果。两个版本均含50%新请求；另50%分别是精确重复或唯一语义改写。`new` 为相同轨迹中的新问题，并核验没有HIT/MERGED。L3使用真实BGE与向量检索，语义版本要求全部改写真实L3命中并通过答案指纹校验才能标记有效。页面显示实测收益，不预设50%。

TTFT 是客户端首个非空正文耗时。客户端 TPOT 为首至末非空正文时间 / (有效输出单位数−1)，只比较三组相同 `new` 请求；缓存命中与合并请求无生成 TPOT，显示空值，不能补零。后端 Mock 解码 TPOT 另存原始数据。Mock 工作单位不是实际 LLM tokenizer token，不用模拟结果宣称真实模型性能。

实时曲线每秒更新，点值取最近 5 秒成功完成的请求，横轴按每组开始测量对齐。实时 QPS 是实际成功完成速率，目标 RPS 是发送设置。表格展示累计均值/P99、成功完成吞吐和扣除首尾 5 秒的稳态吞吐（时长≤10秒无稳态值）。缓存命中率只算 HIT，MERGED 单列；L3 诊断来自管理接口。没有观测的指标显示 `—`。

测量结束核验输入哈希、JSONL/CSV 行数身份及元数据、HTTP 错误、new 缓存误命中、32 工作单位、有效 TTFT 和 new TPOT 样本数。未通过会明确标记。该门是演示完整性检查；实时记录有开销、未执行多轮统计显著性或派发迟到验收，因此不代替正式性能基准。

“发送流式请求”和“8 路并发”通过真实网关 SSE 展示正文、客户端首字时间、缓存状态与后端。手工调用仅在压测之外可用，避免污染对照；它会改变当前缓存，下一轮压测重建缓存。关闭所有演示页会自动停止采样及后台服务。

## 导出与竞赛演示

- 原始数据 ZIP：当前标签版本最近完整一轮的 CSV/manifest/summary、实时 JSONL、输入轨迹、配置脱敏副本、后端参数及曲线快照。`/api/export` 无参数时同时打包两版；`?workload=exact|semantic` 单独打包。随机本地管理/业务密钥不进入 ZIP；原始运行 YAML 仅保存在本地运行目录。
- 对比图 SVG：三组累计 TTFT/TPOT/QPS/HIT/错误及相对基线收益、趋势、时间和口径，可直接打开或截图用于报告。
- 源码 ZIP：当前工作区源码、依赖清单、部署目录、配置示例与启动脚本；不含运行输出、历史大文件、原生程序或模型权重。部署依赖说明在包内 `docs/operations/source-snapshot-provenance-20261028.md` 和本文件。

建议录屏 3–5 分钟：前 30 秒说明请求进入网关、缓存与动态调度路径；30–60 秒发送 SSE 与 8 路并发；之后启动三组对照，展示实时曲线、命中层、L3 查询/超时与完成吞吐；末尾对比累计指标，导出配置/CSV/图与源码 ZIP。可以在启动时使用 `-NoAutoRun`。这是录屏流程，工具不自动生成视频或配音。

## 检查

```powershell
go test ./tools/loadgen
python -m unittest discover -s tools/live-demo -p 'test_*.py'
# 小流量真实链路冒烟（不作为性能结论），运行后自动停止
python tools/live-demo/server.py --no-browser --exit-after-run --test-mode --rps 20 --seconds 6 --nodes 2 --warm-count 64 --profile-settle 5
```

一分钟设置已完成，但4000 RPS长时实测有错误、L3漏命中或派发积压，尚未通过完整性门。原15秒三轮成绩不能用于一分钟。`verify_minute.py --source <已冻结round目录> --binaries-dir <目录>`复用校验过哈希的输入，输出新目录且只清理自有进程。

## 开发仓源码导出

源码 ZIP 包含全部受控配置、CI 与 agent 入口，排除本地私有配置及模型/运行库。导出时配置中的业务和管理密钥改为 ROUTECACHE_API_KEY、ROUTECACHE_ADMIN_API_KEY 等环境变量占位符，运行前按导出的 YAML 注入；模型和依赖仍通过外部绝对路径提供。
