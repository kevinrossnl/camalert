// CamAlert - show IP cameras on your TV.
// Copyright (C) 2026 CamAlert developers. Licensed under the GNU GPL v2 (see LICENSE).
using System.Text.Json.Nodes;
using CamAlert.Desktop.Core;
using Xunit;

namespace CamAlert.Desktop.Tests;

/// <summary>A clock that never fires (the table has no time steps) at a fixed time.</summary>
internal sealed class FixedClock(double now) : IClock
{
    public double Now => now;

    public IDisposable After(TimeSpan delay, Action action) => new Nothing();

    private sealed class Nothing : IDisposable
    {
        public void Dispose()
        {
        }
    }
}

/// <summary>Records the view calls like the JS table does.</summary>
internal sealed class RecordingView : IView
{
    public List<JsonArray> Calls { get; } = [];

    private static JsonArray Cams(IReadOnlyList<string>? c) => new(c?.Select(x => (JsonNode)x).ToArray() ?? []);

    public void Window(IReadOnlyList<string> cams, string mode, string priority, string? label, int seconds)
        => Calls.Add(new JsonArray("window", Cams(cams), mode, priority, label, seconds));

    public void Mosaic(IReadOnlyList<string>? cams, int seconds)
        => Calls.Add(new JsonArray("mosaic", cams is null ? null : Cams(cams), seconds));

    public void Notification(string cam, string priority, string? label, int seconds)
        => Calls.Add(new JsonArray("notification", cam, priority, label, seconds));

    public void Hide() => Calls.Add(new JsonArray("hide"));

    public void Chime() => Calls.Add(new JsonArray("chime"));

    public void Toast(string code) => Calls.Add(new JsonArray("toast", code));
}

internal sealed class TablePlayer : IApiPlayer
{
    private readonly List<string> _lines = [];
    private readonly JsonArray _cameras;

    public TablePlayer(JsonObject settings, JsonArray cameras, IView view, double now)
    {
        Store = new PlayerStore(new JsonObject { ["id"] = "pc0123456789ab", ["name"] = "Desk", ["settings"] = settings }, _ => { });
        Controller = new Controller(() => Store, view, new FixedClock(now));
        _cameras = cameras;
    }

    public PlayerStore Store { get; }
    public Controller Controller { get; }
    public bool Mqtt => false;
    public string Browser => "?"; // browserName() of the JS reference under Node

    public (string Id, string Name) Node() => (Store.Id, Store.Name);

    public bool Configured() => Store.Str("server").Length > 0;

    public Task<JsonArray> Cameras() => Task.FromResult((JsonArray)_cameras.DeepClone());

    public IReadOnlyList<string> LogTail(int n) => _lines.Skip(Math.Max(0, _lines.Count - n)).ToList();

    public void Log(string message, bool error = false) => _lines.Add(message);
}

/// <summary>The desktop player answers Home Assistant exactly like the browser player's JS core (the reference):
/// players/desktop/tests/contract/browser_api.json, written by browser_api.mjs from players/web/core.</summary>
public class ContractTests
{
    private static readonly JsonObject Table =
        (JsonObject)JsonNode.Parse(File.ReadAllText(Path.Combine(AppContext.BaseDirectory, "browser_api.json")))!;

    public static IEnumerable<object[]> Cases()
        => Table["cases"]!.AsArray().Select(c => new object[] { (string)c!["name"]! });

    [Theory]
    [MemberData(nameof(Cases))]
    public async Task SameAnswersAsTheReference(string name)
    {
        var c = Table["cases"]!.AsArray().First(x => (string)x!["name"]! == name)!;
        var view = new RecordingView();
        var player = new TablePlayer((JsonObject)c["settings"]!.DeepClone(), (JsonArray)Table["cameras"]!, view,
                                     (double)Table["now"]!);
        var i = 0;
        foreach (var step in c["steps"]!.AsArray())
        {
            var before = view.Calls.Count;
            var r = await BrowserApi.Handle(player, (string)step!["action"]!, step["params"]!.DeepClone() as JsonObject);
            var where = $"{name} step {i} {(string)step["action"]!}";
            Assert.True((int)step["code"]! == r.Code, $"{where}: code {r.Code}, want {step["code"]}");
            Assert.True(JsonNode.DeepEquals(step["body"], r.Body), $"{where}: body {r.Body.ToJsonString()}, want {step["body"]!.ToJsonString()}");
            var calls = new JsonArray(view.Calls.Skip(before).Select(x => (JsonNode)x.DeepClone()).ToArray());
            Assert.True(JsonNode.DeepEquals(step["calls"], calls), $"{where}: calls {calls.ToJsonString()}, want {step["calls"]!.ToJsonString()}");
            i++;
        }
    }

