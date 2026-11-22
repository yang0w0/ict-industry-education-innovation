"""New pure fixture checks only; no real HTTP, volume, service or ledger calls."""
import copy
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

PREP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PREP/'executor'))
import admit
import build_bindings
import reports


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value), encoding='utf8')
    return {'path': str(path), 'sha256': admit.sha(path)}


def passing(phase):
    direct = phase.endswith('-d')
    duration = 60 if phase.startswith('c64') else 600
    closing={'path':'fixture-closed-'+phase,'sha256':'b'*64}
    value = {'phase_id':phase,'session_nonce':'a'*32,'closing_receipt':closing,
             'integrity_pass': True, 'native_protocol_pass': True, 'remaining_gates': [],
             'all_rows': 100, 'dispatched': 100,
             'denominators': dict(success=100,error=0,timeout=0,cancelled=0,not_dispatched=0),
             'native_duration_seconds': duration, 'peak_concurrency': 64 if phase.startswith('c64') else 32,
             'initialization_inference_count': 4, 'success_rps': 100/duration,
             'output_mock_units_per_second': 10,
             'source_receipts': [{'path': 'fixture-only', 'sha256': 'a'*64},closing,
                                 {'path':'fixture-native-'+phase,'sha256':'c'*64}]}
    for family in ('ttft_ms', 'tpot_ms_per_mock_unit'):
        value[family] = dict(mean=100 if direct else 50, p50=50 if direct else 25,
                             p95=90 if direct else 45, p99=100 if direct else 50)
    return value


def closures(phases):
    return {phase:dict(phase_id=phase,session_nonce='a'*32,state='PASS',all_owned_closed=True,
                       worker_exited=True,stdio_released=True,
                       native_summary_receipt={'path':'fixture-native-'+phase,'sha256':'c'*64}) for phase in phases}


