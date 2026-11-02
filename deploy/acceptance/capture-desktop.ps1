[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$Executable,
    [Parameter(Mandatory)][string]$OutputDirectory,
    [switch]$IsolatedBuildHost
)
$ErrorActionPreference = 'Stop'
if (-not $IsolatedBuildHost) { throw 'Real WPF capture may only run on the dedicated Windows validation host.' }
if (-not [IO.Path]::IsPathFullyQualified($Executable) -or -not [IO.Path]::IsPathFullyQualified($OutputDirectory)) { throw 'Absolute paths required.' }
Add-Type -AssemblyName System.Drawing
Add-Type -TypeDefinition @'
using System;
using System.Runtime.InteropServices;
public static class RouteCacheCapture {
  [StructLayout(LayoutKind.Sequential)] public struct RECT { public int Left,Top,Right,Bottom; }
  [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr h, out RECT rect);
  [DllImport("user32.dll")] public static extern bool PrintWindow(IntPtr h, IntPtr dc, uint flags);
  [DllImport("user32.dll")] public static extern bool SetWindowPos(IntPtr h, IntPtr after, int x, int y, int w, int height, uint flags);
}
'@
New-Item -ItemType Directory -Path $OutputDirectory -Force | Out-Null
$process = Start-Process -FilePath $Executable -WindowStyle Normal -PassThru
try {
    $ready = $process.WaitForInputIdle(15000)
    if (-not $ready) { throw 'Application did not reach UI idle.' }
    $process.Refresh()
    if ($process.MainWindowHandle -eq [IntPtr]::Zero) { throw 'No real WPF window available in this Windows session.' }
    $captures = @()
    foreach ($size in @(@(1366,768), @(1920,1080))) {
        [void][RouteCacheCapture]::SetWindowPos($process.MainWindowHandle, [IntPtr]::Zero, 0,0,$size[0],$size[1],0x0040)
        Start-Sleep -Milliseconds 600
        $rect = New-Object RouteCacheCapture+RECT
        if (-not [RouteCacheCapture]::GetWindowRect($process.MainWindowHandle,[ref]$rect)) { throw 'Window bounds unavailable.' }
        $bitmap = New-Object Drawing.Bitmap(($rect.Right-$rect.Left),($rect.Bottom-$rect.Top))
        $graphics = [Drawing.Graphics]::FromImage($bitmap)
        $dc = $graphics.GetHdc()
        try { if (-not [RouteCacheCapture]::PrintWindow($process.MainWindowHandle,$dc,2)) { throw 'Windows refused native window capture.' } }
        finally { $graphics.ReleaseHdc($dc) }
        try {
            $name = "connection-$($size[0])x$($size[1]).png"
            $path = Join-Path $OutputDirectory $name
            $bitmap.Save($path,[Drawing.Imaging.ImageFormat]::Png)
            $captures += [ordered]@{file=$name; width=$bitmap.Width; height=$bitmap.Height; sha256=(Get-FileHash -LiteralPath $path -Algorithm SHA256).Hash.ToLowerInvariant(); source='native-running-wpf-window'; state='initial-connection-page'; inspected=$false}
        }
        finally { $graphics.Dispose(); $bitmap.Dispose() }
    }
    $captures | ConvertTo-Json -Depth 5 | Set-Content -LiteralPath (Join-Path $OutputDirectory 'capture-receipt.json') -Encoding utf8
}
finally {
    # No test was created; this script captures only the empty initial connection page.
    if (-not $process.HasExited) { [void]$process.CloseMainWindow(); [void]$process.WaitForExit(10000) }
}
