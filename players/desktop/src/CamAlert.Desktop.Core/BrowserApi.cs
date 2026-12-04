// CamAlert - show IP cameras on your TV.
// Copyright (C) 2026 CamAlert developers. Licensed under the GNU GPL v2 (see LICENSE).
using System.Net;
using System.Text.Json.Nodes;
using System.Text.RegularExpressions;

namespace CamAlert.Desktop.Core;

/// <summary>What the API needs of a player.</summary>
public interface IApiPlayer
{
    PlayerStore Store { get; }
    Controller Controller { get; }
    (string Id, string Name) Node();
    bool Configured();
    bool Mqtt { get; }

    /// <summary>What Home Assistant names a new player after (#137): "Desktop app (Windows)".</summary>
    string Browser { get; }

    Task<JsonArray> Cameras();
    IReadOnlyList<string> LogTail(int n);
    void Log(string message, bool error = false);
}

/// <summary>An answer: HTTP-like status code and JSON body.</summary>
public sealed record ApiAnswer(int Code, JsonObject Body);

/// <summary>
/// The CamAlert API of the desktop player over the Home Assistant WebSocket (as a browser player): the same actions,
/// parameters, errors and answers as players/web/core/api.js (and so core/camalert_core/api.py for this subset).
/// Handle() never throws.
/// </summary>
public static partial class BrowserApi
{
    public const string Platform = "browser"; // what Home Assistant knows for this protocol (custom_components browser.py)
    private static readonly string[] True = ["1", "true", "on", "yes"];
    private static readonly string[] False = ["0", "false", "off", "no"];
    private static readonly (byte[] Net, int Bits)[] Lan =
    [
        ([10, 0, 0, 0], 8), ([172, 16, 0, 0], 12), ([192, 168, 0, 0], 16), ([100, 64, 0, 0], 10),
        ([127, 0, 0, 0], 8), ([169, 254, 0, 0], 16),
    ];
    private static readonly string[] LocalSuffixes = [".local", ".lan", ".home", ".home.arpa", ".internal"];

    [GeneratedRegex("^[A-Za-z0-9_.-]+$")]
    private static partial Regex NamePattern();

    public sealed class Invalid(string message) : Exception(message);

    public static string? CamerasParam(string? value, bool many = true)
    {
        if (value is null || value.Trim().Length == 0) return null;
        var names = Regex.Split(value.Trim(), @"[,\s]+").Where(x => x.Length > 0).ToList();
        if (names.Count == 0 || names.Any(n => !NamePattern().IsMatch(n)) || (!many && names.Count > 1))
            throw new Invalid("invalid camera name");
        return string.Join(",", names);
    }

    public static string? ChoiceParam(Dictionary<string, string> args, string key, IReadOnlyList<string> allowed)
    {
        if (!args.TryGetValue(key, out var v) || v.Length == 0) return null;
        if (!allowed.Contains(v)) throw new Invalid($"invalid {key}");
        return v;
    }

    public static bool BoolParam(string value, string name = "on")
    {
        var t = value.Trim().ToLowerInvariant();
        if (True.Contains(t)) return true;
        if (False.Contains(t)) return false;
        throw new Invalid($"{name} must be 1 or 0");
    }

    public static int ClampSeconds(string value, int dflt = 30)
    {
        var d = CoreData.Instance;
        if (!Regex.IsMatch(value, @"^\s*[+-]?\d+\s*$") || !long.TryParse(value.Trim(), out var s)) return dflt;
        return (int)Math.Max(d.MinSeconds, Math.Min(d.MaxSeconds, s));
    }

    public static bool HasSeconds(string? value) => value is not null && value.Trim().Length > 0;

    public static int ShowSeconds(string value, int dflt = 30)
        => value.Trim() == "0" ? CoreData.Instance.HoldSeconds : ClampSeconds(value, dflt);

