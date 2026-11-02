#!/usr/bin/env python3
"""Targeted HTTP workflow on the CI installer-owned Mock gateway only."""
import argparse
import json
import time
import urllib.error
import urllib.request
from pathlib import Path
from task_evidence import collect_task_evidence


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--receipt', required=True, type=Path)
    parser.add_argument('--isolated-build-host', action='store_true')
    args = parser.parse_args()
    if not args.isolated_build_host:
        parser.error('This performs real HTTP requests to the dedicated CI Mock gateway.')
    config_dir = Path('/etc/routecache-acceptance')
    config = json.loads((config_dir/'manager.json').read_text())
    resource = json.loads((config_dir/'resource-manifest.json').read_text())
    if resource.get('mode') != 'mock' or resource.get('gateway_url') != 'http://127.0.0.1:18782':
        raise SystemExit('Refused: this smoke test requires its dedicated installer-owned Mock profile.')
    token = Path(config['management_token_file']).read_text().strip()
    base = 'http://127.0.0.1:18781/api/v1'
    checks = []

    def request(method, path, body=None, key=None, expected=200, authenticated=True):
        headers = {'Content-Type':'application/json'}
        if authenticated:
            headers['Authorization'] = 'Bearer ' + token
        if key:
            headers['Idempotency-Key'] = key
        data = None if body is None else json.dumps(body).encode()
        req = urllib.request.Request(base+path, data=data, method=method, headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=15) as response:
                status, raw = response.status, response.read()
        except urllib.error.HTTPError as error:
            status, raw = error.code, error.read()
        if isinstance(expected, tuple):
            assert status in expected, (method,path,status)
        else:
            assert status == expected, (method,path,status)
        return json.loads(raw) if raw else {}

    request('GET','/health',expected=401,authenticated=False)
    health = request('GET','/health')
    assert health['mock_available'] and not health['standard_start_enabled']
    checks.append('authenticated_health_and_explicit_mock_capability')
    model = resource['mock_model']
    sample = {'mode':'mock','kind':'custom','model':model,'concurrency':2,'duration_seconds':8,
              'inputs':['ci-private-synthetic-prompt'],
              'mock_config':{'preset':'轻量正常服务','seed':20261102,'prefill_ms':120,'decode_ms':8,
                             'tokens_min':20,'tokens_max':80,'batch_threshold':0,'batch_slope':0,'batch_max':1,
                             'queue_threshold':16,'queue_slope_ms':40,'queue_cap_ms':1500,
                             'prefix_cache_capacity':64,'prefix_hit_factor':0.25,'max_inflight':200,
                             'error_rate':0,'overload_rate':0}}
    for value in (0,201,1.5):
        request('POST','/tasks',{**sample,'concurrency':value},'invalid-'+str(value),expected=400)
    request('POST','/tasks',{**sample,'inputs':[]},'empty-input',expected=400)
    checks.append('invalid_concurrency_and_empty_input_rejected')
    task = request('POST','/tasks',sample,'ci-create-stable',expected=(200,201,202))
    task_id = task['id']
    task_ids = [task_id]
    try:
        repeated = request('POST','/tasks',sample,'ci-create-stable',expected=(200,201,202))
        assert repeated['id'] == task_id
        request('POST','/tasks',{**sample,'concurrency':3},'ci-create-stable',expected=409)
        request('POST','/tasks',sample,'conflict-key',expected=409)
        checks.append('create_idempotency_and_resource_busy_rejection')
        sequences = []
        for _ in range(2):
            headers={'Authorization':'Bearer '+token,'Accept':'text/event-stream'}
            if sequences:
                headers['Last-Event-ID']=str(sequences[-1])
            with urllib.request.urlopen(urllib.request.Request(base+f'/tasks/{task_id}/events',headers=headers),timeout=15) as stream:
                while True:
                    line=stream.readline()
                    if not line:
                        raise AssertionError('SSE disconnected without snapshot')
                    if line.startswith(b'data:'):
                        snapshot=json.loads(line[5:].strip())
                        assert snapshot['task_id']==task_id and snapshot['mode']=='mock'
                        sequences.append(snapshot['sequence'])
                        break
        assert sequences[-1]>=sequences[0]
        assert len(request('GET','/tasks?limit=50')['items'])==1
        checks.append('sse_reconnect_observes_same_task_without_dispatch')
        time.sleep(3)
        request('POST',f'/tasks/{task_id}/stop',{})
        request('POST',f'/tasks/{task_id}/stop',{})
        deadline=time.monotonic()+125
        while time.monotonic()<deadline:
            task=request('GET',f'/tasks/{task_id}')
            if task['state'] in ('finalized','failed','interrupted'):
                break
            time.sleep(1)
        assert task['state']=='finalized' and task['report_available'], task
        report=request('GET',f'/tasks/{task_id}/report')
        rendered=json.dumps(report,ensure_ascii=False)
        for secret in (token,Path(config['gateway_key_file']).read_text().strip(),
                       Path(config['gateway_admin_key_file']).read_text().strip(),sample['inputs'][0]):
            assert secret not in rendered, 'Report contains private input or credential'
        snapshot=request('GET',f'/tasks/{task_id}/snapshot')
        assert not snapshot['provisional'] and snapshot['cumulative']['http_inflight']==0
        assert snapshot['cumulative']['unfinished']==0
        assert snapshot['cumulative']['succeeded']>0
        checks.append('idempotent_stop_drain_sealed_report_and_private_data_exclusion')
        # A second owned Mock child uses a different actual prefill configuration.
        # Save observations; never turn this small smoke sample into a P99 target PASS.
        slow_sample={**sample,'duration_seconds':6,'inputs':['ci-private-high-prefill'],
                     'mock_config':{**sample['mock_config'],'preset':'较高首字延迟','prefill_ms':800}}
        time.sleep(0.5)
        slow_task=request('POST','/tasks',slow_sample,'ci-prefill-configuration',expected=(200,201,202))
        slow_id=slow_task['id']
        task_ids.append(slow_id)
        time.sleep(4)
        request('POST',f'/tasks/{slow_id}/stop',{})
        deadline=time.monotonic()+125
        while time.monotonic()<deadline:
            slow_task=request('GET',f'/tasks/{slow_id}')
            if slow_task['state'] in ('finalized','failed','interrupted'):break
            time.sleep(1)
        assert slow_task['state']=='finalized' and slow_task['report_available'],slow_task
        slow_report=request('GET',f'/tasks/{slow_id}/report')
        slow_snapshot=request('GET',f'/tasks/{slow_id}/snapshot')
        assert slow_snapshot['cumulative']['ttft']['samples']>0
        assert snapshot['cumulative']['ttft']['samples']>0
        assert slow_snapshot['cumulative']['succeeded']>0
        assert slow_snapshot['cumulative']['http_inflight']==0 and slow_snapshot['cumulative']['unfinished']==0
        assert slow_sample['inputs'][0] not in json.dumps(slow_report,ensure_ascii=False)
        checks.append('two_mock_prefill_configurations_produce_actual_request_samples')
        args.receipt.parent.mkdir(parents=True,exist_ok=True)
        args.receipt.write_text(json.dumps({'schema':'routecache_server_http_receipt_v1','task_id':task_id,'task_ids':task_ids,
            'mode':'mock','backend':'installed synthetic mock through installed gateway',
            'checks_passed':checks,'snapshot':snapshot,'report':report,
            'observations':[{'mock_config':sample['mock_config'],'snapshot':snapshot},
                            {'mock_config':slow_sample['mock_config'],'snapshot':slow_snapshot,'report':slow_report}],
            'performance_target_verdict':'not_assessed_smoke_samples_only',
            'not_validated':['real model','formal D/O acceptance','native desktop interaction']},ensure_ascii=False,indent=2)+'\n')
    finally:
        # Best effort only; a failure never becomes a fabricated completed receipt.
        for owned_id in task_ids:
            try:
                request('POST',f'/tasks/{owned_id}/stop',{})
            except Exception:
                pass
        # This also runs on an assertion failure. It preserves diagnostics and
        # the actual bounded HTTP error body; it never changes a failed verdict.
        try:
            collect_task_evidence(config_dir/'manager.json',config_dir/'resource-manifest.json',
                                  args.receipt.parent/'http-task-evidence',task_ids)
        except Exception as error:
            args.receipt.parent.mkdir(parents=True,exist_ok=True)
            (args.receipt.parent/'http-evidence-collection-error.json').write_text(json.dumps({'error_type':type(error).__name__,'validation_verdict':'failed_or_unavailable_not_passed'})+'\n')


if __name__ == '__main__':
    main()
