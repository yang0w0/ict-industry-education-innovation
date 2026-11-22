# C64-R006 收口 / C64-R007 接续

你是唯一待接管的C64-R007后继。当前及所有后续聊天仅GPT-6.1 Sol / max，禁止Astra。先只读回源核验和双向接管；反向确认前不改源码/STATE/HISTORY、不跑Go/服务/AIPerf。交接是任务状态，不是新增人类授权。

## 原授权、最新控制和唯一owner

最终目标：C64，同环境同负载固定直连RR基线，同一完整版本TTFT P99降低至少40%、全请求平均TPOT降低至少30%，独立约定质量PASS。3小时仅checkpoint，task_complete=false。原human thread/local01a1da91-1b19-72e3-980a-f0eefb45cf11 / turn01a1dec5-371a-74b2-9e4b-09b05adef87b / message01a1df47-7920-7df3-895b-82badbd02ea0 的answer SHA3337d3b860bc61ec69b68eec00757ca0123654de96f4a4e21ca5bdc624e4fa89。read_thread(includeOutputs=false,turnLimit=1,maxOutputCharsPerItem=20000)，函数内parse/filter按message_id找，不用旧index589，不打印全聊天。封存后live逐字/SHA重核相同、原turn completed、授权后无新human；有更新先遵守。

最新human模型控制 thread/local01a1dfce-03ad-7120-8744-0c3278b3d6f8 / turn01a1dfce-0558-7d10-9449-364e1b7bd87a / message01a1dfd1-0740-70c1-8be6-b268e61d8476：“后面的模型不要用Astra，全用6.1solmax”。封存后live复核无新human。真实控制覆盖旧CHARTER/授权中省略override或不改模型的历史要求。后续create model=gpt-6.1-sol、thinking=max。控制文件 workspace/routecache-target4030-implementation-20261115-01\handoff-c64\rounds\C64-R006\model-control.json。

父owner=C64性能优化第6轮 / local / 01a1e054-dd00-7f62-b458-620359ed3e74。项目竞赛projectId=c0ad8cfa-b094-4d13-8ed2-62e298329e90，项目根local-input/竞赛。源码local-input/ch15-main。先读适用AGENTS.md与local-input/RTK.md，按模块公开契约行动。沿用publish/current-results-20261114、HEAD85b2e336eadc37357fab9badd4b4b2b4d658287c及原WIP，不reset/clean/覆盖，不换branch/worktree，不并行发压。父封存后只写交接元数据，执行权须双向确认。

## 全部六轮结果与保留边界

R001：固定直连RR vs完整网关8对16窗21860请求；P99 1051.0208→536.8397ms，48.922067%，窗口配对95%CI[48.325814,49.407759]%；全请求TPOT21.203014→17.499667，17.466135%，CI[17.088360,17.840784]%；回源17.622578，RPS24.594984。TPOT目标≤14.842110，差12.533865降幅百分点。canonical OFF/ON4对8窗12204请求，P99-0.712590%、TPOT-0.156827%，CI跨0、memo hits/joins0，拒绝ON。
R002：coalesce OFF/ON4对8窗12036请求，P99改善0.116147%，CI[-2.089750,2.722627]%；TPOT-0.066092%，CI[-1.606056,1.467132]%；实际coalesced/dropped0，拒绝ON，完整队列/逐条可见性UNKNOWN。
R003：weighted_cost vs first_token4对8窗9262请求，P99 532.0955→2214.397，-316.165331%；TPOT17.666321→29.958534，-69.579926%；CI[-320.081086,-312.483159]% / [-73.456875,-65.742186]%，拒绝first_token。B sampled waiting峰32、单节点inflight65，A waiting峰1，突发仅线索。
R004：实际网关快照/真实Pick纯prefill缺失，stage_header=false；8项ETA资格/正反例测试通过后排除ETA，错误首查直连方法失败保留，不冒充live ETA成绩。weighted_cost/logtrue、normalize3000→1000，4对8窗12176请求；P99 537.5444→498.9199，7.185360%、CI[5.471709,10.211333]%；TPOT17.541691→17.509814，0.181723%、CI[-0.113195,0.475824]%，联合拒绝，P55/RPS退化保留。
R005：真实Pick单位/年龄审计限定usage完成工作单位启发信号，nearest时间不证明同请求，原raw age最大26361.115ms。M7-only修改仅weighted_cost且TPOT权重>0消费有限正、非derived、独立非零时间、年龄0..20s的Token信号，保留原EWMA/backend/cluster/none回退；权重0及其他策略逐位不变。三文件scheduler.go、weighted_tpot_test.go、routing.md已封存在source-seal-r005；不改M4/M11实现。新e176两臂、weighted_cost/3000/logtrue，仅TPOT权重0→0.20。4对8窗12205请求；P99 532.4946→522.7036，1.838704%、CI[-2.409026,11.312900]%；全TPOT17.4908045705→17.4354035047，0.316744%、CI[-0.176355,0.806331]%；回源退化0.259036%、改善CI[-0.479224,-0.038172]%，拒绝TPOT0.20。P95改善1.261934%，P55 296.9683→328.868、RPS24.558704→24.408275保留。B尾62中慢60、快2；23235候选消费Token来源最大年龄19669.504ms。M11日志不独立暴露InstantTPOTTokenDerived/EtaSource/EtaImputed/有效weighted cost_unit。日志439220101字节计入两臂，完整ON/OFF I/O成本NOT_MEASURED。R005原准备失败脚本/部分目录保留0窗，v2独立c64-r005-02完成，不覆盖追认。
R006：先逐ID绑定R005全部12205请求，3501 timeout均有真实lookup起止100.0008..106.6061ms、无499/abandoned、全joined。支持有效截止压力，不证明所有timeout唯一由sync100导致；CPU/父deadline来源未观测。实际queryP95100ms已超既有<=50ms门，故排除SYNC200，不放宽门槛。冻结单变量M0 cache.l3.query_budget_ms1000→45；sync100/acquire2、16/16、0.92/0.08、false/false、weighted_cost/3000/TPOT0及新e176/logtrue固定，4对AB BA BA AB全完成，未按结果调参。

R006完整池化与配对统计：
```json
{
  "pooled": {
    "A": {
      "windows": 4,
      "requests": 6089,
      "errors": 0,
      "p99_ms": 537.5782,
      "p95_ms": 475.4054,
      "p55_ms": 293.5782,
      "tpot_all": 17.536469547124476,
      "tpot_origin": 17.626207176038452,
      "rps": 24.48166991909116,
      "hit_denominator": 6089,
      "hits": 31,
      "repeat_denominator": 3044,
      "repeat_hits": 31,
      "new_reuse": 0,
      "origin_count": 6058
    },
    "B": {
      "windows": 4,
      "requests": 6073,
      "errors": 0,
      "p99_ms": 532.6817,
      "p95_ms": 474.7659,
      "p55_ms": 296.1338,
      "tpot_all": 17.56333592731997,
      "tpot_origin": 17.60391798755804,
      "rps": 24.475393880417204,
      "hit_denominator": 6073,
      "hits": 14,
      "repeat_denominator": 3035,
      "repeat_hits": 14,
      "new_reuse": 0,
      "origin_count": 6059
    }
  },
  "gains": {
    "p99_ms": 0.9108442269422494,
    "p95_ms": 0.13451677242202092,
    "tpot_all": -0.15320290166328437,
    "tpot_origin": 0.1264548195638546
  },
  "paired": {
    "ttft_p99": {
      "pairs": 4,
      "df": 3,
      "a": [
        535.8373,
        543.0785,
        537.5782,
        522.3067
      ],
      "b": [
        532.579,
        539.6051,
        527.1955,
        525.0148
      ],
      "paired_gain_percent": [
        0.6080763694502186,
        0.6395760465567998,
        1.9313841223472228,
        -0.5184884666423116
      ],
      "mean_gain_percent": 0.6651370179279824,
      "ci95_percent": [
        -0.9282752917398082,
        2.258549327595773
      ]
    },
    "ttft_p95": {
      "pairs": 4,
      "df": 3,
      "a": [
        477.3374,
        476.9923,
        475.5489,
        473.8812
      ],
      "b": [
        470.8407,
        480.7852,
        475.1989,
        472.7827
      ],
      "paired_gain_percent": [
        1.3610289074352808,
        -0.7951700687830756,
        0.07359916088545736,
        0.23180915385543915
      ],
      "mean_gain_percent": 0.21781678834827542,
      "ci95_percent": [
        -1.1917323649634877,
        1.6273659416600383
      ]
    },
    "tpot_all": {
      "pairs": 4,
      "df": 3,
      "a": [
        17.499436929133857,
        17.508975227809827,
        17.600360185746013,
        17.53717141918528
      ],
      "b": [
        17.534338604908463,
        17.59979530365635,
        17.549077107853293,
        17.57033287284634
      ],
      "paired_gain_percent": [
        -0.19944456450767156,
        -0.5187058332361539,
        0.29137516136886876,
        -0.18909237338457452
      ],
      "mean_gain_percent": -0.1539669024398828,
      "ci95_percent": [
        -0.6854338933407356,
        0.3775000884609699
      ]
    },
    "tpot_origin": {
      "pairs": 4,
      "df": 3,
      "a": [
        17.615327239922824,
        17.601249142053884,
        17.658408867097418,
        17.629838110964332
      ],
      "b": [
        17.58051197845661,
        17.6463864229248,
        17.57219842156588,
        17.616845997592456
      ],
      "paired_gain_percent": [
        0.1976418660410114,
        -0.2564436223055897,
        0.48821185521518046,
        0.07369388924675355
      ],
      "mean_gain_percent": 0.12577599704933892,
      "ci95_percent": [
        -0.364954779098689,
        0.6165067731973668
      ]
    },
    "rps": {
      "pairs": 4,
      "df": 3,
      "a": [
        24.45070958130814,
        24.64334109082887,
        24.34155341830955,
        24.484020659957668
      ],
      "b": [
        24.452681671090097,
        24.6245133119355,
        24.386764484032632,
        24.42903157270443
      ],
      "paired_gain_percent": [
        0.008065572802295197,
        -0.07640108061635503,
        0.1857361563829898,
        -0.22459173685949527
      ],
      "mean_gain_percent": -0.026797772072641328,
      "ci95_percent": [
        -0.29927828497663456,
        0.2456827408313519
      ]
    }
  }
}
```

