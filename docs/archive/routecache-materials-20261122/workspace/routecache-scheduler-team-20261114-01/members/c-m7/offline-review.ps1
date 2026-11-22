$ErrorActionPreference = 'Stop'
$memberRoot = $PSScriptRoot
$sourceRoot = Join-Path $memberRoot 'source'
$goFiles = @('internal/routing/general_decode_guard.go', 'internal/routing/general_decode_guard_test.go')
$literalPattern = @'
(?s)//[^\r\n]*|/\*.*?\*/|"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|`[^`]*`
'@
$audits = @()
foreach ($relative in $goFiles) {
    $fileText = [IO.File]::ReadAllText((Join-Path $sourceRoot $relative))
    $clean = [regex]::Replace($fileText, $literalPattern.Trim(), {
        param($match)
        [regex]::Replace($match.Value, '[^\r\n]', ' ')
    })
    $stack = New-Object 'System.Collections.Generic.Stack[char]'
    $lineNumber = 0
    foreach ($line in ($clean -split "`n")) {
        $lineNumber++
        if ($stack.Count -eq 0 -and $line.Trim() -ne '' -and $line -notmatch '^\s*(package\s|import[\s(]|const[\s(]|var[\s(]|type\s|func\s)') {
            throw "Unexpected top-level text in ${relative}:${lineNumber}"
        }
        foreach ($ch in $line.ToCharArray()) {
            if ('({['.Contains([string]$ch)) { $stack.Push($ch) }
            elseif (')}]'.Contains([string]$ch)) {
                if ($stack.Count -eq 0) { throw "Unmatched close in ${relative}:${lineNumber}" }
                $open = $stack.Pop()
                if (($open -eq '(' -and $ch -ne ')') -or ($open -eq '{' -and $ch -ne '}') -or ($open -eq '[' -and $ch -ne ']')) {
                    throw "Mismatched delimiter in ${relative}:${lineNumber}"
                }
            }
        }
    }
    if ($stack.Count -ne 0) { throw "Unclosed delimiter in $relative" }
    $audits += [ordered]@{file=$relative; delimiter_and_top_level_text='PASS'; go_parser='NOT_RUN'}
}
$jsonNames = @('contract-proposal.json', 'readiness-feasibility.json', 'api-contract.json')
foreach ($name in $jsonNames) { Get-Content -Raw -LiteralPath (Join-Path $memberRoot $name) | ConvertFrom-Json | Out-Null }
$receipt = [ordered]@{
    status='PASS_LIMITED_TEXT_AUDIT_ONLY'
    scope='Two new Go files: strip comments/literals, check delimiter balance/top-level declarations; JSON parse. This is not a Go parser, compiler, test or behavior check.'
    audits=$audits
    json_parsed=$jsonNames
    gofmt='NOT_RUN_CONTROLLER_HOLD'
    go_build='NOT_RUN_CONTROLLER_HOLD'
    go_test='NOT_RUN_CONTROLLER_HOLD'
    race='NOT_RUN_CONTROLLER_HOLD'
    service_http_load='NOT_RUN_CONTROLLER_HOLD'
}
$jsonText = $receipt | ConvertTo-Json -Depth 6
[IO.File]::WriteAllText((Join-Path $memberRoot 'offline-review.json'), $jsonText + "`n", (New-Object Text.UTF8Encoding($false)))
$jsonText
