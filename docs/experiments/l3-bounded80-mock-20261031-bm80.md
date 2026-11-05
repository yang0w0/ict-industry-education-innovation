# 冻结80请求的有限Mock缓存探针：bm80

日期：2026-10-31（Asia/Shanghai）；作者：主agent、A输入/动态来源、B执行入口、C独立复核。状态：唯一一次运行已在业务前中止；真实网关请求 **0/80**，80项全部未派发，不能称完成80请求或性能通过。失败现场保留，不重跑替换。

本轮用户明确授权执行一次A后C窄探针；上一轮li31资格回执只确认已完成前置条件，不充当本轮执行授权。A经过网关关闭精确缓存和L3，C经过网关开启现有精确缓存和语义enforce，每臂一个新Mock节点；不是直连Baseline、L3单因素消融或异构路由收益试验。普通semantic_perf入口保持关闭，不运行原500/arm、六轮或十分钟矩阵。

## 身份、冻结输入与边界

原地分支noooow，HEAD ad596493cc9cd3300fc58230fc8cf911d55eb20c，暂存区为空。337项Go、15项既有M16/契约及8项资产重哈希与li31最终身份一致；不因已有未提交改动重跑历史验收。冻结协议/资格/输入/模板的7个引用实际长度/SHA均匹配，A/C解析配置仅cache.enabled与cache.l3.enabled两项共同开关。

独占新根为仓库父目录bm80，所有模型/既有gateway只读引用，旧ls31/lp31/li31分别456/631/1105文件封存只读。三个既有子agent实际启动且不继续派生；逐文件唯一owner见bm80/ownership.md。M8、M14控制实现、普通性能门禁及旧冻结数据原则上只读。

冻结业务账：A warmup6+formal32=38；A完成有限drain及关闭后，C无条件native streaming MISS4+warmup6+formal32=42；全轮chat最多80、fixture0。每臂warmup为3semantic+3novel，formal为16+16；阶段问题无重叠、两臂对应顺序完全相同，保留原i/original_trace_i/intent_id/标签/original_max_tokens。max_inflight1，阶段内计划1000ms，stream=true/max_tokens64/temperature0/drain10s。开始真实业务后不换组、不补题、不重跑、不继续另一臂掩盖中止。

## 执行前适配与验证

复用Diagnostic、ControlledClient和公开CLI，新增M16输入/来源账本、运输观察与只读审计；不得调用旧大runner截前80，不改require_storage_clearance。ans-*仅为意图标签，不是实际HTTP response.id；派生client trace与完整原标签sidecar执行前冻结，M16强制动态来源审核接管。

当前源码独占构建loadgen及structurecheck，Go输入前后无变化，无全仓Go重测。loadgen SHA256 `9edfdc0552cd85fe8de684d8de9d7a97f2a49e71588de0a34f64ef8431f40654`，11130368B。编译复用原Diagnostic的登记Go临时窗口、0.25s采样及原PID/创建身份；最大完整逻辑观察190331120B。两构建原实例退出后，仅按marker/归属/无链接确认释放98969308B可重建cache，保留日志/源码身份/产物，未删未知文件。

最终计划SHA256 `0cbde620f59d4f9189bd0ecfbe85ac93b12649d67b82d516121e1104a7ceb109`，prepared SHA256 `487c1c1a553a96278f61ece911dc23f9bb6ef8ef298a8cde389512471c83c11a`。18份物化输入/配置逐SHA一致，A/C实际配置均通过Go `-check-config`，业务Stage1保持3000ms。独立零业务helper仅允许30000ms，实际未启动。8组服务argv在业务前冻结，模型CPU各4线程、`-ngl 0`；仅4组实际启动。

最终54项适配纯测试通过（其中已包含A的24项，不能重复相加）；C另有46项独立纯测试通过。5组隔离控制场景合计10次本机测试后端POST、0次真实网关业务：正常、无效SSE、预算停止排空、无响应及重复停止。停止确认后新资格均0，exit2/3仍保留无效性能判定。旧三组与新增两组分别封存在`bm80/b/control-tests-1`、`control-tests-2`，不将旧版本测试冒充最终全部源码重测。

客户端原请求已显式temperature0；正式适配器仅接受原样请求，不补齐或改写。原ans标签保留在sidecar，不能当HTTP response.id；动态账本按实际完整body/usage与opaque UUID关联。真正L3仅使用转发前可见的current原生版本；L1/L2可使用此前实际见过、生产请求已完成、同意图/七围栏且TTL有效的历史版本。终端DONE暂存、来源观察及固定节拍等待均计入客户端交付时间并另列开销。此机制已经纯测和隔离接线验证，本轮没有真实缓存请求，不能据此宣称真实来源验收通过。

旧source2只有nonstream完整body；12次合成SSE往返仅验证标准流形状，不是本轮原生种子。四个新streaming源、八项原生准备、源分布比较、warmup及formal全部未执行。

