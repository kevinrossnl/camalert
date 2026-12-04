// CamAlert - show IP cameras on your TV.
// Copyright (C) 2026 CamAlert developers. Licensed under the GNU GPL v2 (see LICENSE).
using System.Net.Sockets;
using System.Net.WebSockets;
using System.Text;
using System.Text.Json;
using System.Text.Json.Nodes;

namespace CamAlert.Desktop.Core;

/// <summary>MQTT 3.1.1 packets (a port of players/web/core/mqtt.js; checked against it by the contract tests).</summary>
public static class MqttCodec
{
    public static readonly byte[] Ping = [0xC0, 0];
    public static readonly byte[] Disconnect = [0xE0, 0];

    private static List<byte> Len(int n)
    {
        var o = new List<byte>();
        do
        {
            var b = n % 128;
            n /= 128;
            if (n > 0) b |= 0x80;
            o.Add((byte)b);
        } while (n > 0);
        return o;
    }

    private static List<byte> Str(string s) => Str(Encoding.UTF8.GetBytes(s));

    private static List<byte> Str(byte[] b) => [(byte)(b.Length >> 8), (byte)(b.Length & 0xFF), .. b];

    private static byte[] Packet(int head, List<byte> body) => [(byte)head, .. Len(body.Count), .. body];

    /// <summary>CONNECT: clean session, retained last will (QoS 0).</summary>
    public static byte[] Connect(string clientId, string? user = null, string? password = null, string? willTopic = null,
                                 string willPayload = "offline", int keepalive = 60)
    {
        var flags = 0x02;
        var payload = Str(clientId);
        if (!string.IsNullOrEmpty(willTopic))
        {
            flags |= 0x04 | 0x20;
            payload.AddRange(Str(willTopic));
            payload.AddRange(Str(willPayload));
        }
        if (!string.IsNullOrEmpty(user))
        {
            flags |= 0x80;
            payload.AddRange(Str(user));
            if (!string.IsNullOrEmpty(password))
            {
                flags |= 0x40;
                payload.AddRange(Str(password));
            }
        }
        var body = Str("MQTT");
        body.AddRange([4, (byte)flags, (byte)(keepalive >> 8), (byte)(keepalive & 0xFF)]);
        body.AddRange(payload);
        return Packet(0x10, body);
    }

    public static byte[] Publish(string topic, string payload, bool retain = false)
    {
        var body = Str(topic);
        body.AddRange(Encoding.UTF8.GetBytes(payload));
        return Packet(0x30 | (retain ? 1 : 0), body);
    }

    public static byte[] Subscribe(int packetId, IEnumerable<string> topics)
    {
        var body = new List<byte> { (byte)(packetId >> 8), (byte)(packetId & 0xFF) };
        foreach (var t in topics)
        {
            body.AddRange(Str(t));
            body.Add(0);
        }
        return Packet(0x82, body);
    }

    /// <summary>The complete packets of a buffer and the rest.</summary>
    public static (List<(int Type, int Flags, byte[] Body)> Packets, byte[] Remainder) Split(byte[] buffer)
    {
        var packets = new List<(int, int, byte[])>();
        var i = 0;
        while (buffer.Length - i >= 2)
        {
            var mult = 1;
            var length = 0;
            var j = i + 1;
            var done = false;
            while (j < buffer.Length)
            {
                var b = buffer[j++];
                length += (b & 0x7F) * mult;
                mult *= 128;
                if ((b & 0x80) == 0)
                {
                    done = true;
                    break;
                }
            }
            if (!done || buffer.Length - j < length) break;
            packets.Add((buffer[i] >> 4, buffer[i] & 0x0F, buffer[j..(j + length)]));
            i = j + length;
        }
        return (packets, buffer[i..]);
    }

    public static (string Topic, string Payload) ParsePublish(int flags, byte[] body)
    {
        var n = (body[0] << 8) | body[1];
        var topic = Encoding.UTF8.GetString(body, 2, n);
        var rest = 2 + n;
        if (((flags >> 1) & 0x03) != 0) rest += 2; // QoS > 0 has a packet id
        return (topic, Encoding.UTF8.GetString(body, rest, body.Length - rest));
    }

