# 现有解析补丁的原生 C30 配对结果

补丁实际增加正确HIT、降低全请求平均TPOT并提高RPS，但两对TTFT P99都退化，未通过增量验收。原解析控制P99噪声仅0.19847%，低于5%；本轮结果不能归结为噪声超门。

仅比较同配置DG22＋完整缓存的原解析O和已验证补丁P，顺序O/P/P/O，C30/w4/RP2、60秒、全部已发请求保留。没有第二项解析改动、阈值或隔离规则变化、未来答案预填。

|比较|正确HIT / 全请求 O→P|HIT率增量|全请求平均TPOT O→P|TPOT降低|原生TTFT P99 O→P|P99变差|RPS O→P|RPS增加|
|---|---|---:|---|---:|---|---:|---|---:|
|O1→P2|514/2102→828/2377（+314）|10.38pp|11.612138→9.928659|14.50%|466.756125→482.877220ms|3.45%|34.139804→38.982659|14.19%|
|O4→P3|488/2037→672/2222（+184）|6.29pp|11.733510→10.669301|9.07%|467.683416→491.512274ms|5.10%|33.205136→36.397762|9.61%|

TPOT单位为ms/Mock工作单位，按每条成功请求等权计算；TTFT P99、RPS保持AIPerf原生聚合。首正文P99另外保留，未用它替换原生分位。四臂8738条全部成功，2502个实际HIT均独立验明正确回放且Do=0，错误HIT/UNKNOWN均0。6236次原生MISS加16次真实初始化，Do合计6252。

两对P99分别增加16.121095ms/23.828858ms。第一对P50还回退5.9954%，超过5%门；P95、TPOT/RPS、CPU和RSS的其余保护门通过。P99不退化门两对均失败，因此不判补丁通过或据此发布。

## 正确HIT增加的可比口径

全部窗口HIT多314/184次，但补丁窗口也多发275/185条请求；所以另对相同ID、原始payload SHA、文本SHA和cohort逐一配对。全部窗口仍是正式TPOT/RPS等指标分母，共同子集仅诊断。

|共同已发输入|原MISS→补丁正确HIT|原正确HIT→补丁MISS|净增加|
|---|---:|---:|---:|
|正序2102条|257|35|222|
|反序2037条|235|81|154|

同一输入不代表相同缓存历史、排队或guard状态，不能把这些转移当作逐请求独立因果效应；丢失的35/81个原HIT也完整保留。

## 已验证的318与本轮169个输入

原C1四来源正常lookup中的318/544、169/297基线文件SHA全部保持。这里的318没有加入性能命中数。169个ID在本轮四臂都实际出现，两个原解析臂全部MISS。

|本轮补丁臂|169中实际恢复正确HIT|仍回源及实际判门|
|---|---:|---|
|P②|166/169|3：2 stage2_admission_rejected、1 low_margin|
|P③|146/169|23：3 stage2_admission_rejected、20 low_margin|

实际候选point/score未被冻结网关公开，继续为UNKNOWN；没有用受控C1选点填充原生记录。

## 收益与慢尾

|配对|HIT平均TPOT O/P|MISS平均TPOT O→P|
|---|---:|---|
|O1→P2|0 / 0|15.370727→15.235908|
|O4→P3|0 / 0|15.430058→15.294960|

MISS均值只下降约0.88%；按固定O的MISS均值做算术分解，HIT占比提升解释全请求均值改善的94.8%/91.1%。这是样本均值分解，不是后端生成加速的因果证明。HIT单帧回放TPOT为0。补丁臂原生TTFT>479ms的请求全部是MISS，旧479数值仅作绝对观察，没有代替同期关缓存控制。

## 旧D④/D⑤审计

169个已恢复ID在旧D④/D⑤各出现一次，当时全部MISS。D④首正文>479ms共28条，仅000016在169集合内，余27；D⑤首正文>同期C⑥ P99=455.778531ms共47条，同样仅000016在169集合内，余46。D⑤真正>479ms只有17条，不能把46写成>479ms的其余请求。