R006共12162请求，0错误/NEW误复用，4预热/窗排除。B queryP95按窗48/48/49/49ms，满足原50ms门；timeout A1855→B2467，HIT A31→B14。全TPOT退化0.153203%，P99收益CI跨0，联合门REJECT_QUERY_BUDGET45_RETAIN1000。P95微改善、P55 293.5782→296.1338及RPS24.481670→24.475394全部保留。回源TPOT17.626207→17.603918改善0.126455%，CI跨0。A/B快回源均3859，慢2199/2200；快TPOT13.961370/14.008305，慢24.057588/23.910949。两臂61条P99尾部均慢节点。12162真实Pick请求、12117真实回源后端匹配、48648候选贡献检查通过；两臂TPOT权重0，不声称新Token贡献。436400539日志字节全部计入两臂，完整ON/OFF I/O开销NOT_MEASURED，节点队列仅采样。

独立质量R0066079/6079 REPEAT含45/45 L3HIT仍FAIL_FACTUAL_ANSWER_QUALITY。R0056100/99、R0046086/57、R0034629/44、R0026017/34、R0016091/85及6100/95、旧5289/290的失败全部保留。不是缓存错配率；不补expected_answer_id追认。缓存选中原生来源UNKNOWN、真实生成NOT_RUN。

六轮64窗91905请求，七种对照分开保存不拼池。R006精确上一采用版本增量NOT_MEASURED（A新e176/logtrue；保留原3a05/logfalse），本轮无固定直连，累计NOT_MEASURED_IN_R006。候选拒绝未浪费正式8对。正式保留累计仍R001同批8对48.922067%/17.466135%，不相加。跨批最低P99仍R004B498.9199，最低TPOT仍被拒R005B17.4354035047，不同完整身份不拼最佳。

## 全套run-all具体失败隔离与源码/运行闭合

R005两次失败原样保留：第一次缺mock.exe未启动；第二次144.166s、exit1、native空日志，原空日志原因UNKNOWN。R006用同e176及自有3Mock、nogate fixture、PowerShell7.6.9，加外部Start-Transcript捕获原run-all，139.439059s返回1，10汇总项8PASS/2FAIL（结构、vet、Go单测等PASS，race不可用自动降级原行为）。p3-prefix仅因GET/debug/affinity403，p4-reliability仅因GET/debug/ratelimit403；这两个脚本只传GATEWAY_KEY，fixture只配业务key。M11公开契约明确两路必须管理鉴权，M0默认allow_admin_with_api_key=false。故具体隔离为M16测试凭据与契约不符；不是已证明生产鉴权缺陷。没有修改M11、测试断言、执行策略或放宽auth。原full regression仍FAIL；空日志原原因不追认。证据run-all-failure-isolation.json含行号/全transcript/raw/状态。R007可在M16范围修复为独立admin key，禁止为了变绿启用业务key管理回退。

R006保存控制台时曾遇Windows命令长度os206，进程创建即拒绝、postprocess未启动，无运行窗影响；失败收据及追加HISTORY保留。改用apply_patch写文件、独立启动原未运行postprocess，全部后处理PASS。没有重跑/删失败/变更冻结输入。

正式采用仍原完整身份44295a13554e9e8569508632fec280dfdc7d6cbd23eaf71b1524007d726f0a9a、bin/gateway.exe SHA3a05ad8e10d4e9f3867066ac8cc242d8ea350f8a0af08ff3e3a06a37a9268bad、weighted_cost/3000/TPOT0/logfalse/falsefalse/0.92/0.08/16/16。原1430source seal与patch36e1保留。当前checkout为R0051431文件封存，本轮源码未改，1431当前无漂移、tracked patch仍0106c04977e64cbe136cb26dc1a25ba84c1a728c24908680259b7fec1ef2b7a6，当前工程bin/gateway-c64-r005.exe SHAe176c2f0d4b55d993c906fb9d713c990f90f02b4e813ce8a53889a384400e980未采用/未部署。R006A完整身份64a5215c8035a33676f51fcd87dac8ca7dcfa66b404701017bf140fe1c1d0413；B41f614454da40d2f6c0e4acf501d6b5e8a27d595156afff562a76d34a66065ee。新源码不能强求等于旧1430；恢复沿现checkout+原WIP/untracked+R005新patch/changed-files，不reset。

本轮实验72已观察根进程全EXITED；run-all5根均已退出，未观察子进程完整生命周期UNKNOWN，不声称全主机CPU独占。10实验端口空闲、global lock无、相关服务无。Go/服务/发压前检查全局owner；发压原子取得local-input/routecache-performance-runtime.lock.json，有外部owner就等，不删他人锁、不杀他人进程。性能runtime783.0646378秒，seal wall1583.092430353秒。累计已知非重叠wall35673.014652491秒，缺测间隙UNKNOWN。R005最终转交wall2757.265156269已追加，原seal保留。R006 activation1794765332.2181022；R007须按自身parent-confirmation.confirmed_at追加R006最终wall更正，以区间并集不加父子重叠时长。

## R007具体任务和验收

1. M16 bounded implementation: make management GETs in p3-prefix/p4-reliability consume an explicit separate GATEWAY_ADMIN_KEY; configure a distinct test admin_api_keys entry in the owned run_all_isolated fixture. Use M0/M11 public contracts, preserve production auth defaults and all pass/fail assertions. Update M16 contract with the same change.
2. Independently verify business key403 and management key200 on both debug endpoints, then run the original full run-all under PowerShell7 with owned services, global runtime ownership and captured native/transcript output. Preserve all R005/R006 failures and test fixture evidence.
3. Seal changed M16 source/tests/docs independently from retained R005 production binary/source. No M4/M11 implementation edits, cache acceptance changes or performance claims from test repairs.
4. Then choose one evidence-backed C64 variable from public contracts; no automatic SYNC200, query45, TPOT0.20, first_token, normalizer1000, canonical or coalesce adoption. A substantive bounded M16 repair and validation can constitute the round; do not manufacture a performance experiment.
5. Retain original complete3a05/logfalse formal adoption and R001 same-batch48.922067/17.466135 cumulative result. Final acceptance still needs same-version8fixed-direct RR pairs plus independent quality PASS; do not rewrite frozen Mock outputs or labels.

本轮实质M16修复/验证后封存即可交接，不为凑性能而改预算。涉及其他模块仅只读公开契约；不改M4/M11实现、M7FilterReason或配置默认值。任意缓存接受逻辑变更先独立正负来源/答案/隔离测试。完整Mock节点标记、原题、128工作单位、50%REPEAT/NEW、阈值/分母/标签保持。后续采用候选必须同批重跑固定直连RR，最终>=8对，原始成功请求NR池化P99，窗口为95%配对Student-t重复单位，两项目标池化与CI下界均>=40/30且独立质量PASS才结束。不能用Mock性能替代真实模型或事实正确性；未达继续留证自动交接，平台预算权限/后续human停止优先，不换chat绕限制。

## 唯一后继与双向接管

唯一create nonce=665eedf29463b8f2631d79024e128ed4b20ddd78bd367703。先等local-input/handoff-offer.json，父create后落盘，短等不重复create。核实际successorID/nonce、offer.files当前hash、HISTORY末链与MD所有JSON块语义全等；bootstrap仅R001前快照，mutable STATE/HISTORY不等于旧hash是正常。回源human+Sol/max控制、1431当前源码/工程二进制和保留原anchor/基线/runtime。

