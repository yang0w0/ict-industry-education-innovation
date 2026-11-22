"""Recompute historical suite status directly from retained raw receipts/logs."""
import json
import re
from prepare import ROOT, read, save, sha


def main():
    stages = {}
    for stage in ('02', '03'):
        folder = ROOT / 'evidence' / ('original-e2e-' + stage)
        receipt = read(folder / 'RESULT.json')
        text = (folder / 'run-all.log').read_text('utf-8', errors='replace')
        suites = re.findall(r'^\s*\[(PASS|FAIL)\]\s+([^\r\n]+)$', text, re.MULTILINE)[-10:]
        assert len(suites) == 10, (stage, suites)
        stages[stage] = {'result_sha256': sha(folder / 'RESULT.json'),
                         'raw_log_sha256': sha(folder / 'run-all.log'),
                         'gateway_sha256': receipt['gateway_sha256'],
                         'exit_code': receipt['exit_code'],
                         'suites': [{'name': n, 'passed': s == 'PASS'} for s, n in suites]}
        p1 = text[text.find('3/8 P1'):text.find('4/8 P2')]
        stages[stage]['p1_distribution_in_log_order'] = [
            {'backend': name, 'requests': int(count)} for name, count in
            re.findall(r'^\s*(mock-[ab])\s+(\d+)\s', p1, re.MULTILINE)]
        stages[stage]['p1_60_probe_pass_reported'] = bool(re.search(r'\[PASS\][^\n]*60', p1))
    current = ROOT / 'runs/integration-v7-adaptive-01/RESULT.json'
    integration = 'NOT_RUN'
    if current.exists():
        result = read(current)
        integration = ('PASS' if result['functional_gate_passed'] else 'FAIL') if (
            result['source_manifest_sha256'] == sha(ROOT / 'FILES-SHA256.json')) else 'DIFFERENT_VERSION'
    save(ROOT / 'HISTORICAL-MATRIX.json', {
        'stages': stages,
        'classification': [
            {'item': 'v6 structure', 'kind': 'original_archive_defect',
             'evidence': 'Missing 25 documentation/support requirements; real sealed support added, v7 structure passed'},
            {'item': 'v6 P2/P4', 'kind': 'fixture_contract_mismatch',
             'evidence': 'Original tests send tenant headers; fixture now declares only loopback trusted proxy, admin identity remains separate; collector uses model_name=mock'},
            {'item': 'v6 SDK', 'kind': 'isolated_dependency_gap',
             'evidence': 'Frozen CPython3.12 win_amd64 / openai1.109.1 / 17packages / 1357files; v7 SDK13 passed'},
            {'item': 'v7 P1', 'kind': 'probe_exposure_gap_pending_retest',
             'evidence': '60 BYPASS passed; fixed A baseline1/20 then1/20 fails strict decrease; no product regression conclusion from that exposure'},
        ],
        'integration_native_e2e': integration,
        'limits': 'Original run-all defaults cover L1/L2 and protocol/routing/identity compatibility. L3 enabled lifecycle, independent correctness, dual-instance, performance and formal admission require separate owners.'})
    print(json.dumps({k: {'exit_code': v['exit_code'], 'failed_suites': [s['name'] for s in v['suites'] if not s['passed']]}
                      for k, v in stages.items()}, ensure_ascii=True))


if __name__ == '__main__':
    main()
