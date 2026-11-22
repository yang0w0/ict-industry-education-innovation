# One-command reviewer deployment. Paths are resolved from this script.
[CmdletBinding()]
param(
    [switch]$OpenBrowser,
    [switch]$Pause,
    [switch]$Stop
)

$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $false
$composeFile = Join-Path $PSScriptRoot 'docker-compose.review.yml'
$baseUrl = 'http://127.0.0.1:18090'
$exitCode = 0

function Invoke-ReviewCompose {
    & docker compose -f $composeFile @args
    if ($LASTEXITCODE -ne 0) { throw "Docker Compose failed (exit $LASTEXITCODE)." }
}

function Test-DockerEngine {
    # Windows PowerShell turns redirected native stderr into error records.
    $ErrorActionPreference = 'Continue'
    & docker info --format '{{.ServerVersion}}' *> $null
    return ($LASTEXITCODE -eq 0)
}

try {
    Write-Host '=== RouteCache Gateway / reviewer demo ===' -ForegroundColor Cyan
    Write-Host 'Mock backends; L1/L2 cache; L3 disabled.'
    if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
        throw 'Docker is missing. Install Docker Desktop / Engine with Docker Compose v2.'
    }
    & docker compose version
    if ($LASTEXITCODE -ne 0) { throw 'Docker Compose v2 is required.' }

    if (-not (Test-DockerEngine)) {
        $desktopCandidates = @()
        if ($env:LOCALAPPDATA) {
            $desktopCandidates += Join-Path $env:LOCALAPPDATA 'Programs/DockerDesktop/Docker Desktop.exe'
        }
        if ($env:ProgramFiles) {
            $desktopCandidates += Join-Path $env:ProgramFiles 'Docker/Docker/Docker Desktop.exe'
        }
        $desktopExe = $desktopCandidates | Where-Object { Test-Path -LiteralPath $_ } | Select-Object -First 1
        if (([Environment]::OSVersion.Platform -eq 'Win32NT') -and $desktopExe -and -not $Stop) {
            Write-Host 'Starting Docker Desktop; waiting for the engine ...'
            Start-Process -FilePath $desktopExe -WindowStyle Hidden | Out-Null
            $engineDeadline = [DateTime]::UtcNow.AddSeconds(120)
            while (-not (Test-DockerEngine)) {
                if ([DateTime]::UtcNow -ge $engineDeadline) { throw 'Docker engine did not become ready within 120 seconds.' }
                Start-Sleep -Seconds 2
            }
        } else {
            throw 'Docker engine is unavailable. Start Docker and check the current Docker context.'
        }
    }

    if ($Stop) {
        Invoke-ReviewCompose down
    } else {
        Invoke-ReviewCompose config --quiet
        # Build the shared image before starting either Mock container.
        Invoke-ReviewCompose build gateway
        Invoke-ReviewCompose up -d --wait --wait-timeout 120

        $ready = $false
        $readyDeadline = [DateTime]::UtcNow.AddSeconds(30)
        do {
            try {
                $response = Invoke-WebRequest -Uri "$baseUrl/readyz" -UseBasicParsing -TimeoutSec 3
                $ready = ($response.StatusCode -eq 200)
            } catch { $ready = $false }
            if ($ready) { break }
            Start-Sleep -Seconds 1
        } while ([DateTime]::UtcNow -lt $readyDeadline)
        if (-not $ready) { throw 'Gateway has no ready backend. Inspect Docker Compose logs.' }

        Write-Host "`nGateway is ready." -ForegroundColor Green
        Write-Host "Gateway address: $baseUrl"
        Write-Host "OpenAI base_url: $baseUrl/v1"
        Write-Host "Health check:   $baseUrl/healthz"
        Write-Host "Readiness:      $baseUrl/readyz"
        Write-Host 'API key: use ROUTECACHE_REVIEW_API_KEY, or demo default sk-review-demo.'
        Write-Host 'Closing this window leaves the services running.'
        Write-Host "Stop: docker compose -f `"$composeFile`" down"
        if ($OpenBrowser) {
            try { Start-Process "$baseUrl/healthz" | Out-Null }
            catch { Write-Warning "Could not open a browser. Open $baseUrl/healthz manually." }
        }
    }
} catch {
    Write-Host "`nDeployment failed: $($_.Exception.Message)" -ForegroundColor Red
    Write-Host "Inspect: docker compose -f `"$composeFile`" ps --all"
    Write-Host "Logs: docker compose -f `"$composeFile`" logs --tail 60"
    $exitCode = 1
} finally {
    if ($Pause) { [void](Read-Host 'Press Enter to close') }
}
exit $exitCode
