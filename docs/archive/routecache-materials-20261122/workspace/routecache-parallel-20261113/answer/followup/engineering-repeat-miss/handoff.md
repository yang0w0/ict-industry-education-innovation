# 暴露工程样本：慢节点 REPEAT MISS

只读复算公开 `analysis/slow-new-gap/summary.json`、其570条慢NEW清单，以及两臂原请求元数据/最终网关日志。未使用 answer、gold_answer、correct_reuse 等答案/GT字段；不接触独立留出。

3376个成功请求中741个超过工程目标258.3390486ms，扣除570个已公开慢NEW后剩171个。其中慢节点REPEAT且MISS为161个：06-R1有81个、07-R1有80个。全局gateway_request_id去重后无重号、缺关联或重复最终日志。

| 最终 semantic_reason | 数量 |
| --- | ---: |
| reuse_unproved | 158 |
| stage2_admission_rejected | 3 |

161条均 lookup_joined=true、lookup_abandoned=false、discarded_lookup_hit=false、selected_outcome=upstream。161条 cache_stored=true 仅确认当前来源的精确响应 Store/Complete，不证明此前种子的语义画像实际Put或候选答案已合格。

两臂实际 reuse_shadow.enabled=true/mode=enforce；answer_guard 字段未配置。这与受控留出关闭reviewer、以missing_slot为主的源代码夹具是不同路径。

Lean日志对这161条没有候选数、候选ID、semantic score、margin或l3_trace；stage1_verdict均unknown。故候选是否存在/合格、reuse_unproved的细分分支、三条准入拒绝的具体资源/截止原因及可挽回命中数量均为UNKNOWN。不能把158解释为reviewer均明确判unknown（它有独立reuse_unknown返回）；reuse_unproved也可能在调用reviewer之前返回。不能把161全部算可救回，更不能据事后GT建立线上分流规则。

完整固定分母、字段覆盖与原件SHA：SUMMARY.json；仅元字段的去重请求关联：requests-metadata.json。首次分析器错误假设两臂慢节点名称后缀相同，得到79而非161；错误读器与FAILED-01.json保留，修正为直接使用公开CSV中各臂实际node名称，未改阈值/分母或数据。

复算入口（轻量、无编译/服务/发压）：

```powershell
python -B analyze_repeat_misses.py --routing-root <路由工程根目录>
```

入口脚本位于上一级followup目录。主要原因已纳入同一未运行的独立开发探针：合法完整候选+固定equivalent/unknown协议控制，以及已实际写入但缺完整回答envelope的候选。新探针将记录候选/槽位/reviewer调用与统计以证明同一宽泛reason的不同前置条件；它不用于推断历史158条各自属于哪个分支。仍遵守原窗口顺序，无新窗口申请。
