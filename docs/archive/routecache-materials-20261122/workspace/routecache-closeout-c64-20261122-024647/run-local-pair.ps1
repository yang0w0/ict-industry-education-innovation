param([Parameter(Mandatory)][string]$Project, [Parameter(Mandatory)][string]$Reference, [Parameter(Mandatory)][string]$Assets)
$ErrorActionPreference = 'Stop'
$env:PYTHONPATH = Join-Path (Split-Path $Reference) 'routecache-blueprint-audit-preflight-20261122\python-deps'
$env:PYTHONDONTWRITEBYTECODE = '1'
$workspace = Split-Path $Reference
$tempPath = Join-Path $PSScriptRoot 'temp'
$mmapPath = Join-Path $PSScriptRoot 'mmap'
New-Item -ItemType Directory -Path $tempPath,$mmapPath | Out-Null
$env:TEMP = $tempPath
$env:TMP = $tempPath
$env:TMPDIR = $tempPath
$env:AIPERF_DATASET_MMAP_CACHE_DIR = $mmapPath
$native = Join-Path $workspace 'aiperf-mock-c200-60s-20261103-002925-0bb14c\venv\Scripts\aiperf.exe'
$rank = Join-Path $workspace 'routecache-l3-fast-design-20261116-01\gpu-runtime\b11175-cuda124\llama-server.exe'
$gguf = Join-Path $workspace 'tools\l3\models\bge-reranker-base-q4_k_m.gguf'
$onnx = Join-Path $Assets 'embedding'
foreach ($domain in @('original-final','unseen-materials')) {
    $prior = Join-Path $Reference $domain
    $run = Join-Path $PSScriptRoot $domain
    New-Item -ItemType Directory -Path $run | Out-Null
    foreach ($file in @('run_c64.py','analyze_c64.py','fixture.json','truth.json','requests.jsonl','dataset-freeze.json','mock.exe')) {
        $source = Join-Path $prior $file
        if (Test-Path -LiteralPath $source) { Copy-Item -LiteralPath $source -Destination $run }
    }
    Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'gateway.exe') -Destination $run
    git -C $Project rev-parse HEAD | Set-Content -LiteralPath (Join-Path $run 'source-head.txt') -Encoding utf8
    git -C $Project status --short | Set-Content -LiteralPath (Join-Path $run 'source-status.txt') -Encoding utf8
    (Get-FileHash -LiteralPath (Join-Path $Project 'services\embedding-onnx\server.py') -Algorithm SHA256).Hash.ToLowerInvariant() |
        Set-Content -LiteralPath (Join-Path $run 'embedding-sidecar.sha256') -Encoding utf8
    $env:RC_C64_RUNNER = Join-Path $run 'run_c64.py'
    @'
import os
from pathlib import Path

path = Path(os.environ["RC_C64_RUNNER"])
source = path.read_text(encoding="utf-8")
needle = '            started = time.monotonic()\n            proc = owned.start("aiperf"'
monitor = '''            if role == "gateway":
                stop_monitoring = threading.Event()
                def monitor_breakers():
                    with (folder / "breaker-samples.jsonl").open("w", encoding="utf-8") as f:
                        while not stop_monitoring.is_set():
                            try:
                                states = json.loads(http(gateway_port, "debug/instances", timeout=.5)[1])["instances"]
                                row = {"time": time.time(), "instances": [
                                    {"id": x["id"], "breaker": x["breaker"], "healthy": x["healthy"]}
                                    for x in states
                                ]}
                            except Exception as exc:
                                row = {"time": time.time(), "sampling_error": str(exc)}
                            f.write(json.dumps(row) + "\\n")
                            f.flush()
                            stop_monitoring.wait(.25)
                observer = threading.Thread(target=monitor_breakers)
                observer.start()
                server_cleanup.callback(observer.join)
                server_cleanup.callback(stop_monitoring.set)
'''
assert source.count(needle) == 1
path.write_text(source.replace(needle, monitor + needle), encoding="utf-8", newline="\n")
'@ | python -
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    python -B (Join-Path $run 'run_c64.py') --project $Project --aiperf $native --onnx $onnx --reranker $rank --reranker-model $gguf --redis 26401 --reference-plan (Join-Path $prior 'plan.json')
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    python -B (Join-Path $run 'analyze_c64.py')
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}
