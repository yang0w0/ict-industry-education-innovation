# 独立 CPU L3 语义缓存资源包

版本 0.2.0；Linux x64，建议 Ubuntu 24.04；需要系统 Python 3.11+、glibc、libstdc++、libgomp（运行库，不需要 Go、开发 SDK 或现场编译）。包携带固定 llama.cpp CPU 程序及共享库、Qdrant、47.9MB embedding 与219MB reranker GGUF。GPU 不作为基础依赖。实际系统兼容性与验收结果以同提交 CI 的 `runtime-dependencies.txt`、回执及原始日志为准。

先从独立可信 CI 工件/管理员取得包 SHA256 和 `resource_manifest_sha256`，校验压缩包，再解压。不要从未经信任的同一压缩包自取摘要后称为外部验证。

```bash
python3 install_resources.py install --source /absolute/extracted/routecache-l3-resources-0.2.0-linux-x64 --destination /opt/routecache-acceptance-l3 --manifest-sha256 EXTERNAL_MANIFEST_SHA256
python3 /opt/routecache-acceptance-l3/l3ctl.py configure --resources /opt/routecache-acceptance-l3 --state-dir /var/lib/routecache-acceptance-l3 --manifest-sha256 EXTERNAL_MANIFEST_SHA256 --base-port 18890
python3 /opt/routecache-acceptance-l3/l3ctl.py start --state-dir /var/lib/routecache-acceptance-l3
python3 /opt/routecache-acceptance-l3/l3ctl.py health --state-dir /var/lib/routecache-acceptance-l3
# 显式模型探测会执行两次真实推理；不要对正式实例执行。
python3 /opt/routecache-acceptance-l3/l3ctl.py probe --state-dir /var/lib/routecache-acceptance-l3
```

控制器只监听所配置的四个回环端口，启动前拒绝端口冲突。collection 与数据目录由实例 UUID 生成；不接管已有服务。`start` 只复用 PID、启动时间、可执行路径及进程组均符合本实例账本且健康的进程；未知或异常实例须先检查并明确停止。`health.json` 逐项列出 Qdrant、embedding、reranker 的缺失原因。仅模型端口健康不等于语义复用验证通过。

`configure` 可显式指定 `--threads`、`--embedding-parallel`、`--reranker-parallel`，均须为正整数，默认分别为 2、1、1。线程数同时传入 llama.cpp 的 `-t` 与 `-tb`，旧实例的 `threads` 字段也会生效；并发槽增加时总 context 同比例增加，保持 embedding 每槽 2048、reranker 每槽 1024，避免因槽数增加而缩短输入。参数保存于 `instance.json`，只在新启动的自有进程生效；改变已有实例配置须先按本实例账本停止，再启动。按实际 CPU 配额及隔离对照选择参数，不能把网关查询名额等同于模型服务并发，也不自动提高网关准入或改变评分阈值。

`--embedding-threads` / `--reranker-threads` 可分别覆盖两种服务的线程数，显式值须为正整数；省略时继承 `--threads`（缺省2）。实例只保存显式覆盖的 `embedding_threads` / `reranker_threads`，因此旧实例不需要迁移，省略覆盖的新实例以后调整 `threads` 仍会对两种服务生效；已有覆盖值不被 `threads` 的变化替换。程序升级保留这些字段。`configure` 仍只创建新实例目录，拒绝覆盖已有实例或热改运行进程。

资源扩展对照候选可在新实例配置时追加 `--embedding-threads 4 --reranker-threads 8 --embedding-parallel 1 --reranker-parallel 1`，分别生成 `-t 4 -tb 4` 和 `-t 8 -tb 8`，两服务保持单槽及原每槽 context。该组合是待测预算，不代表实机性能已通过；须结合容器 CPU 配额和生成服务的实际占用验证。

`gateway-l3-overlay.json` 提供新专用网关所需的依赖地址、collection、knowledge revision。必须由安装器将它合并进**本实例**网关副本并重新验证配置；不修改原生产配置。评分阈值固定 **0.92**、margin **0.08**，查询预算保留45ms；不继承旧演示的0.55开发阈值，不扩大已有网关准入/队列/Mock设置。CPU 依赖超时就如实回退，不能伪造命中或降低阈值。

界面中 L1、L2、L3 状态分别呈现。实际命中层只取网关 `X-Cache-Layer`；`HIT` 而缺少层级时显示未知。L3 缺依赖、超时、未执行与低置信拒绝不是同一结果。语义命中还须关联实际 Qdrant 候选、embedding/rerank 阶段、复用来源和未再次回源证据；仅响应头或相同文字不能独立证明语义正确。

