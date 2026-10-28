@echo off
setlocal
title MaaS Gateway Functional Test

rem ---------------------------------------------------------------------------
rem Double-click launcher for the gateway functional test + visual report.
rem
rem This file is intentionally ASCII-only. cmd.exe re-reads a .bat/.cmd line by
rem line using the console codepage, so non-ASCII text here gets mangled and can
rem corrupt the parse (chcp 65001 does not fix it). All user-facing Chinese text
rem lives in tests\gateway-visual-test.ps1, which pwsh reads as UTF-8 correctly.
rem
rem It does three things and nothing else:
rem   1. derive the repo root from %~dp0, so it works from any directory;
rem   2. check that pwsh (PowerShell 7, NOT the bundled 5.1) is available;
rem   3. run tests\gateway-visual-test.ps1 with -Open so the report pops up.
rem
rem All real test and reporting logic is in tests\gateway-visual-test.ps1.
rem Extra arguments are forwarded verbatim, e.g.:
rem   tests/run-gateway-test.cmd -SkipBuild    reuse existing binaries in bin\
rem   tests/run-gateway-test.cmd -Attach       test only; do not start/stop services
rem To run without auto-opening the browser, call the .ps1 directly.
rem ---------------------------------------------------------------------------

set "SCRIPT=%~dp0gateway-visual-test.ps1"
set "RC=1"

if not exist "%SCRIPT%" (
    echo [ERROR] Test script not found:
    echo         %SCRIPT%
    echo         This launcher must sit inside the tests\ directory.
    goto :done
)

where pwsh >nul 2>nul
if errorlevel 1 (
    echo [ERROR] pwsh not found. This test needs PowerShell 7, not the bundled 5.1.
    echo         Install it from https://aka.ms/powershell
    goto :done
)

pwsh -NoProfile -ExecutionPolicy Bypass -File "%SCRIPT%" -Open %*
set "RC=%ERRORLEVEL%"

:done
rem When double-clicked the window closes the moment the script ends, hiding the
rem verdict, so hold it open. When invoked from an already-open shell the command
rem line carries no /c, and we skip the pause so automation is not blocked.
echo %CMDCMDLINE% | find /i "/c" >nul && pause
exit /b %RC%
