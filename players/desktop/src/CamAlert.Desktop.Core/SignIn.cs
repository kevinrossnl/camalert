// CamAlert - show IP cameras on your TV.
// Copyright (C) 2026 CamAlert developers. Licensed under the GNU GPL v2 (see LICENSE).
using System.Net;
using System.Net.Sockets;
using System.Security.Cryptography;
using System.Text;
using System.Text.Json.Nodes;

namespace CamAlert.Desktop.Core;

/// <summary>Tokens of a sign-in: the refresh token is kept (encrypted), access tokens (30 minutes) only in memory.</summary>
public sealed record SignInTokens(string ClientId, string RefreshToken, string AccessToken, DateTimeOffset Expires);

/// <summary>
/// Sign in with Home Assistant (#136, like the browser extension, players/web/core/signin.js): Home Assistant's own
/// login page (OAuth 2 authorization code, IndieAuth) in the default browser, so no long-lived token has to be
/// pasted. The redirect goes to a one-time listener on 127.0.0.1 (a loopback address is allowed as IndieAuth
/// client_id), which is also the client_id: nothing is hosted anywhere.
/// </summary>
public static class SignIn
{
    public static readonly TimeSpan RefreshMargin = TimeSpan.FromSeconds(60);

    /// <summary>The client_id for a redirect address: its origin with a "/" path.</summary>
    public static string ClientId(string redirectUrl)
    {
        var u = new Uri(redirectUrl);
        return $"{u.Scheme}://{u.Authority}/";
    }

    public static string AuthorizeUrl(string haUrl, string redirectUrl, string state)
        => $"{haUrl.TrimEnd('/')}/auth/authorize?response_type=code&client_id={Uri.EscapeDataString(ClientId(redirectUrl))}"
           + $"&redirect_uri={Uri.EscapeDataString(redirectUrl)}&state={Uri.EscapeDataString(state)}";

    /// <summary>The code of the answer; throws when the state differs or there is no code.</summary>
    public static string CodeFrom(string responseUrl, string state)
    {
        var q = System.Web.HttpUtility.ParseQueryString(new Uri(responseUrl).Query);
        if (string.IsNullOrEmpty(state) || q.Get("state") != state)
            throw new InvalidOperationException("the sign-in answer does not belong to this sign-in");
        var code = q.Get("code");
        if (string.IsNullOrEmpty(code)) throw new InvalidOperationException($"sign-in cancelled ({q.Get("error") ?? "no code"})");
        return code;
    }

    public static string NewState() => Convert.ToHexString(RandomNumberGenerator.GetBytes(16)).ToLowerInvariant();

    private static Task<HttpResponseMessage> Post(HttpClient http, string url, Dictionary<string, string> form, CancellationToken ct = default)
        => http.PostAsync(url, new FormUrlEncodedContent(form), ct);

    /// <summary>The code for tokens.</summary>
    public static async Task<SignInTokens> Exchange(HttpClient http, string haUrl, string clientId, string code, DateTimeOffset now)
    {
        using var r = await Post(http, $"{haUrl.TrimEnd('/')}/auth/token", new()
        {
            ["grant_type"] = "authorization_code", ["code"] = code, ["client_id"] = clientId,
        }).ConfigureAwait(false);
        if (!r.IsSuccessStatusCode) throw new HttpRequestException($"Home Assistant refused the sign-in (HTTP {(int)r.StatusCode})", null, r.StatusCode);
        var t = JsonNode.Parse(await r.Content.ReadAsStringAsync().ConfigureAwait(false));
        var access = Json.Str(t, "access_token");
        var refresh = Json.Str(t, "refresh_token");
        if (access.Length == 0 || refresh.Length == 0) throw new InvalidOperationException("Home Assistant sent no tokens");
        return new SignInTokens(clientId, refresh, access, now.AddSeconds(Json.Num(t, "expires_in", 1800)));
    }

    /// <summary>Signing out: Home Assistant forgets the refresh token. Never throws.</summary>
    public static async Task<bool> Revoke(HttpClient http, string haUrl, string refreshToken)
    {
        if (string.IsNullOrEmpty(refreshToken)) return false;
        try
        {
            using var r = await Post(http, $"{haUrl.TrimEnd('/')}/auth/revoke", new() { ["token"] = refreshToken }).ConfigureAwait(false);
            return r.IsSuccessStatusCode;
        }
        catch (Exception e) when (e is HttpRequestException or TaskCanceledException)
        {
            return false;
        }
    }

