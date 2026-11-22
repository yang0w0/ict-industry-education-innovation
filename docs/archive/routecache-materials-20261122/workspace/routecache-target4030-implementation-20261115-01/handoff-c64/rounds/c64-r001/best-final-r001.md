# 当前采用版本与 C64 最佳

当前保留 3a05 工程候选，配置为 16 线程 / 16 槽位、coalesce_profiles=false、canonical_rerank_order=false；未部署。C64 已实测，但整体 40/30 与质量验收未通过。

完整 C64 版本 ID：`44295a13554e9e8569508632fec280dfdc7d6cbd23eaf71b1524007d726f0a9a`。完整 binary/source/config/runtime/affinity/protocol/model/input 哈希见 `workspace/rc4030-perf\c64-r001\identities.json`；不能仅凭 git HEAD 或 exe 判断版本。

| 指标 | 固定直连 RR 基线 | 当前完整网关 | 累计改善 | 95% 窗口配对改善区间 |
|---|---:|---:|---:|---|
| p99_ms | 1051.020800 | 536.839700 | 48.9221% | [48.3258%, 49.4078%] |
| p95_ms | 1033.351700 | 475.198600 | 54.0139% | [53.8633%, 54.1378%] |
| tpot_all | 21.203014 | 17.499667 | 17.4661% | [17.0884%, 17.8408%] |
| tpot_origin | 21.203014 | 17.622578 | 16.8864% | [16.7244%, 17.0481%] |

8 对 / 16 窗，基线 9673 请求、网关 12187 请求；错误 0，NEW 误复用 0。网关命中 85/12187，REPEAT 命中 85/6091。TPOT 单位 ms/Mock 输出工作单位，全请求均值含缓存回放零值。

TPOT 目标 ≤14.842110，当前 17.499667，距离 30% 降幅还差 12.5339 个百分点。P99 已通过本批性能门，但两项必须同版本同时通过。

当前正式 C64 池内的 P99 最佳和 TPOT 最佳均来自上述同一版本。尚无通过最终验收的版本。q64-01 为外部单对描述性诊断，不进入正式池；不拼接其最佳指标，不累计相加百分比。

本轮增量相对上一采用版本：NOT_MEASURED（此前无 C64 测量）。累计收益相对固定 C64 初始直连基线：上表。本轮之前的 C64 正式历史最佳：NOT_MEASURED。

仍生效：保留source-seal中的原始WIP及本轮M8正确性/计算复用观测、M11发送前裁决与旧attempt释放、M4反馈时间戳/本地计数交接、M7聚合TTL、M3生命周期测试、M0/M12显式开关映射。配置依据是完整seal/patch/config hashes，不能只看git HEAD。

撤销/覆盖：没有证据证明线程或槽位筛选胜者被正式采用；16/16只保留anchor。CPU绑核修复是实验工具变化，不自动更改网关部署默认。两个新flag均false；canonical ON 已经 C64 四对验证，无已证实收益并拒绝采用；coalesce ON 收益仍 NOT_MEASURED。其他未记录撤销内容UNKNOWN，不猜测。


本轮单变量候选 canonical_rerank_order=true 已完成 4 对：P99 535.4689→539.2846ms（改善 -0.7126%，CI [-1.7080%,0.4031%]）；TPOT 17.476328→17.503735（改善 -0.1568%，CI [-1.6860%,1.3646%]）。ON/OFF 重排 memo hits 与 joins 均 0。拒绝采用 ON，保留 false/false；coalesce 尚未开启实测。详见 rounds/C64-R001/canonical-adoption.json。

跨批次最低原始 P99=535.4689、TPOT=17.476328 均来自 feature OFF 池，同一完整测量版本 f9bc01d8225d7de72bbd3d54b39ee4cfa90bef2a7ab01651b7171f22a3392365；仅描述性复测，不替换上面的 8 对正式池或拼接成绩。

质量：本轮 6091/6091 REPEAT 返回（含 85/85 HIT/L3）为非事实模拟输出，FAIL_FACTUAL_ANSWER_QUALITY；不是缓存错配率。缓存来源匹配 UNKNOWN_NO_NATIVE_SELECTED_POINT_BINDING；真实生成模型性能 NOT_RUN。原 5289/290 失败记录完整保留。

恢复：现 checkout 原始 WIP 全部保留，source-seal/receipt.json 1430 文件来源；bin SHA 3a05ad8e10d4e9f3867066ac8cc242d8ea350f8a0af08ff3e3a06a37a9268bad。使用本轮 P01_B 配置及冻结 runtime/协议复现，必须先核唯一 owner 和全局锁；不 reset/clean/覆盖，不换 branch/worktree/model。

本轮合计 24 窗、34064 请求、HTTP/完整性错误 0、NEW 误复用 0；两个 campaign 分开计量，不合并两种对照的分位数。feature 额外 6100 REPEAT/95 HIT-L3 同样事实质量 FAIL。当前整体任务未完成，下一轮 C64-R002 先测 coalesce 单开关。
