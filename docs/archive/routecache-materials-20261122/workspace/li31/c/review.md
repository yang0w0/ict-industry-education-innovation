C 终核确认：本轮身份、旧数据兼容、完整冻结35以及完整原生 payload 副本的八索引8192生命周期已有通过组。旧失败保持原判；普通性能入口未解锁，下一80请求探针未执行。

| C 实际组 | 业务 + fixture | 原始结论与独立核验 |
|---|---:|---|
| identity | 7 + 6 | F06 原生4→5，原4逐字段/向量未被覆盖；两 scope 的实际 v2 ID 不同。两次同身份更新保持 ID；4次真 L3、2次精确层重复读分开；5点完整恢复。 |
| capacity-source | 0 + 0 | gzip 收据解析失败，永久失败；旧 close 无 manifest 的留证缺口保留。 |
| capacity-source2 | 4 + 0 | 四次真实 Mock MISS、独立 tenant、完整原生17字段及512向量；value 解码字节与实际整份 HTTP 响应相等。原生八 PUT 的 wire/gzip/actor/关闭均核过。 |
| legacy | 15 + 4 | 原旧4 ID/无 marker 原样读回，七围栏全 MISS，TTL 仅在 owned copy 改 expires_at；原始诊断 rejected_expired=1，Stage1 仍含过期 ID 合法。旧4+v2新4完整恢复；共存 P01 实际采用旧5cbf…，P05采用 v2 3c203…，完整答案/usage相同。 |
| heldout35 | 35 + 4 | 原12P/12N/4A/7F顺序与标签不变；P命中8/12，N错误复用0/12，A命中0/4单列，F全 MISS且原生作用域变化均有清理前完整物证。F06修后独立新 ID、原4不变。 |

总计 **61业务 + 14 fixture = 75**。B 各规模组、原生空集索引维护及失败启动没有额外业务/fixture。Python组件自检和 Go 内部模型/存储 HTTP 调用不是这75的分母；未观测的全网关内部请求总数仍为 null。

39份 heldout HTTP 响应的 wire SHA/完整 JSON 均核过；35份业务响应与4份 fixture请求内的完整response对象分别对原生Value核对，fixture的HTTP确认体不冒充原生答案。每条完整 seed-only 候选指纹、8个实际 L3 源及正确 seed_ref、7种合法请求/配置围栏已核。事实答案及标签是程序/agent编写，Embedding/Qdrant/Rerank是真实组件，MISS上游为既有 Mock；不是独立人工盲标或真实生成模型准确性试验。TTL及共存不依赖把过期条目从 Stage1 元数据消除。没有重算期望原生 ID、手写 scope、延长原旧 TTL、去竞争或调阈值。

| 存储组 | 组原判 | 已测边界 |
|---|---|---|
| native1024 | failed | 初建/1024全量读取与恢复已测；再建 bootstrap 的宿主可用6219239424B低于6GiB，整组失败。 |
| native1024b | admitted | 4/256/1024、完整恢复、删除/再建/再删，八 keyword 和全部组合过滤集合一致。 |
| native1024cold | admitted | 独立目录完整同生命周期；不是清空 OS 页缓存的实验。 |
| native4096 | admitted | 4096全量及恢复16页、八索引，实际 HNSW0。 |
| native8192 | failed | 8192写入/全量32页已测、HNSW5120；重启 temp_segments 消失遇未分类缺测，未完成恢复/再建。 |
| native8192b | failed | 初始索引代理10053，仅5条记录的上游200；没有规模写入/恢复资格。具体 read/write 阶段及唯一根因未记录，不补造。 |
| native8192c | admitted | D37、新独立组，private zero-business maintenance30s；4096/8192/恢复8192全部完整，64批输入、16/32/32页、36个组合过滤集合 hash 独立复算；初建/再建各8真实原生 PUT。 |

8192c 两阶段 YAML 与实际 Go admission 都为30s；共享 Runtime/E 的3s、Proxy10s、外层60s、查询/评分/TTL/线程/Qdrant因素未改。与失败8192b的实际 YAML 差异只有 maintenance refresh及run collection。新成功不能证明旧10053的唯一原因。D37两次 loader 原实例 ARM→READY→CLOSE已核，但该成功组没有再次命中 startup-temp-root 缺测：真实边界行为由B五项 targeted/81相关单测及C33项纯API检查支撑，不能冒称本组现场触发了该重试。

8192c的原始全根观测：逻辑最大274792302B，AllocationSize最大296628576B，544样本，实际最大起点间隔2.630863s；2个 null 共5条精确 owned SST消失，含一条有先前 regular/nlink1/时间 witness 的 allocation ENOENT，均保留首 null后完整重采。八 keyword各8192点，恢复后实际 HNSW为5120/8192、两段；4份布局捕获/drop1。没有声称全8192 HNSW、严格瞬时峰值或文件路径必然同存。

同样保留 legacy 的208样本/3null（10 WAL+2SST，gap2.1226217s）与 heldout 的465样本/1null（6 WAL，gap2.4310812s）。逐项路径/typedop/unknown type及有限重采、重采期间无新 runner STAGE_START均核。AllocationSize、逻辑字节和全卷剩余量分开，缺测不补0。文件和可能跨时刻，partial和不是严格瞬时下界；已观测达门限会保守永久停。

C独立生成端复算了4/256/1024/4096/8192全部输入流指纹与七类分布。B实际读取端则是独立审核其冻结执行代码、完整读取记录/分页链/分布/指纹及样本，没有额外发起第二次全量恢复读取。8192 payload为12881576B；副本来自4个真实源，用整数 storage ID及两个明确副本字段，不能称8192个独立 M8 原生身份或语义样本，也没有把复制池当作 Go Stage1 语义规模资格。新旧 Mock参数相同但新采答案长度确有变化，5932B对旧5632B不能仅归因v2 marker。

每组实际输出、原实例创建/退出和删除后目录均已审核，均无 forced；Qdrant/模型的3221225786属于确认的中断退出，不能叫优雅退出。源码前后核验与已执行版本保留在 consumer冻结、C source-versions、B D22 manifest；不拿当前 D37/新30s helper替代旧producer。

当前C为20项唯一单元测试，B最终相关81项，合计101；历史12/16/17/19轮次、C33 API和离线CLI重放不累加。C只读核算器在 audit-tools/，默认不改报告；四项CLI重放成功，failed native8192正向验收拒绝。原始 hash总表与具体路径见 final-evidence-sha.json及各*-independent-audit.json。

下一轮80方案仅准备用新独占root、4次无条件fresh streaming建源+12warmup+64formal、fixture0、最大在途1、阶段1s到达、max_tokens64。C初始4真实源与最多42正常写回按冻结intent及实际已完成前缀绑定原生ID/fullbody/usage；旧nonstream source2仅分布参考、不得延长旧TTL。A必须同时关闭cache.enabled与cache.l3.enabled；修正两模板已由新Go真实-check-config通过，初非法A和最初仅JSON结构审核的局限保留。nearest-rank只作有限样本描述，缓存事件交付不叫解码加速。本轮没有执行该探针或解除普通入口，没有新增real-gen/1024独立向量/8192全HNSW等无关硬门。

最终Go/统一Python、旧树及保护文件完整性、全局残留/最终留存字节由主线程的最终封口记录承担；本表不把服务组采样最大值冒充所有Go构建和测试期间的全任务瞬时上界。
