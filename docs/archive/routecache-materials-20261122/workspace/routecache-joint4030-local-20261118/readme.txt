RouteCache 40/30 本地候选包 — 2026-11-18

状态：本地实现和功能验证完成；服务器保持关闭。未部署，未获得新一轮真实 C64 性能结果，40/30 尚未达标验证。

改动：独立采集现代 vLLM 的 request_time_per_output_token_seconds 请求级 TPOT；不混用 ITL、旧版 TPOT 指标或缓存交付耗时。计数器重启、无效值、旧样本及负载不相近的样本不参与选择。联合策略默认 off，提供 shadow/enforce；候选只有在首 token 预测不增加且请求 TPOT 至少改善 5% 时获得优先。该规则不承诺实际 P99 不回退，必须以实测验证。

容量：四节点仍各按原生 --max-num-seqs=32 准入，无额外总并发限额；上下文 32768、batch 8192。32+0、24+8、16+16 仅是共享 GPU 干扰标定的请求分布，不修改节点容量或生产路由。标定由多个原生 AIPerf 进程发起，存在启动偏差，只用于诊断，不作为正式 C64 达标证据。

本地验证：go test ./...、go build ./...、相关模块 go vet、structurecheck、配置检查、8 次 HTTP/SSE 链路检查，以及验收脚本单测通过。Linux amd64/CGO=0 候选已构建。race 未通过验证（本机 MinGW CRT 链接环境问题）；run-all.ps1 未执行（8080 被其他服务占用），使用独立随机端口 HTTP 检查，未停止其他服务。

开机后的执行顺序：
1. 先恢复原服务，核对 4 个 vLLM、网关、embedding、reranker、Qdrant 健康与模型配置；不能从历史 PID 推定当前状态。预检不符即停止，不自动变更引擎配置。
2. 解包至服务器的独立目录，使用现有 local-input/python。
3. python verify_package.py
4. python run_joint4030.py（只显示计划，不连接服务）
5. python run_joint4030.py --execute --phase calibration --deployment-root local-input/routecache-two-per-gpu-20261117
6. 只检查 diag-*/summary.json 汇总，根据标定决定是否需要下一版。当前候选没有硬编码共享 GPU 固定惩罚，也未把区间末负载当作因果服务曲线。
7. python run_joint4030.py --execute --phase comparison --deployment-root local-input/routecache-two-per-gpu-20261117
8. 查看 target4030-summary.json 与 comparison-summary.json；每个 G 都有自己的 D，先 shadow，再交替顺序测 baseline/enforce，各重复三次。全部只测 C64，60 秒发起窗口，保留开场突发、失败和排空时间。基线与候选串行，不能称为同时配对实验。
9. 只有全部门槛通过后才执行：ROUTECACHE_DEPLOY_ROOT=local-input/routecache-two-per-gpu-20261117 python deploy_candidate.py

40/30 口径：相同输入和引擎下，网关 TTFT P99 <= 直连的 60%，回源平均交付 TPOT <= 直连的 70%；回源 TPOT P99、RPS 不变差；零传输失败、完整记录和有效计量；64/64 种子正确、无新题误复用、无缓存错答；三轮 enforce 全部满足。另要求新信号实际支持并改变过选择，防止策略未生效却误记为优化收益。缓存全交付 TPOT 另报，不用于满足回源目标。模型算术错答单列，性能通过不等于业务正确性完全验收。

生产部署前重新计算门槛，并核对二进制、配置、引擎身份；隔离端口先做真实 smoke，成功后备份并原子替换。启动失败自动回滚。部署完成后的手动回滚命令：python rollback_candidate.py。回滚只操作本次部署的精确 PID/创建时间及匹配哈希的文件，要求请求先排空。backup/、private-process-environment.json 只保留在服务器，不下载或打包。

来源：source-delta.tar.gz 为基于 c4858c06f9aac3a03acd4326d6a4a4798a96408f 的当前改动文件覆盖包，包含此前已存在的 V1 改动，不代表这些改动全是本轮新增。tracked-changes.patch 用于审阅；新增文件以 source-manifest.json 和 source/ 内完整内容为准。原服务器 V1 二进制 SHA256 固定在 build-receipt.json，开机后核对，不用本地新编译的基线冒充它。

原始请求可由程序审计留证，本轮人工分析只读取汇总统计。
