# 独立分段诊断（不计入 72 窗口成绩）

直连代理阶段头预检失败且未发压，见 ../diagnostics/failure.json。本补充改用网关全关RR观察基线与全开观察窗口；启用阶段观察、访问与调度日志，不启用Mock阶段头，避免额外路由校准。性能数字不能替换72个主窗口，不能补写原直连未观测的内部时钟。

| 窗口 | N | 分段 | 样本数 | 均值 ms | P95 ms | P99 ms |
|---|---:|---|---:|---:|---:|---:|
| DIAG_C32_BASELINE_RR | 904 | conn_wait_ms | 904 | 0.050448119469026546 | 0.0 | 1.5184 |
| DIAG_C32_BASELINE_RR | 904 | decode_ms | 904 | 1843.0720756637168 | 2584.2206 | 2609.7829 |
| DIAG_C32_BASELINE_RR | 904 | dispatch_ms | 904 | 0.010799889380530973 | 0.0 | 0.51 |
| DIAG_C32_BASELINE_RR | 904 | first_token_ms | 904 | 122.96577975663716 | 177.1777 | 183.1386 |
| DIAG_C32_BASELINE_RR | 904 | gateway_auth_ms | 904 | 0.0074858407079646016 | 0.0 | 0.0 |
| DIAG_C32_BASELINE_RR | 904 | gateway_parse_ms | 904 | 0.023164601769911503 | 0.0 | 1.0008 |
| DIAG_C32_BASELINE_RR | 904 | prefill_interference_ms | 22 | 8.110236363636362 | 26.1939 | 33.2463 |
| DIAG_C32_BASELINE_RR | 904 | upstream_headers_ms | 904 | 192.94413075221237 | 265.892 | 268.3053 |
| DIAG_C32_FULL | 1155 | cache_exact_ms | 1155 | 0.06890692640692642 | 0.5167 | 1.0048 |
| DIAG_C32_FULL | 1155 | conn_wait_ms | 1155 | 0.1275882251082251 | 1.0336 | 2.3891 |
| DIAG_C32_FULL | 1155 | decode_ms | 1099 | 1490.2382377616016 | 2032.3985 | 2132.8273 |
| DIAG_C32_FULL | 1155 | dispatch_ms | 1155 | 0.034702164502164505 | 0.5043 | 0.7926 |
| DIAG_C32_FULL | 1155 | first_token_ms | 1099 | 97.86316405823476 | 134.2683 | 143.734 |
| DIAG_C32_FULL | 1155 | gateway_auth_ms | 1155 | 0.017235497835497837 | 0.0 | 0.5829 |
| DIAG_C32_FULL | 1155 | gateway_parse_ms | 1155 | 0.025958701298701297 | 0.0 | 1.003 |
| DIAG_C32_FULL | 1155 | prefill_interference_ms | 55 | 7.24092 | 19.7261 | 36.5689 |
| DIAG_C32_FULL | 1155 | upstream_headers_ms | 1155 | 165.54829688311688 | 261.4627 | 264.1194 |
| DIAG_C128_BASELINE_RR | 1504 | conn_wait_ms | 1504 | 0.3677716755319149 | 2.1418 | 7.6904 |
| DIAG_C128_BASELINE_RR | 1504 | decode_ms | 1504 | 4209.200078390957 | 6975.7444 | 7004.4975 |
| DIAG_C128_BASELINE_RR | 1504 | dispatch_ms | 1504 | 0.009303590425531914 | 0.0 | 0.5149 |
| DIAG_C128_BASELINE_RR | 1504 | first_token_ms | 1504 | 281.7086746010638 | 469.8227 | 478.3684 |
| DIAG_C128_BASELINE_RR | 1504 | gateway_auth_ms | 1504 | 0.013572207446808511 | 0.0 | 0.5852 |
| DIAG_C128_BASELINE_RR | 1504 | gateway_parse_ms | 1504 | 0.019809574468085105 | 0.0 | 0.7284 |
| DIAG_C128_BASELINE_RR | 1504 | prefill_interference_ms | 63 | 25.703769841269843 | 114.5933 | 149.7729 |
| DIAG_C128_BASELINE_RR | 1504 | upstream_headers_ms | 1504 | 884.1414553191489 | 1768.609 | 1773.158 |
| DIAG_C128_FULL | 1645 | cache_exact_ms | 1645 | 0.09153203647416414 | 0.5309 | 1.006 |
| DIAG_C128_FULL | 1645 | conn_wait_ms | 1645 | 2.3391007294832824 | 24.4272 | 47.2928 |
| DIAG_C128_FULL | 1645 | decode_ms | 1622 | 3823.2013394574597 | 5557.012 | 5748.1053 |
| DIAG_C128_FULL | 1645 | dispatch_ms | 1645 | 0.04147781155015197 | 0.5096 | 0.7237 |
| DIAG_C128_FULL | 1645 | first_token_ms | 1622 | 256.2041362515413 | 376.1891 | 403.3435 |
| DIAG_C128_FULL | 1645 | gateway_auth_ms | 1645 | 0.013217629179331307 | 0.0 | 0.5176 |
| DIAG_C128_FULL | 1645 | gateway_parse_ms | 1645 | 0.025607112462006077 | 0.0 | 0.6474 |
| DIAG_C128_FULL | 1645 | prefill_interference_ms | 68 | 8.709461764705882 | 32.5891 | 46.908 |
| DIAG_C128_FULL | 1645 | upstream_headers_ms | 1645 | 778.4280517325228 | 1083.6331 | 1242.1494 |

未观测的数据不填零。单项阶段分位数不能相加为 TTFT P99。完整原始阶段、语义查询内部计时与调度选择日志保存在各窗口目录。
