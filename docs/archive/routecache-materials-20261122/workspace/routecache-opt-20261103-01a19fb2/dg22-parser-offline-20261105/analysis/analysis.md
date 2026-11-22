# 本轮原生共同输入离线阶段审计

仅分析关闭的 `dp30v3` 四臂，保留全部8738条原生请求和2102／2037条共同输入。共同输入严格匹配ID、完整payload SHA、文本SHA、cohort，未按慢尾筛选，也未使用旧D27／46。

|配对|丢失HIT|两侧MISS同节点|两侧MISS换节点|新增HIT|两侧HIT|
|---|---:|---:|---:|---:|---:|
|O1/P2|35|749|582|257|479|
|O4/P3|81|789|525|235|407|

PRIMARY使用本对O原生JSON完整精度P99，分别为466.75612499999994／467.6834159999998ms，两侧共用同线。CROSS_UP／CROSS_DOWN／BOTH_ABOVE／BOTH_NOT_ABOVE分别为40／19／3／2040和39／21／0／1977。479ms仅次要描述flag；P自己的原生P99尾也另保留。所有未超线参照仍在全集。

## 拟合与校准

下表差值均先按同一输入计算P−O，再统计；正值表示P更慢。它不是组分位相减。

|实际选择阶段|配对|N|首正文差均值ms|中位数ms|P95 ms|差值为正|
|---|---|---:|---:|---:|---:|---:|
|fit/fit|O1/P2|242|2.530|−2.248|213.526|45.45%|
|fit/fit|O4/P3|241|−7.038|−2.657|218.815|41.08%|
|cal/cal|O1/P2|192|−5.696|−3.196|213.219|42.71%|
|cal/cal|O4/P3|195|−0.836|−1.218|209.793|47.69%|

换节点必须分方向：fit/fit和cal/cal中，a→b在两对的每条首正文差都为正，均值约+192.5至+203.7ms；b→a每条差都为负，均值约−183.4至−195.0ms。相应prefill差约±120ms，prefill结束至首正文的差约±85至94ms。不同进程时钟的段不合并作客户端TTFT因果分解。

同节点a/a的fit均值差为−3.258／−5.286ms，cal为−4.412／−0.028ms。b/b的fit均值为+5.227／+7.052ms，但中位数为+2.486／−1.534ms；cal均值为−0.388／−5.177ms。两对相同label、同阶段且两侧MISS同节点的交集，fit为82条、cal为58条；首正文同为正15／10、同为负35／20、反号32／28。交集只核重复方向，不池化为独立样本量。

四臂实际fit/cal选择上下文共2171条，均`Original==Chosen`、`redirected=false`、`reason=fit_or_calibration_preserve_S1`。因此这些跨臂节点变化不能称为guard重定向。phase是实际选点上下文；submitted不是已接受样本，精确接受数保持null。

丢失HIT组的首正文差均值为+388.426／+381.087ms，全部为正；其中P实际fit/cal只有1／16条。O为HIT时，guard phase、后端节点、Do前后段保持null，不能补0后计算后端差。

## 三个计时域

6236条实际MISS均具gateway完整链：adapter dispatch前历时＋独立phase headers span＋phase first-token span＝上游首正文；再加上游首正文至首flush跨度＝首flush。全量闭合残差不超过1.14e−13ms。两条Do-return与phase内部边界有0.5309／0.5107ms差，另有6条Do-start不等于adapter-dispatch；原字段和差额保留，不视作错误或改写。

Mock三段`queue_wall+prefill_wall+(first_content−prefill_end)`存在小余项。已用同Mock时钟的queue-start及各wall probe边界对账，代数剩余不超过5.4e−14ms；没有把余项称为新队列。统计中浮点值在1微秒边界可能略高于阈值，需看原值与最大值，不当作协议失败。

客户端首末非空正文由原包`perf_ns`取得。客户端TTFT减gateway首flush历时只命名为残差；不称network。旧flat `ttft_ms`接近响应头边界，未替代首正文。semantic query/overlap是并行span，未加入可加链。

原始prefix hit/saving、service-curve amplification及decode-load exposure另以请求ID补表保存。6236条MISS的前三项均记录raw0，2502条HIT缺失为null；raw amplification 0不解释为物理放大倍率。

## 文件与复跑

- `results-01/all-8738-request-phases.csv.gz`：全部原生逐请求时序、guard和node cell原字段。
- `results-01/pair-{1,2}-all-common-inputs.csv.gz`：全部共同输入、方向、阶段、三种尾部标记及逐请求差。
- `results-01/group-statistics.jsonl.gz`：全共同／fit-fit／cal-cal／阶段转换／单侧fitcal等分层。阶段flags独立重叠，不相加。
- `context-01/`：原prefix/amplification/exposure补表及相同输入重复方向核查。
- `synthesis-01/`：53个重点分组、6236条Mock边界残差与紧凑结论。
- 各目录`evidence-sha256.json`保留实际输入文件SHA；未修改冻结源码、规则、阈值、二进制或账本，未启动服务/RPC/负载。

复跑时使用全新的输出目录，依次执行：

```powershell
python -X utf8 .\extract_phase_pairs.py --output .\results-NEW
python -X utf8 .\augment_context_and_repeat_direction.py --main-results .\results-NEW --output .\context-NEW
python -X utf8 .\summarize_phase_findings.py --main-results .\results-NEW --context-results .\context-NEW --output .\synthesis-NEW
```

这些结果支持分组观测与重复方向检查，不单独证明解析、拟合、缓存竞争或调度的因果效应，也不改变本轮补丁P99退化、增量验收失败的结论。
