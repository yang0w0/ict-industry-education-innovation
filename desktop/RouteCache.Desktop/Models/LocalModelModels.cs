namespace RouteCache.Desktop.Models;

public sealed class ServerHardware
{
    public string Os { get; set; } = "";
    public string Architecture { get; set; } = "";
    public ServerCpu Cpu { get; set; } = new();
    public ServerMemory Memory { get; set; } = new();
    public List<ServerGpu> Gpus { get; set; } = [];
    public GpuDetection GpuDetection { get; set; } = new();
    public List<LocalEngine> SupportedEngines { get; set; } = [];
    public List<string> ModelRoots { get; set; } = [];
    public List<string> Notes { get; set; } = [];
}
public sealed class ServerCpu { public int LogicalCores { get; set; } }
public sealed class ServerMemory { public long TotalBytes { get; set; } public long AvailableBytes { get; set; } }
public sealed class ServerGpu
{
    public int Index { get; set; }
    public string Name { get; set; } = "";
    public long MemoryTotalMb { get; set; }
    public long MemoryFreeMb { get; set; }
    public string DriverVersion { get; set; } = "";
}
public sealed class GpuDetection
{
    public bool Available { get; set; }
    public string ErrorCode { get; set; } = "";
    public string Message { get; set; } = "";
}
public sealed class LocalEngine
{
    public string Id { get; set; } = "";
    public string Version { get; set; } = "";
    public bool Available { get; set; }
    public List<string> Purposes { get; set; } = [];
    public List<string> Formats { get; set; } = [];
    public bool GpuSupported { get; set; }
    public string Reason { get; set; } = "";
    public string Display => $"{Id} · {Version} · {(Available ? "已安装" : "不可用：" + Reason)}";
}
public sealed class LocalModelCandidate
{
    public string Id { get; set; } = "";
    public string Path { get; set; } = "";
    public string Name { get; set; } = "";
    public string Format { get; set; } = "";
    public string Architecture { get; set; } = "";
    public string Quantization { get; set; } = "";
    public List<string> Purposes { get; set; } = [];
    public bool Supported { get; set; }
    public string Reason { get; set; } = "";
    public string State { get; set; } = "";
    public string SupportLabel => Supported ? "格式 / 架构受支持；尚未启动" : "不支持";
}
public sealed class LocalModelError
{
    public string Path { get; set; } = "";
    public string Code { get; set; } = "";
    public string Message { get; set; } = "";
}
public sealed class LocalModelScan
{
    public List<LocalModelCandidate> Items { get; set; } = [];
    public List<LocalModelError> Errors { get; set; } = [];
    public bool Truncated { get; set; }
    public int ScannedEntries { get; set; }
}
public sealed class LocalModelPage
{
    public List<LocalModelRecord> Items { get; set; } = [];
    public List<string> ModelRoots { get; set; } = [];
    public List<LocalEngine> Engines { get; set; } = [];
}
public sealed class LocalModelRecord
{
    public string Id { get; set; } = "";
    public string ModelId { get; set; } = "";
    public string DisplayName { get; set; } = "";
    public string Path { get; set; } = "";
    public string Purpose { get; set; } = "";
    public string Format { get; set; } = "";
    public string Architecture { get; set; } = "";
    public string Quantization { get; set; } = "";
    public string State { get; set; } = "";
    public string ErrorCode { get; set; } = "";
    public string ErrorMessage { get; set; } = "";
    public string ModelSha256 { get; set; } = "";
    public string EngineId { get; set; } = "";
    public string EngineVersion { get; set; } = "";
    public string Device { get; set; } = "";
    public int ContextLength { get; set; }
    public int? Pid { get; set; }
    public bool Registered { get; set; }
    public bool ProcessStarted { get; set; }
    public bool Healthy { get; set; }
    public bool GatewayVerified { get; set; }
    public bool Ready => Registered && ProcessStarted && Healthy && GatewayVerified && State == "ready";
    public string StatusLabel => Ready ? "已启动 · 健康且网关验证通过" : State switch
    {
        "weights_only" => "仅权重文件", "registered" => "已登记 · 未就绪", "starting" => "正在启动",
        "stopped" => "已停止", "failed" => "失败", _ => string.IsNullOrEmpty(State) ? "状态未提供" : State
    };
}
public sealed class RegisterLocalModelRequest
{
    public string CandidateId { get; set; } = "";
    public string Path { get; set; } = "";
    public string DisplayName { get; set; } = "";
    public string Purpose { get; set; } = "generation";
    public string Device { get; set; } = "cpu";
    public int ContextLength { get; set; }
    public string EngineId { get; set; } = "llama-cpu";
}
public sealed class LocalModelLogs
{
    public List<string> Lines { get; set; } = [];
    public string? NextCursor { get; set; }
    public bool Truncated { get; set; }
}
