// CamAlert - show IP cameras on your TV.
// Copyright (C) 2026 CamAlert developers. Licensed under the GNU GPL v2 (see LICENSE).
using System.Text;
using System.Text.Json;
using System.Text.Json.Nodes;

namespace CamAlert.Desktop.Core;

/// <summary>Encrypts the secrets at rest (the app uses DPAPI for the current Windows user).</summary>
public interface ISecretProtector
{
    string Protect(string plain);

    /// <summary>The plain text, or "" when it cannot be read (another user or computer).</summary>
    string Unprotect(string data);
}

/// <summary>
/// The app's files in one folder (%LOCALAPPDATA%\CamAlert; MSIX keeps it in the package's own data):
/// <c>player.json</c> = the player of the engine {id, name, settings} (written by the engine, never a secret),
/// <c>connection.json</c> = the connection with the token and the MQTT password encrypted,
/// <c>app.json</c> = choices of the app itself. Every write goes to a temporary file first.
/// </summary>
public sealed class AppFiles(string folder, ISecretProtector protector)
{
    public const string PlayerFile = "player.json";
    public const string ConnectionFile = "connection.json";
    public const string AppFile = "app.json";
    private static readonly JsonSerializerOptions Indented = new() { WriteIndented = true };

    public string Folder { get; } = folder;

    public JsonObject? LoadPlayer() => Read(PlayerFile);

    public void SavePlayer(JsonObject data)
    {
        // the engine's store never holds a secret; drop anything unexpected anyway
        var clean = new JsonObject
        {
            ["id"] = data["id"]?.DeepClone(),
            ["name"] = data["name"]?.DeepClone(),
            ["settings"] = data["settings"]?.DeepClone(),
        };
        Write(PlayerFile, clean);
    }

    public Connection LoadConnection()
    {
        var o = Read(ConnectionFile);
        if (o is null) return new Connection();
        return new Connection(
            Mode: Json.Str(o, "mode") == "mqtt" ? "mqtt" : "ha",
            Url: Json.Str(o, "url"),
            Token: Secret(Json.Str(o, "token")),
            MqttUrl: Json.Str(o, "mqtt_url"),
            MqttUser: Json.Str(o, "mqtt_user"),
            MqttPassword: Secret(Json.Str(o, "mqtt_password")),
            ClientId: Json.Str(o, "client_id"),
            RefreshToken: Secret(Json.Str(o, "refresh_token")));
    }

    public void SaveConnection(Connection c)
    {
        Write(ConnectionFile, new JsonObject
        {
            ["mode"] = c.IsMqtt ? "mqtt" : "ha",
            ["url"] = c.Url,
            ["token"] = c.Token.Length > 0 ? protector.Protect(c.Token) : "",
            ["mqtt_url"] = c.MqttUrl,
            ["mqtt_user"] = c.MqttUser,
            ["mqtt_password"] = c.MqttPassword.Length > 0 ? protector.Protect(c.MqttPassword) : "",
            ["client_id"] = c.ClientId,
            ["refresh_token"] = c.RefreshToken.Length > 0 ? protector.Protect(c.RefreshToken) : "",
        });
    }

    public JsonObject LoadApp() => Read(AppFile) ?? new JsonObject();

    public void SaveApp(JsonObject app) => Write(AppFile, app);

    private string Secret(string stored) => stored.Length == 0 ? "" : protector.Unprotect(stored);

    private JsonObject? Read(string name)
    {
        try
        {
            return JsonNode.Parse(File.ReadAllText(Path.Combine(Folder, name), Encoding.UTF8)) as JsonObject;
        }
        catch (Exception e) when (e is IOException or UnauthorizedAccessException or JsonException)
        {
            return null;
        }
    }

    private void Write(string name, JsonObject o)
    {
        Directory.CreateDirectory(Folder);
        var path = Path.Combine(Folder, name);
        var tmp = path + ".tmp";
        File.WriteAllText(tmp, "", new UTF8Encoding(false));
        if (!OperatingSystem.IsWindows()) File.SetUnixFileMode(tmp, UnixFileMode.UserRead | UnixFileMode.UserWrite); // 0600
        File.WriteAllText(tmp, o.ToJsonString(Indented), new UTF8Encoding(false));
        File.Move(tmp, path, overwrite: true);
    }
}