```bash
python3 /opt/routecache-acceptance-l3/l3ctl.py stop --state-dir /var/lib/routecache-acceptance-l3
python3 /opt/routecache-acceptance-l3/install_resources.py uninstall --resources /opt/routecache-acceptance-l3 --state-dir /var/lib/routecache-acceptance-l3
```

停止仅处理本实例身份一致的进程；PID 被复用时拒绝。卸载只删除安装账本记录且 SHA 仍匹配的程序文件，保留修改过或未登记的文件；Qdrant 数据、配置及日志默认保留。升级时先停止，将新包安装到另一个空程序目录，并在 `install` 加 `--upgrade-state /var/lib/routecache-acceptance-l3`。安装器核验实例账本已经停止、模型 SHA 完全一致后才切换程序目录，保留端口、collection、知识版本和已有数据；模型发生变化时拒绝静默复用旧 collection。启动重新核验512维Cosine契约，不自动删库重建。保留旧程序直至新实例健康，再按旧目录卸载所属文件。当前实际升级验证范围由回执列明。

同端口升级预检查先尝试 `SO_REUSEADDR`，不启用 `SO_REUSEPORT`。仍遇占用时，仅允许等待本实例已确认停止后留下、且 `/proc/net/tcp{,6}` 全为 TIME_WAIT 的端口；全部端口共享90秒上限，不修改系统TCP参数。确认记录绑定 instance/原端口/boot ID、旧进程身份、已退出进程组和五分钟有效期；新实例或缺证明时立即拒绝。活监听、未知连接、其他socket状态和读取不完整均拒绝，不接管或停止它们。`stop-evidence.json`、`port-evidence.json` 保存实际PID/进程组/socket inode及所属PID、等待时长与原始状态，供CI回执审阅。SIGKILL兜底后也必须确认所属进程和进程组退出才清空进程账本；未确认则保留账本并报错。

升级后的新程序目录先按当前外部manifest摘要完整校验。manifest及模型摘要相同的包可换目录沿用停止证明；manifest变化时，只接受安装器写出的 `upgrade-transition.json`，逐项匹配旧/新目录、旧/新manifest、同instance/ports及未变模型摘要，任意修改资源登记不能沿用旧端口证明。该证明不允许跳过新程序文件校验。

在线资源获取在**独立构建机**运行 `ROUTECACHE_ISOLATED_BUILD=1 python3 deploy/acceptance/l3/build_resources.py --output /absolute/new/output`。固定 URL 下载并核 SHA 后生成完整 `.tar.gz`，可复制至离线机器按上述命令安装；不是让评委拉源码编译。`--engine-only` 生成只含同版本 CPU engine 的小包，供服务器加载管理员已有 GGUF。`--generation-fixture` 仅 CI 显式取测试权重，默认普通包不下载、不包含、不自动加载任何生成模型。

**服务器在线安装入口也在资源包中。** 从管理员取得的、已校验的 CPU engine bootstrap 包或本完整包运行以下命令；它直接下载固定版本的预编译程序与模型，逐项核哈希，不需 Git、Go、SDK 或现场编译。不自动启动模型，不取生成模型权重。只在新专用服务器执行；当前正式压测主机禁用。

```bash
python3 /absolute/verified-bootstrap/online_install.py --bootstrap-manifest-sha256 EXTERNAL_BOOTSTRAP_MANIFEST_SHA256 --download-root /absolute/new-download-root --destination /opt/routecache-acceptance-l3 --state-dir /var/lib/routecache-acceptance-l3 --base-port 18890 --dedicated-server
```

在线包下载完成后，离线 `.tar.gz` 同时留在 download-root，可复制到无网络服务器。`--asset-cache` 是可选的逐项哈希验证缓存，用于已下载资源的隔离复验，不把缓存存在当网络可用证据。安装器拒绝已知压测进程；这个检查不等于通用的机器资源所有权协调，管理员仍须选择已经确认独立的服务器。

所有观察、截图、安装与包清单必须绑定具体提交。脚本齐全不代表 L3 已安装、模型就绪、语义命中或正式 D/O 通过。在线失败、哈希不符、模型探测失败与安全回退保留为负结果。

隔离 CI 的正确性场景显式使用 `cpu-correctness` 配置：查询预算15秒、embedding超时5秒、reranker超时10秒；阈值0.92与margin0.08保持。该配置只写入场景私有网关副本，部署overlay仍保持45ms/60ms/200ms。回执同时保存默认预算下的真实结果与阶段耗时；默认预算不足时如实回退，不能以正确性场景通过宣称45ms性能通过。后端生成仍是既有Go Mock，仅embedding/reranker/Qdrant为真实CPU资源；不用它证明真实生成模型质量或TPOT。
