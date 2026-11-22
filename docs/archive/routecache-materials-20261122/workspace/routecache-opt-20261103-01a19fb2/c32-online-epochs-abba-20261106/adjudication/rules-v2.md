# ABBA裁决v2：性能数据前冻结

本版落实用户对原预注册的明确澄清，不改写旧 `PERFORMANCE-PREREGISTRATION.md`。冻结前只使用合成边界案例，没有读取本轮任何新性能数据。

比较对固定为(A1,B1)、(A2,B2)，执行顺序A1→B1→B2→A2；四臂均为完整网关，A为原冻结DG22＋P、B为唯一online_epochs候选。

每对均有七项保护：TTFT P99、全请求平均TPOT、全请求TTFT P50、全请求TPOT P50、快节点MISS TTFT P50、快节点MISS TPOT P50均要求B/A≤1.02；原生成功RPS要求B/A≥0.98。主收益为TTFT P99或平均TPOT的B/A≤0.97，或RPS的B/A≥1.03。等于边界通过，十进制输入用精确有理数比较，无epsilon。

按以下优先级唯一裁决：

| 条件 | 裁决 | 是否条件保留候选 |
| --- | --- | --- |
| 任一臂完整性不明确通过，或所需指标缺失/非正/非有限 | INCONCLUSIVE | 否 |
| 同一保护指标在两对均违反 | REJECT | 否 |
| 存在保护违反，且没有同一保护指标两对均违反 | INCONCLUSIVE | 否 |
| 两对七保护全部通过，且至少同一主指标两对均达到≥3%收益 | CONDITIONAL_KEEP | 仅本组条件保留 |
| 七保护全通过，但没有共同的≥3%主收益 | NO_DEMONSTRATED_GAIN | 否 |

因此，其他主指标可以在保护内出现小幅异向，不否决已经满足的共同主收益；不得仅因不同指标方向笼统判INCONCLUSIVE。若第一对仅P99达3%、第二对仅平均TPOT达3%，保护均过但无共同主收益，则NO_DEMONSTRATED_GAIN。不得用平均两对、支持率或改派次数替代这些条件。

2%/3%为工程验收阈值，不是已测噪声、显著性或置信区间。两A漂移完整披露，不新增5%漂移门。单组ABBA不证明跨轮稳定、真实模型或C64；无论本组裁决为何B24继续保留，不自动推送、部署或升级基线。

`rules-v2.json` 是机器表；`adjudicate.py` 是实际离线判定器；`test_adjudication.py` 仅合成测试。`freeze-v2.json` 记录冻结北京时间及这些文件SHA。CLI会复核冻结文件SHA，禁止数据到达后无声修改规则或判定器。

运行：`python -m unittest -v test_adjudication`（在本目录）；实际数据到齐且完整性验收通过后，`python adjudicate.py --input <seven-metric-arm-json> --output <verdict-json>`。本目录不会发压或扣账；若准入不通过，只交规则和准备状态，不构造实际指标。
