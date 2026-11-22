$ErrorActionPreference = 'Stop'
$sourceRoot = Join-Path $PSScriptRoot 'source'
$relativeGo = @('internal/api/critical_path_observation.go','internal/api/critical_path_observation_test.go','internal/api/scalar_observation.go','internal/api/ordinary_stream.go','internal/api/server.go')
$literalPattern = @'
(?s)//[^\r\n]*|/\*.*?\*/|"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|`[^`]*`
'@
$audits = foreach ($relative in $relativeGo) {
    $path = Join-Path $sourceRoot $relative
    $bytes = [IO.File]::ReadAllBytes($path)
    if ($bytes.Length -ge 3 -and $bytes[0] -eq 239 -and $bytes[1] -eq 187 -and $bytes[2] -eq 191) { throw "BOM in $relative" }
    $clean = [regex]::Replace([IO.File]::ReadAllText($path), $literalPattern.Trim(), {param($m) [regex]::Replace($m.Value,'[^\r\n]',' ')})
    $stack = New-Object 'System.Collections.Generic.Stack[char]'
    $lineNumber = 0
    foreach ($line in ($clean -split "`n")) {
        $lineNumber++
        if ($stack.Count -eq 0 -and $line.Trim() -ne '' -and $line -notmatch '^\s*(package\s|import[\s(]|const[\s(]|var[\s(]|type\s|func\s)') { throw "Unexpected top-level text ${relative}:${lineNumber}" }
        foreach ($c in $line.ToCharArray()) {
            if ('({['.Contains([string]$c)) { $stack.Push($c) }
            elseif (')}]'.Contains([string]$c)) {
                if ($stack.Count -eq 0) { throw "Unmatched close ${relative}:${lineNumber}" }
                $open = $stack.Pop()
                if (($open -eq '(' -and $c -ne ')') -or ($open -eq '{' -and $c -ne '}') -or ($open -eq '[' -and $c -ne ']')) { throw "Mismatched delimiter ${relative}:${lineNumber}" }
            }
        }
    }
    if ($stack.Count -ne 0) { throw "Unclosed delimiter $relative" }
    [ordered]@{path=$relative;delimiter_top_level_and_utf8_no_BOM='PASS';go_parser='NOT_RUN'}
}
foreach ($name in @('contract-proposal.json','root-cause-ledger.json','feedback-lineage.json','observation-cost-inventory.json','request-path-summary.json')) { Get-Content -Raw -LiteralPath (Join-Path $PSScriptRoot $name) | ConvertFrom-Json | Out-Null }
$summary = Get-Content -Raw -LiteralPath (Join-Path $PSScriptRoot 'request-path-summary.json') | ConvertFrom-Json
$rows = @(Import-Csv -LiteralPath (Join-Path $PSScriptRoot 'request-path-ledger.csv'))
$hitRows = @(Import-Csv -LiteralPath (Join-Path $PSScriptRoot 'canceled-origin-hit-ledger.csv'))
if ($rows.Count -ne $summary.P_M8_serial.requests -or $rows.Count -ne 1561 -or $hitRows.Count -ne 20) { throw 'Reference ledger row mismatch' }
$receipt = [ordered]@{status='PASS_LIMITED_TEXT_AND_REFERENCE_ARTIFACT_AUDIT_ONLY';audits=@($audits);reference_ledger_rows=$rows.Count;hit_cost_rows=$hitRows.Count;Go_syntax_compilation_behavior='NOT_RUN';gofmt_test_race_HTTP='NOT_RUN_CONTROLLER_HOLD'}
$json = $receipt | ConvertTo-Json -Depth 7
[IO.File]::WriteAllText((Join-Path $PSScriptRoot 'offline-review.json'),$json+"`n",(New-Object Text.UTF8Encoding($false)))
$json
