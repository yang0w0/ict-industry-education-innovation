"""Adapt ONLY the newly copied891 harness; no imports, services or network."""
import ast,pathlib
R=pathlib.Path(__file__).resolve().parent/'native-plan-v13-891-01'
def once(s,a,b):
    assert s.count(a)==1,(a,s.count(a))
    return s.replace(a,b,1)
p=R/'support/driver.py';s=p.read_text(encoding='utf-8')
s=once(s,"root=MEMO_ROOT/'native'/args.name","root=Path(__import__('os').environ['MEMO891_RUN_ROOT'])/'native'")
s=once(s,"window_path=MEMO_ROOT/'performance-window.json'","window_path=root.parent/'INNER-WINDOW.json'")
s=once(s,"background_scope='CPU-only BGE4/4 and judge shared within batch; each arm fresh gateway, four fresh Mocks, independent initial bank; no concurrent performance job'","background_scope='Every arm restarts BGE4/4, judge, Qdrant, Gateway and four Mocks; byte-identical private bank and new logical index/memo/heat; no concurrent performance job'")
s=once(s,'dependencies=[];results=[]','import guard891\nguard891.install(a,b,plan)\ndependencies=[];results=[]')
start=s.index("    for item in a.read(b.OLD/'dependencies/processes.json'):")
end=s.index('    for number,name in enumerate(order,1):',start)
startup=s[start:end].replace('b.start(root,','b.start(dep_folder,').replace("judge=root/'mock_judge.py'","judge=dep_folder/'mock_judge.py'").replace("str(root/'judge-audit')","str(dep_folder/'judge-audit')")
s=s[:start]+s[end:]
needle='    for number,name in enumerate(order,1):\n'
startup=''.join('    '+l if l.strip() else l for l in startup.splitlines(keepends=True))
s=once(s,needle,needle+"        guard891.begin_arm(number,name,plan)\n        arm=root/f'{number:02d}-{name}';arm.mkdir()\n        dep_folder=arm/'dependencies';dep_folder.mkdir()\n"+startup)
s=once(s,"        arm=root/f'{number:02d}-{name}';arm.mkdir()\n        face=",'        face=')
s=once(s,"            if q is not None:b.a.close_owned(q,ql,arm/'bank/qdrant-closed.json')","            try:\n                if q is not None:b.a.close_owned(q,ql,arm/'bank/qdrant-closed.json')\n            finally:\n                guard891.close_dependencies(dependencies,dep_folder,a)\n                guard891.finish_arm()")
s=once(s,"    for role,proc,log in reversed(dependencies):a.close_owned(proc,log,root/(role+'-closed.json'))","    if dependencies:guard891.close_dependencies(dependencies,dep_folder,a)")
# Complete public input bytes stay unchanged, including session/order/payload.
start=s.index("for filename,rows in [('inputs.jsonl',inputs),('labels.jsonl',labels)]:")
end=s.index("b.save(root/'protocol.json'",start)
s=s[:start]+"assert args.partition=='full' and selected==list(range(65536))\nfor filename in ('inputs.jsonl','labels.jsonl'):\n    shutil.copyfile(frozen/filename,root/filename)\n    assert a.sha(root/filename)==a.sha(frozen/filename)\n"+s[end:]
# Record actual process birth identity with each CPU sample.
s=once(s,"dict(pid=pid,role=role,cpu_seconds=cpu.user+cpu.system,rss_bytes=mem.rss,","dict(pid=pid,create_time=proc.create_time(),role=role,cpu_seconds=cpu.user+cpu.system,rss_bytes=mem.rss,")
ast.parse(s);p.write_text(s,encoding='utf-8')
p=R/'support/console_control_v5.py';s=p.read_text(encoding='utf-8');s=once(s,'timeout=30','timeout=2');p.write_text(s,encoding='utf-8')
p=R/'support/local_compare.py';s=p.read_text(encoding='utf-8')
# Outer client lifetime is separate from the actual per-request120s drain.
s=once(s,'deadline=time.monotonic()+300','deadline=time.monotonic()+240')
s=once(s,"native_ttft_ms=(row.get('metrics',{}).get('time_to_first_token') or {}).get('value'),","native_ttft_ms=(row.get('metrics',{}).get('time_to_first_token') or {}).get('value'),\n            native_request_tpot_ms=(row.get('metrics',{}).get('inter_token_latency') or {}).get('value'),")
ast.parse(s);p.write_text(s,encoding='utf-8')
print('New891 private harness adapted offline; old copies unchanged.')
