using System.Reflection;
using System.Text.RegularExpressions;
using System.Windows;
using System.Windows.Controls;
using System.Xml.Linq;
using RouteCache.Desktop.Controls;
using RouteCache.Desktop.ViewModels;

namespace RouteCache.Desktop.Services;

/// <summary>Inspects XAML and dependency-property metadata only; never creates a window or control.</summary>
public static class XamlBindingChecks
{
    public static IReadOnlyList<string> Inspect(XDocument document)
    {
        var errors = new List<string>();
        var nodes = document.Root?.DescendantsAndSelf().ToArray() ?? [];
        XNamespace x = "http://schemas.microsoft.com/winfx/2006/xaml";
        var names = nodes.Where(n => n.Attribute(x + "Name") is not null)
            .ToDictionary(n => n.Attribute(x + "Name")!.Value, n => ResolveType(n.Name.LocalName), StringComparer.Ordinal);
        foreach (var node in nodes)
        {
            Type? targetType = ResolveType(node.Name.LocalName);
            if (targetType is null) continue;
            foreach (var attribute in node.Attributes())
            {
                var binding = Regex.Match(attribute.Value, @"^\{Binding\s+(?<path>[A-Za-z_][A-Za-z0-9_.]*)");
                if (!binding.Success) continue;
                string value = attribute.Value;
                if (Regex.IsMatch(value, @"\bMode\s*=\s*(OneWay|OneTime)\b")) continue;
                bool explicitWrite = Regex.IsMatch(value, @"\bMode\s*=\s*(TwoWay|OneWayToSource)\b");
                bool defaultWrite = false;
                if (targetType.GetField(attribute.Name.LocalName + "Property", BindingFlags.Public | BindingFlags.Static | BindingFlags.FlattenHierarchy)?.GetValue(null) is DependencyProperty dp)
                    defaultWrite = dp.GetMetadata(targetType) is FrameworkPropertyMetadata metadata && metadata.BindsTwoWayByDefault;
                if (!explicitWrite && !defaultWrite) continue;
                Type sourceType = typeof(MainViewModel);
                var element = Regex.Match(value, @"\bElementName\s*=\s*(?<name>[A-Za-z_][A-Za-z0-9_]*)");
                if (element.Success)
                {
                    if (!names.TryGetValue(element.Groups["name"].Value, out var namedType) || namedType is null)
                    { errors.Add("unresolved_element:" + element.Groups["name"].Value); continue; }
                    sourceType = namedType;
                }
                string path = binding.Groups["path"].Value;
                var segments = path.Split('.');
                for (int i = 0; i < segments.Length; i++)
                {
                    PropertyInfo? property = sourceType.GetProperty(segments[i], BindingFlags.Public | BindingFlags.Instance);
                    if (property is null) { errors.Add("unresolved_source:" + path); break; }
                    if (i == segments.Length - 1 && property.SetMethod?.IsPublic != true)
                        errors.Add("readonly_write:" + node.Name.LocalName + "." + attribute.Name.LocalName + "->" + path);
                    sourceType = property.PropertyType;
                }
            }
        }
        return errors;
    }
    public static IReadOnlyList<string> InspectEmbeddedWindow()
    {
        using var source = Assembly.GetExecutingAssembly().GetManifestResourceStream("RouteCache.Desktop.Validation.MainWindow.xaml") ?? throw new InvalidOperationException("Embedded binding contract missing.");
        return Inspect(XDocument.Load(source));
    }
    private static Type? ResolveType(string name) => name switch
    {
        "Window" => typeof(Window), "NativeLineChart" => typeof(NativeLineChart),
        _ => typeof(Control).Assembly.GetType("System.Windows.Controls." + name)
    };
}
