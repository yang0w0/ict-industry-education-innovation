"""Record explicit user steering; retain the historical calendar deadline."""
import hashlib,json,time
from pathlib import Path
B=Path(__file__).resolve().parents[1]
def read(p):return json.loads(Path(p).read_bytes())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
ap=B/'main/calendar-continuation-user-authorization-v1.json'
p=B/'protocol.json';m=read(p)
record=dict(schema='pd31_calendar_continuation_user_authorization_v1',user_authorized=True,
    user_response='保持全部门槛，继续到三轮完成（可跨天）',recorded_unix_ns=time.time_ns(),
    original_deadline_local=m['deadline_local'],original_deadline_utc=m['deadline_utc'],
    base_formal_protocol_sha256=sha(B/'c/formal-protocol-v2.json'),
    only_calendar_deadline_extended=True,until_target_qualified_rounds=3,
    targets=dict(first_nonempty_content_ttft_p99_reduction=.5,pre_registered_NEW_generation_window_tpot_p99_reduction=.3),
    hard_limit_bytes=1073741824,early_stop_bytes=805306368,finish_reserve_bytes=67108864,
    every_face_formal_seconds=600,every_face_formal_count=14400,every_face_NEW_count=7200,
    window_activation_still_explicit=True,ordinary_entry_enabled=False,
    unchanged='All inputs, Mock curves, output range, source proof, zero wrong reuse, successful denominators and all failures; per-window wall/stop/drain budgets retained.')
with ap.open('x',encoding='utf-8') as f:json.dump(record,f,ensure_ascii=False,indent=2)
ref=dict(path=str(ap),sha256=sha(ap))
m['calendar_continuation_authorization']=ref
m['calendar_policy']='explicit_user_authorized_until_three_target_qualified_rounds; historical deadline fields retained'
p.write_text(json.dumps(m,ensure_ascii=False,indent=2),encoding='utf-8')
lp=B/'main/day-ledger.json';l=read(lp);l['calendar_continuation_authorization']=ref;l['historical_deadline_utc_retained']=True;l['updated_unix_ns']=time.time_ns()
lp.write_text(json.dumps(l,ensure_ascii=False,separators=(',',':')),encoding='utf-8')
print(json.dumps(dict(authorization=str(ap),historical_deadline_retained=True,all_performance_and_resource_gates_unchanged=True)))
