<!--
  入库副本的声明式路径替换：<WORKSPACE>=本机项目工作区根；<HOME>=用户目录；<MODELS>=GGUF 模型目录；<ABS>=其它本机绝对路径前缀。
  只替换路径前缀文本；数字、结论、判据、代码行号未改。逐字原件在实验工作区（不在仓库内）。
-->
# 六面完整分位数（pooled + 按 backend）

口径：只统计 `status==200` 且该字段有效的行。命令 `python -X utf8 scratch\face_probe.py <面日志>`。

> ⚠️ **口径差异（必须与 `round_verdict.py` 的输出区分）**：
> `face_probe.py` 统计**全部 2680 行（含 40 条 warmup）**；
> `round_verdict.py` 按 `request_id` 序号**排除 warmup（seq<=40）⇒ n=2640**。
> 本文件是前者，**故 n=2680**；本项目的判据口径用后者（n=2640）。两者在该负载上差异很小
> （r1-OFF 的 TTFT P99 两者都是 297.0），但**引用时必须注明用的是哪一个**。

## ★ 直接从这六面能读出的判据结论（逐面一致）

| 面 | mock-a 的 pure TPOT P99 | mock-b 的 pure TPOT P99 | 池化后的 P99 |
|---|---|---|---|
| r1-OFF | **11.008** | 15.929 | 15.538 |
| r1-ON | **11.279** | 15.929 | 15.543 |
| r2-OFF | **10.151** | 14.664 | 14.529 |
| r2-ON | **10.950** | 15.629 | 15.314 |
| r3-OFF | **10.176** | 14.661 | 14.484 |
| r3-ON | **10.062** | 14.606 | 14.063 |
| 判据目标 `T*` | — | — | **≤ 11.4946**（= OFF 池化 P99 × 0.8） |

**两条一眼可见的事实**：
1. **mock-a 在六面上的 pure TPOT P99 全部 ≤ 11.28 ms**（多数 ≈10.1–11.0）⇒ **落到快实例的请求本身就满足目标**；
2. **mock-b 在六面上的 pure TPOT P99 全部 ≥ 14.61 ms** ⇒ **落到慢实例的请求永远不可能满足目标**；
   而池化 P99 六面都 ≈ mock-b 的值（14.06–15.54）⇒ **池化判据实际上在度量"有多少工作落在慢实例上"，而不是调度质量。**
   **这就是"目标落在慢实例地板之下"这条结构性结论的逐面实测证据。**

## r1-OFF

```

=== <WORKSPACE>\tools\l3\_b14\runs\b14-mock-ablate-20260927-130310-formal-A-roundA\gwlogs\r1-OFF.gw.out
总行数(JSON) 2685
status 构成: {200: 2680, None: 5}
TTFT   n=2680 缺字段=0 p50=138.0 p95=296.0 p99=297.0 max=1173.0
TPOT_pure n=2680 退出卡尺/缺失={} p50=9.844 p95=14.938 p99=15.538 max=16.384
TPOT_含排队 n=2680 p50=9.844 p99=15.540
queue_wait_ms n=0 p50=n/a p95=n/a p99=n/a max=n/a （写该字段的行数，含未排队者）
projected_decode_load[mock-a] n=1841 p50=0 p95=0 p99=0 max=0
projected_decode_load[mock-b] n=839 p50=0 p95=0 p99=0 max=0
  [mock-a] n=1841 TTFT p50=137.0 p95=139.0 p99=140.0 | TPOT_pure p50=9.189 p95=10.681 p99=11.008 max=11.480 | CT p50=n/a
  [mock-b] n=839 TTFT p50=295.0 p95=297.0 p99=298.0 | TPOT_pure p50=13.811 p95=15.363 p99=15.929 max=16.384 | CT p50=n/a
  <class long> n=1074 TTFT p99=297.0 TPOT p50=10.420 p99=15.828
  <class medium> n=534 TTFT p99=297.0 TPOT p50=7.647 p99=11.824
  <class short> n=806 TTFT p99=298.0 TPOT p50=9.126 p99=14.147
  <class xlong> n=266 TTFT p99=297.0 TPOT p50=9.847 p99=14.560
guard_state: {None: 2685}
overload=true 行数: 0
失败行按(状态,档位): {}
route_reject 归因 top: []
route_strategy: {None: 5, 'capacity_tie_break_weighted_random': 54, 'lowest_capacity_pressure': 2626}
adaptive_slots: {None: 2685}
```

## r1-ON

