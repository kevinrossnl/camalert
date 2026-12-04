// CamAlert - show IP cameras on your TV.
// Copyright (C) 2026 CamAlert developers. Licensed under the GNU GPL v2 (see LICENSE).
using System.Text.Json.Nodes;
using System.Text.RegularExpressions;

namespace CamAlert.Desktop.Core;

/// <summary>The cameras of a go2rtc stream list: names without helper streams, composite streams, talk streams.</summary>
public sealed record StreamInfo(IReadOnlyList<string> Names, IReadOnlySet<string> Composites,
                                IReadOnlyDictionary<string, string> Talks, IReadOnlyDictionary<string, string> Helpers);

/// <summary>
/// Cameras and titles from go2rtc's /api/streams, a port of players/web/core/pictures.js (itself a port of
/// camalert_core cameras/urls/warm): helper streams (#117), &lt;camera&gt;_jpeg helpers (#111), composite streams
/// (#125), talk-back streams (#98). Checked against the JS reference by the contract tests.
/// </summary>
public static partial class Pictures
{
    [GeneratedRegex("^[A-Za-z0-9_.-]+$")]
    private static partial Regex Name();

    private static readonly string[] Loopback = ["127.0.0.1", "localhost", "::1", "[::1]"];

    public static string DisplayName(string stream)
    {
        var s = Regex.Replace(stream ?? "", "[_-]", " ").Trim();
        return s.Length == 0 ? s : char.ToUpperInvariant(s[0]) + s[1..];
    }

    public static Dictionary<string, string> ParseTitles(string? text)
    {
        var o = new Dictionary<string, string>();
        foreach (var part in (text ?? "").Split('|'))
        {
            var i = part.IndexOf('=');
            if (i < 0) continue;
            var k = part[..i].Trim();
            var v = part[(i + 1)..].Trim();
            if (Name().IsMatch(k) && v.Length > 0) o[k] = v;
        }
        return o;
    }

    public static string TitleFor(string name, IReadOnlyDictionary<string, string> titles)
        => titles.TryGetValue(name, out var t) ? t : DisplayName(name);

    /// <summary>Keep cameras ready: "front_door=front_door_jpeg|garden" -> {front_door: front_door_jpeg, garden: garden}.</summary>
    public static Dictionary<string, string> ParseReady(string? text)
    {
        var o = new Dictionary<string, string>();
        foreach (var raw in (text ?? "").Replace(',', '|').Split('|'))
        {
            var part = raw.Trim();
            if (part.Length == 0) continue;
            var i = part.IndexOf('=');
            var cam = (i < 0 ? part : part[..i]).Trim();
            var stream = (i < 0 ? cam : part[(i + 1)..]).Trim();
            if (cam.Length > 0 && stream.Length > 0) o[cam] = stream;
        }
        return o;
    }

    /// <summary>The &lt;camera&gt;_jpeg convention: {camera: helper}.</summary>
    public static Dictionary<string, string> JpegHelpers(IEnumerable<string> names)
    {
        var all = new HashSet<string>(names);
        var o = new Dictionary<string, string>();
        foreach (var n in all)
        {
            var m = Regex.Match(n, "^(.+)_jpeg$");
            if (m.Success && all.Contains(m.Groups[1].Value)) o[m.Groups[1].Value] = n;
        }
        return o;
    }

    /// <summary>Keep cameras ready with the helpers added (an entry of the setting wins), as text.</summary>
    public static string WithHelpers(string? readyText, IReadOnlyDictionary<string, string> helpers)
    {
        var ready = ParseReady(readyText);
        var order = ready.Keys.ToList();
        foreach (var (cam, st) in helpers)
        {
            if (ready.TryAdd(cam, st)) order.Add(cam);
        }
        return string.Join("|", order.Select(c => c == ready[c] ? c : $"{c}={ready[c]}"));
    }

    private static string? SourceStream(string? url)
    {
        if (url is null) return null;
        if (url.StartsWith("ffmpeg:", StringComparison.Ordinal)) return url[7..].Split('#', 2)[0];
        if (!Uri.TryCreate(url, UriKind.Absolute, out var u)) return null;
        if (u.Scheme is not ("rtsp" or "rtsps") || !Loopback.Contains(u.Host)) return null;
        var q = System.Web.HttpUtility.ParseQueryString(u.Query);
        var source = q.Get("source") ?? "";
        if (source.StartsWith("ffmpeg:", StringComparison.Ordinal)) return source[7..].Split('#', 2)[0];
        var path = Uri.UnescapeDataString(u.AbsolutePath.TrimStart('/'));
        return path.Length > 0 ? path : null;
    }

