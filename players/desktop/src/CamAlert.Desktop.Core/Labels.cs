// CamAlert - show IP cameras on your TV.
// Copyright (C) 2026 CamAlert developers. Licensed under the GNU GPL v2 (see LICENSE).
namespace CamAlert.Desktop.Core;

/// <summary>
/// The English texts the app shows for choices and states: the same texts (and so the same translations) as the
/// browser extension's options page.
/// </summary>
public static class Labels
{
    public static readonly IReadOnlyDictionary<string, IReadOnlyDictionary<string, string>> Choices =
        new Dictionary<string, IReadOnlyDictionary<string, string>>
        {
            ["position"] = new Dictionary<string, string>
            {
                ["top_right"] = "Top right", ["top_left"] = "Top left",
                ["bottom_right"] = "Bottom right", ["bottom_left"] = "Bottom left",
            },
            ["size"] = new Dictionary<string, string> { ["small"] = "Small", ["medium"] = "Medium", ["large"] = "Large" },
            ["text_size"] = new Dictionary<string, string>
            {
                ["normal"] = "Normal", ["large"] = "Large", ["xlarge"] = "Extra large",
            },
            ["chime"] = new Dictionary<string, string>
            {
                ["off"] = "Off", ["high"] = "Doorbell and alarm", ["all"] = "Every request",
            },
            ["priority"] = new Dictionary<string, string> { ["normal"] = "Normal", ["high"] = "High", ["alarm"] = "Alarm" },
        };

    /// <summary>The label of a choice; the value itself when unknown.</summary>
    public static string Choice(string setting, string value)
        => Choices.TryGetValue(setting, out var m) && m.TryGetValue(value, out var t) ? t : value;

    /// <summary>Connection state of the engine -> text (Home Assistant or MQTT).</summary>
    public static string State(string state, bool mqtt) => (mqtt, state) switch
    {
        (true, "connecting") => "Connecting to the MQTT broker...",
        (true, "connected") => "Connected to the MQTT broker",
        (false, "connecting") => "Connecting to Home Assistant...",
        (false, "connected") => "Connected to Home Assistant",
        (false, "refused") or (false, "auth_failed") => "Home Assistant refused the access token",
        _ => "Not connected",
    };

    public enum Level { Ok, Warn, Bad }

    /// <summary>Overall level of a connection state (green, orange, red dot in the tray menu and settings).</summary>
    public static Level StateLevel(string state) => state switch
    {
        "connected" => Level.Ok,
        "connecting" => Level.Warn,
        _ => Level.Bad,
    };

    /// <summary>The result of the engine's go2rtc check as a level and English lines (as the options page).</summary>
    public static (Level Level, List<(string Text, (string, string)[] Values)> Lines) Go2rtc(
        string state, int cameras, string camera, bool found, string method, string stream)
    {
        var lines = new List<(string, (string, string)[])>();
        var level = Level.Ok;
        switch (state)
        {
            case "ok":
                lines.Add(("go2rtc reachable: {count} cameras", [("count", cameras.ToString())]));
                if (camera.Length > 0 && !found)
                {
                    level = Level.Warn;
                    lines.Add(("Camera {name} not found", [("name", camera)]));
                }
                else if (method == "helper") lines.Add(("Pictures: moving via {name}", [("name", stream)]));
                else if (method == "mjpeg") lines.Add(("Pictures: moving (MJPEG)", []));
                else if (method == "frames")
                    lines.Add(("Pictures: single frames (this camera has no MJPEG, for example an H264 stream)", []));
                else if (method == "none")
                {
                    level = Level.Warn;
                    lines.Add(("No picture from this camera", []));
                }
                break;
            case "not_set":
                level = Level.Bad;
                lines.Add(("go2rtc address not set", []));
                break;
            case "refused":
                level = Level.Bad;
                lines.Add(("Home Assistant refused the access token", []));
                break;
            case "forbidden":
                level = Level.Bad;
                lines.Add(("Home Assistant does not pass this go2rtc on: the address is not in the local network", []));
                break;
            case "not_added":
                level = Level.Warn;
                lines.Add(("Add this player in Home Assistant first (Settings › Devices & services), then test again", []));
                break;
            default:
                level = Level.Bad;
                lines.Add(("go2rtc not reachable", []));
                break;
        }
        return (level, lines);
    }
}
