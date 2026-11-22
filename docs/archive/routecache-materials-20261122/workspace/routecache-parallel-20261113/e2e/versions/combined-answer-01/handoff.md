# 当前组合 E2E 私有版本

阶段：缓存侧两项M16已正式摄入并完成离线四例；最终881文件源码已冻结，只待明确排他窗口。原生E2E NOT_RUN。

- 基线SOURCE ZIP SHA256：603362b119fc5b620e40009c4c5f5d0f35242573eafa22fe6107e82a6f0b66e4，881项全部逐字节核对。
- Gateway SHA256：909d475b76a16017fd8ac45b65b715c80f8d78bb05a721f6c307bcd93fd2f3d0。Mock SHA256：0d31b83b006b2830c8631bc0b60654cec58813d03de655ce23cbaacc59309490。
- BUILD497项Go/go.mod/go.sum图与本副本一致，全部Go测试/构建/结构成功收据复用；RACE495个Go文件图匹配，范围为原窄race正则，不声称全量race。收据见evidence/integration-build.json、integration-race.json。
- 最终source map文件SHA：6cfc849e6e902674c7a582f6e1abf49987c5e7e83240ffcc8e4ecffb7b0f4285。最终inputs/tested-source.zip SHA：912c065cd42289fd6c11b08a363dc2b8b2ec632b08fb633db4368e820939a5cd，881文件全部回读校验；原881基线ZIP仍单独保留。
- SDK1357文件/17包再次逐文件及实际import路径/版本核对，SDK-VERIFIED.json；独立包副本，无共享环境安装。
- FUNCTIONAL-COMPATIBILITY.json证明原始run-all、P2/P4/SDK脚本、开发配置与模块依赖字节保持；完整夹具保持可信loopback代理、普通/管理员身份隔离、Mock metrics model=mock，运行时只改本线listen。

旧c9e版本、旧私有P1修正、历史v6/v7失败原件仍保留在E2E父目录及evidence/version-intake-02/prior-status。实际摄入的是缓存handoff/m16-adaptive-probe-v8-01，EXPORT/原两文件ZIP/patch/PARSE及本线INTAKE见evidence/m16；只改两项M16，全部497 Go/模块字节不变。evidence/probe-offline保存本封存脚本四例：A/B迁移两正例exit0，不迁移/混入HIT两负例exit1；只验证离线判据，未执行原生服务。

## 复算与入口

以CPython3.12 Windows64调用本目录gate.py verify --python <绝对解释器路径>。已执行本目录adopt_m16.py --delivery <缓存m16-adaptive-probe-v8-01目录>，核对EXPORT/两文件ZIP/PARSE/patch、603362父包与两个before前置字节，并保留after原字节；stage与最终source map已冻结，gate.py freeze已回读每一源码字节。备用adopt_probe.py仅适用完整QUALIFIED/EXPORT格式，本批没有使用它。

Go模块缓存按../../runtime/modcache解析，仅属于本E2E线；复制整个E2E目录即可迁移，或把经验证的同依赖缓存复制进相同相对布局。GOCACHE/TEMP/SDK均为本版本私有目录。

最终run入口：gate.py run --python <Python绝对路径> --go <Go1.27.4绝对路径> --grant <本版本有效授权JSON> --cache-window <缓存window绝对路径> --routing-window <路由window绝对路径>，另以--peer-window逐个加入其他登记专线window。原始run-all不加IncludeBenchmark；复用真实窄race收据，CGO0的run-all降级如实记录。

## 下一动作（可复制）

请核对SOURCE-FROZEN/BINDING/evidence/m16，实际两项M16已摄入；最终881源码、909d二进制和497项Go/模块图已经冻结。路由四臂真实清场、缓存单实例专项与已排先行任务结束后，为本线唯一一次新组合run-all签发精确版本排他交接。启动前核对各状态、实际进程与端口；退出保存四服务PID/正常关闭、run-all逐套件和退出码、完整配置SHA、端口与运行后字节复核。此前准备不是启动授权，L3生命周期/独立留出/双实例/性能与正式准入继续归原专线。


2026-11-13新增可复验功能/配置/关闭判定表：GATES.md与GATES.json；通过gate_table.py复算实际二进制/源码ZIP仅两项M16差异、497 Go图、完整配置SHA和断言call sites。当前新组合所有原生门NOT_RUN。入口将根目录与版本窗口同步，保持整批所有权，实际资源句柄完全终结才释放。


更新：缓存负责人明确暂不运行881/909d；本版本RUN-ELIGIBILITY已设SUPERSEDED_DO_NOT_RUN，入口拒绝旧票。等待v9三文件修复的确切新组合source/binary/BUILD/RACE后另建私有版本，旧包和判定表保留为未实跑准备证据。v9三个前置文件SHA与909d基线逐项相符；不能把新Go拷到旧909d二进制上冒称已绑定。见根NEXT-INTAKE-PLAN.json。
