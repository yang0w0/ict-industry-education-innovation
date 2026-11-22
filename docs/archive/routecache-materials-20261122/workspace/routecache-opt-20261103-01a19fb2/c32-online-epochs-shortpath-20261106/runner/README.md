# 短物理路径四臂运行器

复用旧冻结运行器与observer；旧execution和失败A1不修改。源码453项、P/online正常二进制、Mock、缓存、输入、裁决v2保持原身份；复用race证据。

`../paths.py`生成正式物理`experiment/ep32/a01..a04/c032/nt/dependencies`和诊断`experiment/eq32/d01/c032/nt/dependencies`。映射见`../physical-path-manifest.json`及plan.paths。正式顺序A1/B1/B2/A2全G，batch=`batches/c032-gateway`。protocol兼容字段为kind/arm_kind、arm_label、configuration、arm_index、data_root、runtime.gateway/runtime.mock。

共享`qdrant_config`保持原参数，只生成三项物理路径；`verify_qdrant_config`精确比较整份配置；`write_qdrant_config`由正式adapter和诊断共同写入、重读、校验实际YAML。正式adapter在Qdrant spawn前先比较原NativeStack实际配置，再调用共享写入函数处理实际`--config-path`文件，保存shared-qdrant-config-binding.json。三路径及所有非路径参数均核验，不依赖展示模板。

路径回归采用已成功l32fx实际最深payload_index路径和源码推导的固定宽度atomic temporary后缀。4正式目录及诊断目录50项均短1个UTF-16单位，含NUL均不超过260。这针对冻结相同命名，不声称任意未来Qdrant文件名的通用上界。真实单次Qdrant验收仍是正式组前置门。

observer仅一处字节替换TASK_BASE为物理ep32，caps和全部worker/processor身份与收尾不变。原13 unique roots加candidate共14；底层2个zero-unique alias保留，物理去重规则不变。自有归档仅允许ep32四臂、六角色关闭及stop前双节点排空；source超过49,152,000字节原样保留，不预支未来压缩。

保留C32/workers4/processors2/issue600/grace120/cap48000、4条真实初始化、Mock120/8和240/16、原稳定/启动前/运行资源门及全部原生验收。A保留两层旧固定P比较；B仅替换这两层旧hash比较，gateway spawn前验证完整实际normalized YAML与binary SHA；唯一B配置差额仍为mode/maximum_cells/samples_per_cell三项。

## 离线CLI

使用原AIPerf venv Python，PYTHONUTF8=1，传-B。

- `python runner/test_paths.py`：纯路径检查，不创建物理诊断目录。
- `python runner/test_offline.py`：真实retained类、YAML、Read1Capture四初始化装配；Popen、socket bind和网络禁止。覆盖完整配置与Qdrant路径/端口篡改、CLI漂移、预算顺序、失败释放未花预留及自有小文件归档。只创建并清理runner下私有synthetic fixture；真实服务/端口/RPC/账本修改均0。
- `python runner/run.py prepare`：首次创建ep32四protocol、映射和plan；已有目录拒绝重做。
- `python runner/run.py freeze`：仅admission/reservation/dispatch/result均不存在时保留旧plan并固定最终readiness及依赖。
- `python runner/run.py verify`：核对plan依赖、二进制、shared paths、14 unique roots、4protocol和CLI。

## 实际执行

先一次真实Qdrant功能诊断，整个生命周期上限240秒、预扣250秒；只有PASS并清理完成，root才做fresh完整库存和稳定资源门。旧失败A1的1300秒不退。新正式组初始累计必须63112，保护14640、C64预留1000不变。单臂1290秒生命周期（180启动+780原生+330清理），仍计费1300；组纸面预留5200与实际计费分开，全成功累计68312，未预留2448。

root最终GO后执行`run.py admit`，再成功才依次`run.py run 1..4`。admit要求本suite receipt scope v2_shortpath、当前plan SHA、group2924431086、charged_before63112、root frozen_artifacts全部一致，在原dispatch_guard下仅建立唯一纸面预留。每臂先原30秒13.5GiB稳定门和完整资源门，再预扣1300才启动。失败terminal关闭组释放未花余额，不重试不跳臂。`run.py close`只释放纸面预留，不退已扣费、不操作服务。

组投影2924431086字节含192MiB报告和原归档临时副本；active A602694885/B734273849/B734273849/A602694885，remaining forecast2924431086/2321736201/1587462352/853188503。诊断全部实际保留物进入正式fresh库存；离线路径PASS或旧准入不替代新GO。
