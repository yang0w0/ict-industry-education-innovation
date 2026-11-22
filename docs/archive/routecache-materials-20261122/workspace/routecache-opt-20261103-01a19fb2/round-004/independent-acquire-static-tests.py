"""Tiny offline controller review; never launches services or native load."""
import copy
import hashlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE))
FILES = ('acquire_timeout_diagnostic.py', 'acquire_timeout_diagnostic_runner.py',
         'acquire_timeout_diag_verify.py', 'test_acquire_timeout_diagnostic.py')


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    before = {name: digest(BASE / name) for name in FILES}
    import acquire_timeout_diagnostic as driver
    import test_acquire_timeout_diagnostic as owner

    selected = [name for name in unittest.defaultTestLoader.getTestCaseNames(owner.AcquireDiagnostic)
                if name not in ('test_two_gateway_full_chain_and_new_reuse_guard',
                                'test_second_gateway_missing_id_or_snapshot_failure_is_not_direct')
                and not any(part in name for part in ('schema', 'slot_stats', 'workflow_observation'))]
    suite = unittest.TestSuite(owner.AcquireDiagnostic(name) for name in selected)
    output = io.StringIO()
    result = unittest.TextTestRunner(stream=output, verbosity=2).run(suite)

    with tempfile.TemporaryDirectory(prefix='acquire-review-config-') as temporary:
        batch = Path(temporary)
        ports = dict(zip(('gateway', 'mock', 'embedding', 'reranker', 'qdrant_http'), range(12001, 12006)))
        with driver.native_stack.ASSETS['business_template'][0].open(encoding='utf-8') as stream:
            config = driver.YAML(typ='safe').load(stream)
        config = driver.role_template(config, 'control-2ms')
        config['metrics'].update(driver.OVERLAY)
        config['server']['listen'] = '127.0.0.1:' + str(ports['gateway'])
        config['auth']['api_keys'] = ['review-business']
        config['auth']['admin_api_keys'] = ['review-admin']
        config['auth']['key_tenants'] = {'review-business': 'review-tenant'}
        for model in config['models']:
            for endpoint in model['endpoints']:
                endpoint['url'] = 'http://127.0.0.1:' + str(ports['mock'])
        for name, suffix in (('embedding', '/v1/embeddings'), ('reranker', '/rerank')):
            config['cache']['l3'][name]['endpoint'] = 'http://127.0.0.1:' + str(ports[name]) + suffix
        config['cache']['l3']['vector_store'].update(
            address='http://127.0.0.1:' + str(ports['qdrant_http']), collection='review-fresh')
        directory = batch / 'native'
        private = directory / 'private/gateway.yaml'
        private.parent.mkdir(parents=True)
        owner.put(directory / 'ready.json', {'ports': ports})
        owner.put(directory / 'gateway-config-redacted.json', config)

        def check_actual(actual):
            with private.open('w', encoding='utf-8') as stream:
                driver.YAML(typ='safe').dump(actual, stream)
            owner.put(directory / 'gateway-config-binding.json', {'path': str(private), 'sha256': digest(private)})
            try:
                return {'accepted': True, 'normalized_sha256': driver.verify_actual_config(batch, 'control-2ms')['normalized_config_sha256']}
            except Exception as error:
                return {'accepted': False, 'error': str(error)}

        valid = check_actual(config)
        wrong = copy.deepcopy(config)
        wrong['cache']['l3']['acquire_timeout_ms'] = 8
        wrong_timeout = check_actual(wrong)
    after = {name: digest(BASE / name) for name in FILES}
    review = {'scope': 'provisional_non_schema_controller_offline_review', 'accepted': False,
              'source_sha256_before': before, 'source_sha256_after': after,
              'source_stable_during_tests': before == after,
              'fixture_names': selected, 'fixtures_run': result.testsRun,
              'fixture_failures': len(result.failures), 'fixture_errors': len(result.errors),
              'fixture_output': output.getvalue(),
              'actual_private_timeout_binding': {'valid_control': valid, 'actual8_redacted2': wrong_timeout,
                  'wrong_actual_rejected': not wrong_timeout['accepted']},
              'pending': ['Final M8 schema/owner freeze', 'Candidate14/build/source/binary identities',
                          'Final controller freeze and full independent review'],
              'services_or_load_started': False}
    path = Path(__file__).with_name('independent-acquire-static-tests.json')
    with path.open('x', encoding='utf-8') as stream:
        json.dump(review, stream, ensure_ascii=False, indent=2)
        stream.write('\n')
    print(json.dumps({key: review[key] for key in ('fixtures_run', 'fixture_failures', 'fixture_errors',
          'source_stable_during_tests', 'actual_private_timeout_binding')}, ensure_ascii=False))


if __name__ == '__main__':
    main()
