// CamAlert - show IP cameras on your TV.
// Copyright (C) 2026 CamAlert developers. Licensed under the GNU GPL v2 (see LICENSE).
using System.Text;
using System.Text.Json;
using System.Text.Json.Nodes;
using System.Text.RegularExpressions;

namespace CamAlert.Desktop.Core;

/// <summary>
/// Report a problem (#132) and the diagnostics text, a port of players/web/core/report.js (= camalert_core.report):
/// status, settings without secrets and the last log lines, scrubbed of passwords, tokens, e-mail addresses, public IP
/// addresses and non-local host names, plus a pre-filled GitHub issue link. Checked against the JS reference.
/// </summary>
public static class Report
{
    private static JsonObject R => (JsonObject)CoreData.Instance.Raw["report"]!;
    private static readonly Regex Email = new(@"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b");
    private static readonly Regex Ipv4 = new(@"(?<![\d.])(\d{1,3}(?:\.\d{1,3}){3})(?![\d.])");
    private static readonly Regex UrlHost = new(@"(\b[a-z][a-z0-9+.-]*://(?:\*\*\*(?::\*\*\*)?@)?)(\[[0-9a-f:]+\]|[^/\s:?#\][]+)", RegexOptions.IgnoreCase);
    private static readonly Regex Webhook = new(@"(/api/webhook/)[A-Za-z0-9_-]+", RegexOptions.IgnoreCase);
    private static readonly Regex Error = new(@"\b(error|failed|traceback|exception)\b", RegexOptions.IgnoreCase);
    private static readonly (Regex, string)[] Redactions =
    [
        (new Regex(@"(\b[a-z][a-z0-9+.-]*://)[^/\s:@]*:[^/\s@]*@", RegexOptions.IgnoreCase), "$1***:***@"),
        (new Regex(@"(\b[a-z][a-z0-9+.-]*://)[^/\s:@]+@", RegexOptions.IgnoreCase), "$1***@"),
        (new Regex(@"([?&](?:token|pwd|pass|password|passwd|usr|user|key|apikey|api_key|access_token|auth|secret)=)[^&\s""']*", RegexOptions.IgnoreCase), "$1***"),
        (new Regex(@"(\bauthorization\s*[:=]\s*)(?:bearer\s+|basic\s+)?[^\s,;""']+", RegexOptions.IgnoreCase), "$1***"),
        (new Regex(@"(""(?:token|password|pwd|access_token|api_key|secret)""\s*:\s*"")[^""]*("")", RegexOptions.IgnoreCase), "$1***$2"),
        (new Regex(@"(<(?:\w+:)?(?:Password|Nonce|Username)[^>]*>)[^<]*", RegexOptions.IgnoreCase), "$1***"),
        (new Regex(@"\b((?:password|passwd|token|pwd|secret)\s*[=:]\s*)[^\s&,;|""']+", RegexOptions.IgnoreCase), "$1***"),
    ];

    public static bool LanAddress(string? text)
    {
        var h = (text ?? "").ToLowerInvariant();
        var m = Regex.Match(h, @"^(\d{1,3})\.(\d{1,3})\.(\d{1,3})\.(\d{1,3})$");
        if (m.Success)
        {
            var p = m.Groups.Values.Skip(1).Select(g => int.Parse(g.Value)).ToArray();
            if (p.Any(x => x > 255)) return false;
            var (a, b) = (p[0], p[1]);
            return a == 10 || a == 127 || (a == 172 && b >= 16 && b <= 31) || (a == 192 && b == 168)
                || (a == 169 && b == 254) || (a == 100 && b >= 64 && b <= 127);
        }
        if (h.Contains(':')) return h == "::1" || Regex.IsMatch(h, "^f[cd][0-9a-f]{2}:") || Regex.IsMatch(h, "^fe[89ab][0-9a-f]:");
        return false;
    }

    private static bool HostOk(string host)
    {
        var h = host.Trim('[', ']').ToLowerInvariant();
        if (LanAddress(h)) return true;
        if (h.Contains(':')) return false;
        if (!h.Contains('.')) return true;
        return R["local_suffixes"]!.AsArray().Any(s => h.EndsWith((string)s!, StringComparison.Ordinal));
    }

