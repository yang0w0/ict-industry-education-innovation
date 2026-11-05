using System.Collections.ObjectModel;
using System.Globalization;
using RouteCache.Desktop.Models;
using RouteCache.Desktop.Services;

namespace RouteCache.Desktop.ViewModels;

public sealed class LocalModelsViewModel : ObservableObject, IDisposable
{
    private readonly Func<AcceptanceApi?> getApi;
    private readonly Func<bool> canRead, canMutate;
    private readonly Action<bool> setBusy;
    private readonly Action<Exception> onError;
    private readonly Func<Task> refreshModels;
    private CancellationTokenSource lifetime = new();
    private string root = "", scanLimit = "64", scanDepth = "3", displayName = "", device = "cpu", contextLength = "2048";
    private string hardwareSummary = "等待连接服务器；此处显示服务器硬件，不是桌面硬件。", hardwareDetails = "", scanSummary = "尚未扫描。扫描只识别权重，不代表模型已启动。";
    private string status = "不自动下载权重、安装引擎或驱动。", logs = "尚未读取服务端日志。";
    private string? logCursor;
    private readonly List<string> logLines = [];
    private int logSelectionVersion;
    private bool replacingRecords;
    private bool lastRefreshSucceeded;
    private LocalModelCandidate? candidate;
    private LocalModelRecord? selectedRecord;
    private LocalEngine? selectedEngine;
    private Choice selectedPurpose = new("generation", "文本生成");

    public LocalModelsViewModel(Func<AcceptanceApi?> getApi, Func<bool> canRead, Func<bool> canMutate, Action<bool> setBusy, Action<Exception> onError, Func<Task> refreshModels)
    {
        this.getApi = getApi; this.canRead = canRead; this.canMutate = canMutate; this.setBusy = setBusy; this.onError = onError; this.refreshModels = refreshModels;
        RefreshCommand = new AsyncCommand(() => WorkAsync(RefreshCoreAsync), canRead, onError);
        ScanCommand = new AsyncCommand(() => WorkAsync(ScanAsync), canMutate, onError);
        RegisterCommand = new AsyncCommand(() => WorkAsync(RegisterAsync), () => canMutate() && SelectedCandidate?.Supported == true && SelectedEngine?.Available == true, onError);
        StartCommand = new AsyncCommand(() => WorkAsync(StartAsync), () => canMutate() && SelectedRecord is { ProcessStarted: false } && SelectedRecord.State is not ("starting" or "loading"), onError);
        StopCommand = new AsyncCommand(() => WorkAsync(StopAsync), () => canMutate() && SelectedRecord is not null && (SelectedRecord.ProcessStarted || SelectedRecord.State is "starting" or "loading"), onError);
        RemoveCommand = new AsyncCommand(() => WorkAsync(RemoveAsync), () => canMutate() && SelectedRecord is { ProcessStarted: false } && SelectedRecord.State is not ("starting" or "loading"), onError);
        LogsCommand = new AsyncCommand(() => WorkAsync(LogsAsync), () => canRead() && SelectedRecord is not null, onError);
    }