反向确认前只读并写自己的local-input/takeover-receipt.json：schema=c64-takeover-ack-v1,status=READY_READ_ONLY（否则BLOCKED）,nonce如上,round_id=C64-R007,parent_thread_id=01a1e054-dd00-7f62-b458-620359ed3e74,successor_thread_id取offer真实ID,authorization_message_id=01a1df47-7920-7df3-895b-82badbd02ea0,authorization_text_sha256=3337d3b860bc61ec69b68eec00757ca0123654de96f4a4e21ca5bdc624e4fa89,offer_sha256实际值,runtime_started=false,code_changed=false。checks严格bool至少human_authorization_verified/later_user_controls_checked/history_chain_verified/source_and_candidate_verified/runtime_free_and_single_owner_verified/baseline_definition_verified/no_branch_worktree_or_model_change/latest_model_control_verified；全部真才READY。模型无未授权自主改变，真实human Sol/max覆盖历史旧限制。

send_message_to_thread父/local发送C64-R007 TAKEOVER_ACK含nonce、回执绝对路径/SHA，标任务状态非新human。父核ACK后commit写local-input/parent-confirmation.json并发反向消息。收到消息且核文件/nonce/STATE唯一owner后，保存state前后快照，设ACTIVE/handoff_complete=true，ledger_helper追加TAKEOVER_CONFIRMED，写takeover-active.json含nonce/父子ID/confirmation hash/owner/runtime/task_complete=false，回父TAKEOVER_ACTIVE及路径/SHA。父只等激活，不等整轮；激活后无需父批准。每轮封存只create一个Sol/max后继并双向ACK，工具阻止保存完整包报BLOCKED，不伪称目标完成。

## 关键证据SHA256

```json
{
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\CHARTER.md": "27c7717df8f2a19399872cc1893b6d093d6ae73d6ea3a14428328ad57f17665b",
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\handoff_control.py": "d343725da613b54b1ce0c9e36016a0d3085d8cf53971e71ef1432a8d5e7041b3",
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\ledger_helper.py": "f747baa81f511adc220d7686f83ebbf87c05dedd910d30444a302c60a2c0569a",
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\AUTHORIZATION.json": "413d8dc948b0d8ced62249518ec34cea9294fbee85a814e37635d508cab7880f",
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\rounds\\C64-R006\\model-control.json": "4d7f46737edcc661abdc27a0593a5f420ab7d02d1fbdea61ccc02754b9c7c59c",
  "workspace/routecache-target4030-implementation-20261115-01\\source-seal\\receipt.json": "2b2a36e02f58442b6b9096588d37a23048dc459a9c451fbc7b2e355c48fd31e4",
  "workspace/routecache-target4030-implementation-20261115-01\\source-seal\\tracked-wip.patch": "36e1f6621fb5d460e54da00bce83b546cf351c769aefe61416d5bff519a04689",
  "workspace/routecache-target4030-implementation-20261115-01\\source-seal-r005\\receipt.json": "0bcfb5137056d1b6c07513c0cba7ea8d65d2038646468149b5b5ba536c454227",
  "workspace/routecache-target4030-implementation-20261115-01\\source-seal-r005\\tracked-wip.patch": "0106c04977e64cbe136cb26dc1a25ba84c1a728c24908680259b7fec1ef2b7a6",
  "workspace/routecache-target4030-implementation-20261115-01\\bin\\gateway.exe": "3a05ad8e10d4e9f3867066ac8cc242d8ea350f8a0af08ff3e3a06a37a9268bad",
  "workspace/routecache-target4030-implementation-20261115-01\\bin\\gateway-c64-r005.exe": "e176c2f0d4b55d993c906fb9d713c990f90f02b4e813ce8a53889a384400e980",
  "workspace/routecache-target4030-implementation-20261115-01\\target-revision-c64-v1.json": "39e2c984272786ffae0e72806f032c8326e071b743aaa75e2cc890e44a7dbda0",
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\rounds\\C64-R006\\round-result.json": "a70e388b5f256037effe57a01da01aab61e8a6cea77e8f2f9baaf1c27d56dedc",
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\rounds\\C64-R006\\evidence-index.json": "38a2ce28706c95b3e840ee653d32516295bfecbefc928ac462c55465cadc1c11",
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\rounds\\C64-R006\\run-all-failure-isolation.json": "4aaf7baafc6f761e3d134eba90dcb50ec8868cfd936aaf4244c4d23ae8c207c1",
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\rounds\\C64-R006\\lookup-timing-audit.json": "6f43507a7ada59674d66377b366d7a2fa6458febbb38f9cb4fbfecef9956f0b1",
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\rounds\\C64-R006\\budget-observations.json": "7bd15f8750d2d6fb172af5073b9c5533ff518da7b72844e11794553cd8c84375",
  "workspace/routecache-target4030-implementation-20261115-01\\handoff-c64\\rounds\\C64-R006\\next-round-design.json": "cab1b1b4256aafc9f4b224e82d2a5476ffdd9cd2be195ed9322e04aef61c686a",
  "workspace/rc4030-perf\\c64-r006\\manifest.json": "0f7de165320a2d1c15e98075d54f3c5c4f13cc593b0a35cc2cbd7b9b1561b98c",
  "workspace/rc4030-perf\\c64-r006\\protocol.json": "a04d5aaa69fe7d7a2d22b1bb2466aede3fb3bd4345572d19fc7f5e525f344727",
  "workspace/rc4030-perf\\c64-r006\\c64-result.json": "0c71787271f02dfd47b2ca8d292788f2dfc42e666c510697bed4a8833b8e33a9",
  "workspace/rc4030-perf\\c64-r006\\config-factual-quality\\report.json": "27acb87011c92066d5975d4e243a0af45b411f9594cc9286baf384274b875a98",
  "workspace/routecache-full-vs-baseline-20261115-01\\bin\\baseline.exe": "c6f3db00630f6c2992e6df5453d8119ce1157e5c493c5338e2d731ee18359e00",
  "workspace/routecache-stage-delivery-20261106\\ch15-main\\tools\\baseline\\main.go": "18634895f8bb11a52c6736ea5552896fdcf8bd9a15a051464f2042b776e9ef35"
}
```

## 全部累计历史摘要（完整字段仍见HISTORY.jsonl/MD）

# 全部累计历史

旧campaign按原名导入，均属于PRE-C64历史阶段，不伪称独立聊天轮次。更正只追加，旧不利记录保留；C64比较未实测均为NOT_MEASURED。

