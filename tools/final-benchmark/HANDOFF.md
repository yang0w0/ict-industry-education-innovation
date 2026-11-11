# 给下一位 agent 的执行交接

版本/日期：v1 / 2026-11-09。范围：M14 独立压测准备。**请先读仓库AGENTS.md、docs/INTERFACES.md任务路由表和docs/interfaces/tooling.md，再读本文件与README.md。不要重设计这轮方案或混用历史Mock成绩。**

## 用户已经确认什么

1. 最终业务发压必须用 **AIPerf**，本包固定0.13.0，不切换Go loadgen。
2. 先独立摸高，然后选 **三个不同固定并发档**，每臂10分钟；每档两轮，顺序BG/GB。B=传统轮询Baseline，G=智能网关优化。12臂共120分钟纯计量。
3. 重复请求以语义重复为主，少量精确重复，另一半新请求：本包冻结45%/5%/50%。精确重复独立专项待定，默认不跑；已经准备输入与exact命令。
4. 前端副本数/资源一致、后端同池同副本、相同模型/镜像/引擎启动参数、两组prefix caching均开；B无响应缓存，G有。两组不同时发压。
5. TTFT/TPOT/ITL、token/s、成功率、吞吐、缓存、路由/排队、资源、诊断数据全部保留。失败不进入成功延迟分位，但不从成功率分母删掉。
6. 总时长希望最多三个多小时：工具预算210分钟，摸高默认20分钟。必须保留必要观测；允许两轮不一致时当场加一对，不安排另一天复验。时间不足时报告未完成，不缩短600秒或假造一轮。
7. 只授权了准备压测资产，**本次没有服务器/真实模型运行授权窗口和连接信息**。租机后用户的具体服务器执行授权应沿用实际新消息，不推断拥有其他共享服务。

## 这次准备了什么

本目录含实际可发送请求（main与可选exact各240,000条，另有32种子）、标签、SHA256 manifest、native CLI适配、只读观测、统计、Docker归属与重置适配器、版本锁、预检、自测、方法说明。所有CLI相对路径从源文件推导的项目根解析，和cwd无关。

参看 `VALIDATION.md` 的实际验证，不把文件存在或单元测试通过当作真实模型性能通过。历史R13的C32/C64及pd31 Mock数据不是本轮运行。

## 租机后还必须绑定的事实（不需要再编写请求/统计脚本）

无法在服务器存在前确认：SSH/权限/外网下载、实际GPU/驱动、模型revision与镜像、真实端口/PID、L3配置、容量上限、32K能力。必须如实做这些部署与绑定，不能对用户承诺“任何服务器租下即刻跑”。本包假设**本地Linux Docker主机上已部署并有归属标签的独占测试栈**；在该主机运行脚本，资源采样才是受测主机，不是在笔记本跨网发压却把笔记本GPU当服务器。

私有 settings 从 `settings.example.json` 复制到仓库外：

- 填 `topology.B/G.engine.model_revision`、`image_digest`、`resource_identity`、完整 `launch_args`。引擎容器 `docker inspect .Config.Cmd` 必须逐项等于该列表，镜像必须等于实际 `.Image`；同一镜像/同池两副本。启动命令还应包含模型路径、精度、KV/context/capacity及prefix参数，不能只填三条示例flag。
- 相同的前端副本数量、CPU/内存限制由Docker inspect实际核验。`urls`是一副本一个URL，多副本两组必须数量相同；入口反代层若存在，也要记录并保持对等。
- 两个前端默认均用同一网关程序，B显式 `-routing=round_robin`，G显式 `-routing=dynamic` 或采用其默认dynamic。绑定 `frontend_cmd_sha256` 和 `frontend_config_sha256`；前者用 `dataset.payload_hash(actual_Config_Cmd_list)` 算，后者用 `core.sha(actual_config_file)` 算。配置须用 `-config` 指定且单文件挂载，适配器核验Mounts源/目的对应关系及实际 `cache.enabled`。B还应关L3和网关亲和，推理引擎prefix仍开。配置语义变化由部署负责者准备，不允许本工具越界修改M0/M15。
- `bind.py` 已提供，读取实际Docker身份并自动填写上述镜像/Cmd/配置哈希，不必手算或写临时脚本。G的私有配置必须明确启用 `cache.l3.enabled:true`、`cache.l3.mode:enforce`；shadow不能冒充语义回放。
- 使用冻结served alias `Qwen2.5-14B-Instruct`。换真正模型前应确定比赛通知，不要把示例模型名或“Qwen27B”歧义自行当成结论。改变别名/语料是新冻结数据版本，不可直接改配置绕过manifest。
- 指标端点需要逐项 `required_any`，支持同义指标名的候选列表。新版vLLM指标不同应映射到实际存在的相同语义，缺测保持缺测，不能删掉核心观测来过门禁。
- G配置须启用请求阶段指标；G访问日志须为UTF-8 JSONL、完整落盘，不记录私密提示词。日志采集只输出白名单字段并按正式请求ID关联。
- `campaign.levels=[]` 表示自动摸高并选三档；如果已经独立摸高，则填 `levels.json` 中三个实际稳定档。禁止直接把预览中的8/16/32当实测档。
- `exact_special=false` 保持不变；显式 `exact` 命令才运行可选专项。

环境变量（密钥只在环境中，路径变量必须为绝对路径）：

