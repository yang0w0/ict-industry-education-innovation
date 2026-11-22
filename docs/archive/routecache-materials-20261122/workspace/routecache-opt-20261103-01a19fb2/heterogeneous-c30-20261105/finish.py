"""Final closed-only audit, complete source identity and C30 result receipt."""
import csv
import gzip
import importlib.util
import json
from pathlib import Path
import sys

HERE=Path(__file__).resolve().parent
BASE=HERE.parent
sys.path[:0]=[str(HERE),str(BASE)]
from helpers import save,sha,utc
from report import read
import bench
import psutil


def main():
    s=read(HERE/'SUMMARY.json');assert len(s['arms'])==4
    spec=importlib.util.spec_from_file_location('_c30_final_runtime',HERE/'run.py')
    runtime=importlib.util.module_from_spec(spec);spec.loader.exec_module(runtime)
    plan,_=runtime.run.verify_frozen()
    configuration_hashes=set();bindings=[];survivors=[];node_links=[]
    for a in s['arms']:
        i=a['index'];root=BASE/f'h30/a{i:02d}';batch=root/'batches/c030-gateway'
        assert read(root/'result.json')['state']=='complete'
        counts=a['completion_counts'];n=a['issued']
        assert n==counts['issued']==counts['completed_including_errors']==counts['successful_complete']
        assert all(counts[k]==0 for k in ('native_errors','cancelled','timeouts','failed','missing_request_records','missing_TPOT'))
        assert a['observed_read_marker_concurrency']['peak']==30
        assert a['unused_backend_calls_for_HIT']==a['unused_backend_units_for_HIT']==0
        original=read(a['source_native_json'])
        assert read(HERE/f'arm-{i:02d}/native-all-metrics.json')==original
        with (HERE/f'arm-{i:02d}/native-all-metrics.csv').open(encoding='utf-8-sig',newline='') as f:
            native_csv={r['metric']:r for r in csv.DictReader(f)}
        assert set(native_csv)==set(original)
        for name,value in original.items():
            fields=value if isinstance(value,dict) else {'native_value':value}
            for field,v in fields.items():
                actual=native_csv[name][field]
                assert (json.loads(actual)==v if isinstance(v,(dict,list)) else actual==('' if v is None else str(v))), (i,name,field)
        config=read(batch/'configuration-verification.json')
        assert config['passed'];configuration_hashes.add(config['normalized_sha256'])
        cost=read(batch/'backend-cost-verification.json')
        assert cost['passed'] and cost['count_complete'] and cost['dual_backend_quiescence']['passed']
        stages={r['request_id']:r for r in cost['requests']}
        strategies={};links=0
        for line in gzip.open(batch/'native/gateway.stdout.log.gz','rt',encoding='utf-8'):
            try:r=json.loads(line)
            except json.JSONDecodeError:continue
            rid=r.get('request_id')
            if r.get('msg')!='request' or rid not in stages:continue
            row=stages[rid]
            for stage in row['raw_stage_records']:
                assert r.get('backend_id')==stage['backend_id'], (i,rid,'Gateway/backend identity disagreement')
                links+=1
                if not row.get('is_prime'):
                    strategy=r.get('route_strategy')
                    strategies[str(strategy)]=strategies.get(str(strategy),0)+1
        assert links==sum(len(r['raw_stage_records']) for r in stages.values())
        node_links.append({'arm':i,'matched_all_native_and_prime_backend_records':links,'native_route_strategy_counts':strategies})
        closed=read(root/'c030/nt/role-closed.json')
        assert closed['closed'] and not closed.get('surviving_owned_pids') and not closed.get('error')
        for identity in closed['processes']:
            try:
                p=psutil.Process(identity['pid'])
                if abs(p.create_time()-identity['create_time'])<.001 and p.is_running():survivors.append(identity)
            except psutil.NoSuchProcess:pass
        protocol=read(root/'protocol.json')
        assert protocol['runtime_binary_sha256']==plan['control_binary_sha256']
        assert sha(root.parent/'data/requests.jsonl')==sha(BASE/'q25/data/requests.jsonl')
        assert sha(root.parent/'data/labels.jsonl')==sha(BASE/'q25/data/labels.jsonl')
        bindings.append({'arm':i,'routing':a['variant'],'issued_complete_success':n,'raw_JSON_CSV_all_fields_equal':True,
                         'actual_concurrency_peak':30,'actual_concurrency_mean':a['observed_read_marker_concurrency']['mean'],
                         'runtime_sha256':protocol['runtime_binary_sha256']})
    assert len(configuration_hashes)==1 and survivors==[]
    assert bench.charged()==47262
    inventory=runtime.run.inventory(runtime.run.frozen_roots(BASE/'constraints-audit.json'))
    assert inventory['errors']==[] and inventory['gate_bytes']<24*1024**3
    receipt={'schema':'native_C30_fast_slow_routing_ABBA_v1','at_utc':utc(),'passed':True,
             'comparison':'Existing -routing flag: full-cache RR versus dynamic; dependent collector/prefix behavior follows existing contract',
             'topology':plan['topology'],'bindings':bindings,'per_request_backend_linkage':node_links,
             'normalized_config_SHA256':next(iter(configuration_hashes)),'active_owned_producers':survivors,
             'final_inventory':inventory,'available_memory_bytes':psutil.virtual_memory().available,
             'free_disk_bytes':psutil.disk_usage(BASE.anchor).free,
             'round_charge_seconds':1000,'charged_seconds':47262,'protected_seconds':14640,
             'unreserved_seconds':24498,'retained_code_version':'B24','B25_retained':False,
             'limitations':['C30 plus a new two-node topology is not a controlled C30-versus-C64 comparison',
                 'Mock work units are not real model tokens','Routing switch includes its dependent collector and prefix behavior',
                 'Exact per-request backend entry occupancy and full connector release remain unknown',
                 'Two ordered pairs expose order variation; do not establish general significance or original overall targets'],
             'source_sha256':{str(HERE/name):sha(HERE/name) for name in ('plan.json','SUMMARY.json','complete-metrics.html','evidence-index.json','comparisons.csv','run.py','verify.py','report.py')}}
    save(HERE/'verification.json',receipt)
    lines=['# C30快慢节点：完整缓存下的动态调度/轮询对照','',
           '四臂均为原生AIPerf，C30、worker8、record processor4，每臂发压60秒，正反序配对。源码和二进制均为冻结B24；没有继续B25。快节点prefill基础120ms/TPOT8ms，慢节点240ms/16ms，均等权；其他排队参数、批量曲线、seed、输出限制和SSE分块规则相同。两节点指标model_name与backend_model均对齐test-model-a。', '',
           '两组都保留完整缓存，唯一开关为既有-routing=round_robin/dynamic。轮询按契约不构造动态注册/采集/前缀能力，因此这是路由依赖组对照，不是直连D/O；本轮C30双节点与以前C64单节点不能直接归因比较。', '',
           '|臂/路由|成功|TTFT均值/P50/P90/P95/P99 ms|全请求TPOT均值|NEW窗口P99|RPS|快/慢回源|快/慢Mock工作量|',
           '|---|---:|---|---:|---:|---:|---|---|']
    for a in s['arms']:
        t=a['native_TTFT_ms'];fast=a['per_node']['mock-a'];slow=a['per_node']['mock-b']
        lines.append(f'|{a["index"]}/{a["variant"]}|{a["issued"]}|'+ '/'.join(f'{t[k]:.4f}' for k in ('avg','p50','p90','p95','p99'))+
                     f'|{a["groups"]["ALL"]["delivery_TPOT_ms_per_Mock_unit"]["avg"]:.5f}|{a["groups"]["NEW"]["delivery_TPOT_ms_per_Mock_unit"]["p99"]:.5f}|{a["native_request_throughput"]["avg"]:.5f}|{fast["origin_calls"]}/{slow["origin_calls"]}|{fast["work_Mock_units"]}/{slow["work_Mock_units"]}|')
    lines += ['', 'TPOT/NEW窗口单位为ms/Mock工作单位；是保持原定义的逐请求算术均值/分位数，不是真实模型token。全部原生单位和字段仍原样保留。', '',
              '|配对|指标|轮询|动态|动态变化率|','|---|---|---:|---:|---:|']
    for r in s['comparisons']:
        lines.append(f'|{r["order"]}|{r["metric"]}|{r["RR"]:.6f}|{r["DYN"]:.6f}|{r["relative_change"]*100:+.3f}%|')
    lines += ['', '四臂发出=完成=成功，错误、超时、取消、逐请求记录/TPOT缺失均为0，实际并发峰值30（同请求start至原生reader-loop后标记，非连接释放）。每个原生日志、HTTP/SSE、读标记、processor归属及后台工作/双节点排空均验证；逐条实际回源backend_id与Mock emitter匹配。HIT触发的额外Mock调用和工作量均为0。', '',
              '每臂完整分组（NEW/REPEAT×HIT/MISS/MERGED/层）、输入输出长度/总量、全请求延迟、全部原生指标与统计字段、直接阶段分布及CPU/RSS在[完整指标表](complete-metrics.html)，原始JSON/CSV/JSONL、CLI、起止时间与SHA在[证据索引](evidence-index.json)。直接阶段来自相同请求单调边界，重叠阶段不相加；总体P99差值不当作组件P99。', '',
              '两臂完成数和命中轨迹来自闭环补发，未截齐、删尾、补样或循环有限输入。动态把工作分配到不同节点可能改变NEW窗口；这不证明单节点生成加速。未观测的连接实时数量、锁竞争、每请求精确入场占用等保持未知。', '',
              '原性能目标50%/20%/30%保持，但本轮仅测试C30快慢节点路由依赖组，不更新原D/O验收或C64结论。不修改网关/Mock源码，也不冻结新的优化代码。', '',
              '本轮计费1000秒，累计47262/86400秒；保护14640秒不动，可用余额24498秒。MC与其他应用未干预。为满足原全局24GiB早停门，仅对历史已闭合臂校验JSON无损归档，逐文件SHA与gzip回解校验及恢复映射保留；原生导出未改。', '',
              '[全字段逐值/资源闭合校验](verification.json) · [关键数值CSV](key-metrics.csv) · [配对CSV](comparisons.csv) · [归档恢复映射](closed-JSON-restore-map.json)', '']
    (HERE/'RESULT.md').write_text('\n'.join(lines),'utf-8')
    save(HERE/'publication-manifest.json',{'at_utc':utc(),'files':{str(HERE/n):sha(HERE/n) for n in ('RESULT.md','verification.json','SUMMARY.json','complete-metrics.html','evidence-index.json','comparisons.csv','plan.json')}})
    bench.event(event='OFFLINE_C30_FAST_SLOW_ABBA_CLOSED',receipt=str(HERE/'verification.json'),receipt_sha256=sha(HERE/'verification.json'),retained_version='B24')
    print(json.dumps({'passed':True,'valid_arms':4,'actual_peak':30,'charged':bench.charged(),'unreserved':24498}))


if __name__=='__main__':main()