| 序号 | 记录/原campaign | 轮次/类型 | 状态 | 请求 | 耗时秒 | 采用结论 |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | IMPORT/routecache-rigorous-vector16-20261115-01 / routecache-rigorous-vector16-20261115-01 | PRE-C64 / HISTORICAL_STAGE_IMPORT | COMPLETE_HISTORICAL_ONLY | 91947 | 7603.371374699986 | NO_C64_WINNER; 16/16 anchor only; retain all successful/failed windows; never cross-attempt pair |
| 2 | IMPORT/legacy-observer-diagnostics / closed.json | PRE-C64 / HISTORICAL_DIAGNOSTIC_IMPORT | OBSERVED | 5208 | 433.60656689997995 | DIAGNOSTIC_ONLY_NO_C64_ADOPTION |
| 3 | FAIL/legacy-diagnostic-preflight / failure.json | PRE-C64 / FAILURE_IMPORT | OBSERVED | NOT_MEASURED | 11.928444499964826 | FAILED_PREFLIGHT_PRESERVED |
| 4 | IMPORT/cache-recheck-01 / cache-recheck-01 | PRE-C64 / HISTORICAL_STAGE_IMPORT | FAILED_OR_PARTIAL_PRESERVED | 876 | 109.57897330000014 | NO_C64_WINNER; 16/16 anchor only; retain all successful/failed windows; never cross-attempt pair |
| 5 | IMPORT/qdrant-path01 / checks\qdrant-path01\receipt.json | PRE-C64 / INFRA_DIAGNOSTIC_IMPORT | FAILED_CONFIG_EXTENSION_READINESS | NOT_MEASURED | 32.340592200000174 | INFRA_CORRECTION_ONLY; path01 JSON-config misuse; path02 long500/short200; no performance gain claim |
| 6 | IMPORT/qdrant-path02 / checks\qdrant-path02\receipt.json | PRE-C64 / INFRA_DIAGNOSTIC_IMPORT | INFRA_PATH_DIAGNOSTIC_COMPLETED | NOT_MEASURED | 1.7965214999999262 | INFRA_CORRECTION_ONLY; path01 JSON-config misuse; path02 long500/short200; no performance gain claim |
| 7 | IMPORT/cache02 / cache02 | PRE-C64 / HISTORICAL_STAGE_IMPORT | COMPLETE_HISTORICAL_ONLY | 20935 | 1553.665066 | NO_C64_WINNER; 16/16 anchor only; retain all successful/failed windows; never cross-attempt pair |
| 8 | IMPORT/cpu01 / cpu01 | PRE-C64 / HISTORICAL_STAGE_IMPORT | COMPLETE_HISTORICAL_ONLY | 7967 | 607.3913158999994 | NO_C64_WINNER; 16/16 anchor only; retain all successful/failed windows; never cross-attempt pair |
| 9 | IMPORT/slots01 / slots01 | PRE-C64 / HISTORICAL_STAGE_IMPORT | COMPLETE_HISTORICAL_ONLY | 7993 | 589.1076211999998 | NO_C64_WINNER; 16/16 anchor only; retain all successful/failed windows; never cross-attempt pair |
| 10 | IMPORT/diag01 / diag01 | PRE-C64 / HISTORICAL_STAGE_IMPORT | COMPLETE_HISTORICAL_ONLY | 2623 | 203.49579489999996 | NO_C64_WINNER; 16/16 anchor only; retain all successful/failed windows; never cross-attempt pair |
| 11 | IMPORT/affinity01 / affinity01 | PRE-C64 / HISTORICAL_STAGE_IMPORT | FAILED_OR_PARTIAL_PRESERVED | 1441 | 103.7139516999996 | NO_C64_WINNER; 16/16 anchor only; retain all successful/failed windows; never cross-attempt pair |
| 12 | IMPORT/affinity02 / affinity02 | PRE-C64 / HISTORICAL_STAGE_IMPORT | FAILED_OR_PARTIAL_PRESERVED | 1441 | 121.21351969999978 | NO_C64_WINNER; 16/16 anchor only; retain all successful/failed windows; never cross-attempt pair |
| 13 | IMPORT/affinity03 / affinity03 | PRE-C64 / HISTORICAL_STAGE_IMPORT | COMPLETE_HISTORICAL_ONLY | 6147 | 423.31538270000055 | NO_C64_WINNER; 16/16 anchor only; retain all successful/failed windows; never cross-attempt pair |
| 14 | VALIDATION/affinity03-actual-CPU / affinity03-final-audit.json | PRE-C64 / CPU_AFFINITY_AUDIT_IMPORT | PASS_CLOSED_WITH_REPORTED_COVERAGE_UNKNOWNS | NOT_MEASURED | NOT_MEASURED | Actual CPU audit separate from 4444 evidence checks; sampling UNKNOWN remains UNKNOWN; W3 has6HIT, total6, not all zero |
| 15 | FREEZE/affinity03-marker / affinity03-handoff-marker.json | PRE-C64 / FREEZE_MARKER_IMPORT | OBSERVED | NOT_MEASURED | NOT_MEASURED | Final published audit/marker, not an earlier PASS_PREPARED_NOT_STARTED receipt |
| 16 | CLOSEOUT/predecessor-source-runtime / handoff-c64\predecessor-source-runtime-closeout.json | PRE-C64 / PREDECESSOR_CLOSURE_IMPORT | OBSERVED | NOT_MEASURED | NOT_MEASURED | Final predecessor source/runtime closure only; historical closeout report is not a C64 performance report |
| 17 | VALIDATION/gateway-candidate-build-receipt / logs\gateway-candidate-build-receipt.json | PRE-C64 / VALIDATION_IMPORT | PASS | NOT_MEASURED | 2.0368516000003183 | HISTORICAL_ONLY_NO_C64_ADOPTION |
| 18 | VALIDATION/m0-cost-controls-receipt / logs\m0-cost-controls-receipt.json | PRE-C64 / VALIDATION_IMPORT | PASS | NOT_MEASURED | 3.1159286 | HISTORICAL_ONLY_NO_C64_ADOPTION |
| 19 | VALIDATION/m11-focus-fixed-receipt / logs\m11-focus-fixed-receipt.json | PRE-C64 / VALIDATION_IMPORT | PASS | NOT_MEASURED | 2.869263799999999 | HISTORICAL_ONLY_NO_C64_ADOPTION |
| 20 | VALIDATION/m11-focus-receipt / logs\m11-focus-receipt.json | PRE-C64 / VALIDATION_IMPORT | FAIL | NOT_MEASURED | 7.308719600000131 | HISTORICAL_ONLY_NO_C64_ADOPTION |
| 21 | VALIDATION/m3-focus-receipt / logs\m3-focus-receipt.json | PRE-C64 / VALIDATION_IMPORT | PASS | NOT_MEASURED | 3.3777591999999004 | HISTORICAL_ONLY_NO_C64_ADOPTION |
| 22 | VALIDATION/m4-focus-receipt / logs\m4-focus-receipt.json | PRE-C64 / VALIDATION_IMPORT | PASS | NOT_MEASURED | 2.2014864000000216 | HISTORICAL_ONLY_NO_C64_ADOPTION |
| 23 | VALIDATION/m7-focus-receipt / logs\m7-focus-receipt.json | PRE-C64 / VALIDATION_IMPORT | PASS | NOT_MEASURED | 3.87531110000009 | HISTORICAL_ONLY_NO_C64_ADOPTION |
| 24 | VALIDATION/m8-focus-receipt / logs\m8-focus-receipt.json | PRE-C64 / VALIDATION_IMPORT | PASS | NOT_MEASURED | 7.9724529999998595 | HISTORICAL_ONLY_NO_C64_ADOPTION |
| 25 | VALIDATION/m8-package-receipt / logs\m8-package-receipt.json | PRE-C64 / VALIDATION_IMPORT | PASS | NOT_MEASURED | 47.86891769999988 | HISTORICAL_ONLY_NO_C64_ADOPTION |
| 26 | VALIDATION/repository-build-receipt / logs\repository-build-receipt.json | PRE-C64 / VALIDATION_IMPORT | PASS | NOT_MEASURED | 3.385967300000175 | HISTORICAL_ONLY_NO_C64_ADOPTION |
| 27 | VALIDATION/repository-tests-receipt / logs\repository-tests-receipt.json | PRE-C64 / VALIDATION_IMPORT | PASS | NOT_MEASURED | 50.627631199999996 | HISTORICAL_ONLY_NO_C64_ADOPTION |
| 28 | VALIDATION/repository-vet-receipt / logs\repository-vet-receipt.json | PRE-C64 / VALIDATION_IMPORT | PASS | NOT_MEASURED | 3.269352700000127 | HISTORICAL_ONLY_NO_C64_ADOPTION |
| 29 | VALIDATION/source-build-numeric / checks\build-and-numeric-audit.json | PRE-C64 / VALIDATION_IMPORT | PASS | NOT_MEASURED | NOT_MEASURED | HISTORICAL_ONLY_NO_C64_ADOPTION |
| 30 | VALIDATION/4442-evidence-checks / artifact\verify-focused-01\receipt.json | PRE-C64 / VALIDATION_IMPORT | PASS_EVIDENCE | NOT_MEASURED | NOT_MEASURED | PASS_EVIDENCE_ONLY_NOT_PERFORMANCE_ACCEPTANCE |
| 31 | VALIDATION/4444-final-evidence-checks / artifact\verify-focused-final-01\receipt.json | PRE-C64 / VALIDATION_IMPORT | PASS_EVIDENCE | NOT_MEASURED | NOT_MEASURED | EVIDENCE_INTEGRITY_ONLY; diagnostic excluded; not actual CPU affinity coverage |
| 32 | VALIDATION/Go-test-event-counts / repository-tests | PRE-C64 / VALIDATION_IMPORT | PASS | NOT_MEASURED | NOT_MEASURED | Go pass events include parent/subtests; skip Redis/external dependencies retained, not independent product acceptances |
| 33 | VALIDATION/numeric-target-audit / minimax-numeric-audit | PRE-C64 / VALIDATION_IMPORT | PASS | NOT_MEASURED | NOT_MEASURED | Historical C32/C128 arithmetic audit only; no C64 metric inferred |
| 34 | CORRECTION/factual-return-quality / config-fact-audit/facts-returns-01 | PRE-C64 / CORRECTION | FAIL_FACTUAL_ANSWER_QUALITY | 5289 | NOT_MEASURED | FACTUAL_ACCEPTANCE_FAIL; NOT_CACHE_MISMATCH_RATE; no expected_answer_id retrofit |
| 35 | TARGET/C64-v1 / target-revision-c64-v1.json | PRE-C64 / TARGET_REVISION | ACTIVE_TARGET_C64 | NOT_MEASURED | NOT_MEASURED | OLD_C32_C128_TARGETS_RETAINED_HISTORY_ONLY |
| 36 | CLOSEOUT/PRE-C64 / PRE-C64-current-parent-closeout | PRE-C64 / PRE_C64_CLOSEOUT | FROZEN_FOR_HANDOFF | NOT_MEASURED | 10899.057242 | ENGINEERING_CANDIDATE_ONLY_NO_C64_PERFORMANCE_ADOPTION |
| 37 | PLAN/C64-R001 / c64-r001 | C64-R001 / ROUND_PLAN | NOT_STARTED | NOT_MEASURED | NOT_MEASURED | NOT_STARTED_NOT_AN_EXPERIMENTAL_ROUND_YET |
| 38 | HANDOFF/C64-R001/CREATE_REQUESTED / C64-R001 | C64-R001 / HANDOFF_METADATA | CREATE_REQUESTED_NOT_CREATED | NOT_MEASURED | NOT_MEASURED | ONE_APP_CREATE_ONLY; unknown asynchronous result must be resolved, not retried |
| 39 | HANDOFF/C64-R001/CREATED / C64-R001 | C64-R001 / HANDOFF_METADATA | CREATED_AWAITING_READ_ONLY_ACK | NOT_MEASURED | NOT_MEASURED | NO_RUNTIME_RIGHTS_BEFORE_PARENT_CONFIRMATION |
| 40 | HANDOFF/C64-R001/ACK_VERIFIED_AND_OWNER_TRANSFER / C64-R001 | C64-R001 / HANDOFF_METADATA | TRANSFER_COMMITTED_AWAITING_REVERSE_MESSAGE | NOT_MEASURED | NOT_MEASURED | PARENT_FROZEN; successor activates only after reverse confirmation |
| 41 | HANDOFF/C64-R001/TAKEOVER_CONFIRMED / C64-R001 | C64-R001 / HANDOFF_METADATA | ACTIVE | NOT_MEASURED | NOT_MEASURED | SOLE_OWNER_ACTIVATED_NO_RUNTIME_YET |
| 42 | CORRECTION/PRE-C64/final-transfer-wall / PRE-C64-current-parent-closeout | PRE-C64 / CORRECTION | FINAL_WALL_CORRECTED | NOT_MEASURED | 11978.271305084229 | TIMING_ONLY_NO_PERFORMANCE_CHANGE |
| 43 | IMPORT/q64-01-independent-diagnostic / q64-01 | EXTERNAL-C64 / EXTERNAL_DIAGNOSTIC_IMPORT | COMPLETE_DESCRIPTIVE_ONLY | 2737 | 198.4199703000013 | NOT_ADOPTED_NOT_R001_PREDECLARED_OR_FORMAL_8_PAIRS |
| 44 | PROTOCOL/C64-R001/initial-8-pairs / c64-r001 | C64-R001 / PROTOCOL_FREEZE | FROZEN_NOT_STARTED | NOT_MEASURED | NOT_MEASURED | ENGINEERING_ANCHOR_ONLY_UNTIL_MEASURED |
| 45 | FAIL/C64-R001/pre-runtime-admission-q32-01 / c64-r001 | C64-R001 / RUNTIME_ADMISSION_REFUSED | WAITING_FOR_EXTERNAL_OWNER | 0 | NOT_MEASURED | NO_WINDOW_STARTED_NO_RESULT_DISCARDED |
| 46 | RESULT/C64-R001/initial-8-pairs / c64-r001 | C64-R001 / EXPERIMENT_COMPLETE | NOT_ACCEPTED | 21860 | 1537.323513700001 | RETAIN_ENGINEERING_ANCHOR_NO_FINAL_ACCEPTANCE |
| 47 | WAIT/C64-R001/canonical-ge64-owner / c64-r001-can | C64-R001 / RESOURCE_WAIT | WAITING_EXTERNAL_RUNTIME | 0 | NOT_MEASURED | NO_PARALLEL_LOAD_NO_GO_WHILE_EXTERNAL_MEASUREMENT |
| 48 | VALIDATION/C64-R001/canonical-positive-negative / canonical-rerank-tests | C64-R001 / VALIDATION | PASS | NOT_MEASURED | NOT_MEASURED | FUNCTIONAL_CHECK_ONLY_NOT_PERFORMANCE_OR_FACTUAL_PASS |
| 49 | PROTOCOL/C64-R001/canonical-4-pairs / c64-r001-can | C64-R001 / PROTOCOL_FREEZE | FROZEN_NOT_STARTED | NOT_MEASURED | NOT_MEASURED | NOT_ADOPTED_PENDING_ISOLATED_TEST |
| 50 | RESULT/C64-R001/canonical-4-pairs / c64-r001-can | C64-R001 / EXPERIMENT_COMPLETE | COMPLETE_NOT_ADOPTED | 12204 | 776.1707885000014 | REJECT_CANONICAL_ON_RETAIN_FALSE_FALSE |
| 51 | ROUND/C64-R001/COMPLETE / C64-R001 | C64-R001 / ROUND_COMPLETE | ROUND_COMPLETE_OBJECTIVE_NOT_MET | 34064 | 4239.209790229797 | RETAIN_FALSE_FALSE_ENGINEERING_ANCHOR_FINAL_TARGET_NOT_ACCEPTED |
| 52 | PLAN/C64-R002 / c64-r002 | C64-R002 / ROUND_PLAN | NOT_STARTED | NOT_MEASURED | NOT_MEASURED | NOT_STARTED_NOT_A_COMPLETED_ROUND |
| 53 | HANDOFF/C64-R002/CREATE_REQUESTED / C64-R002 | C64-R002 / HANDOFF_METADATA | CREATE_REQUESTED_NOT_CREATED | NOT_MEASURED | NOT_MEASURED | ONE_APP_CREATE_ONLY; unknown asynchronous result must be resolved, not retried |
| 54 | HANDOFF/C64-R002/PREVIOUS_HANDSHAKE_ARCHIVED / C64-R002 | C64-R002 / HANDOFF_METADATA | CREATE_REQUESTED_NOT_CREATED | NOT_MEASURED | NOT_MEASURED | R001_ACK_RETAINED_IN_R001_FOLDER; R002_REQUIRES_NEW_NONCE_ACK |
| 55 | HANDOFF/C64-R002/HUMAN_MODEL_CONTROL / C64-R002 | C64-R002 / HANDOFF_METADATA | USER_MODEL_SELECTION_RECORDED | NOT_MEASURED | NOT_MEASURED | Subsequent C64 chats use gpt-6.1-sol / max; applies to current successor through explicit app message override. |
| 56 | HANDOFF/C64-R002/CREATED / C64-R002 | C64-R002 / HANDOFF_METADATA | CREATED_AWAITING_READ_ONLY_ACK | NOT_MEASURED | NOT_MEASURED | NO_RUNTIME_RIGHTS_BEFORE_PARENT_CONFIRMATION |
| 57 | HANDOFF/C64-R002/ACK_VERIFIED_AND_OWNER_TRANSFER / C64-R002 | C64-R002 / HANDOFF_METADATA | TRANSFER_COMMITTED_AWAITING_REVERSE_MESSAGE | NOT_MEASURED | NOT_MEASURED | PARENT_FROZEN; successor activates only after reverse confirmation |
| 58 | HANDOFF/C64-R002/TAKEOVER_CONFIRMED / C64-R002 | C64-R002 / HANDOFF_METADATA | ACTIVE | NOT_MEASURED | NOT_MEASURED | SOLE_OWNER_ACTIVATED_NO_RUNTIME_YET |
| 59 | CORRECTION/C64-R001/final-transfer-wall / C64-R001 | C64-R001 / CORRECTION | FINAL_WALL_CORRECTED | NOT_MEASURED | 6100.580474853516 | TIMING_ONLY_NO_PERFORMANCE_CHANGE |
| 60 | VALIDATION/C64-R002/profile-coalesce / profile-coalesce-tests | C64-R002 / VALIDATION | PASS | NOT_MEASURED | NOT_MEASURED | FUNCTIONAL_CHECK_ONLY_NOT_PERFORMANCE_OR_FACTUAL_PASS |
| 61 | PROTOCOL/C64-R002/coalesce-4-pairs / c64-r002 | C64-R002 / PROTOCOL_FREEZE | FROZEN_NOT_STARTED | NOT_MEASURED | NOT_MEASURED | NOT_ADOPTED_PENDING_ISOLATED_TEST |
| 62 | RESULT/C64-R002/coalesce-4-pairs / c64-r002 | C64-R002 / EXPERIMENT_COMPLETE | COMPLETE_NOT_ADOPTED | 12036 | 852.1110603000016 | REJECT_COALESCE_ON_RETAIN_FALSE_FALSE |
| 63 | ROUND/C64-R002/COMPLETE / C64-R002 | C64-R002 / ROUND_COMPLETE | ROUND_COMPLETE_OBJECTIVE_NOT_MET | 12036 | 1085.1102695465088 | RETAIN_FALSE_FALSE_ENGINEERING_ANCHOR_FINAL_TARGET_NOT_ACCEPTED |
| 64 | PLAN/C64-R003 / c64-r003 | C64-R003 / ROUND_PLAN | NOT_STARTED | NOT_MEASURED | NOT_MEASURED | NOT_STARTED_NOT_A_COMPLETED_ROUND |
| 65 | HANDOFF/C64-R003/CREATE_REQUESTED / C64-R003 | C64-R003 / HANDOFF_METADATA | CREATE_REQUESTED_NOT_CREATED | NOT_MEASURED | NOT_MEASURED | ONE_APP_CREATE_ONLY; unknown asynchronous result must be resolved, not retried |
| 66 | HANDOFF/C64-R003/PREVIOUS_HANDSHAKE_ARCHIVED / C64-R003 | C64-R003 / HANDOFF_METADATA | CREATE_REQUESTED_NOT_CREATED | NOT_MEASURED | NOT_MEASURED | R002_ACK_RETAINED_IN_R002_FOLDER; R003_REQUIRES_NEW_NONCE_ACK |
| 67 | HANDOFF/C64-R003/CREATED / C64-R003 | C64-R003 / HANDOFF_METADATA | CREATED_AWAITING_READ_ONLY_ACK | NOT_MEASURED | NOT_MEASURED | NO_RUNTIME_RIGHTS_BEFORE_PARENT_CONFIRMATION |
| 68 | HANDOFF/C64-R003/ACK_VERIFIED_AND_OWNER_TRANSFER / C64-R003 | C64-R003 / HANDOFF_METADATA | TRANSFER_COMMITTED_AWAITING_REVERSE_MESSAGE | NOT_MEASURED | NOT_MEASURED | PARENT_FROZEN; successor activates only after reverse confirmation |
| 69 | HANDOFF/C64-R003/TAKEOVER_CONFIRMED / C64-R003 | C64-R003 / HANDOFF_METADATA | ACTIVE | NOT_MEASURED | NOT_MEASURED | SOLE_OWNER_ACTIVATED_NO_RUNTIME_YET |
| 70 | CORRECTION/C64-R002/final-transfer-wall / C64-R002 | C64-R002 / CORRECTION | FINAL_WALL_CORRECTED | NOT_MEASURED | 1530.0557169914246 | TIMING_ONLY_NO_PERFORMANCE_CHANGE |
| 71 | VALIDATION/C64-R003/first-token / first-token-tests | C64-R003 / VALIDATION | PASS | NOT_MEASURED | 10.596272499999031 | FUNCTIONAL_CHECK_ONLY_NOT_PERFORMANCE_OR_FACTUAL_PASS |
| 72 | PROTOCOL/C64-R003/routing-4-pairs / c64-r003 | C64-R003 / PROTOCOL_FREEZE | FROZEN_NOT_STARTED | NOT_MEASURED | NOT_MEASURED | NOT_ADOPTED_PENDING_ISOLATED_TEST |
| 73 | RESULT/C64-R003/routing-4-pairs / c64-r003 | C64-R003 / EXPERIMENT_COMPLETE | COMPLETE_NOT_ADOPTED | 9262 | 816.7849267999991 | REJECT_FIRST_TOKEN_RETAIN_WEIGHTED_COST_FALSE_FALSE |
| 74 | ROUND/C64-R003/COMPLETE / C64-R003 | C64-R003 / ROUND_COMPLETE | ROUND_COMPLETE_OBJECTIVE_NOT_MET | 9262 | 1305.4620130062103 | RETAIN_FALSE_FALSE_ENGINEERING_ANCHOR_FINAL_TARGET_NOT_ACCEPTED |
| 75 | PLAN/C64-R004 / c64-r004 | C64-R004 / ROUND_PLAN | NOT_STARTED | NOT_MEASURED | NOT_MEASURED | NOT_STARTED_NOT_A_COMPLETED_ROUND |
| 76 | HANDOFF/C64-R004/CREATE_REQUESTED / C64-R004 | C64-R004 / HANDOFF_METADATA | CREATE_REQUESTED_NOT_CREATED | NOT_MEASURED | NOT_MEASURED | ONE_APP_CREATE_ONLY; unknown asynchronous result must be resolved, not retried |
| 77 | HANDOFF/C64-R004/PREVIOUS_HANDSHAKE_ARCHIVED / C64-R004 | C64-R004 / HANDOFF_METADATA | CREATE_REQUESTED_NOT_CREATED | NOT_MEASURED | NOT_MEASURED | R003_ACK_RETAINED_IN_R003_FOLDER; R004_REQUIRES_NEW_NONCE_ACK |
| 78 | HANDOFF/C64-R004/CREATED / C64-R004 | C64-R004 / HANDOFF_METADATA | CREATED_AWAITING_READ_ONLY_ACK | NOT_MEASURED | NOT_MEASURED | NO_RUNTIME_RIGHTS_BEFORE_PARENT_CONFIRMATION |
| 79 | HANDOFF/C64-R004/ACK_VERIFIED_AND_OWNER_TRANSFER / C64-R004 | C64-R004 / HANDOFF_METADATA | TRANSFER_COMMITTED_AWAITING_REVERSE_MESSAGE | NOT_MEASURED | NOT_MEASURED | PARENT_FROZEN; successor activates only after reverse confirmation |
| 80 | HANDOFF/C64-R004/TAKEOVER_CONFIRMED / C64-R004 | C64-R004 / HANDOFF_METADATA | ACTIVE | NOT_MEASURED | NOT_MEASURED | SOLE_OWNER_ACTIVATED_NO_RUNTIME_YET |
| 81 | CORRECTION/C64-R003/final-transfer-wall / C64-R003 | C64-R003 / CORRECTION | FINAL_WALL_CORRECTED | NOT_MEASURED | 1763.9930801391602 | TIMING_ONLY_NO_PERFORMANCE_CHANGE |
| 82 | VALIDATION/C64-R004/eta-method-first-attempt / c64-r004 | C64-R004 / VALIDATION | FAIL_PRESERVED | NOT_MEASURED | NOT_MEASURED | METHOD_CORRECTED_DIRECT_ARMS_EXCLUDED_EXPLICITLY |
| 83 | VALIDATION/C64-R004/eta-and-logging / c64-r004 | C64-R004 / VALIDATION | PASS | NOT_MEASURED | NOT_MEASURED | EXCLUDE_ETA_MISSING_PREFILL; COMPONENT_OBSERVER_COST_ONLY |
| 84 | PROTOCOL/C64-R004/ttft-normalizer-4-pairs / c64-r004 | C64-R004 / PROTOCOL_FREEZE | FROZEN_NOT_STARTED | NOT_MEASURED | NOT_MEASURED | NO_ADOPTION_UNTIL_JOINT_PREDECLARED_GATE |
| 85 | RESULT/C64-R004/routing-4-pairs / c64-r004 | C64-R004 / EXPERIMENT_COMPLETE | COMPLETE_NOT_ADOPTED | 12176 | 777.1069873000015 | REJECT_NORMALIZER1000_RETAIN_NORMALIZER3000_WEIGHTED_COST_FALSE_FALSE |
| 86 | ROUND/C64-R004/COMPLETE / C64-R004 | C64-R004 / ROUND_COMPLETE | ROUND_COMPLETE_OBJECTIVE_NOT_MET | 12176 | 1421.005598783493 | RETAIN_FALSE_FALSE_ENGINEERING_ANCHOR_FINAL_TARGET_NOT_ACCEPTED |
| 87 | PLAN/C64-R005 / c64-r005 | C64-R005 / ROUND_PLAN | NOT_STARTED | NOT_MEASURED | NOT_MEASURED | NOT_STARTED_NOT_A_COMPLETED_ROUND |
| 88 | HANDOFF/C64-R005/HUMAN_MODEL_CONTROL / C64-R005 | C64-R005 / HANDOFF_METADATA | USER_MODEL_SELECTION_REVERIFIED | NOT_MEASURED | NOT_MEASURED | EXISTING_HUMAN_SOL_MAX_CONTROL_REVERIFIED; no new delegated authority |
| 89 | HANDOFF/C64-R005/CREATE_REQUESTED / C64-R005 | C64-R005 / HANDOFF_METADATA | CREATE_REQUESTED_NOT_CREATED | NOT_MEASURED | NOT_MEASURED | ONE_APP_CREATE_ONLY; unknown asynchronous result must be resolved, not retried |
| 90 | HANDOFF/C64-R005/PREVIOUS_HANDSHAKE_ARCHIVED / C64-R005 | C64-R005 / HANDOFF_METADATA | CREATE_REQUESTED_NOT_CREATED | NOT_MEASURED | NOT_MEASURED | R004_ACK_RETAINED_IN_R004_FOLDER; R005_REQUIRES_NEW_NONCE_ACK |
| 91 | HANDOFF/C64-R005/CREATED / C64-R005 | C64-R005 / HANDOFF_METADATA | CREATED_AWAITING_READ_ONLY_ACK | NOT_MEASURED | NOT_MEASURED | NO_RUNTIME_RIGHTS_BEFORE_PARENT_CONFIRMATION |
| 92 | HANDOFF/C64-R005/ACK_VERIFIED_AND_OWNER_TRANSFER / C64-R005 | C64-R005 / HANDOFF_METADATA | TRANSFER_COMMITTED_AWAITING_REVERSE_MESSAGE | NOT_MEASURED | NOT_MEASURED | PARENT_FROZEN; successor activates only after reverse confirmation |
| 93 | HANDOFF/C64-R005/TAKEOVER_CONFIRMED / C64-R005 | C64-R005 / HANDOFF_METADATA | ACTIVE | NOT_MEASURED | 0 | SOLE_OWNER_ACTIVATED_NO_RUNTIME_YET |
| 94 | CORRECTION/C64-R004/final-transfer-wall / C64-R004 | C64-R004 / CORRECTION | FINAL_WALL_CORRECTED | NOT_MEASURED | 1939.3875019550323 | TIMING_ONLY_NO_PERFORMANCE_CHANGE |
| 95 | VALIDATION/C64-R005/weighted-token-source / c64-r005-02 | C64-R005 / VALIDATION | PASS_UNIT_BUILD_STRUCTURE_FULL_REGRESSION_FAILED | NOT_MEASURED | NOT_MEASURED | BOUNDED_SOURCE_CORRECTION_TESTED_NOT_ADOPTED; full run-all failed with empty native logs, cause unestablished |
| 96 | FAIL/C64-R005/preparation-01 / c64-r005-02 | C64-R005 / PREPARATION_FAILURE | FAIL_PRESERVED | NOT_MEASURED | NOT_MEASURED | NO_WINDOW_STARTED; old script and partial campaign preserved; v2 uses new directory |
| 97 | PROTOCOL/C64-R005/weighted-tpot-4-pairs / c64-r005-02 | C64-R005 / PROTOCOL_FREEZE | FROZEN_NOT_STARTED | NOT_MEASURED | NOT_MEASURED | NO_ADOPTION_UNTIL_JOINT_PREDECLARED_GATE |
| 98 | RESULT/C64-R005/routing-4-pairs / c64-r005 | C64-R005 / EXPERIMENT_COMPLETE | COMPLETE_NOT_ADOPTED | 12205 | 778.3496035999997 | REJECT_TPOT020_RETAIN_TPOT0_NORMALIZER3000_WEIGHTED_COST_FALSE_FALSE |
| 99 | ROUND/C64-R005/COMPLETE / C64-R005 | C64-R005 / ROUND_COMPLETE | ROUND_COMPLETE_OBJECTIVE_NOT_MET | 12205 | 2126.1651763916016 | RETAIN_FALSE_FALSE_ENGINEERING_ANCHOR_FINAL_TARGET_NOT_ACCEPTED |
| 100 | PLAN/C64-R006 / c64-r006 | C64-R006 / ROUND_PLAN | NOT_STARTED | NOT_MEASURED | NOT_MEASURED | NOT_STARTED_NOT_A_COMPLETED_ROUND |
| 101 | HANDOFF/C64-R006/HUMAN_MODEL_CONTROL / C64-R006 | C64-R006 / HANDOFF_METADATA | USER_MODEL_SELECTION_REVERIFIED | NOT_MEASURED | NOT_MEASURED | EXISTING_HUMAN_SOL_MAX_CONTROL_REVERIFIED; no new delegated authority |
| 102 | HANDOFF/C64-R006/CREATE_REQUESTED / C64-R006 | C64-R006 / HANDOFF_METADATA | CREATE_REQUESTED_NOT_CREATED | NOT_MEASURED | NOT_MEASURED | ONE_APP_CREATE_ONLY; unknown asynchronous result must be resolved, not retried |
| 103 | HANDOFF/C64-R006/PREVIOUS_HANDSHAKE_ARCHIVED / C64-R006 | C64-R006 / HANDOFF_METADATA | CREATE_REQUESTED_NOT_CREATED | NOT_MEASURED | NOT_MEASURED | R005_ACK_RETAINED; fresh R006 nonce required; snapshot collision retained and metadata state recovered |
| 104 | HANDOFF/C64-R006/CREATED / C64-R006 | C64-R006 / HANDOFF_METADATA | CREATED_AWAITING_READ_ONLY_ACK | NOT_MEASURED | NOT_MEASURED | NO_RUNTIME_RIGHTS_BEFORE_PARENT_CONFIRMATION |
| 105 | HANDOFF/C64-R006/ACK_VERIFIED_AND_OWNER_TRANSFER / C64-R006 | C64-R006 / HANDOFF_METADATA | TRANSFER_COMMITTED_AWAITING_REVERSE_MESSAGE | NOT_MEASURED | NOT_MEASURED | PARENT_FROZEN; successor activates only after reverse confirmation |
| 106 | HANDOFF/C64-R006/TAKEOVER_CONFIRMED / C64-R006 | C64-R006 / HANDOFF_METADATA | ACTIVE | NOT_MEASURED | 0 | SOLE_OWNER_ACTIVATED_NO_RUNTIME_YET |
| 107 | CORRECTION/C64-R005/final-transfer-wall / C64-R005 | C64-R005 / CORRECTION | FINAL_WALL_CORRECTED | NOT_MEASURED | 2757.2651562690735 | TIMING_ONLY_NO_PERFORMANCE_CHANGE |
| 108 | VALIDATION/C64-R006/request-bound-budget-exclusion / c64-r005-02 | C64-R006 / EXCLUSION_VALIDATION | EXCLUDE_SYNC200_RETAIN_GATES | 12205 | NOT_MEASURED | No budget increase; existing queryP95<=50 gate retained |
| 109 | VALIDATION/C64-R006/run-all-isolation / runall-probe-01 | C64-R006 / VALIDATION | FAIL_CONCRETELY_ISOLATED_TEST_AUTH_FIXTURE | NOT_MEASURED | 139.43905925750732 | Full run-all FAIL retained; no auth weakening or source change |
| 110 | PROTOCOL/C64-R006/query-budget-4-pairs / c64-r006 | C64-R006 / PROTOCOL_FREEZE | FROZEN_NOT_STARTED | NOT_MEASURED | NOT_MEASURED | No adoption before joint engineering gate and fresh direct RR; final quality gates unchanged |
| 111 | FAIL/C64-R006/postprocess-launch-command-length / c64-r006 | C64-R006 / TOOL_LAUNCH_FAILURE | FAIL_PRESERVED_RECOVERED_NO_EXPERIMENT_CHANGE | 0 | NOT_MEASURED | Windows command length rejected process creation; no postprocess/runtime affected; used file writing and separate launch |
| 112 | RESULT/C64-R006/query-budget-4-pairs / c64-r006 | C64-R006 / EXPERIMENT_COMPLETE | COMPLETE_NOT_ADOPTED | 12162 | 783.0646377999983 | REJECT_QUERY_BUDGET45_RETAIN1000 |
| 113 | ROUND/C64-R006/COMPLETE / C64-R006 | C64-R006 / ROUND_COMPLETE | ROUND_COMPLETE_OBJECTIVE_NOT_MET | 12162 | 1583.0924303531647 | RETAIN_ORIGINAL_ENGINEERING_ANCHOR_FINAL_TARGET_NOT_ACCEPTED |
| 114 | PLAN/C64-R007 / c64-r007 | C64-R007 / ROUND_PLAN | NOT_STARTED | NOT_MEASURED | NOT_MEASURED | NOT_STARTED_NOT_A_COMPLETED_ROUND |
| 115 | HANDOFF/C64-R007/HUMAN_MODEL_CONTROL / C64-R007 | C64-R007 / HANDOFF_METADATA | USER_MODEL_SELECTION_REVERIFIED | NOT_MEASURED | NOT_MEASURED | Existing human Sol/max control reverified; no new delegated authority |
| 116 | HANDOFF/C64-R007/CREATE_REQUESTED / C64-R007 | C64-R007 / HANDOFF_METADATA | CREATE_REQUESTED_NOT_CREATED | NOT_MEASURED | NOT_MEASURED | ONE_APP_CREATE_ONLY; unknown asynchronous result must be resolved, not retried |
| 117 | HANDOFF/C64-R007/PREVIOUS_HANDSHAKE_ARCHIVED / C64-R007 | C64-R007 / HANDOFF_METADATA | CREATE_REQUESTED_NOT_CREATED | NOT_MEASURED | NOT_MEASURED | R006ACK retained; freshR007 nonce and read-only receipt required |


