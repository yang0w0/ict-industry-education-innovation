using System.Text.Json;

namespace RouteCache.Desktop.Models;

public sealed class StandardCapabilities
{
    public string SignatureScheme { get; set; } = "";
    public string ApprovalSchema { get; set; } = "";
    public string BundleSchema { get; set; } = "";
    public bool ImportSupported { get; set; }
    public bool DeploymentAuthorized { get; set; }
    public bool StartEnabled { get; set; }
    public List<string> TrustedKeyIds { get; set; } = [];
    public List<string> Confirmed { get; set; } = [];
    public List<string> Tentative { get; set; } = [];
    public List<string> Blockers { get; set; } = [];
}
public sealed class StandardApproval
{
    public string Id { get; set; } = "";
    public string ApprovalId { get; set; } = "";
    public string PayloadSha256 { get; set; } = "";
    public DateTimeOffset? ExpiresAt { get; set; }
    public string ResourceId { get; set; } = "";
    public string ProtocolId { get; set; } = "";
    public bool ExecutionAdmitted { get; set; }
    public string State { get; set; } = "";
    public List<string> Confirmed { get; set; } = [];
    public List<string> Tentative { get; set; } = [];
    public List<string> Blockers { get; set; } = [];
    public List<JsonElement> Windows { get; set; } = [];
    public string StateLabel => State == "verified" ? ExecutionAdmitted ? "材料验证完成 · 当前部署匹配" : "材料验证完成 · 执行仍需独立准入" : "存在阻塞";
}

public sealed class StandardRun
{
    public string Id { get; set; } = "";
    public string ApprovalId { get; set; } = "";
    public string State { get; set; } = "";
    public DateTimeOffset CreatedAt { get; set; }
    public DateTimeOffset UpdatedAt { get; set; }
    public bool MaterialVerified { get; set; }
    public bool DeploymentAuthorized { get; set; }
    public bool AccountingSealed { get; set; }
    public bool? Validity { get; set; }
    public string Verdict { get; set; } = "";
    public string Message { get; set; } = "";
    public int CurrentWindow { get; set; }
    public int CompletedWindows { get; set; }
    public int TotalWindows { get; set; }
    public bool ResultAvailable { get; set; }
    public bool IsActive => State is "queued" or "running" or "stopping";
    public string StateLabel => State switch { "queued" => "等待执行", "running" => "标准窗口执行中", "stopping" => "正在停止与归账", "completed" => "运行已关闭", "failed" => "失败", "interrupted" => "中断 · 需人工核对", _ => "状态待核对" };
}
