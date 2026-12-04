// CamAlert - show IP cameras on your TV.
// Copyright (C) 2026 CamAlert developers. Licensed under the GNU GPL v2 (see LICENSE).
using System.Security.Cryptography;
using System.Text.Json.Nodes;
using System.Text.RegularExpressions;

namespace CamAlert.Desktop.Core;

/// <summary>
/// The settings of the player (the schema's settings of core.json, the same ids as every player) with its id and
/// name, as the browser player's store (players/web/core/store.js). Never a secret in here.
/// </summary>
public sealed partial class PlayerStore
{
    private readonly Action<JsonObject> _save;
    private JsonObject _values;

    /// <param name="raw">the stored {id, name, settings}, or null</param>
    /// <param name="save">writes {id, name, settings}</param>
    /// <param name="idPrefix">prefix of a new id (Home Assistant accepts [a-z0-9]{6,32})</param>
    public PlayerStore(JsonObject? raw, Action<JsonObject> save, string idPrefix = "pc")
    {
        _save = save;
        var id = Json.Str(raw, "id");
        Id = IdPattern().IsMatch(id) ? id : idPrefix + Convert.ToHexString(RandomNumberGenerator.GetBytes(6)).ToLowerInvariant();
        Name = Json.Str(raw, "name").Trim();
        _values = Defaults();
        foreach (var (k, v) in Clean(raw?["settings"] as JsonObject)) _values[k] = v?.DeepClone();
        if (id != Id) Save();
    }

    [GeneratedRegex("^[a-z0-9]{6,32}$")]
    private static partial Regex IdPattern();

    public string Id { get; }
    public string Name { get; private set; }

    /// <summary>Called with the keys that changed.</summary>
    public event Action<IReadOnlyList<string>>? Changed;

    public static JsonObject Defaults()
    {
        var d = CoreData.Instance;
        var o = new JsonObject();
        foreach (var id in d.SettingIds) o[id] = d.Setting(id)!["default"]?.DeepClone();
        return o;
    }

    /// <summary>Values coerced to the schema: unknown keys dropped, choices checked, numbers clamped (store.js clean).</summary>
    public static JsonObject Clean(JsonObject? values)
    {
        var o = new JsonObject();
        if (values is null) return o;
        foreach (var (k, v) in values)
        {
            var spec = CoreData.Instance.Setting(k);
            if (spec is null) continue;
            var def = spec["default"];
            if (spec["choices"] is JsonArray choices)
            {
                var s = Text(v);
                if (s is not null && choices.Any(c => (string?)c == s)) o[k] = s;
            }
            else if (def is JsonValue dv && dv.TryGetValue(out bool _))
            {
                o[k] = v is JsonValue bv && ((bv.TryGetValue(out bool b) && b) || (bv.TryGetValue(out int i) && i == 1)
                                             || Text(v) is "true" or "1");
            }
            else if (def is JsonValue nv && nv.TryGetValue(out double _))
            {
                if (ParseInt(v) is int n)
                {
                    var min = spec["min"] is JsonValue mi && mi.TryGetValue(out int a) ? a : n;
                    var max = spec["max"] is JsonValue ma && ma.TryGetValue(out int b2) ? b2 : n;
                    o[k] = Math.Max(min, Math.Min(max, n));
                }
            }
            else
            {
                o[k] = (Text(v) ?? (v is null ? "" : v.ToJsonString())).Trim();
            }
        }
        return o;
    }

    private static string? Text(JsonNode? v) => v is JsonValue jv && jv.TryGetValue(out string? s) ? s : null;

    /// <summary>parseInt of JavaScript: leading digits of a text, or a number.</summary>
    private static int? ParseInt(JsonNode? v)
    {
        if (v is JsonValue jv)
        {
            if (jv.TryGetValue(out double d) && double.IsFinite(d)) return (int)Math.Truncate(d);
            if (jv.TryGetValue(out string? s) && s is not null)
            {
                var m = Regex.Match(s, @"^\s*([+-]?\d+)");
                if (m.Success && int.TryParse(m.Groups[1].Value, out var n)) return n;
            }
        }
        return null;
    }

    public JsonObject Settings() => (JsonObject)_values.DeepClone();

    public string Str(string key) => Json.Str(_values, key);

    public int Int(string key, int fallback = 0) => (int)Json.Num(_values, key, fallback);

    public bool Bool(string key) => Json.Bool(_values, key);

    /// <summary>Changes settings; returns the keys that changed.</summary>
    public IReadOnlyList<string> Set(JsonObject values)
    {
        var c = Clean(values);
        var changed = c.Where(kv => kv.Value?.ToJsonString() != _values[kv.Key]?.ToJsonString()).Select(kv => kv.Key).ToList();
        if (changed.Count == 0) return changed;
        foreach (var k in changed) _values[k] = c[k]?.DeepClone();
        Save();
        Changed?.Invoke(changed);
        return changed;
    }

    public void SetName(string name)
    {
        var n = (name ?? "").Trim();
        Name = n.Length > 64 ? n[..64] : n;
        Save();
        Changed?.Invoke(["name"]);
    }

    private void Save() => _save(new JsonObject { ["id"] = Id, ["name"] = Name, ["settings"] = _values.DeepClone() });
}
