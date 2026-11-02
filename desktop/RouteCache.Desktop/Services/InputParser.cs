using System.Text;
using System.Text.Json;
using System.Globalization;

namespace RouteCache.Desktop.Services;

public sealed record InputPreview(IReadOnlyList<string> Prompts, string Summary);

public static class InputParser
{
    public const int MaxBytes = 4 * 1024 * 1024;
    public const int MaxRecords = 10000;
    public const int MaxPromptBytes = 64 * 1024;
    private static readonly UTF8Encoding StrictUtf8 = new(false, true);

    public static (int Concurrency, int Seconds) ParseExecution(string concurrency, string duration, int maximumConcurrency = 200)
    {
        int maximum = ClientTaskPolicy.ConcurrencyLimit(maximumConcurrency);
        if (!int.TryParse(concurrency, NumberStyles.None, CultureInfo.InvariantCulture, out int c) || c < 1 || c > maximum)
            throw new FormatException($"并发度必须是 1–{maximum} 的整数（当前服务器上限）。");
        if (!int.TryParse(duration, NumberStyles.None, CultureInfo.InvariantCulture, out int seconds) || seconds is < 1 or > 3600)
            throw new FormatException("持续时间必须是 1–3600 秒的整数。");
        return (c, seconds);
    }

    public static int SystemPromptBytes(string text)
    {
        try
        {
            int bytes = StrictUtf8.GetByteCount(text);
            if (bytes > MaxPromptBytes) throw new FormatException("共享系统前缀超过 64 KiB UTF-8，未截断。");
            return bytes;
        }
        catch (EncoderFallbackException) { throw new FormatException("共享系统前缀包含无效 Unicode。"); }
    }

    public static InputPreview ParseEditor(string text)
    {
        ValidatePrompt(text, 1);
        return new InputPreview(new[] { text }, $"1 条 · {StrictUtf8.GetByteCount(text):N0} 字节 · 保留全部换行");
    }

    public static InputPreview ParseText(string text, bool jsonLines = false)
    {
        if (StrictUtf8.GetByteCount(text) > MaxBytes) throw new FormatException("输入超过 4 MiB，请拆分文件。");
        var records = new List<string>();
        using var reader = new StringReader(text);
        string? line;
        int lineNumber = 0;
        while ((line = reader.ReadLine()) is not null)
        {
            lineNumber++;
            if (lineNumber == 1) line = line.TrimStart('\uFEFF');
            if (string.IsNullOrWhiteSpace(line)) throw new FormatException($"第 {lineNumber} 行为空；每行必须是一条非空输入。");
            string prompt = line;
            if (jsonLines)
            {
                try
                {
                    using var doc = JsonDocument.Parse(line, new JsonDocumentOptions { MaxDepth = 8 });
                    if (doc.RootElement.ValueKind == JsonValueKind.String) prompt = doc.RootElement.GetString()!;
                    else if (doc.RootElement.ValueKind == JsonValueKind.Object)
                    {
                        var names = doc.RootElement.EnumerateObject().Select(p => p.Name).ToArray();
                        if (names.Length != 1 || names[0] != "prompt" || doc.RootElement.GetProperty("prompt").ValueKind != JsonValueKind.String)
                            throw new FormatException($"第 {lineNumber} 行：JSONL 必须是字符串或仅含 prompt 字符串的对象，不会忽略其他字段。");
                        prompt = doc.RootElement.GetProperty("prompt").GetString()!;
                    }
                    else throw new FormatException($"第 {lineNumber} 行：JSONL 记录必须是字符串或 prompt 对象。");
                }
                catch (JsonException ex) { throw new FormatException($"第 {lineNumber} 行，第 {(ex.BytePositionInLine ?? 0) + 1} 字节：JSON 格式错误。"); }
                catch (InvalidOperationException) { throw new FormatException($"第 {lineNumber} 行：JSON 字符串包含无效 Unicode。"); }
            }
            ValidatePrompt(prompt, lineNumber);
            records.Add(prompt);
            if (records.Count > MaxRecords) throw new FormatException($"第 {lineNumber} 行：超过 {MaxRecords:N0} 条记录；没有截断或导入部分内容。");
        }
        if (records.Count == 0) throw new FormatException("请输入内容或导入 UTF-8 TXT / JSONL 文件。");
        return new InputPreview(records, $"{records.Count:N0} 条 · {StrictUtf8.GetByteCount(text):N0} 字节 · 全部记录有效");
    }

    private static void ValidatePrompt(string prompt, int line)
    {
        if (string.IsNullOrWhiteSpace(prompt)) throw new FormatException($"第 {line} 行：内容不能为空。");
        try
        {
            if (StrictUtf8.GetByteCount(prompt) > MaxPromptBytes) throw new FormatException($"第 {line} 行：单条输入超过 64 KiB UTF-8。");
        }
        catch (EncoderFallbackException) { throw new FormatException($"第 {line} 行：包含无效 Unicode 字符。"); }
    }

    public static async Task<(string Text, bool JsonLines)> ReadFileAsync(string path)
    {
        var info = new FileInfo(path);
        if (info.Length > MaxBytes) throw new FormatException("文件超过 4 MiB，未读取或截断。");
        byte[] bytes = await File.ReadAllBytesAsync(path);
        if (bytes.Length > MaxBytes) throw new FormatException("文件超过 4 MiB，未导入。");
        try
        {
            string text = StrictUtf8.GetString(bytes).TrimStart('\uFEFF');
            bool json = string.Equals(Path.GetExtension(path), ".jsonl", StringComparison.OrdinalIgnoreCase);
            ParseText(text, json);
            return (text, json);
        }
        catch (DecoderFallbackException ex) { throw new FormatException($"文件不是有效 UTF-8；错误字节位置 {ex.Index + 1}。"); }
    }
}
