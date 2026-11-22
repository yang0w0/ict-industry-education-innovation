import json
from pathlib import Path

R = Path(__file__).resolve().parent
W = R.parent
C = W/'rc4030-perf/adaptive-c256-17-r2'
C.mkdir(exist_ok=False)
def read(p): return json.loads(Path(p).read_text(encoding='utf-8-sig'))
def save(p, value): Path(p).write_text(json.dumps(value, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
overlay = read(W/'routecache-capacity-20261117/selected-capacity-overlay.json')
overlay['routing'].update(max_concurrency_per_instance=64,
    adaptive=dict(enabled=True, min_slots=4, initial_slots=16, max_slots=64, increase_step=4,
                  decrease_factor=.75, cooldown_ms=1000, worsen_windows=3, tail_alpha=.3, baseline_tail_ms=0),
    tail_guard=dict(enabled=False), amplification_guard=dict(enabled=False))
save(R/'candidate-adaptive-overlay.json', overlay)
save(R/'benchmark-policy.json', dict(max_load_concurrency=256, allowed_concurrency=[32,64,128,256],
    seconds_per_arm=60, comparison='fixed16 gateway versus automatic slots, same new binary',
    per_instance_initial_slots=16, per_instance_hard_cap=64, aggregate_hard_cap=256,
    supersedes='Fixed16 restriction is replaced for this authorized local adaptive probe only; client cap256 persists',
    server_deployed=False, limits='Truth Mock generation, real local CUDA L3; not a shared GPU generation capacity claim'))
source = (W/'rc4030-perf/c256-cap16-17/campaign.py').read_text(encoding='utf-8-sig')
def replace(old,new):
    global source
    assert old in source, old
    source = source.replace(old,new)
replace('C256 direct/gateway, 60 seconds each; selected per-node16 profile.',
        'C256 fixed16/adaptive gateway, 60 seconds each, same candidate binary.')
replace("CURRENT = W / 'routecache-capacity-20261117'", "CURRENT = W / 'routecache-adaptive-slots-20261117'")
replace('selected-capacity-overlay.json','candidate-adaptive-overlay.json')
replace("assert policy['max_load_concurrency']==256 and overlay['routing']['max_concurrency_per_instance']==16",
        "assert policy['max_load_concurrency']==256 and overlay['routing']['max_concurrency_per_instance']==64")
replace("a['name']=='C32'+letter", "a['name']=='C32B'")
replace("arm.update(name=name,concurrency=concurrency,candidate=letter=='B'", "arm.update(name=name,arm=letter,concurrency=concurrency,candidate=letter=='B'")
replace("reranker_prewarm=letter=='B'", "reranker_prewarm=True")
replace('C256_CAP16_CURRENT_60S','C256_FIXED16_VS_ADAPTIVE_60S')
replace("title=f'C{concurrency} direct RR baseline' if letter=='A' else f'C{concurrency} bounded queue gateway'",
        "title=f'C{concurrency} fixed16 gateway' if letter=='A' else f'C{concurrency} adaptive queue gateway'")
start = source.index("        path=OLD/'configs'/('C32'+letter+'.json')")
end = source.index("        save(R/'configs'/(name+'.json'),config)",start)
source=source[:start]+'''        path=CONFIG_REFERENCE/'configs/C32B.json'
        assert sha(path)==read(CONFIG_REFERENCE/'manifest.json')['artifacts'][str(path)]
        config=read(path)
        for section,values in overlay.items():
            for key,value in values.items():
                if isinstance(value,dict): config[section].setdefault(key,{}).update(value)
                else: config[section][key]=value
        if letter=='A':
            config['routing']['max_concurrency_per_instance']=16
            config['routing']['adaptive']['enabled']=False
        assert config['rate_limit']['global_burst']==256
'''+source[end:]
replace("for setting in ['direct','gateway_full']:", "for setting in ['gateway_full']:")
replace("baseline='Fresh C256 direct RR proxy, identical four truth Mock generation nodes'",
        "baseline='Fresh C256 fixed16 first_token gateway, same new binary and four truth Mock nodes'")
replace("gateway='Selected first_token profile: per-node16 (four nodes total64); bounded short/long waiting256/64; max wait60s; global/tenant burst256; adaptive remains disabled'",
        "gateway='Candidate first_token queue_feedback: start16, min4, hard max64 per node; step4, factor0.75, cooldown1s; unchanged L3 and waiting buffers'")
replace("authorization='User explicitly requested C256 after capping test concurrency at256; baseline and selected gateway each60s'",
        "authorization='User requests automatic slots; validate fixed/adaptive at C256, each60s, no higher client concurrency'")
replace("assert read(R/'configs/C256B.json')['routing']['max_concurrency_per_instance']==16",
        "assert read(R/'configs/C256B.json')['routing']['max_concurrency_per_instance']==64")
needle="    protocol=dict(order=[a['name'] for a in arms],seconds_per_arm=60,"
replace(needle,'''    runner_path=R/'effective-runner.py'
    runner_source=runner_path.read_text(encoding='utf-8')
    runner_source=replace_once(runner_source,
        "processes=processes,nodes=nodes)",
        "processes=processes,nodes=nodes,control_debug=request(19490,'/debug/instances?explain='+MODEL,timeout=3)['body'])")
    runner_path.write_text(runner_source,encoding='utf-8')
'''+needle)
(C/'campaign.py').write_text(source,encoding='utf-8')
print(C)