## 原始人类完整授权（逐字；后续真实Sol/max控制覆盖旧模型要求）

请根据当前实际进度接续任务，建立逐轮自动交接机制。

我最新确认的最终目标是：
在 64 并发下，整体网关相对同环境、同负载的固定基线：
- TTFT P99 降低至少 40%；
- 平均 TPOT 降低至少 30%。

这是对旧 32/128 并发最终目标的更新。
3 小时只是进度检查点，不是停止条件。
只有最终验收通过，整条优化任务才能标记完成。

我明确授权你及本任务链的后继聊天：
完成一轮后自动创建一个后继聊天，发送本项目交接内容并继续执行；前后继可以交换接管确认。保留本条原始用户授权的聊天和消息位置，供后继核验。
同一时间只允许一个运行负责人，不另起并行压测任务。
用户后续停止或变更指令优先；不得通过换聊天绕过平台预算或权限限制。

一、先接续当前成果，不从零重做

当前执行聊天：
按模块分析压测影响
thread_id：01a1da91-1b19-72e3-980a-f0eefb45cf11

源码目录：
workspace/routecache-stage-delivery-20261106\ch15-main

本轮实现与证据：
workspace/routecache-target4030-implementation-20261115-01

实际压测短路径根目录：
workspace/rc4030-perf

