# 语义缓存验收数据集

本目录保存 L3 语义缓存（ECHO-32）的**独立 holdout 验收数据集**。它不得用来训练
Embedding 或重排模型。

| 文件 | 说明 |
| --- | --- |
| `echo32-acceptance.jsonl` | **主数据集**，576 行。由 `tools/semantic-dataset/build_dataset.py` 生成 |
| `echo32-acceptance-before-unitfix-20260924.jsonl` | **修正前的 576 行语料**，保留作审计追溯。与主数据集**只差一行**（见下节「unit 变异轴的修正」）。重建方式与校验见本节末 |
| `echo32-acceptance-legacy.jsonl` | 原 11 行数据集，**保留作审计追溯**。`config/config.dev.yaml` 的 L3 注释里「Recall 0/4，FPR 0/3」就是它上面的实测结论 |

> ⚠️ **不要手工编辑 JSONL。** 主数据集是生成物：内容源在
> `tools/semantic-dataset/dataset_source_*.py`，改内容要改那里再重新生成。用
> `python tools/semantic-dataset/build_dataset.py --check` 可以确认两者没有漂移。
> 本目录只放数据，不放提示词原文之外的任何回答、密钥或实验输出。

### unit 变异轴的修正（2026-09-24）

修正前的语料里，`unit` 类别锚点 `unit-l1-ttl` 的第一条 hard negative 是
「L1 的 TTL 是 **30 分钟**，对吗？」。`canonicalDuration` 把它折算成 1800 秒——
而 `cache-layer` 类别锚点 `cl-l2-ttl` 的 hard negative 正是「L1 缓存 TTL 是
**1800 秒**，对吗？」。两句是**同一个事实的两种单位写法**，归一化后槽位签名逐字
相同（`cache_layer=l1;duration=1800s;negation=false`），但 `expected_answer_id`
不同。门禁按数据集顺序回放：先跑的那条 MISS 后被写进索引，后跑的那条命中它，
产生 **1 个假阳性**，并同时打掉 FPR / Precision / hard-negative / 内容层错答
四项门槛。这是**标注缺陷，不是判定缺陷**（M8 的接口文档已把该条登记为数据集侧
问题，见 `docs/interfaces/cache.md` 的变更记录）。

修正：该条改写成**量级变异**「L1 的 TTL 是 **300 秒**，对吗？」（与锚点 30 秒差
10 倍量级，且折算值在整个语料里没有任何其它锚点断言过），`mutation` 由 `unit`
改为 `magnitude`，行 id 由 `tst-unit-l1-ttl-n-unit-minute` 改为
`tst-unit-l1-ttl-n-unit-magnitude`。**改的是内容源，不是 JSONL。**

| 文件 | SHA-256（前缀） | 字节 |
| --- | --- | --- |
| 修正前 `echo32-acceptance-before-unitfix-20260924.jsonl` | `71db93fe14098f85…` | 310053 |
| 修正后 `echo32-acceptance.jsonl` | `41814e9a7191481e…` | 310062 |

修正前那份备份是**重建**出来的（生成器覆盖了原件时的兜底），重建用两条互相独立
的路径并逐字节比对通过：① 用生成器加上还原后的内容源重新生成；② 把仓库外
`preview` 副本里被替换的那一句还原后按生成器的序列化口径重排。两者逐字节相同，
且长度等于覆盖前记录的原始大小 310053 字节。

`tools/semantic-dataset/validate_dataset.py` 的「槽位签名碰撞自检」就是为拦住这类
矛盾加的：它用独立、保守的槽位参考实现把每句提问归一化成签名，找出**签名相同、跨 pair、
但 `expected_answer_id` 不同**的条目，再逐个配对判两件事——两句的**主题**是否同一
（问句主题指纹相似度 `qsim`），以及两个锚点声明的**答案**是否同一（`asim`）。只有
「在谈同一件事、却声明了语义不同的答案」才判为无效。

