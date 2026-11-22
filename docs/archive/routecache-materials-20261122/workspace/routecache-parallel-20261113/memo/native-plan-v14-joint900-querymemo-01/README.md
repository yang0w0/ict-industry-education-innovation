# QueryMemo真实键与原公开池反证

本包只做离线代码/请求来源/聚合可辨识性核对。当前结论：**指定48,000输入原序内无任何memo key重访；不为该主池安排memoON性能实验。** 旧65,536池的三轮已执行R0另列，未拿它代替48K。未创建工程控制器、CFG候选、产品补丁或新票，备选安全factor由原L3 f6c负责，memo保持off。

## 精确来源

- 900源ZIP：`3e875e4084101fbd877124882425898c8a2f115b3935e27da1796cc9bf96de4f`；map `a7795759ad72a2b90750b8b5b1cd10c8e89ed493acee33585b19bfe5ced57e64`。实际key/M11入口/guard/TTL代码的完整文件SHA、函数行号与原文在CODE-PROOF.json。
- 48K唯一输入为指定c32-p1-d binding的native.input_assets[0]。binding SHA `5a97c4010406ffbd4e7b4303f0098d4912ea2dac4c0152413f34728719db259c`；原gzip SHA `6f0ef770844d078783a2ae03a045cf310ef980cabe0cae61fde6e15f12411a46`；实际解压12,877,654字节、48,000行，SHA `51ad3cbd43a694b5a9b3590d947a1e174a6b50d371d4ef8dd915a71eadbff4ef`。未读asset1 labels/expected、792/heldout或bank，未访问旧C:提案target。
- 旧R0确切目录为`routecache-origin-routing-goal-20261113-01/runs/routing-v12-cap16-screen-02`的01/04/05-G-R0；请求/输入/配置/实际启动与退出/前后计数全链的绝对路径和SHA见REQUEST-DENOMINATORS及INPUTS-SHA256。实际binary为d055…，不是新900 binary。

## 实际键，而非同fact/答案

900调用链为M11 buildLookup→NormalizeMessages/ExtractParams→KeyInput→SemanticInputFromKeyInput→semanticWritebackFingerprint。后者直接json.Marshal六个字段TenantID、Model、ModelRevision、NormalizedMessages、Parameters、Extra后SHA256；它不同于BuildKey的v1存储键JSON。NormalizedMessages为完整原消息数组的字节/base64字段，没有改成最后一句、fact ID、答案、语义投影或向量。

消息顺序、role、system/assistant/history及工具等字段按NormalizeMessages契约保留；实际两池均经逐条断言为单user、role/content字符串。文本只裁每行末尾空格/tab/CR及全局Go空白，不合并行内空白、不改大小写/同义词。两个同fact的不同问法若规范化后仍不同就不共享memo key。外层session_id不参与；stream/stream_options/user排除于ExtractParams；temperature/top_p/max_tokens/stop/penalties/seed/tools/response_format/n及未知长尾生成字段参与。API revision优先cache_revision，Extra当前装配max_ctx；TenantID来自认证principal，不以调用方user字段替代。

KnowledgeRevision、collection、score/budget及context-window选项没有被该fingerprint逐项直接序列化；它们属于cache实例/配置与失效边界，不可凭“七scope”称它们都已入这个hash。DeliveryContext、Progress、Diagnostic、Observer、prepared解析对象和最终fence回调也不入hash。

**独立的绕过条件：Diagnostic非nil或Observer非nil都禁用memo。** diag环境0不能单独证明Observer nil；相位采集也可能提供Observer。未来其他可复访负载若做memo配对，两臂均须diagOFF/Observer nil，不能用diagnosticON trace估算memo hits。

## 48K聚合与边界

48,000个session对应48,000个不同的规范化消息字节，生成参数均temperature0/max_tokens512/stream true、model均DeepSeek33BV3。由于Go preimage将NormalizedMessages作为独立、无歧义的base64字段，即使其他namespace未知或变化，也不能合并这些不同preimage（沿用产品的SHA256抗碰撞假设）。这比“完整payload唯一”更强，不需假造未知tenant或声称执行过Go。