```

=== <WORKSPACE>\tools\l3\_b14\runs\b14-mock-ablate-20260927-130310-formal-A-roundA\gwlogs\r1-ON.gw.out
总行数(JSON) 2685
status 构成: {200: 2680, None: 5}
TTFT   n=2680 缺字段=0 p50=138.0 p95=296.0 p99=298.0 max=1178.0
TPOT_pure n=2680 退出卡尺/缺失={} p50=10.197 p95=14.805 p99=15.543 max=16.222
TPOT_含排队 n=2680 p50=10.199 p99=15.543
queue_wait_ms n=0 p50=n/a p95=n/a p99=n/a max=n/a （写该字段的行数，含未排队者）
projected_decode_load[mock-a] n=2122 p50=29423 p95=35048 p99=36077 max=39307
projected_decode_load[mock-b] n=558 p50=23748 p95=27266 p99=28117 max=29244
  [mock-a] n=2122 TTFT p50=138.0 p95=140.0 p99=141.0 | TPOT_pure p50=9.674 p95=11.010 p99=11.279 max=11.514 | CT p50=n/a
  [mock-b] n=558 TTFT p50=295.0 p95=298.0 p99=299.4 | TPOT_pure p50=14.258 p95=15.534 p99=15.929 max=16.222 | CT p50=n/a
  <class long> n=1074 TTFT p99=297.3 TPOT p50=10.642 p99=15.836
  <class medium> n=534 TTFT p99=297.0 TPOT p50=7.864 p99=11.555
  <class short> n=806 TTFT p99=297.0 TPOT p50=9.332 p99=14.388
  <class xlong> n=266 TTFT p99=299.4 TPOT p50=14.155 p99=14.768
guard_state: {None: 2685}
overload=true 行数: 0
失败行按(状态,档位): {}
route_reject 归因 top: []
route_strategy: {None: 5, 'service_curve_tie_break_stable': 12, 'lowest_service_curve_slack': 2668}
adaptive_slots: {None: 2685}
```

## r2-OFF

```

=== <WORKSPACE>\tools\l3\_b14\runs\b14-mock-ablate-20260927-130310-formal-A-roundA\gwlogs\r2-OFF.gw.out
总行数(JSON) 2685
status 构成: {200: 2680, None: 5}
TTFT   n=2680 缺字段=0 p50=136.0 p95=294.0 p99=294.0 max=1173.0
TPOT_pure n=2680 退出卡尺/缺失={} p50=9.352 p95=14.167 p99=14.529 max=14.825
TPOT_含排队 n=2680 p50=9.355 p99=14.531
queue_wait_ms n=0 p50=n/a p95=n/a p99=n/a max=n/a （写该字段的行数，含未排队者）
projected_decode_load[mock-a] n=1918 p50=0 p95=0 p99=0 max=0
projected_decode_load[mock-b] n=762 p50=0 p95=0 p99=0 max=0
  [mock-a] n=1918 TTFT p50=136.0 p95=137.0 p99=137.0 | TPOT_pure p50=8.842 p95=9.862 p99=10.151 max=10.405 | CT p50=n/a
  [mock-b] n=762 TTFT p50=294.0 p95=294.0 p99=295.0 | TPOT_pure p50=13.154 p95=14.479 p99=14.664 max=14.825 | CT p50=n/a
  <class long> n=1074 TTFT p99=294.0 TPOT p50=9.623 p99=14.636
  <class medium> n=534 TTFT p99=295.0 TPOT p50=7.254 p99=11.075
  <class short> n=806 TTFT p99=294.0 TPOT p50=8.495 p99=13.231
  <class xlong> n=266 TTFT p99=295.0 TPOT p50=13.113 p99=13.629
guard_state: {None: 2685}
overload=true 行数: 0
失败行按(状态,档位): {}
route_reject 归因 top: []
route_strategy: {None: 5, 'lowest_capacity_pressure': 2607, 'capacity_tie_break_weighted_random': 73}
adaptive_slots: {None: 2685}
```

## r2-ON

```

=== <WORKSPACE>\tools\l3\_b14\runs\b14-mock-ablate-20260927-130310-formal-A-roundA\gwlogs\r2-ON.gw.out
总行数(JSON) 2685
status 构成: {200: 2680, None: 5}
TTFT   n=2680 缺字段=0 p50=138.0 p95=296.0 p99=298.0 max=1174.0
TPOT_pure n=2680 退出卡尺/缺失={} p50=9.731 p95=14.614 p99=15.314 max=15.854
TPOT_含排队 n=2680 p50=9.737 p99=15.314
queue_wait_ms n=0 p50=n/a p95=n/a p99=n/a max=n/a （写该字段的行数，含未排队者）
projected_decode_load[mock-a] n=2160 p50=29116 p95=33218 p99=35843 max=38854
projected_decode_load[mock-b] n=520 p50=22732 p95=25645 p99=27131 max=28275
  [mock-a] n=2160 TTFT p50=138.0 p95=140.0 p99=142.0 | TPOT_pure p50=9.283 p95=10.710 p99=10.950 max=11.420 | CT p50=n/a
  [mock-b] n=520 TTFT p50=295.0 p95=298.0 p99=306.3 | TPOT_pure p50=13.924 p95=15.317 p99=15.629 max=15.854 | CT p50=n/a
  <class long> n=1074 TTFT p99=297.0 TPOT p50=10.358 p99=15.528
  <class medium> n=534 TTFT p99=297.7 TPOT p50=7.678 p99=11.614
  <class short> n=806 TTFT p99=297.0 TPOT p50=8.979 p99=13.842
  <class xlong> n=266 TTFT p99=298.0 TPOT p50=13.625 p99=14.396
guard_state: {None: 2685}
overload=true 行数: 0
失败行按(状态,档位): {}
route_reject 归因 top: []
route_strategy: {None: 5, 'service_curve_tie_break_stable': 7, 'lowest_service_curve_slack': 2673}
adaptive_slots: {None: 2685}
```

