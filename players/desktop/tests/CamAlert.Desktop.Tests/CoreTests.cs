// CamAlert - show IP cameras on your TV.
// Copyright (C) 2026 CamAlert developers. Licensed under the GNU GPL v2 (see LICENSE).
using System.Text.Json.Nodes;
using CamAlert.Desktop.Core;
using Xunit;

namespace CamAlert.Desktop.Tests;

/// <summary>A reversible fake of DPAPI that shows whether a value was protected.</summary>
internal sealed class FakeProtector : ISecretProtector
{
    public string Protect(string plain) => "P:" + Convert.ToBase64String(System.Text.Encoding.UTF8.GetBytes(plain));

    public string Unprotect(string data)
        => data.StartsWith("P:") ? System.Text.Encoding.UTF8.GetString(Convert.FromBase64String(data[2..])) : "";
}

public class ConnectionTests
{
    [Theory]
    [InlineData("http://192.168.1.20:8123", "http://192.168.1.20:8123")]
    [InlineData(" https://ha.local/ ", "https://ha.local")]
    [InlineData("http://192.168.1.20:80/", "http://192.168.1.20")]
    [InlineData("http://192.168.1.20:8123/lovelace", null)]
    [InlineData("http://user:pw@192.168.1.20:8123", null)]
    [InlineData("ws://192.168.1.20:8123", null)]
    [InlineData("192.168.1.20:8123", null)]
    [InlineData("", null)]
    [InlineData("http://192.168.1.20:8123/?x=1", null)]
    public void HomeAssistantAddresses(string text, string? expected) => Assert.Equal(expected, Connection.NormalizeHaUrl(text));

    [Theory]
    [InlineData("ws://192.168.1.20:1884/mqtt", "ws://192.168.1.20:1884/mqtt")]
    [InlineData("wss://broker.lan", "wss://broker.lan")]
    [InlineData("mqtt://192.168.1.20:1883", "mqtt://192.168.1.20:1883")]
    [InlineData("MQTT://broker.lan", "mqtt://broker.lan")]
    [InlineData("mqtt://broker.lan/x", null)]
    [InlineData("http://192.168.1.20:1884/mqtt", null)]
    public void MqttAddresses(string text, string? expected) => Assert.Equal(expected, Connection.NormalizeMqttUrl(text));

    [Fact]
    public void IsSetAndEngineForm()
    {
        Assert.False(new Connection().IsSet);
        Assert.False(new Connection(Url: "http://192.168.1.20:8123").IsSet);
        Assert.True(new Connection(Url: "http://192.168.1.20:8123", Token: "t").IsSet);
        Assert.True(new Connection(Url: "http://192.168.1.20:8123", RefreshToken: "r").IsSet);
        Assert.True(new Connection(RefreshToken: "r").SignedIn);
        Assert.True(new Connection(Mode: "mqtt", MqttUrl: "ws://192.168.1.20:1884/mqtt").IsSet);
        var e = new Connection(Mode: "mqtt", MqttUrl: "ws://b", MqttUser: "u", MqttPassword: "p").ToEngine();
        Assert.Equal("mqtt", Json.Str(e, "mode"));
        Assert.Equal("p", Json.Str(e["mqtt"], "password"));
        Assert.Equal("ha", Json.Str(new Connection(Mode: "other").ToEngine(), "mode"));
    }
}

public class FilesTests : IDisposable
{
    private readonly string _dir = Path.Combine(Path.GetTempPath(), "camalert-test-" + Guid.NewGuid().ToString("N"));

    public void Dispose()
    {
        if (Directory.Exists(_dir)) Directory.Delete(_dir, true);
    }

