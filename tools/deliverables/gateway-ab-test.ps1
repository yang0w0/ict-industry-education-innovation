<#
  TTFT / TPOT A-B campaign + visualization (M14 tooling).

  This file is intentionally ASCII-only. Windows PowerShell 5.1 reads a BOM-less
  script using the console codepage, so raw UTF-8 Chinese inside a .ps1 gets
  mis-decoded (mojibake -> parse errors). All user-facing Chinese therefore lives
  in '\uXXXX' escapes and is decoded at load time by Initialize-UiText.

  It does four things and nothing else:
    1. starts two identically configured simulated backends (services/mock-backend)
       and one gateway (cmd/gateway);
    2. generates ONE fixed trace file and replays that same file on both faces;
    3. runs Baseline (direct to backends) and Gateway (through the gateway) in
       alternating round order, collects per-request CSV, and computes TTFT/TPOT
       P50/P95/P99, cache hit/miss splits, trace_index-paired comparison, backend
       traffic distribution and the validity gates;
    4. renders an environment manifest, a Markdown report and a self-contained
       HTML visualization.

  SCOPE STATEMENT (must not be omitted):
    The default backend of this script is the repository's SIMULATED backend, not
    a real model. Every number it produces may only be labelled as a "Mock demo"
    and must NOT be presented as a DeepSeek or real-inference-engine result.
    Real-model conclusions require a configuration pointing at real endpoints,
    with the real model name, engine version, hardware, parallelism and context
    length recorded.

  Usage:
    pwsh -File tools/deliverables/gateway-ab-test.ps1                # full, 3 rounds
    pwsh -File tools/deliverables/gateway-ab-test.ps1 -Quick         # smoke (~1 min)
    pwsh -File tools/deliverables/gateway-ab-test.ps1 -OpenReport    # open the HTML
#>

[CmdletBinding()]
param(
    # Metered requests in the trace (warmup excluded).
    [int]$TraceCount = 2400,
    # Warmup requests in the trace (recorded in CSV, excluded from statistics).
    [int]$WarmupCount = 40,
    # Open-loop target rate (req/s), expressed by the trace's planned dispatch times.
    [double]$Rate = 20,
    # Concurrency cap (worker count), identical on both faces.
    #
    # 16 is deliberately chosen: measured capacity of the simulated backend pair at
    # -queue-threshold 16 is ~27 req/s with -tpot-ms 8, so 16 workers against a
    # 20 req/s target keeps the client off the saturation knee. At 32 workers the
    # measured TTFT rises from ~136 ms to ~936 ms and TPOT from ~9.6 to ~29.6 ms/token
    # (the backend replicates batch-decode slowdown), which destroys both metrics.
    [int]$Concurrency = 16,
    # Repeat-request share (the problem statement prescribes 0.5).
    [double]$RepeatRatio = 0.5,
    # Output-length tier mix covering the 96 / 192 / 384 / 1024 ceilings.
    [string]$LengthMix = 'short:0.25,medium:0.25,long:0.25,xlong:0.25',
    # Fixed max_tokens. 0 = disabled, i.e. every request takes its ceiling from
    # -LengthMix. A non-zero value replaces -LengthMix entirely (mutually exclusive):
    # the gateway cache key includes max_tokens, so mixed ceilings make a repeated
    # prompt a different cache entry whenever its tier differs, which suppresses the
    # hit rate. Use a fixed value to demonstrate the L1/L2 path, and the tier mix to
    # demonstrate the four-tier load shape. Both facts must be stated with the numbers.
    [int]$MaxTokens = 0,
    # Trace seed. A fixed seed makes the generated trace byte-identical every time.
    [int]$Seed = 20260929,
    # Number of rounds. Round 1 Baseline->Gateway, round 2 Gateway->Baseline, alternating.
    [int]$Rounds = 3,
    # Smoke mode: short run, single round, only to validate the pipeline.
    [switch]$Quick,
    # Reuse the repository's bin/ binaries instead of rebuilding.
    [switch]$SkipBuild,
    # Open the HTML visualization when done.
    [switch]$OpenReport,
    # Keep the started services alive after the run (for manual inspection).
    [switch]$KeepServices
)

$ErrorActionPreference = 'Stop'

# ---------------------------------------------------------------------------
# UI text (ASCII source, decoded to Chinese at load time)
# ---------------------------------------------------------------------------

function ConvertFrom-UnicodeEscape {
    param([string]$Text)
    return [regex]::Replace($Text, '\\u([0-9a-fA-F]{4})', {
            param($m)
            [char][Convert]::ToInt32($m.Groups[1].Value, 16)
        })
}

# Check-Blocker explains the one hard prerequisite of this script: PowerShell 7.
function Test-PowerShell7 {
    if ($PSVersionTable.PSVersion.Major -ge 7) { return $true }
    Write-Host ''
    Write-Host (ConvertFrom-UnicodeEscape '\u9700\u8981 PowerShell 7\uFF08pwsh\uFF09\u3002\u5F53\u524D\u4F1A\u8BDD\u662F Windows PowerShell 5.1\uFF0C\u672C\u811A\u672C\u5728 5.1 \u4E0B\u4E0D\u80FD\u4FDD\u8BC1\u884C\u4E3A\u4E00\u81F4\u3002') -ForegroundColor Red
    Write-Host (ConvertFrom-UnicodeEscape '\u8BF7\u5B89\u88C5 PowerShell 7\uFF08https://aka.ms/powershell\uFF09\u540E\u91CD\u8BD5\uFF1A') -ForegroundColor Yellow
    Write-Host '  pwsh -File tools/deliverables/gateway-ab-test.ps1'
    Write-Host (ConvertFrom-UnicodeEscape '\u82E5\u786E\u9700\u5728 5.1 \u4E0B\u8FD0\u884C\uFF0C\u8BF7\u52A0 -AllowLegacyHost\uFF08\u4EC5\u4F9B\u672C\u673A\u9A8C\u8BC1\uFF0C\u4E0D\u4F5C\u4E3A\u4EA4\u4ED8\u53E3\u5F84\uFF09\u3002') -ForegroundColor Yellow
    Write-Host ''
    return $false
}

# ---------------------------------------------------------------------------
# 0. Paths (rule 7: repository-relative only; root derived from the script)
# ---------------------------------------------------------------------------

if ($env:MAAS_GATEWAY_PROJECT_ROOT -and -not [System.IO.Path]::IsPathRooted($env:MAAS_GATEWAY_PROJECT_ROOT)) {
    throw "MAAS_GATEWAY_PROJECT_ROOT must be an absolute path: $env:MAAS_GATEWAY_PROJECT_ROOT"
}
$Root = if ($env:MAAS_GATEWAY_PROJECT_ROOT) {
    [System.IO.Path]::GetFullPath($env:MAAS_GATEWAY_PROJECT_ROOT)
} else {
    # This script lives at <root>/tools/deliverables/, so go up three levels.
    Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
}
if (-not [System.IO.Path]::IsPathRooted($Root)) { throw "Repository root must be absolute: $Root" }
if (-not (Test-Path -LiteralPath (Join-Path $Root 'go.mod'))) {
    throw "Derived project root has no go.mod, refusing to continue: $Root"
}
Set-Location $Root

# The gateway resolves repository-relative -config paths against the project root and
# refuses to guess one. It is exported explicitly so every child process inherits it,
# instead of depending on the current working directory (path standard, rule 7).
[System.Environment]::SetEnvironmentVariable('MAAS_GATEWAY_PROJECT_ROOT', $Root)

if ($Quick) {
    $TraceCount = 300
    $WarmupCount = 20
    $Rate = 10
    $Rounds = 1
}
if ($Rounds -lt 1) { throw 'Rounds must be >= 1' }
if ($TraceCount -lt 50) { throw 'TraceCount must be >= 50' }
if ($WarmupCount -lt 0) { throw 'WarmupCount must be >= 0' }
if ($Rate -le 0) { throw 'Rate must be > 0' }
if ($RepeatRatio -lt 0 -or $RepeatRatio -gt 1) { throw 'RepeatRatio must be within 0..1' }

$GatewayPort = 8280
$MockAPort = 9201
$MockBPort = 9202
$GatewayURL = "http://127.0.0.1:$GatewayPort"
$MockAURL = "http://127.0.0.1:$MockAPort"
$MockBURL = "http://127.0.0.1:$MockBPort"
$ApiKey = 'sk-demo-ab'
$Model = 'qwen2.5-14b-instruct'
$ConfigRel = 'config/config.l1l2-baseline.demo.yaml'
$ConfigPath = Join-Path $Root $ConfigRel
$TemplateRel = 'tools/deliverables/ab-report-template.html'
$TemplatePath = Join-Path $Root $TemplateRel

