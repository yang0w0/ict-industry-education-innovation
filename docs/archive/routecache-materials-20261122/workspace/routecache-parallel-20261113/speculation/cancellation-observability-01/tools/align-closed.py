"""Recheck existing closed native evidence without changing the completed audit."""
import hashlib
import importlib.util
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
OLD=ROOT.parent
ROUTE=ROOT.parents[2]/'routecache-origin-routing-goal-20261113-01'


def main():
    manifest=json.loads((OLD/'FILES-SHA256.json').read_text('utf-8'))
    script=OLD/'tools/audit.py'
    assert hashlib.sha256(script.read_bytes()).hexdigest()==manifest['tools/audit.py']
    spec=importlib.util.spec_from_file_location('sealed_speculation_audit',script)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    old_summary=json.loads((OLD/'evidence/audit-01/summary.json').read_text('utf-8'))
    inputs=json.loads((OLD/'evidence/audit-01/INPUTS-SHA256.json').read_text('utf-8'))
    assert all(module.input_digest(Path(p))==expected for p,expected in inputs.items()), 'old inputs changed'
    summaries=dict(old_summary['arms'])
    fingerprints={}
    for arm in ['01-G-R0','02-G-WC08','03-G-WC08','04-G-R0']:
        rows,summary=module.audit(ROUTE/'runs/routing-wc08-screen-02'/arm/'gateway','closed-wc08/'+arm,fingerprints)
        summaries['closed-wc08/'+arm]=summary
    report=dict(scope='closed arms only; no new performance claims',arms=len(summaries),requests=sum(a['n'] for a in summaries.values()),
        sampled_nonatomic_mock_inflight_sum_max=max(a['sampled_mock_inflight_sum_max'] for a in summaries.values()),
        missing_remote_event_fields=['receipt_clock','cancel_effective_clock','generation_stop_clock_in_shared_domain','slot_release_clock'],
        peak38_claim='not established by these fourteen arms; sampled aggregate also not simultaneous atomic peak',
        historical_1150_hit_units=old_summary['historical_hit']['output_work_units'],
        request_id_alignment='previous ten arms rehashed; four newer closed arms raw Mock terminal records joined independently',
        summaries={name:dict(n=a['n'],closed=a['closed'],normal_closure=a['all_processes_closed_normally'],
            sampled_nonatomic_inflight_sum_max=a['sampled_mock_inflight_sum_max'],
            stage_arrivals=a['groups']['ALL']['mock_arrivals'],missing_terminal_after_do=a['groups']['ALL']['do_without_remote_record'],
            single_do=True,strict_zero_queue_stop=a['strict_zero_queue_stop']) for name,a in summaries.items()})
    out=ROOT/'evidence/closed-alignment';out.mkdir(parents=True,exist_ok=True)
    for name,data in [('SUMMARY.json',report),('ADDITIONAL-INPUTS-SHA256.json',fingerprints)]:
        (out/name).write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(json.dumps({k:v for k,v in report.items() if k!='summaries'},ensure_ascii=False))


if __name__=='__main__':main()