    public static string Redact(string? text)
    {
        var t = text ?? "";
        foreach (var (rx, rep) in Redactions) t = rx.Replace(t, rep);
        return t;
    }

    public static string Scrub(string? text)
    {
        var t = Redact(text);
        t = Webhook.Replace(t, "$1***");
        t = Email.Replace(t, "<e-mail>");
        t = UrlHost.Replace(t, m => m.Groups[1].Value + (HostOk(m.Groups[2].Value) ? m.Groups[2].Value : "<host>"));
        return Ipv4.Replace(t, m =>
        {
            var ip = m.Groups[1].Value;
            return ip.Split('.').Any(p => int.Parse(p) > 255) ? ip : LanAddress(ip) ? ip : "<public-ip>";
        });
    }

    private static JsonNode? ScrubValue(JsonNode? v) => v switch
    {
        JsonValue jv when jv.TryGetValue(out string? s) => Scrub(s),
        JsonArray a => new JsonArray(a.Select(ScrubValue).ToArray()),
        JsonObject o => new JsonObject(o.Select(kv => new KeyValuePair<string, JsonNode?>(kv.Key, ScrubValue(kv.Value)))),
        _ => v?.DeepClone(),
    };

    public static JsonObject SettingsPart(JsonObject settings)
    {
        var secret = R["secret_ids"]!.AsArray().Select(x => (string)x!).ToHashSet();
        var o = new JsonObject();
        foreach (var k in settings.Select(kv => kv.Key).OrderBy(k => k, StringComparer.Ordinal))
        {
            if (!secret.Contains(k)) o[k] = ScrubValue(settings[k]);
        }
        return o;
    }

    private static string ShortId(string id)
    {
        var runes = id.EnumerateRunes().Select(r => r.ToString()).ToList();
        return runes.Count > 6 ? string.Concat(runes.Take(4)) + "…" : id;
    }

    public static JsonObject Build(JsonObject status, JsonObject settings, IEnumerable<string> log, JsonObject extra, double now)
    {
        var dropped = R["status_dropped"]!.AsArray().Select(x => (string)x!).ToHashSet();
        var st = new JsonObject();
        foreach (var (k, v) in status)
        {
            if (!dropped.Contains(k) && k != "result") st[k] = v?.DeepClone();
        }
        if (st.ContainsKey("id")) st["id"] = ShortId(st["id"] is JsonValue iv && iv.TryGetValue(out string? s) ? s : st["id"]?.ToJsonString() ?? "");
        var logLines = (int)R["log_lines"]!;
        var lines = log.Select(Scrub).ToList();
        lines = lines.Skip(Math.Max(0, lines.Count - logLines)).ToList();
        var errors = lines.Where(x => Error.IsMatch(x)).ToList();
        var errorLines = (int)R["error_lines"]!;
        errors = errors.Skip(Math.Max(0, errors.Count - errorLines)).ToList();
        return new JsonObject
        {
            ["report"] = R["version"]!.DeepClone(),
            ["created"] = DateTimeOffset.FromUnixTimeSeconds((long)Math.Floor(now)).UtcDateTime.ToString("yyyy-MM-dd'T'HH:mm:ss'Z'"),
            ["camalert"] = status["version"]?.DeepClone() ?? "",
            ["platform"] = status["platform"]?.DeepClone() ?? "",
            ["player"] = ScrubValue(extra),
            ["status"] = ScrubValue(st),
            ["settings"] = SettingsPart(settings),
            ["errors"] = new JsonArray(errors.Select(x => (JsonNode)x).ToArray()),
            ["log"] = new JsonArray(lines.Select(x => (JsonNode)x).ToArray()),
        };
    }

    public static string PlayerVersion(JsonObject report)
    {
        var p = report["player"] as JsonObject ?? [];
        var s = string.Join(", ", new[] { "model", "image", "os", "kodi", "android", "browser" }
            .Where(k => p[k] is JsonNode n && Truthy(n)).Select(k => Text(p[k])));
        var runes = s.EnumerateRunes().Take(120).Select(r => r.ToString());
        return string.Concat(runes);
    }

    private static bool Truthy(JsonNode n) => n switch
    {
        JsonValue v when v.TryGetValue(out string? s) => s!.Length > 0,
        JsonValue v when v.TryGetValue(out bool b) => b,
        JsonValue v when v.TryGetValue(out double d) => d != 0,
        _ => true,
    };