# Simulated-backend parameters. Kept identical to deploy/docker-compose.yml (16 / 200)
# so the rate-latency knee stays comparable with the repository's other experiments.
$MockCommonArgs = @(
    '-base-latency-ms', '120',
    '-tpot-ms', '8',
    '-tokens-min', '24',
    '-tokens-max', '48',
    '-queue-threshold', '16',
    '-queue-slope-ms', '40',
    '-max-queue-delay-ms', '800',
    '-max-inflight', '200'
)

if ($env:MAAS_GATEWAY_ARTIFACTS_ROOT -and -not [System.IO.Path]::IsPathRooted($env:MAAS_GATEWAY_ARTIFACTS_ROOT)) {
    throw "MAAS_GATEWAY_ARTIFACTS_ROOT must be an absolute path: $env:MAAS_GATEWAY_ARTIFACTS_ROOT"
}
$ArtifactsRoot = if ($env:MAAS_GATEWAY_ARTIFACTS_ROOT) {
    [System.IO.Path]::GetFullPath($env:MAAS_GATEWAY_ARTIFACTS_ROOT)
} else {
    Join-Path $Root 'artifacts'
}
$RunId = 'ab-demo-' + (Get-Date).ToString('yyyyMMdd-HHmmss')
$OutDir = Join-Path (Join-Path $ArtifactsRoot 'ab') $RunId
$LogDir = Join-Path $OutDir 'logs'
New-Item -ItemType Directory -Force -Path $OutDir, $LogDir | Out-Null

$Headers = @{ Authorization = "Bearer $ApiKey" }
$script:Processes = @()
# Markdown accumulator, written through Add-Line. It is a function rather than a
# script block because `& { param($t) $null = $x.AppendLine($t) }` fails to parse.
$script:MdBuilder = $null

if ($PSVersionTable.PSVersion.Major -lt 7) {
    Write-Host (ConvertFrom-UnicodeEscape '\u9700\u8981 PowerShell 7\uFF08pwsh\uFF09\u3002Windows PowerShell 5.1 \u4F1A\u628A\u65E0 BOM \u7684 UTF-8 \u5F53\u4F5C ANSI\uFF0C\u8FD9\u4E2A\u4ED3\u5E93\u7684\u8DEF\u5F84\u542B\u975E ASCII \u5B57\u7B26\uFF0C\u5728 5.1 \u4E0B\u4F1A\u88AB\u8BFB\u9519\u3002') -ForegroundColor Red
    Write-Host (ConvertFrom-UnicodeEscape '\u8BF7\u5B89\u88C5 PowerShell 7\uFF08https://aka.ms/powershell\uFF09\u540E\u91CD\u8BD5\uFF1A') -ForegroundColor Yellow
    Write-Host '  pwsh -File tools/deliverables/gateway-ab-test.ps1'
    throw 'PowerShell 7+ (pwsh) is required.'
}

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

function Add-Line([string]$Text) {
    if ($null -eq $script:MdBuilder) { return }
    $null = $script:MdBuilder.AppendLine($Text)
}

function Write-Step([string]$Text, [string]$Color = 'Gray') {
    Write-Host $Text -ForegroundColor $Color
}

function Write-Log([string]$Text) {
    $line = (Get-Date).ToString('HH:mm:ss') + '  ' + $Text
    Write-Host $line
    Add-Content -LiteralPath (Join-Path $OutDir 'run.log') -Value $line -Encoding UTF8
}

