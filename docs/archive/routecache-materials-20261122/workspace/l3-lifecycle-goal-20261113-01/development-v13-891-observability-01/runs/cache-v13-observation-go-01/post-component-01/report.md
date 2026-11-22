# 定向 Go 组件结果

18 个指定顶层、63 个实际叶全部通过，16 个新增必达叶均实际执行；0 fail、0 skip。测试命令和新网关构建各执行一次，exit 0，未重试、改源或扩测。新 gateway SHA256：3b0c65ec2d657c715fc9382ab0689b2b198d187183201e968b58d193e0f8ef6e。

原 run 会话97020实际exit0；独立 finalize 同步会话实际exit0。原actor PID52300已不存在，Job0、保留创建根HANDLE终态、无强杀；完整归还写入于入口起232.562秒，600秒内。原始 RESULT/WINDOW-RETURN 内 pending 字段保留，与 EXEC-SESSION-RESULTS.json / EXIT-AND-RETURN-OBSERVATION.json 的外部会话观测并列；总登记与实票未由执行者改写或消费。

737个Job进程中415有OBSERVED创建身份、322 UNKNOWN；其中276有可用psutil创建时刻且已逐一核实原身份不存活，139个已观测身份只有其他原始身份信息、无psutil创建时刻。另保留1条无法关联创建token的raw Job exit事件。未知未补齐，不能声称737个进程都逐个复核；Job0和实际根HANDLE终态是独立的排空证据。Go httptest实际使用的3个被观测监听端口，归还后只读查询均无LISTEN。

Job aggregate private commit峰值1308606464字节；采样树RSS峰值1305354240字节；actor采样RSS峰值36458496字节；新增磁盘731239523字节。RSS为采样，Job limit是private commit，二者不混写。测试92.525秒、构建83.504秒；controller至close的CPU139.891秒独立于Job CPU记录，不折算业务请求开销。

41包文件、893源与实票申请/控制器均保持冻结SHA。只在本运行目录追加实际结果和同构建开关准备：DIAGNOSTIC-SAME-BUILD-CFG-PREPARED.json及byte-identical G0配置，所有未来臂固定同一真实新二进制/CFG，仅环境开关OFF/ON/ON/OFF。该准备尚无新票与资格，不可执行。M11 handler最终采用缓存与lookup返回需独立观测，未纳入本轮。

本结果仅为M8定向组件测试及新网关构建。未跑全Go/vet/race、新源完整public、M11实际handler全链、gateway/mock/BGE/Qdrant/AIPerf服务、native/benchmark或真实模型；没有新TTFT/命中率/吞吐收益。不得继承旧891资格或宣称参数最优、正式D/G40%/30%与原Goal完成。全部后续执行仍经缓存组长合并报总协调签票。
