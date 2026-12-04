// CamAlert - show IP cameras on your TV.
// Copyright (C) 2026 CamAlert developers. Licensed under the GNU GPL v2 (see LICENSE).
using System.Net.WebSockets;
using System.Text;
using System.Text.Json.Nodes;

namespace CamAlert.Desktop.Core;

/// <summary>A way to Home Assistant: its WebSocket (<see cref="HaLink"/>) or an MQTT broker.</summary>
public interface ILink
{
    /// <summary>connecting, connected, auth_failed, closed</summary>
    string State { get; }

    /// <summary>Home Assistant refused the token: no new attempt until a new token (ip_ban_enabled counts each one).</summary>
    bool Refused { get; }

    bool Direct { get; }

    event Action<string>? StateChanged;

    void Start(Func<JsonObject> hello, Func<string, JsonObject?, Task<ApiAnswer>> onRequest);

    /// <summary>A new hello (name or go2rtc address changed): connect again at once.</summary>
    void Restart();

    void Stop();
}

/// <summary>
/// The Home Assistant WebSocket API, like the browser extension (players/web/core/transport.js HaSocket): sign in
/// with a long-lived access token, subscribe with <c>camalert/browser/connect</c> (Home Assistant then discovers the
/// player), answer each request event with <c>camalert/browser/reply</c>. Retries 1, 2, 5, 10, 30 s after an error;
/// never after Home Assistant refused the token.
/// </summary>
public sealed class HaLink : ILink
{
    public static readonly int[] Retry = [1, 2, 5, 10, 30];
    private readonly Uri _url;
    private readonly Func<Task<string?>> _token;
    private readonly Action<string, bool> _log;
    private readonly Func<Uri, CancellationToken, Task<WebSocket>> _connect;
    private Func<JsonObject> _hello = () => new JsonObject();
    private Func<string, JsonObject?, Task<ApiAnswer>> _onRequest = (_, _) => Task.FromResult(new ApiAnswer(404, new JsonObject()));
    private CancellationTokenSource? _run;
    private CancellationTokenSource? _session;
    private readonly SemaphoreSlim _sendLock = new(1, 1);
    private int _failures;

    /// <param name="url">ws(s)://host:8123/api/websocket</param>
    /// <param name="token">the access token (asked for at every login: a sign-in refreshes it)</param>
    /// <param name="log">log line (never with the token)</param>
    /// <param name="connect">opens the WebSocket (tests: an in-memory one)</param>
    public HaLink(Uri url, Func<Task<string?>> token, Action<string, bool> log,
                  Func<Uri, CancellationToken, Task<WebSocket>>? connect = null)
    {
        _url = url;
        _token = token;
        _log = log;
        _connect = connect ?? (async (u, ct) =>
        {
            var ws = new ClientWebSocket();
            ws.Options.KeepAliveInterval = TimeSpan.FromSeconds(20);
            await ws.ConnectAsync(u, ct).ConfigureAwait(false);
            return ws;
        });
    }

    /// <summary>ws(s)://host/api/websocket of a Home Assistant address http(s)://host.</summary>
    public static Uri SocketUrl(string haUrl)
        => new(System.Text.RegularExpressions.Regex.Replace(haUrl.TrimEnd('/'), "^http", "ws") + "/api/websocket");

