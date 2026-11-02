using System.Text;
using System.Text.Json;

namespace RouteCache.Desktop.Services;

public static class StandardBundleParser
{
    public const int MaximumBytes = 8 * 1024 * 1024;
    public static string Parse(byte[] bytes)
    {
        if (bytes.Length == 0 || bytes.Length > MaximumBytes) throw new FormatException("标准批准包必须为非空 UTF-8 JSON，最大 8 MiB；没有截断或导入部分材料。");
        string json;
        try { json = new UTF8Encoding(false, true).GetString(bytes).TrimStart('\uFEFF'); }
        catch (DecoderFallbackException) { throw new FormatException("标准批准包不是有效 UTF-8 文件。"); }
        try
        {
            using var document = JsonDocument.Parse(json, new JsonDocumentOptions { MaxDepth = 32 });
            var root = document.RootElement;
            if (root.ValueKind != JsonValueKind.Object || !root.TryGetProperty("schema", out var schema) || schema.ValueKind != JsonValueKind.String || schema.GetString() != "routecache-standard-bundle-v1" ||
                !root.TryGetProperty("key_id", out var key) || key.ValueKind != JsonValueKind.String || string.IsNullOrWhiteSpace(key.GetString()) ||
                !root.TryGetProperty("payload_base64", out var payload) || payload.ValueKind != JsonValueKind.String ||
                !root.TryGetProperty("signature_base64", out var signature) || signature.ValueKind != JsonValueKind.String ||
                !root.TryGetProperty("files", out var files) || files.ValueKind != JsonValueKind.Array)
                throw new FormatException("批准包必须为 routecache-standard-bundle-v1 签名 envelope，包含 key_id、payload_base64、signature_base64 与 files 数组。签名、绑定、哈希与时效由服务器完整验证。");
            return json;
        }
        catch (JsonException ex) { throw new FormatException($"批准包 JSON 格式错误：第 {(ex.LineNumber ?? 0) + 1} 行、第 {(ex.BytePositionInLine ?? 0) + 1} 字节附近。"); }
    }
    public static async Task<string> ReadAsync(string path)
    {
        await using var stream = new FileStream(path, FileMode.Open, FileAccess.Read, FileShare.Read, 16384, true);
        if (stream.Length > MaximumBytes) throw new FormatException("标准批准包超过 8 MiB；未读取或截断。");
        using var memory = new MemoryStream();
        byte[] buffer = new byte[16384]; int count;
        while ((count = await stream.ReadAsync(buffer)) > 0)
        {
            if (memory.Length + count > MaximumBytes) throw new FormatException("标准批准包超过 8 MiB；未导入部分内容。");
            await memory.WriteAsync(buffer.AsMemory(0, count));
        }
        return Parse(memory.ToArray());
    }
}
