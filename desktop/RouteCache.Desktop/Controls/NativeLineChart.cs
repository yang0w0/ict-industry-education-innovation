using System.Collections;
using System.Collections.Specialized;
using System.Globalization;
using System.Windows;
using System.Windows.Automation;
using System.Windows.Input;
using System.Windows.Media;
using RouteCache.Desktop.Models;

namespace RouteCache.Desktop.Controls;

/// <summary>Native WPF drawing only. Null observations remain gaps, never synthetic data.</summary>
public sealed class NativeLineChart : FrameworkElement
{
    public static readonly DependencyProperty ItemsSourceProperty = DependencyProperty.Register(nameof(ItemsSource), typeof(IEnumerable), typeof(NativeLineChart), new FrameworkPropertyMetadata(null, FrameworkPropertyMetadataOptions.AffectsRender, SourceChanged));
    public static readonly DependencyProperty KindProperty = DependencyProperty.Register(nameof(Kind), typeof(string), typeof(NativeLineChart), new FrameworkPropertyMetadata("ttft", FrameworkPropertyMetadataOptions.AffectsRender));
    public static readonly DependencyProperty RangeSecondsProperty = DependencyProperty.Register(nameof(RangeSeconds), typeof(int), typeof(NativeLineChart), new FrameworkPropertyMetadata(60, FrameworkPropertyMetadataOptions.AffectsRender));
    public static readonly DependencyProperty ShowPrimaryProperty = DependencyProperty.Register(nameof(ShowPrimary), typeof(bool), typeof(NativeLineChart), new FrameworkPropertyMetadata(true, FrameworkPropertyMetadataOptions.AffectsRender));
    public static readonly DependencyProperty ShowSecondaryProperty = DependencyProperty.Register(nameof(ShowSecondary), typeof(bool), typeof(NativeLineChart), new FrameworkPropertyMetadata(true, FrameworkPropertyMetadataOptions.AffectsRender));
    public static readonly DependencyProperty ShowTertiaryProperty = DependencyProperty.Register(nameof(ShowTertiary), typeof(bool), typeof(NativeLineChart), new FrameworkPropertyMetadata(true, FrameworkPropertyMetadataOptions.AffectsRender));
    public IEnumerable? ItemsSource { get => (IEnumerable?)GetValue(ItemsSourceProperty); set => SetValue(ItemsSourceProperty, value); }
    public string Kind { get => (string)GetValue(KindProperty); set => SetValue(KindProperty, value); }
    public int RangeSeconds { get => (int)GetValue(RangeSecondsProperty); set => SetValue(RangeSecondsProperty, value); }
    public bool ShowPrimary { get => (bool)GetValue(ShowPrimaryProperty); set => SetValue(ShowPrimaryProperty, value); }
    public bool ShowSecondary { get => (bool)GetValue(ShowSecondaryProperty); set => SetValue(ShowSecondaryProperty, value); }
    public bool ShowTertiary { get => (bool)GetValue(ShowTertiaryProperty); set => SetValue(ShowTertiaryProperty, value); }
    private INotifyCollectionChanged? observed;
    private double? hoverX;
    private MetricPoint[] visible = [];
    private static readonly Brush[] Colors = [Brushes.Teal, new SolidColorBrush(Color.FromRgb(78, 115, 210)), new SolidColorBrush(Color.FromRgb(196, 114, 43))];
    private readonly Typeface font = new("Segoe UI");
    public NativeLineChart()
    {
        MinHeight = 190; ClipToBounds = true; Focusable = true;
        MouseMove += (_, e) => { hoverX = e.GetPosition(this).X; InvalidateVisual(); };
        MouseLeave += (_, _) => { hoverX = null; InvalidateVisual(); };
        KeyDown += (_, e) =>
        {
            if (e.Key is not (Key.Left or Key.Right)) return;
            hoverX = Math.Clamp((hoverX ?? 52) + (e.Key == Key.Right ? 18 : -18), 52, Math.Max(52, ActualWidth - 16));
            InvalidateVisual(); e.Handled = true;
        };
        Loaded += (_, _) => Observe(ItemsSource as INotifyCollectionChanged);
        Unloaded += (_, _) => Observe(null);
    }
    private static void SourceChanged(DependencyObject d, DependencyPropertyChangedEventArgs e) => ((NativeLineChart)d).Observe(e.NewValue as INotifyCollectionChanged);
    private void Observe(INotifyCollectionChanged? source)
    {
        if (observed is not null) observed.CollectionChanged -= Changed;
        observed = source;
        if (observed is not null) observed.CollectionChanged += Changed;
        InvalidateVisual();
    }
    private void Changed(object? sender, NotifyCollectionChangedEventArgs args) => InvalidateVisual();
    private (string Name, Func<MetricPoint, double?> Value)[] Series() => Kind switch
    {
        "ttft" => [("P50", p => p.TtftP50Ms), ("P95", p => p.TtftP95Ms), ("P99", p => p.TtftP99Ms)],
        "rps" => [("发起", p => p.StartedRps), ("完成", p => p.CompletedRps), ("成功", p => p.SuccessRps)],
        "inflight" => [("实际在途", p => p.HttpInflight), ("错误数量", p => p.Errors)],
        "tpot" => [("TPOT P99", p => p.TpotP99Ms)],
        _ => [("生成窗口 P99", p => p.GenerationP99Ms)]
    };
    protected override void OnRender(DrawingContext dc)
    {
        base.OnRender(dc);
        double w = ActualWidth, h = ActualHeight;
        if (w < 100 || h < 80) return;
        dc.DrawRectangle(Brushes.Transparent, null, new Rect(0, 0, w, h));
        var points = ItemsSource?.OfType<MetricPoint>().TakeLast(3600).ToArray() ?? [];
        double end = points.Length == 0 ? RangeSeconds : Math.Max(1, points[^1].ElapsedSeconds);
        double start = Math.Max(0, end - Math.Max(1, RangeSeconds));
        visible = points.Where(p => double.IsFinite(p.ElapsedSeconds) && p.ElapsedSeconds >= start).ToArray();
        var series = Series(); bool[] enabled = [ShowPrimary, ShowSecondary, ShowTertiary];
        var values = series.SelectMany((s, i) => enabled[i] ? visible.Select(s.Value).Where(v => v is not null && double.IsFinite(v.Value)).Select(v => v!.Value) : Enumerable.Empty<double>());
        double max = values.DefaultIfEmpty(1).Max(); max = Math.Max(1, max) * 1.12;
        var plot = new Rect(56, 12, Math.Max(1, w - 72), Math.Max(1, h - 44));
        double X(double second) => plot.Left + (second - start) / Math.Max(1, end - start) * plot.Width;
        double Y(double value) => plot.Bottom - Math.Clamp(value, 0, max) / max * plot.Height;
        var gridPen = new Pen(new SolidColorBrush(Color.FromRgb(226, 234, 240)), 1);
        for (int i = 0; i <= 4; i++)
        {
            double y = plot.Top + plot.Height * i / 4;
            dc.DrawLine(gridPen, new Point(plot.Left, y), new Point(plot.Right, y));
            DrawText(dc, (max * (4 - i) / 4).ToString("0.#"), 11, Brushes.SlateGray, new Point(2, y - 7));
        }
        for (int i = 0; i <= 4; i++)
        {
            double s = start + (end - start) * i / 4;
            DrawText(dc, s.ToString("0") + "s", 11, Brushes.SlateGray, new Point(X(s) - 9, plot.Bottom + 8));
        }
        foreach (var gap in visible.Where(p => p.GapBefore))
            dc.DrawLine(new Pen(Brushes.DarkOrange, 1) { DashStyle = DashStyles.Dot }, new Point(X(gap.ElapsedSeconds), plot.Top), new Point(X(gap.ElapsedSeconds), plot.Bottom));
        for (int i = 0; i < series.Length; i++)
        {
            if (!enabled[i]) continue;
            var geometry = new StreamGeometry();
            using (var context = geometry.Open())
            {
                bool segment = false;
                foreach (var p in visible)
                {
                    if (p.GapBefore) segment = false;
                    double? value = series[i].Value(p);
                    if (value is null || !double.IsFinite(value.Value)) { segment = false; continue; }
                    var point = new Point(X(p.ElapsedSeconds), Y(value.Value));
                    if (!segment) { context.BeginFigure(point, false, false); segment = true; }
                    else context.LineTo(point, true, false);
                }
            }
            geometry.Freeze(); dc.DrawGeometry(null, new Pen(Colors[i], 1.8), geometry);
            foreach (var gap in visible.Where(p => p.GapBefore))
                if (series[i].Value(gap) is double observedValue && double.IsFinite(observedValue)) dc.DrawEllipse(Colors[i], null, new Point(X(gap.ElapsedSeconds), Y(observedValue)), 2.5, 2.5);
            if (visible.Length == 1 && series[i].Value(visible[0]) is double v) dc.DrawEllipse(Colors[i], null, new Point(X(visible[0].ElapsedSeconds), Y(v)), 3, 3);
        }
        if (!visible.Any(p => series.Any(s => s.Value(p) is not null)))
        {
            DrawText(dc, "暂无观测数据 · 未生成替代曲线", 13, Brushes.SlateGray, new Point(plot.Left + 18, plot.Top + plot.Height / 2));
        }
        if (hoverX is not null && visible.Length > 0)
        {
            double x = Math.Clamp(hoverX.Value, plot.Left, plot.Right);
            var point = visible.MinBy(p => Math.Abs(X(p.ElapsedSeconds) - x))!;
            x = X(point.ElapsedSeconds);
            dc.DrawLine(new Pen(Brushes.SlateGray, 1) { DashStyle = DashStyles.Dash }, new Point(x, plot.Top), new Point(x, plot.Bottom));
            var lines = new List<string> { $"相对时间 {point.ElapsedSeconds:0.0}s" };
            if (point.GapBefore) lines.Add("此前存在观测缺口");
            for (int i = 0; i < series.Length; i++) if (enabled[i]) lines.Add($"{series[i].Name}  {(series[i].Value(point)?.ToString("0.##") ?? "—")}");
            string text = string.Join("\n", lines);
            var formatted = Format(text, 12, Brushes.White);
            var tooltip = new Rect(Math.Clamp(x + 12, plot.Left, Math.Max(plot.Left, w - formatted.Width - 24)), plot.Top + 10, formatted.Width + 20, formatted.Height + 14);
            dc.DrawRoundedRectangle(new SolidColorBrush(Color.FromArgb(235, 25, 46, 64)), null, tooltip, 5, 5);
            dc.DrawText(formatted, new Point(tooltip.Left + 10, tooltip.Top + 7));
            AutomationProperties.SetHelpText(this, text);
        }
    }
    private FormattedText Format(string text, double size, Brush brush) => new(text, CultureInfo.CurrentUICulture, FlowDirection.LeftToRight, font, size, brush, VisualTreeHelper.GetDpi(this).PixelsPerDip);
    private void DrawText(DrawingContext dc, string text, double size, Brush brush, Point origin) => dc.DrawText(Format(text, size, brush), origin);
}
