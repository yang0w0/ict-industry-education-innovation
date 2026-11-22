"""Freeze an owned adapter of the existing native harness. Does not launch it."""
import ast
import argparse
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
MAIN = ROOT.parents[1] / "l3-lifecycle-goal-20261113-01"


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def replace_once(text, old, new):
    assert text.count(old) == 1, old
    return text.replace(old, new, 1)


def main():
    parser=argparse.ArgumentParser();parser.add_argument("--out",default="native-support-v8-02");args=parser.parse_args()
    assert Path(args.out).name==args.out and args.out not in (".","..")
    out = ROOT / args.out
    out.mkdir(exist_ok=False)
    support = (MAIN/"benchlib.py").read_text(encoding="utf-8")
    support = replace_once(support, "ROOT=Path(__file__).resolve().parent", "ROOT=Path(__file__).resolve().parents[3]/'l3-lifecycle-goal-20261113-01'")
    support = replace_once(support, "if delegation.exists() and a.read(delegation).get('state')!='RELEASED':", "if delegation.exists() and a.read(delegation).get('state')!='RELEASED' and a.read(delegation).get('owner')!='memo':")
    support = replace_once(support, "for name in ('answer','holdout','replicas','memo','speculation','e2e','acceptance'):", "for name in ('answer','holdout','replicas','speculation','e2e','acceptance'):")
    (out/"benchlib.py").write_text(support, encoding="utf-8")
    text = (MAIN/"run_service.py").read_text(encoding="utf-8")
    text = replace_once(text, "a=b.a", "a=b.a\nfrom pathlib import Path\nMEMO_ROOT=Path(__file__).resolve().parents[1]\nplan=json.loads((MEMO_ROOT/'PROTOCOL.json').read_text(encoding='utf-8'))\ncheck=json.loads(Path(__import__('os').environ['MEMO_CHECK_RECEIPT']).read_text(encoding='utf-8'))\na.GATEWAY=Path(__import__('os').environ['MEMO_GATEWAY'])\nassert a.sha(a.GATEWAY)==check['binary_sha256']")
    text = replace_once(text, "root=b.ROOT/'service'/args.name", "root=MEMO_ROOT/'native'/args.name\nroot.parent.mkdir(exist_ok=True)")
    text = replace_once(text, "window_path=b.ROOT/'performance-window.json'", "window_path=MEMO_ROOT/'performance-window.json'")
    text = replace_once(text, "order=args.policies.split(',')", "policies={name:None for name in ('guard-only','memo-only','Gref','Gref-memo')}\nguard_policies=set(policies)\nphase=plan['phases'][__import__('os').environ.get('MEMO_PHASE','memo-only')]\norder=args.policies.split(',')\nassert order==phase['order']")
    injection = """
            control_name='Gref' if name.startswith('Gref') else 'guard-only'
            control_spec=plan['frozen_controls'][control_name]
            control_path=MEMO_ROOT/control_spec['path']
            assert a.sha(control_path)==control_spec['sha256']
            configs['gateway']=b.bound_config(json.loads(control_path.read_text(encoding='utf-8-sig')))
            l3=configs['gateway']['cache']['l3']
            if not l3['eviction'].get('enabled'):
                l3['eviction'].update(owner=plan['owner'],exclusive_collection=True,publication_wait=False)
            l3['query_memo']=dict(plan['query_memo'],enabled=name in ('memo-only','Gref-memo'))
"""
    text = replace_once(text, "            manifest=dict(schema=", injection+"            manifest=dict(schema=")
    # Optional CPU profile is diagnostic and separately identified; native paired
    # acceptance runs default to no profiler. The original load method is intact.
    hook = """
profile_threads=[]
original_aiperf_command=a.aiperf_command
def profile_load_command(folder):
    command=original_aiperf_command(folder)
    if __import__('os').environ.get('MEMO_CPU_PROFILE')=='1':
        def capture():
            before=dict(unix=time.time(),monotonic_ns=time.monotonic_ns())
            try:
                with httpx.Client(trust_env=False,timeout=75) as client:
                    response=client.get(a.h.BASE+'/debug/pprof/profile?seconds=60',headers={'Authorization':'Bearer '+a.h.KEY})
                    response.raise_for_status()
                    (folder/'semantic-cpu.pprof').write_bytes(response.content)
                before.update(ok=True,sha256=a.sha(folder/'semantic-cpu.pprof'))
            except Exception as error:before.update(ok=False,error=str(error))
            before.update(end_unix=time.time(),end_monotonic_ns=time.monotonic_ns())
            (folder/'semantic-cpu-profile.json').write_text(json.dumps(before,indent=2),encoding='utf-8')
        thread=threading.Thread(target=capture);thread.start();profile_threads.append(thread)
    return command
a.aiperf_command=profile_load_command
"""
    text = replace_once(text, "a.Gateway.wait_index=wait_index", "a.Gateway.wait_index=wait_index\n"+hook)
    text = replace_once(text, "    window.update(state='RELEASED'", "    for thread in profile_threads:thread.join()\n    window.update(state='RELEASED'")
    text = replace_once(text, "    concurrency=32,dispatch_seconds=60,grace_seconds=120,", "    memo_protocol=plan,cpu_profile_enabled=__import__('os').environ.get('MEMO_CPU_PROFILE')=='1',\n    concurrency=32,dispatch_seconds=60,grace_seconds=120,")
    ast.parse(text)
    (out/"driver.py").write_text(text, encoding="utf-8")
    report = dict(original={name:sha(MAIN/name) for name in ("run_service.py","benchlib.py")},
                  adapted={p.name:sha(p) for p in out.glob("*.py")},
                  frozen_controls_manifest_sha256=sha(ROOT/"frozen-controls-v8/FROZEN.json"),
                  scope="read-only original dependencies; owned source/cache/service output; no native run")
    (out/"FROZEN.json").write_text(json.dumps(report,indent=2),encoding="utf-8")
    print(json.dumps(report))


if __name__ == "__main__":
    main()
