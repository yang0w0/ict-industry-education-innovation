# 891控制器等待余量修订（仅离线，HOLD）

本回执追加于REVIEW-01之后，不覆盖其f49/af7/e817历史报告或checks-891-04。最新入口仍是 `native-plan-v13-891-01`，未换source/binary/CFG；默认memo off、原生NOT_RUN，等直属组长统一新诊断树绑定。

| 当前文件 | SHA256 |
|---|---|
| FILES-SHA256.json（46项） | 33cd69fb3676e921330e664f79f79508af14f4574640c937f08864469011f98a |
| controller.py | a1fabcee14a6cb12881f40e4d0bce6e5834e167b4095f4cac3e4d6e27facdaa2 |
| support/owned_job.py | 2d25e180e32f3fc07796c4ead8feb937e1383f605d647e49456480ae693377ce |
| NATIVE-TICKET-REQUEST.json | 97ff6451cb0cb11aa8b7ef62af2d6ae5e5c21ef58a8ba0eceb18781358c378b8 |
| support/budget891.py | 31e2b0e159a8056741e7a715e70cd380ee406cca2c6fa38258b851911f72c9e3 |

补齐的等待边界：每次实际Wait/join均重新取非负dual remaining；hp Wait最多3秒且取整毫秒不超过余量，逐pump join分别裁剪1/3秒cap，monitor/watchdog join也分别裁剪。supervisor的Popen.wait、watchdog join及清退轮询均取消`max(.1,remaining)`下限；无余量仅0 timeout/nonblocking观测，轮询遇任一时钟耗尽立即停止。`cleanup=True`入口即使只有略大于3秒，也不能沿用旧3秒再加后续固定等待。无法证明根或pump退出时记录UNKNOWN及未闭合字段；Job0不能覆盖未assign根或明确未闭合pump证据。总预算/签票expiry及末次写回后的FAIL规则不变，不续窗、不重跑native。

最终 `checks-891-06/RESULT.json`：30项纯离线检查、AST、46项包内SHA PASS。新增用实际Engine.spawn故障分支配模拟HANDLE检验：Create后余量归零时hp Wait=0ms且根未证不放行；cleanup入口4秒而Create后仅0.5ms时也不请求3秒等待；4秒经过3秒root wait后，两个pump join实际参数为1秒、0秒，未闭合线程/根不能据Job0返回RELEASED。每个fake Wait/join回调均断言timeout≤当时刚测的非负余量。具体事件/参数在 `checks-891-06/WAIT-FAULT-TRACE.json`；全部是模拟PID/HANDLE，不是Windows实机结果。

原f49/af7/e817字节保留 `revisions/before-bounded-waits-02`；以该覆盖层叠加未改文件，35项旧索引逐项复现exact，证据 `HISTORY-891-BOUNDED-WAITS-01.json`。checks-891-01至05均保留；before-final-poll-03另保留上一30项版本。没有重新哈希约2GiB外部工具/bank，没有Go/真实Job/服务/网络探针/native负载，未触及792/私有GT或产品源码。

草稿预算仍最小两臂C32/60秒，共120秒负载、总1500秒；仅交组长复核，不自行申请票。磁盘最低21.23GiB与全部保留数据规则沿用，当前快照约22.33GiB，签票前须重算；四臂约32.47GiB当前不满足。原891门禁不证明新诊断树，不换binary、不合SSE892，待组长裁定完整冻结和必要新资格后再准备。
