using RouteCache.Desktop.Models;

namespace RouteCache.Desktop.Services;

/// <summary>A client is usable only after this exact connection attempt has verified health.</summary>
public sealed class ManagementConnection : IDisposable
{
    private readonly Func<string, string, AcceptanceApi> createApi;
    private long revision;
    private CancellationTokenSource? connecting;
    public AcceptanceApi? Api { get; private set; }
    public string? VerifiedTarget { get; private set; }
    public ManagementConnection() : this((url, token) => new AcceptanceApi(url, token)) { }
    internal ManagementConnection(Func<string, string, AcceptanceApi> createApi) => this.createApi = createApi;
    public void Invalidate()
    {
        revision++;
        connecting?.Cancel(); connecting?.Dispose(); connecting = null;
        Api?.Dispose(); Api = null; VerifiedTarget = null;
    }
    public async Task<HealthInfo> ConnectAsync(string url, string token)
    {
        Invalidate();
        long attempt = revision;
        var cancellation = new CancellationTokenSource(); connecting = cancellation;
        AcceptanceApi? candidate = null;
        try
        {
            candidate = createApi(url, token);
            var result = await candidate.HealthAsync(cancellation.Token);
            if (attempt != revision) throw new FormatException("连接设置已改变，此连接结果未使用。");
            Api = candidate; VerifiedTarget = url;
            return result;
        }
        catch { candidate?.Dispose(); throw; }
        finally
        {
            if (ReferenceEquals(connecting, cancellation)) { connecting = null; cancellation.Dispose(); }
        }
    }
    public Task<TaskInfo> CreateAsync(string body, string key, CancellationToken ct = default) =>
        (Api ?? throw new FormatException("连接设置未验证，请先重新连接服务器。" )).CreateAsync(body, key, ct);
    public void Dispose() => Invalidate();
}
