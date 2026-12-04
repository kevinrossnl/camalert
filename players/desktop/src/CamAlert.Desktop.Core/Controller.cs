// CamAlert - show IP cameras on your TV.
// Copyright (C) 2026 CamAlert developers. Licensed under the GNU GPL v2 (see LICENSE).
using System.Text.Json.Nodes;

namespace CamAlert.Desktop.Core;

/// <summary>What the player shows (the app draws it).</summary>
public interface IView
{
    void Window(IReadOnlyList<string> cams, string mode, string priority, string? label, int seconds);
    void Mosaic(IReadOnlyList<string>? cams, int seconds);
    void Notification(string cam, string priority, string? label, int seconds);
    void Hide();
    void Chime();
    void Toast(string code);
}

/// <summary>
/// What is on screen and for how long: the same decisions as the other players (priority, Do not disturb, the same
/// camera extends, sec 0 = until hide). A port of players/web/core/controller.js; checked against it by the
/// contract tests.
/// </summary>
public sealed class Controller(Func<PlayerStore> store, IView view, IClock clock)
{
    private const int EventsMax = 50;
    private IDisposable? _timer;
    private (string Cam, string Mode, string Priority)? _current;
    private readonly object _lock = new();

    public string Screen { get; private set; } = "none";
    public List<JsonObject> Events { get; } = [];
    public (double Time, string Source)? LastCaller { get; private set; }

    private void Arm(int seconds)
    {
        _timer?.Dispose();
        _timer = clock.After(TimeSpan.FromSeconds(seconds), Hide);
    }

    private void Event(string? cam, string priority, string source, string? label, string action)
    {
        Events.Insert(0, new JsonObject
        {
            ["time"] = (long)Math.Floor(clock.Now), ["camera"] = cam, ["priority"] = priority, ["source"] = source,
            ["label"] = label, ["result"] = action,
        });
        if (Events.Count > EventsMax) Events.RemoveRange(EventsMax, Events.Count - EventsMax);
    }

    private void ChimeFor(string priority, string source)
    {
        var c = store().Str("chime");
        if (source == "test" || c == "off") return;
        if (c == "all" || (c == "high" && priority != "normal")) view.Chime();
    }

    private static int Rank(string p) => CoreData.Instance.Priorities.IndexOf(p);

    /// <summary>"show", "extend", "ignore" (Do not disturb) or "error" (no camera).</summary>
    public string Show(string? cam, int? seconds, string? mode, string? priority, string source = "ha", string? label = null)
    {
        lock (_lock)
        {
            var s = store();
            cam = string.IsNullOrEmpty(cam) ? s.Str("camera") : cam;
            var prio = string.IsNullOrEmpty(priority) ? "normal" : priority;
            var m = string.IsNullOrEmpty(mode) ? "photo" : mode;
            var sec = seconds is > 0 ? seconds.Value : s.Int("duration", 30) is > 0 and var d ? d : 30;
            LastCaller = (clock.Now, source);
            if (string.IsNullOrEmpty(cam))
            {
                Event(null, prio, source, label, "error");
                return "error";
            }
            if (s.Bool("dnd") && prio == "normal")
            {
                Event(cam, prio, source, label, "ignore");
                return "ignore";
            }
            var cams = cam.Split(',');
            if (m == "notify")
            {
                view.Notification(cams[0], prio, label, sec);
                ChimeFor(prio, source);
                Event(cam, prio, source, label, "show");
                return "show";
            }
            var screen = m == "live" ? "live" : cams.Length > 1 || m == "strip" ? "strip" : "photo";
            if (_current is { } c && c.Cam == cam && Screen == screen && Screen != "mosaic")
            {
                Arm(sec);
                if (prio != c.Priority && Rank(prio) > Rank(c.Priority))
                {
                    _current = (c.Cam, c.Mode, prio);
                    view.Window(cams, m, prio, label, sec);
                }
                Event(cam, prio, source, label, "extend");
                return "extend";
            }
            view.Window(cams, m, prio, label, sec);
            _current = (cam, m, prio);
            Screen = screen;
            Arm(sec);
            ChimeFor(prio, source);
            Event(cam, prio, source, label, "show");
            return "show";
        }
    }

    public string Mosaic(string? cam, int seconds)
    {
        lock (_lock)
        {
            view.Mosaic(string.IsNullOrEmpty(cam) ? null : cam.Split(','), seconds);
            _current = (string.IsNullOrEmpty(cam) ? "*" : cam, "mosaic", "normal");
            Screen = "mosaic";
            Arm(seconds);
            return "show";
        }
    }

    public void Hide()
    {
        lock (_lock)
        {
            _timer?.Dispose();
            _timer = null;
            _current = null;
            Screen = "none";
        }
        view.Hide();
    }

    public void Notice(string code) => view.Toast(code);

    public JsonObject Status()
    {
        var c = _current;
        return new JsonObject
        {
            ["window"] = c is { } a && Screen is "photo" or "strip" ? a.Cam : null,
            ["live"] = c is { } b && Screen == "live" ? b.Cam : null,
            ["paused"] = false,
            ["screen"] = Screen,
            ["dnd"] = store().Bool("dnd"),
        };
    }
}