| 名称 | 用途 |
| --- | --- |
| `ROUTECACHE_BENCH_BASELINE_KEY` | B业务鉴权 |
| `ROUTECACHE_BENCH_GATEWAY_KEY` | G业务鉴权 |
| `ROUTECACHE_BENCH_ENGINE_KEY` | 自有引擎metrics与prefix reset鉴权 |
| `ROUTECACHE_BENCH_BASELINE_CONFIG` | 实际B启动配置文件，取SHA留证 |
| `ROUTECACHE_BENCH_GATEWAY_CONFIG` | 实际G启动配置文件，取SHA留证 |
| `ROUTECACHE_BENCH_GATEWAY_LOG` | 宿主机上的G访问日志文件 |
| `ROUTECACHE_BENCH_STACK_BINDING` | 已填好的stack-binding私有JSON |
| `ROUTECACHE_BENCH_TOKENIZER` | 可选context探针使用的已下载模型tokenizer绝对目录 |

Docker归属适配：

1. 从 `stack-binding.example.json` 复制到私有文件。填本轮独占的容器名称和owner label（模型、B/G、Redis、Qdrant及Embedding/Reranker所有容器都登记）。不能冒认既有服务归属。
2. 按实际vLLM版本核对 `/reset_prefix_cache`；检查至少包含每个引擎 running+waiting=0。重置前、测量后和finish都会实际检查排空。
3. 示例G重置会停前端、清空专用Redis、删除/重建专用Qdrant collection、重置两引擎prefix、重新启动G清L1/本机亲和。确保Qdrant的向量配置/索引等与实际配置相符；维度512只是现有BGE示例。不得清共享库，不支持未经核对的HNSW/量化等配置时，填实际collection创建body。
4. HTTP变更必须通过所声明owner容器的本地发布端口；Docker动作只能针对具名owner容器。适配器不会部署或修改源码。不是Docker本地同机形态时不要伪造回执，需要由部署模块提供相应归属适配，按铁律5报告跨模块需求。
5. prepare/verify回执中有实际container ID、镜像、Cmd摘要、进程PID、资源限额、检查结果；不是把example里的expected直接写一份PASS。

## 推荐操作顺序

下列命令的 `<环境Python>` 是bootstrap创建的解释器。实际机器路径只放私有运行记录，不写进仓库。

```text
python tools/final-benchmark/bootstrap.py --venv <新绝对环境目录>
<环境Python> -m pip check
<环境Python> -m unittest discover -s tools/final-benchmark -p test_benchmark.py
<环境Python> tools/final-benchmark/bench.py plan --native-parse
<环境Python> tools/final-benchmark/selfcheck.py
<环境Python> tools/final-benchmark/bench.py unpack --out <新绝对输入目录>
<环境Python> tools/final-benchmark/bind.py --settings <端口等已绑定的settings模板> --stack <已填容器名的stack绑定> --model-revision <实际模型版本> --out <新私有settings>
<环境Python> tools/final-benchmark/bench.py --settings <私有settings> doctor
<环境Python> tools/final-benchmark/bench.py --settings <私有settings> run --inputs <解压输入> --out <新结果目录>
<环境Python> tools/final-benchmark/bench.py --settings <私有settings> run --inputs <解压输入> --out <新结果目录> --execute
```

优先一次 `run --execute` 将摸高计入210分钟；不要先独立explore耗时后又用空levels重复探索。若确需分开，保存探索输出、把已选levels写入私有settings，正式计时应把前段耗时也纳入用户预算。

`doctor`不发推理，但要检查健康、实际GPU、所有必需metrics与配置文件哈希。`selfcheck`自建HTTP夹具，不能将其时间/吞吐/假token写入真实成绩。所有输出目录必须新建；禁止覆盖、删除旧失败资产。

## 如何读结果并寻找改进方向

1. 先看 `campaign.json` 的缺项和每臂 `validity_failures`。COMPLETED只表示必选有效矩阵齐备，不表示官方性能达标；NOT_EVALUATED保持。
2. 同时看成功率与成功请求TTFT/ITL/TPOT，不能只看P99。native原表可能包含部分失败时延，最终成功分位以本工具重算表为准；原表不删。
3. token/s越高越好，P99是快端，P1/P5反映慢端。ITL原生是请求平均；ICL为流块间隔，不能冒充逐token间隔。无逐chunk token计数时，NEW的TPOT也只是客户端首末内容窗口代理。
4. 看 `breakdown.json` 的NEW/语义/精确、缓存层、后端和10秒时序；看实际input/output token分布，max_tokens分档不能代替实际长短生成分档。
5. 用 `resources.json.service_series` 的queue/KV/prefix/重试/阶段bucket与访问日志的实际阶段耗时交叉定位：缓存减少回源？L3开销过大？后端饱和？路由倾斜？发压端CPU不够？采样缺失？不要用不同总体P99直接相减归因。
6. 检查新请求错误复用、wrong_answer、L3命中数。完全没L3命中时仍如实报告，不调阈值挑数据。本数据集是合成算术，不能外推到生产业务或真实答案安全性。
7. 两组闭环可能样本量不同；报告实际构成、输出长度、成功吞吐与排空窗口。finite输入提前用完判无效，不允许自动循环语料假装新请求。
8. 追加轮次只按预设规则与剩余预算，所有轮次保留；两个初始轮差异不消失也要报告，不选最好一轮。正式结果不足时报告不足，不自动扩展租机费用。

## 尚未验证、不可宣称的内容

- 未租机、未验证SSH/模型下载/部署、未进行真实vLLM或GPU正式压测。
- Linux Docker归属适配器已经实现并有离线拒绝/身份测试，但尚无真实Docker栈端到端回执。
- 模板要求32K engine配置，主240,000条不覆盖32K输入。`context`命令已提供按真实tokenizer构造的独立能力探针，但未在真实模型运行，不能宣称32K通过。
- 官方模型/硬件/重复请求定义可能与本地PDF示例不一致；正式交付需绑定组委会澄清口径。
- 210分钟内出现超时/部署故障/追加预算不足时可能未完成矩阵；不能伪称全部完成。
