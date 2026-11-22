# 独立计费审查（未激活）

结论：这次Qdrant-only固定功能验收可在现有计费节点使用250秒，条件是**整个程序含首次启动、一次固定重启、验证及最终cleanup均纳入240秒总outer**，在首次activation前同一append-only账本节点预扣250，失败保留全额且不重试。无需修改bench.event/charged或旧性能臂规则。

已有phase_log_functional_probe_v2.py:27、383–386明确使用250并在start_dependencies前写LOAD_CHARGED_BEFORE_ACTIVATION；bench.py:55–58、94–100只追加事件并累加charged_seconds，没有全局1300最低额。相反，lifecycle.py:6–10的1300对应600秒性能臂的1290秒完整生命周期，不能把这类性能臂改价为250。

关键差异：旧functional程序的240是native outer，另列auxiliary_wall_forecast2000（phase_log_functional_probe_v2.py:287、405–406）。旧程序不是“所有setup/cleanup已在240内”的证明。新验收必须真正把全部wall和cleanup收进240；若实际实现仍排除aux wall或无法支持这个有限程序，应在首次激活前选1300并重做准入，不能开始后无声延时或改价。该条件由root对实际验收程序定稿，本审查不执行它。

本次账本只读核对：累计62862/86400，保护14640，C64预留1000，未预留7898。250验收后分别为63112/7648，再预扣5200 ABBA后为68312/2448；若选1300验收，则64162/6598，再ABBA后69362/1398。以上均是条件算例，不是实际新增扣账；独立账本SHA、源证据SHA见JSON。旧A1失败的1300不退，不改写旧失败。

本轮审查未启动进程、未发HTTP、未运行诊断、未预约或修改账本。user诊断上限1300不代表可循环做多个250程序；本授权只是一套预先冻结的固定程序，含一次固定restart。
