"""Read-only C64 signal audit and M7 capability checks through a Go overlay."""
import json
import os
from pathlib import Path
import subprocess
import sys
import time

sys.dont_write_bytecode = True
IMPL = Path(__file__).resolve().parent.parent
WORK = IMPL.parent
HANDOFF = IMPL / 'handoff-c64'
ROUND = HANDOFF / 'rounds/C64-R004'
REPO = WORK / 'routecache-stage-delivery-20261106/ch15-main'
OWNER = '01a1e00c-3ef6-71b0-b227-5d9e1e8b79cb'
sys.path.insert(0, str(HANDOFF))
from ledger_helper import sha


def main():
    state = json.loads((HANDOFF / 'STATE.json').read_text('utf-8'))
    assert state['owner_chat']['thread_id'] == OWNER and state['phase'] == 'ACTIVE'
    assert not (WORK / 'routecache-performance-runtime.lock.json').exists()
    check = ROUND / 'capability-checks-02'
    check.mkdir(exist_ok=False)
    observed, excluded = [], []
    for campaign in ('c64-r001', 'c64-r001-can', 'c64-r002', 'c64-r003'):
        root = WORK / 'rc4030-perf' / campaign
        manifest = json.loads((root / 'manifest.json').read_text('utf-8'))
        for arm in manifest['arms']:
            run = root / 'runs' / arm['name']
            if arm['mode'] == 'direct':
                excluded.append(dict(campaign=campaign, window=run.name, reason='DIRECT_RR_HAS_NO_GATEWAY_INSTANCE_SIGNALS'))
                continue
            for position in ('before', 'after'):
                p = run / f'instances-{position}.json'
                doc = json.loads(p.read_text('utf-8'))
                for inst in doc['body']['instances']:
                    sig = inst['signals']
                    observed.append(dict(path=str(p), sha256=sha(p), campaign=campaign,
                        window=run.name, position=position, node=inst['id'],
                        prefill_valid=sig['prefill_valid'],
                        ewma_tpot_valid=sig['ewma_tpot_valid'],
                        instant_tpot_valid=sig['instant_tpot_valid'],
                        tokens_inflight=sig['tokens_inflight'], active_decode=sig['active_decode']))
    assert len(excluded) == 8 and len(observed) == 256 and not any(r['prefill_valid'] for r in observed)
    source = REPO / 'internal/routing/eta_overload_test.go'
    extra = r'''
// R004: positive TPOT cannot make ETA valid when every prefill source is absent.
func TestR004MissingPrefillFallsBackOnActualPick(t *testing.T) {
    reg := buildRegistry(t, 32768, "e1", "e2", "e3", "e4")
    for _, id := range []string{"e1", "e2", "e3", "e4"} {
        reg.Get(id).OnRequestDecode(1, 14, 128)
    }
    s := newSchedWith(t, reg, 100, func(c *Config) { c.Strategy = StrategyEstimatedCompletion })
    defer s.Close()
    body := []byte(`{"model":"m1","messages":[{"role":"user","content":"R004 capability fixture"}],"max_tokens":128,"stream":true}`)
    for n := 0; n < 4; n++ {
        _, d, lease, err := s.Pick("m1", body)
        if err != nil { t.Fatal(err) }
        lease.Cancel()
        if d.CostUnit != "cost" || d.Strategy == "lowest_eta" || d.Strategy == "eta_tie_break_weighted_random" {
            t.Fatalf("missing prefill used ETA: %+v", d)
        }
        for _, c := range d.Candidates {
            if !c.InstantTPOTValid || c.EtaSource != "none" || c.EtaImputed {
                t.Fatalf("missing-only-prefill fixture violated: %+v", c)
            }
        }
    }
    // Positive control: the same actual Pick has millisecond ETA after valid prefill.
    for _, id := range []string{"e1", "e2", "e3", "e4"} {
        reg.Get(id).OnPrefillSample(1, 1, 100)
    }
    _, d, lease, err := s.Pick("m1", body)
    if err != nil { t.Fatal(err) }
    lease.Cancel()
    if d.CostUnit != "ms" { t.Fatalf("positive control failed: %+v", d) }
}
'''
    test_copy = check / 'eta_overload_test.go'
    test_copy.write_text(source.read_text('utf-8') + extra, encoding='utf-8')
    benchmark = REPO / 'internal/routing/hotpath_benchmark_test.go'
    bench_copy = check / 'hotpath_benchmark_test.go'
    original = benchmark.read_text('utf-8')
    assert original.count('[]int{2, 8, 128}') == 1
    bench_copy.write_text(original.replace('[]int{2, 8, 128}', '[]int{4}'), encoding='utf-8')
    overlay = check / 'overlay.json'
    overlay.write_text(json.dumps({'Replace': {str(source): str(test_copy), str(benchmark): str(bench_copy)}}, indent=2), encoding='utf-8')
    # A read-only admission check precedes Go; no services or load are launched here.
    ps = r"@(Get-CimInstance Win32_Process | Where-Object { $_.Name -match '^(gateway|baseline|mock-backend|qdrant|llama-server|go|aiperf)(\.exe)?$' -or ($_.Name -match 'python' -and $_.CommandLine -match 'aiperf|screen_v2|c64_r00[1-3]') } | Select-Object ProcessId,Name) | ConvertTo-Json -Compress"
    processes = subprocess.check_output(['powershell', '-NoProfile', '-Command', ps], text=True).strip()
    assert not processes or processes == '[]', processes
    assert not (WORK / 'routecache-performance-runtime.lock.json').exists()
    command = ['go', 'test', '-overlay', str(overlay), './internal/routing', '-run',
        '^(TestR004MissingPrefillFallsBackOnActualPick|TestEtaModeAvoidsTokenBacklogForLongRequest|TestEtaModeUsesInstantTPOTWhenAvailable|TestEtaMissingSignalsFallBackToClusterNotZero|TestEstimateEtaReportsInvalidWhenNothingUsable|TestEtaClusterFallbackIsNotZero|TestEtaBacklogStillCountedWithoutOwnSpeedSamples|TestEtaModeFallsBackToWeightedCostWhenNoSignalsAtAll)$',
        '-count=1', '-v', '-bench=^BenchmarkPickDecisionLoggingParallel$', '-benchtime=500ms', '-cpu=4', '-benchmem']
    start = time.time()
    result = subprocess.run(command, cwd=REPO, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=dict(os.environ, GOMAXPROCS='4'))
    log = check / 'go-output.txt'
    log.write_bytes(result.stdout)
    report = dict(schema='c64-r004-eta-capability-v1', owner=OWNER,
        command=command, exit_code=result.returncode, elapsed_seconds=time.time()-start,
        snapshot_observations=len(observed), windows=len({(r['campaign'], r['window']) for r in observed}),
        prefill_valid_observations=sum(r['prefill_valid'] for r in observed),
        instant_tpot_valid_observations=sum(r['instant_tpot_valid'] for r in observed),
        ewma_tpot_valid_observations=sum(r['ewma_tpot_valid'] for r in observed),
        evidence=observed, excluded_direct_windows=excluded, overlay_sha256=sha(overlay), test_copy_sha256=sha(test_copy),
        benchmark_copy_sha256=sha(bench_copy), output_sha256=sha(log),
        conclusion='EXCLUDE_ESTIMATED_COMPLETION_UNDER_FROZEN_STAGE_HEADER_FALSE' if result.returncode == 0 else 'CHECK_FAILED',
        limitations=['Snapshots are sampled, not continuous per-Pick evidence.',
            'Missing pure prefill is corroborated by frozen stage-header=false and the public M4/M11 contract; total TTFT cannot supply it.',
            'Actual Pick overlay test is synthetic capability evidence, not a live ETA C64 performance measurement.',
            'Four-node component benchmark measures candidate-evidence construction only; HTTP serialization/log I/O overhead remains included in both live arms.'],
        source_code_changed=False, runtime_started=False, task_complete=False)
    (ROUND / 'eta-capability.json').write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    print(json.dumps({k:v for k,v in report.items() if k not in ['evidence','command']}, ensure_ascii=False))
    print(result.stdout.decode('utf-8', errors='replace'))
    if result.returncode:
        raise SystemExit(result.returncode)


if __name__ == '__main__':
    main()
