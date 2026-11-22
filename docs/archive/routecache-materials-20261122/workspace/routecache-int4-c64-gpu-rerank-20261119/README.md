# C64 CUDA 重排启动器

这版从 INT4 C64 的原启动器派生，G 组将 BGE 重排模型的所有可卸载层放到显式指定的 CUDA 卡。Embedding 沿用原配方。网关仍调用原端口和请求格式。CUDA 设备不可用、卸载不完整、实际监听端口不符或重排自检失败时，G 组启动会报错。

在具备原 INT4 推理副本及压测输入的主机使用绝对路径运行。CUDA 版 llama-server 的官方包见 [llama.cpp b11175 资产](https://github.com/ggml-org/llama.cpp/releases/expanded_assets/b11175)。

    python -B run.py \
      --input-dir /path/to/staged-int4-c64 \
      --out /path/to/new-cuda-c64-results \
      --reranker-bin /path/to/llama-cuda/llama-server \
      --reranker-gpu 0

GPU 参数支持物理序号或 GPU UUID。示例中的 0 对应所选主机的卡。运行时 GPU 证明写入 G/reranker-cuda.json。输入与输出各自独立。

本机 RTX 4060 用 BGE GGUF 完成 13/13 层 CUDA 卸载。32 条原负载改写请求各重排两个候选，64 个分数均有效，32 条均把同事实候选排第一。验证还覆盖 CPU 版二进制、失效卡选择、不完整卸载和错监听端口。[本机回执](local-smoke/receipt.json) · CUDA 日志（原始记录路径 `local-smoke/reranker.log`）

本机测量只覆盖重排接口，四卡 INT4 C64 的首字与重排表现留待同负载复测。