    /// <summary>True for an address in the local network: private IPv4/IPv6, or a local host name.</summary>
    public static bool LocalHost(string? host)
    {
        var h = (host ?? "").ToLowerInvariant().Trim('[', ']');
        if (h.Length == 0) return false;
        var m = Regex.Match(h, @"^(\d{1,3})\.(\d{1,3})\.(\d{1,3})\.(\d{1,3})$");
        if (m.Success)
        {
            var p = m.Groups.Values.Skip(1).Select(g => int.Parse(g.Value)).ToArray();
            if (p.Any(x => x > 255)) return false;
            var a = (uint)(p[0] << 24 | p[1] << 16 | p[2] << 8 | p[3]);
            return Lan.Any(l =>
            {
                var n = (uint)(l.Net[0] << 24 | l.Net[1] << 16 | l.Net[2] << 8 | l.Net[3]);
                var mask = l.Bits == 0 ? 0u : 0xffffffffu << (32 - l.Bits);
                return (a & mask) == (n & mask);
            });
        }
        if (h.Contains(':')) return h == "::1" || Regex.IsMatch(h, "^fe[89ab]") || Regex.IsMatch(h, "^f[cd]");
        if (!h.Contains('.')) return Regex.IsMatch(h, "^[a-z0-9-]+$");
        return LocalSuffixes.Any(h.EndsWith);
    }

    /// <summary>The go2rtc address normalised ("http://host:1984", no path), or null.</summary>
    public static string? NormalizeServer(string? text)
    {
        var s = (text ?? "").Trim();
        if (s.Length == 0) return null;
        if (!Regex.IsMatch(s, "^[a-z]+://", RegexOptions.IgnoreCase)) s = "http://" + s;
        if (!Uri.TryCreate(s, UriKind.Absolute, out var u)) return null;
        if (u.Scheme is not ("http" or "https") || u.Host.Length == 0 || u.UserInfo.Length > 0) return null;
        var port = u.IsDefaultPort ? "" : ":" + u.Port;
        var host = u.HostNameType == UriHostNameType.IPv6 ? "[" + u.IdnHost.Trim('[', ']') + "]" : u.IdnHost;
        return $"{u.Scheme}://{host}{port}";
    }

    /// <summary>Why a setup request is refused, or null (#122).</summary>
    public static string? SetupRefused(string? server, bool configured)
    {
        var s = NormalizeServer(server);
        if (s is null) return "invalid server";
        if (configured && !LocalHost(new Uri(s).Host)) return "already set up";
        return null;
    }

    private static ApiAnswer Answer(int code, JsonObject body) => new(code, body);

