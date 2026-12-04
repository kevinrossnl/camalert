// CamAlert - show IP cameras on your TV.
// Copyright (C) 2026 CamAlert developers. Licensed under the GNU GPL v2 (see LICENSE).
using System.Text.Json.Nodes;

namespace CamAlert.Desktop.Core;

/// <summary>
/// The app's texts: English in the code, translations from Assets/i18n.json ({lang: {English: translation}}),
/// generated from the master catalogue (core/i18n, <c>python3 tools/i18n/i18n.py build</c>).
/// </summary>
public sealed class Texts
{
    public static readonly string[] Languages = ["en", "nl", "de", "fr", "it", "pl"];
    private readonly Dictionary<string, Dictionary<string, string>> _all;

    public Texts(Dictionary<string, Dictionary<string, string>> all) => _all = all;

    public static Texts Parse(string json)
    {
        var all = new Dictionary<string, Dictionary<string, string>>();
        if (JsonNode.Parse(json) is JsonObject root)
        {
            foreach (var (lang, node) in root)
            {
                var map = new Dictionary<string, string>();
                if (node is JsonObject o)
                {
                    foreach (var (k, v) in o)
                    {
                        if (v is JsonValue jv && jv.TryGetValue(out string? s) && !string.IsNullOrEmpty(s)) map[k] = s;
                    }
                }
                all[lang] = map;
            }
        }
        return new Texts(all);
    }

    /// <summary>The language of the texts: the setting, else Windows' display language, else English.</summary>
    public static string Language(string? setting, string? systemTwoLetter)
    {
        if (!string.IsNullOrEmpty(setting) && setting != "system" && Languages.Contains(setting)) return setting;
        var sys = (systemTwoLetter ?? "").ToLowerInvariant();
        return Languages.Contains(sys) ? sys : "en";
    }

    /// <summary>A translator for one language; English (the msgid) when a text has no translation.</summary>
    public Func<string, string> For(string lang)
    {
        var map = _all.TryGetValue(lang, out var m) ? m : new Dictionary<string, string>();
        return msgid => map.TryGetValue(msgid, out var t) ? t : msgid;
    }

    /// <summary>Fills {name} placeholders.</summary>
    public static string Fill(string text, params (string Key, string Value)[] values)
    {
        foreach (var (k, v) in values) text = text.Replace("{" + k + "}", v);
        return text;
    }
}
