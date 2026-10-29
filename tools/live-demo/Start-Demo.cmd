@echo off
echo Closing the last demo browser tab automatically stops demo background services.
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0Start-Demo.ps1" %*
set "demo_exit=%errorlevel%"
if not "%demo_exit%"=="0" (
    echo.
    echo Demo failed. Review the error above.
    pause
)
exit /b %demo_exit%
