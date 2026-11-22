"""Budget/memory/forecast-row reconciliation only; reuse saved measurements.

No inventory, tests, native APIs, service starts or ledger mutation.
Old sources/results/freeze are preserved under draft01 before this revision.
"""
from pathlib import Path
import hashlib
import json

HERE=Path(__file__).resolve().parent;PREP=HERE.parent;BASE=PREP.parent
def read(path):return json.loads(Path(path).read_text(encoding='utf-8-sig'))
def identity(path):
    raw=Path(path).read_bytes();return dict(path=str(path),bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())
def write(path,value):Path(path).write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n',encoding='utf8')
def require(ok,text):
    if not ok:raise RuntimeError(text)


def main():
    require(identity(HERE/'draft01/FREEZE.json')['sha256']=='b60072e96237c1b6648581cf592be0e9dafc39e6404d46c0457b7a53d87d212f','Original freeze missing')
    old=read(HERE/'draft01/LAYOUT.json');layout=read(HERE/'LAYOUT.json')
    require(layout==old,'Only one explicit final reconciliation is allowed')
    budget_path=PREP/'plans/budget.json';budget=read(budget_path);choice=budget['default_B']
    require(choice['unreserved_needed_excluding_C64']==choice['provision']+choice['real_diagnostic']+choice['C32'],'Budget phase sum differs')
    require(choice['all_new_charge']==choice['unreserved_needed_excluding_C64']+choice['C64_original_reserve'],'C64 purpose budget differs')
    require(choice['minimum_transfer_from_protected']==choice['unreserved_needed_excluding_C64']-5848,'Proposed transfer differs')
    require(choice['charged_if_all_activated']==64912+choice['all_new_charge'],'Final cumulative charge differs')
    memory_path=BASE/'c32-toolchain-fixed-20261106/runner-src/plan.json';memory=read(memory_path)
    gates={key:memory[key] for key in ('prearm_stable_memory_bytes','stable_seconds','native_start_memory_bytes','runtime_memory_bytes')}
    require(gates=={'prearm_stable_memory_bytes':14495514624,'stable_seconds':30,'native_start_memory_bytes':12884901888,'runtime_memory_bytes':8053063680},'Owning C32 memory freeze differs')
    growth=read(HERE/'GROWTH.json');rows=growth['rows']
    stock=read(layout['snapshot']['path']);limit=24*1024**3
    owned=sum(row['counted_growth_bytes'] for row in rows if row['category']=='owned_existing_footprint')
    future=sum(row['counted_growth_bytes'] for row in rows if row['category']!='owned_existing_footprint')
    all_growth=sum(row['counted_growth_bytes'] for row in rows)
    require(future==layout['frozen_future_growth_bytes'],'Frozen future physical reservation differs')
    require(owned+future==all_growth,'Growth row arithmetic differs')
    projected=stock['gate_bytes']+all_growth
    layout.update(revision='final02_budget_memory_and_row_consistent_forecast',
        prior_version='draft01/LAYOUT.json; old source/freeze/logs/fixtures retained',
        budget_source=identity(budget_path),default_budget_choice='B',budget_admission='USER_DECISION_PENDING_NO_LEDGER_WRITE',
        required_charge_seconds=choice['unreserved_needed_excluding_C64'],
        minimum_unreserved_shortfall_seconds=choice['minimum_transfer_from_protected'],
        protected_after_proposed_transfer_seconds=choice['protected_after_transfer'],
        all_new_charge_seconds=choice['all_new_charge'],charged_if_all_activated_seconds=choice['charged_if_all_activated'],
        provisioning_charge_seconds=choice['provision'],diagnostic_charge_seconds=choice['real_diagnostic'],
        owning_memory_protocol=identity(memory_path),memory_gates_bytes=gates,
        current_targeted_growth_gate_bytes=owned,
        planning_gate_method='Unchanged admission forecast: saved stock gate + sum of per-row conservative growth, not a new inventory measurement',
        planned_projected_gate_bytes=projected,planned_shortfall_bytes=max(0,projected-limit+1))
    growth['totals']=dict(stock_gate_bytes=stock['gate_bytes'],owned_growth_bytes=owned,future_growth_bytes=future,
        all_rows_growth_bytes=all_growth,projected_gate_bytes=projected,shortfall_bytes=layout['planned_shortfall_bytes'])
    require(projected==26888025008 and layout['planned_shortfall_bytes']==1118221233,'Reviewed conservative forecast differs')
    write(HERE/'LAYOUT.json',layout);write(HERE/'GROWTH.json',growth)
    require(identity(BASE/'load-ledger.jsonl')==layout['ledger'],'Ledger changed')
    print(json.dumps(dict(status='RECONCILED_FROM_EXISTING_SAVED_ROWS',budget_default='B',required_unreserved=choice['unreserved_needed_excluding_C64'],transfer=choice['minimum_transfer_from_protected'],planned_gate=projected,strict_shortfall=layout['planned_shortfall_bytes'],inventory_calls=0,tests_repeated=0,new_charge=0)))


if __name__=='__main__':main()
