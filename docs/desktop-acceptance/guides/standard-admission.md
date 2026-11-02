# 标准 D/O 准入与独立 runner

0.2.0 候选默认禁止正式标准执行。Mock、自定义和历史回放只产生各自报告，不获得标准 PASS。材料 verified、安装者授权、运行归账和 runner 原始 validity 分别显示。

部署方需要提供已批准的冻结 D/O runner、协议标识与 SHA256、专属资源标识，以及签批方的 Ed25519 **公钥**。私钥仅由签批方持有，不写入桌面、服务配置、安装包或普通报告。

1. 在独立部署环境安装批准 runner，核对其二进制 SHA256。不要修改本任务以外的原正式运行根、输入、阈值或账本。
2. 在管理配置设置 `standard_trusted_keys_file` 和 `standard_runner_manifest` 两个服务器绝对路径。公钥文件 schema 为 `routecache-standard-trust-v1`，每个 key 含 `id/public_key_base64/not_before/expires_at/revoked`。runner manifest schema 为 `routecache-standard-runner-v1`，含 `enabled/runner_path/runner_sha256/protocol_id/protocol_sha256/resource_id/max_run_seconds/stop_grace_seconds`。缺文件、禁用、摘要不匹配或未知资源均拒绝启动；客户端不能提交命令或替换 runner 路径。
3. 签批方按 `routecache-standard-bundle-v1` envelope 交付原始 payload 字节、签名与文件。payload 绑定协议/runner/资源/有效期，以及输入、配置、协议文件的逐文件 SHA256 和批准窗口顺序；每个 pair 必须有同输入的 D（直连）与 O（优化网关）。服务严格验证原字节 Ed25519 签名，不重新序列化后再信任。
4. 桌面标准页导入完整批准文件，查看 confirmed、tentative 和 blockers。导入 verified 也可能 execution_admitted=false，先处理明确阻塞。有效准入重新核验通过才启用专用执行按钮，不经 custom 任务旁路。
5. 执行由管理服务持有同一资源 OS 租约，与自定义、模型加载和探测串行。相同幂等 key 恢复相同运行，断线或进程重启不能重新派发。停止只向所属 runner 请求有限排空；超时、强杀、缺失 FINALIZED 或归账不可靠保留失败与资源 marker，人工核查前不执行下一次。
6. 查看并导出 runner 原始结果、nullable validity、verdict 和归账状态。completed、材料签名成功或 accounting_sealed 本身均不意味着性能达标。测试中的 runner 编排 fixture 只验证接口控制，不是真实冻结协议、实际 D/O 或性能验收。

批准 envelope、全部 API 字段与 runner 命令/事件/结果格式的权威契约为源码交付中的 `docs/interfaces/acceptance-manager.md`「标准签名材料与独立执行」。默认包不附正式 runner 或正式批准材料；用户提供之前保持禁用。
