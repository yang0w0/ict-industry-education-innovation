本轮原始C32诊断可保留，未见具体计量失效证据；单顺序ON/OFF差19.37%，不能计优化收益。

- G0五个慢accepted HIT仅能定位总lookup；embedding/rerank细因UNKNOWN。它们虽在after32，实际为首发后4.4–4.6秒，不能叫稳态；两G的命中身份亦有4条差异。
- G1三条reuse拒绝定位到本地过滤包络与M11等待门；未证明CPU或重复query解析主因。
- G1四条首波origin已在M13首正文阶段慢；轮转/单sequence prefill结构支持解释，但逐请求kernel归属仍缺，不能改Mock后算网关收益。
- 已核19条原始SSE尾计时，正常与reuse子路径、相对时钟及null需分开；依赖亲和取样在关闭后失败，不能据配置推CPU争用。

唯一最小下一动作：对慢normal-HIT取得同请求、原已完成RPC owner的调用/完成/HTTP边界；保留未知服务queue/eval，不改证明、预算、reader或调度。本审查不实施修复或启动新测试。数据及证据见RESULT.json。

补充独审：三份请求v2只修依赖键名为ms，analysis-v2另加三项说明元数据，指标数字不变，raw三臂SHA仍匹配；原*_ns派生标签不可继续按纳秒使用。D0每GPU首波16请求/16个prefill/18迭代，无后续业务已到达，计划等待占约97.2%/96.6%；可确认冻结模拟器的首波结构来源，仍非实际GPU结论或删除等待的授权。