    public string State { get; private set; } = "closed";
    public bool Refused { get; private set; }
    public bool Direct => false;
    public event Action<string>? StateChanged;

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
        Refused = false;
        _run?.Cancel();
        _run = new CancellationTokenSource();
        var token = _run.Token;
        _ = Task.Run(() => Loop(token));
    }

    public void Restart()
    {
        if (_run is null || _run.IsCancellationRequested || Refused) return;
        _session?.Cancel(); // the loop connects again at once
    }

    public void Stop()
    {
        _run?.Cancel();
        _session?.Cancel();
        SetState("closed");
    }

    private async Task Loop(CancellationToken run)
    {
        while (!run.IsCancellationRequested && !Refused)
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
            catch (Exception e) when (e is WebSocketException or IOException or System.Text.Json.JsonException
                                          or InvalidOperationException or HttpRequestException)
            {
                _log("Home Assistant: " + e.Message, true);
            }
            if (run.IsCancellationRequested || Refused) break;
            if (State != "auth_failed") SetState("connecting");
            if (restarted) continue;
            var wait = Retry[Math.Min(_failures, Retry.Length - 1)];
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
        using var ws = await _connect(_url, ct).ConfigureAwait(false);
        var nextId = 1;
        var subId = -1;
        while (!ct.IsCancellationRequested)
        {
            var msg = await Receive(ws, ct).ConfigureAwait(false);
            if (msg is null) return; // closed
            switch (Json.Str(msg, "type"))
            {
                case "auth_required":
                {
                    var token = await _token().ConfigureAwait(false);
                    if (string.IsNullOrEmpty(token))
                    {
                        SetState("auth_failed");
                        return;
                    }
                    await Send(ws, new JsonObject { ["type"] = "auth", ["access_token"] = token }, ct).ConfigureAwait(false);
                    break;
                }
                case "auth_invalid":
                    _log("Home Assistant refused the login", true);
                    Refused = true;
                    SetState("auth_failed");
                    return;
                case "auth_ok":
                {
                    _failures = 0;
                    subId = nextId++;
                    var hello = _hello();
                    hello["type"] = "camalert/browser/connect";
                    hello["id"] = subId;
                    await Send(ws, hello, ct).ConfigureAwait(false);
                    break;
                }
                case "result":
                    if ((int)Json.Num(msg, "id", -2) == subId)
                    {
                        if (Json.Bool(msg, "success")) SetState("connected");
                        else
                        {
                            _log("Home Assistant: " + (Json.Str(msg["error"], "message") is { Length: > 0 } m ? m : "failed"), true);
                            return;
                        }
                    }
                    break;
                case "event":
                    if ((int)Json.Num(msg, "id", -2) == subId && msg["event"] is JsonObject ev && Json.Str(ev, "type") == "request")
                    {
                        var requestId = ev["id"]?.DeepClone();
                        var action = Json.Str(ev, "action");
                        var parameters = ev["params"] as JsonObject;
                        var id = nextId++;
                        _ = Task.Run(async () =>
                        {
                            var answer = await _onRequest(action, (JsonObject?)parameters?.DeepClone()).ConfigureAwait(false);
                            await Send(ws, new JsonObject
                            {
                                ["id"] = id, ["type"] = "camalert/browser/reply", ["request_id"] = requestId,
                                ["code"] = answer.Code, ["body"] = answer.Body,
                            }, ct).ConfigureAwait(false);
                        }, ct);
                    }
                    break;
            }
        }
    }

    private async Task Send(WebSocket ws, JsonObject msg, CancellationToken ct)
    {
        var bytes = Encoding.UTF8.GetBytes(msg.ToJsonString());
        await _sendLock.WaitAsync(ct).ConfigureAwait(false);
        try
        {
            if (ws.State == WebSocketState.Open)
                await ws.SendAsync(bytes, WebSocketMessageType.Text, true, ct).ConfigureAwait(false);
        }
        finally
        {
            _sendLock.Release();
        }
    }

    private static async Task<JsonObject?> Receive(WebSocket ws, CancellationToken ct)
    {
        var buffer = new byte[16384];
        using var ms = new MemoryStream();
        while (true)
        {
            var r = await ws.ReceiveAsync(buffer, ct).ConfigureAwait(false);
            if (r.MessageType == WebSocketMessageType.Close) return null;
            ms.Write(buffer, 0, r.Count);
            if (ms.Length > 16 * 1024 * 1024) throw new InvalidOperationException("message too large");
            if (r.EndOfMessage) break;
        }
        try
        {
            return JsonNode.Parse(ms.ToArray()) as JsonObject ?? new JsonObject();
        }
        catch (System.Text.Json.JsonException)
        {
            return new JsonObject(); // ignored
        }
    }
}
