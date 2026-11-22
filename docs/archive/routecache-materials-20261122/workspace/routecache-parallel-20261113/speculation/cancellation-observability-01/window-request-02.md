# V2 独立起始时钟修复验证窗口（新票请求，不复用01票）

01窗口已正常交回，六个已知PID及后代均终态、39190可绑定，未强杀。四项Go窄命令和12场景功能通过；严格后处理首次失败：测试适配器把Do start/return指向同一变量，12个start被覆盖。源码、二进制、原始日志和失败回执在 evidence/native-01/，无复测。

V2仅修私有API测试适配器：dispatchStamp与returnStamp使用独立变量，并在写出数据前检查独立性/先后。Mock生产计量、所有sleep、业务API、策略0ms、权重、Mock stream03及Root drain01均未改。Backend-only复算12样本/12终态/drop0可信，但完整alignment=false；不以该局部结果替代新验证。

当前V2源码ZIP SHA：1fda6c263718b385f826f0901731072aefbce4dfcdac22c5a2395738f3aca25c。
补丁SHA：93469b222775ba2f2fce66f2dbc04bc101b50e3cd75775190e73a50aa42bd4ec。
539文件新复现：reproduction-v3/REPRODUCTION.json。5项Python测试通过；V2没有再跑Go。

请求新的一次不超过240秒窗口（缓存已暖，-p1/GOMAXPROCS2）。仍用原已审runner：tools/run_window.py，SHA d6db864d2eacd0b4531a0f86ce234eb5f18c55400a757eded5cc0ec58b119091；入口 `python -B tools/run_window.py --grant <新票> --out evidence/native-02`。需要root为 workspace/routecache-parallel-20261113\speculation\cancellation-observability-01、expires_unix、max_seconds≤240、明确实际唤醒；本请求不是授权。

范围仍是一个私有Mock39190、同四场景各三次共12请求、原runner窄回归；不增加fullGo/race/AIPerf/Qdrant/真实模型。严格 `tools/analyze.py --folder evidence/native-02` 必须验证实际DoStart→Mock接收先后、QPC域/频率、全部ID/单位/停止/释放与缺样本门；不使用backend-only放宽标记作为完整通过。首次失败保存新编号并清场交回，不自延票/复测。原01票已消费，不可再用。
