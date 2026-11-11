# RouteCache 真实推理压测包（原生 AIPerf）

版本：2026-11-09 / v1。作者角色：工程准备。状态：见 [VALIDATION.md](VALIDATION.md)，**真实服务器/真实模型正式测试未运行**。

换对话或换 agent 请首先读 [HANDOFF.md](HANDOFF.md)。本目录属于 M14，仅通过公开 HTTP、原生 AIPerf CLI、受控 Docker 容器和只读进程采样工作；不修改网关实现、不替代部署模块。

## 已冻结的方法

- 业务请求由 **AIPerf 0.13.0** 发送；没有自研压测引擎兜底。
- 主负载：45%语义改写、5%精确重复、50%新请求。每完整20条满足比例；有限窗口尾块不完整时报告实际比例，不伪造50/50。
- 三档不同固定并发，各两轮 `B→G / G→B`；每臂600秒。共12臂，纯计量120分钟。摸高另行执行；600秒内不改变并发。
- Baseline和优化组前端副本数、CPU/内存限额、后端池、模型版本、引擎镜像、启动参数和prefix caching相同。B采用轮询且响应缓存关闭，G采用智能调度与响应缓存。AIPerf在多个前端URL间也固定轮询。
- 每臂重置自有prefix/响应缓存状态并用相同32条种子预热。预热不是正式样本；不在测量窗口内清缓存。新请求的意图不在种子池中。
- 210分钟总墙钟预算（不含环境安装/模型下载/部署）。先完成必选六对，再按预注册规则追加，预算不足明确记录缺项。**不是保证故障时也能完成全部矩阵。**
- 两轮的TTFT P99降幅、NEW交付窗口TPOT P99降幅或成功吞吐增幅出现正负反转/相差超过10个百分点，或有无效轮，列入追加候选。每档最多追加一对，不取最好轮、不覆盖原结果。无可计算TPOT也会触发候选；未补齐仍标缺测。
- 精确重复独立专项待定、默认不执行；文件和 `exact` 命令已准备，明确选择时才运行。主测试中仍包含5%精确重复。

## 文件与输入

| 文件 | 用途 |
| --- | --- |
| `bench.py` | 离线预览、服务器预检、摸高、正式调度、可选精确专项 |
| `native.py` | 固定原生CLI参数、解析检查、环境密钥注入、有限退出 |
| `requests/main.jsonl.gz` | 已生成240,000条可实际发送的完整OpenAI请求体 |
| `requests/main.labels.jsonl.gz` | 每条请求的类型、意图、算术答案、长度档及payload SHA256 |
| `requests/seed.*` | 32条共同预热种子及标签 |
| `requests/exact.*` | 可选50%精确重复/50%新请求的240,000条专项输入 |
| `requests/manifest.json` | 压缩与解压文件哈希、行数、生成配置 |
| `dataset.py` | 确定性生成、验证、解压；生成源保留，禁止手工改输入 |
| `observe.py` | 整机/进程树/GPU、服务Prometheus、脱敏访问日志采集与汇总 |
| `analyze.py` | 原生raw/metric关联、成功请求统计、缓存与来源、分组诊断 |
| `stack_adapter.py` | 已标归属的本地Docker栈重置、身份检查、排空回执 |
| `settings.example.json` | 压测参数与待绑定服务器身份，不是网关配置 |
| `stack-binding.example.json` | 已提供重置动作与检查范例，租机后填写实际容器名/端口/检查项 |
| `bootstrap.py` / `requirements*.txt` | 隔离环境安装，固定依赖版本 |
| `bind.py` | 只读Docker检查后自动填写实际镜像/Cmd/配置SHA，输出私有settings |
| `selfcheck.py` / `test_benchmark.py` | 原生AIPerf短链路和离线统计/拒绝路径验证 |

输入为公开合成的存储、请求量、容量和费用算术，语义改写保留相同事实与答案；新请求改变真实算术条件，不是仅附加任务编号。标签有可计算oracle，但**不是生产业务代表性或真实L3安全性的证明**。返回要求为 `{"result":整数,"reason":"简要解释"}`；答案正确率独立于传输成功率统计，错误答案不会被从延迟样本中悄悄删掉。

