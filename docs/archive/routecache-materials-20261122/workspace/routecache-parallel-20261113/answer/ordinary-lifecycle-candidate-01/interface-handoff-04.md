# Ordinary lifecycle：异常 Abort 精化，接口交接 04

状态：源实现已修正，仍未编译/格式检查/运行；公开签名和03的两种真实门不变。

M3 `Response.Abort` 现在**先 `r.lifecycle.close()` 取消本 Response 实际持有的 upstream request context，再进入唯一 body-close owner**。这样异常路径不再单靠 raw HTTP body.Close 触发 transport 后续排空来解除 Read。手工 Response 的 nil lifecycle 安全；正常 DONE 仍不走 Abort，继续 MarkStreamComplete→同 reader 有界清理。lifecycle 最终清理可再次调用，context cancel/stop 仍幂等；底层 Close 仍由 bodyCloseOnce 协调，不增加第二次有效 Close。

源层依据：本机指定 Go1.27 transport.go 的 HTTP1 earlyCloseFn 先通知 waitForBodyRead、readLoop 再可能调用 maybeDrainBody；后者另起内部 goroutine。因此 body.Close API 返回不足以证明所有 transport 后台任务/远端停止。本次未运行该工具链或网络回归；具体源SHA/范围另见补充证据。

`Response.CleanupDone` 的精确范围是**本 M3 cleanup owner**完成：同 reader drain、body.Close 调用及可用独立 StreamCleanupNotifier、timer callback join、lifecycle 清理。M11还须另等真实pump/watcher join。它不证明全部net/http内部任务退出、连接已复用、远端停止或任意全局SLA。实际HTTP reuse/abort回归保持NOT_RUN；六个既有M3根项和两ORD假体也不替代这些回归。

M3接口文档的对外语义及变更记录已同步。配套JSON列本时点五个产品文件SHA；最终 source-map/ZIP 将另封存。fixture严格调度、正账户、独立cleanup门及全部门teardown要求沿03。
