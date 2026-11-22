# 最终888原始公共E2E一次性窗口请求

owner_thread: 01a1d356-9a61-7e83-856d-6fbbf3f7fe90
issuer_thread: 01a1d26f-bfb4-7330-a17d-5cbcddcda329
version: workspace/routecache-parallel-20261113\e2e\versions\final-drain-mock-v12-06
source_zip_sha256: cee94168d49b1dbe9afa262c215d87419668d36e92fde8a52116f36513cbef51
source_manifest_sha256: cc28d8caf152803bdf68a5f6c8636734044b10256badbdb1ad34472e6826c6bb
routing_map_sha256: bcaf7aff22a8e5ab68ec4d2b60b6da8f6980afdc8c09bc2e8127164e5a272f55
gateway_sha256: d05564b1e59aecfb18ee092b2a735d7c5897767816e6ca5d6efeb563a885e996
mock_sha256: 28ea7e8989df5a69216199d68466ab87065b913eb5fc9ffb084a9d7ed676681a
controller_sha256: 24a61772806d92ff27b384192f28597869d0296b179e4617f6f18dbfd8123274
config_sha256: 5b0e53704d3f510a2b5fac91067638fb2c1e2548e3b89b5435b82622d6378f8c

唯一入口为私有原始tests/run-all.ps1，包含原结构/fullGo/vet/smoke/P1/P2/P3/singleflight/P4/SDK。协调方已明确允许其中自动四signal子例；注入本版真实gateway/预期SHA/源图，保留逐case config/log/reap/receipt，不另build或单独重跑专项。反例子gateway的exit1是预期，Go测试/原始入口仍须exit0。SDK13与10套件完整检查。

外层Gateway48090，三Mock9001/9002/9003。Gateway flags：-config <本版out/config.json> -semantic-shutdown-drain 8s。各Mock：-addr127.0.0.1:<port> -node-id mock-a/b/c -model-name mock -base-latency-ms120 -tpot-ms8 -tokens-min16 -tokens-max40 -max-inflight200 -prefix-cache-capacity0。完整CONFIG-PREPARED原字节（仅listen28099→48090），外层L3关闭；Go信号夹具自有随机loopback与L3受控HTTP依赖，不启动共享Qdrant/模型。

需求：单次票GRANTED，not_before为实际清场后；有效期建议1800秒，期望600秒，原入口硬上限1200秒，额外退场与后验总预留不超过1500秒。不混旧v11票/结果，不跑整数24/benchmark/性能。四外层服务须exit0/unforced，内层signal须实际helper/reap、预期状态，源/bin一致、四端口空闲、实际Go/编译/服务/test子进程终态后归还。Redis集成既有SKIP与Root01旧race失败/单项夹具补验分别保留。
