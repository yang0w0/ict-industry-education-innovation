# Root执行器装配核对

2026-11-07；只审装配、身份和计费接口。未启动服务/卷操作/HTTP，未重跑旧测试。按后续明确授权，仅修`executor/admit.py`、`executor/reports.py`；原文件保留`root-audit-revision01/`。

| 项目 | 核对结论 |
|---|---|
| 原生资产路径 | Qdrant、llama CUDA原包、两GGUF、原AIPerf venv的指定本机路径均存在；未重哈希大型资产，执行前仍须实际SHA核验。`base_service.py`从venv/Lib/site-packages定位，未误从Scripts/Lib定位。交付源码仍不依赖本机绝对路径。 |
| nonce与phase | 整组nonce来自冻结诊断UUID去连字符，phase保留独立卷和UUID命名空间；尚无真实执行证据。 |
| 时钟与费用 | diag至stop结束550＋account10＝560；C32 180＋780＋290 drain＋40 stop＋10＝1300；C64 180＋240＋30 drain＋40 stop＋10＝500。后两种cleanup仍分别330、70，不额外增加40。provision230、总9590、转拨2742均未改。 |
| 完整卷范围 | 当前active provision v2为9phase18卷/3630MiB，绑定layout；诊断256/32MiB与formal每phase768MiB早停/1GiB硬门分开。provision原40秒为初始化失败或首次后续中止互斥一次的全组deferred收尾，不漏16块未用attached卷。 |
| 两层封存 | 最终prep seal覆盖静态代码/计划，排除runs；seal完成后在runs派生reviewbindings，避免seal递归包含引用自己的模板。`admit.validate_package`现验证template引用的实际seal SHA＝批准SHA、全seal成员字节与SHA、实际admit/builder、INPUT-IDENTITY，再调用冻结builder纯函数逐字段重算模板。运行期manifest/resources只能经proof后绑定。 |
| 初阶段截止 | 去除额外2秒的非契约绑定门。绑定必须仍在原diag10秒或native180秒初阶段绝对截止内；不重置启动时钟。 |
| 完整报告 | 声称integrity通过的phase缺任意一项完整10指标、5类terminal分母、all_rows/dispatched、对应600/60秒、32/64实际峰值、4次初始化、native_protocol/剩余门/source refs，均拒绝。拒绝非有限数、分母不一致及非预期失败。C64 40/30仍仅披露，C32三pair才是数值门。 |
| 最终NO_GO | `prepare.inspect`仍明确NO_GO且project_complete=false；报告未运行保持NOT_ACCEPTED，即使性能系列通过也仅PERFORMANCE_SERIES_PASS_ONLY且project_complete=false，不自动宣称项目完成。 |

新增`test_root_audit.py`五项纯fixture测试全部通过（`root-audit-tests-run01.log`）：错误seal、builder漂移、source身份不一致、目录逃逸、纯builder拒绝、缺指标/分母、错误时长/峰值/初始化/非有限数/源引用及初阶段过期均有负例。未运行真实builder装配；其一次实际离线装配由root负责。

尚需root最小glue，不能由本审计补成PASS：

1. 原生`native-final`现有summary没有phase_id/session_nonce及host真实closure引用。报告源SHA只能证明文件未变，不能单独证明该summary属于给定phase；root应将对应host closed.json、worker retained identity、实际绑定与resource/provenance引用连接后喂报告，防止把别的phase成绩搬入映射键。当前报告结构校验不是完整物理来源证明。
2. `admit.bind`仍消费proof给出的remaining_growth_bytes及转拨结果数值；全scope库存原件/当前charge行有hash验证，但这些数值的完整推导和唯一转拨应由单控制host入口依据实际GROWTH、backing计入状态和完整账本产生、验证，不得让外部自报0或True替代。若host未实现此链，保持NO_GO。
3. provision deferred40的唯一claim、全部18卷剩余attached状态及真实超期失败仍需coordinator/host实现和真实验收；本文件只核预算归属。现有严格24GiB空间缺口、内存门和审批仍独立阻断，代码修补不表示GO。
