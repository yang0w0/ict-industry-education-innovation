# V7 数学域测量后只读归因

本报告不修改冻结源码，不运行 Go/HTTP，不调参数，也不提出下一轮句面扩展。仅使用 `entry-counts.json` 中数学五族各两个已暴露样本，以及当前数学 AST owning 源码。

结论：这里没有格式拆分、任务类型或上下文前置入口的共同失败。五族各 200 条均通过 entry guard、格式存在/有效、旧 kind 检测与参考 anchor 证明。十个抽样实际 AST candidates 均为 0、hard_reject 均为 false；七个 frontier 停在 token 0，两个只识别实体，一个已识别实体和长宽。失败位于正文 typed clause/角色/引用/操作作用域的完整 ownership，且并非全由词典缺词造成。

`frontier` 是 owner 的解释性最深路径回放，不是请求阶段耗时或实际检索 trace；完整接受/拒绝仍以生产 proof 入口字段为准。下列事实仅对这些具体样本已证实，不据两个样本外推家族全部问法的细部拒因。

## 已证实样本

### unit_conversion

- `v7-positive-0000`：`测量记录以厘米填写，其中这项长度的数值是 1241；现在要把同一长度登记到毫米栏。按一厘米对应十毫米的关系，毫米栏应填多少？`
  - 诊断：frontier=0/52；facts={}；targets={}。源单位先由“测量记录以厘米填写”给出，数值在后续名词从句出现；现有 LengthGiven 只接受同一给定生产中的 number+source_unit，不能把前一个表示单位声明绑定到后面的标量。目标又通过“毫米栏”这一字段引用表达，另有 1厘米→10毫米的显式量纲关系，均没有完整 owner。项/栏/关系还包含 unknown token。这里不是单位被词法读错：厘米、毫米仍是 typed unit。
  - owning 源：`semantic_task_ast_math.go` 行 140/188/212。
- `v7-positive-0001`：`1241 厘米表示的一段长度需要用毫米作单位报告。请算出与这段长度相等的毫米数值。`
  - 诊断：frontier=0/34；facts={}；targets={}。开头是 Q+source_unit 修饰“一段长度”的相对名词结构；LengthTransform 在读完 Q/unit 后要求等于或换算/转换/换成/改用，实际紧接“表示的”，该首生产失败。后续“与这段长度相等的毫米数值”是带唯一长度引用的比较性所求，也未被现有请求生产完整绑定；报告为 unknown。不能据此认定删去一个未知词即可通过。
  - owning 源：`semantic_task_ast_math.go` 行 160/239。

### rectangle_area

- `v7-positive-0200`：`矩形的两条相邻边分别记作长 67 厘米、宽 41 厘米。请计算这块矩形内部所占平面的面积，数值使用平方厘米。`
  - 诊断：frontier=3/43；facts={}；targets={}。已 owned 的只有 rectangle.entity。相邻边对采用“分别记作长Q、宽Q”：RectPair 在分别后直接读可选长/为/是再读 number，不能处理记作与逐值的长/宽标签；RectLabeledPair 则要求长和宽标签先并列。因此实际 a/b 数量均未绑定。随后“内部所占平面的面积”及“数值使用面积单位”也不是当前 Request/Unit 的完整名词与输出单位生产。该样本没有 unknown token，显示不是单纯词典缺词。
  - owning 源：`semantic_task_ast_math.go` 行 385/431/502/565。
- `v7-positive-0201`：`要为一个长 67 厘米、宽 41 厘米的矩形填写面积栏；请将两边尺寸用于面积计算，并以平方厘米给出结果。`
  - 诊断：frontier=0/41；facts={}；targets={}。“要为一个[长Q、宽Q]的矩形填写面积栏”将请求谓词放在受益对象/相对实体之后。MathAskPrefix 和 RectRelativeOpen 没有从这个起点组成完整生产，所以 frontier=0，连实体/尺寸都没有发布。后面的“两边尺寸用于面积计算”属于已声明尺寸的用途引用，栏/尺寸还含 unknown。不能把这些承载对象/用途的词全当礼貌残词删除。
  - owning 源：`semantic_task_ast_math.go` 行 72/462/502。

### rectangle_perimeter

- `v7-positive-0400`：`一个矩形边界由两条 24 厘米的长边与两条 58 厘米的宽边构成。沿整圈边界的总长度是多少厘米？`
  - 诊断：frontier=4/39；facts={}；targets={}。owned 的只有单一矩形实体。正文用边界“由两条Q的长边与两条R的宽边构成”显式给出两组边及各自基数；当前 Pair 读取两条邻边的一对参数，而非边界构成及重复数量。当前 Target 的 sum-of-all-edges 和 Traversal 的完整一圈行走生产，也未覆盖“沿整圈边界的总长度”。由/构含 unknown；即使将其视为已知词，这些基数与边界求和关系仍未被证明。
  - owning 源：`semantic_task_ast_math.go` 行 385/473/540。
