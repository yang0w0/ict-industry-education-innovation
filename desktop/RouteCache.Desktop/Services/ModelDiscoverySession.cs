namespace RouteCache.Desktop.Services;

/// <summary>Only a non-secret server reference is retained in memory; never a model API key.</summary>
public sealed class ModelDiscoverySession
{
    private string? id;
    private string baseUrl = "", serverUrl = "";
    private DateTimeOffset expires;
    public bool HasReference => !string.IsNullOrEmpty(id);
    public void Remember(string? discoveryId, string modelBaseUrl, string managementServer, DateTimeOffset? expiresAt)
    {
        id = discoveryId;
        baseUrl = modelBaseUrl;
        serverUrl = managementServer;
        expires = expiresAt ?? DateTimeOffset.UtcNow.AddMinutes(10);
    }
    public string? Get(string modelBaseUrl, string managementServer, DateTimeOffset now)
    {
        if (!string.Equals(baseUrl, modelBaseUrl, StringComparison.Ordinal) || !string.Equals(serverUrl, managementServer, StringComparison.Ordinal) || now >= expires)
        { Clear(); return null; }
        return id;
    }
    public void Clear() { id = null; baseUrl = ""; serverUrl = ""; expires = default; }
}
