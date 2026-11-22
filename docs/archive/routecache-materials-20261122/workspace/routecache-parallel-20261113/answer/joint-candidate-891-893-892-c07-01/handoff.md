# 891 + 893 + SSE892 + C07 联合候选

状态：**实际联合产品source已900路径；新联合binary NOT_BUILT，Go/build/test/gofmt/HTTP/服务/native均NOT_RUN。** 这里只完成授权的离线合并、配置和封包，不消费任何票，不继承四输入或P06资格。

入口为 `FINAL-CANDIDATE-RECEIPT.json`，精确产品map为 `delivery/FILES-SHA256.json`，源码为 `source/` 与 `delivery/source.zip`。`SOURCE-MAP.json` 逐文件记录来源与SHA，`SOURCE-DELTA.json` 记录实际计数：相对891，871文件原样、20修改、9新增、0删除，合计900。四输入差异6/5/20、交叉仅server.go与api.md；898单方/基线文件原字节，2交叉文件逐处合并。`PRELIMINARY-SOURCE-MAP.json` 仅是898+2待合并的早期历史，不是当前源图。

server.go为11+4段共同保留的5149行LF纯三方结果，SHA b8bdc21f6f3ee2acbdde779e9f69c92f0dca2d57cb50fefc2fdfa5ea6c202372。api.md保留两侧内容及同点两条变更记录，另加明确联合边界的说明；这是唯一额外接口文字，无额外Go修改。逐段算法/坐标/差异见 `MERGE-OPERATIONS.json`、`merge-diffs/`；普通stream、replay/subscriber、真实cleanup、终态账户、单次Do/retry/cancel/write callback的静态交互判断及真实源点见 `SEMANTIC-MERGE.md`、`SEMANTIC-SOURCE-POINTS.json`。

完整功能CFG在configs：

- `DEFAULT-CFG.json` 来自891-04公共run-all CONFIG-PREPARED，显式capacity OFF、QueryMemo OFF、phases OFF。
- `HANDLER-CFG.json` 是单公开矩形事实seed/probe功能样本，capacity固定ON、phases固定OFF、log_decisions固定true；L3诊断仅env按OFF/ON/ON/OFF反序切换，共1事实/8业务请求。正常POST /v1/chat/completions，受控origin/embed/rerank/Qdrant协议Mock；不是真实Qdrant/ANN/模型验证。
- `CAPACITY-FUNCTIONAL-OFF/ON.json` 两臂共同phases/scalar ON、同log=true，仅capacity字段不同，但它们仍是公共功能fixture，不能当R0工程性能/成本配置。
- `FIELD-DIFFS.json` 给出完整逐字段差异与单因素约束；`PAIRING-CONTRACT.json` 固定计划argv、环境、请求/重置/可见性与编译前边界。实际joint argv/生效CFG尚未观察。

**来源纠正已经落实。** 以上不是工程R0：公共回归reference的queue=0.10、十权重/含tpot和decode项、3配置端点、decode_guard未显式；工程G0 SHA657f04…的queue=0.15、六权重、8配置端点、显式decode_guard=true。`configs/LINEAGE-CORRECTION.json` 保存实际差异，不能因同名weighted_cost混用或跨CFG相减。真正R0容量/诊断工程配对由原L3工程线在既有计划目录从冻结G0独立派生；本包不新增工程线或机器轮次。产品源默认示例另按原字节保存在configs/SOURCE-DEFAULT-EXAMPLE.yaml，不冒充已展开环境变量的运行配置。

893-only handler准备包及其3b0…binary保留原样，只作为输入/参考，不能用作joint构建。`public-case/` 仅复制公开输入、oracle、未运行报告模板和既有控制引用；原client/fixture脚本硬绑893，不能直接改指联合source。E2E唯一负责人负责新控制器及新binary绑定。

P06在 `fixtures/P06/` 独立双manifest：原两overlay字节+原BINDING/98b联合计划、独立OVERLAY-MANIFEST，以及绑定新joint ZIP/map的JOINT-SOURCE-BINDING。两测试不计产品900，原run_once不改/不复用，原P06资格不转移。98b待最终map/server/api只读复核兼容；capacity ctx/trace/token另由capacity fixture族覆盖。不得用P06证明其未覆盖的容量契约。

依赖/输入/负载边界见 `DEPENDENCY-INPUT-WORKLOAD-BINDINGS.json`：go.mod/go.sum与891原字节一致，引用冻结SDK/modcache/support清单，未重新验证整套运行依赖；当前具体负载仅该公开单事实反序功能样本与独立fixture族。未读/导入792私有GT或大库，不宣称整库eligible或泛化。未来运行仍需E2E按新窗口核查私有依赖、精确CFG/初库/输入、实际binary及完整原始证据。

四原输入、所有旧草案/回执/封条不改；900源唯一产品作者为原891整合人/892作者90d。L3、路由与P06原作者仅只读复核；控制器唯一写入者为原E2E负责人01a1d356-9a61-7e83-856d-6fbbf3f7fe90。此封包同时交缓存组长、验证组长和该E2E负责人，机器/编译由总协调另衔接新票。