三档输出参数为128/256/512 **max_tokens上限**，不是保证生成这么多token；输入按字符规模分层，真实输入/输出token长度以服务端usage为准。主语料不覆盖32K输入，32K能力须单独用模型tokenizer构造并验证，不能由 `--max-model-len 32768` 推断通过。引擎版本与最终比赛模型以最新比赛通知为准，当前别名采用 `Qwen2.5-14B-Instruct`。

240,000条有限输入在600秒内对应400请求/秒的耗尽边界；若更早耗尽会判无效，不循环旧输入伪装新请求。实际服务器超出该规模时应在正式计量前冻结更大的数据版本；本包不能预先保证任意硬件的极限容量。

## 执行命令

脚本中的相对资源路径都从项目根解析，和调用时cwd无关。命令中的 `<...>` 是运行者提供的本机参数，不写入源码。

先安装环境（Python 3.12推荐，3.11～3.13可用；Linux另装固定uvloop）：

```text
python tools/final-benchmark/bootstrap.py --venv <新的绝对环境目录>
<环境Python> -m unittest discover -s tools/final-benchmark -p test_benchmark.py
<环境Python> tools/final-benchmark/bench.py plan --native-parse
<环境Python> tools/final-benchmark/selfcheck.py
<环境Python> tools/final-benchmark/bench.py unpack --out <新的绝对输入目录>
```

`selfcheck.py` 会向其自建的环回HTTP夹具发送短请求、注入503并验证导出/脱敏，不会连接现有网关、GPU或外部模型。夹具失败证据保留与范围见验证记录。

租机后由部署负责者把已提供的两个JSON模板填成私有绑定文件（不需要重写发压或统计代码）：

- 将模型以冻结别名提供服务；绑定实际镜像ID、完整引擎Cmd、模型revision和资源身份。
- 默认归属适配器采用两套相同网关程序作为前端，B显式 `-routing=round_robin` 且配置 `cache.enabled:false`，G动态调度。两份真实挂载配置SHA和实际前端Cmd SHA必须填入settings；Cmd SHA是对Cmd列表按sort_keys、紧凑JSON、UTF-8进行SHA256。文件须显式以 `-config` 指定并单文件挂载，适配器核对实际Docker挂载，避免只核对一份未被服务使用的配置。
- B/G各一个入口（或相同多个副本入口），分别关闭/开启网关响应缓存；推理池两副本相同，prefix caching均开启。
- 确认Docker容器为本轮独占，全部带绑定的owner label。示例会清空专用Redis和重建专用Qdrant collection；**不能指向共享数据**。向量维度必须匹配实际Embedding，示例512不是通用值。
- 按实际端口绑定每个后端及网关指标、访问日志和只读排空检查；确认可观测字段，不能用常量0代替排空检查。
- 通过环境变量提供B/G/推理密钥、两份真实前端配置、G访问日志及stack binding路径。环境变量定义见交接文档。

预检和正式运行：

```text
<环境Python> tools/final-benchmark/bind.py --settings <端口等已绑定的settings模板> --stack <已填容器名的stack绑定> --model-revision <实际模型版本> --out <新的私有settings绝对路径>
<环境Python> tools/final-benchmark/bench.py --settings <私有settings绝对路径> doctor
<环境Python> tools/final-benchmark/bench.py --settings <私有settings绝对路径> run --inputs <已解压绝对目录> --out <新的绝对结果目录>
<环境Python> tools/final-benchmark/bench.py --settings <私有settings绝对路径> run --inputs <已解压绝对目录> --out <新的绝对结果目录> --execute
```

不带 `--execute` 只预览，不触网、不启动服务。`doctor` 是只读HTTP/GPU预检。`run --execute` 会操作明确归属的服务及缓存并发压。

`campaign.levels` 留空时先摸高并自动选三档；配置三个递增正整数时直接使用已选档。独立摸高用 `explore --inputs ... --out ... --execute`。初始并发1/2/4/8/16/32，后续×1.5直到失稳、4096安全上限或1200秒摸高预算；没有触顶就报告“尚未找到上限”。连续两档不稳定结束探索；不足三个有效稳定档则停止，不能凭空填三个值。受限于时间预算，本轮不承诺覆盖所有档。

可选精确专项（不自动占用主测试预算）：

```text
<环境Python> tools/final-benchmark/bench.py --settings <私有settings绝对路径> exact --inputs <已解压绝对目录> --out <新的绝对结果目录> --concurrency <选定并发> --execute
```