    [Fact]
    public void SecretsAreNeverStoredInPlainText()
    {
        var f = new AppFiles(_dir, new FakeProtector());
        Assert.False(f.LoadConnection().IsSet);
        var c = new Connection(Url: "http://192.168.1.20:8123", Token: "secret-token-123", MqttPassword: "mqtt-pass",
                               ClientId: "http://127.0.0.1:5000/", RefreshToken: "refresh-secret");
        f.SaveConnection(c);
        var raw = File.ReadAllText(Path.Combine(_dir, AppFiles.ConnectionFile));
        Assert.DoesNotContain("secret-token-123", raw);
        Assert.DoesNotContain("mqtt-pass", raw);
        Assert.DoesNotContain("refresh-secret", raw);
        Assert.Equal(c, f.LoadConnection());
        Assert.False(File.Exists(Path.Combine(_dir, AppFiles.ConnectionFile + ".tmp")));
        if (!OperatingSystem.IsWindows()) // readable by the user only (Linux: the secrets are only encoded)
            Assert.Equal(UnixFileMode.UserRead | UnixFileMode.UserWrite, File.GetUnixFileMode(Path.Combine(_dir, AppFiles.ConnectionFile)));
        // a token of another user or computer cannot be read: empty, not garbage
        File.WriteAllText(Path.Combine(_dir, AppFiles.ConnectionFile), "{\"mode\":\"ha\",\"url\":\"http://x\",\"token\":\"other\"}");
        Assert.Equal("", f.LoadConnection().Token);
    }

    [Fact]
    public void PlayerDataKeepsOnlyTheEngineFields()
    {
        var f = new AppFiles(_dir, new FakeProtector());
        Assert.Null(f.LoadPlayer());
        f.SavePlayer(new JsonObject { ["id"] = "win000000000001", ["name"] = "Desk", ["settings"] = new JsonObject { ["size"] = "large" },
                                      ["token"] = "x" });
        var p = f.LoadPlayer()!;
        Assert.Equal("win000000000001", Json.Str(p, "id"));
        Assert.Equal("large", Json.Str(p["settings"], "size"));
        Assert.Null(p["token"]);
        File.WriteAllText(Path.Combine(_dir, AppFiles.PlayerFile), "{broken");
        Assert.Null(f.LoadPlayer());
        f.SaveApp(new JsonObject { ["welcomed"] = true });
        Assert.True(Json.Bool(f.LoadApp(), "welcomed"));
    }
}

public class TextsTests
{
    [Fact]
    public void LanguageAndFallback()
    {
        Assert.Equal("de", Texts.Language("de", "nl"));
        Assert.Equal("nl", Texts.Language("system", "NL"));
        Assert.Equal("en", Texts.Language("system", "sv"));
        Assert.Equal("en", Texts.Language("xx", null));
        var t = Texts.Parse("{\"nl\":{\"Settings\":\"Instellingen\",\"Empty\":\"\"},\"de\":3}");
        Assert.Equal("Instellingen", t.For("nl")("Settings"));
        Assert.Equal("Empty", t.For("nl")("Empty"));
        Assert.Equal("Settings", t.For("fr")("Settings"));
        Assert.Equal("Settings", t.For("de")("Settings"));
        Assert.Equal("go2rtc reachable: 3 cameras", Texts.Fill("go2rtc reachable: {count} cameras", ("count", "3")));
    }

    [Fact]
    public void TheGeneratedCatalogueHasEveryTextOfTheCode()
    {
        var json = File.ReadAllText(Path.Combine(AppContext.BaseDirectory, "i18n.json"));
        var t = Texts.Parse(json);
        foreach (var lang in Texts.Languages.Where(l => l != "en"))
        {
            Assert.NotEqual("Start with Windows", t.For(lang)("Start with Windows"));
            Assert.NotEqual("Quit", t.For(lang)("Quit"));
        }
        // every text the core gives the app (labels of choices, states, the go2rtc check) is in the catalogue
        var nl = (JsonObject)JsonNode.Parse(json)!["nl"]!;
        var texts = new List<string>();
        foreach (var m in Labels.Choices.Values) texts.AddRange(m.Values);
        foreach (var s in new[] { "connecting", "connected", "refused", "closed" })
            texts.AddRange([Labels.State(s, false), Labels.State(s, true)]);
        foreach (var st in new[] { "ok", "not_set", "refused", "forbidden", "not_added", "unreachable" })
            foreach (var method in new[] { "helper", "mjpeg", "frames", "none" })
                texts.AddRange(Labels.Go2rtc(st, 2, "garden", st != "ok" || method != "none", method, "x").Lines.Select(l => l.Text));
        foreach (var x in texts) Assert.True(nl.ContainsKey(x), x);
    }
}