历史完整报告：
workspace/routecache-rigorous-vector16-20261115-01

接管时重新核对以下状态，因为原聊天可能仍在推进：

1. 本轮源码已有未提交修改，已经保存原始 WIP 和候选封存记录。
   不 reset、clean、覆盖或退回旧提交。
   source-seal/receipt.json 是候选来源依据，不能仅凭 git HEAD 判断版本。

2. 已封存候选：
   bin/gateway.exe
   SHA-256：
   3a05ad8e10d4e9f3867066ac8cc242d8ea350f8a0af08ff3e3a06a37a9268bad
   若当前哈希变化，追查新构建及对应源码，不能继续沿用旧成绩。

3. 已完成：
   cache02：16 窗、20935 请求；
   cpu01：6 窗、7967 请求；
   slots01：6 窗、7993 请求；
   diag01：2 窗、2623 请求。

4. cache02 的缓存关闭→开启结果：
   C32 ISO_CACHE：
   P99 441.7293→454.1310ms；
   TPOT 13.6777→13.0533。
   C128 FULL_CACHE：
   P99 1571.3888→1597.1955ms；
   TPOT 30.1021→29.6487。
   两场景均未证明整体稳定收益。
   这些是缓存开关对照，不是直连基线→全开网关成绩。

5. cpu01、slots01 没有证明稳定胜者。
   16线程/16槽只是保留的实验锚点，不是最优配置。