    private static List<string?>? Producers(JsonNode? info)
    {
        if (info is not JsonObject o || o["producers"] is not JsonArray a || a.Count == 0) return null;
        return a.Select(x => x is JsonObject p && p["url"] is JsonValue v && v.TryGetValue(out string? s) ? s : null).ToList();
    }

    public static bool IsBackchannel(string? url) => url is not null && url.Contains("#backchannel=1");

    public static HashSet<string> DerivedStreams(JsonObject data)
    {
        var o = new HashSet<string>();
        foreach (var (name, info) in data)
        {
            var p = Producers(info);
            if (p is null) continue;
            if (p.All(IsBackchannel))
            {
                o.Add(name);
                continue;
            }
            var bases = p.Select(SourceStream).ToList();
            if (bases.All(b => b is not null && b != name && data.ContainsKey(b))) o.Add(name);
        }
        return o;
    }

    private static List<string> Inputs(string? url)
    {
        var o = new List<string>();
        if (url is null || !(url.StartsWith("exec:", StringComparison.Ordinal) || url.StartsWith("ffmpeg:", StringComparison.Ordinal))) return o;
        var parts = Regex.Split(url, @"\s+");
        for (var i = 0; i < parts.Length - 1; i++)
        {
            if (parts[i] == "-i") o.Add(Regex.Replace(parts[i + 1], "^['\"]|['\"]$", ""));
        }
        return o;
    }

    public static HashSet<string> CompositeStreams(JsonObject data)
    {
        var o = new HashSet<string>();
        foreach (var (name, info) in data)
        {
            var p = Producers(info);
            if (p is null) continue;
            List<string?>? bases = [];
            foreach (var url in p)
            {
                var ins = Inputs(url);
                if (ins.Count == 0)
                {
                    bases = null;
                    break;
                }
                bases.AddRange(ins.Select(SourceStream));
            }
            if (bases is { Count: > 0 } && bases.All(b => b is not null && b != name && data.ContainsKey(b))
                && bases.Distinct().Count() >= 2) o.Add(name);
        }
        return o;
    }

    public static Dictionary<string, string> TalkStreams(JsonObject data)
    {
        var o = new Dictionary<string, string>();
        foreach (var (name, info) in data)
        {
            if (!name.EndsWith("_talk", StringComparison.Ordinal)) continue;
            var b = name[..^5];
            var p = Producers(info);
            if (b.Length > 0 && data.ContainsKey(b) && p is not null && p.All(IsBackchannel)) o[b] = name;
        }
        return o;
    }

    /// <summary>Cameras of a stream list, sorted, without helpers (also the Keep cameras ready ones and the
    /// &lt;camera&gt;_jpeg helpers, which are kept in Helpers).</summary>
    public static StreamInfo Info(JsonNode? data, string? readyText = "")
    {
        if (data is not JsonObject o) return new StreamInfo([], new HashSet<string>(), new Dictionary<string, string>(),
                                                            new Dictionary<string, string>());
        var skip = DerivedStreams(o);
        foreach (var (cam, stream) in ParseReady(readyText))
        {
            if (stream != cam) skip.Add(stream);
        }
        var helpers = JpegHelpers(o.Select(kv => kv.Key));
        var hide = new HashSet<string>(helpers.Values);
        var names = o.Select(kv => kv.Key).Where(k => Name().IsMatch(k) && !skip.Contains(k) && !hide.Contains(k))
            .OrderBy(k => k, StringComparer.Ordinal).ToList();
        var composites = CompositeStreams(o).Where(names.Contains).ToHashSet();
        return new StreamInfo(names, composites, TalkStreams(o), helpers);
    }

    /// <summary>The default cameras of a mosaic: every camera except composite streams.</summary>
    public static List<string> Overview(StreamInfo info) => info.Names.Where(n => !info.Composites.Contains(n)).ToList();
}
