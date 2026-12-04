// CamAlert - show IP cameras on your TV.
// Copyright (C) 2026 CamAlert developers. Licensed under the GNU GPL v2 (see LICENSE).
using System.Text.Json.Nodes;
using Avalonia.Threading;
using CamAlert.Desktop.Core;

namespace CamAlert.Desktop;

/// <summary>The player of the app (Core: store, controller, Home Assistant or MQTT link) and what it shows.</summary>
public partial class App
{
    private const int TestSeconds = 30;
    private bool _testNext;
    private bool _signInRefused;
    private TokenSource? _tokens;

    internal DesktopPlayer? Player { get; private set; }

    /// <summary>connecting, connected, refused, not_set, closed</summary>
    internal string LinkState => _signInRefused ? "refused" : Player?.Link is { } l ? (l.Refused ? "refused" : l.State) : "not_set";

    private void StartPlayer()
    {
        Player?.Stop();
        var store = new PlayerStore(Files.LoadPlayer(), Files.SavePlayer, "pc");
        var conn = Files.LoadConnection();
        ILink? link = null;
        void LinkLog(string m, bool e) => Player?.Log(m, e);
        if (conn.IsSet && conn.IsMqtt && Uri.TryCreate(conn.MqttUrl, UriKind.Absolute, out var mq))
        {
            link = new MqttLink(mq, conn.MqttUser, () => Files.LoadConnection().MqttPassword,
                                async () => (await Player!.Cameras()).Select(c => ((string)c!["name"]!, (string)c["title"]!)).ToList(),
                                () => Player?.Controller.Status() is { } st ? (Json.Str(st, "window") is { Length: > 0 } w ? w
                                    : Json.Str(st, "live") is { Length: > 0 } l ? l : "none") : "none",
                                () => Player?.Store.Bool("dnd") ?? false, LinkLog);
        }
        else if (conn.IsSet && !conn.IsMqtt)
        {
            _tokens = new TokenSource(Files.LoadConnection, Http);
            if (_pendingSeed is { } ps) _tokens.Seed(ps); // the access token that came with the sign-in
            _pendingSeed = null;
            _tokens.Refused += () =>
            {
                // the sign-in was revoked in Home Assistant (signed out in the profile, user removed): sign in again
                _signInRefused = true;
                Player?.Log("Home Assistant no longer accepts the sign-in: sign in again", true);
                Player?.Link?.Stop();
            };
            var tokens = _tokens;
            link = new HaLink(HaLink.SocketUrl(conn.Url), tokens.Token, LinkLog);
        }
        Player = new DesktopPlayer(store, new AppView(this), new SystemClock(), Http, link);
        Player.LogLine += Write;
        Player.Store.Changed += keys =>
        {
            if (keys.Contains("server") || keys.Contains("ready_cameras")) Streamless.Clear();
            if (keys.Contains("language")) Dispatcher.UIThread.Post(LoadTexts);
        };
        Player.Start();
    }

    internal void Reconnect() => Dispatcher.UIThread.Post(() =>
    {
        _signInRefused = false;
        StartPlayer();
    });

    private SignInTokens? _pendingSeed;

    /// <summary>Sign in with Home Assistant (#136): its login page in the default browser; the refresh token is kept
    /// (encrypted) and the player connects with it.</summary>
    internal async Task<SignInTokens> SignInWithHomeAssistant(string haUrl)
    {
        var page = "<!DOCTYPE html><meta charset=\"utf-8\"><title>CamAlert</title><body style=\"font-family:sans-serif;margin:3em\">"
                   + System.Net.WebUtility.HtmlEncode(T("Signed in with Home Assistant.")) + "</body>";
        var t = await SignIn.Run(Http, haUrl, OpenBrowser, page, TimeSpan.FromMinutes(5));
        var old = Files.LoadConnection();
        if (old.SignedIn) _ = SignIn.Revoke(Http, old.Url, old.RefreshToken);
        Files.SaveConnection(old with { Mode = "ha", Url = haUrl, Token = "", ClientId = t.ClientId, RefreshToken = t.RefreshToken });
        _pendingSeed = t;
        Player?.Log("signed in with Home Assistant");
        Reconnect();
        return t;
    }

