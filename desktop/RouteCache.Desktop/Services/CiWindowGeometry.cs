using System.Runtime.InteropServices;
using System.Windows;
using System.Windows.Interop;
using System.Windows.Media;
using System.Windows.Threading;

namespace RouteCache.Desktop.Services;

/// <summary>Overrides only this CI window's native tracking limit, never host display settings.</summary>
public sealed class CiWindowGeometry : IDisposable
{
    public sealed record Measurement(int OuterWidthPx, int OuterHeightPx, int ClientWidthPx, int ClientHeightPx,
        double OuterWidthDip, double OuterHeightDip, double ActualDpiX, double ActualDpiY, bool Verified,
        double WindowWidthDip, double WindowHeightDip, double WindowActualWidthDip, double WindowActualHeightDip,
        double WindowRenderWidthDip, double WindowRenderHeightDip,
        double? ContentActualWidthDip, double? ContentActualHeightDip, double? ContentRenderWidthDip, double? ContentRenderHeightDip,
        double? PresentationRootRenderWidthDip, double? PresentationRootRenderHeightDip, string? PresentationRootType,
        double? ContentOffsetXInPresentationRootDip, double? ContentOffsetYInPresentationRootDip,
        double WindowBorderLeftDip, double WindowBorderTopDip, double WindowBorderRightDip, double WindowBorderBottomDip);
    private readonly Window window;
    private readonly int width, height;
    private HwndSource? source;
    public CiWindowGeometry(Window window, int width, int height)
    {
        if (Environment.GetEnvironmentVariable("GITHUB_ACTIONS") != "true" || Environment.GetEnvironmentVariable("ROUTECACHE_CI_UI_FIXTURE") != UiScenarioRunner.FixtureId)
            throw new InvalidOperationException("CI window sizing is not enabled.");
        this.window = window; this.width = width; this.height = height;
        window.SourceInitialized += SourceInitialized;
    }
    private void SourceInitialized(object? sender, EventArgs e)
    {
        source = HwndSource.FromHwnd(new WindowInteropHelper(window).Handle);
        source?.AddHook(Hook);
    }
    private IntPtr Hook(IntPtr hwnd, int message, IntPtr wParam, IntPtr lParam, ref bool handled)
    {
        if (message == 0x0024)
        {
            var dpi = VisualTreeHelper.GetDpi(window);
            var limits = Marshal.PtrToStructure<MinMaxInfo>(lParam);
            limits.MaxTrackSize.X = Math.Max(limits.MaxTrackSize.X, (int)Math.Ceiling(width * dpi.DpiScaleX) + 128);
            limits.MaxTrackSize.Y = Math.Max(limits.MaxTrackSize.Y, (int)Math.Ceiling(height * dpi.DpiScaleY) + 128);
            Marshal.StructureToPtr(limits, lParam, false);
            // WPF must continue processing the modified limits: it caches them for real Measure/Arrange.
            // Marking this handled lets native size grow while WPF still lays out at the old screen limit.
            handled = false;
        }
        return IntPtr.Zero;
    }
    public async Task<Measurement> EnsureAsync()
    {
        var hwnd = new WindowInteropHelper(window).Handle;
        for (int attempt = 0; attempt < 3; attempt++)
        {
            var dpi = VisualTreeHelper.GetDpi(window);
            if (!SetWindowPos(hwnd, IntPtr.Zero, 0, 0, (int)Math.Round(width * dpi.DpiScaleX), (int)Math.Round(height * dpi.DpiScaleY), 0x0002 | 0x0004 | 0x0010))
                throw new System.ComponentModel.Win32Exception(Marshal.GetLastWin32Error());
            window.InvalidateMeasure(); window.InvalidateArrange();
            if (window.Content is UIElement content) { content.InvalidateMeasure(); content.InvalidateArrange(); }
            await window.Dispatcher.InvokeAsync(() => window.UpdateLayout(), DispatcherPriority.ApplicationIdle);
            await Task.Delay(120);
            var result = Measure();
            if (result.Verified) return result;
        }
        return Measure();
    }
    public Measurement Measure()
    {
        IntPtr hwnd = new WindowInteropHelper(window).Handle;
        if (!GetWindowRect(hwnd, out var outer) || !GetClientRect(hwnd, out var client)) throw new System.ComponentModel.Win32Exception(Marshal.GetLastWin32Error());
        var dpi = VisualTreeHelper.GetDpi(window);
        int ow = outer.Right - outer.Left, oh = outer.Bottom - outer.Top, cw = client.Right - client.Left, ch = client.Bottom - client.Top;
        double wd = ow / dpi.DpiScaleX, hd = oh / dpi.DpiScaleY;
        bool verified = Math.Abs(wd - width) <= 1 && Math.Abs(hd - height) <= 1 && cw > 0 && ch > 0;
        var root = window.Content as FrameworkElement;
        var presentationRoot = PresentationSource.FromVisual(window)?.RootVisual;
        var presentationElement = presentationRoot as UIElement;
        double? offsetX = null, offsetY = null;
        if (root is not null)
        {
            verified &= Math.Abs(root.ActualWidth - cw / dpi.DpiScaleX) <= 1 && Math.Abs(root.ActualHeight - ch / dpi.DpiScaleY) <= 1;
            if (presentationRoot is not null)
            {
                try
                {
                    var offset = root.TransformToAncestor(presentationRoot).Transform(new System.Windows.Point(0, 0));
                    offsetX = offset.X; offsetY = offset.Y;
                }
                catch (InvalidOperationException) { }
            }
        }
        else verified = false;
        return new Measurement(ow, oh, cw, ch, wd, hd, dpi.PixelsPerInchX, dpi.PixelsPerInchY, verified,
            window.Width, window.Height, window.ActualWidth, window.ActualHeight, window.RenderSize.Width, window.RenderSize.Height,
            root?.ActualWidth, root?.ActualHeight, root?.RenderSize.Width, root?.RenderSize.Height,
            presentationElement?.RenderSize.Width, presentationElement?.RenderSize.Height, presentationRoot?.GetType().FullName, offsetX, offsetY,
            window.BorderThickness.Left, window.BorderThickness.Top, window.BorderThickness.Right, window.BorderThickness.Bottom);
    }
    public void Dispose() { window.SourceInitialized -= SourceInitialized; source?.RemoveHook(Hook); }
    [StructLayout(LayoutKind.Sequential)] private struct Point { public int X, Y; }
    [StructLayout(LayoutKind.Sequential)] private struct MinMaxInfo { public Point Reserved, MaxSize, MaxPosition, MinTrackSize, MaxTrackSize; }
    [StructLayout(LayoutKind.Sequential)] private struct NativeRect { public int Left, Top, Right, Bottom; }
    [DllImport("user32.dll", SetLastError = true)] [return: MarshalAs(UnmanagedType.Bool)]
    private static extern bool GetWindowRect(IntPtr hwnd, out NativeRect rect);
    [DllImport("user32.dll", SetLastError = true)] [return: MarshalAs(UnmanagedType.Bool)]
    private static extern bool GetClientRect(IntPtr hwnd, out NativeRect rect);
    [DllImport("user32.dll", SetLastError = true)] [return: MarshalAs(UnmanagedType.Bool)]
    private static extern bool SetWindowPos(IntPtr hwnd, IntPtr insertAfter, int x, int y, int width, int height, uint flags);
}