- 修正前：29 组签名碰撞，其中 ttl 那一对正是上面那条真矛盾 → **1 项 error**。
- 修正后：28 组签名碰撞，逐对判定 3496 对 ——「主题不同」3494 对、「主题相同但答案
  同义」2 对（`cl-l1-ttl` 与 `unit-l1-ttl` 对同一事实的重复覆盖）、**真矛盾 0 对**，
  因此正常校验**退出码 0**。这 28 组是**签名粒度造成的固有重叠**（签名只含关键取值、
  不含主题词，于是「没有可提取槽位」的句子会全部塌缩到 `negation=false` 一个签名上：
  实测 83 行 / 47 个锚点 / 11 个类别），不是缺陷。

完整口径、阈值标定依据与适用边界见 `validate_dataset.py` 的
`check_slot_signature_collisions` / `TOPIC_MATCH_THETA` 与 `docs/interfaces/tooling.md`。

## 数据集在回答什么

旧数据集只有 4 条正样本 + 3 条 hard negative，实测召回 0/4、误命中率 0/3——
而误命中率为 0 **只是因为一条都没命中**。一份「全部不命中」的实现能让它全部通过，
所以它既证明不了收益，也证明不了危害。

新数据集按两个方向同时施压：

| 方向 | 样本 | 它检验什么 |
| --- | --- | --- |
| 召回 | **216 条真正的改写正样本** | 同一个问题换一种说法，必须仍然命中 |
| 精确性 | **216 条 hard negative** | 与某个锚点只差一个关键 token 的句子，绝不能命中 |
| 基线 | **36 条普通负样本** | 语义明显不同的查询不应误命中 |

规模：576 行 = 108 seed + 216 改写 + 216 hard negative + 36 普通负样本。
12 个检验维度各 48 行（9 个锚点 × [1 seed + 2 改写 + 2 hard negative] + 3 普通负样本）。

## 每行的字段

| 字段 | 类型 | 含义 |
| --- | --- | --- |
| `id` | string | 行标识，全局唯一。前缀 `cal-` / `tst-` 表示所属划分 |
| `phase` | `"seed"` \| `"query"` | 只有这两个取值。`seed` 负责把 profile 写进知识库、不进入验收分母；`query` 才是被判定命中与否的样本 |
| `expected_l3_hit` | bool | 该 query 是否**允许**命中 L3。`true` = 命中算正确；`false` = 命中就是错误答案 |
| `intent_id` | string | 意图标识。同一意图的不同说法共享同一个 `intent_id`，这是判定「召回是否正确」的依据；hard negative 用它**自己**的意图 id |
| `pair_id` | string | 该行所属的锚点意图。正样本与 hard negative 靠它与自己的 `seed` 配对 |
| `category` | string | 12 个检验维度之一：`number` / `amount` / `date` / `unit` / `negation` / `version` / `model` / `tier` / `entity` / `cache-layer` / `product` / `api` |
| `split` | `"calibration"` \| `"test"` | 所属划分 |
| `variant` | string | `seed` / `paraphrase`（正样本）/ `hard_negative` / `plain_negative` |
| `slot_key` | string \| null | 该锚点检验的关键槽位名 |
| `slots` | object | 槽位标注。正样本与锚点**逐键相同**；hard negative 至少有一个键的值不同 |
| `expected_answer_id` | string | 预期答案标识。正样本与锚点相同；hard negative 必须**不同**，否则等于允许返回别人的答案 |
| `confusable_with` | string \| null | 仅 hard negative：它伪装成哪个锚点 |
| `mutation` | string \| null | 仅 hard negative：相对锚点改了什么（`value` / `magnitude` / `unit` / `date` / `layer` / `negation` / `version` / `model` / `tier` / `entity` / `product` / `endpoint`）。`magnitude` 与 `unit` 的分工见「unit 变异轴的修正」：**`magnitude` = 改折算取值（数值或量级变），`unit` = 只换单位写法且折算取值随之改变**；两者都不允许折算取值与别的锚点撞车 |
| `changed_slots` | array \| null | 仅 hard negative：实际发生值变化的槽位名 |
| `messages` | array | OpenAI 格式消息。`system` 在全部行里逐字节相同，只有提问本身不同 |