    internal async Task SignOut()
    {
        var c = Files.LoadConnection();
        if (c.SignedIn) await SignIn.Revoke(Http, c.Url, c.RefreshToken);
        Files.SaveConnection(c with { ClientId = "", RefreshToken = "" });
        Reconnect();
    }

    internal static void OpenBrowser(string url)
    {
        if (!url.StartsWith("http://", StringComparison.Ordinal) && !url.StartsWith("https://", StringComparison.Ordinal)) return;
        System.Diagnostics.Process.Start(new System.Diagnostics.ProcessStartInfo(url) { UseShellExecute = true });
    }

    internal JsonObject PlayerSettings() => Player?.Store.Settings() ?? PlayerStore.Defaults();

    internal string PlayerName() => Player?.Node().Name ?? "CamAlert";

    internal string PlayerStoredName() => Player?.Store.Name ?? "";

    internal void SetPlayerSettings(JsonObject changed, string? name)
    {
        if (Player is not { } p) return;
        if (name is not null) p.Store.SetName(name);
        p.Store.Set(changed);
        if (p.Link is MqttLink m) _ = Task.Delay(1000).ContinueWith(_ => m.Announce()); // MQTT discovery of the cameras
    }

    internal Task<Go2rtcCheck> CheckGo2rtc() => Player?.CheckGo2rtc() ?? Task.FromResult(new Go2rtcCheck("not_set", []));

    internal async Task<List<string>> CameraNames()
    {
        try
        {
            return Player is { } p && p.Configured() ? [.. (await p.KnownStreams()).Names] : [];
        }
        catch (Exception e) when (e is HttpRequestException or TaskCanceledException or System.Text.Json.JsonException)
        {
            return [];
        }
    }

    /// <summary>A test alert (#139): the real alert window without Home Assistant, diagnostics on, no chime.</summary>
    internal void TestAlert(string? cam, string priority)
    {
        if (Player is not { } p) return;
        var prio = CoreData.Instance.Priorities.Contains(priority) ? priority : "normal";
        _testNext = true;
        var res = p.Controller.Show(string.IsNullOrEmpty(cam) ? null : cam, TestSeconds, null, prio, "test");
        p.Log($"test alert from the desktop app: camera={cam ?? "-"} priority={prio} -> {res}");
        if (res is not ("show" or "extend")) _testNext = false;
    }

    internal async Task<string> DiagnosticsText()
    {
        var c = await CheckGo2rtc();
        var method = c.Method switch
        {
            "helper" => $"moving via {c.Stream}", "mjpeg" => "moving (MJPEG)", "frames" => "single frames", "none" => "no picture",
            _ => "-",
        };
        var conn = Files.LoadConnection();
        var lines = new List<string>
        {
            $"System: {RuntimeInformationText()}",
            $"LibVLC: {Vlc.Version}{(Vlc.Error is { } err ? " (" + err + ")" : "")}",
            $"Connection: {(conn.IsMqtt ? "MQTT broker" : "Home Assistant")}, {LinkState}",
            $"go2rtc: {c.State}{(c.State == "ok" ? $", {c.Cameras.Count} cameras" : "")}",
            $"Cameras: {(c.Cameras.Count > 0 ? string.Join(", ", c.Cameras) : "-")}",
            $"Default camera: {(c.Camera.Length > 0 ? c.Camera : "-")}{(c.Camera.Length > 0 && !c.Found ? " (not found)" : "")}, picture: {method}",
            $"Warm feeds: {(Player?.ReadyText() is { Length: > 0 } r ? r : "-")}",
            $"Single frames only: {(Streamless.Count > 0 ? string.Join(", ", Streamless) : "-")}",
        };
        lines.AddRange(AlertDiagnostics());
        lines.Add("");
        lines.Add("Log:");
        lines.AddRange(Player?.LogTail(20) ?? []);
        return Report.DiagnosticsText($"CamAlert desktop app {Version}", lines,
                                      [conn.Token, conn.MqttPassword, conn.RefreshToken, _tokens?.Current]);
    }

