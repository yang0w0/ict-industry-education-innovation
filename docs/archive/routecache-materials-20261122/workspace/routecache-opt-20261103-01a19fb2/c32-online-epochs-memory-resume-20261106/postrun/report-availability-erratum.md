# 失败组可用产物说明

RESULT.md末段沿用通用完整报告提示“完整原生字段、逐请求及20秒/cell/配对表见report目录”。本次A1失败，未运行四臂完整reporter，也没有report目录或完整20秒/cell/配对表；该通用提示不适用。原RESULT.md/result.json/evidence-index.json保持不改。

本次有效分析为顶层partial-A1-analysis.json及partial-analysis-provenance.json，源码入口analyze_partial.py与finish.py；原始残存数据保留在ep32/a01/batches/c032-gateway/artifacts。partial结果严格标记PARTIAL_UNACCEPTED，原生聚合TTFT/TPOT/RPS及两配对指标均UNKNOWN，裁决INCONCLUSIVE。

纸面5200秒预留已关闭：实际保留失败计费1300秒，释放未花3900秒，活动预留0；累计64412秒，未预留6348秒。无B1/B2/A2或重试。
