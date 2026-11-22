# 离线诊断交付

CHANGED

- 独立目录交付边界表、最小追踪差分、固定零业务 parent/helper、专用一次性财务入口、实际回复记录器及冻结 SHA；原启动器、两组失败、B24 和 WIP 保留。
- [审阅入口](review.md)；机器回执索引（原始记录路径 `workspace/routecache-opt-20261103-01a19fb2/c32-final-restart-prep-20261107/runs/launch-diagnosis-20261107/READY-FOR-DECISION.json`）。

VALIDATION

- 追踪 12 项、探针 12 项、临时财务 6 项通过；组合复核 2 个已有用例。默认 dry、模板／旧批准拒绝、完整源码保全核验通过。
- 真实账本不变；本轮 RunAs／建卷／转拨／压测均为 0。既有工程验收复用，不重跑。

DONE

- 启动链最后直接进度为 PROVISION_SINGLE_RUNAS_REQUEST；Thread.start 返回仅由封存控制流推断。launch target、CoInitializeEx、ShellExecuteExW 进入／返回均 UNKNOWN。
- 普通入口 exit=1 已证实；原精确迟到 helper 当前于卷 API 前拒绝已证实；历史管理员进程启动／退出／取消 UNKNOWN。
- 唯一待决：后续单次固定零业务探针 RunAs，加未预留 60 秒费用（8405→8345），转拨 0，不建卷；计划 SHA 为 dbe813f11e8ec30c158abfd9fa2686f0bae9c2f249d113cfbf9e3faf2387794c。本轮不执行，原两次建卷批准不可复用。