    internal async Task<PlayerReport> ProblemReport()
    {
        var p = Player!;
        var status = await p.Status();
        var r = Report.Build(status, p.Store.Settings(), p.LogTail((int)CoreData.Instance.Raw["report"]!["log_lines"]!),
                             new JsonObject { ["os"] = System.Runtime.InteropServices.RuntimeInformation.OSDescription,
                                              ["model"] = "CamAlert desktop app" },
                             DateTimeOffset.UtcNow.ToUnixTimeSeconds());
        var conn = Files.LoadConnection();
        var text = Report.Text(r);
        foreach (var s in new[] { conn.Token, conn.MqttPassword, conn.RefreshToken, _tokens?.Current ?? "" })
        {
            if (s.Length >= 4) text = text.Replace(s, "***");
        }
        return new PlayerReport(Report.Summary(r), Report.IssueUrl(r), text, (string)CoreData.Instance.Raw["report"]!["file_name"]!);
    }

    /// <summary>What the player shows, on the UI thread.</summary>
    private sealed class AppView(App app) : IView
    {
        private DispatcherTimer? _noteTimer;

        private AlertSpec Spec(string kind, IReadOnlyList<string> cams, string priority, string? label, bool sound)
        {
            var p = app.Player!;
            var d = CoreData.Instance;
            var s = p.Store;
            var names = string.Join(", ", cams.Select(p.Title));
            var title = label is { Length: > 0 } ? $"{names} · {label}" : names;
            var border = s.Str("priority_border");
            if (border is "steady" or "flash" && d.PriorityMarks.TryGetValue(priority, out var mark))
                title = title.Length > 0 ? $"{app.T(mark)} · {title}" : app.T(mark);
            var colour = border != "off" && d.PriorityColours.TryGetValue(priority, out var c) ? c : "";
            var test = app._testNext;
            app._testNext = false;
            return new AlertSpec(kind, cams.Select(x => (p.Sources(x), p.Title(x))).ToList(), title, colour, border == "flash",
                                 sound, test);
        }

        public void Window(IReadOnlyList<string> cams, string mode, string priority, string? label, int seconds)
            => Dispatcher.UIThread.Post(() => app.ShowAlert(Spec("window", cams, priority, label, mode == "live")));

        public void Mosaic(IReadOnlyList<string>? cams, int seconds)
            => Dispatcher.UIThread.Post(async () =>
            {
                var names = cams ?? await app.Player!.Overview().ConfigureAwait(true);
                app.ShowAlert(Spec("mosaic", names, "normal", null, false));
            });

        public void Notification(string cam, string priority, string? label, int seconds)
            => Dispatcher.UIThread.Post(() =>
            {
                app.ShowAlert(Spec("notification", [cam], priority, label, false));
                _noteTimer?.Stop();
                _noteTimer = new DispatcherTimer { Interval = TimeSpan.FromSeconds(seconds > 0 ? seconds : 10) };
                _noteTimer.Tick += (_, _) =>
                {
                    _noteTimer?.Stop();
                    if (app._alert?.Spec.Kind == "notification") app.HideAlert();
                };
                _noteTimer.Start();
            });

        public void Hide() => Dispatcher.UIThread.Post(app.HideAlert);

        public void Chime() => Vlc.Chime(Path.Combine(AppContext.BaseDirectory, "Assets", "chime.wav"));

        public void Toast(string code) => app.Player?.Log("notice: " + code);
    }
}
