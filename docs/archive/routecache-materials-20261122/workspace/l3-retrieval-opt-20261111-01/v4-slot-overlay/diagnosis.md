# v4 修改前的本地槽位诊断

冻结 v3 源码未修改。Go 1.27.4 外部 overlay 只调用本地规范化、槽位、关系及目标检查函数；未构造 HTTP client、缓存服务或向量库，未调用模型。14 个案例，8 组 anchor + 两种原生扩写输入。测试 PASS，0.214s，退出码 0，129 个 M8 Go 文件前后 SHA256 相同。

- 完整输入：fixtures.json（原始记录路径 `./fixtures.json`）
- 原始/entry/reader-derived/claim 对照：slots.json（原始记录路径 `./slots.json`）
- 精简差分：[summary.json](./summary.json)
- 执行记录：[result.json](./result.json)、go-test.log（原始记录路径 `./go-test.log`）
- 覆盖映射及测试源码：overlay.json（原始记录路径 `./overlay.json`）、v4_slot_external_test.go（原始记录路径 `./v4_slot_external_test.go`）

profile 按原生导入的真实问题输入重建，不冒称它们是该请求实际检索返回的 Top-1 payload。v3 结果只用于诊断/回归，后续修正不能再将它称为新独立验证。

| 案例 | query 与 anchor 的精确差异 | 实际本地门 |
| --- | --- | --- |
| 库存 101→157 | 关系签名相同；query `quantifier=only`，anchor 无该字段 | `missing_slot`；目标也有 quantifier 差异 |
| 比例 1:2，已知红640 | 关系签名完全相同；query quantity=`2\|640`，anchor=`1\|2\|640` | anchor 比较为 `slot_conflict`；两个扩写缺 task_relation，比较为 `missing_slot` |
| 面积 30×13 | query 多语言性 quantity=2、question_fact=`?`、task_relation=`?` | 三种 profile 都 `missing_slot`；目标首项失败为 question_fact |
| 周长 27×7 | 同上，quantity=`2\|27\|7` 对 `27\|7` | 三种 profile 都 `missing_slot`；目标首项失败为 question_fact |
| 允许集合 [2163,2165,2168] 请求2165 | 关系签名与 anchor 相同；query question_fact=`?`，anchor 无；raw only 有显隐差异 | 首先 `missing_slot`，目标首项也是 question_fact；anchor 的 claim scope 已无 only |
| 分段运费 4kg/18元/额外2元/kg，重61kg | query 与 anchor raw/derived slots **完全相同**；query claim quantifier 空，anchor=`some` | 硬槽位 match，target 唯一失败 `claim_scope.quantifier` |
| 账户必要条件665/670 | 必要条件关系、否定、数值均相同；query 无 only，anchor raw/claim=`only` | 硬槽位 match，target 唯一失败 `claim_scope.quantifier` |
| 单位547cm→mm | query 与 anchor 的槽位及目标均相同 | 本地均 match；v3 的 low_score 不能归因槽位 |

精确的深层来源也已核对：

1. `semanticQuestionFactFrom` 对任何“分别”直接产生歧义，所以几何不只缺一个新 grammar。集合成员判断因出现“集合/数量”等被知识配置事实解析器当成无法确定的 collection 数值属性。必须由完整数学任务证明排除这类误分类，不能全局取消 question_fact。
2. 运费 query 的“61千克**时**”使 `negationAssertion` 只保留“费用合计多少”；anchor 未被该边界截断，保留“超出**部分**”并提取 `some`。因此是费率区段被当成量词范围，而非“费用/运费”名词目标已证不相等。
3. 原生扩写并非都获得完整关系：库存两种扩写、比例两种扩写缺关系；账户扩写1为 `?` 且多语言性2，扩写2缺关系。不能仅看标签认为整个扩库都与 anchor 兼容。

## 必要与充分条件的边界

“只有A且B才允许”表示 `允许 ⇒ A∧B`；“操作要求A并且B”“审批必须同时满足A和B”“规定账户须A、额度须B”同样陈述许可的必要条件。完整 typed view 可以记录共同的 `necessary` scope，但不得补出 `A∧B ⇒ 允许`。

“只要A且B就允许”“A且B即可操作”是充分条件，不能与上面的必要条件合并。构造诊断确认，前者与 anchor 被缺失关系拒绝；后者对 **原生账户扩写2** 则出现 raw/derived slot match、target 无失败，因为两侧关系都未识别。这只是已确认的 guard 兼容缺口，尚未执行检索或证明实际错误 HIT。v4 必须让这些明确账户任务的未知/充分作用域被区分或标为歧义，不能只修必要句的 only。

## 建议的最小修改边界（尚未实施）

1. 在完整关系语法已证明所有角色、数值、单位和唯一任务后，产生一个局部 typed view，供 query、profile reader、写入、stage1/hybrid 和最终 target 同源使用。原 Question、模型输入、缓存 ID、七围栏、否定及单位门不变；未知、多任务和额外条件继续拒绝。
2. 库存只规范“当前只有stock件”的确切数量限定；比例只补结构证明的隐含系数1。不能全局删 only 或数字1。原生扩写不支持者可继续保守拒绝，扩语法必须单独完整覆盖证明。
3. 闭合成员判断已具有完整 set-membership 关系，可让该证明阻止知识配置 question_fact 的误归类；允许/禁止、成员、请求均绑定。穷尽允许集的 only-scope 与开放“包括/例如/至少这些”不得合并。
4. 几何新增明确二维尺寸句式，同时处理完整语法中的语言性“两边”2与 question_fact。只对 area/perimeter/diagonal_squared 这三个对两尺寸对称的任务采用配对的 `(value,unit)` 排序多重集，保留具体结果单位与幂次。未明邻边的两个物理不等长度可证明为邻边；物理等长（包括1m=100cm）不能排除对边，继续歧义。明确两邻边/长宽时同长可以接受。真实边长2不删除。
5. 计价若纳入修正，需要完整单档基础费/超额单价/重量/总费用目标的 typed proof，才可将“超出部分”视作费率定义域，而非删掉所有 `some`。原生扩写2的“一千克”另导致 quantity=1000，未单独证明前保持保守；本项不允许凭目标词相似绕门。
6. 账户完整必要条件语法可归一 necessary scope；充分条件必须不同或 `?`，新增双向反例及原生扩写2的兼容缺口回归。对不完整账户任务扩大拒绝识别不等于承认其可复用。

以上均需主任务授权后才落源码与回归。每项必须覆盖同词不同逻辑、同数不同关系、单位/否定/额外条件反例；v4 冻结后由独立 agent 生成新的未读问法验证。
