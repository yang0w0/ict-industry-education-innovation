002闭合双臂诊断复核：通过，仅限非评分证据，不替代完整screen或正式验收。两臂各2048条、全部HTTP200、0错误；NEW/REPEAT各1024，业务ID及client UUID无重复。L3真实HIT168条，168/168均匹配四prime的同intent响应；MISS1880。两臂业务进程、依赖进程与日志捕获已关闭。

前后accept/phase四份原始JSON均HTTP200，scope=pre_and_post，phase与文件路径准确，编码/解码均在8MiB内；逐份独立核SHA及字节数，补足原分析器仅绑定after的边界。

实际HTTP并发由raw start_perf_ns至最后response perf_ns的半开区间重新积分，包含建连：

| 臂 | 平均 | peak | span秒 | ≥1000累计秒 | =1024累计秒 | =1024最长连续秒 |
|---|---:|---:|---:|---:|---:|---:|
| D | 769.1787 | 1024 | 6.9699041 | 3.8003152 | 2.9001422 | 0.7210620 |
| O | 757.0449 | 1024 | 7.1762854 | 3.9073799 | 2.5310806 | 0.7479477 |

这些数值不是native effective_concurrency，也不证明持续1024。既有screen按peak设门，本复核未新增平均≥1000门。

新连接各1152；O的Accept及既有连接阶段字段1152/1152观测，缺测0；复用请求不补造Accept。单位ms，P50/P99/max：

| O计时 | P50 | P99 | max |
|---|---:|---:|---:|
| 原生connect窗口 | 515.6382 | 1542.0240 | 1547.7573 |
| Accept−connect_start | 550.3170 | 1559.1959 | 1562.5262 |
| Accept−connect_end | 26.8709 | 58.6534 | 67.9208 |
| Accept wait | 0.4104 | 36.6924 | 866.2361 |
| Accept gap | 0.5020 | 36.6924 | 866.2361 |
| Accept→ConnContext | 0.0000 | 0.0000 | 0.0000 |
| Accept→active | 0.0000 | 6.6522 | 12.3119 |
| active→handler | 0.0000 | 0.0000 | 1.0063 |

Accept−connect_end保留130条负差、1022条正差，min=-10.9049ms。≥100ms早Accept/晚connect回调及≥100ms Accept→active均0；根因继续unresolved，不能据500ms分带证明重传或内核队列。

H11逐样本application_gap=gap−wait：业务1152条，缺测0，1145条量化零、7正、0负，P50/P99/max=0.0000/0.0000/0.6049ms。全部first-chat1156条同max；before已有8次Accept，业务样本不是listener首样本，未按完成顺序推断首样本。与001的P99=0.507/max1.5211ms一致，否决把500–1500ms长窗归因M11应用调用间隙的优化假设；量化零不证明零工作。无需因此移动锁或增加Accept goroutine。

phase after的2052样本含4prime；prefill_interference window_share=55.45099360、window_mean_ms=129278.94028947原样保留。它们是可重叠代理并可能存在量纲/归一化问题，不作真实decode占比或TPOT主指标；TPOT仍按逐请求真实body间隔计算。

既有独审输入、四debug原件、脚本/原生导出源、冻结源与v7二进制SHA复核未变；实时样本及最终资源检查通过，审计/收尾预留仍满足。共享账本27542秒，002扣500秒，001失败500秒不退，正式预留14640秒不变。001继续failed/incomplete。

继续既有M8优化；本轮连接诊断到此，不扩大范围或借此取得新candidate/预算授权。完整绑定和长connect逐request样例见independent-pair-review.json。