其余27=12 NEW＋15 REPEAT，全部MISS；mock-b25/mock-a2，仅两条后端队列>0。其余46=9 NEW＋37 REPEAT，全部MISS且均mock-b，后端队列全部0。原生实际候选point/score/margin未公开，保留UNKNOWN。逐request_id的实际节点、判门、队列、prefill、首正文和原始行引用均在CSV。

Mock接口明确首正文前有工作步执行与SSE聚合；prefill结束到首正文的额外段不等于排队。具体执行/flush/调度细分缺测，不作精确归因。

[逐请求审计](audit/audit.md) · [分段分布](audit/tail-stages.md)

## 资源、费用与失败保留

- 已获明确批准的29历史文件硬链执行，原路径/内容/SHA保持；21份旧清单亦复核保持。
- 首个未激活O/P计划含继承data.files旧SHA，保留并停止，0服务/0收费；实际输入与CLI正确，但新计划将元数据全部修正。
- dp30v2 O①客户端exit0，但完整库存扫描24秒期间出现并消失的Qdrant日志未被预见证，按原default-deny失败；该臂不作有效性能，250秒费用保留。
- 后续基础设施仅调整完整扫描的root/分支顺序，先读active Qdrant，全部13根、计数/排除/硬链去重、原witness/retry谓词、3次/45秒/8MiB均保持。四臂同一观察器；无第二解析改动。
- 对本轮新生成、已关闭的8份副本去重并透明压缩23份失败现场文件，保留全部路径/字节/SHA。实际净回收127761792B；恢复inode/原allocation边界及映射留存。原执行器收尾被自持canonical句柄阻挡，exit1原日志保留；句柄释放后只读核对589 SHA及8/23状态通过，没有重放。
- 初始预测578MiB=450 active＋3×24 closed＋16 report＋32 interim＋8 independent，未降低原门。完整13根和13.5GiB连续30秒/native前12GiB/运行7.5GiB门通过。新输入三文件硬链物化，仅创建新只读路径，全部实际字节和SHA相同。
- interim实占30256772B<32MiB，独立复核1728828B<8MiB。所有本轮自有原生进程已关闭。
- 本次用户任务合计1250秒：成功四臂1000＋失败250；累计57262/86400。保护14640、C64待用1000保持，真正未预留13498。构建、存储与离线审计没有新负载计费。

本轮没有新的同期B24完整缓存或DG22关缓存，故不正式重判30%/20%目标或D/C P99保护线。未测C64、比赛直连、真实PPU/Qwen；没有发布补丁或替换保留基线。

## 证据入口

[冻结计划](runner-v3/plan.json) · [完整原生指标](interim/after-arm-04/report.md) · [两对裁决](interim/after-arm-04/verdict.json) · [原生CSV/JSON/实际CLI证据](interim/after-arm-04/evidence-index.json)

[独立逐原包复核](audit/native-final-review-01/summary.json) · 正序169逐条（原始记录路径 `workspace/routecache-opt-20261103-01a19fb2/dg22-parser-pair-20261105/audit/native-final-review-01/pair-1-169-actual-native.csv`） · 反序169逐条（原始记录路径 `workspace/routecache-opt-20261103-01a19fb2/dg22-parser-pair-20261105/audit/native-final-review-01/pair-2-169-actual-native.csv`）

[存储只读恢复收据](prepare/owned-storage/recovered-final-receipt.json) · [存储独立复核](audit/owned-recovery-01/post-recovery-review.json) · 最终机器回执（原始记录路径 `workspace/routecache-opt-20261103-01a19fb2/dg22-parser-pair-20261105/final-verification.json`） · 后续执行提示词（原始记录路径 `workspace/routecache-opt-20261103-01a19fb2/dg22-parser-pair-20261105/next-execution-prompt.txt`）