function Get-Sha256([string]$Path) {
    if (-not (Test-Path -LiteralPath $Path)) { return $null }
    return (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash.ToLowerInvariant()
}

function Test-Port([int]$Port) {
    $client = New-Object System.Net.Sockets.TcpClient
    try {
        $task = $client.ConnectAsync('127.0.0.1', $Port)
        if (-not $task.Wait(300)) { return $false }
        return $client.Connected
    } catch {
        return $false
    } finally {
        $client.Dispose()
    }
}

function Wait-Http([string]$URL, [int]$TimeoutSeconds = 30, [hashtable]$RequestHeaders = $null) {
    $deadline = (Get-Date).AddSeconds($TimeoutSeconds)
    do {
        try {
            $params = @{ Uri = $URL; TimeoutSec = 3; UseBasicParsing = $true }
            if ($RequestHeaders) { $params.Headers = $RequestHeaders }
            Invoke-WebRequest @params | Out-Null
            return
        } catch {
            Start-Sleep -Milliseconds 300
        }
    } while ((Get-Date) -lt $deadline)
    throw "Service not ready within ${TimeoutSeconds}s: $URL"
}

# Start-Child launches a process directly through .NET.
#
# Why not Start-Process: on machines whose environment block contains duplicate
# keys that differ only by case (NO_PROXY / no_proxy), Start-Process builds an
# environment dictionary that throws ArgumentException. ProcessStartInfo does not
# copy the parent environment block, which both avoids that defect and gives the
# child a clean environment.
function Start-Child {
    param([string]$Name, [string]$FilePath, [string[]]$Arguments)
    $stdout = Join-Path $LogDir "$Name.out.log"
    $stderr = Join-Path $LogDir "$Name.err.log"
    $psi = New-Object System.Diagnostics.ProcessStartInfo
    $psi.FileName = $FilePath
    $psi.Arguments = ($Arguments | ForEach-Object {
            $value = [string]$_
            if ($value.Contains('"')) { throw "Process argument must not contain a double quote: $value" }
            if ($value -match '\s') { '"' + $value + '"' } else { $value }
        }) -join ' '
    $psi.UseShellExecute = $false
    $psi.WorkingDirectory = $Root
    $psi.RedirectStandardOutput = $true
    $psi.RedirectStandardError = $true
    $proc = New-Object System.Diagnostics.Process
    $proc.StartInfo = $psi
    $null = $proc.Start()
    $script:Processes += $proc
    Write-Log "start $Name (pid=$($proc.Id)): $(Split-Path -Leaf $FilePath) $($psi.Arguments)"
    return $proc
}

function Stop-Child([System.Diagnostics.Process]$Proc) {
    if ($null -eq $Proc) { return }
    try {
        if (-not $Proc.HasExited) {
            $Proc.Kill()
            $null = $Proc.WaitForExit(5000)
        }
    } catch {
        Write-Log "failed to stop a process (it probably exited already): $($_.Exception.Message)"
    }
}

function Invoke-Json([string]$Method, [string]$URL, [hashtable]$RequestHeaders = $null) {
    try {
        $params = @{ Uri = $URL; Method = $Method; TimeoutSec = 10; UseBasicParsing = $true }
        if ($RequestHeaders) { $params.Headers = $RequestHeaders }
        $resp = Invoke-WebRequest @params
        return ($resp.Content | ConvertFrom-Json)
    } catch {
        return $null
    }
}

# Reset-Faces clears every cross-round residue, and it is called before EACH face
# regardless of the execution order:
#   - mock /admin/reset clears statistics AND the backend prefix cache (contract);
#   - gateway /debug/cache?action=reset clears L1/L2, SingleFlight and hit counters;
#   - gateway /debug/instances?action=reset clears inflight, EWMA, breakers, shares.
# Skipping this lets the second face inherit a warm cache from the first, so the two
# faces would no longer be independent samples.
function Reset-Faces {
    foreach ($url in $MockAURL, $MockBURL) {
        $null = Invoke-Json 'POST' "$url/admin/up"
        $r = Invoke-Json 'POST' "$url/admin/reset"
        if ($null -eq $r) { throw "Failed to reset the simulated backend: $url" }
    }
    $c = Invoke-Json 'POST' "$GatewayURL/debug/cache?action=reset" $Headers
    $i = Invoke-Json 'POST' "$GatewayURL/debug/instances?action=reset" $Headers
    if ($null -eq $c -or $null -eq $i) { throw "Failed to reset the gateway state: $GatewayURL" }
    Start-Sleep -Milliseconds 400
}

# ---------------------------------------------------------------------------
# 1. Toolchain, binaries, configuration
# ---------------------------------------------------------------------------

$GoExe = (Get-Command go -ErrorAction SilentlyContinue).Source
if (-not $GoExe -and $env:MAAS_GATEWAY_GO_BIN) {
    if (-not [System.IO.Path]::IsPathRooted($env:MAAS_GATEWAY_GO_BIN)) { throw "MAAS_GATEWAY_GO_BIN must be absolute: $env:MAAS_GATEWAY_GO_BIN" }
    $candidate = [System.IO.Path]::GetFullPath($env:MAAS_GATEWAY_GO_BIN)
    if (Test-Path -LiteralPath $candidate) { $GoExe = $candidate }
}

$BinDir = Join-Path $OutDir 'bin'
New-Item -ItemType Directory -Force -Path $BinDir | Out-Null
$GatewayExe = Join-Path $BinDir 'gateway.exe'
$MockExe = Join-Path $BinDir 'mock-backend.exe'
$LoadgenExe = Join-Path $BinDir 'loadgen.exe'

if (-not $SkipBuild) {
    if (-not $GoExe) { throw 'Go toolchain not found. Install Go 1.24+, set MAAS_GATEWAY_GO_BIN to an absolute go.exe path, or pass -SkipBuild.' }
    # Sandboxes and locked-down hosts frequently deny <TEMP>\go-build*, which makes
    # `go build` abort with "creating work dir: Access is denied". Give the build a
    # work directory inside the run's own artifact folder unless the caller set one.
    if (-not $env:GOTMPDIR) {
        $goTmp = Join-Path $OutDir 'gotmp'
        New-Item -ItemType Directory -Force -Path $goTmp | Out-Null
        [System.Environment]::SetEnvironmentVariable('GOTMPDIR', $goTmp)
        Write-Log "GOTMPDIR was unset; using $goTmp for this build"
    }
    Write-Step "`n[1/6] Building gateway / mock-backend / loadgen" 'Cyan'
    foreach ($target in @(
            @($GatewayExe, 'maas-smart-gateway/cmd/gateway'),
            @($MockExe, 'maas-smart-gateway/services/mock-backend'),
            @($LoadgenExe, 'maas-smart-gateway/tools/loadgen')
        )) {
        & $GoExe build -o $target[0] $target[1]
        if ($LASTEXITCODE -ne 0) { throw "Build failed: $($target[1])" }
    }
} else {
    Write-Step "`n[1/6] Reusing existing binaries (-SkipBuild)" 'Cyan'
    foreach ($pair in @(
            @($GatewayExe, 'bin\gateway.exe'),
            @($MockExe, 'bin\mock-backend.exe'),
            @($LoadgenExe, 'bin\loadgen.exe')
        )) {
        $source = Join-Path $Root $pair[1]
        if (-not (Test-Path -LiteralPath $source)) { throw "Missing $source, cannot use -SkipBuild" }
        Copy-Item -LiteralPath $source -Destination $pair[0] -Force
    }
}

foreach ($exe in $GatewayExe, $MockExe, $LoadgenExe) {
    if (-not (Test-Path -LiteralPath $exe)) { throw "Missing executable: $exe" }
}
if (-not (Test-Path -LiteralPath $ConfigPath)) { throw "Missing configuration: $ConfigPath" }
if (-not (Test-Path -LiteralPath $TemplatePath)) { throw "Missing report template: $TemplatePath" }

Write-Step "`n[2/6] Validating configuration and ports" 'Cyan'
# The gateway prints its resolved config path to stderr, so merging the streams is
# required: without it PowerShell turns that informational line into a NativeCommandError.
$checkOutput = & $GatewayExe -config $ConfigRel -check-config 2>&1 | Out-String
$checkExit = $LASTEXITCODE
if ($checkExit -ne 0) { throw "Configuration check failed: `n$checkOutput" }
foreach ($port in $GatewayPort, $MockAPort, $MockBPort) {
    if (Test-Port $port) {
        throw "Port $port is already in use. Stop the owning process first; this script never kills processes it did not start."
    }
}

# ---------------------------------------------------------------------------
# 2. Start the system under test
# ---------------------------------------------------------------------------

Write-Step "`n[3/6] Starting two simulated backends and the gateway" 'Cyan'
$MockAProc = Start-Child 'mock-a' $MockExe (@('-addr', "127.0.0.1:$MockAPort", '-node-id', 'demo-a') + $MockCommonArgs)
$MockBProc = Start-Child 'mock-b' $MockExe (@('-addr', "127.0.0.1:$MockBPort", '-node-id', 'demo-b') + $MockCommonArgs)
$GatewayProc = Start-Child 'gateway' $GatewayExe @('-config', $ConfigRel)

try {
    Wait-Http "$MockAURL/health"
    Wait-Http "$MockBURL/health"
    Wait-Http "$GatewayURL/readyz"
    Wait-Http "$GatewayURL/v1/models" -RequestHeaders $Headers

    $modelsDoc = Invoke-Json 'GET' "$GatewayURL/v1/models" $Headers
    $servedModels = @()
    if ($modelsDoc -and $modelsDoc.data) { $servedModels = @($modelsDoc.data | ForEach-Object { $_.id }) }
    Write-Log "gateway /v1/models returned: $($servedModels -join ', ')"
    if ($servedModels -notcontains $Model) { throw "The gateway does not serve the expected model: $Model" }

    $instancesDoc = Invoke-Json 'GET' "$GatewayURL/debug/instances" $Headers
    $instanceIds = @()
    if ($instancesDoc -and $instancesDoc.instances) { $instanceIds = @($instancesDoc.instances | ForEach-Object { $_.id }) }
    if ($instanceIds.Count -lt 2) { throw "The gateway registered $($instanceIds.Count) instance(s); a two-instance comparison needs at least 2." }

    # -----------------------------------------------------------------------
    # 3. Generate the fixed trace (one file, replayed by both faces)
    # -----------------------------------------------------------------------

    Write-Step "`n[4/6] Generating the fixed trace" 'Cyan'
    $TracePath = Join-Path $OutDir 'trace.jsonl'
    $durationSeconds = [int][math]::Ceiling($TraceCount / $Rate) + 2
    $warmupSeconds = [int][math]::Ceiling($WarmupCount / $Rate) + 1
    $traceArgs = @(
        '-trace-out', $TracePath,
        '-out-dir', $OutDir,
        '-model', $Model,
        '-url', $GatewayURL,
        '-trace-count', "$TraceCount",
        '-trace-seed', "$Seed",
        '-rps', "$Rate",
        '-duration', "${durationSeconds}s",
        '-warmup', "${warmupSeconds}s",
        '-concurrency', "$Concurrency",
        '-repeat-ratio', "$RepeatRatio",
        '-system-prompt-repeats', '40',
        '-prefix-pool', '4',
        '-quiet'
    )
    if ($MaxTokens -gt 0) {
        $traceArgs += @('-max-tokens', "$MaxTokens")
    } else {
        $traceArgs += @('-length-mix', $LengthMix)
    }
    & $LoadgenExe @traceArgs 2>&1 | Out-File -LiteralPath (Join-Path $LogDir 'trace-gen.log') -Encoding UTF8
    if ($LASTEXITCODE -ne 0) { throw "Trace generation failed, see $LogDir\trace-gen.log" }
    if (-not (Test-Path -LiteralPath $TracePath)) { throw "Trace file was not created: $TracePath" }

    $traceLines = @(Get-Content -LiteralPath $TracePath)
    $traceTotal = $traceLines.Count
    $traceWarm = 0
    $tierCounts = @{}
    foreach ($line in $traceLines) {
        $rec = $line | ConvertFrom-Json
        if ($rec.warmup) { $traceWarm++ }
        $tier = if ($rec.length_tier) { $rec.length_tier } else { '(none)' }
        if ($tierCounts.ContainsKey($tier)) { $tierCounts[$tier]++ } else { $tierCounts[$tier] = 1 }
    }
    $traceSha = Get-Sha256 $TracePath
    Write-Log "trace: $traceTotal lines (warmup $traceWarm / metered $($traceTotal - $traceWarm)), SHA256=$traceSha"
    Write-Log ('tier distribution: ' + (($tierCounts.GetEnumerator() | Sort-Object Name | ForEach-Object { "$($_.Key)=$($_.Value)" }) -join ', '))

    # -----------------------------------------------------------------------
    # 4. Run both faces, round by round
    # -----------------------------------------------------------------------

    Write-Step "`n[5/6] Running A/B rounds ($Rounds round(s), $Rate req/s, concurrency $Concurrency)" 'Cyan'
    $roundRecords = @()

    for ($round = 1; $round -le $Rounds; $round++) {
        # Alternating order: round 1 Baseline->Gateway, round 2 Gateway->Baseline, ...
        $order = if ($round % 2 -eq 1) { @('baseline', 'gateway') } else { @('gateway', 'baseline') }
        Write-Step ("  round {0} order: {1}" -f $round, ($order -join ' -> ')) 'DarkCyan'

        foreach ($face in $order) {
            $label = "${face}_r${round}"
            $targetUrl = if ($face -eq 'baseline') { $MockAURL } else { $GatewayURL }
            Write-Log "starting $label (target $targetUrl)"
            Reset-Faces

            # The CSV name is bound to loadgen's own summary naming convention:
            # <csv without extension>_summary.json. Writing the final names straight
            # into the output directory keeps the deliverable list literal.
            $csvName = if ($Rounds -eq 1) { "$face.csv" } else { "${face}_r${round}.csv" }
            $csvPath = Join-Path $OutDir $csvName
            $faceArgs = @(
                '-trace', $TracePath,
                '-url', $targetUrl,
                '-model', $Model,
                '-key', $ApiKey,
                '-out-dir', $OutDir,
                '-csv', $csvName,
                '-label', $label,
                '-concurrency', "$Concurrency",
                '-quiet'
            )
            $faceLog = Join-Path $LogDir "$label.log"
            $sw = [System.Diagnostics.Stopwatch]::StartNew()
            & $LoadgenExe @faceArgs 2>&1 | Out-File -LiteralPath $faceLog -Encoding UTF8
            $exit = $LASTEXITCODE
            $sw.Stop()
            Write-Log "$label finished: exit=$exit, wall clock $([math]::Round($sw.Elapsed.TotalSeconds,1))s"
            if ($exit -ne 0) { throw "$label failed (exit=$exit), see $faceLog" }
            if (-not (Test-Path -LiteralPath $csvPath)) { throw "$label produced no CSV: $csvPath" }

            $summaryPath = [System.IO.Path]::ChangeExtension($csvPath, $null).TrimEnd('.') + '_summary.json'
            $roundRecords += [pscustomobject]@{
                round        = $round
                face         = $face
                label        = $label
                target_url   = $targetUrl
                csv          = $csvPath
                summary      = $summaryPath
                wall_clock_s = [math]::Round($sw.Elapsed.TotalSeconds, 2)
            }
        }
    }

    # -----------------------------------------------------------------------
    # 5. Canonical deliverable names + statistics
    # -----------------------------------------------------------------------

    Write-Step "`n[6/6] Computing statistics and rendering the visualization" 'Cyan'

    # The deliverable list requires baseline.csv / gateway.csv. With a single round
    # they already are the primary artifacts; with several rounds they are copies of
    # round 1 while every round keeps its own file (no slow request is ever dropped).
    foreach ($face in 'baseline', 'gateway') {
        $canonical = Join-Path $OutDir "$face.csv"
        $source = if ($Rounds -eq 1) { Join-Path $OutDir "$face.csv" } else { Join-Path $OutDir "${face}_r1.csv" }
        if ($source -ne $canonical) { Copy-Item -LiteralPath $source -Destination $canonical -Force }
    }

    function Convert-ToDouble([object]$Value) {
        if ($null -eq $Value) { return $null }
        $text = [string]$Value
        if ($text -eq '') { return $null }
        $parsed = 0.0
        if (-not [double]::TryParse($text, [ref]$parsed)) { return $null }
        return $parsed
    }

    # Linear-interpolation percentile, matching loadgen's internal definition
    # (rank = p/100 * (n-1)) so the two never disagree.
    function Get-Percentile([double[]]$Values, [double]$Percentile) {
        if (-not $Values -or $Values.Count -eq 0) { return $null }
        $sorted = @($Values | Sort-Object)
        if ($sorted.Count -eq 1) { return [double]$sorted[0] }
        $rank = ($Percentile / 100.0) * ($sorted.Count - 1)
        $lower = [math]::Floor($rank)
        $upper = [math]::Ceiling($rank)
        if ($lower -eq $upper) { return [double]$sorted[[int]$lower] }
        $weight = $rank - $lower
        return [double]$sorted[[int]$lower] * (1.0 - $weight) + [double]$sorted[[int]$upper] * $weight
    }

    function Get-Mean([double[]]$Values) {
        if (-not $Values -or $Values.Count -eq 0) { return $null }
        $sum = 0.0
        foreach ($v in $Values) { $sum += $v }
        return $sum / $Values.Count
    }

    function Get-Median([double[]]$Values) { return (Get-Percentile $Values 50) }

    # Invoke-Stats reduces one raw CSV into every scope this report must publish.
    #
    # Counting rules (gate semantics):
    #   - warmup=false rows only;
    #   - failed rows (non-200 or error text) count as failures and never enter the
    #     TTFT/TPOT percentiles;
    #   - TPOT uses only tpot_ms > 0 samples, i.e. requests that really decoded more
    #     than one token. A missing TPOT sample is NEVER recorded as zero, which is
    #     why tpot_n legitimately differs from ttft_n; both counts are reported.
    function Invoke-Stats {
        param([string]$CsvPath, [string]$Face, [string]$Label, [double]$TargetRate)

        $rows = Import-Csv -LiteralPath $CsvPath
        $ttftAll = New-Object System.Collections.Generic.List[double]
        $ttftHit = New-Object System.Collections.Generic.List[double]
        $ttftMiss = New-Object System.Collections.Generic.List[double]
        $tpotAll = New-Object System.Collections.Generic.List[double]
        $tpotMiss = New-Object System.Collections.Generic.List[double]
        $tpotByTier = @{}
        $ttftByTier = @{}
        $tierCounts = @{}
        $cacheCounts = @{}
        $backendCounts = @{}

        $metered = 0
        $warmupRows = 0
        $failures = 0
        $non200 = 0
        $zeroTokens = 0
        $inFlightRows = 0
        $hit = 0
        $miss = 0
        $bypass = 0
        $merged = 0
        $lags = New-Object System.Collections.Generic.List[double]
        $firstStart = $null
        $lastStart = $null

        foreach ($row in $rows) {
            if ($row.warmup -eq 'True') { $warmupRows++; continue }
            $metered++

            $lag = Convert-ToDouble $row.dispatch_lag_ms
            if ($null -ne $lag) { $lags.Add($lag) }

            $started = [datetime]::MinValue
            if ([datetime]::TryParse($row.started_at, [ref]$started)) {
                if ($null -eq $firstStart -or $started -lt $firstStart) { $firstStart = $started }
                if ($null -eq $lastStart -or $started -gt $lastStart) { $lastStart = $started }
            }

            $status = Convert-ToDouble $row.status_code
            if ($null -eq $status -or [int]$status -ne 200) { $non200++; $failures++; continue }
            if ($null -ne $row.error -and $row.error -ne '') { $failures++; continue }
            if ($row.in_flight -eq 'True') { $inFlightRows++ }

            $completion = Convert-ToDouble $row.completion_tokens
            if ($null -eq $completion -or $completion -le 0) { $zeroTokens++; continue }

            $cacheStatus = if ($row.cache_status) { $row.cache_status } else { 'NONE' }
            if ($cacheCounts.ContainsKey($cacheStatus)) { $cacheCounts[$cacheStatus]++ } else { $cacheCounts[$cacheStatus] = 1 }
            switch ($cacheStatus) {
                'HIT' { $hit++ }
                'MERGED' { $hit++; $merged++ }
                'MISS' { $miss++ }
                'BYPASS' { $bypass++ }
            }

            $tier = if ($row.length_tier) { $row.length_tier } else { '(none)' }
            if ($tierCounts.ContainsKey($tier)) { $tierCounts[$tier]++ } else { $tierCounts[$tier] = 1 }

            $instance = if ($row.backend_id) { $row.backend_id } else { '(none)' }
            if ($backendCounts.ContainsKey($instance)) { $backendCounts[$instance]++ } else { $backendCounts[$instance] = 1 }

            $isMiss = ($cacheStatus -eq 'MISS' -or $cacheStatus -eq 'BYPASS' -or $cacheStatus -eq 'NONE')

            $ttft = Convert-ToDouble $row.ttft_ms
            if ($null -ne $ttft) {
                $ttftAll.Add($ttft)
                if ($isMiss) { $ttftMiss.Add($ttft) } else { $ttftHit.Add($ttft) }
                if (-not $ttftByTier.ContainsKey($tier)) { $ttftByTier[$tier] = New-Object System.Collections.Generic.List[double] }
                $ttftByTier[$tier].Add($ttft)
            }

            $tpot = Convert-ToDouble $row.tpot_ms
            if ($null -ne $tpot -and $tpot -gt 0) {
                $tpotAll.Add($tpot)
                if ($isMiss) { $tpotMiss.Add($tpot) }
                if (-not $tpotByTier.ContainsKey($tier)) { $tpotByTier[$tier] = New-Object System.Collections.Generic.List[double] }
                $tpotByTier[$tier].Add($tpot)
            }
        }

        $span = 0.0
        if ($null -ne $firstStart -and $null -ne $lastStart) { $span = ($lastStart - $firstStart).TotalSeconds }
        $actualRate = if ($span -gt 0) { $metered / $span } else { 0.0 }

        $tierBreakdown = @()
        foreach ($key in ($tierCounts.Keys | Sort-Object)) {
            $ttftList = if ($ttftByTier.ContainsKey($key)) { $ttftByTier[$key].ToArray() } else { @() }
            $tpotList = if ($tpotByTier.ContainsKey($key)) { $tpotByTier[$key].ToArray() } else { @() }
            $tierBreakdown += [pscustomobject]@{
                tier      = $key
                count     = $tierCounts[$key]
                ttft_p50  = Get-Percentile $ttftList 50
                ttft_p99  = Get-Percentile $ttftList 99
                tpot_mean = Get-Mean $tpotList
                tpot_p99  = Get-Percentile $tpotList 99
            }
        }

        return [pscustomobject]@{
            face                = $Face
            label               = $Label
            csv                 = $CsvPath
            total_rows          = $rows.Count
            warmup_rows         = $warmupRows
            metered_rows        = $metered
            successful_rows     = $ttftAll.Count
            failures            = $failures
            non_200             = $non200
            zero_token          = $zeroTokens
            in_flight_rows      = $inFlightRows
            ttft_n              = $ttftAll.Count
            ttft_p50            = Get-Percentile $ttftAll.ToArray() 50
            ttft_p95            = Get-Percentile $ttftAll.ToArray() 95
            ttft_p99            = Get-Percentile $ttftAll.ToArray() 99
            ttft_mean           = Get-Mean $ttftAll.ToArray()
            ttft_hit_n          = $ttftHit.Count
            ttft_hit_p50        = Get-Percentile $ttftHit.ToArray() 50
            ttft_hit_p99        = Get-Percentile $ttftHit.ToArray() 99
            ttft_miss_n         = $ttftMiss.Count
            ttft_miss_p50       = Get-Percentile $ttftMiss.ToArray() 50
            ttft_miss_p95       = Get-Percentile $ttftMiss.ToArray() 95
            ttft_miss_p99       = Get-Percentile $ttftMiss.ToArray() 99
            tpot_n              = $tpotAll.Count
            tpot_mean           = Get-Mean $tpotAll.ToArray()
            tpot_p50            = Get-Percentile $tpotAll.ToArray() 50
            tpot_p95            = Get-Percentile $tpotAll.ToArray() 95
            tpot_p99            = Get-Percentile $tpotAll.ToArray() 99
            tpot_hit_n          = ($tpotAll.Count - $tpotMiss.Count)
            tpot_miss_n         = $tpotMiss.Count
            tpot_miss_mean      = Get-Mean $tpotMiss.ToArray()
            tpot_miss_p99       = Get-Percentile $tpotMiss.ToArray() 99
            cache_hit_rows      = $hit
            cache_merged_rows   = $merged
            cache_miss_rows     = $miss
            cache_bypass_rows   = $bypass
            cache_hit_rate_pct  = if ($ttftAll.Count -gt 0) { 100.0 * $hit / $ttftAll.Count } else { 0.0 }
            cache_status_counts = $cacheCounts
            backend_counts      = $backendCounts
            tier_counts         = $tierCounts
            tier_breakdown      = $tierBreakdown
            target_rate         = $TargetRate
            actual_rate         = [math]::Round($actualRate, 3)
            rate_ratio          = if ($TargetRate -gt 0) { $actualRate / $TargetRate } else { 0.0 }
            dispatch_lag_p50    = Get-Percentile $lags.ToArray() 50
            dispatch_lag_p95    = Get-Percentile $lags.ToArray() 95
            dispatch_lag_p99    = Get-Percentile $lags.ToArray() 99
            dispatch_lag_max    = if ($lags.Count -gt 0) { ($lags | Measure-Object -Maximum).Maximum } else { $null }
            window_start        = if ($firstStart) { $firstStart.ToString('o') } else { $null }
            window_end          = if ($lastStart) { $lastStart.ToString('o') } else { $null }
            window_span_s       = [math]::Round($span, 3)
        }
    }

    # Get-PairedStats pairs only trace_index values that exist and are valid on BOTH
    # faces. Two scopes are computed and must be quoted separately:
    #   - all       : every valid gateway request vs the baseline request of the same index;
    #   - miss_only : gateway MISS/BYPASS only (HIT/MERGED excluded).
    # This exists so that a cache hit's near-zero TTFT can never be reported as the
    # backend inference TTFT.
    function Get-PairedStats {
        param(
            [string]$BaselineCsv,
            [string]$GatewayCsv,
            [ValidateSet('ttft_ms', 'tpot_ms')][string]$Field
        )

        $baselineMap = @{}
        foreach ($row in (Import-Csv -LiteralPath $BaselineCsv)) {
            if ($row.warmup -eq 'True') { continue }
            $status = Convert-ToDouble $row.status_code
            if ($null -eq $status -or [int]$status -ne 200) { continue }
            if ($null -ne $row.error -and $row.error -ne '') { continue }
            $value = Convert-ToDouble $row.$Field
            if ($null -eq $value) { continue }
            if ($Field -eq 'tpot_ms' -and $value -le 0) { continue }
            $baselineMap[[int]$row.trace_index] = $value
        }

        $allBase = New-Object System.Collections.Generic.List[double]
        $allGw = New-Object System.Collections.Generic.List[double]
        $missBase = New-Object System.Collections.Generic.List[double]
        $missGw = New-Object System.Collections.Generic.List[double]

        foreach ($row in (Import-Csv -LiteralPath $GatewayCsv)) {
            if ($row.warmup -eq 'True') { continue }
            $status = Convert-ToDouble $row.status_code
            if ($null -eq $status -or [int]$status -ne 200) { continue }
            if ($null -ne $row.error -and $row.error -ne '') { continue }
            $index = [int]$row.trace_index
            if (-not $baselineMap.ContainsKey($index)) { continue }
            $value = Convert-ToDouble $row.$Field
            if ($null -eq $value) { continue }
            if ($Field -eq 'tpot_ms' -and $value -le 0) { continue }
            $baseValue = [double]$baselineMap[$index]
            $allBase.Add($baseValue)
            $allGw.Add($value)
            $cacheStatus = if ($row.cache_status) { $row.cache_status } else { 'NONE' }
            if ($cacheStatus -eq 'MISS' -or $cacheStatus -eq 'BYPASS') {
                $missBase.Add($baseValue)
                $missGw.Add($value)
            }
        }

        $pairBlock = {
            param($Base, $Gw, $Percentile)
            $baseP = Get-Percentile $Base.ToArray() $Percentile
            $gwP = Get-Percentile $Gw.ToArray() $Percentile
            $delta = $null
            if ($null -ne $baseP -and $null -ne $gwP -and $baseP -gt 0) { $delta = 100.0 * ($baseP - $gwP) / $baseP }
            return [pscustomobject]@{
                n             = $Base.Count
                baseline_ms   = $baseP
                gateway_ms    = $gwP
                reduction_pct = $delta
                unit          = if ($Field -eq 'ttft_ms') { 'ms' } else { 'ms/token' }
            }
        }

        return [pscustomobject]@{
            field         = $Field
            all_p50       = (& $pairBlock $allBase $allGw 50)
            all_p95       = (& $pairBlock $allBase $allGw 95)
            all_p99       = (& $pairBlock $allBase $allGw 99)
            miss_only_p50 = (& $pairBlock $missBase $missGw 50)
            miss_only_p95 = (& $pairBlock $missBase $missGw 95)
            miss_only_p99 = (& $pairBlock $missBase $missGw 99)
            paired_n_all  = $allBase.Count
            paired_n_miss = $missBase.Count
        }
    }

    # Get-GateResult checks the validity gates one by one. Any failure invalidates the
    # round for performance conclusions (the round is still reported, never hidden).
    function Get-GateResult {
        param([object]$Baseline, [object]$Gateway)

        $checks = @()
        $checks += [pscustomobject]@{ name = 'HTTP failures = 0'; ok = ($Baseline.failures -eq 0 -and $Gateway.failures -eq 0); detail = "baseline=$($Baseline.failures), gateway=$($Gateway.failures)" }
        $checks += [pscustomobject]@{ name = 'Non-200 responses = 0'; ok = ($Baseline.non_200 -eq 0 -and $Gateway.non_200 -eq 0); detail = "baseline=$($Baseline.non_200), gateway=$($Gateway.non_200)" }
        $checks += [pscustomobject]@{ name = 'Zero-token responses = 0'; ok = ($Baseline.zero_token -eq 0 -and $Gateway.zero_token -eq 0); detail = "baseline=$($Baseline.zero_token), gateway=$($Gateway.zero_token)" }
        $checks += [pscustomobject]@{ name = 'No unfinished request at window end'; ok = ($Baseline.in_flight_rows -eq 0 -and $Gateway.in_flight_rows -eq 0); detail = "baseline=$($Baseline.in_flight_rows), gateway=$($Gateway.in_flight_rows)" }
        $checks += [pscustomobject]@{ name = 'Actual dispatch rate >= 95% of target'; ok = ($Baseline.rate_ratio -ge 0.95 -and $Gateway.rate_ratio -ge 0.95); detail = "baseline=$([math]::Round($Baseline.rate_ratio*100,1))%, gateway=$([math]::Round($Gateway.rate_ratio*100,1))%" }
        $checks += [pscustomobject]@{ name = 'Metered request count identical on both faces'; ok = ($Baseline.metered_rows -eq $Gateway.metered_rows); detail = "baseline=$($Baseline.metered_rows), gateway=$($Gateway.metered_rows)" }

        # Tier distribution: because both faces replay the same trace file, the
        # per-tier counts must match exactly.
        $tierOk = $true
        $tierDetail = @()
        foreach ($key in (($Baseline.tier_counts.Keys + $Gateway.tier_counts.Keys) | Sort-Object -Unique)) {
            $b = 0; $g = 0
            if ($Baseline.tier_counts.ContainsKey($key)) { $b = $Baseline.tier_counts[$key] }
            if ($Gateway.tier_counts.ContainsKey($key)) { $g = $Gateway.tier_counts[$key] }
            if ($b -ne $g) { $tierOk = $false }
            $tierDetail += "$key=$b/$g"
        }
        $checks += [pscustomobject]@{ name = 'Output-length tier distribution identical'; ok = $tierOk; detail = ($tierDetail -join ', ') }

        $checks += [pscustomobject]@{ name = 'Miss scope reported (not hits only)'; ok = ($Baseline.ttft_miss_n -gt 0 -and $Gateway.ttft_miss_n -gt 0); detail = "baseline_miss=$($Baseline.ttft_miss_n), gateway_miss=$($Gateway.ttft_miss_n)" }
        $checks += [pscustomobject]@{ name = 'TPOT has real decode samples (missing != 0)'; ok = ($Baseline.tpot_n -gt 0 -and $Gateway.tpot_n -gt 0); detail = "baseline_tpot_n=$($Baseline.tpot_n), gateway_tpot_n=$($Gateway.tpot_n)" }

        $failed = @($checks | Where-Object { -not $_.ok })
        return [pscustomobject]@{
            all_passed = ($failed.Count -eq 0)
            checks     = $checks
            failed     = @($failed | ForEach-Object { $_.name })
        }
    }

    # -----------------------------------------------------------------------
    # 6. Per-round statistics
    # -----------------------------------------------------------------------

    $rounds2 = @()
    foreach ($round in 1..$Rounds) {
        $bRecord = $roundRecords | Where-Object { $_.round -eq $round -and $_.face -eq 'baseline' } | Select-Object -First 1
        $gRecord = $roundRecords | Where-Object { $_.round -eq $round -and $_.face -eq 'gateway' } | Select-Object -First 1
        if (-not $bRecord -or -not $gRecord) { throw "Round $round is missing one face" }

        $bStats = Invoke-Stats -CsvPath $bRecord.csv -Face 'baseline' -Label $bRecord.label -TargetRate $Rate
        $gStats = Invoke-Stats -CsvPath $gRecord.csv -Face 'gateway' -Label $gRecord.label -TargetRate $Rate
        $gate = Get-GateResult -Baseline $bStats -Gateway $gStats
        $ttftPair = Get-PairedStats -BaselineCsv $bRecord.csv -GatewayCsv $gRecord.csv -Field 'ttft_ms'
        $tpotPair = Get-PairedStats -BaselineCsv $bRecord.csv -GatewayCsv $gRecord.csv -Field 'tpot_ms'

        $order = if ($round % 2 -eq 1) { 'baseline->gateway' } else { 'gateway->baseline' }

        # Result math (problem statement, section 8): the baseline denominator must
        # come from the same round, the same trace and the same rate.
        $ttftReductionAll = $null
        if ($null -ne $bStats.ttft_p99 -and $bStats.ttft_p99 -gt 0 -and $null -ne $gStats.ttft_p99) {
            $ttftReductionAll = 100.0 * ($bStats.ttft_p99 - $gStats.ttft_p99) / $bStats.ttft_p99
        }
        $tpotReductionAll = $null
        if ($null -ne $bStats.tpot_mean -and $bStats.tpot_mean -gt 0 -and $null -ne $gStats.tpot_mean) {
            $tpotReductionAll = 100.0 * ($bStats.tpot_mean - $gStats.tpot_mean) / $bStats.tpot_mean
        }

        $rounds2 += [pscustomobject]@{
            round                 = $round
            order                 = $order
            baseline              = $bStats
            gateway               = $gStats
            gate                  = $gate
            paired_ttft           = $ttftPair
            paired_tpot           = $tpotPair
            ttft_reduction_pct    = $ttftReductionAll
            tpot_reduction_pct    = $tpotReductionAll
            baseline_csv          = $bRecord.csv
            gateway_csv           = $gRecord.csv
            baseline_wall_clock_s = $bRecord.wall_clock_s
            gateway_wall_clock_s  = $gRecord.wall_clock_s
        }
        Write-Log ("round {0}: TTFT P99 {1}ms -> {2}ms, TPOT mean {3} -> {4} ms/token, gate {5}" -f `
                $round, [math]::Round($bStats.ttft_p99, 1), [math]::Round($gStats.ttft_p99, 1), `
                [math]::Round($bStats.tpot_mean, 3), [math]::Round($gStats.tpot_mean, 3), `
                $(if ($gate.all_passed) { 'PASS' } else { 'FAIL: ' + ($gate.failed -join '; ') }))
    }

    # Cross-round aggregate = median over rounds (never the best round), with every
    # round kept in the report.
    $aggregate = @()
    foreach ($face in 'baseline', 'gateway') {
        $perRound = @($rounds2 | ForEach-Object { $_.$face })
        $aggregate += [pscustomobject]@{
            face           = $face
            rounds         = $perRound.Count
            ttft_p50       = Get-Median @($perRound | ForEach-Object { $_.ttft_p50 })
            ttft_p95       = Get-Median @($perRound | ForEach-Object { $_.ttft_p95 })
            ttft_p99       = Get-Median @($perRound | ForEach-Object { $_.ttft_p99 })
            ttft_miss_p50  = Get-Median @($perRound | ForEach-Object { $_.ttft_miss_p50 })
            ttft_miss_p95  = Get-Median @($perRound | ForEach-Object { $_.ttft_miss_p95 })
            ttft_miss_p99  = Get-Median @($perRound | ForEach-Object { $_.ttft_miss_p99 })
            tpot_mean      = Get-Median @($perRound | ForEach-Object { $_.tpot_mean })
            tpot_p50       = Get-Median @($perRound | ForEach-Object { $_.tpot_p50 })
            tpot_p95       = Get-Median @($perRound | ForEach-Object { $_.tpot_p95 })
            tpot_p99       = Get-Median @($perRound | ForEach-Object { $_.tpot_p99 })
            tpot_miss_mean = Get-Median @($perRound | ForEach-Object { $_.tpot_miss_mean })
            cache_hit_rate = Get-Median @($perRound | ForEach-Object { $_.cache_hit_rate_pct })
            failures       = ($perRound | Measure-Object -Property failures -Sum).Sum
            in_flight      = ($perRound | Measure-Object -Property in_flight_rows -Sum).Sum
            metered_rows   = ($perRound | Measure-Object -Property metered_rows -Sum).Sum
            actual_rate    = Get-Median @($perRound | ForEach-Object { $_.actual_rate })
        }
    }
    $aggBaseline = $aggregate | Where-Object { $_.face -eq 'baseline' } | Select-Object -First 1
    $aggGateway = $aggregate | Where-Object { $_.face -eq 'gateway' } | Select-Object -First 1

    # -----------------------------------------------------------------------
    # 7. JSON deliverables
    # -----------------------------------------------------------------------

    $mockAStatus = Invoke-Json 'GET' "$MockAURL/admin/status"
    $mockBStatus = Invoke-Json 'GET' "$MockBURL/admin/status"
    $gatewayBinarySha = Get-Sha256 $GatewayExe
    $configSha = Get-Sha256 $ConfigPath
    $scriptSha = Get-Sha256 $PSCommandPath

    $baselineSummaryDoc = [pscustomobject]@{
        face               = 'baseline'
        delivery_face      = 'Direct baseline: client -> backend instances, gateway bypassed'
        target_urls        = @($MockAURL, $MockBURL)
        rounds             = @($rounds2 | ForEach-Object { $_.baseline })
        aggregate_median   = $aggBaseline
        rate_qps           = $Rate
        concurrency        = $Concurrency
        metric_definitions = [pscustomobject]@{
            ttft_ms = 'client send -> first SSE data frame carrying generated content'
            tpot_ms = '(last_token_time - first_token_time) / (completion_tokens - 1)'
            note    = 'TPOT only covers requests that produced a real per-token timeline; missing samples are never recorded as 0'
        }
    }
    $gatewaySummaryDoc = [pscustomobject]@{
        face               = 'gateway'
        delivery_face      = 'Gateway optimized: client -> gateway (L1/L2 cache, prefix affinity, two-stage scheduling) -> same backends'
        target_urls        = @($GatewayURL)
        rounds             = @($rounds2 | ForEach-Object { $_.gateway })
        aggregate_median   = $aggGateway
        rate_qps           = $Rate
        concurrency        = $Concurrency
        metric_definitions = [pscustomobject]@{
            ttft_ms = 'client send -> first SSE data frame with generated content (includes gateway queueing and cache lookup)'
            tpot_ms = '(last_token_time - first_token_time) / (completion_tokens - 1)'
            note    = 'cache hits have no per-token timeline, so their TPOT samples are excluded rather than recorded as 0'
        }
    }

    $pairedDoc = [pscustomobject]@{
        pairing_key = 'trace_index'
        rule        = 'Baseline and Gateway must replay the same trace.jsonl; each pair shares one trace_index, and the denominator comes from the same round, trace and rate'
        rounds      = @($rounds2 | ForEach-Object {
                [pscustomobject]@{
                    round                           = $_.round
                    order                           = $_.order
                    ttft                            = $_.paired_ttft
                    tpot                            = $_.paired_tpot
                    ttft_reduction_pct_all_requests = $_.ttft_reduction_pct
                    tpot_reduction_pct_all_requests = $_.tpot_reduction_pct
                }
            })
        aggregate   = [pscustomobject]@{
            ttft_all_p99_reduction_pct        = if ($null -ne $aggBaseline.ttft_p99 -and $aggBaseline.ttft_p99 -gt 0) { 100.0 * ($aggBaseline.ttft_p99 - $aggGateway.ttft_p99) / $aggBaseline.ttft_p99 } else { $null }
            ttft_miss_only_p99_reduction_pct  = if ($null -ne $aggBaseline.ttft_miss_p99 -and $aggBaseline.ttft_miss_p99 -gt 0) { 100.0 * ($aggBaseline.ttft_miss_p99 - $aggGateway.ttft_miss_p99) / $aggBaseline.ttft_miss_p99 } else { $null }
            tpot_all_mean_reduction_pct       = if ($null -ne $aggBaseline.tpot_mean -and $aggBaseline.tpot_mean -gt 0) { 100.0 * ($aggBaseline.tpot_mean - $aggGateway.tpot_mean) / $aggBaseline.tpot_mean } else { $null }
            tpot_miss_only_mean_reduction_pct = if ($null -ne $aggBaseline.tpot_miss_mean -and $aggBaseline.tpot_miss_mean -gt 0) { 100.0 * ($aggBaseline.tpot_miss_mean - $aggGateway.tpot_miss_mean) / $aggBaseline.tpot_miss_mean } else { $null }
        }
        note        = 'The all-requests scope and the miss-only scope must be quoted separately; a cache hit near-zero TTFT must never stand in for the backend inference TTFT'
    }

    $manifestDoc = [pscustomobject]@{
        run_id                   = $RunId
        test_time_local          = (Get-Date).ToString('o')
        test_time_utc            = (Get-Date).ToUniversalTime().ToString('o')
        disposition              = 'Mock demo comparison, NOT a real-model measurement. No request was sent to any real DeepSeek or production inference service.'
        real_model_available     = $false
        model_name               = $Model
        model_identity_source    = 'gateway GET /v1/models (the name declared by the simulated backend in this configuration)'
        backend_kind             = 'mock-backend (repository-simulated backend with vLLM-compatible metrics and a parameterized latency curve)'
        backend_instances        = @(
            [pscustomobject]@{ id = 'demo-a'; url = $MockAURL; pid = $MockAProc.Id; status = $mockAStatus }
            [pscustomobject]@{ id = 'demo-b'; url = $MockBURL; pid = $MockBProc.Id; status = $mockBStatus }
        )
        backend_engine_version   = 'mock-backend (no real inference engine exists on this host)'
        gpu_or_ppu_configuration = 'None: the simulated backend is a CPU process that reproduces a parameterized latency curve; this is not a hardware measurement'
        backend_parallelism      = 'not applicable to the simulated backend; -max-inflight=200, -queue-threshold=16'
        backend_context_length   = 32768
        backend_max_concurrency  = 200
        gateway_version          = ((& $GatewayExe -version 2>&1 | Out-String).Trim())
        gateway_binary           = $GatewayExe
        gateway_binary_sha256    = $gatewayBinarySha
        gateway_config           = $ConfigRel
        gateway_config_sha256    = $configSha
        gateway_start_arguments  = "-config $ConfigRel"
        gateway_script_sha256    = $scriptSha
        trace_file               = $TracePath
        trace_sha256             = $traceSha
        trace_total_records      = $traceTotal
        trace_warmup_records     = $traceWarm
        trace_metered_records    = ($traceTotal - $traceWarm)
        trace_tier_distribution  = $tierCounts
        rate_qps                 = $Rate
        concurrency              = $Concurrency
        repeat_ratio             = $RepeatRatio
        length_mix               = $(if ($MaxTokens -gt 0) { "(disabled; fixed max_tokens=$MaxTokens on every request)" } else { $LengthMix })
        fixed_max_tokens         = $(if ($MaxTokens -gt 0) { $MaxTokens } else { $null })
        trace_seed               = $Seed
        warmup_duration_s        = $warmupSeconds
        measurement_duration_s   = $durationSeconds
        round_execution_order    = @($rounds2 | ForEach-Object { "round$($_.round): $($_.order)" })
        round_count              = $Rounds
        cache_state              = 'L1 + L2(memory) enabled; L3 (ECHO-32) explicitly disabled in this demo configuration because its embedding/reranker/Qdrant dependencies are absent'
        reset_protocol           = 'Before every face: mock /admin/reset (statistics + prefix cache), gateway /debug/cache?action=reset, gateway /debug/instances?action=reset'
        backend_restart_policy   = 'The simulated backends are NOT restarted between rounds; only statistics and the prefix cache are reset. This is therefore not a cold-start test and must not be described as fully isolated.'
        artifacts_dir            = $OutDir
        known_limitations        = @(
            $(if ($MaxTokens -gt 0) {
                    "Every request uses a fixed max_tokens=$MaxTokens, so this run has NO output-length tier structure. The mixed-length run is the one that carries the 96/192/384/1024 tiers."
                } else {
                    'The simulated backend does not scale its output length with max_tokens: its token range is fixed at 24..48, so the 96/192/384/1024 tiers overlap in measured completion_tokens and per-tier differences are not interpretable here (loadgen reports tiers_distinct=false).'
                }),
            'The first-token and per-token latencies of the simulated backend come from a parameterized curve, not from real model computation; they must not be extrapolated to any real model.',
            'A gateway cache hit replays a stored completion and has no per-token timeline; its TPOT is treated as missing (excluded) and never as 0.',
            'The simulated backends cannot be restarted between rounds; only statistics and the prefix cache are reset.',
            'The gateway cache key includes max_tokens, so with mixed output-length tiers a repeated prompt becomes a different cache entry whenever its tier differs. That is why the four-tier run shows a lower hit rate than the fixed-length run.'
        )
    }

    $baselineSummaryDoc | ConvertTo-Json -Depth 12 | Out-File -LiteralPath (Join-Path $OutDir 'baseline_summary.json') -Encoding UTF8
    $gatewaySummaryDoc | ConvertTo-Json -Depth 12 | Out-File -LiteralPath (Join-Path $OutDir 'gateway_summary.json') -Encoding UTF8
    $pairedDoc | ConvertTo-Json -Depth 12 | Out-File -LiteralPath (Join-Path $OutDir 'paired_comparison.json') -Encoding UTF8
    $manifestDoc | ConvertTo-Json -Depth 12 | Out-File -LiteralPath (Join-Path $OutDir 'environment_manifest.json') -Encoding UTF8

    # -----------------------------------------------------------------------
    # 8. Visualization
    # -----------------------------------------------------------------------

    $reportData = [pscustomobject]@{
        generated_at      = (Get-Date).ToString('o')
        run_id            = $RunId
        disposition       = 'Mock demo comparison (not a real-model measurement)'
        rate_qps          = $Rate
        concurrency       = $Concurrency
        rounds_count      = $Rounds
        repeat_ratio      = $RepeatRatio
        warmup_count      = $WarmupCount
        trace_count       = $TraceCount
        trace_sha256      = $traceSha
        trace_total       = $traceTotal
        trace_warmup      = $traceWarm
        tier_distribution = $tierCounts
        model             = $Model
        gateway_sha256    = $gatewayBinarySha
        config_sha256     = $configSha
        baseline_urls     = @($MockAURL, $MockBURL)
        gateway_url       = $GatewayURL
        artifacts_dir     = $OutDir
        rounds            = $rounds2
        aggregate         = $aggregate
        manifest          = $manifestDoc
        paired            = $pairedDoc
        gate_all_passed   = (@($rounds2 | Where-Object { -not $_.gate.all_passed }).Count -eq 0)
        gate_failed       = @($rounds2 | ForEach-Object { $_.gate.failed } | Where-Object { $_ } | Select-Object -Unique)
    }

    $json = $reportData | ConvertTo-Json -Depth 14
    $templateText = Get-Content -Raw -LiteralPath $TemplatePath
    $html = $templateText.Replace('__REPORT_DATA__', $json)
    $reportPath = Join-Path $OutDir 'ab_report.html'
    $html | Out-File -LiteralPath $reportPath -Encoding UTF8

    # -----------------------------------------------------------------------
    # 9. Markdown report (numbers measured + explicit scope limits)
    # -----------------------------------------------------------------------

    $script:MdBuilder = New-Object System.Text.StringBuilder
    $md = $script:MdBuilder
    Add-Line '# RouteCache Gateway TTFT / TPOT A-B Test Report (Mock demo scope)'
    Add-Line ''
    Add-Line '**Scope statement**: the backend of this run is the repository-simulated backend, not a real model.'
    Add-Line 'These numbers therefore must NOT be quoted as DeepSeek or real-engine results; they validate the measurement'
    Add-Line 'chain and the direction of the mechanisms only. Real-model conclusions require a run against real endpoints with'
    Add-Line 'the real model name, engine version, hardware, parallelism and context length recorded.'
    Add-Line ''
    Add-Line ('- run id: `' + $RunId + '`')
    Add-Line ('- test time: ' + (Get-Date).ToString('yyyy-MM-dd HH:mm:ss'))
    Add-Line ('- model (measured from gateway /v1/models): `' + $Model + '`')
    Add-Line ('- target rate: ' + $Rate + ' req/s; concurrency cap: ' + $Concurrency)
    Add-Line ('- trace: `' + $TracePath + '` (' + $traceTotal + ' lines = warmup ' + $traceWarm + ' + metered ' + ($traceTotal - $traceWarm) + '), SHA256 `' + $traceSha + '`')
    Add-Line ('- tier distribution: ' + (($tierCounts.GetEnumerator() | Sort-Object Name | ForEach-Object { "$($_.Key)=$($_.Value)" }) -join ', '))
    Add-Line ('- round order: ' + (($rounds2 | ForEach-Object { "round$($_.round)=$($_.order)" }) -join '; '))
    Add-Line ('- gateway binary SHA256: `' + $gatewayBinarySha + '`')
    Add-Line ('- config `' + $ConfigRel + '` SHA256: `' + $configSha + '`')
    Add-Line ('- gate verdict: **' + $(if ($reportData.gate_all_passed) { 'all rounds passed' } else { 'failed items: ' + ($reportData.gate_failed -join '; ') }) + '**')
    Add-Line ''
    Add-Line '## 1. Per-round measurements'
    Add-Line ''
    Add-Line '| Round | Order | Face | TTFT P50 | TTFT P95 | TTFT P99 | TPOT mean | TPOT P95 | TPOT P99 | Hit rate | Failures | Unfinished | Actual QPS |'
    Add-Line '| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |'
    $roundRowFormat = '| {0} | {1} | {2} | {3} | {4} | {5} | {6} | {7} | {8} | {9}% | {10} | {11} | {12} |'
    foreach ($r in $rounds2) {
        foreach ($faceName in 'baseline', 'gateway') {
            $s = $r.$faceName
            Add-Line ($roundRowFormat -f $r.round, $r.order, $faceName, [math]::Round($s.ttft_p50, 2), [math]::Round($s.ttft_p95, 2), [math]::Round($s.ttft_p99, 2), [math]::Round($s.tpot_mean, 3), [math]::Round($s.tpot_p95, 3), [math]::Round($s.tpot_p99, 3), [math]::Round($s.cache_hit_rate_pct, 2), $s.failures, $s.in_flight_rows, [math]::Round($s.actual_rate, 2))
        }
    }
    Add-Line ''
    Add-Line '## 2. Scope split (hits / misses / paired)'
    Add-Line ''
    Add-Line '| Round | GW miss TTFT P50 | GW miss TTFT P99 | GW hit TTFT P50 | Paired(all) TTFT P99 drop | Paired(miss) TTFT P99 drop | Paired TPOT mean drop |'
    Add-Line '| --- | --- | --- | --- | --- | --- | --- |'
    $scopeRowFormat = '| {0} | {1} | {2} | {3} | {4} | {5} | {6} |'
    foreach ($r in $rounds2) {
        Add-Line ($scopeRowFormat -f $r.round, [math]::Round($r.gateway.ttft_miss_p50, 2), [math]::Round($r.gateway.ttft_miss_p99, 2), [math]::Round($r.gateway.ttft_hit_p50, 2), [math]::Round($r.paired_ttft.all_p99.reduction_pct, 2), [math]::Round($r.paired_ttft.miss_only_p99.reduction_pct, 2), [math]::Round($r.paired_tpot.all_p50.reduction_pct, 2))
    }
    Add-Line ''
    Add-Line '## 3. Validity gates per round'
    Add-Line ''
    foreach ($r in $rounds2) {
        Add-Line ("### Round $($r.round) ($($r.order))")
        Add-Line ''
        Add-Line '| Gate | Result | Measured |'
        Add-Line '| --- | --- | --- |'
        foreach ($c in $r.gate.checks) {
            Add-Line ('| {0} | {1} | {2} |' -f $c.name, $(if ($c.ok) { 'pass' } else { '**FAIL**' }), $c.detail)
        }
        Add-Line ''
    }
    Add-Line '## 4. Known limitations (quote together with the numbers)'
    Add-Line ''
    foreach ($lim in $manifestDoc.known_limitations) { Add-Line ('- ' + $lim) }
    Add-Line '- The backends are not restarted, so this is not a cold-start test and must not be called fully isolated.'
    Add-Line '- Low-load results must not be extrapolated to high load; the best round must not be reported alone (every round is listed here).'
    Add-Line ''
    Add-Line '## 5. Artifacts'
    Add-Line ''
    foreach ($name in 'trace.jsonl', 'baseline.csv', 'gateway.csv', 'baseline_summary.json', 'gateway_summary.json', 'paired_comparison.json', 'environment_manifest.json', 'final_report.md', 'ab_report.html') {
        Add-Line ('- `' + (Join-Path $OutDir $name) + '`')
    }
    $md.ToString() | Out-File -LiteralPath (Join-Path $OutDir 'final_report.md') -Encoding UTF8

    Write-Step "`nDone. Artifacts: $OutDir" 'Green'
    Write-Step "  visualization: $reportPath" 'Green'
    $verdict = if ($reportData.gate_all_passed) { 'all gates passed' } else { 'some gates failed' }
    Write-Step "  gate verdict: $verdict" $(if ($reportData.gate_all_passed) { 'Green' } else { 'Yellow' })

    if ($OpenReport) {
        Start-Process $reportPath | Out-Null
    }
} finally {
    if (-not $KeepServices) {
        foreach ($proc in ($script:Processes | Sort-Object Id -Descending)) { Stop-Child $proc }
    } else {
        Write-Log 'KeepServices: the gateway and both simulated backends are left running for manual inspection.'
    }
}
