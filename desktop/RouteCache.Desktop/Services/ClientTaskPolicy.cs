using System.Net;
using RouteCache.Desktop.Models;

namespace RouteCache.Desktop.Services;

public static class ClientTaskPolicy
{
    public static void ValidateInputBudget(int count, long? maximum)
    {
        if (maximum is > 0 && count > maximum.Value)
            throw new FormatException($"输入共有 {count:N0} 条，超过服务器本次请求预算 {maximum.Value:N0} 条。请减少输入或由服务端调整预算；不会截断或丢弃记录。");
    }
    private static readonly HashSet<string> PreCreationRejections = new(StringComparer.Ordinal)
    {
        "standard_not_admitted", "reconciliation_required", "history_capacity", "resource_not_dedicated",
        "resource_busy", "model_not_ready", "resource_or_plan_error"
    };
    public static bool CreationDefinitelyRejected(ApiException error) =>
        error.Status is HttpStatusCode.BadRequest or HttpStatusCode.Forbidden or HttpStatusCode.UnprocessableEntity ||
        (error.Status == HttpStatusCode.Conflict && PreCreationRejections.Contains(error.Code));

    public static bool IsClosedReplaySource(TaskInfo? task) => task is not null && task.Mode != "replay" && (task.State is "finalized" or "failed");

    public static string DescribeReport(ReportValidity report)
    {
        static string Flag(bool? value) => value is null ? "未提供" : value.Value ? "true" : "false";
        string scope = report.DiagnosticReport == true || report.AccountingSealed == false || report.PerformanceValid == false ? "诊断结果 · 未通过封存或有效性检查" : report.AccountingSealed == true && report.PerformanceValid == true ? "本次请求归账与有效性检查通过" : "报告有效性字段未齐全";
        return $"{scope}；accounting_sealed={Flag(report.AccountingSealed)}，performance_valid={Flag(report.PerformanceValid)}，diagnostic_report={Flag(report.DiagnosticReport)}，未知请求 {report.UnknownRequests?.ToString("N0") ?? "未提供"}，审计问题 {report.AuditErrors?.Count.ToString() ?? "未提供"}。均不代表冻结协议的正式性能 PASS。";
    }

    public static ModelInfo? ChooseModel(IEnumerable<ModelInfo> available, string? defaultId, string? previousId)
    {
        var items = available.ToArray();
        return items.FirstOrDefault(m => m.Id == defaultId) ?? items.FirstOrDefault(m => m.Id == previousId) ?? items.FirstOrDefault();
    }

    public static CreateTaskRequest ReplayRequest(TaskInfo source, CreateTaskRequest original)
    {
        if (!IsClosedReplaySource(source)) throw new FormatException("只能回放已关闭的历史任务；活动或未核对的中断任务不能作为回放来源。");
        return new CreateTaskRequest
        {
            Mode = "replay", Kind = original.Kind, Model = original.Model, Concurrency = original.Concurrency,
            DurationSeconds = original.DurationSeconds, Inputs = original.Inputs.ToArray(), SystemPrompt = original.SystemPrompt, ReplayId = source.Id, MockConfig = null
        };
    }
}
