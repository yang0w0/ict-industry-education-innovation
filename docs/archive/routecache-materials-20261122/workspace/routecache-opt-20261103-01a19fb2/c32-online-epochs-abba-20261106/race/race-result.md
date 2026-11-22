# Windows race 补验：PASS

候选原453项源码与正常网关二进制均保持冻结身份。真实Windows/amd64、CGO_ENABLED=1下执行`-race`，候选M7定向测试通过，未报告DATA RACE；没有修改候选代码、生产网关、已安装编译器或全局环境，没有启动性能负载、没有新增压测计费。

## 环境根因与隔离修复

原最小race程序同样在进入测试前以`0xc0000139`失败。PE导入检查与真实GetProcAddress逐符号检查直接证实：`WaitOnAddress/WakeByAddressSingle/WakeByAddressAll`被现有MinGW import archive绑定到kernel32.dll，而本机该DLL不导出这些符号；官方API-set以及KernelBase均可解析。原安装的GCC8.1包报告MinGW runtime v6；Go官方说明Windows race要求较新的MinGW runtime（>=v8），故GCC主版本8.1不能当作runtime满足要求的证据。[Go race文档](https://go.dev/doc/articles/race_detector)

只在本race目录复制1,258,942字节原`libkernel32.a`，删除上述三个旧archive members，用原dlltool为三个函数生成指向`api-ms-win-core-synch-l1-2-0.dll`的import stubs并追加；其它archive members不改。child环境仅增加私有`CGO_LDFLAGS=-L...`和`LIBRARY_PATH`，原安装archive的SHA前后相同，没有复制或替换任何系统DLL。Windows官方给出的WaitOnAddress/WakeByAddressSingle所属DLL正是该API-set。[WaitOnAddress](https://learn.microsoft.com/en-us/windows/win32/api/synchapi/nf-synchapi-waitonaddress)、[WakeByAddressSingle](https://learn.microsoft.com/en-us/windows/win32/api/synchapi/nf-synchapi-wakebyaddresssingle)

成功程序PE导入只把三个同步函数迁到API-set，导入符号全部可解析。初次额外尝试强制external linker产生WinError193，未作为成功结果；保留该产物和build回执，随后沿用Go默认internal linker完成有效验证。不把此私有修复包装成MinGW完整升级或其它Windows兼容性保证。

## 检测器确实运行

- 相同最小instrumented binary的同步/atomic clean control：退出0，PASS。
- 故意让8个goroutine无锁写同一变量：退出1，明确输出`WARNING: DATA RACE`、读写位置、goroutine创建栈及`race detected during execution of test`。这是预期失败的negative control，不混入候选测试分母。
- 正式命令：`go test -race -mod=readonly -p=2 -parallel=4 -run 'DecodeGuard|OnlineEpoch' -count=1 -v -timeout=120s ./internal/routing`；完整参数、child环境、PID/create_time、退出码和SHA见`candidate-fixed-internal-race.json`。

正式候选覆盖现有单次guard改派/原子reserve/CommitRegistered/取消与Finish、并发1024真实生命周期、半交接快照保护，以及online active/builder、fit/cal封存版本、600秒更新、10/20/60秒边界、迟到/乱序/未来、容量/ring/ID、并发去重、发布与读取一致性、真实Pick单次预留交接。可选历史回放测试因未传输入环境而SKIP；不把此前历史回放结果宣称为本轮race检测通过。

## 证据、资源与收尾

`race-result.json`核验候选`source-identity.json`的453项输入和正常binary SHA；`evidence-index.json`索引本目录全部输入/产物与SHA。原失败`candidate/validation/race-routing.log`仍为原SHA，未覆盖、未改判旧回执。

所有已记录的最终control和正式Go PID均已退出；更早探针没有捕获PID，不事后补造。`process-check.json`只按本race绝对路径检查存活进程，匹配0，未操作任何其它进程。复用候选已有GOCACHE/GOTMPDIR，没有创建第二份cache；本race目录实测字节数见结果。共享cache增量没有单独起始快照，明确UNKNOWN，不能把缓存命中当作没有新增磁盘字节。

复现：依次`python prepare_import_fix.py`、`python run_race.py smoke-fixed-internal`、`python run_race.py candidate-fixed-internal`。这些仅构建/执行本地机制测试，不启动网关或AIPerf。

结论仅覆盖本机、该冻结候选和已执行测试的并发路径，不证明所有线程交错下绝无竞态。资源准入另有NO-GO，故本轮到race补验为止，性能进程启动数0、预算新增0。