    [Fact]
    public void CamerasOfAStreamListAsTheReference()
    {
        foreach (var p in Table["pictures"]!.AsArray())
        {
            var name = (string)p!["name"]!;
            var info = Pictures.Info(p["data"], (string)p["ready"]!);
            Assert.True(JsonNode.DeepEquals(p["names"], new JsonArray(info.Names.Select(x => (JsonNode)x).ToArray())), name);
            Assert.Equal(p["composites"]!.AsArray().Select(x => (string)x!), info.Composites.OrderBy(x => x, StringComparer.Ordinal));
            Assert.Equal(Dict(p["talks"]), info.Talks.OrderBy(kv => kv.Key).ToList());
            Assert.Equal(Dict(p["helpers"]), info.Helpers.OrderBy(kv => kv.Key).ToList());
            Assert.Equal(p["overview"]!.AsArray().Select(x => (string)x!), Pictures.Overview(info));
        }
        foreach (var t in Table["titles"]!.AsArray())
        {
            var titles = Pictures.ParseTitles((string)t!["text"]!);
            Assert.Equal(Dict(t["titles"]), titles.OrderBy(kv => kv.Key).ToList());
            Assert.Equal((string)t["front_door"]!, Pictures.TitleFor("front_door", titles));
            Assert.Equal((string)t["garden_cam"]!, Pictures.TitleFor("garden-cam_2", titles));
        }
        foreach (var r in Table["ready"]!.AsArray())
        {
            var text = (string)r!["text"]!;
            Assert.Equal(Dict(r["ready"]), Pictures.ParseReady(text).OrderBy(kv => kv.Key).ToList());
            Assert.Equal((string)r["with"]!, Pictures.WithHelpers(text, new Dictionary<string, string>
            {
                ["front_door"] = "front_door_jpeg", ["z"] = "z_jpeg",
            }));
        }
    }

    [Fact]
    public void ReportAsTheReference()
    {
        var r = (JsonObject)Table["report"]!;
        foreach (var pair in r["scrub"]!.AsArray())
            Assert.Equal((string)pair![1]!, Report.Scrub((string)pair[0]!));
        var built = Report.Build((JsonObject)r["status"]!.DeepClone(), (JsonObject)r["settings"]!.DeepClone(),
                                 r["log"]!.AsArray().Select(x => (string)x!), (JsonObject)r["extra"]!.DeepClone(), (double)Table["now"]!);
        Assert.True(JsonNode.DeepEquals(r["report"], built), built.ToJsonString());
        Assert.Equal(r["summary"]!.AsArray().Select(x => (string)x!), Report.Summary(built));
        Assert.Equal((string)r["url"]!, Report.IssueUrl(built));
        Assert.Equal((string)r["text"]!, Report.Text(built));
    }

    [Fact]
    public void MqttAsTheReference()
    {
        var m = (JsonObject)Table["mqtt"]!;
        static string Hex(byte[] b) => Convert.ToHexString(b).ToLowerInvariant();
        var c = m["connect"]!.AsArray().Select(x => (string)x!).ToList();
        Assert.Equal(c[0], Hex(MqttCodec.Connect("camalert-pc1")));
        Assert.Equal(c[1], Hex(MqttCodec.Connect("camalert-pc1", "u", "p", "camalert/pc1/availability")));
        Assert.Equal(c[2], Hex(MqttCodec.Connect("c", "u")));
        var p = m["publish"]!.AsArray().Select(x => (string)x!).ToList();
        Assert.Equal(p[0], Hex(MqttCodec.Publish("t", "")));
        Assert.Equal(p[1], Hex(MqttCodec.Publish("camalert/pc1/state", new string('x', 200), true)));
        Assert.Equal((string)m["subscribe"]!, Hex(MqttCodec.Subscribe(1, ["camalert/pc1/show", "homeassistant/+/camalert_pc1/+/config"])));
        var split = MqttCodec.Split(Convert.FromHexString((string)m["split"]!["input"]!));
        Assert.Equal(m["split"]!["packets"]!.AsArray().Select(x => $"{x![0]}/{x[1]}/{x[2]}"),
                     split.Packets.Select(x => $"{x.Type}/{x.Flags}/{Hex(x.Body)}"));
        Assert.Equal((string)m["split"]!["rest"]!, Hex(split.Remainder));
        var (topic, payload) = MqttCodec.ParsePublish(2, Convert.FromHexString((string)m["qos1"]!["body"]!));
        Assert.Equal((string)m["qos1"]!["parsed"]!["topic"]!, topic);
        Assert.Equal((string)m["qos1"]!["parsed"]!["payload"]!, payload);
        foreach (var x in m["show"]!.AsArray())
            Assert.True(JsonNode.DeepEquals(x![1], MqttCodec.ShowParams((string)x[0]!)), (string)x[0]!);
        var disc = MqttCodec.Discovery("pc1", "Desk", [("front_door", "Front door"), ("garden", "Garden")], "Browser player");
        Assert.Equal(m["discovery"]!.AsArray().Select(x => $"{x![0]} {x[1]}"), disc.Select(x => $"{x.Topic} {x.Payload}"));
        foreach (var x in m["stale"]!.AsArray())
            Assert.Equal((bool)x![1]!, MqttCodec.Stale((string)x[0]!, "pc1", new HashSet<string> { "garden" }));
    }

    private static List<KeyValuePair<string, string>> Dict(JsonNode? o)
        => o!.AsObject().Select(kv => new KeyValuePair<string, string>(kv.Key, (string)kv.Value!)).OrderBy(kv => kv.Key).ToList();
}