    /// <summary>The parameters of a show command: "front_door" or JSON {cam, sec, mode, priority, label}.</summary>
    public static JsonObject ShowParams(string? payload)
    {
        var text = (payload ?? "").Trim();
        if (text.StartsWith('{'))
        {
            JsonObject? d;
            try
            {
                d = JsonNode.Parse(text) as JsonObject;
            }
            catch (JsonException)
            {
                return [];
            }
            if (d is null) return [];
            var o = new JsonObject();
            foreach (var k in new[] { "cam", "sec", "mode", "priority", "label" })
            {
                if (d[k] is JsonNode v) o[k] = v is JsonValue jv && jv.TryGetValue(out string? s) ? s : JsString(v);
            }
            return o;
        }
        return text.Length > 0 ? new JsonObject { ["cam"] = text } : [];
    }

    /// <summary>String(v) of JavaScript for a JSON value.</summary>
    private static string JsString(JsonNode v) => v switch
    {
        JsonValue b when b.TryGetValue(out bool x) => x ? "true" : "false",
        JsonValue n when n.TryGetValue(out double d) => d.ToString("R", System.Globalization.CultureInfo.InvariantCulture),
        JsonArray a => string.Join(",", a.Select(x => x is null ? "" : x is JsonValue xv && xv.TryGetValue(out string? s) ? s : JsString(x))),
        _ => "[object Object]",
    };

    private static JsonNode? Sorted(JsonNode? v) => v switch
    {
        JsonObject o => new JsonObject(o.OrderBy(kv => kv.Key, StringComparer.Ordinal)
                                        .Select(kv => new KeyValuePair<string, JsonNode?>(kv.Key, Sorted(kv.Value)))),
        JsonArray a => new JsonArray(a.Select(Sorted).ToArray()),
        _ => v?.DeepClone(),
    };

    private static readonly JsonSerializerOptions Compact = new()
    {
        Encoder = System.Text.Encodings.Web.JavaScriptEncoder.UnsafeRelaxedJsonEscaping,
    };

    /// <summary>Home Assistant discovery messages (topic, JSON): a button per camera, mosaic, hide, on screen, DND.</summary>
    public static List<(string Topic, string Payload)> Discovery(string node, string name, IEnumerable<(string Cam, string Title)> cameras,
                                                                  string model, string prefix = "camalert", string @base = "homeassistant")
    {
        var avail = $"{prefix}/{node}/availability";
        var o = new List<(string, string)>();
        void Add(string kind, string oid, JsonObject conf)
        {
            conf["unique_id"] = $"camalert_{node}_{oid}";
            conf["object_id"] = $"camalert_{node}_{oid}";
            conf["availability_topic"] = avail;
            conf["device"] = new JsonObject
            {
                ["identifiers"] = new JsonArray($"camalert_{node}"), ["name"] = name, ["manufacturer"] = "CamAlert", ["model"] = model,
            };
            o.Add(($"{@base}/{kind}/camalert_{node}/{oid}/config", Sorted(conf)!.ToJsonString(Compact)));
        }
        foreach (var (cam, title) in cameras)
        {
            Add("button", $"show_{cam}", new JsonObject
            {
                ["name"] = $"Show {title}", ["icon"] = "mdi:cctv", ["command_topic"] = $"{prefix}/{node}/show", ["payload_press"] = cam,
            });
        }
        Add("button", "mosaic", new JsonObject
        {
            ["name"] = "Mosaic", ["icon"] = "mdi:view-grid", ["command_topic"] = $"{prefix}/{node}/mosaic", ["payload_press"] = "",
        });
        Add("button", "hide", new JsonObject
        {
            ["name"] = "Hide camera", ["icon"] = "mdi:close-box", ["command_topic"] = $"{prefix}/{node}/hide", ["payload_press"] = "",
        });
        Add("sensor", "on_screen", new JsonObject
        {
            ["name"] = "Camera on screen", ["icon"] = "mdi:television", ["state_topic"] = $"{prefix}/{node}/state",
        });
        Add("switch", "dnd", new JsonObject
        {
            ["name"] = "Do not disturb", ["icon"] = "mdi:bell-off", ["command_topic"] = $"{prefix}/{node}/dnd/set",
            ["state_topic"] = $"{prefix}/{node}/dnd", ["payload_on"] = "ON", ["payload_off"] = "OFF",
        });
        return o;
    }