    /// <summary>Handles one request; params as Home Assistant sends them (strings, numbers or booleans).</summary>
    public static async Task<ApiAnswer> Handle(IApiPlayer player, string action, JsonObject? parameters)
    {
        var a = new Dictionary<string, string>();
        foreach (var (k, v) in parameters ?? [])
        {
            if (v is null) continue;
            a[k] = v is JsonValue jv && jv.TryGetValue(out string? s) ? s! : v is JsonValue b && b.TryGetValue(out bool bb)
                ? (bb ? "true" : "false") : v.ToJsonString();
        }
        var source = "ha";
        var d = CoreData.Instance;
        try
        {
            if (a.TryGetValue("test", out var test))
            {
                if (BoolParam(test, "test")) source = "test";
                a.Remove("test");
            }
            var s = player.Store;
            var ctl = player.Controller;
            switch (action)
            {
                case "status":
                {
                    var (id, name) = player.Node();
                    var body = ctl.Status();
                    body["result"] = true;
                    body["version"] = d.Version;
                    body["id"] = id;
                    body["name"] = name;
                    body["platform"] = Platform;
                    body["api_version"] = d.ApiVersion;
                    body["capabilities"] = new JsonArray(d.Capabilities.Select(x => (JsonNode)x).ToArray());
                    body["min_ha_version"] = d.MinHaVersion;
                    body["configured"] = player.Configured();
                    body["position"] = s.Str("position");
                    body["size"] = s.Str("size");
                    body["dnd"] = s.Bool("dnd");
                    body["mqtt"] = player.Mqtt;
                    body["browser"] = player.Browser;
                    return Answer(200, body);
                }
                case "show":
                case "camalert":
                {
                    var cam = CamerasParam(a.GetValueOrDefault("cam"));
                    var mode = ChoiceParam(a, "mode", [.. d.Modes, "strip"]);
                    var priority = ChoiceParam(a, "priority", d.Priorities);
                    int? sec = HasSeconds(a.GetValueOrDefault("sec")) ? ShowSeconds(a["sec"], s.Int("duration", 30)) : null;
                    var label = a.GetValueOrDefault("label") is { Length: > 0 } l ? l : null;
                    var res = ctl.Show(cam, sec, mode, priority, source, label);
                    player.Log($"request from {source}: camera={cam ?? NonEmpty(s.Str("camera"))} priority={priority ?? "normal"} "
                               + $"mode={mode ?? "photo"} -> {res}");
                    return Answer(200, new JsonObject
                    {
                        ["result"] = res is "show" or "extend", ["action"] = res, ["cam"] = cam ?? s.Str("camera"),
                    });
                }
                case "hide":
                    ctl.Hide();
                    return Answer(200, new JsonObject { ["result"] = true, ["action"] = "hide" });
                case "mosaic":
                {
                    var cam = CamerasParam(a.GetValueOrDefault("cam"));
                    var sec = a.GetValueOrDefault("sec") is { Length: > 0 } sv ? ClampSeconds(sv, d.MosaicSeconds) : d.MosaicSeconds;
                    var res = ctl.Mosaic(cam, sec);
                    player.Log($"mosaic from {source}: cameras={cam ?? "-"} -> {res}");
                    return Answer(200, new JsonObject { ["result"] = res == "show", ["action"] = res });
                }
                case "dnd":
                {
                    var dnd = s.Bool("dnd");
                    if (a.TryGetValue("on", out var on))
                    {
                        dnd = BoolParam(on);
                        s.Set(new JsonObject { ["dnd"] = dnd });
                    }
                    return Answer(200, new JsonObject { ["result"] = true, ["action"] = "dnd", ["dnd"] = dnd });
                }
                case "settings":
                {
                    var changes = new JsonObject();
                    foreach (var key in new[] { "position", "size" })
                    {
                        var v = ChoiceParam(a, key, d.Choices(key));
                        if (v is not null && v != s.Str(key)) changes[key] = v;
                    }
                    if (changes.Count > 0)
                    {
                        s.Set(changes);
                        player.Log($"settings from {source}: {string.Join(" ", changes.Select(kv => $"{kv.Key}={kv.Value}"))}");
                    }
                    return Answer(200, new JsonObject { ["result"] = true, ["position"] = s.Str("position"), ["size"] = s.Str("size") });
                }
                case "setup":
                {
                    var why = SetupRefused(a.GetValueOrDefault("server"), player.Configured());
                    if (why == "already set up") return Answer(409, new JsonObject { ["result"] = false, ["error"] = why });
                    if (why is not null) throw new Invalid(why);
                    var camera = CamerasParam(a.GetValueOrDefault("camera"), false);
                    var values = new JsonObject { ["server"] = NormalizeServer(a["server"]) };
                    if (camera is not null) values["camera"] = camera;
                    s.Set(values);
                    player.Log("settings received from Home Assistant");
                    ctl.Notice("settings_received");
                    return Answer(200, new JsonObject { ["result"] = true });
                }
                case "cameras":
                    try
                    {
                        return Answer(200, new JsonObject { ["result"] = true, ["cameras"] = await player.Cameras() });
                    }
                    catch (Exception e) when (e is not Invalid)
                    {
                        player.Log($"camera list failed: {e.Message}", true);
                        return Answer(200, new JsonObject { ["result"] = false, ["error"] = "camera source not reachable" });
                    }
                case "events":
                    return Answer(200, new JsonObject
                    {
                        ["result"] = true, ["events"] = new JsonArray(ctl.Events.Select(e => (JsonNode)e.DeepClone()).ToArray()),
                    });
                case "log":
                {
                    var lines = a.GetValueOrDefault("lines") is { } ls && Regex.IsMatch(ls, @"^\d+$")
                        ? (int)Math.Min(long.Parse(ls), 2000) : 200;
                    return Answer(200, new JsonObject
                    {
                        ["result"] = true, ["lines"] = new JsonArray(player.LogTail(lines).Select(x => (JsonNode)x).ToArray()),
                    });
                }
                default:
                    return Answer(404, new JsonObject { ["result"] = false, ["error"] = "unknown action" });
            }
        }
        catch (Invalid e)
        {
            return Answer(400, new JsonObject { ["result"] = false, ["error"] = e.Message });
        }
        catch (Exception e)
        {
            player.Log($"request failed: {e.Message}", true);
            return Answer(500, new JsonObject { ["result"] = false, ["error"] = "internal error" });
        }
    }

    private static string NonEmpty(string s) => s.Length > 0 ? s : "-";
}
