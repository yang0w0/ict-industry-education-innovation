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
    private CancellationTokenSource lifetime = new();
    private StandardCapabilities? capabilities;
    private StandardApproval? selected;
    private string message = "尚未读取标准准入状态。批准材料导入不等于批准执行。";
    public StandardViewModel(Func<AcceptanceApi?> getApi, Func<bool> canRead, Func<bool> canImport, Action<bool> setBusy, Action<Exception> onError)
    {
        this.getApi = getApi; this.canRead = canRead; this.canImport = canImport; this.setBusy = setBusy;
        RefreshCommand = new AsyncCommand(RefreshAsync, canRead, onError);
    }
    public ObservableCollection<StandardApproval> Approvals { get; } = [];
    public AsyncCommand RefreshCommand { get; }
    public bool ImportEnabled => canImport() && capabilities?.ImportSupported == true;
    public string Message { get => message; private set => Set(ref message, value); }
    public StandardApproval? SelectedApproval { get => selected; set { if (Set(ref selected, value)) RefreshDetails(); } }
    public string CapabilitySummary => capabilities is null ? "等待服务器能力查询。" : $"签名 {capabilities.SignatureScheme} · 批准 schema {capabilities.ApprovalSchema} · 导入支持 {capabilities.ImportSupported} · 服务端执行开放 {capabilities.StartEnabled}\n受信公钥 ID：{(capabilities.TrustedKeyIds.Count == 0 ? "没有配置" : string.Join("、", capabilities.TrustedKeyIds))}";
    public string ExecutionNotice => "当前没有独立部署批准，标准执行保持拒绝。导入只校验签名、绑定、哈希与时效，不启用共享资源负载，不将自定义或 Mock 测试冒充正式标准结论。";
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
        var result = await api.StandardCapabilitiesAsync(lifetime.Token);
        var history = await api.StandardApprovalsAsync(lifetime.Token);
        if (api != getApi()) return;
        capabilities = result;
        string? id = SelectedApproval?.Id;
        Approvals.Clear(); foreach (var item in history.Items.Take(1000)) Approvals.Add(item);
        SelectedApproval = Approvals.FirstOrDefault(a => a.Id == id) ?? Approvals.FirstOrDefault();
        Message = "已读取服务器准入检查；confirmed、tentative 与 blocker 分开显示。" + (history.Items.Count > 1000 ? "仅展示前 1,000 个登记包；未删除其余材料。" : "");
        RefreshDetails(); OnPropertyChanged(nameof(CapabilitySummary)); RefreshAccess();
    }
    public async Task ImportAsync(string path)
    {
        if (!ImportEnabled || getApi() is not AcceptanceApi api) throw new FormatException("当前未开放批准包导入，或活动任务/未确认创建请求锁定配置。");
        setBusy(true);
        try
        {
            string json = await StandardBundleParser.ReadAsync(path);
            var record = await api.ImportStandardAsync(json, lifetime.Token);
            if (api != getApi()) return;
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
    public void RefreshAccess() { OnPropertyChanged(nameof(ImportEnabled)); RefreshCommand.Refresh(); }
    public void Reset()
    {
        lifetime.Cancel(); lifetime.Dispose(); lifetime = new(); capabilities = null; selected = null; Approvals.Clear();
        Message = "连接已改变，未沿用旧服务器批准状态。";
        foreach (string name in new[] { nameof(SelectedApproval), nameof(CapabilitySummary) }) OnPropertyChanged(name);
        RefreshDetails(); RefreshAccess();
    }
    public void Dispose() { lifetime.Cancel(); lifetime.Dispose(); }
}