    public ObservableCollection<LocalModelRecord> Records { get; } = [];
    public ObservableCollection<LocalModelCandidate> Candidates { get; } = [];
    public ObservableCollection<string> ModelRoots { get; } = [];
    public ObservableCollection<LocalEngine> Engines { get; } = [];
    public IReadOnlyList<Choice> Purposes { get; } = [new("generation", "文本生成"), new("embedding", "向量嵌入"), new("rerank", "重排序")];
    public AsyncCommand RefreshCommand { get; }
    public AsyncCommand ScanCommand { get; }
    public AsyncCommand RegisterCommand { get; }
    public AsyncCommand StartCommand { get; }
    public AsyncCommand StopCommand { get; }
    public AsyncCommand RemoveCommand { get; }
    public AsyncCommand LogsCommand { get; }
    public bool Editable => canMutate();
    public string Root { get => root; set { if (Editable) Set(ref root, value); } }
    public string ScanLimit { get => scanLimit; set { if (Editable) Set(ref scanLimit, value); } }
    public string ScanDepth { get => scanDepth; set { if (Editable) Set(ref scanDepth, value); } }
    public string DisplayName { get => displayName; set { if (Editable) Set(ref displayName, value); } }
    public string Device { get => device; set { if (Editable) Set(ref device, value); } }
    public string ContextLength { get => contextLength; set { if (Editable) Set(ref contextLength, value); } }
    public Choice SelectedPurpose { get => selectedPurpose; set { if (Editable && value is not null) Set(ref selectedPurpose, value); } }
    public LocalEngine? SelectedEngine { get => selectedEngine; set { if (Editable && Set(ref selectedEngine, value)) RefreshAccess(); } }
    public LocalModelCandidate? SelectedCandidate
    {
        get => candidate;
        set
        {
            if (!Editable || !Set(ref candidate, value)) return;
            DisplayName = value?.Name ?? "";
            if (value?.Purposes.FirstOrDefault() is string purpose) SelectedPurpose = Purposes.FirstOrDefault(p => p.Value == purpose) ?? Purposes[0];
            OnPropertyChanged(nameof(CandidateDetails)); RefreshAccess();
        }
    }
    public LocalModelRecord? SelectedRecord
    {
        get => selectedRecord;
        set
        {
            string? previousId = selectedRecord?.Id;
            if (!Set(ref selectedRecord, value)) return;
            if (!replacingRecords && previousId != value?.Id) ResetLogs();
            OnPropertyChanged(nameof(RecordDetails)); RefreshAccess();
        }
    }
    public string HardwareSummary { get => hardwareSummary; private set => Set(ref hardwareSummary, value); }
    public bool LastRefreshSucceeded { get => lastRefreshSucceeded; private set => Set(ref lastRefreshSucceeded, value); }
    public string ModelAvailability => ModelRoots.Count == 0 ? "服务器尚未配置允许的模型目录；请由安装者配置后刷新。没有自动扫描其他目录。" : !Engines.Any(e => e.Available) ? "服务器尚未登记可用推理引擎；请安装并配置受支持引擎后刷新。" : "模型目录与运行引擎已由服务器提供；扫描与登记仍不代表启动就绪。";
    public string HardwareDetails { get => hardwareDetails; private set => Set(ref hardwareDetails, value); }
    public string ScanSummary { get => scanSummary; private set => Set(ref scanSummary, value); }
    public string Status { get => status; private set => Set(ref status, value); }
    public string Logs { get => logs; private set => Set(ref logs, value); }
    public string CandidateDetails => SelectedCandidate is null ? "选择扫描结果后登记。" : $"服务器文件：{SelectedCandidate.Path}\n{SelectedCandidate.Format} · {SelectedCandidate.Architecture} · {SelectedCandidate.Quantization}\n{SelectedCandidate.SupportLabel} · {SelectedCandidate.Reason}";
    public string RecordDetails => SelectedRecord is null ? "尚未选择登记记录。" : $"{SelectedRecord.Path}\n{SelectedRecord.StatusLabel} · 登记 {SelectedRecord.Registered} · 进程 {SelectedRecord.ProcessStarted} · 健康 {SelectedRecord.Healthy} · 网关验证 {SelectedRecord.GatewayVerified}\n引擎 {SelectedRecord.EngineId} / {SelectedRecord.EngineVersion} · {SelectedRecord.Device} · 上下文 {SelectedRecord.ContextLength:N0} · PID {SelectedRecord.Pid?.ToString() ?? "未提供"}\nSHA256 {SelectedRecord.ModelSha256}\n{SelectedRecord.ErrorCode} {SelectedRecord.ErrorMessage}";

