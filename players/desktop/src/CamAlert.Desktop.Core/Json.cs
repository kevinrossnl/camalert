// CamAlert - show IP cameras on your TV.
// Copyright (C) 2026 CamAlert developers. Licensed under the GNU GPL v2 (see LICENSE).
using System.Text.Json.Nodes;

namespace CamAlert.Desktop.Core;

/// <summary>Forgiving readers for JSON from files and from the network: a missing or wrong member gives the default.</summary>
public static class Json
{
    public static string Str(JsonNode? node, string key)
    {
        if (node is JsonObject o && o[key] is JsonValue v && v.TryGetValue(out string? s)) return s ?? "";
        return "";
    }

    public static bool Bool(JsonNode? node, string key)
        => node is JsonObject o && o[key] is JsonValue v && v.TryGetValue(out bool b) && b;

    public static double Num(JsonNode? node, string key, double fallback = 0)
        => node is JsonObject o && o[key] is JsonValue v && v.TryGetValue(out double d) ? d : fallback;

    public static IReadOnlyList<string> Strings(JsonNode? node, string key)
    {
        var list = new List<string>();
        if (node is JsonObject o && o[key] is JsonArray a)
        {
            foreach (var x in a)
            {
                if (x is JsonValue v && v.TryGetValue(out string? s) && s is not null) list.Add(s);
            }
        }
        return list;
    }
}