    /// <summary>A discovery config of this node for a camera that is gone (#116).</summary>
    public static bool Stale(string topic, string node, IReadOnlySet<string> cameras)
    {
        var p = topic.Split('/');
        if (p.Length != 5 || p[2] != $"camalert_{node}" || p[4] != "config") return false;
        return p[1] == "button" && p[3].StartsWith("show_", StringComparison.Ordinal) && !cameras.Contains(p[3][5..]);
    }
}

/// <summary>
/// MQTT instead of Home Assistant's WebSocket (#131): the same topics as the other players
/// (camalert/&lt;node&gt;/show, mosaic, hide, dnd/set; publishes state, dnd, availability) and Home Assistant MQTT
/// discovery. The broker is reached over plain MQTT (mqtt://host:1883, like the TV players) or over WebSocket
/// (ws(s)://host:port/path, like the browser extension). Pictures come straight from go2rtc.
/// </summary>
public sealed class MqttLink : ILink
{
    public const string Model = "Desktop player";
    private readonly Uri _url;
    private readonly string _user;
    private readonly Func<string> _password;
    private readonly Func<Task<List<(string, string)>>> _cameras;
    private readonly Func<string> _screen;
    private readonly Func<bool> _dnd;
    private readonly Action<string, bool> _log;
    private Func<JsonObject> _hello = () => new JsonObject();
    private Func<string, JsonObject?, Task<ApiAnswer>> _onRequest = (_, _) => Task.FromResult(new ApiAnswer(404, []));
    private CancellationTokenSource? _run;
    private CancellationTokenSource? _session;
    private Func<byte[], Task>? _send;
    private readonly Dictionary<string, string> _last = [];
    private readonly HashSet<string> _seen = [];
    private HashSet<string>? _cams;
    private int _failures;

    public MqttLink(Uri url, string user, Func<string> password, Func<Task<List<(string, string)>>> cameras,
                    Func<string> screen, Func<bool> dnd, Action<string, bool> log)
    {
        _url = url;
        _user = user;
        _password = password;
        _cameras = cameras;
        _screen = screen;
        _dnd = dnd;
        _log = log;
    }

    public string State { get; private set; } = "closed";
    public bool Refused => false;
    public bool Direct => true;
    public event Action<string>? StateChanged;

    private string Node => Json.Str(_hello(), "browser_id");
    private string Prefix => $"camalert/{Node}/";

    private void SetState(string s)
    {
        if (s == State) return;
        State = s;
        StateChanged?.Invoke(s);
    }

    public void Start(Func<JsonObject> hello, Func<string, JsonObject?, Task<ApiAnswer>> onRequest)
    {
        _hello = hello;
        _onRequest = onRequest;
        _run?.Cancel();
        _run = new CancellationTokenSource();
        var t = _run.Token;
        _ = Task.Run(() => Loop(t));
    }

    public void Restart() => _session?.Cancel();

    public void Stop()
    {
        if (_send is { } send) _ = send(MqttCodec.Publish(Prefix + "availability", "offline", true)).ContinueWith(_ => send(MqttCodec.Disconnect));
        _run?.Cancel();
        _session?.Cancel();
        SetState("closed");
    }

