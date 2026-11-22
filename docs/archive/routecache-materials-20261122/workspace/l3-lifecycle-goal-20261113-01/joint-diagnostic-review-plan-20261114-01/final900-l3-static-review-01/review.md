# 联合900：L3诊断与最终交付小范围静态审查

结论：在本次精确900源点、所读12份文件范围内，未发现新增静态接线阻塞。仅为静态意见，新联合binary尚未构建，Go/正常handler/HTTP/native均NOT_RUN，不转移891/893资格。

源ZIP SHA3e875e4084101fbd877124882425898c8a2f115b3935e27da1796cc9bf96de4f，map SHAa7795759ad72a2b90750b8b5b1cd10c8e89ed493acee33585b19bfe5ced57e64。900个ZIP成员全SHA与map一致；12份快照与当前源/map相符。六份M8诊断相关文件与实际893输入相同；两交叉server/api已按唯一作者冻结源核定。未写联合产品树。

|检查|实际静态证据|结论边界|
|---|---|---|
|OFF门与受控ON|server.go807–811、1749–1751；test_fixture.go112–118|仅env=1、实际RemoteAddr解析loopback、鉴权tenant和对外model为test-时创建trace；OFF不创建对象，写轨迹也判nil。不是全handler零指令/零成本的实测结论|
|两条M8链|semantic.go1480、1539–1549、1579–1589；semantic_reuse_shadow.go295–296、425–464；semantic_diagnostic_v13.go189–192|normal主链和辅助reuse_shadow rawpath不混为enforce；reuse_enforce早返独立admission/guard，粗终因不等于检索失败|
|实际lookup|semantic.go1480 deferred lookup_return|只记录本次lookup实际Hit/Reason/Failed/TimedOut；截断或终态缺失保持UNKNOWN，不反推最终交付|
|overlap选择与迟到查询|server.go859–872；request_execution.go213–219、230–256|upstream已选时不在未join边界读trace；logAccess4837–4838先close/join，再记录actual/selected_outcome与discarded_lookup_hit。lookupHIT和最终cache/upstream选择可不同|
|最终写出|server.go905–914、917–924；cache_handler.go435–472、483–520|响应来源头与最终选择分层；HIT头/日志先于body，服务端写错显式delivery_complete=false，CompleteSemanticDelivery只据写结果；还要客户端完整reader/body成功，不可用HIT头推完整交付|
|opaque/候选边界|semantic_diagnostic_v13.go及cache.md，原M8六文件字节相同|raw64hexID仍按字段摘要，真正digest/scope保留，7scope/精确整数/空-null-缺失语义同原；候选为捕获返回/本地子集，不是全库eligible universe|
|缺项和丢弃|固定128诊断wire界限/显式截断；原导出16/6控制保留原范围|无生产精确drop接口就UNKNOWN，不补0；A候选REJECT不代表请求失败，lookupHIT仍不代表最终采用|

请求关联用实际X-Request-Id/访问记录request_id（server.go723），不能用缓存body里可能复用的response.id猜请求。source映射、证据快照、精确原18top/16新必达叶见同包JSON。原Go18/63只属旧893组件，联合验证有限窗口由既有E2E负责人选择断言，不新增机器轮次。

CFG必须分线：DEFAULT/HANDLER/CAPACITY-FUNCTIONAL来自891公共功能回归，不是R0；DEFAULT queue.10/10权重/3端点、未显式decode_guard；冻结G0 queue.15/6权重/8端点且decode_guard.enabled=true。相同weighted_cost名字不代表同CFG，禁止跨CFG相减性能。真正R0诊断配对由原L3线从G0独立派生，固定capacity/phases/log及其余完整CFG，仅切diag，QueryMemoOFF。工程计划与新controller另行继续，不阻塞本次小审。

UNKNOWN：新联合二进制/动态功能门、M11完整handler两路径和最终客户端交付、race/压力/参数最优、精确生产/丢弃计数及全库候选宇宙、历史161缺失轨迹。单个非流式正常handler用例不能证明流式/重叠全链。需产品整改时交唯一作者90d新revision，不覆盖此冻结图。
