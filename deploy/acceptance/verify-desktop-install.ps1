[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$Installer,
    [Parameter(Mandatory)][string]$ScratchRoot,
    [switch]$IsolatedBuildHost
)
$ErrorActionPreference = 'Stop'
if (-not $IsolatedBuildHost) { throw 'Installation checks require a dedicated Windows validation host.' }
if (-not [IO.Path]::IsPathFullyQualified($Installer) -or -not [IO.Path]::IsPathFullyQualified($ScratchRoot)) { throw 'Absolute paths required.' }
$destination = Join-Path $ScratchRoot 'installed-desktop'
if (Test-Path -LiteralPath $destination) { throw 'Use a fresh scratch directory.' }
New-Item -ItemType Directory -Path $ScratchRoot -Force | Out-Null
$install = Start-Process -FilePath $Installer -ArgumentList @('/VERYSILENT','/SUPPRESSMSGBOXES','/NORESTART',"/DIR=`"$destination`"",'/TASKS=desktopicon') -WindowStyle Hidden -Wait -PassThru
if ($install.ExitCode -ne 0) { throw "Install failed: $($install.ExitCode)" }
if (-not (Test-Path -LiteralPath (Join-Path $destination 'RouteCache.Desktop.exe'))) { throw 'Installed executable missing.' }
$uninstaller = Join-Path $destination 'unins000.exe'
if (-not (Test-Path -LiteralPath $uninstaller)) { throw 'Uninstall entry missing.' }
$shortcut = Join-Path ([Environment]::GetFolderPath('Programs')) 'RouteCache Gateway.lnk'
if (-not (Test-Path -LiteralPath $shortcut)) { throw 'Start menu shortcut missing.' }
$sentinel = Join-Path $ScratchRoot 'user-export-sentinel.txt'
'User data must survive uninstall.' | Set-Content -LiteralPath $sentinel
# Re-running the same installer exercises the stable AppId upgrade path.
$upgrade = Start-Process -FilePath $Installer -ArgumentList @('/VERYSILENT','/SUPPRESSMSGBOXES','/NORESTART',"/DIR=`"$destination`"") -WindowStyle Hidden -Wait -PassThru
if ($upgrade.ExitCode -ne 0) { throw "Upgrade failed: $($upgrade.ExitCode)" }
$remove = Start-Process -FilePath $uninstaller -ArgumentList @('/VERYSILENT','/SUPPRESSMSGBOXES','/NORESTART') -WindowStyle Hidden -Wait -PassThru
if ($remove.ExitCode -ne 0) { throw "Uninstall failed: $($remove.ExitCode)" }
if (Test-Path -LiteralPath (Join-Path $destination 'RouteCache.Desktop.exe')) { throw 'Owned executable remained after uninstall.' }
if (-not (Test-Path -LiteralPath $sentinel)) { throw 'User export sentinel was removed.' }
[ordered]@{schema='routecache_desktop_install_receipt_v1';install=$install.ExitCode;upgrade=$upgrade.ExitCode;uninstall=$remove.ExitCode;install_exit_code=$install.ExitCode;upgrade_exit_code=$upgrade.ExitCode;uninstall_exit_code=$remove.ExitCode;install_passed=($install.ExitCode -eq 0);upgrade_passed=($upgrade.ExitCode -eq 0);uninstall_passed=($remove.ExitCode -eq 0);start_menu_shortcut=$true;user_export_preserved=$true;ui_workflow='pending-independent-interaction-validation'} | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $ScratchRoot 'desktop-install-receipt.json') -Encoding utf8