    private async Task Loop(CancellationToken run)
    {
        while (!run.IsCancellationRequested)
        {
            _session = CancellationTokenSource.CreateLinkedTokenSource(run);
            var restarted = false;
            try
            {
                await Session(_session.Token).ConfigureAwait(false);
            }
            catch (OperationCanceledException)
            {
                restarted = !run.IsCancellationRequested;
            }
            catch (Exception e) when (e is WebSocketException or IOException or SocketException or InvalidOperationException)
            {
                _log("MQTT: " + e.Message, true);
            }
            _send = null;
            if (run.IsCancellationRequested) break;
            if (State != "auth_failed") SetState("connecting");
            if (restarted) continue;
            var wait = HaLink.Retry[Math.Min(_failures, HaLink.Retry.Length - 1)];
            _failures++;
            try
            {
                await Task.Delay(TimeSpan.FromSeconds(wait), run).ConfigureAwait(false);
            }
            catch (OperationCanceledException)
            {
                break;
            }
        }
    }

    private async Task Session(CancellationToken ct)
    {
        SetState("connecting");
        var gate = new SemaphoreSlim(1, 1);
        Func<CancellationToken, Task<byte[]?>> receive;
        IDisposable conn;
        if (_url.Scheme is "ws" or "wss")
        {
            var ws = new ClientWebSocket();
            ws.Options.AddSubProtocol("mqtt");
            await ws.ConnectAsync(_url, ct).ConfigureAwait(false);
            conn = ws;
            _send = async b =>
            {
                await gate.WaitAsync(ct).ConfigureAwait(false);
                try { if (ws.State == WebSocketState.Open) await ws.SendAsync(b, WebSocketMessageType.Binary, true, ct).ConfigureAwait(false); }
                finally { gate.Release(); }
            };
            var buf = new byte[65536];
            receive = async c =>
            {
                var r = await ws.ReceiveAsync(buf, c).ConfigureAwait(false);
                return r.MessageType == WebSocketMessageType.Close ? null : buf[..r.Count];
            };
        }
        else
        {
            var tcp = new TcpClient();
            await tcp.ConnectAsync(_url.Host, _url.IsDefaultPort || _url.Port <= 0 ? 1883 : _url.Port, ct).ConfigureAwait(false);
            var stream = tcp.GetStream();
            conn = tcp;
            _send = async b =>
            {
                await gate.WaitAsync(ct).ConfigureAwait(false);
                try { await stream.WriteAsync(b, ct).ConfigureAwait(false); }
                finally { gate.Release(); }
            };
            var buf = new byte[65536];
            receive = async c =>
            {
                var n = await stream.ReadAsync(buf, c).ConfigureAwait(false);
                return n <= 0 ? null : buf[..n];
            };
        }
        using (conn)
        {
            var send = _send;
            await send(MqttCodec.Connect($"camalert-{Node}", _user, _password(), Prefix + "availability")).ConfigureAwait(false);
            var buffer = Array.Empty<byte>();
            using var ticker = new PeriodicTimer(TimeSpan.FromSeconds(1));
            var pings = 0;
            _ = Task.Run(async () =>
            {
                while (await ticker.WaitForNextTickAsync(ct).ConfigureAwait(false))
                {
                    if (State != "connected") continue;
                    await Tick(send).ConfigureAwait(false);
                    pings = (pings + 1) % 30;
                    if (pings == 0) await send(MqttCodec.Ping).ConfigureAwait(false);
                }
            }, ct);
            while (!ct.IsCancellationRequested)
            {
                var chunk = await receive(ct).ConfigureAwait(false);
                if (chunk is null) return;
                var (packets, rest) = MqttCodec.Split([.. buffer, .. chunk]);
                buffer = rest;
                foreach (var (type, flags, body) in packets)
                {
                    if (type == 2 && !await ConnAck(body, send).ConfigureAwait(false)) return;
                    if (type == 3)
                    {
                        var (topic, payload) = MqttCodec.ParsePublish(flags, body);
                        await OnPublish(topic, payload, send).ConfigureAwait(false);
                    }
                }
            }
        }
    }

