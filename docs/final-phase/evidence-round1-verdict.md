<!--
  本目录是「最终收口阶段」的交付文档与证据报告（入库副本）。
  为遵守仓库跨设备路径规范（AGENTS.md 铁律 7 / docs/governance/path-and-naming-standard.md），
  入库副本做了**声明式路径替换**；逐字原件保留在实验工作区（不在仓库内）。占位符含义：
      <WORKSPACE>  本机项目工作区根目录
      <HOME>       本机用户目录
      <MODELS>     GGUF 模型所在目录
      <ABS>        其它本机绝对路径前缀
  只替换路径前缀文本；**数字、结论、判据、代码行号一律未改**。
-->
=== watcher start 13:08:07 ===
=== r1-ON settled at 13:26:34 ===
  r1-OFF.gw.out status rows = 2680
  r1-ON.gw.out status rows = 2680

===== face_log_check (OFF) =====
面 = r1-OFF
  文件 = <WORKSPACE>\tools\l3\_b14\runs\b14-mock-ablate-20260927-130310-formal-A-roundA\gwlogs\r1-OFF.gw.out
  输入口径 = 访问日志 .gw.out（**无 warmup 字段**，不可切分）
  (b) 行数：total=2680 warmup=0 measured=2680（文件行数 2691）
  期望：measured=2640，warmup=40
  ⚠️ 该输入无 warmup 字段 ⇒ 无法切分；改为断言 **总数 = measured + warmup = 2680**
  (a) 面已结束？ 是（run.log 里有『面 r1-OFF 结束』）
结论：面日志完整（可据以读数）
exit=0

===== face_log_check (ON) =====
面 = r1-ON
  文件 = <WORKSPACE>\tools\l3\_b14\runs\b14-mock-ablate-20260927-130310-formal-A-roundA\gwlogs\r1-ON.gw.out
  输入口径 = 访问日志 .gw.out（**无 warmup 字段**，不可切分）
  (b) 行数：total=2680 warmup=0 measured=2680（文件行数 2691）
  期望：measured=2640，warmup=40
  ⚠️ 该输入无 warmup 字段 ⇒ 无法切分；改为断言 **总数 = measured + warmup = 2680**
  (a) 面已结束？ 是（run.log 里有『面 r1-ON 结束』）
结论：面日志完整（可据以读数）
exit=0

===== round_verdict =====
==============================================================================
面完整性提示：请先跑 `face_log_check.py` 确认两面都已判结束、行数与预期一致。
==============================================================================

--- OFF: 总 2680 行；排除 warmup(seq<=40) 后 2640；其中 200 = 2640
    状态构成(计量段): {200: 2640}
    TTFT   n=2640 p50=138.0 p95=296.0 p99=297.0
    TPOT   n=2640 p50=9.856 p95=14.947 p99=15.539
    退出卡尺/缺失 0 条
    [mock-a] 请求 1811 (68.60%)  token   571168 (67.00%)  均值  315.4 tok/req
    [mock-b] 请求  829 (31.40%)  token   281344 (33.00%)  均值  339.4 tok/req

--- ON: 总 2680 行；排除 warmup(seq<=40) 后 2640；其中 200 = 2640
    状态构成(计量段): {200: 2640}
    TTFT   n=2640 p50=138.0 p95=296.0 p99=298.0
    TPOT   n=2640 p50=10.210 p95=14.823 p99=15.548
    退出卡尺/缺失 0 条
    [mock-a] 请求 2092 (79.24%)  token   563424 (66.09%)  均值  269.3 tok/req
    [mock-b] 请求  548 (20.76%)  token   289088 (33.91%)  均值  527.5 tok/req

★★★★★★★★★★★★★★★★★★★★★★★★★★★★★★★★★★★★★★★
★ 池化判据：TTFT P99 ON/OFF = 1.0034（需 ≤0.70）  TPOT P99 ON/OFF = 1.0006（需 ≤0.80）
★★★★★★★★★★★★★★★★★★★★★★★★★★★★★★★★★★★★★★★

配对：公共 seq 2680（OFF 独有 0 / ON 独有 0）；档位不一致 0/2680
paired：两面都有效的对 = 2680/2680（被排除 0 对 ⇒ 池化与配对的分母不同，必须并列给）
  逐请求 TTFT 比值 中位=1.0000  <1 占比=36.31%
  逐请求 TPOT 比值 中位=1.0313  <1 占比=36.01%

=== done 13:26:35 ===

