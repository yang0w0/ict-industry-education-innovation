"""Bind the new model screens and retain failed functional evidence."""
import hashlib
import json
from pathlib import Path

root=Path(__file__).resolve().parent
read=lambda p:json.loads(p.read_text(encoding='utf-8'))
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
screens={}
for name in ['coarse-04','refine-03','fine-04']:
    folder=root/'search'/name
    summary=read(folder/'summary.json')
    execution=read(folder/'execution.json')
    assert execution['exit_code']==0 and execution['spec_sha256']==sha(folder/'spec.json')
    trials=[json.loads(line) for line in (folder/'trials.jsonl').read_text(encoding='utf-8').splitlines()]
    assert len(trials)==summary['trials']
    assert all(r['evidence']=='metadata_simulation_only' and r['native_ttft'] is None and r['service_cpu_per_request'] is None for r in trials)
    screens[name]=dict(summary=summary,execution=execution,spec_sha256=sha(folder/'spec.json'),trials_sha256=sha(folder/'trials.jsonl'))
out=root/'v7-stage'
e2e=read(root/'repository-e2e-03/RESULT.json')
assert e2e['exit_code']==1
report=dict(screens=screens,metadata_request_events=11304,
    native_v7_performance='NOT_RUN',model_plateau_is_not_actual_system_convergence=True,
    functional=e2e,remaining_functional_failure='P1: baseline A1/B19 then A1/B19, all60 BYPASS; strict reduction has no useful exposure in fixed A',
    passed_suites=['structure-gate','go vet','go test (non-race; separate real cache/API race07 passed)','smoke','P2','P3','singleflight','P4','OpenAI SDK13 checks'],
    unsealed_test_only_changes=['tests/p1-routing.ps1 now perturbs baseline high-traffic node, preserving900ms and strict-decrease threshold','docs/interfaces/tests.md'],
    next_commands=['python seal_functional_gate.py functional-test-fix-validation-02 v7-functional-probe',
        'python run_repository_e2e.py repository-e2e-04 v7-functional-probe'],
    SDK_frozen=read(root/'e2e-dependencies-03/FROZEN.json'),adopted=False,goal_status='active',
    pending=['Actual Gref/three discriminant candidates vs contemporaneous G0 and guard-only, fixed query memo off',
        'Real H-to-L lifecycle including deleted-entry reaccess, persistence failures, original-pool ABBA and full healthy drain',
        'Independent paired repetitions3-5, real local refinements/two plateau rounds and scale/grace/decay sensitivity',
        'Memo-only/combined isolation, actual outbound RPC and full resource accounting',
        'Canonical/template-family-disjoint fresh heldout with GT, category denominators and safe fallback losses',
        'Runnable safe partitioned dual-instance validation; shared collection is not implemented',
        'Final selected-profile/report and directD/G formal target by integration owner'])
(out/'FUNCTIONAL-AND-SEARCH.json').write_text(json.dumps(report,indent=2,ensure_ascii=False),encoding='utf-8')
lines=['# v7 新水位语义筛选与功能回归','',
    'H触发后跨周期清理至L的实现通过定向、完整Go构建/测试/结构和真实cache/API race；原模型结果保留，新模型单独执行。','',
    '|阶段|加权配置|不同动作轨迹|Pareto轨迹组|','|---|---:|---:|---:|']
for name,item in screens.items():
    s=item['summary'];lines.append(f"|{name}|{s['weighted_policies']}|{s['distinct_action_traces']}|{s['pareto_trace_groups']}|")
lines+=['','另各保留4对照；八场景11304事件。这里只证明元数据行为与容量/选择，不预测真实P99、CPU、RPC或语义正确率。原生实测/两轮平台/独立留出仍缺，不能据模型排名宣称最优。','',
    '细化代表保留不同方向，不采用：高复用D=.04/L=.799/权重.8,.05,.15；小占用D=1/L=.05/.05,0,.95；中间D=.06/L=.775/.65,.05,.3。仿真高复用代表有1571次容量写拒绝，不能忽略该代价。小容量模型还存在ceil水位/配额离散化，边界不能外推为原生最优。','',
    '原始完整功能run-all第三次执行仅P1失败，其余结构、vet、Go、冒烟、P2、P3、防击穿、P4、SDK全部通过。60个P1探针均BYPASS；基线A1/B19，扰动A后仍A1/B19。下一版只修测试前提：扰动基线流量更多的节点，保留900ms及严格下降判据；此修改尚未测试/封存。','',
    'SDK依赖已隔离冻结，旧pip失败与异常CPU中断原件保留；v7 native Go/二进制不因测试准备改变。','']