`id` / `phase` / `expected_l3_hit` / `messages` 四个字段是 2026-09-23 冻结的既有契约；
其余字段是 2026-09-25 追加的标注，**全部可缺省**——legacy 数据集只有这四个字段，
仍必须能被 `tools/semantic-eval` 正常读取。

## 校准集与测试集

| 划分 | 行数 | seed | 改写 | hard negative | 普通负样本 |
| --- | --- | --- | --- | --- | --- |
| `calibration` | 324 | 60 | 120 | 120 | 24 |
| `test` | 252 | 48 | 96 | 96 | 12 |

**划分粒度是锚点**，不是行：同一个锚点的 seed、正样本与 hard negative 永远在同一侧。
否则测试集的 query 会命中校准集写进向量库里的 profile，测出来的就不是泛化能力。

**两个划分必须分两轮跑，每轮先清空向量库。** 把两个划分混在同一个库里回放会让
一个划分的 profile 成为另一个划分的干扰源。`tools/semantic-eval -split <划分>`
负责过滤；只想跑全量统计时才用 `-split all`。

**禁止用测试集调阈值。** 校准集是给调参用的；测试集只在阈值冻结之后跑一次，
其结论才是可以写进报告的。

## 内容的三条硬约束

这三条是这份数据集检验能力的来源，改内容时不得放松：

1. **正样本必须是真正的改写**：换句式、换同义词、换语序，而不是加一句「请问」。
   关键 token（数字、单位、日期、层级……）必须原样保留。
2. **hard negative 必须只差一个关键 token**：与锚点句在同一句式下替换单个
   数字 / 单位 / 日期 / 层级 / 版本 / 型号 / 实体 / 接口名。
3. **变异必须改「取值」，不能只改「写法」**：换单位或换数字之后折算出来的取值，
   必须与锚点不同，**并且不得等于语料里任何其它锚点断言过的取值**。反例就是上面
   那条 30 分钟 → 1800 秒。检查手段是 `validate_dataset.py` 的槽位签名碰撞自检
   （它可把「30 分钟」与「1800 秒」归一到同一个签名；它是语料自检，不替代网关黑盒门禁）。

第 2 条的效果是可度量的：实测正样本与锚点的余弦中位数是 **0.7920**，hard negative
是 **0.9474**——hard negative 反而**更接近**锚点。真改写区间 `[0.5657, 0.9666]`
与 hard negative 区间 `[0.7365, 0.9995]` 重叠跨度达 **0.2301**，且 100% 的
hard negative 余弦高于最好的真改写下限。因此**不存在**任何单一余弦阈值能把两类分开。
复算方式与完整口径见 `docs/interfaces/tooling.md` 的 `semantic-dataset` 章节。

第 3 条的检查手段与它的适用边界同样写在 `docs/interfaces/tooling.md`：判据分两级——
先找「签名相同、跨 pair、答案 id 不同」的候选对，再判这些对是不是「在谈同一件事却声明了
语义不同的答案」。因此「签名相同」只是第 1 级、**不是**缺陷的充分条件；当前语料有
28 组跨 pair 重叠、3496 个候选对，逐对判定后**真矛盾 0 对**（详见上文）。

## 怎么用

```text
python tools/semantic-dataset/validate_dataset.py                  # 结构体检 + 统计 + 碰撞自检 + golden 比对
python tools/semantic-dataset/cosine_report.py --split calibration  # 余弦分布与重叠
go run ./tools/semantic-eval -dataset <绝对路径> -validate-only      # 确认验收器能读取
```

正式验收（需要已启动的网关，且 L3 处于 shadow）见
`docs/interfaces/tooling.md` 的 `semantic-eval` 章节。
