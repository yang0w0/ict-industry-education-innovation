"""Independent, read-only billing evidence; never appends ledger or spawns."""
from pathlib import Path
from datetime import datetime,timezone,timedelta
import hashlib,json

HERE=Path(__file__).resolve().parent
BASE=HERE.parents[1]
def identity(p):
 with p.open('rb') as f:sha=hashlib.file_digest(f,'sha256').hexdigest()
 return {'path':str(p),'bytes':p.stat().st_size,'sha256':sha}
def main():
 ledger=BASE/'load-ledger.jsonl';before=identity(ledger);rows=[json.loads(l) for l in ledger.read_text(encoding='utf-8-sig').splitlines() if l.strip()]
 charged=22402+sum(r['charged_seconds'] for r in rows if r.get('event')=='LOAD_CHARGED_BEFORE_ACTIVATION')
 assert charged==62862 and next(r['charged_total_seconds'] for r in reversed(rows) if 'charged_total_seconds' in r)==charged
 inputs=[BASE/p for p in ('phase_log_functional_probe_v2.py','review_phase_log_functional_probe_v2.py','bench.py','admission.py','c32-toolchain-fixed-20261106/runner-src/lifecycle.py','c32-online-epochs-execution-20261106/postrun/budget-receipt.json')]
 scenarios={}
 for fee in (250,1300):
  after=charged+fee;scenarios[str(fee)]={'diagnostic_fee_seconds':fee,'charged_after_diagnostic':after,'unreserved_after_diagnostic':86400-after-14640-1000,'charged_after_additional_ABBA_5200':after+5200,'unreserved_after_diagnostic_and_ABBA':86400-after-5200-14640-1000}
 result={'schema':'independent_finite_Qdrant_billing_audit_v1','at_beijing':datetime.now(timezone(timedelta(hours=8))).isoformat(),'scope':'read-only evidence and predeclared billing recommendation; no activation or ledger mutation','conclusion':'250_APPLICABLE_TO_NEW_FUNCTIONAL_SCOPE_IF_WHOLE_PROCEDURE_IS_WITHIN_240_SECONDS_INCLUDING_CLEANUP','does_not_change_billing_node':True,'existing_node':'bench.event LOAD_CHARGED_BEFORE_ACTIVATION; bench.charged sums charged_seconds','not_permission_to_reprice_formal_arm':True,
 'evidence':[{'path':'phase_log_functional_probe_v2.py','lines':[27,383,386],'finding':'existing functional scope CHARGE250, appended before start_dependencies with no refund'},
 {'path':'phase_log_functional_probe_v2.py','lines':[287,405,406],'finding':'historical240 was native-only outer and auxiliary wall forecast2000; cannot copy that excluded-wall semantics for the new total240 procedure'},
 {'path':'bench.py','lines':[55,58,94,100],'finding':'same append-only event node and sum-based charged total; no universal1300 minimum in billing node'},
 {'path':'c32-toolchain-fixed-20261106/runner-src/lifecycle.py','lines':[6,10],'finding':'formal600s arm uses180 startup+780 native+330 cleanup=1290, precharge1300; remains unchanged'}],
 'preactivation_conditions':['One fixed Qdrant-only acceptance procedure including its one restart, no Gateway/Mock/AIPerf performance traffic.','Single total outer240 seconds from first activation through final cleanup, with finite request/startup deadlines and cleanup reserved within240.','Freeze new functional scope/identity/procedure/deadlines before any spawn; append250 before first activation under existing exclusive dispatch/ledger convention.','Keep full250 on failure, no refund, no retry, no free dependency startup/restart; no retroactive use of250 to reprice oldA1.','If total240 including cleanup is not implemented or cannot be supported by the actual fixed procedure, choose1300 before activation and re-run admission; do not silently extend250 scope.'],
 'ledger_as_observed':before,'current_before_diagnostic':{'charged_seconds':charged,'limit':86400,'protected_seconds':14640,'C64_reserved_seconds':1000,'unreserved_seconds':7898},'conditional_budget_scenarios':scenarios,'old_failed_A1_charge_1300_retained':True,'diagnostic_user_cap_seconds':1300,'new_charge_from_this_audit':0,'new_reservation_from_this_audit':0,'processes_started':0,'input_identities':[identity(p) for p in inputs]}
 assert identity(ledger)==before
 (HERE/'billing-audit.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
 text='''# 独立计费审查（未激活）

结论：这次Qdrant-only固定功能验收可在现有计费节点使用250秒，条件是**整个程序含首次启动、一次固定重启、验证及最终cleanup均纳入240秒总outer**，在首次activation前同一append-only账本节点预扣250，失败保留全额且不重试。无需修改bench.event/charged或旧性能臂规则。

已有phase_log_functional_probe_v2.py:27、383–386明确使用250并在start_dependencies前写LOAD_CHARGED_BEFORE_ACTIVATION；bench.py:55–58、94–100只追加事件并累加charged_seconds，没有全局1300最低额。相反，lifecycle.py:6–10的1300对应600秒性能臂的1290秒完整生命周期，不能把这类性能臂改价为250。

关键差异：旧functional程序的240是native outer，另列auxiliary_wall_forecast2000（phase_log_functional_probe_v2.py:287、405–406）。旧程序不是“所有setup/cleanup已在240内”的证明。新验收必须真正把全部wall和cleanup收进240；若实际实现仍排除aux wall或无法支持这个有限程序，应在首次激活前选1300并重做准入，不能开始后无声延时或改价。该条件由root对实际验收程序定稿，本审查不执行它。

本次账本只读核对：累计62862/86400，保护14640，C64预留1000，未预留7898。250验收后分别为63112/7648，再预扣5200 ABBA后为68312/2448；若选1300验收，则64162/6598，再ABBA后69362/1398。以上均是条件算例，不是实际新增扣账；独立账本SHA、源证据SHA见JSON。旧A1失败的1300不退，不改写旧失败。

本轮审查未启动进程、未发HTTP、未运行诊断、未预约或修改账本。user诊断上限1300不代表可循环做多个250程序；本授权只是一套预先冻结的固定程序，含一次固定restart。
'''
 (HERE/'BILLING-AUDIT.md').write_text(text,encoding='utf8')
 print(json.dumps({'conclusion':result['conclusion'],'current':result['current_before_diagnostic'],'scenarios':scenarios,'ledger_unchanged':True},ensure_ascii=False))
if __name__=='__main__':main()