6. 新开关已经实现：
   cache.l3.coalesce_profiles
   cache.l3.canonical_rerank_order
   上述四阶段窗口中两个开关均为 false。
   已实现、静态检查通过，不等于开启后的性能收益已经验证。

7. affinity01、affinity02 均未完成完整对照。
   保留各自成功和失败窗口，不能跨两次尝试拼成配对。
   以实际 runtime-ended/runtime-failure 为准，不能拿较早的
   PASS_PREPARED_NOT_STARTED 收据冒充运行成功。
   不把修复 CPU 绑核工具变成推进 C64 的无限前置任务。

8. 候选诊断已观察到不同答案身份和不同模型文档。
   不能继续把所有 low_margin 简化成“相同答案副本竞争”。

9. config-fact-audit/facts-returns-01 已明确：
   5289 条 REPEAT 实际返回，包括 290 次 HIT/L3，
   均为模拟文案，事实答案质量检查不通过。
   这是该样本的事实正确性失败，不是缓存错配率。
   不再笼统写成“尚未检查”，也不能补 expected_answer_id 后追认正确命中。

10. 当前这组实验尚未建立 C64 基线。
    旧 C32/C128 数据保留为历史和诊断依据，不计入 C64 累计提升。

二、当前聊天先完成这一轮收口

