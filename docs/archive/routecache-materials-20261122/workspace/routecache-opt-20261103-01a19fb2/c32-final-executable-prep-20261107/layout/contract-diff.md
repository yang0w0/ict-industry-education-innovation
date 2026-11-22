# 相对旧两卷建议的具体差异

原`c32-final-resource-review-20261106/CONTRACT-DIFF.md`保持原字节；本文件只补齐同一完整布局，不把旧FAIL改为PASS。

| 条款 | 旧建议 | 本次完整布局 |
|---|---|---|
| 执行范围 | 只列专项data255MiB/report31MiB两卷；后续六臂/C64增长未封存 | 唯一专项+独立6个C32臂（3D3G）+独立2个C64臂，共9phase/18份固定VHD，逐卷规格在volume-plan.json |
| 保留策略 | 后续各臂是否复用未具体化 | 每phase新文件、新卷身份、新挂载目录；所有失败/未完成backing保留，卸载不免库存；不拿清理回收作为后续组空间来源 |
| 专项容量 | data联合256MiB，report32MiB，HTTP64MiB为data内子门 | 保持；新fixed backing实际maxEOF/allocation须分别≤256/32MiB，virtual255/31是预留footer的参数 |
| formal容量 | 原combined768MiB早停门、1GiB硬门 | 保持；拟议C32 D318MiB/G638MiB +footer低于768；C64 D158/G318MiB+footer也低于768。formal report63/127/31不是提高专项report32门；仅专项有原独立32门，本次未将其放宽 |
| 未来增长 | 286MiB仅两卷估计、six-arm forecast=null | 18盘EOF3806340096、条件性allocation3806404608；加原112+64MiB，frozen_future_growth_bytes=3990953984，knowledge明确为条件性物理预留而非测得需求 |
| 768MiB的意义 | 容易被误用为6倍输出上界 | 仅作不变守门；本次固定文件格式和尺寸生成宿主规划界，未以早停门推断需求或保证完成 |
| 源码/副本/控制材料 | 新source ZIP、B24副本在旧stock后，未计入两卷估计 | 同句柄定向测量；source ZIP/B24/新增日志加入基数，旧clean copy不双加；新prep与失败fixture在原audit112内；metadata8MiB是finish64内子门 |
| 终态 | 每卷1MiB余量但没有具体格式 | 最多4×256KiB固定预分配槽，先payload后提交length+SHA，无append/覆盖/删除；partial与损坏拒绝且原字节保留；真实allocation未测 |
| 格式/元数据 | 只估计footer和簇round-up | MBR单分区offset1MiB、NTFS4096；内层NTFS元数据和终态都减少业务可用空间，已在virtual内，不重复加；外层host metadata沿用原文件计量定义并保留32GiB磁盘门 |
| 证明层 | 潜在把bitmap当前值、内层logical和连续界混在一起 | inner logical=UNKNOWN；bitmap allocated=一个时点；fixed-device continuous physical bound=以实际设备身份不变/不扩容/写入无逃逸为条件，当前NOT_VERIFIED |
| 路径/缓存 | 设置TEMP可能被理解为沙箱 | 每个DB/temp/cache/native output/trace/log/report路径与env需显式validator绑定；库默认缓存、KnownFolder/WER和未知写入路径不能排除则拒绝，不推断重定向即无逃逸 |
| 总量裁决 | 两卷数值能放入旧24GiB余量 | 统一按旧stock gate加GROWTH逐行保守增长，计划26888025008，原门25769803776，严格小于门需减少1118221233字节（差值+1），明确NO_GO_SPACE；不自动缩容/归档/清缓存/升门 |
| 完整预算 | 旧8050/2202只覆盖250秒独立Qdrant专项下界 | 最终绑定plans/budget.json默认B：provision230+专项605+C327800=未预留8635；拟转拨2787，保护余额拟11853；另C641000，全新增9635、累计74547。转拨未授权/未记账；旧口径保留draft01 |
| 内存门来源 | 旧算术评估runtime误写8589934592 | owning C32 plan原值stable14495514624/30秒、start12884901888、runtime8053063680；按SHA绑定，不更门，不覆盖旧评估 |

该差分不授权建卷或发压。用户仍需针对完整空间方案、保护预算拟转拨2787秒及管理员准备条件作明确决定；旧源包、测试失败、真实专项FAIL、性能未验证和未部署状态保持。

Final prearm revision: diagnostic605=parallel prearm45+original560; all eight native prearms are inside their original startup180. Prior2742 proposal is superseded, not executed. See ../plans/budget.json and ../OPERATIONS.md. Historical FREEZE v2 remains retained; FINAL-BINDING.json binds the current revision.

## r2明确纠正及本组提案

旧继承采集器是跨roots物理ID去重后max(sum(logical),sum(allocated))，不是sum逐file max；原采集代码不改。容器取代内层文件仍属method change，inner logical=UNKNOWN，旧FAIL/partial不改判。规划逐row保守求和仍是规划，不冒充旧实测算法。

财务已由financial_provider同步提供本阶段reserve/charge/atomic proof，实际用户回复及带外SHA缺一即拒；真实账本本轮未写。总量默认仍24GiB，已实现且离线验证26GiB的明确授权条件分支，本轮未激活；本组提案、来源及增长复算见revision-20261107-finance-quota对应材料。原32GiB hard/磁盘余量/单臂/RAM/业务和性能门均不变。