## r3-OFF

```

=== <WORKSPACE>\tools\l3\_b14\runs\b14-mock-ablate-20260927-130310-formal-A-roundA\gwlogs\r3-OFF.gw.out
总行数(JSON) 2685
status 构成: {200: 2680, None: 5}
TTFT   n=2680 缺字段=0 p50=136.0 p95=294.0 p99=295.0 max=1172.0
TPOT_pure n=2680 退出卡尺/缺失={} p50=9.294 p95=14.164 p99=14.484 max=14.872
TPOT_含排队 n=2680 p50=9.294 p99=14.486
queue_wait_ms n=0 p50=n/a p95=n/a p99=n/a max=n/a （写该字段的行数，含未排队者）
projected_decode_load[mock-a] n=1933 p50=0 p95=0 p99=0 max=0
projected_decode_load[mock-b] n=747 p50=0 p95=0 p99=0 max=0
  [mock-a] n=1933 TTFT p50=136.0 p95=137.0 p99=138.0 | TPOT_pure p50=8.824 p95=9.876 p99=10.176 max=10.687 | CT p50=n/a
  [mock-b] n=747 TTFT p50=294.0 p95=294.0 p99=296.0 | TPOT_pure p50=13.193 p95=14.440 p99=14.661 max=14.872 | CT p50=n/a
  <class long> n=1074 TTFT p99=295.0 TPOT p50=9.610 p99=14.643
  <class medium> n=534 TTFT p99=294.0 TPOT p50=7.212 p99=11.052
  <class short> n=806 TTFT p99=294.0 TPOT p50=8.442 p99=13.273
  <class xlong> n=266 TTFT p99=295.4 TPOT p50=13.088 p99=13.589
guard_state: {None: 2685}
overload=true 行数: 0
失败行按(状态,档位): {}
route_reject 归因 top: []
route_strategy: {None: 5, 'capacity_tie_break_weighted_random': 72, 'lowest_capacity_pressure': 2608}
adaptive_slots: {None: 2685}
```

## r3-ON

```

=== <WORKSPACE>\tools\l3\_b14\runs\b14-mock-ablate-20260927-130310-formal-A-roundA\gwlogs\r3-ON.gw.out
总行数(JSON) 2685
status 构成: {200: 2680, None: 5}
TTFT   n=2680 缺字段=0 p50=136.0 p95=294.0 p99=294.0 max=1172.0
TPOT_pure n=2680 退出卡尺/缺失={} p50=9.124 p95=13.262 p99=14.063 max=14.781
TPOT_含排队 n=2680 p50=9.124 p99=14.063
queue_wait_ms n=0 p50=n/a p95=n/a p99=n/a max=n/a （写该字段的行数，含未排队者）
projected_decode_load[mock-a] n=2310 p50=26156 p95=31812 p99=32226 max=34901
projected_decode_load[mock-b] n=370 p50=21534 p95=24899 p99=25478 max=25528
  [mock-a] n=2310 TTFT p50=136.0 p95=137.0 p99=138.0 | TPOT_pure p50=8.684 p95=9.863 p99=10.062 max=10.279 | CT p50=n/a
  [mock-b] n=370 TTFT p50=294.0 p95=295.0 p99=567.3 | TPOT_pure p50=13.205 p95=14.146 p99=14.606 max=14.781 | CT p50=n/a
  <class long> n=1074 TTFT p99=294.0 TPOT p50=9.533 p99=14.197
  <class medium> n=534 TTFT p99=294.0 TPOT p50=7.058 p99=10.511
  <class short> n=806 TTFT p99=294.0 TPOT p50=8.337 p99=12.384
  <class xlong> n=266 TTFT p99=296.0 TPOT p50=13.207 p99=13.472
guard_state: {None: 2685}
overload=true 行数: 0
失败行按(状态,档位): {}
route_reject 归因 top: []
route_strategy: {None: 5, 'service_curve_tie_break_stable': 5, 'lowest_service_curve_slack': 2675}
adaptive_slots: {None: 2685}
```