## 资源与结论口径

整棵新树逻辑硬限1GiB、提前768MiB、收尾64MiB；每动作估算，启动卷空闲≥2GiB/可用内存≥6GiB，模型CPU各4线程且禁GPU。常规名义0.25s采样，实际间隔/null/不完整文件和单列，文本目标16MiB不靠删除失败满足。

formal每臂32，nearest-rank P99等于最大样本，只作限定描述。建源、warmup、formal、drain分开；缓存/HIT/MERGED交付与MISS生成窗口分开，Mock工作单位非真实tokenizer。先列绝对值、分母、失败和未派发；不以C的MISS子集对A全部请求拼整体收益，不减不同总体P99归因网关。固定A后C及C额外建源对Mock前缀状态的影响必须披露。

## 唯一运行结果与首因

运行器于北京时间15:06:28.801启动，15:06:47.849退出1，约19.05s。启动检查可用内存8417497088B；在`start_gateway_A`动作准入时降至6200688640B，低于冻结6GiB门6442450944B，差241762304B（230.5625MiB）。首个在线停止是该动作门，不是离线后来找到的更早低内存样本。

| 阶段 | 计划 | 实际业务 | 未派发 |
| --- | ---: | ---: | ---: |
| A warmup | 6 | 0 | 6 |
| A formal | 32 | 0 | 32 |
| C native source | 4 | 0 | 4 |
| C warmup | 6 | 0 | 6 |
| C formal | 32 | 0 | 32 |
| 合计 | 80 | 0 | 80 |

全部80复合身份在原始终态账中闭合为`stage_not_started`；没有客户端资格、HTTP尝试、响应、排空在途或未知已派发终态。不能把未派发算HTTP失败。没有确定错误复用或无效业务输出的观测机会；这些指标未验，不能写0错误通过。HIT/L1/L2/L3/MERGED/MISS观测数均0，命中率、真实来源验证率及延迟分位均为null，分母0。

已经实际完成的准备：Qdrant、embedding、reranker及MockA四个独占进程启动；7次健康GET轮询（包含真实503）、2次真实模型自检POST，以及两空collection的2 PUT/2 GET。必要Qdrant观察另按原HTTP账保留。两个模型维度/重排自检成功不代表网关业务成功；未启动任一Gateway、observer、helper、MockC或loadgen。

四个原实例均按Popen创建身份确认退出，无forced、无未确认后代；Qdrant及两模型的CTRL_BREAK退出码为3221225786，`graceful_exit_confirmed=false`，MockA退出0。不能称四者均优雅退出。11个登记端口退出后可重新独占绑定。失败数据库按预定策略保留，没有为了留存目标删除失败证据。

## 资源、独审与保留边界

业务尝试期间43次整树完整样本，名义0.25s，最大实际间隔0.5887565s；完整逻辑观察峰124883013B，Win32 AllocationSize峰133771736B，两者不同。包括先前独占构建的全任务已观察逻辑峰190331120B、分配峰191826600B；这些是采样观察值，不是严格瞬时上界。执行后非原子留存快照logical124980959B/Allocation125547712B，文证3321692B，低于16MiB软目标；最终快照另见封存清单。

模型WS观测峰分别329670656B、594595840B；Qdrant113598464B、Mock10465280B。同一非原子样本服务WS求和峰1048330240B，包含共享页，不能当唯一私有内存。宿主从初始至停止下降2216808448B，不能全部归因于自有模型；停止后可用内存仍受宿主其他活动影响。不得降低6GiB门或停止共享进程来换取通过。

主复核`bm80/main/actual-review.json`独立核对原80身份、零CSV/零启动命令、空来源版本与退出事件；A的`actual-source-review.json`确认0源/0版本及实际argv；C冻结CLI实际退出1并保存`actual-audit.json`，不把阶段未运行或失败runtime保留包装成通过。`resident-resource-analysis.json`另独算首因、采样、工作集与时序，明确在线与事后发现不同。

运行窗口13项来源哈希前后一致；其中11项执行/测试代码在收口后继续保持原字节，两份B所属说明文档仅在退出后追加本次0/80失败说明，exact append与epoch另封存，不能称当前13项全部未变。普通性能入口实际预期拒绝、未创建输出，源码SHA不变。M8/M14实现和历史ls31/lp31/li31只读，历史512MiB失败不改。

## 结论与下一项最小任务

本轮交付了显式受控入口、来源/终态审计和一次被真实内存门拒绝的运行尝试，未执行冻结80个业务请求。没有A/C正式绝对时延、派发滞后、L3参与或收益结论；也没有达到50%/30%的证据。

用户随后授权今日独立性能攻关。下一步以新组核实启动头寸和实际驻留代价，保持6GiB保护，建立真正直连Mock的D基线及G/O新协议；必要资源与运行配置变更在新协议中显式登记。bm80不重跑、不扩样、不由后续组追认，旧存储与性能负结果保持原判。
