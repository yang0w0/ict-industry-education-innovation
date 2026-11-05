using RouteCache.Desktop.Models;

namespace RouteCache.Desktop.Services;

public static class ChartHistory
{
    public const int Capacity = 3600;
    public static bool IsBoundaryGap(MetricPoint previous, MetricPoint current) => current.GapBefore ||
        current.ElapsedSeconds - previous.ElapsedSeconds > 2.5 ||
        (previous.Sequence is > 0 && current.Sequence is > 0 && current.Sequence.Value > previous.Sequence.Value + 1);

    public static bool Append(IList<MetricPoint> points, MetricPoint point, bool forceGap = false)
    {
        if (!double.IsFinite(point.ElapsedSeconds) || point.ElapsedSeconds < 0) throw new FormatException("图表点时间无效。");
        point.GapBefore |= forceGap;
        for (int i = points.Count - 1; i >= 0; i--)
        {
            bool same = point.Sequence is > 0 && points[i].Sequence is > 0 ? point.Sequence == points[i].Sequence : point.ElapsedSeconds == points[i].ElapsedSeconds;
            if (!same) continue;
            point.GapBefore |= points[i].GapBefore; points[i] = point; return point.GapBefore;
        }
        if (points.Count > 0 && point.ElapsedSeconds < points[^1].ElapsedSeconds)
            return Merge(points, new PointHistoryPage { Items = [point], SequenceAvailable = point.Sequence is > 0, HistoryAvailable = true }, false);
        if (points.Count > 0) point.GapBefore |= IsBoundaryGap(points[^1], point);
        points.Add(point);
        while (points.Count > Capacity) points.RemoveAt(0);
        return point.GapBefore;
    }

    public static bool Merge(IList<MetricPoint> points, PointHistoryPage page, bool recovering)
    {
        var incoming = page.Items.TakeLast(Capacity).Where(p => double.IsFinite(p.ElapsedSeconds) && p.ElapsedSeconds >= 0).ToArray();
        double? previousEnd = points.Count == 0 ? null : points[^1].ElapsedSeconds;
        bool unknownBoundary = recovering && !page.SequenceAvailable;
        if (page.GapBeforeFirst || unknownBoundary)
        {
            var boundary = unknownBoundary && previousEnd is not null ? incoming.FirstOrDefault(p => p.ElapsedSeconds > previousEnd.Value) ?? incoming.FirstOrDefault() : incoming.FirstOrDefault();
            if (boundary is not null) boundary.GapBefore = true;
        }
        var merged = points.Concat(incoming)
            .GroupBy(p => p.Sequence is > 0 ? "s:" + p.Sequence : "t:" + p.ElapsedSeconds.ToString("R", System.Globalization.CultureInfo.InvariantCulture))
            .Select(g => { var chosen = g.Last(); chosen.GapBefore |= g.Any(p => p.GapBefore); return chosen; })
            .GroupBy(p => p.ElapsedSeconds).Select(g => g.OrderBy(p => p.Sequence ?? 0).Last())
            .OrderBy(p => p.ElapsedSeconds).TakeLast(Capacity).ToArray();
        for (int i = 1; i < merged.Length; i++) merged[i].GapBefore |= IsBoundaryGap(merged[i - 1], merged[i]);
        points.Clear(); foreach (var item in merged) points.Add(item);
        return page.GapBeforeFirst || unknownBoundary || merged.Any(p => p.GapBefore);
    }
}
