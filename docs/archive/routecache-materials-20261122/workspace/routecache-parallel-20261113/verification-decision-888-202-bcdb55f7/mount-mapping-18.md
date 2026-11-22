# 18项旧挂载错误映射

每行均为已确认旧计划关联，不是当前target/GUID/权限合格。完整路径、原始fileID、EOF、footer和JSON索引见MOUNT-MAPPING-18.json。

M=`local-input/20261108`；B=`workspace/routecache-opt-20261103-01a19fb2\c32-final-execution-r12-20261108\disks`。

|行|阶段/类型|原错误索引|旧计划/manifest|M下路径|B下backing|POINT fileID/EOF/footer|当前target/GUID/权限|
|---|---|---:|---|---|---|---|---|
|R01|diag01/data|16|匹配旧R12|diag01\data|diag01-data.vhd|较早点值均匹配|UNKNOWN；子树未遍历|
|R02|diag01/report|17|匹配旧R12|diag01\report|diag01-report.vhd|较早点值均匹配|UNKNOWN；子树未遍历|
|R03|c32-p1-d/data|0|匹配旧R12|c32-p1-d\data|c32-p1-d-data.vhd|较早点值均匹配|UNKNOWN；子树未遍历|
|R04|c32-p1-d/report|1|匹配旧R12|c32-p1-d\report|c32-p1-d-report.vhd|较早点值均匹配|UNKNOWN；子树未遍历|
|R05|c32-p1-g/data|2|匹配旧R12|c32-p1-g\data|c32-p1-g-data.vhd|较早点值均匹配|UNKNOWN；子树未遍历|
|R06|c32-p1-g/report|3|匹配旧R12|c32-p1-g\report|c32-p1-g-report.vhd|较早点值均匹配|UNKNOWN；子树未遍历|
|R07|c32-p2-g/data|6|匹配旧R12|c32-p2-g\data|c32-p2-g-data.vhd|较早点值均匹配|UNKNOWN；子树未遍历|
|R08|c32-p2-g/report|7|匹配旧R12|c32-p2-g\report|c32-p2-g-report.vhd|较早点值均匹配|UNKNOWN；子树未遍历|
|R09|c32-p2-d/data|4|匹配旧R12|c32-p2-d\data|c32-p2-d-data.vhd|较早点值均匹配|UNKNOWN；子树未遍历|
|R10|c32-p2-d/report|5|匹配旧R12|c32-p2-d\report|c32-p2-d-report.vhd|较早点值均匹配|UNKNOWN；子树未遍历|
|R11|c32-p3-d/data|8|匹配旧R12|c32-p3-d\data|c32-p3-d-data.vhd|较早点值均匹配|UNKNOWN；子树未遍历|
|R12|c32-p3-d/report|9|匹配旧R12|c32-p3-d\report|c32-p3-d-report.vhd|较早点值均匹配|UNKNOWN；子树未遍历|
|R13|c32-p3-g/data|10|匹配旧R12|c32-p3-g\data|c32-p3-g-data.vhd|较早点值均匹配|UNKNOWN；子树未遍历|
|R14|c32-p3-g/report|11|匹配旧R12|c32-p3-g\report|c32-p3-g-report.vhd|较早点值均匹配|UNKNOWN；子树未遍历|
|R15|c64-d/data|12|匹配旧R12|c64-d\data|c64-d-data.vhd|较早点值均匹配|UNKNOWN；子树未遍历|
|R16|c64-d/report|13|匹配旧R12|c64-d\report|c64-d-report.vhd|较早点值均匹配|UNKNOWN；子树未遍历|
|R17|c64-g/data|14|匹配旧R12|c64-g\data|c64-g-data.vhd|较早点值均匹配|UNKNOWN；子树未遍历|
|R18|c64-g/report|15|匹配旧R12|c64-g\report|c64-g-report.vhd|较早点值均匹配|UNKNOWN；子树未遍历|

18/18对应旧R12计划（HISTORICAL-VOLUME-PLAN-SOURCES[4]），旧manifest nonce ecd6962d0b13dac97d287eca1341df65；18/18窗口记录只证明重解析对象及拒绝。

POINT为2026-11-13T12:29:58.457937Z（北京时间20:29:58）；provider为12:38:51.2594741Z（20:38:51），均早于21:00:27—21:01:09实际窗口。不能把这些点拼接成同刻闭环。

scanner保留的canonical_path是该reparse对象的路径，未记录其target字节或fresh GUID关联；old namespace C盘对象ID与E盘VHD backing ID是不同对象，不作互相相等断言。

旧manifest中的allocation_bytes/conditional分配数仅历史资料；本次POINT未提供当前allocation，完整当前inner/physical计数仍UNKNOWN。路径已知不构成白名单。
