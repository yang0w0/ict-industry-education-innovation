# 服务器本地模型安装与接入

版本：0.2.0 候选。运行验证以同候选 CI 原始回执为准。模型目录是 Linux 服务器目录，Windows 客户端只传递路径和操作指令。

1. 在独立 Linux x64 服务器安装服务端包：`sudo bash ./install.sh --mode real`。默认监听回环地址，通过 SSH 隧道连接桌面；不要复用正式压测网关、端口或资源。安装器不下载模型、不升级 Python/CUDA/驱动。
2. 核对独立 `routecache-cpu-engine-0.2.0-linux-x64.tar.gz` 的外部 SHA256，解压至服务器独立程序目录，例如 `/opt/routecache-model-engine`。CPU 引擎固定为 llama.cpp b7626，包内包含原生程序、所需动态库、`engine-manifest.json` 和许可证。程序无需开发 SDK。已有权重保留在原目录，不默认重新下载。
3. 停止并排空任务，在桌面停止所属模型，再执行 `sudo routecache-ctl assert-idle`。在 `/etc/routecache-acceptance/manager.json` 保留其他配置，增加 `local_model_roots`（批准的绝对目录数组）和 `local_engine_manifest`（引擎清单的绝对路径）。可设置不与现有进程冲突的 `local_port_start/local_port_end`，默认 19500–19599。引擎清单中的相对路径以清单目录为准。服务账号 `routecache-acceptance` 需要根目录遍历与权重读取权限；systemd 的 ProtectHome 默认阻止读取个人 home，宜由管理员在 `/srv` 等独立目录授予最小读取权限。

```json
{
  "local_model_roots": ["/srv/models"],
  "local_engine_manifest": "/opt/routecache-model-engine/engine-manifest.json",
  "local_port_start": 19500,
  "local_port_end": 19599,
  "max_concurrency": 300
}
```

上例是需合入既有 JSON 的字段，不是完整管理配置。`max_concurrency` 仍受客户端最高 300 限制；不会提高模型实例、队列或 Mock 容量。备份原配置后执行 `sudo systemctl restart routecache-acceptance-manager.service`，再执行 `sudo routecache-ctl health --wait`。

4. 桌面打开“本地模型”，读取硬件与引擎状态，填写已批准服务器根目录后扫描。扫描最多 3 层、2048 项、64 候选，不跟随符号链接。检查格式、架构、量化、大小与不兼容原因，再登记生成用途、CPU、上下文和引擎。
5. 当前原生运行支持 Linux x64 CPU、GGUF 和已识别的 llama/qwen2/gemma/phi3 架构；Safetensors、仅脚本、其他架构与 GPU 运行会显示兼容限制，不能以登记成功冒充加载成功。需要其他引擎的模型，应先由部署方提供匹配的受支持推理环境；不把第三方 API 地址或密钥作为主接入前提。
6. 点击加载，等待“进程启动 → 健康 → 网关登记回读 → 实际流式内容与完整 DONE”。全部通过才显示就绪。重复加载复用所属进程，端口冲突拒绝，不停止未知进程。失败时保留错误原因；未知旧 PID 不作为可接管资源。
7. 回到输入页选择该本地模型，先用并发 1、短时长测试。检查实际目标、实时响应、请求链路和报告。停止发送并排空后可停止模型进程以释放内存；移除登记、卸载程序默认保留权重。活动任务期间禁止停止或移除模型。

真实 TPOT 仅在引擎提供可核对的 usage 和逐 token bytes，且接收时序满足要求时显示；否则显示不可用原因与生成窗口。模型加载、普通流式输出和真实 TPOT 是分别验证的能力。

已执行的真实小模型短输出验证出现 `token_count_mismatch`，TPOT 原样保留 null；同候选长生成已取得2个有效样本（各512 token，usage/logprobs/字节/时域核对通过）；P99约17.95 ms/token，仅为该独占CPU CI的接收时序估算与小样本描述，不是性能验收。请求级证明及负结果均保留。EOS 或引擎计数差异必须由原始证据确认，不能通过减少分母、把 SSE 事件当 token 或修改原报告解锁。

独立 CI 使用 Apache-2.0 的 [SmolLM2-135M-Instruct](https://huggingface.co/HuggingFaceTB/SmolLM2-135M-Instruct/blob/12fd25f77366fa6b3b4b768ec3050bf629380bac/README.md) 固定 GGUF 及 SHA256，仅验证真实加载和网关生命周期，不代表用户权重、GPU、性能目标或租赁服务器已经通过。测试权重不进入默认引擎包，客户权重不上传 Git/CI。

真实租赁部署还需要一次性提供：服务器 SSH/受信管理访问方式、批准模型目录、操作系统与架构、CPU/内存、GPU型号与显存、已有驱动/推理环境及独占资源窗口。这些外部信息不妨碍先完成隔离 CI 验证。
