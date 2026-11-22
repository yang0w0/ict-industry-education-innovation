param([Parameter(Mandatory=$true)][string]$EvidenceRoot)
$ErrorActionPreference = 'Stop'
[System.IO.Directory]::CreateDirectory($EvidenceRoot) | Out-Null
$journalPath = Join-Path $EvidenceRoot 'process-samples.jsonl'
if (Test-Path -LiteralPath $journalPath) { throw 'Observer output already exists' }
$writer = [System.IO.StreamWriter]::new($journalPath, $false, [System.Text.UTF8Encoding]::new($false))
$writer.AutoFlush = $true
$began = [DateTimeOffset]::UtcNow
try {
    $writer.WriteLine((@{event='START';unix_ms=$began.ToUnixTimeMilliseconds();observer_pid=$PID;interval_seconds=2;scope='Read-only process CPU/lifetime and journal metadata; no HTTP or payload inspection'} | ConvertTo-Json -Compress))
    while ($true) {
        $now = [DateTimeOffset]::UtcNow
        $processes = @(Get-Process | Where-Object { $_.ProcessName -match '^(go|compile|link|gateway.*|llama-server|qdrant|mock-backend.*|aiperf.*)$' } | ForEach-Object {
            try { @{pid=$_.Id;name=$_.ProcessName;cpu_seconds=$_.TotalProcessorTime.TotalSeconds;started_utc=$_.StartTime.ToUniversalTime().ToString('o')} } catch { @{pid=$_.Id;name=$_.ProcessName;unavailable=$true} }
        })
        $runRoot = Join-Path (Split-Path $EvidenceRoot -Parent) 'runs\native-v7-yaml-02'
        $journals = @(Get-ChildItem -LiteralPath $runRoot -Filter 'observations.jsonl' -File -Recurse -ErrorAction SilentlyContinue | ForEach-Object { @{path=$_.FullName.Substring($runRoot.Length);bytes=$_.Length;modified_utc=$_.LastWriteTimeUtc.ToString('o')} })
        $writer.WriteLine((@{event='SAMPLE';unix_ms=$now.ToUnixTimeMilliseconds();processes=$processes;journals=$journals} | ConvertTo-Json -Depth 6 -Compress))
        if ((Test-Path -LiteralPath (Join-Path $EvidenceRoot 'STOP')) -or ($now-$began).TotalSeconds -ge 1200) { break }
        Start-Sleep -Seconds 2
    }
} finally {
    $writer.WriteLine((@{event='CLOSED';unix_ms=[DateTimeOffset]::UtcNow.ToUnixTimeMilliseconds();observer_pid=$PID} | ConvertTo-Json -Compress))
    $writer.Dispose()
}
