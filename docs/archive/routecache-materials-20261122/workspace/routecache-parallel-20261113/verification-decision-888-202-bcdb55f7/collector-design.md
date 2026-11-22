# 新collector契约审阅设计（未实现、未运行、未采用）

本次read-window-01仍为`READ_WINDOW_FAIL_RETAINED`。旧政策及18个reparse错误、两项absence父见证失败不变。这里提出新版本契约，不修改旧wrapper、原101封存包、33根文件或窗口原件；不申请原样复扫，不运行targeted probe。

## 已有证据能支持到哪里

18项均能关联到旧R12挂载计划和保护manifest；较早POINT可核对同一旧VHD的fileID/EOF/footer。但实际窗口只捕获C盘namespace中的重解析对象，未捕获其reparse target、fresh target GUID/serial、target-to-backing关系、目标权限或子树遍历。E盘backing文件与C盘namespace link对象是两个不同身份。旧manifest及其allocation数不代表当前对象计数。

现有记录可以同时容纳“旧对象仍指旧卷”“重解析数据已不同”“目标当前不可达”等未区分情况；本次没有target数据来选择其一。provider较早未列出旧GUID不能补齐21:00窗口的实际关系，更不能证明detach。因而已知路径只进入候选关联表，绝不自动放行。

两个probe前后共享Temp父的identity相同，directory_stamp不同。这同样兼容其他名称写入、probe曾短暂出现后消失等不同情况；没有名称级事件/错误码/写入者记录，不能选定原因。

## 保持完整计数的最小闭环

1. **身份和授权先闭合。** 新collector版本、依赖、计量单位、精确根、候选挂载、absence版本、输出/时限、执行成员与实际owning决定必须共同封存。只认实际授权原件和可信外部SHA。旧R12 manifest可提供期待身份；不能自行把旧权限、目录ACL、预留票或旧已消费资源票升级为新授权。读取需额外权限时明确列出权限，不能自提权、修改ACL或退回不受限账户。
2. **重解析对象仍先拒绝。** 默认不跟随。记录同一对象handle的identity/type/raw tag及有界原始reparse数据；不支持/未知/损坏类型一律使完整计数失败。不得凭路径匹配消除本次错误。
3. **已知mount必须成为当前有证据的typed边。** 对18个候选逐项要求：namespace对象及祖先锚定；当前target与授权对象集合；fresh volume GUID/serial/geometry；实际volume-to-backing API关系；host backing同handle fileID/EOF/allocation/footer；当前主体SID、实际读取权限与owning原件。所有来源记录各自时点及前后漂移检查。旧`api_physical_path`、旧GUID或仅canonical字符串均不能代替该关系。闭环未成则整个对应子树为UNKNOWN/NOT_ENUMERATED，不能跳过。
4. **图遍历和完整性分开记。** namespace边表保留每条实际路径、parent/link身份、target身份、准入理由和覆盖状态；物理对象表按(volume identity,完整fileID)去重。正在展开的ancestor/target集合发现环路即拒绝；重复target只有在当前身份及全部别名锚定证据一致时可复用同一次实际枚举，仍给每条namespace边登记coverage与别名。越出批准根/typed目标集合、身份变化、root增减、读失败、未支持对象均使complete=false。不能以字符串canonical路径相等代替对象/环路判断。
5. **实数来自实际完整读取。** 主机常规文件保持已核对象来源的logical/allocated计数和去重；文件计数必须明确来自同一已核directory record或同一handle，不能把两个不同时刻的path stat与allocation拼在一起。内层namespace如属声明范围，须当前实际枚举或记录明确未完成；bitmap须来自当前正确卷及完整有界receipt，partial/拼接/历史数不能补全。无模拟数、平均值、旧allocation、空字典填充；超时或任何未知均保留null和partial，不输出合格总量。
6. **去重单位必须获准。** 提议采用“host backing物理计量为主、namespace单列”的版本，待owning决定；这不是既成批准。普通host文件按(volume,fileID)去重，host_stock=`max(sum(unique host EOF), sum(unique host allocated))`。VHD backing只作为一个host物理单位计一次，包含其实际EOF/分配，不把内层namespace EOF/bitmap再加进同一host总量。内层实际计数独立报告；每个内层对象显式标记`included_via_container`关系及container identity。相同target的多个alias不重复加物理数，也不删除namespace记录。若实际计量决定按卷已用空间或跨盘物理单位另计，必须给出完整、互斥的资源计量单位分区和精确公式，不能与host backing混加。映射不唯一/物理重叠未知则accounting_unit_unknown，不能声称完整总量。资源字节计量不等于原币费用或秒配额。
7. **container计数不免除范围完整性。** 即使host backing可准确收费，当前namespace目标未核、子树未枚举或权限失败仍不能把本范围complete改为true。不能沿用过去container substitution来悄悄丢掉本次声明的namespace范围；任何改变须明确新scope/计量协议及独立决定。
8. **时限/输出/失败策略保留。** 仍以一次、不重试、明确scanner截止与同一总窗口、原始有界错误、真实child/reader退出作为候选框架；45/55/60秒和64MiB/68714496B包络只是现有参数，不证明增加目标核验/内层遍历后仍能满足。实现后先离线验证闭环拒绝分支和计数守恒，再由实际owning决定冻结新版预算/命令/SHA；本设计不生成新机器票。

当前映射无法闭合或目标不可达时保留FAIL/UNKNOWN；不能为取得计数自行重新attach、建卷、挂载、修ACL或切换令牌。任何这类新动作都需要另外具体决定，不在本方案的只读观察范围内。

## 精确子项absence的新协议边界

旧协议比较整个最近已存父的完整witness。本次父stamp变化，旧协议FAIL成立；不能把identity未变当作旧政策通过。

若拥有者选择新协议，必须另立版本：沿已锚定祖先链定位**第一个缺失组件**，以该父的稳定handle和精确组件名完成非跟随名称查询，保留实际缺失返回码/原始结果/flags/时点。ACCESS_DENIED、sharing/timeout、reparse祖先、解析歧义或其他失败都不是缺失。须明确大小写、路径组件、首次缺失祖先与完整目标的关系；不能把父枚举未命中、共享父stamp变化或更上层path_exists=false直接当作这个证明。

前后各一次精确子项缺失，只证明这两个观察点。保留`parent_changed`，允许新协议把“无关名称的父变化”和“已观察目标变化”分别报告，但任何忽略父stamp对最终判定的影响必须写成新契约、获准并经过新证据；不能追认read-window-01。想证明全窗口持续缺失/零增长，还需完整事件覆盖/日志未丢失与身份连续性，或实际强制边界/静止机制；现有记录没有这些。冻结增长、持续资源上界、正式前中资源门及新quota仍为独立条件。

## 最小缺项与下一决定

目前只交**一个离线协议决定**：是否采用本设计的typed已知mount闭环、host backing主计量+namespace单列和精确子项点值absence语义，作为下一份可实现/可审契约；或给出一份完整替换。精确版本/hash、根与候选18项在`COLLECTOR-CONTRACT.proposed.json`和`NEXT-DECISION.json`。这不是上机申请，也不是批准声明。

既有证据缺少的不可推导原件逐一列在NEXT-DECISION：fresh reparse target/tag、target GUID/serial/实际backing与当前权限、名称级缺失结果及其时点、完整当前namespace/物理计数。只有协议决定和离线实现证明“某项新观测是完成该契约必需且无现有原件可替代”后，才整理一次与新代码/对象/权限/单位/时限绑定的合并实测申请。本轮没有准备可执行测量命令、没有运行新collector，也没有申请第二票。