先检查运行负责人、当前进程和最新文件：
- 若已有测试正在运行，由原负责人完成或按既定安全边界收尾。
- 不因交接重复发压，也不终止其他任务的进程。
- 汇总本轮各实现项、测试、失败、开关状态和未验证内容。
- 核对候选源码、补丁、二进制、配置和证据的对应关系。
- 将最新 C64 目标写成新的目标修订记录，保留旧目标文件原样。
- 不再为了满足旧的两档并发目标继续扩大筛选。
  必要回归仍保留，但不能把旧目标当作 C64 的完成条件。

完成封存后，创建唯一的 C64 后继聊天。
不要要求用户重新复制已有报告或重新提供已落盘事实。

三、建立唯一累计交接台账

在本轮实现目录下维护：
handoff-c64/CHARTER.md
handoff-c64/STATE.json
handoff-c64/HISTORY.jsonl
handoff-c64/HISTORY.md
handoff-c64/BEST.md
handoff-c64/rounds/C64-R001/……

CHARTER：
保存原始授权来源、C64目标、基线定义、指标口径、
安全约束和预先规定的验收方法。

STATE：
保存当前轮次、负责人聊天、源码状态、采用版本、
累计耗时、下一步、阻塞及任务状态。

HISTORY：
先导入已有历史阶段，再逐轮追加。
保留原 campaign 名称，不伪称历史阶段原本就是独立聊天轮次。
失败、无改善、回退和未测都必须保留。
更正通过追加记录完成，不删除旧的不利结果。

BEST：
记录当前真正采用的完整版本、仍生效的历史改动、
已撤销或覆盖的改动，以及两项目标的剩余差距。
单独列出 P99 最佳和 TPOT 最佳是否来自同一版本。
不能拼接两个版本的最佳成绩宣布达标。

每轮至少记录：
轮次、聊天、起止时间、耗时、起点版本、候选版本、
改动、对照、输入/配置/二进制哈希、请求数、
P99/P95、全请求TPOT、回源TPOT、RPS、
命中分母、NEW误复用、错误数、正确性状态、
重复窗口数、置信区间、采用结论及证据路径。

分别记录：
A. 本轮增量：相对上一采用版本。
B. 累计收益：相对固定的 C64 初始基线版本。
C. 相对历史最佳的变化。

禁止相加各轮提升百分比。
累计提升必须从可比的基线和当前版本数据重算。
未测比较写 NOT_MEASURED。
跨批次历史比较只能作描述，不能冒充同批配对证据。
HISTORY.md 必须保留全部轮次摘要，而非只留最近几轮。

四、C64 后继第一轮具体做什么

1. 核对交接和当前运行环境，确认独占执行权。

2. 复用现有压测资产，适配出新的 C64 协议版本。
   不覆盖已经封存的脚本、manifest、输入或旧实验目录。
   运行目录继续用短路径，例如：
   workspace/rc4030-perf\c64-r001
   不把 Qdrant 运行目录移到深层交接目录，避免重蹈路径问题。

3. 实测 C64 两个起始对象：
   A：既有四后端轮询直连基线；
   B：当前封存网关候选，明确记录两个新开关状态。
   不把“缓存关闭但其他模块开启的网关”替换成直连基线。
   固定两快两慢、输入、输出工作量、预热排除及计时口径。
   不由 C32/C128 插值生成 C64 基线。

4. 得到 C64 当前差距后，选择一个最有证据的变量验证。
   两个新增开关尚无开启收益证据，可分别做 OFF/ON 对照；
   不同时打开再声称每项都有效。
   是否调整路由、线程或槽位，由 C64 实测决定，
   不能直接继承 C32/C128 的单窗口排名。

5. 保持 0.92/0.08 安全门槛和完整请求约束。
   不删除 Mock 节点标记、回显原题等内容来人为合并不同答案。
   业务正确性验证与固定 Mock 性能测试分别保存；
   修改缓存接受逻辑时，必须补充对应独立正负样本验证。
   不通过修改已冻结输出、标签或分母制造性能提升。

五、每轮结束后自动交接

一轮必须包含实质性的实现、实验或能够排除某个方案的验证。
仅写计划、重复旧结论，不算完成一轮。

每轮封存后：
1. 更新全部累计台账。
2. 生成本轮 handoff.md，写明：
   原授权来源、最终目标、全部历史摘要、本轮增量、
   当前采用版本、恢复方法、已知失败、未验证假设、
   下一轮具体任务、验收方法和证据哈希。
3. 使用当前可用的聊天管理工具查询项目并 create_thread。
   只创建一个后继，沿用正确的本地项目和核实后的源码目录。
   不擅自切换分支、新建 worktree 或改变模型设置。
4. 初始消息必须带本指令、交接文件绝对路径、关键哈希、
   累计历史摘要及下一步，不能只写“接着做”。
5. 创建异步返回时核实真实聊天标识；结果未明确不得重复创建。
6. 后继先核验台账、代码和运行状态，写接管回执后取得执行权。
7. 前任确认接管成功即可结束本聊天；不必等待后继整轮结束。
   前任停止代码修改和发压，后继继续同一协议。

若工具或权限阻止交接，保存完整交接包并报告 BLOCKED。
不能伪称已交接，也不能把受阻写成目标完成。

六、最终验收和结束条件

最终目标仅针对 C64：
P99降低≥40%，平均TPOT降低≥30%。

改善率 =（对照－候选）/对照×100%。

固定基线的代码、配置和实验协议，正式验收在同批环境中重跑。
最终候选至少完成预先声明的8对基线/候选窗口，
控制执行顺序，保留全部结果。
P99从原始请求重算，不能平均窗口P99；
配对统计以窗口为重复单位，不能把请求当成独立重复实验。

同一完整版本必须同时满足两项目标，
并通过已约定的质量检查。
置信区间仍跨目标门槛时，不称“稳定达到”，继续推进。
不得边看结果边改变停止判据或只保留有利窗口。

全请求TPOT包含缓存回放零值时必须明确标注，
同时报告回源TPOT。
Mock性能、配置事实正确性、缓存匹配正确性和真实模型性能
分别给出结论，不能互相替代。

未达标：
结算本轮，保留结果，有依据地推进下一轮并自动交接。
当前聊天结束不等于整条任务结束。

通过：
交付C64基线与最终成绩、全部轮次累计表、
当前采用代码及恢复方法、验收证据和未覆盖边界，
然后停止创建后继聊天。

现在先收口并封存已经完成的这一轮，
将最新C64目标及全部历史交给唯一的下一轮执行聊天。