    private static string Text(JsonNode? v) => v is JsonValue jv && jv.TryGetValue(out string? s) ? s! : v?.ToJsonString() ?? "";

    private static string PyStr(JsonNode? v) => v switch
    {
        null => "None",
        JsonValue b when b.TryGetValue(out bool x) => x ? "True" : "False",
        _ => Text(v),
    };

    public static List<string> Summary(JsonObject report)
    {
        var st = report["status"] as JsonObject ?? [];
        var platform = Text(report["platform"]);
        var labels = (JsonObject)R["player_labels"]!;
        var label = labels[platform] is JsonNode l ? (string)l! : platform.Length > 0 ? platform : "?";
        var camalert = Text(report["camalert"]);
        var o = new List<string> { $"CamAlert {(camalert.Length > 0 ? camalert : "?")} on {label}" };
        var pv = PlayerVersion(report);
        if (pv.Length > 0) o.Add(pv);
        var state = new List<string>();
        foreach (var k in new[] { "go2rtc", "mqtt", "home_assistant", "protect", "screen" })
        {
            if (!st.ContainsKey(k)) continue;
            var v = st[k];
            if (v is JsonValue sv && sv.TryGetValue(out string? s) && s!.Length == 0) continue;
            state.Add($"{k}: {(v is JsonObject or JsonArray ? v.ToJsonString() : PyStr(v))}");
        }
        if (state.Count > 0) o.Add(string.Join(", ", state));
        var errors = report["errors"] as JsonArray ?? [];
        if (errors.Count > 0)
        {
            var last = Text(errors[^1]);
            o.Add("Last error: " + (last.Length > 160 ? last[..160] : last));
        }
        return o;
    }

    private static string Quote(string s)
    {
        var sb = new StringBuilder();
        foreach (var b in Encoding.UTF8.GetBytes(s))
        {
            var c = (char)b;
            if (b < 128 && (char.IsAsciiLetterOrDigit(c) || c is '-' or '.' or '_' or '~')) sb.Append(c);
            else sb.Append('%').Append(b.ToString("X2"));
        }
        return sb.ToString();
    }

    public static string IssueUrl(JsonObject report)
    {
        var pv = PlayerVersion(report);
        var labels = (JsonObject)R["player_labels"]!;
        var platform = Text(report["platform"]);
        var fields = new List<(string, string)>
        {
            ("template", "bug_report.yml"),
            ("player", labels[platform] is JsonNode l ? (string)l! : "Other / not sure"),
            ("camalert_version", Text(report["camalert"])),
            ("player_version", pv),
        };
        var what = string.Join("\n", Summary(report).Skip(1).Where(x => x != pv));
        var max = (int)R["url_max"]!;
        string Make(string w) => (string)R["issues_url"]! + "?" + string.Join("&",
            fields.Concat(w.Length > 0 ? [("logs", w)] : Array.Empty<(string, string)>())
                  .Where(f => f.Item2.Length > 0).Select(f => $"{f.Item1}={Quote(f.Item2)}"));
        var url = Make(what);
        while (Encoding.UTF8.GetByteCount(url) > max && what.Length > 0)
        {
            what = what[..Math.Max(0, what.Length - Math.Max(10, (url.Length - max) / 3))].TrimEnd();
            url = Make(what);
        }
        return url;
    }

    private static readonly JsonSerializerOptions Pretty = new()
    {
        WriteIndented = true,
        IndentSize = 2,
        Encoder = System.Text.Encodings.Web.JavaScriptEncoder.UnsafeRelaxedJsonEscaping,
    };

    public static string Text(JsonObject report) => string.Join("\n", Summary(report)) + "\n\n" + report.ToJsonString(Pretty) + "\n";

    /// <summary>"Copy diagnostics" (#139): plain text, scrubbed; secrets never appear.</summary>
    public static string DiagnosticsText(string header, IEnumerable<string> lines, IEnumerable<string?> secrets)
    {
        var t = Scrub(header + "\n" + string.Join("\n", lines));
        foreach (var s in secrets)
        {
            if (s is { Length: >= 4 }) t = t.Replace(s, "***");
        }
        return t;
    }
}
