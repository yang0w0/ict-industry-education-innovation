当前是固定Mock环境；不是题目PPU/Qwen27B生成验收。原Goal、指标、资源和预算未改；本审计未启动服务或压测、未安装依赖。

| 项目 | 已核事实 |
|---|---|
| CPU/RAM | i7-14700HX，20核28逻辑；装机40GiB（42,949,672,960B），OS可见42,714,652,672B。 |
| GPU | RTX4060Laptop，nvidia-smi驱动596.36、显存8188MiB；CIM驱动32.0.15.9636。CIM AdapterRAM32位值不作总显存。 |
| PPU | 当前CIM名称/显示类筛选未发现合格PPU；非全厂商PCI鉴定，绝对硬件不存在及PPU SDK/驱动保持未核。 |
| 生成后端 | 单Go Mock进程/单物理endpoint；源码249dee8…、二进制9ae942f…；release0.3.0，Go1.27.1/windows-amd64/CGO0。实际gateway为v16/c69242d…。两个逻辑模型配置均指向同一endpoint，不能算多副本。 |
| 模型标签 | native_stack.MODEL=DeepSeek33BV3；helpers没有MODEL常量，只传info[model]。backend_model=test-model-a；Mock参数model-name=mock，均不证明加载真实DeepSeek/Qwen。 |
| 辅助模型 | BGE-small-zh-v1.5 F16/file_type1与BGE-reranker-base Q4_K_M/file_type15，均BERT辅助，不是生成LLM。llama.cpp各-t4/-ngl0；embedding总context2048/8slots、reranker1024/4slots，运行日志每slot256。短commit4de092659来自DLL字节，完整release/已加载DLL身份未证明。Qdrant1.15.1/buildaf7ab5b1。 |
| 上下文/输出 | Gateway声明max_context和L3窗口32768；不证明每条输入32K或真实32K KV能力。请求max_tokens512；实际Mock抽20..80工作单位、每8单位合成一正文SSE。输入估计为Unicode字符+消息包装后除2，不是Qwen tokenizer。 |

原题PDF SHA `a7dbf90c6ced2e3aa9ddcd623b858d2c82b91cca072887a935b57731eaf8b6a9`，共8页，已直接抽取并目视核对第7/8整页：评分表确写“阿里PPU单机/32K上下文”“Qwen27B（可多副本）”，50/50持续10分钟；第8页baseline为绕过网关直连vLLM/TensorRT-LLM。应保留字面Qwen27B；同页引言另举Qwen2.5-14B/DeepSeek-V3-33B，不能静默替换。多副本是允许项，原文未固定副本数。官方TPOT聚合口径未明，本地更高50%/20%与NEW窗口P99附加30%不变。

新矩阵必须冻结每条文本/意图/哈希、输入长度分布与字节/字符/实际tokenizer+chat-template单位、实际输出20..80与max_tokens512区别、每臂cache状态及资源/副本公平性。32K是上下文规格，不表示每条请求输入长度。若做真实Qwen/PPU，尚缺经核硬件/驱动SDK、模型版本与权重SHA、精度、tokenizer/template、推理框架版本、真实副本/并行与32K KV能力。当前上下文没有可读截图附件，不从截图猜额外矩阵参数。

关联JSON保留实际命令、完整硬件快照、最新已关闭pilot资产校验、版本界限和原资料SHA；原文件无改写。
