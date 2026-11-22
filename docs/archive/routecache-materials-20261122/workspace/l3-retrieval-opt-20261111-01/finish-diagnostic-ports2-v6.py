"""Link the preserved launch failure to completed env-only ports2 diagnostic arms."""
import importlib.util
import json
from pathlib import Path
import harness as h
import measure_diagnostic_v6 as driver
import integrity_reader_v5 as reader

def read(path):return json.loads(Path(path).read_text(encoding='utf-8-sig'))
def main():
    epoch=h.OUT/'epoch-v6-diagnostic';arm=h.OUT/'aiperf-final-v6-diagnostic-ports2'
    summary=read(h.OUT/'final-v6-diagnostic-summary.json');assert summary['hard_safety_pass'] and summary['diagnostic_only']
    assert not summary['qualification_pass']
    pair=read(arm/'summary.json');execution=read(arm/'execution.json')
    receipts={name:read(arm/name/'receipt.json') for name in ('baseline','gateway')}
    exports={name:read(arm/name/'aiperf/profile_export_aiperf.json') for name in ('baseline','gateway')}
    driver.check_aiperf_pair(pair,execution,receipts,exports)
    before=read(h.OUT/'aiperf-final-v6-diagnostic-01/manifest.json');after=read(arm/'manifest.json')
    for key in ('inputs_sha256','labels_sha256','positive_queries_sha256','gateway_sha256','mock_sha256','aiperf_executable_sha256','options','nodes','concurrency','dispatch_seconds'):
        assert before[key]==after[key],key
    spec=importlib.util.spec_from_file_location('ports2_final_verification',h.OUT/'validate_diagnostic_v6.py')
    validator=importlib.util.module_from_spec(spec);spec.loader.exec_module(validator)
    fingerprint=validator.fingerprint(reader.scroll('opt_n11000_v4_hnsw32',with_vector=True,base_url=h.Q,expected_count=33000))
    assert fingerprint==summary['bank_before']==summary['bank_after']
    driver.write_new(epoch/'post-aiperf-bank-fingerprint.json',dict(before=summary['bank_before'],after=fingerprint,unchanged=True,verification_only=True))
    source=validator.verify_sources(read(h.OUT/'epoch-v6/source-after.json'),h.ROOT)
    binary=h.sha(h.OUT/'bin/candidate-v6-gateway.exe');assert binary==summary['reader_binary_sha256']
    driver.write_new(epoch/'source-final-verification-before-v7.json',dict(source=source,binary_sha256=binary,unchanged=True))
    amendment=epoch/'AIPERF-PORTS2-AMENDMENT.json'
    result=dict(diagnostic_only=True,qualification_pass=False,safety_qualified=False,availability_qualified=False,target_reached=False,
        hard_safety_pass=True,qualification_status='epoch-v6-diagnostic/QUALIFICATION-STATUS.json',
        validation_prefix='final-v6-diagnostic',selection='epoch-v6-diagnostic/selected-profile.json',
        aiperf_output='aiperf-final-v6-diagnostic-ports2',original_failed_launch_retained='aiperf-final-v6-diagnostic-01',
        orchestration_amendment=dict(file=str(amendment),sha256=h.sha(amendment)),
        same_request_pool_workload_models_and_runtime_parameters=True,all_requested_phases_complete=True,
        observed_target_checks=summary['observed_target_checks'],observed_target_checks_pass=summary['observed_target_checks_pass'],
        current_case_availability=summary['current_case_availability'],aiperf_arms=['baseline','gateway'],benchmark_all_checks_pass=True)
    driver.write_new(epoch/'FINAL-RESULT.json',result)
    print(json.dumps(dict(completed=True,diagnostic_only=True,qualification_pass=False,hard_safety_pass=True,bank_unchanged=True,source_unchanged=True)))

if __name__=='__main__':main()
