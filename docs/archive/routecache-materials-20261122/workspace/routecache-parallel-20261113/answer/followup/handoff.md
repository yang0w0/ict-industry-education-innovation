# G0命中与写入链归因交付

2026-11-13。**本线开发归因已完成，单次定向Go探针通过；没有修改M8生产代码。** 主answer与子followup窗口均已真实归还。原答案/SSE完工交付不变；整数合同/共享证明修复继续由缓存主线唯一负责，本交付不宣称当前新组合已验收。

## 冻结版本和入口

- 输入v7-repro-02源码ZIP：`3abed1fb949873c15c65d8723bb68ab4a32b4589538a53fee2d79bfc4706f8f3`，829生产文件逐字节不变。
- 仅新增开发测试：`internal/cache/answer_followup_diagnostic_test.go`，SHA `6a377c1f468be68dab744126561648fe8a0ecce7c9e2645f03eb6b0da7674c9f`。
- 可集成的测试补丁：`delivery/diagnostic-tests.patch`，SHA `0ca376f39b7025234f96d49c98628e734fb31b2ea3ebb8d40ddd48f36e97c8c8`。在干净原v7上git apply后，全部830文件SHA复现；见delivery/PATCH-REPRODUCED.json。
- 实际执行：`runs/20261113-174915/`。FROZEN.json与RESULT.json绑定全部830文件、Go工具SHA、单次窗口票与测试原件。没有启动v7 gateway.exe，原a5fe…网关SHA仅为历史来源，不能写作本线实际执行二进制。这里执行的是Go1.27.4编译出的测试；未单独保留临时test.exe。

只读复算，无需编译/服务：

```powershell
python -B summarize.py --run runs/20261113-174915
python -B finalize.py
python -B analyze_repeat_misses.py --routing-root <路由工程根目录>
```

finalize.py固定复算本次封存run；不是新测试。再次执行Go必须申请新票、新消费记录、新run：`python -B run_probe.py --grant-file <新有效票> --go <Go1.27.4>`，环境使用GOTOOLCHAIN=local、GOENV=off、GOWORK=off、CGO_ENABLED=0。已有票single_use已消费，不能重用。

## 原60/60、6/60、0/180到底测了什么

public-evidence/保存泛化线公开去数据方法合同及同文分组。未读private、生成器、题目、GT、映射或逐题错误。

原60/60与12/60只是ValidateCacheAnswer去重准入判决；每条查询新建Orchestrator，允许时私有map.put注入一个entry，同步index.load后LookupSemantic一次。没有生产StoreSemantic、worker、接口Put或后台ready链，也没有L1/L2。因此6/60是“同文L3”，不能称为精确层命中率或已经实际写入60条后的命中率。

G0同文为accepted6/missing_slot54；guard为accepted6/missing_slot6/no_fence_entries48。常量[1,0,0]令取得该向量的文本cosine为1，rerank固定logit8；0/180不是BGE召回质量证据。模型前的硬门仍会拒绝。原始观察没有逐项槽值，不能把54全部归于task_relation='?'，也不能把未执行阶段的score零值当实际低分。

这不排除产品缺口。公开原生开发反例883/2af71另已确认：实际持久化4点、重启index ready4而尺寸交换改写0/4，属于真实整数合同/共享证明衔接问题。其绑定在public-evidence/native-integer-control.json；由根单一修复，本线不重复修改，也不将它直接等同于私有54条的全部原因。

## 新探针实际链路与结果

执行票为缓存负责人签发的window-answer-followup-01.json。票据时间/recipient/request/runner/基线SHA全部通过；原runner SHA未变，只执行一次。Go退出0，耗时14.578秒，14个test/subtest事件PASS，产生304条结构化观测；没有超时或重跑。

依赖为生产RunSemantic worker、实现semanticStore接口的**内存后端**、本地受控HTTP embedding/rerank/reviewer。不是Qdrant持久化、真实BGE或HTTP网关验收。constant3/logit8对应公开方法；hash32是额外合成消融。有效配置逐设置记录，Stage1实际启用，score=.7/margin=.06，未放宽安全门。

四个公开自有样例×两种embedding×guard开关×每seed新实例/持续库，形成32个seed观察。24个允许来源全部执行真实StoreSemantic→RunSemantic→接口Put，完整响应读回一致，store计数增长且index已包含新条目；24个独立精确层控制全部正确HIT。8个被guard拒绝的观察没有Put。ready=true本身不代表有新条目，报告同时检查entries增长。

