#!/usr/bin/env python3
"""Targeted HTTP workflow on the CI installer-owned Mock gateway only."""
import argparse
import json
import time
import urllib.error
import urllib.parse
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

    def write_observation(name,value):
        directory=args.receipt.parent/'behavior-observations'
        directory.mkdir(parents=True,exist_ok=True)
        (directory/(name+'.json')).write_text(json.dumps(value,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')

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

    def find_cold_backend_sample(identity,expected_prefill,budget):
        inspected=[];chosen=None
        for index in range(1,min(16,budget)+1):
            detail=request('GET',f'/tasks/{identity}/requests/{index}')
            sample=detail.get('sample') or {}
            matched=[]
            for stage in detail.get('mock_stages') or []:
                if (stage.get('status')=='completed' and stage.get('request_id')==sample.get('request_id')
                    and stage.get('backend_id')==sample.get('backend_id') and sample.get('backend_id')):
                    matched.append(stage)
            item={'trace_index':index,'sample':{key:sample.get(key) for key in ('status','cache_status','request_id','backend_id','ttft_ms')},
                  'mock_stages':matched,'gateway_queue_ms':detail.get('gateway_queue_ms')}
            inspected.append(item)
            for stage in matched:
                rule=stage.get('prefill_rule_ms');queue_rule=stage.get('queue_rule_ms');queue_wall=stage.get('queue_wall_ms')
                if (sample.get('status')==200 and sample.get('cache_status')=='MISS' and isinstance(sample.get('ttft_ms'),(int,float))
                    and isinstance(rule,(int,float)) and abs(rule-expected_prefill)<0.01 and queue_rule==0
                    and isinstance(queue_wall,(int,float)) and queue_wall<=5):
                    chosen={'trace_index':index,'sample':item['sample'],'mock_stage':stage,'gateway_queue_ms':detail.get('gateway_queue_ms')}
                    break
            if chosen:break
        write_observation(identity+'-cold',{'task_id':identity,'selection':'first_matching_positive_trace_index_not_cherry_picked',
            'expected_prefill_rule_ms':expected_prefill,'max_observed_non_simulated_queue_overhead_ms':5,
            'inspected':inspected,'selected':chosen,'formal_performance_verdict':'not_assessed'})
        assert chosen is not None,'No matched actual cold backend request/stage was observed'
        return chosen

    request('GET','/health',expected=401,authenticated=False)
    health = request('GET','/health')
    assert health['mock_available'] and not health['standard_start_enabled']
    checks.append('authenticated_health_and_explicit_mock_capability')
    model = resource['mock_model']
    budget=int(health['max_requests'])
    assert 8<=budget<=10000,'Fixture request budget cannot support the declared bounded 8-concurrency capacity scenario'
    sample = {'mode':'mock','kind':'custom','model':model,'concurrency':2,'duration_seconds':8,
              'inputs':['ci-private-synthetic-prompt'],
              'mock_config':{'preset':'轻量正常服务','seed':20261102,'prefill_ms':120,'decode_ms':8,
                             'tokens_min':20,'tokens_max':80,'batch_threshold':0,'batch_slope':0,'batch_max':1,
                             'queue_threshold':16,'queue_slope_ms':40,'queue_cap_ms':1500,
                             'prefix_cache_capacity':64,'prefix_hit_factor':0.25,'max_inflight':200,
                             'error_rate':0,'overload_rate':0}}
    max_concurrency=int(health.get('max_concurrency') or 200)
    assert 1<=max_concurrency<=300,'Server advertised an unsupported custom concurrency limit'
    for value in (0,max_concurrency+1,1.5):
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
        low_cold=find_cold_backend_sample(task_id,120,budget)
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
        high_cold=find_cold_backend_sample(slow_id,800,budget)
        cold_delta=high_cold['sample']['ttft_ms']-low_cold['sample']['ttft_ms']
        prefill_comparison={'method':'paired configuration observation of first matched cold backend requests; not aggregate P99',
            'low':low_cold,'high':high_cold,'observed_cold_ttft_difference_ms':cold_delta,
            'predeclared_functional_minimum_difference_ms':300,'formal_acceptance':False,
            'gateway_queue_observation':'not provided; null is retained, not replaced by Mock queue'}
        write_observation('prefill-difference',prefill_comparison)
        assert cold_delta>=300,'Actual cold TTFT did not show the predeclared prefill configuration effect'
        checks.append('actual_cold_request_prefill_change_without_cache_hit_quantile_comparison')
        # Capacity rejection and Mock-internal queue are observed from the backend,
        # not inferred from configured workers or from injected 429 responses.
        limited_sample={**sample,'concurrency':8,'duration_seconds':6,'system_prompt':'',
            'inputs':[f'ci-capacity-unique-{index:05d}' for index in range(budget)],
            'mock_config':{**sample['mock_config'],'max_inflight':2,'queue_threshold':1,'queue_slope_ms':200,
                           'queue_cap_ms':1200,'prefix_cache_capacity':0,'error_rate':0,'overload_rate':0}}
        limited_task=request('POST','/tasks',limited_sample,'ci-capacity-and-backend-queue',expected=(200,201,202))
        limited_id=limited_task['id'];task_ids.append(limited_id)
        time.sleep(4)
        request('POST',f'/tasks/{limited_id}/stop',{})
        deadline=time.monotonic()+125
        while time.monotonic()<deadline:
            limited_task=request('GET',f'/tasks/{limited_id}')
            if limited_task['state'] in ('finalized','failed','interrupted'):break
            time.sleep(1)
        limited_snapshot=request('GET',f'/tasks/{limited_id}/snapshot')
        limited_report=request('GET',f'/tasks/{limited_id}/report') if limited_task.get('report_available') else None
        matched_queue=None;matched_rejection=None;backend_observations=[]
        scan_limit=min(budget,int(limited_snapshot['cumulative']['planned']))
        inspected_rows=0;cursor=None;seen_cursors=set();omitted_examples=0;pages_read=0
        while inspected_rows<scan_limit and not (matched_queue and matched_rejection):
            pages_read+=1
            assert pages_read<=(scan_limit+99)//100+1,'Request pagination exceeded the declared scan bound'
            query='/requests?limit=100'+('' if cursor is None else '&before='+urllib.parse.quote(cursor,safe=''))
            page=request('GET',f'/tasks/{limited_id}'+query)
            for row in page['items']:
                inspected_rows+=1
                index=row.get('trace_index',row.get('index'))
                if not isinstance(index,int) or index<1 or row.get('status') not in (200,503):continue
                detail=request('GET',f'/tasks/{limited_id}/requests/{index}')
                record=detail.get('sample') or {}
                for stage in detail.get('mock_stages') or []:
                    if not record.get('backend_id') or stage.get('backend_id')!=record.get('backend_id') or stage.get('request_id')!=record.get('request_id'):continue
                    observed={'trace_index':index,'sample':{key:record.get(key) for key in ('status','terminal_class','request_id','backend_id','ttft_ms')},
                              'mock_stage':stage,'gateway_queue_ms':detail.get('gateway_queue_ms')}
                    if len(backend_observations)<32:backend_observations.append(observed)
                    else:omitted_examples+=1
                    if (matched_queue is None and record.get('status')==200 and stage.get('status')=='completed'
                        and isinstance(stage.get('queue_rule_ms'),(int,float)) and stage['queue_rule_ms']>0
                        and isinstance(stage.get('queue_wall_ms'),(int,float)) and stage['queue_wall_ms']>0):
                        matched_queue=observed
                    if matched_rejection is None and record.get('status')==503 and stage.get('status')=='capacity_rejected':matched_rejection=observed
                if (matched_queue and matched_rejection) or inspected_rows>=scan_limit:break
            cursor=page.get('next_cursor')
            if cursor is None or cursor=='':break
            assert cursor not in seen_cursors,'Request pagination did not advance'
            seen_cursors.add(cursor)
        limited_observation={'task_id':limited_id,'scenario':'advanced_capacity_limit_and_actual_mock_internal_queue',
            'mock_config':limited_sample['mock_config'],'unique_input_count':budget,'snapshot':limited_snapshot,'report':limited_report,
            'matched_backend_records':backend_observations,'queued_completed':matched_queue,'capacity_rejected':matched_rejection,
            'request_rows_inspected':inspected_rows,'request_row_scan_limit':scan_limit,'example_limit':32,'additional_examples_not_copied':omitted_examples,
            'gateway_queue_observation':'unavailable; no Mock-to-gateway substitution','fourth_preset_batch_degradation_verified':False,
            'formal_acceptance':False}
        write_observation('capacity-and-backend-queue',limited_observation)
        assert limited_task['state']=='finalized' and limited_report and limited_report['accounting_sealed']
        assert not limited_report['formal_acceptance'] and not limited_report['performance_valid']
        limited_counts=limited_snapshot['cumulative']
        assert limited_counts['http_503']>0 and limited_counts['failed']>0 and limited_counts['succeeded']>0
        assert limited_counts['http_inflight']==0 and limited_counts['unfinished']==0
        assert matched_queue and matched_rejection,'Actual backend queue/capacity evidence missing; no configured value substitutes for observation'
        checks.append('advanced_mock_capacity_rejection_and_observed_backend_internal_queue')
        args.receipt.parent.mkdir(parents=True,exist_ok=True)
        args.receipt.write_text(json.dumps({'schema':'routecache_server_http_receipt_v1','task_id':task_id,'task_ids':task_ids,
            'mode':'mock','backend':'installed synthetic mock through installed gateway',
            'checks_passed':checks,'snapshot':snapshot,'report':report,
            'prefill_comparison':prefill_comparison,'limited_capacity':limited_observation,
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