可选32K上下文能力探针也已提供。将本机已下载模型的tokenizer绝对目录设置到 `ROUTECACHE_BENCH_TOKENIZER`，执行下列命令；脚本离线按chat template真实分词，构造约4K/16K/32K输入并保留输出空间，每组仅三个请求。它不是600秒性能成绩，也不自动加入主预算：

```text
<环境Python> tools/final-benchmark/bench.py --settings <私有settings绝对路径> context --out <新的绝对结果目录> --execute
```

可选32K上下文能力探针也已提供。将本机已下载模型的tokenizer绝对目录设置到 `ROUTECACHE_BENCH_TOKENIZER`，执行下列命令；脚本离线按chat template真实分词，构造约4K/16K/32K输入并保留输出空间，每组仅三个请求。它不是600秒性能成绩，也不自动加入主预算：

```text
<环境Python> tools/final-benchmark/bench.py --settings <私有settings绝对路径> context --out <新的绝对结果目录> --execute
```

## 输出与判断

总目录包含 `environment.json`、`doctor.json`、冻结settings、事件日志、摸高决策 `levels.json`、`campaign.json` 和 `REPORT.md`。每臂包含：

- 原生AIPerf命令/解析收据、stdout/stderr、原生summary/raw/逐请求metrics与HTTP trace，完整保留；缺少聚合raw时只读其原生raw分片。
- `summary.json`：仅完整成功响应的TTFT、TPOT、ITL、输出token/s、端到端时延P1/P5/P50/P95/P99、均值、样本数与剔除数；失败分类、成功率、实际请求构成与峰值客户端并发。
- `requests.csv/jsonl`：请求ID、类型、意图、输入输出usage、长度上限、时间、缓存层、MERGED、后端、响应指纹；不在统计副本保存正文或密钥。
- `breakdown.json`：按新/语义/精确、长度参数档、后端、缓存状态/层、10秒窗口拆分。
- `observations.jsonl` / `resources.json`：系统与指定服务进程树CPU/内存、GPU显存/利用率/功率/温度、磁盘/网络计数、服务指标原样数值及序列变化、采样有效率和缺测。
- `accesslog.jsonl` / `accesslog-summary.json`：只保留能关联正式请求ID的白名单字段与数值阶段耗时，去掉提示词/Authorization等。日志轮转、缺失、采样线程故障均不能默认为有效。
- prepare/verify身份回执：实际镜像/启动Cmd摘要、容器ID、资源限额、前后排空状态、重置与新状态检查。

原生ITL是请求级平均token间隔；另报 **ICL内容流块间隔**，不声称逐token间隔分布。工具TPOT为首末非空正文窗口/(completion_tokens−1)，多token合块时仅为客户端代理。NEW/MISS单列，HIT/MERGED不充当真实生成加速。token/s的P99是较快一侧，P1/P5同时保留。

失败/超时不进入成功延迟分位，仍进入成功率。答案错误、新请求错误复用、缺原生核心指标/usage、未满窗口、输入提前耗尽、观测缺失、拓扑漂移等使实验无效；不删除失败臂、不自动改阈值。成功吞吐同时报告按600秒派发窗口和包含排空的实际完成窗口两种分母。

**闭环相同并发不保证两组同样本量。** 两组采用同一冻结顺序池，但优化组可能走到更后的输入；报告实际请求比例与长度分布，不声称逐请求配对。若官方要求完全相同时间轨迹/请求量，须另冻结开环速率协议，不能事后把本轮改称开环。

本工具只给出实测与完整性门禁，不自动颁发比赛PASS。主机网络/磁盘计数和整卡GPU包含背景活动；阶段直方图近似分位不能相加；进程树RSS含共享页重复计数；PID采样不能证明捕获所有短命进程。

## 官方依据

CLI与数据格式以实际安装的0.13.0解析器和源代码验证为准，网页可能随版本变化：

- [AIPerf自定义请求集](https://docs.nvidia.com/aiperf/tutorials/datasets-inputs/custom-dataset-guide)
- [AIPerf命令行与导出](https://docs.nvidia.com/aiperf/reference/command-line-options)
- [0.13.0原生实现](https://github.com/ai-dynamo/aiperf/tree/v0.13.0)