令D(P)为前P条不同key类数，H(P)=P−D(P)。对该**精确原资产所有整数0≤P≤48000，D(P)=P，H(P)=0**；首访覆盖1–48000，首次重访不存在。prefix样表、来源和全部unknown层见48K-KEY-OPPORTUNITY.json。P实际派发数、实际memo hits、真实时刻/TTL/发布/generation/LRU均UNKNOWN，未把静态0机会写成一次已执行的memoON测量。统计适用于按原序各条一次、fresh空memo且无额外重放/回填；任何实际额外HTTP重试/测量外Gateway请求必须另行捕获，禁止为追结果改/重排/裁短/预填或跨臂保留。

48K旧binding的role是D，旧G-full.proposed profile/model/revision/max_ctx和declared context只作有SHA的投影来源；它不是新900最终资格CFG。认证key到tenant未能在该旧提案直接解析则保留UNKNOWN，不猜实际900 namespace。消息字段唯一性的排除证明不依赖该未知值。旧binding四个prime目标是mock-a/mock-b，不能当作Gateway预填或主请求；也不声称它们实际执行过。

旧65K三轮已执行R0分别1668/1665/1679条，关联各臂原inputs后，规范化消息与完整memo预像类也分别1668/1665/1679，臂内重复均0。原raw/export/payload/前缀对账通过，semantic lookups实际增量正好各自请求数，进程PID不同、正常退出；没有把跨臂相同请求算驻留复用。该池完整65536首次重访第4002行，只是旧scope，不能套给48K。

## TTL、LRU、失效和guard

memo项包含本地generation和expires，get需epoch一致、TTL未过，正结果还需原Entry未过期；命中移LRU头，过期项移除。put只准入已完成、允许的确定结果，按HitTTL/MissTTL并截到entry expiry；generation变化阻止旧查询回填，按capacity/Entry.Value字节和逐出LRU尾。历史示例500/100ms、1024项/16MiB不是新48K已采用CFG，max_bytes更不是总Go heap上界。

profile Put在同一publication写门前后清memo，ambiguous/failed删除也清，Reset/recovery重建清；任何租户的发布可清整个实例。两个clear计数不是两个可独立观察的发布窗口。跨实例外部写入不能靠本地memo即时协调。TTL/LRU/失效只能减少已有重复机会，不能为互异输入创造key重访；真实生命周期速率未测UNKNOWN。

现成900缓存的是最终SemanticLookupResult。命中后lookup/evaluateReuse不会重跑，仅外层取消/版本finalFence与delivery绑定仍执行；内部完整候选验证/模型verifier与M11回放守卫应分别说明。因此它不满足“只记检索候选、每请求完整最终guard重跑”的更强叙述，也不能据此单独断言已有错误复用漏洞。历史4→1 vectorSearch fixture只作机制证据，不是900 E2E/TTFT/TPOT收益。历史161原因保持UNKNOWN。

W1新9e0…仅parent报告已实建，**PUBLIC_FAIL**；SDK13/四signal/后续public未跑，不能授Gref/memo/native资格。900-01与旧冻结NOT_BUILT/null回执保持原件；900-02新ZIP724d72ab…/map6014f354…已实核仅routing/amplification_guard_test.go一处delta，其余899条map相同，10个key/调用链文件在新ZIP内字节相同。SOURCE90002-BRIDGE.json只桥接静态排除证明；新02binary仍NOT_BUILT/未资格，不代修。

复算：`python -X utf8 -B audit_key_opportunity.py`、`python -X utf8 -B audit_48k.py`；纯Python投影控`python -X utf8 -B -m unittest test_key_projection -v`。原始数据不写回；输出不含prompt/expected答案，逐请求只保留摘要索引。没有Go/gofmt/build/Job/HTTP/services/native或资产大扫描。
