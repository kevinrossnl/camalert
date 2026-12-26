// CamAlert - show IP cameras on your TV.
// Copyright (C) 2026 CamAlert developers. Licensed under the GNU GPL v2 (see LICENSE).
using System.Text.Json.Nodes;

namespace CamAlert.Desktop.Core;

/// <summary>
/// One desktop player: settings store + controller + link to Home Assistant (or MQTT) + go2rtc, like the browser
/// player (players/web/core/player.js). Pictures come straight from go2rtc in the local network: the app plays RTSP.
/// </summary>
public sealed class DesktopPlayer : IApiPlayer
{
    private const int LogMax = 500;
    private readonly HttpClient _http;
    private readonly List<string> _lines = [];
    private readonly object _logLock = new();
    private (double At, StreamInfo Info)? _info;
    private readonly IClock _clock;

    public DesktopPlayer(PlayerStore store, IView view, IClock clock, HttpClient http, ILink? link)
    {
        Store = store;
        _clock = clock;
        _http = http;
        Link = link;
        Controller = new Controller(() => Store, view, clock);
        Store.Changed += keys =>
        {
            if (keys.Contains("server") || keys.Contains("ready_cameras")) _info = null;
            if (keys.Contains("server") || keys.Contains("more_servers") || keys.Contains("name"))
                _ = Task.Delay(500).ContinueWith(_ => Link?.Restart(), TaskScheduler.Default);
        };
    }

    public PlayerStore Store { get; }
    public Controller Controller { get; }
    public ILink? Link { get; }
    public bool Mqtt => Link?.Direct ?? false;

    public string Browser => "Desktop app (" + (OperatingSystem.IsWindows() ? "Windows" : OperatingSystem.IsMacOS() ? "macOS"
        : OperatingSystem.IsLinux() ? "Linux" : "?") + ")";

    public void Start()
    {
        Log($"CamAlert {CoreData.Instance.Version} (desktop) started");
        Link?.Start(Hello, (action, p) => BrowserApi.Handle(this, action, p));
    }

    public void Stop()
    {
        Link?.Stop();
        Controller.Hide();
    }

    /// <summary>The hello of camalert/browser/connect: id, name (without one: the computer's, #172), version,
    /// go2rtc address.</summary>
    public JsonObject Hello()
    {
        var o = new JsonObject
        {
            ["browser_id"] = Store.Id, ["name"] = Node().Name, ["version"] = CoreData.Instance.Version,
            ["server"] = Store.Str("server"),
        };
        var more = Store.Str("more_servers");
        if (more.Length > 0) o["more_servers"] = more;
        return o;
    }

    public (string Id, string Name) Node()
        => (Store.Id, Store.Name.Length > 0 ? Store.Name : $"CamAlert {Environment.MachineName}");

    public bool Configured() => Store.Str("server").Length > 0;

    public void Log(string message, bool error = false)
    {
        var t = DateTime.Now.ToString("yyyy-MM-dd HH:mm:ss");
        lock (_logLock)
        {
            _lines.Add($"{t} {(error ? "ERROR" : "INFO ")} {Report.Redact(message)}");
            if (_lines.Count > LogMax) _lines.RemoveRange(0, _lines.Count - LogMax);
        }
        LogLine?.Invoke(_lines[^1]);
    }

    /// <summary>Every log line (the app also writes them to its log file).</summary>
    public event Action<string>? LogLine;

    public IReadOnlyList<string> LogTail(int n)
    {
        lock (_logLock) return _lines.Skip(Math.Max(0, _lines.Count - n)).ToList();
    }

    public string Base => Store.Str("server").TrimEnd('/');

    public async Task<StreamInfo> StreamInfo()
    {
        if (!Configured()) return Pictures.Info(null);
        using var r = await _http.GetAsync(Base + "/api/streams").ConfigureAwait(false);
        if (!r.IsSuccessStatusCode) throw new HttpRequestException($"go2rtc: HTTP {(int)r.StatusCode}", null, r.StatusCode);
        var data = JsonNode.Parse(await r.Content.ReadAsStringAsync().ConfigureAwait(false));
        var info = Pictures.Info(data, Store.Str("ready_cameras"));
        _info = (_clock.Now, info);
        return info;
    }