    private AcceptanceApi Api => getApi() ?? throw new FormatException("请先验证服务器连接。");
    private async Task WorkAsync(Func<Task> work)
    {
        var source = getApi(); var ct = lifetime.Token;
        setBusy(true);
        try { await work(); }
        catch (Exception) when (ct.IsCancellationRequested || source != getApi()) { }
        finally { setBusy(false); RefreshAccess(); }
    }
    private async Task RefreshCoreAsync()
    {
        await RefreshCoreAsync(Api, lifetime.Token);
    }
    private bool IsCurrent(AcceptanceApi api, CancellationToken ct) => getApi() == api && !ct.IsCancellationRequested;
    private async Task RefreshCoreAsync(AcceptanceApi api, CancellationToken ct)
    {
        LastRefreshSucceeded = false;
        var hardware = await api.HardwareAsync(ct);
        if (!IsCurrent(api, ct)) return;
        var page = await api.LocalModelsAsync(ct);
        if (!IsCurrent(api, ct)) return;
        hardware.Cpu ??= new(); hardware.Memory ??= new(); hardware.GpuDetection ??= new();
        hardware.Gpus ??= []; hardware.Notes ??= []; hardware.ModelRoots ??= []; hardware.SupportedEngines ??= [];
        page.Items ??= []; page.ModelRoots ??= []; page.Engines ??= [];
        HardwareSummary = $"服务器 {hardware.Os} / {hardware.Architecture} · CPU {hardware.Cpu.LogicalCores:N0} 线程 · 内存可用 {GiB(hardware.Memory.AvailableBytes)} / {GiB(hardware.Memory.TotalBytes)} GiB";
        HardwareDetails = (hardware.Gpus.Count == 0 ? "服务器未提供 GPU 记录；不推断已安装 GPU 或驱动。" : string.Join("\n", hardware.Gpus.Select(g => $"GPU {g.Index} · {g.Name} · 可用 {g.MemoryFreeMb:N0} / {g.MemoryTotalMb:N0} MiB · 驱动 {g.DriverVersion}"))) +
            $"\nGPU 检测可用：{hardware.GpuDetection.Available} · {hardware.GpuDetection.Message} {hardware.GpuDetection.ErrorCode}\n" + string.Join("\n", hardware.Notes);
        ModelRoots.Clear(); foreach (string path in page.ModelRoots.Count > 0 ? page.ModelRoots : hardware.ModelRoots) ModelRoots.Add(path);
        if (string.IsNullOrWhiteSpace(root) && ModelRoots.Count > 0) { root = ModelRoots[0]; OnPropertyChanged(nameof(Root)); }
        string? engineId = selectedEngine?.Id;
        Engines.Clear(); foreach (var engine in page.Engines.Count > 0 ? page.Engines : hardware.SupportedEngines) Engines.Add(engine);
        selectedEngine = Engines.FirstOrDefault(e => e.Id == engineId) ?? Engines.FirstOrDefault(e => e.Available) ?? Engines.FirstOrDefault(); OnPropertyChanged(nameof(SelectedEngine));
        ReplaceRecords(page.Items);
        Status = $"服务器已登记 {page.Items.Count:N0} 个模型。只有进程、健康和网关验证均通过的记录才可用于真实测试。" + (page.Items.Count > 1000 ? "桌面只展示前 1,000 条；请在服务端整理，未展示记录未被删除。" : "");
        LastRefreshSucceeded = true; OnPropertyChanged(nameof(ModelAvailability));
    }
    private void ReplaceRecords(List<LocalModelRecord> items)
    {
        string? id = SelectedRecord?.Id;
        replacingRecords = true;
        try
        {
            Records.Clear(); foreach (var record in items.Take(1000)) Records.Add(record);
            SelectedRecord = Records.FirstOrDefault(r => r.Id == id) ?? Records.FirstOrDefault();
        }
        finally { replacingRecords = false; }
        if (SelectedRecord?.Id != id) ResetLogs();
        if (items.Count > 1000) Status = "登记记录超过桌面 1,000 条展示上限；请在服务端整理或缩小范围。未展示不代表已删除。";
    }
    private async Task ScanAsync()
    {
        var (limit, depth) = ParseScan(ScanLimit, ScanDepth);
        if (string.IsNullOrWhiteSpace(Root)) throw new FormatException("请选择或填写服务器允许的模型根目录，不是桌面目录。");
        var api = Api; var ct = lifetime.Token;
        var result = await api.ScanLocalModelsAsync(Root, limit, depth, ct);
        if (!IsCurrent(api, ct)) return;
        Candidates.Clear(); foreach (var item in result.Items.Take(64)) Candidates.Add(item);
        candidate = null; OnPropertyChanged(nameof(SelectedCandidate)); OnPropertyChanged(nameof(CandidateDetails));
        ScanSummary = $"扫描 {result.ScannedEntries:N0} 项，发现 {result.Items.Count:N0} 个候选。" + (result.Truncated || result.Items.Count > 64 ? "本次扫描已到上限，结果不完整；请缩小目录。" : "扫描完成。") +
            "\n" + string.Join("\n", result.Errors.Take(64).Select(e => $"{e.Path} · {e.Code} · {e.Message}"));
        Status = "扫描未启动模型。选择受支持的候选和已安装引擎后可登记。";
    }
    private async Task RegisterAsync()
    {
        var selected = SelectedCandidate ?? throw new FormatException("请选择扫描到的模型权重。");
        var engine = SelectedEngine ?? throw new FormatException("请选择服务器已安装的运行引擎。");
        if (!selected.Supported || !engine.Available) throw new FormatException("权重格式、架构或运行引擎不受支持；没有启动进程。");
        if (!selected.Purposes.Contains(SelectedPurpose.Value) || !engine.Purposes.Contains(SelectedPurpose.Value)) throw new FormatException("所选权重或引擎不支持该模型用途。");
        if (Device != "cpu" && (!Device.StartsWith("cuda:", StringComparison.Ordinal) || !int.TryParse(Device.AsSpan(5), NumberStyles.None, CultureInfo.InvariantCulture, out _))) throw new FormatException("设备应为 cpu 或 cuda:非负编号。");
        if (Device != "cpu" && !engine.GpuSupported) throw new FormatException("所选引擎未声明 GPU 支持，请使用 cpu 或选择已安装且支持 GPU 的引擎。");
        if (!int.TryParse(ContextLength, NumberStyles.None, CultureInfo.InvariantCulture, out int context) || context < 1) throw new FormatException("上下文长度必须为正整数，具体硬件与引擎限制由服务器再次检查。");
        if (string.IsNullOrWhiteSpace(DisplayName)) throw new FormatException("请填写模型显示名称。");
        var api = Api; var ct = lifetime.Token;
        var record = await api.RegisterLocalModelAsync(new() { CandidateId = selected.Id, Path = selected.Path, DisplayName = DisplayName, Purpose = SelectedPurpose.Value, Device = Device, ContextLength = context, EngineId = engine.Id }, ct);
        if (!IsCurrent(api, ct)) return;
        await RefreshCoreAsync(api, ct);
        if (!IsCurrent(api, ct)) return;
        SelectedRecord = Records.FirstOrDefault(r => r.Id == record.Id);
        Status = "已登记权重；尚未因登记操作而启动模型。点击启动后等待健康与网关验证。";
    }
    private async Task StartAsync()
    {
        string id = SelectedRecord!.Id;
        var api = Api; var ct = lifetime.Token;
        var record = await api.StartLocalModelAsync(id, ct);
        if (!IsCurrent(api, ct)) return;
        await RefreshCoreAsync(api, ct);
        if (!IsCurrent(api, ct)) return;
        SelectedRecord = Records.FirstOrDefault(r => r.Id == record.Id);
        Status = "启动请求已接收，正在异步加载。只有健康且网关验证通过后才可用；加载超时或失败会保留明确原因。";
        _ = PollStartingAsync(api, id, ct);
    }
    private async Task PollStartingAsync(AcceptanceApi source, string id, CancellationToken ct)
    {
        try
        {
            for (int i = 0; i < 180; i++)
            {
                await Task.Delay(1000, ct);
                if (source != getApi() || ct.IsCancellationRequested) return;
                var page = await source.LocalModelsAsync(ct);
                if (source != getApi() || ct.IsCancellationRequested) return;
                ReplaceRecords(page.Items);
                var record = page.Items.FirstOrDefault(r => r.Id == id);
                if (record is null || record.State is not ("starting" or "loading"))
                {
                    Status = record?.Ready == true ? "模型已启动、健康且网关验证通过。" : "模型尚未就绪。请查看实际状态、错误原因及日志。";
                    await refreshModels(); RefreshAccess(); return;
                }
            }
            Status = "已等待 180 秒；自动状态查询结束，模型状态仍以服务器为准。可点击刷新继续观察，未将未知任务标为就绪。";
        }
        catch (OperationCanceledException) when (ct.IsCancellationRequested) { }
        catch (Exception ex) { if (IsCurrent(source, ct)) { Status = "模型状态查询中断，最后观测保留；请重新验证连接后刷新。"; onError(ex); } }
    }
    private async Task StopAsync()
    {
        var api = Api; var ct = lifetime.Token;
        await api.StopLocalModelAsync(SelectedRecord!.Id, ct);
        if (!IsCurrent(api, ct)) return;
        await RefreshCoreAsync(api, ct);
        if (!IsCurrent(api, ct)) return;
        await refreshModels();
        if (IsCurrent(api, ct)) Status = "已请求停止所选模型；实际状态以服务器观测为准。权重文件保留。";
    }
    private async Task RemoveAsync()
    {
        var api = Api; var ct = lifetime.Token;
        await api.RemoveLocalModelAsync(SelectedRecord!.Id, ct);
        if (!IsCurrent(api, ct)) return;
        await RefreshCoreAsync(api, ct);
        if (!IsCurrent(api, ct)) return;
        await refreshModels();
        if (IsCurrent(api, ct)) Status = "已移除登记。服务器权重文件完整保留，没有删除权重。";
    }
    private async Task LogsAsync()
    {
        var api = Api; var ct = lifetime.Token;
        string? id = SelectedRecord?.Id;
        int version = logSelectionVersion;
        if (id is null) return;
        var result = await api.LocalModelLogsAsync(id, logCursor, ct);
        if (!IsCurrent(api, ct) || SelectedRecord?.Id != id || version != logSelectionVersion) return;
        logCursor = result.NextCursor;
        logLines.AddRange(result.Lines.TakeLast(400));
        bool truncated = result.Truncated || result.Lines.Count > 400 || logLines.Count > 400;
        if (logLines.Count > 400) logLines.RemoveRange(0, logLines.Count - 400);
        string text = string.Join("\n", logLines);
        const string notice = "[仅显示有界日志末段，前段已省略]\n";
        Logs = truncated || text.Length > 65536 ? notice + text[^Math.Min(text.Length, 65536 - notice.Length)..] : text;
    }
    private void ResetLogs() { logCursor = null; logLines.Clear(); logSelectionVersion++; Logs = "尚未读取所选模型日志。"; }
    internal static (int Limit, int Depth) ParseScan(string limit, string depth)
    {
        if (!int.TryParse(limit, NumberStyles.None, CultureInfo.InvariantCulture, out int count) || count is < 1 or > 64) throw new FormatException("每次扫描上限须为 1–64 的整数。");
        if (!int.TryParse(depth, NumberStyles.None, CultureInfo.InvariantCulture, out int levels) || levels is < 0 or > 3) throw new FormatException("扫描深度须为 0–3 的整数。");
        return (count, levels);
    }
    private static string GiB(long bytes) => bytes <= 0 ? "未提供" : (bytes / (1024d * 1024 * 1024)).ToString("N1");
    public void RefreshAccess()
    {
        OnPropertyChanged(nameof(Editable));
        RefreshCommand.Refresh(); ScanCommand.Refresh(); RegisterCommand.Refresh(); StartCommand.Refresh(); StopCommand.Refresh(); RemoveCommand.Refresh(); LogsCommand.Refresh();
    }
    public void Reset()
    {
        lifetime.Cancel(); lifetime.Dispose(); lifetime = new();
        Records.Clear(); Candidates.Clear(); ModelRoots.Clear(); Engines.Clear();
        candidate = null; selectedRecord = null; selectedEngine = null; root = ""; ResetLogs();
        HardwareSummary = "等待连接服务器；未沿用前一目标的硬件和模型状态。"; HardwareDetails = ""; ScanSummary = "尚未扫描。"; Status = "不自动下载权重、安装引擎或驱动。"; Logs = "尚未读取服务端日志。";
        LastRefreshSucceeded = false; OnPropertyChanged(nameof(ModelAvailability));
        foreach (string property in new[] { nameof(Root), nameof(SelectedCandidate), nameof(SelectedRecord), nameof(SelectedEngine), nameof(CandidateDetails), nameof(RecordDetails) }) OnPropertyChanged(property);
        RefreshAccess();
    }
    public void Dispose() { lifetime.Cancel(); lifetime.Dispose(); }
}
