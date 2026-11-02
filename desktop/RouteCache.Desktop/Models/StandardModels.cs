using System.Text.Json;

namespace RouteCache.Desktop.Models;

public sealed class StandardCapabilities
{
    public string SignatureScheme { get; set; } = "";
    public string ApprovalSchema { get; set; } = "";
    public bool ImportSupported { get; set; }
    public bool StartEnabled { get; set; }
    public List<string> TrustedKeyIds { get; set; } = [];
    public List<string> Confirmed { get; set; } = [];
    public List<string> Tentative { get; set; } = [];
    public List<string> Blockers { get; set; } = [];
}
public sealed class StandardApproval
{
    public string Id { get; set; } = "";
    public string State { get; set; } = "";
    public List<string> Confirmed { get; set; } = [];
    public List<string> Tentative { get; set; } = [];
    public List<string> Blockers { get; set; } = [];
    public List<JsonElement> Windows { get; set; } = [];
    public string StateLabel => State == "verified" ? "批准材料验证完成 · 执行仍需独立准入" : "存在阻塞";
}