    /// <summary>The stream list from the cache (at most maxAge seconds old), else fetched.</summary>
    public async Task<StreamInfo> KnownStreams(double maxAge = 600)
    {
        if (_info is { } i && _clock.Now - i.At < maxAge) return i.Info;
        return await StreamInfo().ConfigureAwait(false);
    }

    public string ReadyText()
        => Pictures.WithHelpers(Store.Str("ready_cameras"), _info?.Info.Helpers ?? new Dictionary<string, string>());

    public string Title(string cam) => Pictures.TitleFor(cam, Pictures.ParseTitles(Store.Str("titles")));

    public async Task<JsonArray> Cameras()
    {
        var titles = Pictures.ParseTitles(Store.Str("titles"));
        var info = await StreamInfo().ConfigureAwait(false);
        return new JsonArray(info.Names.Select(n => (JsonNode)new JsonObject
        {
            ["name"] = n, ["title"] = Pictures.TitleFor(n, titles), ["snapshot"] = true,
        }).ToArray());
    }

    public async Task<List<string>> Overview() => Pictures.Overview(await KnownStreams().ConfigureAwait(false));

    /// <summary>Where a camera's picture comes from: RTSP of the camera, MJPEG of its warm feed / &lt;camera&gt;_jpeg helper.</summary>
    public PictureSources Sources(string cam)
    {
        var ready = Pictures.ParseReady(ReadyText());
        return new PictureSources(Base, cam, Store.Int("rtsp_port", 8554), ready.TryGetValue(cam, out var st) ? st : "", "");
    }

    /// <summary>The settings window's go2rtc check: reachable, cameras, the default camera and how its picture comes.</summary>
    public async Task<Go2rtcCheck> CheckGo2rtc(int timeoutMs = 8000)
    {
        if (!Configured()) return new Go2rtcCheck("not_set", []);
        StreamInfo info;
        try
        {
            info = await StreamInfo().ConfigureAwait(false);
        }
        catch (Exception e) when (e is HttpRequestException or TaskCanceledException or System.Text.Json.JsonException)
        {
            return new Go2rtcCheck("unreachable", []);
        }
        var cam = Store.Str("camera");
        if (cam.Length == 0) return new Go2rtcCheck("ok", info.Names);
        if (!info.Names.Contains(cam)) return new Go2rtcCheck("ok", info.Names, cam, false);
        var src = Sources(cam);
        if (src.MjpegStream.Length > 0 && await MjpegWorks(src.Mjpeg, timeoutMs).ConfigureAwait(false))
            return new Go2rtcCheck("ok", info.Names, cam, true, "helper", src.MjpegStream);
        if (await MjpegWorks(src with { MjpegStream = "" } is var own ? own.Mjpeg : "", timeoutMs).ConfigureAwait(false))
            return new Go2rtcCheck("ok", info.Names, cam, true, "mjpeg");
        return new Go2rtcCheck("ok", info.Names, cam, true, await FrameWorks(src.Frame).ConfigureAwait(false) ? "frames" : "none");
    }

    private async Task<bool> MjpegWorks(string url, int timeoutMs)
    {
        using var cts = new CancellationTokenSource(timeoutMs);
        try
        {
            using var r = await _http.GetAsync(url, HttpCompletionOption.ResponseHeadersRead, cts.Token).ConfigureAwait(false);
            if (!r.IsSuccessStatusCode) return false;
            await using var s = await r.Content.ReadAsStreamAsync(cts.Token).ConfigureAwait(false);
            var parts = new MjpegReader(s);
            return await parts.Next(cts.Token).ConfigureAwait(false) is not null;
        }
        catch (Exception e) when (e is HttpRequestException or OperationCanceledException or IOException)
        {
            return false;
        }
    }

    private async Task<bool> FrameWorks(string url)
    {
        try
        {
            var b = await _http.GetByteArrayAsync(url).ConfigureAwait(false);
            return MjpegReader.CompleteJpeg(b);
        }
        catch (Exception e) when (e is HttpRequestException or TaskCanceledException)
        {
            return false;
        }
    }

    /// <summary>The status answer (also for Report a problem).</summary>
    public async Task<JsonObject> Status() => (await BrowserApi.Handle(this, "status", null).ConfigureAwait(false)).Body;
}
