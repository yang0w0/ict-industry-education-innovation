using System.Collections.ObjectModel;
using System.Text.Json;
using RouteCache.Desktop.Models;
using RouteCache.Desktop.Services;

namespace RouteCache.Desktop.ViewModels;

public sealed class StandardViewModel : ObservableObject, IDisposable
{
    private readonly Func<AcceptanceApi?> getApi;
    private readonly Func<bool> canRead, canImport;
    private readonly Action<bool> setBusy;
    private readonly Action<Exception> onError;
    private readonly SessionStore? store;
    private readonly LocalSession session;
    private CancellationTokenSource lifetime = new();
    private CancellationTokenSource? observation;
    private StandardCapabilities? capabilities;
    private StandardApproval? selected;
    private StandardRun? currentRun, selectedRun;
    private bool unresolvedRun;
    private string resultPreview = "尚无可读取的原始 runner 结果；运行状态不推导性能结论。";
    private string message = "尚未读取标准准入状态。批准材料导入不等于批准执行。";
    public StandardViewModel(Func<AcceptanceApi?> getApi, Func<bool> canRead, Func<bool> canImport, Action<bool> setBusy, Action<Exception> onError, SessionStore? store = null, LocalSession? session = null)
    {
        this.getApi = getApi; this.canRead = canRead; this.canImport = canImport; this.setBusy = setBusy; this.onError = onError;
        this.store = store; this.session = session ?? new(); unresolvedRun = !string.IsNullOrEmpty(this.session.StandardRunId);
        RefreshCommand = new AsyncCommand(RefreshAsync, canRead, onError);
        ExecuteCommand = new AsyncCommand(ExecuteAsync, () => ExecuteEnabled, onError);
        StopCommand = new AsyncCommand(StopAsync, () => canRead() && currentRun?.IsActive == true, onError);
        OpenRunCommand = new AsyncCommand(OpenRunAsync, () => canRead() && SelectedRun is not null && (!HasActiveRun || SelectedRun.Id == currentRun?.Id), onError);
        ResultCommand = new AsyncCommand(ReadResultAsync, () => canRead() && currentRun?.ResultAvailable == true, onError);
    }
    public ObservableCollection<StandardApproval> Approvals { get; } = [];
    public ObservableCollection<StandardRun> Runs { get; } = [];
    public AsyncCommand RefreshCommand { get; }
    public AsyncCommand ExecuteCommand { get; }
    public AsyncCommand StopCommand { get; }
    public AsyncCommand OpenRunCommand { get; }
    public AsyncCommand ResultCommand { get; }
    public bool ImportEnabled => canImport() && capabilities?.ImportSupported == true;
    public bool HasPendingExecution => !string.IsNullOrEmpty(session.StandardPendingKey);
    public bool HasActiveRun => unresolvedRun || currentRun?.IsActive == true;
    public bool ExecuteEnabled => canRead() && !HasActiveRun && (HasPendingExecution || canImport() && capabilities is { StartEnabled: true, DeploymentAuthorized: true } && SelectedApproval is { State: "verified", ExecutionAdmitted: true });
    public string ExecuteLabel => HasPendingExecution ? "核对同一标准执行请求" : "执行已批准的串行 D/O";
    public string RunSummary => currentRun is null ? HasActiveRun ? "上次标准运行身份待核对；保持资源与配置锁定。" : "尚未观察标准运行。" : $"{currentRun.StateLabel} · {currentRun.Id}\n批准材料 {currentRun.ApprovalId}\n窗口 {currentRun.CurrentWindow:N0} / {currentRun.TotalWindows:N0} · 已关闭 {currentRun.CompletedWindows:N0}\n{currentRun.Message}";
    public string RunValidity => currentRun is null ? "未提供 runner 结果。" : $"材料验证 {currentRun.MaterialVerified} · 独立部署授权 {currentRun.DeploymentAuthorized} · 归账封存 {currentRun.AccountingSealed}\nrunner validity={currentRun.Validity?.ToString().ToLowerInvariant() ?? "null（未提供）"} · 原始 verdict：{(string.IsNullOrEmpty(currentRun.Verdict) ? "未提供" : currentRun.Verdict)}。运行关闭或封存不自动成为正式性能 PASS。";
    public string ResultPreview { get => resultPreview; private set => Set(ref resultPreview, value); }
    public StandardRun? SelectedRun { get => selectedRun; set { if (Set(ref selectedRun, value)) RefreshAccess(); } }
    public string Message { get => message; private set => Set(ref message, value); }
    public StandardApproval? SelectedApproval { get => selected; set { if (Set(ref selected, value)) { RefreshDetails(); RefreshAccess(); } } }
    public string CapabilitySummary => capabilities is null ? "等待服务器能力查询。" : $"签名 {capabilities.SignatureScheme} · 批准 schema {capabilities.ApprovalSchema}\n导入支持 {capabilities.ImportSupported} · 独立部署授权 {capabilities.DeploymentAuthorized} · 服务端执行开放 {capabilities.StartEnabled}\n受信公钥 ID：{(capabilities.TrustedKeyIds.Count == 0 ? "没有配置" : string.Join("、", capabilities.TrustedKeyIds))}";
    public string ExecutionNotice => HasPendingExecution ? "标准执行响应尚未确认；仅重试保存的原服务器、批准身份和幂等键，不另建运行。" : capabilities is not { DeploymentAuthorized: true, StartEnabled: true } ? "当前缺少独立部署批准或受信执行器，标准执行保持拒绝。导入与材料 verified 不等于执行准入；不启用共享资源负载。" : "仅执行服务器重新验证且与当前部署匹配的批准窗口。D/O 串行、资源协调和签名时效由服务端控制，不从自定义或 Mock 测试生成正式结论。";
    public string Confirmed => Lines(SelectedApproval?.Confirmed ?? capabilities?.Confirmed, "尚无已确认项。");
    public string Tentative => Lines(SelectedApproval?.Tentative ?? capabilities?.Tentative, "尚无待确认项。");
    public string Blockers => Lines(SelectedApproval?.Blockers ?? capabilities?.Blockers, "服务器尚未提供阻塞清单；不能据此推断已批准。");
    public string WindowDetails
    {
        get
        {
            if (SelectedApproval is null || SelectedApproval.Windows.Count == 0) return "尚无已解析窗口；没有生成或替换批准窗口。";
            string value = JsonSerializer.Serialize(SelectedApproval.Windows.Take(64), new JsonSerializerOptions { WriteIndented = true });
            return (value.Length <= 65536 ? value : value[..65536] + "\n[此处只预览前 65,536 字符；原始导入包未截断]") + (SelectedApproval.Windows.Count > 64 ? "\n[最多预览 64 个窗口；源批准材料未修改]" : "");
        }
    }
    private static string Lines(List<string>? values, string empty)
    {
        if (values is not { Count: > 0 }) return empty;
        string value = string.Join("\n", values.Take(200).Select(v => "• " + v));
        return (value.Length <= 65536 ? value : value[..65536] + "\n[仅预览前 65,536 字符]") + (values.Count > 200 ? "\n[仅显示前 200 项；服务器材料未修改]" : "");
    }
    public async Task RefreshAsync()
    {
        if (!canRead() || getApi() is not AcceptanceApi api) return;
        setBusy(true);
        try { await RefreshCoreAsync(api); }
        finally { setBusy(false); RefreshAccess(); }
    }
    private async Task RefreshCoreAsync(AcceptanceApi api)
    {
        var ct = lifetime.Token;
        var result = await api.StandardCapabilitiesAsync(ct);
        if (api != getApi() || ct.IsCancellationRequested) return;
        var history = await api.StandardApprovalsAsync(ct);
        if (api != getApi() || ct.IsCancellationRequested) return;
        var runs = await api.StandardRunsAsync(ct);
        if (api != getApi() || ct.IsCancellationRequested) return;
        capabilities = result;
        string? id = SelectedApproval?.Id;
        Approvals.Clear(); foreach (var item in history.Items.Take(1000)) Approvals.Add(item);
        SelectedApproval = Approvals.FirstOrDefault(a => a.Id == id) ?? Approvals.FirstOrDefault();
        Runs.Clear(); foreach (var item in runs.Items.Take(1000)) Runs.Add(item);
        await RestoreAsync();
        if (api != getApi()) return;
        Message = "已读取服务器准入检查；confirmed、tentative 与 blocker 分开显示。" + (history.Items.Count > 1000 ? "仅展示前 1,000 个登记包；未删除其余材料。" : "");
        RefreshDetails(); OnPropertyChanged(nameof(CapabilitySummary)); RefreshAccess();
    }
    public async Task RestoreAsync()
    {
        var api = getApi(); var ct = lifetime.Token;
        if (api is null || string.IsNullOrEmpty(session.StandardRunId)) return;
        string id = session.StandardRunId;
        var run = await api.StandardRunAsync(id, ct);
        if (api != getApi() || ct.IsCancellationRequested) return;
        if (run.Id != id) throw new FormatException("标准运行身份不匹配，未替换原保存身份。");
        SetRun(run); StartObservation(api, run, ct);
    }
    public async Task ExecuteAsync()
    {
        if (!ExecuteEnabled || getApi() is not AcceptanceApi api) throw new FormatException("标准执行未获准入，或当前有活动任务；没有创建运行。");
        var ct = lifetime.Token;
        string? approvalId = HasPendingExecution ? session.StandardPendingApprovalId : SelectedApproval?.Id;
        if (string.IsNullOrEmpty(approvalId)) throw new FormatException("待确认标准批准身份缺失；请核对原服务器记录，不能创建不同运行。");
        setBusy(true);
        try
        {
            if (!HasPendingExecution)
            {
                var capability = await api.StandardCapabilitiesAsync(ct);
                var approvals = await api.StandardApprovalsAsync(ct);
                if (api != getApi() || ct.IsCancellationRequested) return;
                capabilities = capability;
                if (capability is not { DeploymentAuthorized: true, StartEnabled: true } || !approvals.Items.Any(a => a.Id == approvalId && a.State == "verified" && a.ExecutionAdmitted))
                    throw new FormatException("服务器最新准入检查未通过；没有保存待确认执行身份或发送标准负载。");
                session.StandardPendingApprovalId = approvalId; session.StandardPendingKey = Guid.NewGuid().ToString("N"); store?.Save(session); RefreshActivity();
            }
            var run = await api.ExecuteStandardAsync(approvalId, session.StandardPendingKey!, ct);
            if (api != getApi() || ct.IsCancellationRequested) return;
            if (run.ApprovalId != approvalId) throw new FormatException("标准执行响应的批准身份不匹配；保留原幂等身份等待核对。");
            ValidateRun(run);
            session.StandardPendingApprovalId = null; session.StandardPendingKey = null;
            SetRun(run); store?.Save(session); StartObservation(api, run, ct);
            Message = "标准运行由服务器按批准窗口串行执行；重连只观察原身份。最终结论保留 runner 原值。";
        }
        catch (ApiException ex) when (ClientTaskPolicy.CreationDefinitelyRejected(ex))
        {
            session.StandardPendingApprovalId = null; session.StandardPendingKey = null; store?.Save(session); RefreshActivity(); throw;
        }
        finally { setBusy(false); RefreshAccess(); }
    }
    public async Task StopAsync()
    {
        if (!canRead() || currentRun?.IsActive != true || getApi() is not AcceptanceApi api) return;
        string id = currentRun.Id; var ct = lifetime.Token;
        setBusy(true);
        try
        {
            var run = await api.StopStandardRunAsync(id, ct);
            if (api != getApi() || ct.IsCancellationRequested) return;
            if (run.Id != id) throw new FormatException("标准停止响应身份不匹配。");
            SetRun(run); StartObservation(api, run, ct);
            Message = "已请求标准运行停止派发并有限排空，等待原始账本；未改写有效性或结论。";
        }
        finally { setBusy(false); RefreshAccess(); }
    }
    public async Task<bool> StopAndWaitAsync()
    {
        await StopAsync();
        for (int i = 0; i < 90 && HasActiveRun; i++) { await Task.Delay(1000, lifetime.Token); await RestoreAsync(); }
        return !HasActiveRun && !HasPendingExecution;
    }
    private async Task OpenRunAsync()
    {
        if (!canRead() || SelectedRun is null || HasActiveRun && SelectedRun.Id != currentRun?.Id || getApi() is not AcceptanceApi api) return;
        string id = SelectedRun.Id; var ct = lifetime.Token;
        setBusy(true);
        try
        {
            var run = await api.StandardRunAsync(id, ct);
            if (api != getApi() || ct.IsCancellationRequested) return;
            if (run.Id != id) throw new FormatException("标准历史运行身份不匹配。");
            SetRun(run); StartObservation(api, run, ct);
        }
        finally { setBusy(false); RefreshAccess(); }
    }
    private static void ValidateRun(StandardRun run)
    {
        if (string.IsNullOrWhiteSpace(run.Id) || run.State is not ("queued" or "running" or "stopping" or "completed" or "failed" or "interrupted"))
            throw new FormatException("标准运行缺少可核对身份或状态；不会推断已完成。");
    }
    private void SetRun(StandardRun run)
    {
        ValidateRun(run);
        if (currentRun?.Id != run.Id) ResultPreview = "尚未读取此运行的原始 runner 结果。";
        currentRun = run; unresolvedRun = false;
        if (session.StandardRunId != run.Id) { session.StandardRunId = run.Id; store?.Save(session); }
        RefreshActivity();
    }
    private void StartObservation(AcceptanceApi api, StandardRun run, CancellationToken ct)
    {
        observation?.Cancel(); observation?.Dispose(); observation = null;
        if (!run.IsActive) return;
        observation = CancellationTokenSource.CreateLinkedTokenSource(ct);
        _ = ObserveAsync(api, run.Id, observation.Token);
    }
    private async Task ObserveAsync(AcceptanceApi api, string id, CancellationToken ct)
    {
        while (!ct.IsCancellationRequested && api == getApi() && currentRun?.Id == id)
        {
            try
            {
                await Task.Delay(1000, ct);
                var run = await api.StandardRunAsync(id, ct);
                if (ct.IsCancellationRequested || api != getApi() || currentRun?.Id != id) return;
                if (run.Id != id) throw new FormatException("标准观测返回不同运行身份。");
                SetRun(run); if (!run.IsActive) return;
            }
            catch (OperationCanceledException) when (ct.IsCancellationRequested) { return; }
            catch (Exception ex)
            {
                if (ct.IsCancellationRequested || api != getApi()) return;
                Message = "标准运行观测中断，保留原身份与活动锁；点击刷新重新核对，不重新派发。"; onError(ex);
                try { await Task.Delay(2000, ct); } catch (OperationCanceledException) { return; }
            }
        }
    }
    private async Task ReadResultAsync()
    {
        if (!canRead() || currentRun?.ResultAvailable != true || getApi() is not AcceptanceApi api) return;
        string id = currentRun.Id; var ct = lifetime.Token;
        setBusy(true);
        try
        {
            var result = await api.StandardResultAsync(id, ct);
            if (api != getApi() || ct.IsCancellationRequested || currentRun?.Id != id) return;
            string json = JsonSerializer.Serialize(result, new JsonSerializerOptions { WriteIndented = true });
            ResultPreview = json.Length <= 65536 ? json : json[..65500] + "\n[预览截断；原始服务端结果保留]";
        }
        finally { setBusy(false); RefreshAccess(); }
    }
    private void RefreshActivity()
    {
        foreach (string name in new[] { nameof(HasPendingExecution), nameof(HasActiveRun), nameof(RunSummary), nameof(RunValidity) }) OnPropertyChanged(name);
        RefreshAccess();
    }
    public async Task ImportAsync(string path)
    {
        if (!ImportEnabled || getApi() is not AcceptanceApi api) throw new FormatException("当前未开放批准包导入，或活动任务/未确认创建请求锁定配置。");
        setBusy(true);
        var ct = lifetime.Token;
        try
        {
            string json = await StandardBundleParser.ReadAsync(path);
            if (api != getApi() || ct.IsCancellationRequested) return;
            var record = await api.ImportStandardAsync(json, ct);
            if (api != getApi() || ct.IsCancellationRequested) return;
            await RefreshCoreAsync(api);
            SelectedApproval = Approvals.FirstOrDefault(a => a.Id == record.Id) ?? record;
            Message = record.State == "verified" ? "材料验证完成；执行仍需独立批准及受信执行器，未发起负载。" : "批准包已解析，但存在阻塞；没有启动任务。请查看逐项确认与阻塞原因。";
        }
        finally { setBusy(false); RefreshAccess(); }
    }
    private void RefreshDetails()
    {
        foreach (string name in new[] { nameof(Confirmed), nameof(Tentative), nameof(Blockers), nameof(WindowDetails) }) OnPropertyChanged(name);
    }
    public void RefreshAccess()
    {
        foreach (string name in new[] { nameof(ImportEnabled), nameof(ExecuteEnabled), nameof(ExecuteLabel), nameof(ExecutionNotice), nameof(CapabilitySummary) }) OnPropertyChanged(name);
        RefreshCommand.Refresh(); ExecuteCommand.Refresh(); StopCommand.Refresh(); OpenRunCommand.Refresh(); ResultCommand.Refresh();
    }
    public void ClearSavedReference()
    {
        if (HasActiveRun || HasPendingExecution) throw new FormatException("仍有标准运行或待确认请求，不能更换服务器身份。");
        session.StandardRunId = null; session.StandardPendingKey = null; session.StandardPendingApprovalId = null; unresolvedRun = false; currentRun = null; RefreshActivity();
    }
    public void Reset()
    {
        lifetime.Cancel(); lifetime.Dispose(); lifetime = new(); observation?.Cancel(); observation?.Dispose(); observation = null;
        unresolvedRun = HasActiveRun; currentRun = null; capabilities = null; selected = null; selectedRun = null; Approvals.Clear(); Runs.Clear();
        ResultPreview = "连接已改变，未沿用旧服务器原始结果。";
        Message = "连接已改变，未沿用旧服务器批准状态。";
        foreach (string name in new[] { nameof(SelectedApproval), nameof(CapabilitySummary) }) OnPropertyChanged(name);
        RefreshDetails(); RefreshActivity();
    }
    public void Dispose() { lifetime.Cancel(); lifetime.Dispose(); observation?.Cancel(); observation?.Dispose(); }
}