    private async Task<bool> ConnAck(byte[] body, Func<byte[], Task> send)
    {
        var rc = body.Length > 1 ? body[1] : 255;
        if (rc != 0)
        {
            _log($"MQTT broker refused the connection (code {rc})", true);
            if (rc is 4 or 5) SetState("auth_failed");
            return false;
        }
        _failures = 0;
        _last.Clear();
        _seen.Clear();
        await send(MqttCodec.Publish(Prefix + "availability", "online", true)).ConfigureAwait(false);
        var topics = new[] { "show", "mosaic", "hide", "dnd/set" }.Select(t => Prefix + t).ToList();
        topics.Add($"homeassistant/+/camalert_{Node}/+/config");
        await send(MqttCodec.Subscribe(1, topics)).ConfigureAwait(false);
        SetState("connected");
        await Tick(send).ConfigureAwait(false);
        await Announce().ConfigureAwait(false);
        return true;
    }

    private async Task Tick(Func<byte[], Task> send)
    {
        var now = new Dictionary<string, string> { ["state"] = _screen() is { Length: > 0 } s ? s : "none", ["dnd"] = _dnd() ? "ON" : "OFF" };
        foreach (var (k, v) in now)
        {
            if (_last.GetValueOrDefault(k) == v) continue;
            await send(MqttCodec.Publish(Prefix + k, v, true)).ConfigureAwait(false);
            _last[k] = v;
        }
    }

    /// <summary>Home Assistant discovery for the current camera list (after connecting and after a settings change).</summary>
    public async Task Announce()
    {
        if (State != "connected" || _send is not { } send) return;
        List<(string, string)> cams;
        try
        {
            cams = await _cameras().ConfigureAwait(false);
        }
        catch (Exception e) when (e is HttpRequestException or TaskCanceledException or JsonException)
        {
            _log($"MQTT discovery: camera list failed ({e.Message})", true);
            return;
        }
        _cams = cams.Select(c => c.Item1).ToHashSet();
        var name = Json.Str(_hello(), "name") is { Length: > 0 } n ? n : $"CamAlert {Node[^4..]}";
        foreach (var (topic, payload) in MqttCodec.Discovery(Node, name, cams, Model))
            await send(MqttCodec.Publish(topic, payload, true)).ConfigureAwait(false);
        foreach (var topic in _seen.ToList())
        {
            if (MqttCodec.Stale(topic, Node, _cams)) await send(MqttCodec.Publish(topic, "", true)).ConfigureAwait(false);
        }
    }

    private async Task OnPublish(string topic, string payload, Func<byte[], Task> send)
    {
        if (topic.StartsWith("homeassistant/", StringComparison.Ordinal))
        {
            if (payload.Length == 0) return;
            _seen.Add(topic);
            if (_cams is not null && MqttCodec.Stale(topic, Node, _cams)) await send(MqttCodec.Publish(topic, "", true)).ConfigureAwait(false);
            return;
        }
        if (!topic.StartsWith(Prefix, StringComparison.Ordinal)) return;
        var action = topic[Prefix.Length..];
        ApiAnswer? o = null;
        switch (action)
        {
            case "show":
                o = await _onRequest("show", MqttCodec.ShowParams(payload)).ConfigureAwait(false);
                break;
            case "mosaic":
                o = await _onRequest("mosaic", payload.Trim().Length > 0 ? new JsonObject { ["cam"] = payload.Trim() } : []).ConfigureAwait(false);
                break;
            case "hide":
                o = await _onRequest("hide", []).ConfigureAwait(false);
                break;
            case "dnd/set":
                var on = payload.Trim().ToUpperInvariant();
                if (on is "ON" or "OFF")
                    o = await _onRequest("dnd", new JsonObject { ["on"] = on == "ON" ? "true" : "false" }).ConfigureAwait(false);
                await Tick(send).ConfigureAwait(false);
                break;
        }
        if (o is { Code: not 200 }) _log($"MQTT {action}: {(Json.Str(o.Body, "error") is { Length: > 0 } err ? err : o.Code.ToString())}", true);
    }
}
