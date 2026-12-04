// CamAlert - show IP cameras on your TV.
// Copyright (C) 2026 CamAlert developers. Licensed under the GNU GPL v2 (see LICENSE).
using System.Reflection;
using System.Text.Json.Nodes;

namespace CamAlert.Desktop.Core;

/// <summary>
/// Rules, choices, sizes and colours of the Python core, generated into core.json (embedded) by
/// <c>python3 tools/build_desktop.py update</c>: never typed in twice.
/// </summary>
public sealed class CoreData
{
    private static CoreData? _instance;

    public static CoreData Instance => _instance ??= Load();

    public JsonObject Raw { get; }
    public string Version { get; }
    public Dictionary<string, (int W, int H)> Sizes { get; } = new();
    public Dictionary<string, (int Bar, int Font)> TitleSizes { get; } = new();
    public Dictionary<string, double> TextSizes { get; } = new();
    public Dictionary<string, string> PriorityColours { get; } = new();
    public Dictionary<string, string> PriorityMarks { get; } = new();
    public Dictionary<string, string> LanguageNames { get; } = new();
    public List<string> Priorities { get; } = new();
    public int FlashMs { get; }
    public int ApiVersion { get; }
    public string MinHaVersion { get; }
    public int MinSeconds { get; }
    public int MaxSeconds { get; }
    public int HoldSeconds { get; }
    public int MosaicSeconds { get; }
    public List<string> Modes { get; } = new();
    public List<string> Capabilities { get; } = new();

    public CoreData(JsonObject raw)
    {
        Raw = raw;
        Version = (string?)raw["version"] ?? "0.0.0";
        FlashMs = (int?)raw["flashMs"] ?? 500;
        ApiVersion = (int?)raw["apiVersion"] ?? 1;
        MinHaVersion = (string?)raw["minHaVersion"] ?? "";
        MinSeconds = (int?)raw["minSeconds"] ?? 5;
        MaxSeconds = (int?)raw["maxSeconds"] ?? 300;
        HoldSeconds = (int?)raw["holdSeconds"] ?? 600;
        MosaicSeconds = (int?)raw["mosaicSeconds"] ?? 60;
        foreach (var v in raw["modes"]!.AsArray()) Modes.Add((string)v!);
        foreach (var v in raw["capabilities"]!.AsArray()) Capabilities.Add((string)v!);
        foreach (var (k, v) in raw["sizes"]!.AsObject()) Sizes[k] = ((int)v![0]!, (int)v[1]!);
        foreach (var (k, v) in raw["titleSizes"]!.AsObject()) TitleSizes[k] = ((int)v![0]!, (int)v[1]!);
        foreach (var (k, v) in raw["textSizes"]!.AsObject()) TextSizes[k] = (double)v!;
        foreach (var (k, v) in raw["priorityColours"]!.AsObject()) PriorityColours[k] = (string)v!;
        foreach (var (k, v) in raw["priorityMarks"]!.AsObject()) PriorityMarks[k] = (string)v!;
        foreach (var (k, v) in raw["languageNames"]!.AsObject()) LanguageNames[k] = (string)v!;
        foreach (var v in raw["priorities"]!.AsArray()) Priorities.Add((string)v!);
    }

    /// <summary>The schema of a setting: {default, choices?, min?, max?}.</summary>
    public JsonObject? Setting(string id) => Raw["settings"]?[id] as JsonObject;

    public IEnumerable<string> SettingIds => Raw["settings"]!.AsObject().Select(kv => kv.Key);

    public IReadOnlyList<string> Choices(string id)
        => Setting(id)?["choices"] is JsonArray a ? a.Select(x => (string)x!).ToList() : [];

    private static CoreData Load()
    {
        using var s = Assembly.GetExecutingAssembly().GetManifestResourceStream("CamAlert.Desktop.Core.core.json")
            ?? throw new InvalidOperationException("core.json missing");
        return new CoreData((JsonObject)JsonNode.Parse(s)!);
    }
}
