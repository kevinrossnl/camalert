// CamAlert - show IP cameras on your TV.
// Copyright (C) 2026 CamAlert developers. Licensed under the GNU GPL v2 (see LICENSE).
using System.Text.Json.Nodes;

namespace CamAlert.Desktop.Core;

/// <summary>
/// How the app reaches Home Assistant: its WebSocket with a long-lived access token (default), or an MQTT broker
/// over WebSocket (#131). The token and the MQTT password are secrets: stored encrypted, never logged or shown.
/// </summary>
/// <param name="ClientId">client_id of a sign-in with Home Assistant (#136), with <paramref name="RefreshToken"/></param>
public sealed record Connection(string Mode = "ha", string Url = "", string Token = "", string MqttUrl = "",
                                string MqttUser = "", string MqttPassword = "", string ClientId = "", string RefreshToken = "")
{
    public bool IsMqtt => Mode == "mqtt";

    /// <summary>Signed in with Home Assistant (instead of a pasted token).</summary>
    public bool SignedIn => RefreshToken.Length > 0;

    /// <summary>Enough to try: an address and a token or a sign-in, or an MQTT broker address.</summary>
    public bool IsSet => IsMqtt ? MqttUrl.Length > 0 : Url.Length > 0 && (Token.Length > 0 || SignedIn);

    /// <summary>The connection as the engine's <c>conn</c> (it keeps the secrets in memory only).</summary>
    public JsonObject ToEngine() => new()
    {
        ["mode"] = IsMqtt ? "mqtt" : "ha",
        ["url"] = Url,
        ["token"] = Token,
        ["mqtt"] = new JsonObject { ["url"] = MqttUrl, ["user"] = MqttUser, ["password"] = MqttPassword },
    };

    /// <summary>A Home Assistant address: http(s)://host[:port][/], without a path, user or query; null when wrong.</summary>
    public static string? NormalizeHaUrl(string? text) => Normalize(text, ["http", "https"], allowPath: false);

    /// <summary>An MQTT broker: mqtt://host[:port] (plain MQTT, port 1883 by default) or over WebSocket
    /// ws(s)://host[:port][/path]; null when wrong.</summary>
    public static string? NormalizeMqttUrl(string? text)
    {
        var t = (text ?? "").Trim();
        if (t.StartsWith("mqtt://", StringComparison.OrdinalIgnoreCase))
        {
            var u = Normalize("ws://" + t[7..], ["ws"], allowPath: false);
            return u is null ? null : "mqtt://" + u[5..];
        }
        return Normalize(t, ["ws", "wss"], allowPath: true);
    }

    private static string? Normalize(string? text, string[] schemes, bool allowPath)
    {
        var t = (text ?? "").Trim();
        if (t.Length == 0 || t.Length > 256) return null;
        if (!Uri.TryCreate(t, UriKind.Absolute, out var u)) return null;
        if (!schemes.Contains(u.Scheme) || u.Host.Length == 0 || u.UserInfo.Length > 0) return null;
        if (u.Query.Length > 0 || u.Fragment.Length > 0) return null;
        if (!allowPath && u.AbsolutePath != "/") return null;
        var port = u.IsDefaultPort ? "" : ":" + u.Port;
        var path = allowPath && u.AbsolutePath != "/" ? u.AbsolutePath : "";
        return $"{u.Scheme}://{u.Host}{port}{path}";
    }
}