| 自有样例 | G0准入（每项4次） | guard准入 | constant下真实L3结果（每模式含两种隔离策略） |
| --- | ---: | ---: | --- |
| 标准矩形与引号单位合同 | 4/4 | 4/4、math verified | 同文2/2、尺寸交换改写2/2，G0/guard均如此 |
| 加未完整消费前缀的矩形 | 4/4 | 0/4、answer_math_unproved | G0实写/ready后仍missing_slot；两个task_relation均? |
| L2 TTL | 4/4 | 4/4、schema_only | 同文2/2；英语改写0/2，query question_fact=?而source为cache/l2/lifetime |
| 长度输出“长度为 N 毫米。” | 4/4 | 0/4、answer_output_contract | G0实写/ready后同文/改写均missing_slot；该输出标签不在v7 semanticOutputScalar白名单，导致无效显式合同与task_relation=? |

这里的TTL=300秒只是声明的夹具答复文本，不是对真实缓存TTL的测量；schema_only不证明任意事实。未知前缀、输出合同和同义question_fact是不同的支持/证明覆盖边界，不能仅靠调高相似度或删除守卫安全地修好。具体槽值、mismatch返回码和阶段轨迹均在observations.json。

hash32把标准矩形改写改为low_score（G0/guard各0/2），同文仍可命中；这与missing_slot在模型评分前发生是不同机制。不能把合成hash模型外推成实际BGE结论。

生产LookupSemantic自带exactGate。故精确层控制放在另一个实例，真实worker库只写语义层；所有报告的L3 HIT均断言Layer=L3，避免exact_backfill混入。对比同一已学开发entry的单种子私有注入：128个真实worker查询与128个注入查询的HIT布尔全部相同；14处最终MISS reason不同，仅反映持续库还有其它条目与单seed空库、或主导拒绝类别不同，不是14次命中损失。

矩阵64个worker硬负例、64个注入硬负例，加3个review硬负例，共131次，全部无HIT；命中时完整响应与声明的来源答复一致。publication控制还直接证实：仅允许+入队时Put0且MISS，真实worker发布后Put1、index含1项，随后L3 HIT。

## reuse_unproved与历史161个慢REPEAT MISS

三个受控reviewer协议实验均先真实Put并等index：完整候选+equivalent→review1次、reuse_verified/L3 HIT；完整候选+unknown→review1次、reuse_unknown/MISS；候选回答没有完整chat.completion envelope→unsupported_answer=1、review0次、reuse_unproved/MISS。数值负例均不能因固定equivalent回复而复用。此协议控制不把GT或题号交给被测决策，不证明实际模型的语义判断质量。

所以reuse_unproved不能直接解释为“reviewer都说unknown”或“库里没候选”。历史工程样本按全局gateway_request_id复算：3376成功中741超258.3390486ms；扣570慢NEW后171，其中慢REPEAT MISS161（81+80），为reuse_unproved158、stage2_admission_rejected3，无重号或缺关联。

161条均joined、未abandoned、未discard命中、最终upstream，cache_stored=true仅确认当前来源的精确Store/Complete。两旧臂reuse_shadow=enforce且未配置answer_guard，不能归咎新guard。Lean日志缺候选ID/数、score/margin、l3_trace，故历史候选资格、158次具体分支、3次准入拒绝的资源/截止原因、可挽回数量全部保留UNKNOWN。详见engineering-repeat-miss/HANDOFF.md。路由线独立复算一致；其派生summary增字段后的SHA变化单列，原log/config/audited SHA均未变。首次节点后缀假设导致79而非161的读器失败也保留，未隐藏或改分母。

## 归还、边界与下一步

WINDOW-RETURN-01.md与两层performance-window.json确认RELEASED；Go/test/runner45944真实终态，CIM无相关存活进程，httptest随完成测试关闭。实际持窗91.795秒，小于票据300秒。后续只有轻量复算与封存。先前GOAL-WAIT-AUDIT和HANDOFF-before-probe保留缺票历史；已明确恢复并完成本次单票执行，不再用历史blocked状态解释当前结果。

源码、原始日志、source/test/tool/窗口SHA和读回断言支持以上开发归因。没有M8生产补丁，没有正式全量Go/race或本线新网关二进制，没有原生Qdrant/BGE、盲测或D/G TTFT/TPOT成绩。私有54条具体槽位与历史158条候选是否合格仍因允许的数据边界而UNKNOWN，不猜测、也不据GT制定线上规则。

交缓存唯一负责人的是具体开发前置条件/断言；交泛化线的是方法和观测口径修正。后续执行提示词见NEXT-PROMPT.txt。这个开发探针通过不等于全域召回通过，当前新组合与根v11修复仍须其自己的封存和验收。