(out/'REPORT.md').write_text('\n'.join(lines),encoding='utf-8')
p=root/'handoff-cache.md'
text=p.read_text(encoding='utf-8')
text=text.replace('当前活动树已封存为 `qualified/v6-publication-wait/`','v6阶段源码已封存为 `qualified/v6-publication-wait/`')
text=text.replace('当前 `repository-e2e-03` 正在跑完整功能回归，v7尚未做真实C32/真实低水位/新留出，不能将封存等同于功能全套通过或性能采用。',
    '`repository-e2e-03` 已完整结束，除P1外均通过，详细结果见 `v7-stage/FUNCTIONAL-AND-SEARCH.json`。P1的60次BYPASS通过，但固定低流量A的严格下降判据失败；活动树已有未测的高流量节点选择修正，仅两个M16文件改变，native Go/二进制仍与v7相同。v7尚无真实C32/真实低水位/新留出，不能将封存等同于全套功能通过或性能采用。')
text=text.replace('活动树在 v6 后已有未封存 v7 修复（H 到 L 跨周期状态、显式整数输出格式），目前未跑测试或服务；请勿复制活动树与 v6 混绑。',
    'v7的H到L/整数格式修复已通过原生回归并封存（见v7节）；最新M16探针前提修正仍未测，请勿读取活动树与封存版本混绑。')
text+='''
## v7 新模型与功能回归结果

`v7-stage/REPORT.md` 和 `FUNCTIONAL-AND-SEARCH.json` 绑定新语义 coarse-04/refine-03/fine-04：540/1596/2479个加权配置，另各4对照；新动作轨迹及Pareto详见表。这些只是八场景11304事件的元数据回放，不是实测性能、实际平台收敛或最终留出。旧模型原件保留，不混用排名。高复用代表含容量写拒绝1571，边界/代价均不得隐藏；没有采用参数。

隔离SDK：`e2e-dependencies-03/sdk-packages.zip` / `FILES-SHA256.json` / `FROZEN.json`，CPython3.12 win_amd64、17包、1357个非生成文件；只读复制后在独立runtime逐文件校验，PYTHONDONTWRITEBYTECODE=1。首次缺pip、第二次异常CPU解析器中断、第三次uv成功均留档，未改共享Python环境。

下一空窗验证新的M16探针并再跑原始run-all；然后必须继续Gref/至少三种可区分实测候选、真实生命周期、独立配对/两轮平台、辅助敏感性、memo隔离、新独立留出和可运行分库双实例，不能用当前模型回执替代这些缺失项。
'''
p.write_text(text,encoding='utf-8')
state=read(root/'search-state.json')
state.update(phase='V7_NEW_SCREENS_DONE_P1_PRECONDITION_FIX_PENDING',source_state='Native Go remains sealed v7. After functional-gate archive, only P1/M16 contract have a second untested test-precondition edit.',
    next_action='Peer owns next build/C32 window after explicit release. Light preparation only; next local slot seal/test adaptive P1 and full run-all, then real lifecycle/three candidates using frozen source.')
for item in ['v7 H-to-L and integer-format native checks12/race07 passed and829 source/patch SHA reproduced',
    'v7 new metadata540 coarse/1596 refinement/2479 fine policies screened with four controls each; no actual performance claimed',
    'Supported-source repository-e2e03 passed all suites except P1 exposure precondition; all60P1 probes BYPASS; remaining failure preserved',
    'Isolated SDK17 packages1357 non-generated files frozen; old pip failures/CPU abort preserved, no shared environment writes']:
    if item not in state['completed']:state['completed'].append(item)
state['pending']=report['pending']+['Final M16 adaptive-probe full run-all validation']
(root/'search-state.json').write_text(json.dumps(state,indent=2,ensure_ascii=False),encoding='utf-8')
print(json.dumps(dict(screens={n:v['summary']['weighted_policies'] for n,v in screens.items()},E2E_pass=False,goal='active')))