    /// <summary>
    /// The whole sign-in: a listener on a free loopback port, Home Assistant's login page opened with
    /// <paramref name="open"/> (the default browser), the code from the redirect, the tokens. The browser gets a short
    /// page that says it can be closed.
    /// </summary>
    public static async Task<SignInTokens> Run(HttpClient http, string haUrl, Action<string> open, string donePage,
                                               TimeSpan timeout, CancellationToken ct = default)
    {
        var listener = new TcpListener(IPAddress.Loopback, 0);
        listener.Start();
        try
        {
            var port = ((IPEndPoint)listener.LocalEndpoint).Port;
            var redirect = $"http://127.0.0.1:{port}/auth";
            var state = NewState();
            open(AuthorizeUrl(haUrl, redirect, state));
            using var cts = CancellationTokenSource.CreateLinkedTokenSource(ct);
            cts.CancelAfter(timeout);
            while (true)
            {
                using var client = await listener.AcceptTcpClientAsync(cts.Token).ConfigureAwait(false);
                await using var stream = client.GetStream();
                var line = await ReadRequestLine(stream, cts.Token).ConfigureAwait(false);
                var parts = line.Split(' ');
                if (parts.Length < 2 || parts[0] != "GET" || !parts[1].StartsWith("/auth", StringComparison.Ordinal))
                {
                    await Respond(stream, "404 Not Found", "", cts.Token).ConfigureAwait(false);
                    continue;
                }
                await Respond(stream, "200 OK", donePage, cts.Token).ConfigureAwait(false);
                var code = CodeFrom("http://127.0.0.1" + parts[1], state);
                return await Exchange(http, haUrl, ClientId(redirect), code, DateTimeOffset.UtcNow).ConfigureAwait(false);
            }
        }
        finally
        {
            listener.Stop();
        }
    }

    private static async Task<string> ReadRequestLine(Stream s, CancellationToken ct)
    {
        var buf = new byte[8192];
        var n = 0;
        while (n < buf.Length)
        {
            var r = await s.ReadAsync(buf.AsMemory(n), ct).ConfigureAwait(false);
            if (r <= 0) break;
            n += r;
            var text = Encoding.ASCII.GetString(buf, 0, n);
            var end = text.IndexOf("\r\n", StringComparison.Ordinal);
            if (end >= 0) return text[..end];
        }
        return Encoding.ASCII.GetString(buf, 0, n);
    }

    private static async Task Respond(Stream s, string status, string html, CancellationToken ct)
    {
        var body = Encoding.UTF8.GetBytes(html);
        var head = Encoding.ASCII.GetBytes($"HTTP/1.1 {status}\r\nContent-Type: text/html; charset=utf-8\r\n"
                                           + $"Content-Length: {body.Length}\r\nConnection: close\r\n\r\n");
        await s.WriteAsync(head, ct).ConfigureAwait(false);
        await s.WriteAsync(body, ct).ConfigureAwait(false);
    }
}

/// <summary>
/// The access token of the connection: a pasted long-lived token as it is, or one from the refresh token of a
/// sign-in, refreshed shortly before it expires (one request at a time). Refused (signed out in Home Assistant):
/// <see cref="Refused"/> is raised and null returned. A network error throws (try later).
/// </summary>
public sealed class TokenSource(Func<Connection> get, HttpClient http, Func<DateTimeOffset>? now = null)
{
    private readonly Func<DateTimeOffset> _now = now ?? (() => DateTimeOffset.UtcNow);
    private readonly SemaphoreSlim _gate = new(1, 1);
    private (string Token, DateTimeOffset Expires, string Rt)? _access;

    public event Action? Refused;

    /// <summary>Keeps the access token that came with the sign-in (saves one refresh).</summary>
    public void Seed(SignInTokens t) => _access = (t.AccessToken, t.Expires, t.RefreshToken);

    /// <summary>The current access token without asking Home Assistant (to keep it out of reports), or "".</summary>
    public string Current => _access?.Token ?? "";

    public async Task<string?> Token()
    {
        var c = get();
        if (c.RefreshToken.Length == 0) return c.Token.Length > 0 ? c.Token : null;
        await _gate.WaitAsync().ConfigureAwait(false);
        try
        {
            if (_access is { } a && a.Rt == c.RefreshToken && a.Expires - _now() > SignIn.RefreshMargin) return a.Token;
            using var r = await http.PostAsync($"{c.Url.TrimEnd('/')}/auth/token", new FormUrlEncodedContent(new Dictionary<string, string>
            {
                ["grant_type"] = "refresh_token", ["refresh_token"] = c.RefreshToken, ["client_id"] = c.ClientId,
            })).ConfigureAwait(false);
            if ((int)r.StatusCode is 400 or 401 or 403)
            {
                _access = null;
                Refused?.Invoke();
                return null;
            }
            if (!r.IsSuccessStatusCode) throw new HttpRequestException($"token refresh failed (HTTP {(int)r.StatusCode})");
            var t = JsonNode.Parse(await r.Content.ReadAsStringAsync().ConfigureAwait(false));
            _access = (Json.Str(t, "access_token"), _now().AddSeconds(Json.Num(t, "expires_in", 1800)), c.RefreshToken);
            return _access.Value.Token;
        }
        finally
        {
            _gate.Release();
        }
    }
}
