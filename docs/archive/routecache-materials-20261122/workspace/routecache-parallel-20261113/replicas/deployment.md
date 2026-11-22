# 同机双实例分库部署

本模块保留独占集合门，不提供共享集合或多主机租约。需 Python 3.12+ 与 httpx，以及已验证的网关/完整配置和 Qdrant、embedding、reranker 等依赖。

```powershell
python -B partition_deploy.py prepare --base-config FULL_CONFIG.json --binary GATEWAY.exe --qdrant http://127.0.0.1:6333 --collection-prefix fresh_generation --output deployment.json
python -B partition_deploy.py validate deployment.json
python -B partition_deploy.py run --manifest deployment.json --registry local-input/registry.db --output run01 --stop-file run01.stop
```

完整配置必须已经启用 enforce、eviction 和 explicit exclusive_collection。prepare 保留参数，只替换端口、集合和 owner，不把试验参数当生产配置。预先创建两个向量维度匹配的空集合。manifest 两个端口是独立业务入口；在两个实例 `/readyz` 以及 `/debug/cache` 中 lifecycle/stage1 都 ready 后接流量。

所有协作部署必须使用同一个位于本机可靠磁盘的绝对注册库路径，并对同一个Qdrant服务始终使用同一个规范origin；不能用DNS/地址别名另建身份，不能重建、复制或移除注册库来重启隔离集合。SQLite BEGIN IMMEDIATE 原子预留两个集合，竞争失败者不启动进程。该约束不能阻止其它机器、裸二进制、Qdrant管理员或使用其它注册库/地址别名的进程，部署访问隔离仍由操作者负责。

创建 stop-file 请求停止，检查输出目录 CLOSED.json。只有 exit0、worker_joined、pending0、active0、无强制取消、耗时≤8000ms 才记 CLEAN 并允许同集合再次启动。

A 异常时 B 继续服务，A 原集合保持 QUARANTINED。监管进程崩溃后原集合可能停在 RESERVED，也禁止复用。接管时以旧 manifest 为本，保留 B，给 A 更换全新 collection/owner/端口，创建新空集合，再运行：

```powershell
python -B partition_deploy.py run --manifest takeover.json --instance-index 0 --registry local-input/registry.db --output takeover01 --stop-file takeover01.stop
```

新 A 就绪后切换其入口流量。旧进程及延迟 RPC 仍指向旧集合；新实例冷启动回源学习。这是集合隔离接管，不能当同集合热接管或存储级 fencing。旧集合不被本工具删除。

回退时先用 stop-file 停止当前模块管理的实例并核对 CLOSED，再以封存网关和经验证完整配置关闭 eviction/query_memo，选择新集合部署；或只在已证明 CLEAN 的集合重启旧配置。测试入口：`python -B -m unittest -v test_partition_deploy`。