- `v7-positive-0401`：`矩形的长和宽分别为 24 厘米、58 厘米。请将它四条边的长度合计，求得以厘米计量的周长。`
  - 诊断：frontier=15/37；facts={"a": "24", "a_unit": "cm", "b": "58", "b_unit": "cm"}；targets={}。该样本已完整 owned shape 与 labeled-pair，a=24cm、b=58cm；失败留在所求部分。“将它四条边的长度合计”包含唯一矩形引用、边数4与求和操作；RectTarget 只支持周长字面/各条边长度的总和，Traversal 只支持一圈生产，未形成这个带显式基数的求和 AST。其后单位前置的周长所求也未接续。没有 unknown token，故不能归因于向量、单位分词或缺少长宽数字。
  - owning 源：`semantic_task_ast_math.go` 行 431/473/502/540。

### inventory_replenishment

- `v7-positive-0800`：`库存盘点数是 178 件，库存目标是 395 件。请确定从现有件数补到目标件数尚缺多少件商品。`
  - 诊断：frontier=0/39；facts={}；targets={}。开头“库存盘点数是Q件”将 current stock 表为盘点数这一数量名词；StockCurrent 在库存后期待已有/现有/有/为/是等数量谓词，实际盘点数不能被这一生产整体消费。因此从 token0 即停止，后面的明确库存目标也尚未进入组合路径。后续还包含“从现有件数补到目标件数”的角色引用和缺口问题，不能仅凭词中出现目标就证明整题已覆盖。此样本无 unknown token。
  - owning 源：`semantic_task_ast_math.go` 行 616/633/714/759。
- `v7-positive-0801`：`一批商品现存 178 件；本次补货要让库存达到 395 件。应当补进的商品数量是多少件？`
  - 诊断：frontier=0/36；facts={}；targets={}。“一批商品现存Q件”使用批量实体量词，当前 StockCurrent 没有批这一实体构造，批为 unknown，frontier=0。后续“本次补货要让库存达到T件”是带事件/义务链的显式目标，“补进的商品数量”又是带对象的数量名词；现有 Goal/Request 的完整生产未覆盖这些作用域组合。事实/所求角色不能由 footer 或已知答案补全。
  - owning 源：`semantic_task_ast_math.go` 行 616/633/759。

### mixture_ratio

- `v7-positive-0600`：`配色记录确定红颜料用量为 1118 毫升，蓝颜料体积除以红颜料体积必须等于 2。这份配色需要的蓝颜料体积是多少毫升？`
  - 诊断：frontier=0/50；facts={}；targets={}。开头“配色记录确定红颜料用量为Qml”是带记录来源的 given，当前 RatioGiven 要求颜色起始或准备/量取+Q/unit+颜色，不能消费该来源前缀。其次“蓝体积除以红体积必须等于k”是方向明确的商关系；现有 Equation 解析颜色一侧等于另一侧乘系数，Pair 解析显式体积比，未实现这个商谓词的角色绑定。后续所求还有配色实体下的数量引用。该样本所有词均是 word/typed token，仍没有完整 clause owner。
  - owning 源：`semantic_task_ast_math.go` 行 825/857/936/961。
- `v7-positive-0601`：`这次调色已确定取红颜料 1118 毫升。配比要求每一毫升红颜料对应 2 毫升蓝颜料，请算出应配的蓝颜料总量。`
  - 诊断：frontier=0/44；facts={}；targets={}。开头“这次调色已确定取红颜料Qml”不能由当前 given 生产绑定成 known_role/known_n。配方“每1ml红对应k ml蓝”的两个数量及对应运算都必须保留；RatioPer 只消费配/配制/加/加入等配料谓词，未消费对应这一关系生产。所求“应配的蓝颜料总量”也未形成现有 asked-volume 结构。没有 unknown token；不是数字1被忽略、renderer失配或模型队列造成的证据。
  - owning 源：`semantic_task_ast_math.go` 行 825/857/892/961。

## 证据边界

可证明的是：正文没有形成完整 AST；这些样本不是 CanonicalAttrs 冲突硬拒，且每个样本的 raw/normalized full proof 都为 false，session/evidence 显式空、context-free=true。参考 anchor 正文证明仍成功，说明被读取的 canonical 表达能通过该 proof；本报告不据此证明实际 bank、模型或 namespace 的运行状态。

不能从本报告证明：所有 1000 条数学正例都在同一个具体子句失败；一处词法或语法改动就会恢复整题；模型、重排或 ANN 将如何打分；与 anchor 答案相同就足以安全复用。所有数字、单位、实体基数、商/乘方向、目标与额外条件仍必须有完整证明。

有限词级 clause grammar 的已测组合覆盖没有泛化到这批独立新结构。当前不能把 exposed 回归覆盖当作可保证的新问法命中率；测量失败应保留，不能归因为只需增大向量库或增加并发池。

## 哈希与操作范围

- entry-counts.json SHA256：`8626a6c580fe0933d55dc3f3c6524e2e34186941c63394f06be4a3673e50125b`
- semantic_task_ast_math.go SHA256：`b3f758ffdfdc8b8d6470f61757c79fe21c4bcf324841209c04cc76ace20297ae`
- 操作：只读小表与 owning 源；只新增本报告和数学归因小表；无源码、旧证据、向量或服务变更。
