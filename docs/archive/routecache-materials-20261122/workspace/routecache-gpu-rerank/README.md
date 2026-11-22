# 394 机 GPU BGE 重排入口

服务器常用入口是 local-input/start_bge.py。与它同目录的 cuda_reranker.py 生成实际 llama-server 参数，默认带 -ub 256。

在服务器入口目录用原 Python 环境执行 python -B start_bge.py --print-command 可核对启动命令。执行 python -B start_bge.py 从原四卡参考目录定位 CUDA 二进制、BGE 模型和 GPU2 UUID，然后以前台进程启动。参考目录另有位置时可传 --reference。

端口为 19482，仅监听 127.0.0.1。保持 16 槽、每槽 256 token。验活日志确认实际 n_batch 与 n_ubatch 都是 256，健康检查和双候选重排成功，验活侧车已退出。历史压测读原封存件。
