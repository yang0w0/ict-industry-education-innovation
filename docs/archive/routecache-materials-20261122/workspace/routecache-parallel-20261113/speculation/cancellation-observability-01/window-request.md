# 私有取消生命周期计量窗口请求

申请者：speculation / 01a1d356-98b8-7c51-b720-c7a844826d25。

根目录：workspace/routecache-parallel-20261113\speculation\cancellation-observability-01。

需要一次不超过 8 分钟的功能窗口（冷缓存编译，GOMAXPROCS=2、Go -p1）；不执行 AIPerf、路由调参、Qdrant、embedding、reranker 原生服务或正式 PPU 请求。启动一个私有 Mock，端口 127.0.0.1:39190；Go API 测试内置临时回环 fixture。三轮 × 四个请求场景：prefill 客户端断开、decode 期间 HIT 取消、reranker 失败后复用唯一回源、完成后的迟到清理。

可执行入口：`python -B tools/run_window.py --grant <本线保存的明确窗口回执JSON> --out evidence/native-01`。grant 需要 state=GRANTED、root 为上面的绝对目录、expires_unix 和 max_seconds。先校验缓存/路由窗口均已 RELEASED，明确交接后运行；不能仅凭该文件自行占窗。私有输出覆盖普通回归、新计量探针、二进制、源版本、Mock 原始日志、进程关闭回执。

计量仅默认关闭的 --lifecycle-trace；所有 sleep、容量、错误处理和生产业务策略保留。新增取消观测、生成停止、slot acquire/release、输出步开始/完成计数；Windows 同主机同次启动窗口使用 QPC 对齐，保留时钟域/频率，不能映射到不同主机、重启或真实 GPU。缺记录/丢队列与取消晚观测显式区分。

首次失败保留并停止该执行入口；修复后需仍在授权时限内或重新排队，禁止压着既有发压运行。普通回归通过后，竞态回归另按剩余时间/明确窗口安排，不自延长。
