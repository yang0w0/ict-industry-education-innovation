"""Seal the short-path acceptance and resource-denied ABBA result."""
from pathlib import Path
from datetime import datetime,timezone
import hashlib,json

HERE=Path(__file__).resolve().parent
SUITE=HERE.parent
BASE=SUITE.parent
def read(p):return json.loads(Path(p).read_text(encoding='utf-8-sig'))
def identity(p):
    p=Path(p)
    with p.open('rb') as f:d=hashlib.file_digest(f,'sha256').hexdigest()
    return dict(path=str(p),bytes=p.stat().st_size,sha256=d)
def save(p,v):Path(p).write_text(json.dumps(v,ensure_ascii=False,indent=2,allow_nan=False)+'\n',encoding='utf-8')

def main():
    budget=read(HERE/'budget-receipt.json');diag=read(SUITE/'qdrant-check/result.json')
    audit=read(HERE/'diag-audit.json');cleanup=read(HERE/'process-cleanup.json');gate=read(SUITE/'resource-admission.json')
    assert audit['passed'] and cleanup['passed'] and diag['passed'] and diag['HTTP_nonhealth_calls']==20
    assert not gate['root_admitted'] and gate['verdict']['failures']==['aggregate_early_gate']
    assert identity(BASE/'load-ledger.jsonl')==budget['ledger']
    frozen=read(SUITE/'preparation-readiness.json')
    for r in frozen['frozen_artifacts']:
        actual=identity(r['path']);assert actual['bytes']==r['bytes'] and actual['sha256']==r['sha256'],r['path']
    result=dict(schema='RouteCache_shortpath_real_Qdrant_pass_ABBA_storage_no_go_v1',
        status='QDRANT_PASS_ABBA_NO_GO_STORAGE',path_fix='PASS_OFFLINE_AND_REAL_QDRANT',
        real_Qdrant_acceptance='PASS',collections=1,indexes=8,synthetic_points=8,fixed_restarts=1,
        HTTP_nonhealth_calls=20,HTTP_calls=22,diagnostic_whole_seconds=diag['whole_procedure_seconds_before_terminal_receipt'],
        diagnostic_charge_seconds=250,formal_ABBA='NOT_RUN',formal_ABBA_reservation_seconds=0,formal_ABBA_charge_seconds=0,
        storage_gate_bytes=gate['gate_bytes'],full_ABBA_growth_bytes=2924431086,unchanged_aggregate_early_limit_bytes=25769803776,
        admission_snapshot_shortfall_bytes=1074454,formal_stable_memory='NOT_RUN_AFTER_STORAGE_FAILURE',
        all_four_arms='NOT_RUN',pair_performance_verdict='NOT_EVALUATED',candidate_retention='NO_PERFORMANCE_DECISION_B24_RETAINED',
        guard_updates_after60s='NOT_RUN_UNKNOWN',P50_improvement='UNKNOWN',fast_node_MISS_improvement='UNKNOWN',
        charged_total_seconds=63112,unreserved_seconds=7648,current_active_reservations_seconds=0,
        old_failed_A1_1300_not_refunded=True,old_longpath_explanation='STRONG_INFERENCE_NOT_DIRECT_OS_TRACE',
        frozen_records_verified=len(frozen['frozen_artifacts']),candidate_source_and_binary_unchanged=True,
        race='REUSED_NOT_RERUN',extra_archiving=False,cache_cleanup=False,push=False,deploy=False)
    save(SUITE/'result.json',result)
    report=f'''# 短路径与真实Qdrant验收通过；新ABBA因空间门停止

**路径修复PASS，唯一一次真实Qdrant功能验收PASS；正式ABBA资源NO_GO_STORAGE。** 准入时只读库存gate **22,846,447,144 B**，完整四臂增长 **2,924,431,086 B**，合计 **25,770,878,230 B**，超过原24GiB门25,769,803,776 B **1,074,454 B**。未为这约1MiB缺口忽略、舍入、清缓存、增加归档或减少未来预留。按授权停止，新组A1/B1/B2/A2均未激活，未预留5200秒。

## 四臂指标和去留

| 新臂 | 状态 | 原生发出请求 | TTFT均/P50/P95/P99 | TPOT均/P50/P95/P99 | 成功RPS/Mock单位每秒 | 原生错误数 |
| --- | --- | --- | --- | --- | --- | --- |
| A1 | NOT_RUN | 0（未激活推导） | NOT_RUN | NOT_RUN | NOT_RUN | NOT_CREATED |
| B1 | NOT_RUN | 0（未激活推导） | NOT_RUN | NOT_RUN | NOT_RUN | NOT_CREATED |
| B2 | NOT_RUN | 0（未激活推导） | NOT_RUN | NOT_RUN | NOT_RUN | NOT_CREATED |
| A2 | NOT_RUN | 0（未激活推导） | NOT_RUN | NOT_RUN | NOT_RUN | NOT_CREATED |

没有独立原生计数器或测量窗口，JSON保留null，不能填0ms、0TPOT或0RPS。两配对改善百分比、七项2%保护、同项两对3%收益、P50/快节点MISS、HIT/MISS及60秒后模型更新均 **NOT_EVALUATED/UNKNOWN**。没有调用完整性能判定器，也不将资源失败判为候选性能REJECT。旧组A1继续FAILED_STARTUP，新组A1是NOT_RUN，二者身份未合并。详见[final-metrics.json](postrun/final-metrics.json)/[说明](postrun/final-metrics.md)。B24仍保留，无对直连40%/30%目标的新认证。

## 最小路径修复

完整交付目录为本目录；全新物理formal根为`../ep32/a01..a04`，诊断根为`../eq32/d01`，二者均在原RouteCache库存根内，没有移出扫描范围。通过[physical-path-manifest.json](physical-path-manifest.json)关联，不是只缩短显示名或cwd。

`paths.py`生成实际storage/snapshots/temp绝对路径，`write_qdrant_config`写真实Qdrant YAML后重新读取并`verify_qdrant_config`核对；正式runner和验收调用同一工厂。新storage基路径83字符，旧失败124、旧成功l32fx84。50项路径回归涵盖四臂、诊断、集合、segment、深层索引和原子临时文件/UTF16；四臂实际旧装配类、正常A/B argv、配置与四初始化的离线测试通过。

候选453项来源、正常A/B二进制、Mock、S1、TTL、缓存阈值、Qdrant版本与集合参数均未改；未修改系统长路径策略或全局环境。仅新scope/物理根/必要observer所有权常量及计划初始账本随新组绑定。observer其余字节与98,316,289 B两writer容量不变。原Windows race21项和有效负对照复用，未重复race。实际补丁范围、SHA、diff与干净formal目录证据见[PATH-PATCH-REVIEW.md](postrun/PATH-PATCH-REVIEW.md)、[minimal-patch-identity.json](postrun/minimal-patch-identity.json)。

## 唯一一次真实Qdrant验收

不是健康检查或假HTTP成功：仅启动同一SHA `2a19ab4fa3d127a320f5231e86228174c793d193e0d2ff1507079e3b50a65979` 的Qdrant1.15.1，未启动embedding/reranker/Mock/GW/AIPerf。流程预先固定1集合、8点、8原keyword索引、一次关闭重开、20个非health RPC、240秒共同outer（200work+40cleanup）和128MiB自有存储上限。

- 建集合：原512维/Cosine、default_segment_number1、WAL1MiB；138字节创建body SHA `e0556bf1f90ac07ab42de90fe7f47e6d73ba734e8fd25928d953cec8726afdf8` 与旧请求一致。
- 索引：8个原keyword字段，全部真实PUT/index?wait=true并完成；没有为诊断更改集合索引参数。
- 数据：8个明确synthetic标记的512维单位基向量；重启前后完整payload/向量与8索引均验证，过滤结果1..4、top1=ID1/score1均通过。
- 请求：22个实际HTTP（2health＋20固定业务）全200、响应完整，原始请求/响应和SHA全部保留；没有业务请求重试。
- 路径与重启：实际88个文件SHA通过，最大实际路径248字符，关闭后仅重开一次并读取原数据，最终全部保留于独立eq32；正式ep32四臂仅protocol，未带入synthetic数据。
- 成本：整个过程 **{diag['whole_procedure_seconds_before_terminal_receipt']:.3f}s**，低于240秒。峰值自有文件占用88,676,432 B，低于预注册128MiB；未事后调预算。

完整协议、所有HTTP与有效YAML在[qdrant-check/plan.json](qdrant-check/plan.json)、[result.json](qdrant-check/result.json)、[effective-config.json](qdrant-check/effective-config.json)、http目录；独立复核见[QDRANT-ACCEPTANCE.md](postrun/QDRANT-ACCEPTANCE.md)、[diag-audit.json](postrun/diag-audit.json)。14项合成测试及首轮fixture编码失败记录均保留。

短路径通过证明这个新布局可用。旧长路径失败仍是源码支持的强推断，没有重跑旧长路径，也没有旧失败OS调用的直接trace，不升级为唯一根因已证实。

## 重新准入与停止

诊断前库存/所有权/磁盘/预算门通过，按128MiB有界诊断预测；预留未来ABBA预算的财务空间，没有因此预先授予正式组存储GO。诊断完成后，把真实数据、工具、回执、现有Go缓存和新文件全部加入原库存函数；原13唯一根＋候选工作树和原排除项/硬链接去重不变，底层仍16行root/14唯一根，errors0。

正式预测沿用 **2,924,431,086 B**，包括两B完整guard增量、192MiB报告、64MiB未知增长裕量及49,167,026 B归档临时副本；无未来压缩折扣。reporter预数据容量v2为189,076,632 B≤192MiB，不截断请求、不删除异常。原24GiB、单臂768MiB/1GiB、32GiB硬门等均不变。实际判定为唯一失败`aggregate_early_gate`，详见[resource-admission.json](resource-admission.json)、[完整库存](post-diagnostic-stock.json)。

空间独立失败后，原30秒稳定内存检查没有执行，状态NOT_RUN；没有把单点可用内存冒充其通过。没有创建正式group-reservation、dispatch、窗口或原生进程。准入时缺口1,074,454 B是该非原子快照的真实判定值；收尾文件继续保留，未来任何准入必须重新盘点，不能仅释放这个旧数字就认为足够。

## 预算与退出

250秒沿用既有有限功能探针240+10规则，同原LOAD_CHARGED_BEFORE_ACTIVATION节点、首次Qdrant创建前入账；无AIPerf不等于免费。旧probe的auxiliary时间豁免没有被带入，本次全部restart/cleanup/终态回执均在共同240秒内。正式1300秒/臂计费规则未改。证据和预注册见[BILLING-AND-DIAGNOSTIC-LIMITS.md](BILLING-AND-DIAGNOSTIC-LIMITS.md)、[独立计费审查](reporter/BILLING-AUDIT.md)。

| 账目 | 秒 |
| --- | ---: |
| 开始累计（已含旧A1失败1300、不退款） | 62,862 |
| 本次诊断预留／实际计费／活动余额 | 250／250／0 |
| 新ABBA实际预留／实际计费 | 0／0 |
| 本轮实际新增 | **250** |
| 当前累计／总限额 | **63,112／86,400** |
| 保护／C64预留 | 14,640／1,000 |
| 未预留余额 | **7,648** |

当前账本旧前缀SHA不变，恰追加诊断reserve→charge→closed→reservation closed四条；没有将旧1300重记、退款或把5200预留算作已花。见[budget-receipt.json](postrun/budget-receipt.json)。

两个Qdrant和已记录的两个descendant、实际脚本/venv launcher/监督wrapper共7个精确PID/create_time均核对原进程已退出，存活0/UNKNOWN0。CTRL_BREAK helper返回0、forced=false；Qdrant控制退出码0xc000013a原值保留，不冒充正常0或语义排空。重开后完整读回才是本次持久化可用证据。继承control helper本身无历史PID记录，只有同步run返回0，不补造身份。见[process-cleanup.json](postrun/process-cleanup.json)。

旧失败组、归档回执、旧结论和原SHA清单全部保留；217项旧证据、682项新冻结记录及候选身份再次核对。没有额外归档、清缓存、迁出库存、操作MC/其它任务、Git提交/推送、部署或替换B24。本轮到此按门禁停止，不自动开启下一轮。
'''
    (SUITE/'RESULT.md').write_text(report,encoding='utf-8')
    (SUITE/'NEXT-STEP-PROMPT.md').write_text('''仅供下一次明确指令使用，本文件不授权操作：

只读审查shortpath本次NO_GO_STORAGE的库存与新增收尾文件，形成最小、可恢复、逐文件的空间方案；缺口以重新测得的真实库存为准，不沿用1,074,454字节旧快照。保留已通过的真实Qdrant验收数据、旧FAILED_STARTUP组、未激活的ep32新组及全部失败证据。不删除、迁出、归档、清缓存、改门槛、发压或预留预算；给具体清单后等待我批准。候选源码/正常二进制和裁决v2保持不变。
''',encoding='utf-8')
    artifacts=[identity(p) for p in sorted(SUITE.rglob('*')) if p.is_file() and p!=SUITE/'evidence-index.json' and '__pycache__' not in p.parts]
    physical=[identity(p) for root in (BASE/'eq32',BASE/'ep32') for p in sorted(root.rglob('*')) if p.is_file() and '__pycache__' not in p.parts]
    refs=[identity(BASE/'c32-online-epochs-execution-20261106/evidence-index.json'),
        identity(BASE/'c32-online-epochs-execution-20261106/RESULT.md'),
        identity(BASE/'c32-online-epochs-candidate-20261106/source-identity.json'),
        identity(BASE/'c32-online-epochs-abba-20261106/adjudication/freeze-v2.json')]
    save(SUITE/'evidence-index.json',dict(schema='shortpath_real_Qdrant_PASS_ABBA_NO_GO_evidence_v1',at_utc=datetime.now(timezone.utc).isoformat(),
        entrypoint=str(SUITE/'RESULT.md'),status=result['status'],artifacts=artifacts,artifact_count=len(artifacts),artifact_bytes=sum(x['bytes'] for x in artifacts),
        physical_run_files=physical,physical_run_file_count=len(physical),physical_run_bytes=sum(x['bytes'] for x in physical),references=refs,ledger=budget['ledger']))
    print(json.dumps({'status':result['status'],'artifacts':len(artifacts),'physical_files':len(physical),'physical_bytes':sum(x['bytes'] for x in physical),'spent':63112,'unreserved':7648}))

if __name__=='__main__':main()
