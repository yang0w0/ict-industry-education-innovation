# 固定 CPU 资源来源与许可

本清单属于独立可选资源包，不借用现有正式压测的模型、向量库、端口或文件。程序和模型下载 URL、不可变版本、发布者 SHA256 及字节上限在 `resources.lock.json`；下载失败或哈希不符即停止。包内 manifest 另逐文件校验 native 程序、库、模型及说明。

- llama.cpp **b7626**：MIT，官方 Linux x64 CPU 发行包及摘要：[官方发行资产](https://github.com/ggml-org/llama.cpp/releases/expanded_assets/b7626)。附 `llama-MIT.txt`。
- Qdrant **1.15.1**：Apache-2.0，[官方发行资产](https://github.com/qdrant/qdrant/releases/expanded_assets/v1.15.1)。附 `qdrant-Apache-2.0.txt`。
- BGE small zh v1.5 F16 GGUF：转换发布者 CompendiumLabs，固定修订 `5bf683e6a1bd454bbb60ba051088c50731d63fcb`，[模型及来源](https://huggingface.co/CompendiumLabs/bge-small-zh-v1.5-gguf/tree/5bf683e6a1bd454bbb60ba051088c50731d63fcb)。原模型 [BAAI/bge-small-zh-v1.5](https://huggingface.co/BAAI/bge-small-zh-v1.5) 为 MIT，附 `bge-MIT.txt`。
- BGE reranker base Q4_K_M GGUF：转换发布者 sinjab，固定修订 `f32c8bf1390fddd7cf2dc1830c598dbc5700c8ea`，[转换模型](https://huggingface.co/sinjab/bge-reranker-base-Q4_K_M-GGUF/tree/f32c8bf1390fddd7cf2dc1830c598dbc5700c8ea) 模型卡标 Apache-2.0；原模型 [BAAI/bge-reranker-base](https://huggingface.co/BAAI/bge-reranker-base) 为 MIT。两者声明并列保留，不将转换发布者误称 BAAI。
- **仅 CI、默认包不含**：SmolLM2 135M Instruct Q4_K_M，转换发布者 bartowski 修订 `09816acd5d99df7be770d85ea30822623dab342c`，[转换模型](https://huggingface.co/bartowski/SmolLM2-135M-Instruct-GGUF/tree/09816acd5d99df7be770d85ea30822623dab342c)；原 [HuggingFaceTB/SmolLM2-135M-Instruct](https://huggingface.co/HuggingFaceTB/SmolLM2-135M-Instruct/tree/12fd25f77366fa6b3b4b768ec3050bf629380bac)，均 Apache-2.0。它仅用于隔离安装验证，不能冒称业务模型或正式性能证据。

GGUF 是第三方转换资产，数值结果可能与原精度模型不同。本轮不下载/安装 GPU 驱动或 CUDA；CPU 包不包含 GPU runtime。资源哈希验证和许可列示不构成发布者签名，也不解决主项目尚缺根许可的公开再分发问题。