class RootAudit(unittest.TestCase):
    def test_complete_series_and_C64_numerical_scope(self):
        self.assertEqual(reports.report({})['state'], 'NOT_ACCEPTED')
        absent=reports.report({'c32-p1-d':None})
        self.assertEqual(absent['phase_results']['c32-p1-d']['state'],'NOT_RUN')
        values = {phase: passing(phase) for phase in reports.ORDER}
        # C64 integrity is mandatory, its 40/30 numerical result is disclosure.
        values['c64-g']['ttft_ms']['p99'] = 100
        self.assertEqual(reports.report(values,closures(values),copy.deepcopy(values))['state'], 'PERFORMANCE_SERIES_PASS_ONLY')
        self.assertFalse(reports.report(values,closures(values),copy.deepcopy(values))['project_complete'])

    def test_partial_or_invalid_passing_metrics_and_denominators_rejected(self):
        for metric,_ in reports.METRICS:
            bad = passing('c32-p1-d')
            parts = metric.split('.')
            if len(parts)==2: del bad[parts[0]][parts[1]]
            else: del bad[metric]
            with self.subTest(missing=metric):
                with self.assertRaises(RuntimeError): reports.report({'c32-p1-d': bad},closures(['c32-p1-d']))
        for change in ('missing-denominator','denominator-sum','errors','duration','peak','primes','infinite','RPS','source','open-gates'):
            bad = passing('c32-p1-d')
            if change=='missing-denominator': del bad['denominators']['not_dispatched']
            if change=='denominator-sum': bad['all_rows'] = 101
            if change=='errors': bad['denominators'].update(error=1,success=99)
            if change=='duration': bad['native_duration_seconds'] = 599
            if change=='peak': bad['peak_concurrency'] = 31
            if change=='primes': bad['initialization_inference_count'] = 3
            if change=='infinite': bad['ttft_ms']['p99'] = float('inf')
            if change=='RPS': bad['success_rps'] = 999
            if change=='source': bad['source_receipts'] = []
            if change=='open-gates': bad['remaining_gates'] = ['physical replay']
            with self.subTest(change=change):
                with self.assertRaises(RuntimeError): reports.report({'c32-p1-d': bad},closures(['c32-p1-d']))

    def test_phase_or_actual_host_closure_cannot_be_moved_or_assumed(self):
        phase='c32-p1-d'
        for change in ('summary-phase','summary-nonce','host-phase','host-nonce','missing-host','source-ref','unexited','stdio','state','missing-native','native-ref','native-metrics','native-denominator','native-source'):
            value=passing(phase);closed=closures([phase]);native={phase:copy.deepcopy(value)}
            if change=='summary-phase': value['phase_id']='c32-p3-d'
            if change=='summary-nonce': value['session_nonce']='b'*32
            if change=='host-phase': closed[phase]['phase_id']='c32-p3-d'
            if change=='host-nonce': closed[phase]['session_nonce']='b'*32
            if change=='missing-host': closed={}
            if change=='source-ref': value['source_receipts'].pop(1)
            if change=='unexited': closed[phase]['worker_exited']=False
            if change=='stdio': closed[phase]['stdio_released']=False
            if change=='state': closed[phase]['state']='FAIL'
            if change=='missing-native': native={}
            if change=='native-ref': closed[phase]['native_summary_receipt']={'path':'other','sha256':'d'*64}
            if change=='native-metrics': native[phase]['ttft_ms']['mean']=99
            if change=='native-denominator': native[phase]['denominators']['success']=99
            if change=='native-source': native[phase]['source_receipts'].append({'path':'omitted-native','sha256':'e'*64})
            with self.subTest(change=change):
                with self.assertRaises(RuntimeError): reports.report({phase:value},closed,native)

    def package(self, root):
        for relative in ('executor/admit.py','executor/build_bindings.py'):
            target=root/relative;target.parent.mkdir(parents=True,exist_ok=True)
            target.write_bytes((PREP/relative).read_bytes())
        identity={'source_root':'fixture-source', 'config_sha256':'a'*64}
        write(root/'INPUT-IDENTITY.json',identity)
        files={}
        for relative in ('executor/admit.py','executor/build_bindings.py','INPUT-IDENTITY.json'):
            path=root/relative;files[relative]={'bytes':path.stat().st_size,'sha256':admit.sha(path)}
        seal={'schema':'final_acceptance_preparation_package_seal_v1','status':'PREPARED_NOT_ADMITTED','files':files,'identity':identity}
        ref=write(root/'seal.json',seal)
        return {'package_seal':ref,'phase_id':'diag01'},seal

    def test_actual_package_and_exact_pure_builder_result_required(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);template,_=self.package(root)
            with patch.object(admit,'ROOT',root), patch.object(build_bindings,'validate_prepared_template',return_value=True) as derived:
                self.assertTrue(admit.validate_package(template,template['package_seal']['sha256']))
                derived.assert_called_once_with(template,Path(template['package_seal']['path']))
            with patch.object(admit,'ROOT',root), patch.object(build_bindings,'validate_prepared_template',return_value=False):
                with self.assertRaises(RuntimeError): admit.validate_package(template,template['package_seal']['sha256'])

    def test_wrong_seal_changed_builder_source_identity_and_escape_rejected(self):
        for change in ('wrong-seal','builder-drift','source-identity','escaped-member'):
            with tempfile.TemporaryDirectory() as directory:
                root=Path(directory);template,seal=self.package(root);approved=template['package_seal']['sha256']
                if change=='wrong-seal': approved='0'*64
                if change=='builder-drift': (root/'executor/build_bindings.py').write_text('# changed',encoding='utf8')
                if change=='source-identity': seal['identity']={'source_root':'other'}
                if change=='escaped-member': seal['files']['../outside']={'bytes':0,'sha256':'a'*64}
                if change in ('source-identity','escaped-member'):
                    template['package_seal']=write(root/'seal.json',seal);approved=template['package_seal']['sha256']
                with patch.object(admit,'ROOT',root), patch.object(build_bindings,'validate_prepared_template',return_value=True):
                    with self.subTest(change=change):
                        with self.assertRaises(RuntimeError): admit.validate_package(template,approved)

    def test_activation_binding_uses_original_first_stage_not_extra_two_seconds(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);(root/'executor').mkdir();(root/'executor/phase_worker.py').write_text('# fixture')
            now=1800000000*10**9;nonce='a'*32;phase='diag01';roots=['fixture-full-root']
            stock=write(root/'stock.json',{'complete':True,'integrity_passed':True,'errors':[],
                'roots':[{'root':roots[0]}],'exclusions':[], 'gate_bytes':1,
                'finished_at_utc':datetime.fromtimestamp(now/10**9,timezone.utc).isoformat()})
            event={'event':'LOAD_CHARGED_BEFORE_ACTIVATION','charged_seconds':560,'phase_id':phase,'session_nonce':nonce}
            ledger=write(root/'fixture-payment.jsonl',event)
            ledger_line=Path(ledger['path']).read_bytes().splitlines()[0]
            manifest_path=root/'manifest.json'
            pair=[{'phase_id':phase,'kind':kind,'mount_path':str(root/phase/kind),'restricted_sid':'fixture-sid'} for kind in ('data','report')]
            manifest=write(manifest_path,{'status':'MOUNTED_NOT_ACCEPTED','session_nonce':nonce,
                'authoritative_manifest_path':str(manifest_path),'volumes':pair})
            baseline=write(root/'baseline.json',{})
            template={'runtime_admission':'PREP_ONLY','phase_id':phase,'session_nonce':nonce,'fullscope':{'roots':roots,'exclusions':[]},
                      'data_root':pair[0]['mount_path'],'report_root':pair[1]['mount_path'],'files':[]}
            approval={'package_sha256':'a'*64,'measurement_contract':True,'admin_operations':True,'budget_transfer_seconds':2742}
            proof={'decision':'GO','phase_id':phase,'session_nonce':nonce,
                'prearm_memory_samples':[{'at_ns':now-(35-index)*10**9,'available_bytes':14495514624} for index in range(31)],
                'full_inventory':stock,'remaining_growth_bytes':0,'all_backings_counted_once':True,
                'post_precharge_ledger':ledger,'protected_after_transfer':11898,'transfer_seconds':2742,
                'phase_payment':dict(event,ledger_line_sha256=hashlib.sha256(ledger_line).hexdigest()),
                'volume_manifest':manifest,'write_probe_baseline':baseline,'resource_receipts':{},'phase_started_unix_ns':now-5*10**9}
            with patch.object(admit,'ROOT',root),patch.object(admit,'validate_package',return_value=True):
                actual=admit.bind(template,approval,proof,seal_sha='a'*64,now_ns=now)
                self.assertEqual(actual['stage_deadlines_unix_ns']['volume-bind10'],now+5*10**9)
                stale=copy.deepcopy(proof)
                for row in stale['prearm_memory_samples']:row['at_ns']-=3*10**9
                with self.assertRaises(RuntimeError): admit.bind(template,approval,stale,seal_sha='a'*64,now_ns=now)
                proof['phase_started_unix_ns']=now-10*10**9
                with self.assertRaises(RuntimeError): admit.bind(template,approval,proof,seal_sha='a'*64,now_ns=now)


if __name__=='__main__': unittest.main()
