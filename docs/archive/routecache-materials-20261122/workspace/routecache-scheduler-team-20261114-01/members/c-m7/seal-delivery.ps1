$ErrorActionPreference = 'Stop'
$memberRoot = $PSScriptRoot
$sourceRoot = Join-Path $memberRoot 'source'
$baselineRoot = (Resolve-Path -LiteralPath (Join-Path $memberRoot '../../baseline/source')).Path
$files = @('internal/routing/general_decode_guard.go','internal/routing/general_decode_guard_test.go','internal/routing/scheduler.go','docs/interfaces/routing.md')
$encoding = New-Object Text.UTF8Encoding($false)
$patch = New-Object 'System.Collections.Generic.List[string]'
$changes = @()
$priorConsoleEncoding = [Console]::OutputEncoding
try {
    [Console]::OutputEncoding = $encoding
    foreach ($relative in $files) {
        $beforePath = Join-Path $baselineRoot $relative
        $afterPath = Join-Path $sourceRoot $relative
        $beforeHash = $null
        if (Test-Path -LiteralPath $beforePath -PathType Leaf) {
            $beforeHash = (Get-FileHash -LiteralPath $beforePath -Algorithm SHA256).Hash.ToLowerInvariant()
            $diff = @(& git -c core.autocrlf=false -c core.quotepath=false diff --no-index --no-ext-diff --text -- $beforePath $afterPath)
            if ($LASTEXITCODE -gt 1) { throw "diff failed for $relative" }
            foreach ($line in $diff) {
                if ($line.StartsWith('diff --git ')) { $patch.Add("diff --git a/$relative b/$relative") }
                elseif ($line.StartsWith('--- ')) { $patch.Add("--- a/$relative") }
                elseif ($line.StartsWith('+++ ')) { $patch.Add("+++ b/$relative") }
                else { $patch.Add($line) }
            }
        } else {
            $lines = [IO.File]::ReadAllLines($afterPath)
            $patch.Add("diff --git a/$relative b/$relative")
            $patch.Add('new file mode 100644')
            $patch.Add('--- /dev/null')
            $patch.Add("+++ b/$relative")
            $patch.Add("@@ -0,0 +1,$($lines.Count) @@")
            foreach ($line in $lines) { $patch.Add('+' + $line) }
        }
        $changes += [ordered]@{path=$relative; before_sha256=$beforeHash; after_sha256=(Get-FileHash -LiteralPath $afterPath -Algorithm SHA256).Hash.ToLowerInvariant()}
    }
} finally { [Console]::OutputEncoding = $priorConsoleEncoding }
$patchPath = Join-Path $memberRoot 'delivery.patch'
[IO.File]::WriteAllText($patchPath, ($patch -join "`n") + "`n", $encoding)
$manifest = [ordered]@{
    status='OFFLINE_COMPONENT_DELIVERY_NOT_RUNTIME_QUALIFIED'
    contract='CONTRACT-03-M7.json'
    baseline='../../baseline/source'
    source='source'
    files=$changes
    patch_sha256=(Get-FileHash -LiteralPath $patchPath -Algorithm SHA256).Hash.ToLowerInvariant()
    native_go_checks='NOT_RUN_CONTROLLER_HOLD'
}
[IO.File]::WriteAllText((Join-Path $memberRoot 'CHANGES.json'), ($manifest | ConvertTo-Json -Depth 6) + "`n", $encoding)
$manifest | ConvertTo-Json -Depth 6