public class LabelsTests
{
    [Fact]
    public void ChoicesAndStates()
    {
        Assert.Equal("Top left", Labels.Choice("position", "top_left"));
        Assert.Equal("weird", Labels.Choice("position", "weird"));
        Assert.Equal("weird", Labels.Choice("unknown", "weird"));
        Assert.Equal("Connected to Home Assistant", Labels.State("connected", false));
        Assert.Equal("Connected to the MQTT broker", Labels.State("connected", true));
        Assert.Equal("Home Assistant refused the access token", Labels.State("auth_failed", false));
        Assert.Equal("Not connected", Labels.State("not_set", true));
        Assert.Equal(Labels.Level.Ok, Labels.StateLevel("connected"));
        Assert.Equal(Labels.Level.Warn, Labels.StateLevel("connecting"));
        Assert.Equal(Labels.Level.Bad, Labels.StateLevel("refused"));
    }

    [Fact]
    public void Go2rtcCheck()
    {
        var ok = Labels.Go2rtc("ok", 3, "garden", true, "helper", "garden_jpeg");
        Assert.Equal(Labels.Level.Ok, ok.Level);
        Assert.Equal("Pictures: moving via {name}", ok.Lines[1].Text);
        Assert.Equal(Labels.Level.Warn, Labels.Go2rtc("ok", 3, "garden", false, "", "").Level);
        Assert.Equal(Labels.Level.Warn, Labels.Go2rtc("ok", 3, "garden", true, "none", "").Level);
        Assert.Single(Labels.Go2rtc("ok", 3, "", true, "", "").Lines);
        Assert.Equal(Labels.Level.Warn, Labels.Go2rtc("not_added", 0, "", true, "", "").Level);
        Assert.Equal("go2rtc not reachable", Labels.Go2rtc("strange", 0, "", true, "", "").Lines[0].Text);
    }
}

public class ArgsTests
{
    [Fact]
    public void Arguments()
    {
        Assert.Equal(new AppArgs(true, false), AppArgs.Parse(["--AUTOSTART"]));
        Assert.Equal(new AppArgs(false, true), AppArgs.Parse([" --settings"]));
        Assert.Equal(new AppArgs(false, false), AppArgs.Parse([]));
        Assert.Equal("\"C:\\Program Files\\CamAlert\\CamAlert.exe\" --autostart",
                     AppArgs.RunCommand("C:\\Program Files\\CamAlert\\CamAlert.exe"));
    }

    [Fact]
    public void StartWithWindowsFollowsTheFolder()
    {
        const string Exe = @"C:\New\CamAlert\CamAlert.exe";
        Assert.False(AppArgs.RunsAnother(null, Exe)); // off stays off
        Assert.False(AppArgs.RunsAnother("", Exe));
        Assert.False(AppArgs.RunsAnother(AppArgs.RunCommand(Exe.ToLowerInvariant()), Exe));
        Assert.True(AppArgs.RunsAnother(AppArgs.RunCommand(@"C:\Old\CamAlert\CamAlert.exe"), Exe));
    }

    [Fact]
    public void ASecondStartOfAnotherVersionTakesOver()
    {
        Assert.Null(SecondStart.TakesOver([], "1.5.0"));
        Assert.Null(SecondStart.TakesOver([7], "1.5.0"));
        Assert.False(SecondStart.TakesOver([1], "1.5.0")); // 1.4: only the settings
        Assert.False(SecondStart.TakesOver(SecondStart.Message("1.5.0", false), "1.5.0"));
        Assert.True(SecondStart.TakesOver(SecondStart.Message("1.6.0", false), "1.5.0"));
        Assert.False(SecondStart.TakesOver(SecondStart.Message("1.6.0", true), "1.5.0")); // started by Windows
    }
}

public class WindowSizeTests
{
    /// <summary>#173: made at 125 %, shown at 150 %: the window kept 1074 pixels and the buttons fell off.</summary>
    [Theory]
    [InlineData(859, 518, 1.25, 1074, 648)]
    [InlineData(859, 518, 1.5, 1288, 777)]
    [InlineData(2560, 1440, 1.5, 3840, 2160)]
    [InlineData(646, 398, 1, 646, 398)]
    public void PixelsFollowTheScale(double w, double h, double scale, int pw, int ph)
        => Assert.Equal((pw, ph), Layout.PixelSize(w, h, scale));
}
