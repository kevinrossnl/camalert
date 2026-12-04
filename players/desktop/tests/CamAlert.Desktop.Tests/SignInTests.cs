// CamAlert - show IP cameras on your TV.
// Copyright (C) 2026 CamAlert developers. Licensed under the GNU GPL v2 (see LICENSE).
using System.Net;
using CamAlert.Desktop.Core;
using Xunit;

namespace CamAlert.Desktop.Tests;

/// <summary>Home Assistant's /auth endpoints without a network (like the fake of the web player tests).</summary>
internal sealed class FakeAuth : HttpMessageHandler
{
    public List<Dictionary<string, string>> Forms { get; } = [];
    public HashSet<string> Revoked { get; } = [];

    protected override async Task<HttpResponseMessage> SendAsync(HttpRequestMessage request, CancellationToken ct)
    {
        var form = System.Web.HttpUtility.ParseQueryString(await request.Content!.ReadAsStringAsync(ct));
        var d = form.AllKeys.ToDictionary(k => k!, k => form[k]!);
        if (request.RequestUri!.AbsolutePath == "/auth/revoke")
        {
            Revoked.Add(d["token"]);
            return new HttpResponseMessage(HttpStatusCode.OK);
        }
        Forms.Add(d);
        if (d["grant_type"] == "refresh_token" && Revoked.Contains(d["refresh_token"]))
            return new HttpResponseMessage(HttpStatusCode.BadRequest) { Content = new StringContent("{\"error\":\"invalid_grant\"}") };
        if (d["grant_type"] == "authorization_code" && d["code"] == "wrong")
            return new HttpResponseMessage(HttpStatusCode.BadRequest);
        var body = $"{{\"access_token\":\"access-{Forms.Count}\",\"expires_in\":1800"
                   + (d["grant_type"] == "authorization_code" ? $",\"refresh_token\":\"refresh-{Forms.Count}\"" : "") + "}";
        return new HttpResponseMessage(HttpStatusCode.OK) { Content = new StringContent(body) };
    }
}

public class SignInTests
{
    [Fact]
    public void UrlsAndCodes()
    {
        Assert.Equal("http://127.0.0.1:50123/", SignIn.ClientId("http://127.0.0.1:50123/auth"));
        var url = SignIn.AuthorizeUrl("http://192.168.1.20:8123/", "http://127.0.0.1:50123/auth", "s1");
        Assert.Equal("http://192.168.1.20:8123/auth/authorize?response_type=code&client_id=http%3A%2F%2F127.0.0.1%3A50123%2F"
                     + "&redirect_uri=http%3A%2F%2F127.0.0.1%3A50123%2Fauth&state=s1", url);
        Assert.Equal("c", SignIn.CodeFrom("http://127.0.0.1:1/auth?code=c&state=s1", "s1"));
        Assert.Throws<InvalidOperationException>(() => SignIn.CodeFrom("http://127.0.0.1:1/auth?code=c&state=other", "s1"));
        Assert.Throws<InvalidOperationException>(() => SignIn.CodeFrom("http://127.0.0.1:1/auth?error=access_denied&state=s1", "s1"));
        Assert.Matches("^[0-9a-f]{32}$", SignIn.NewState());
    }

    [Fact]
    public async Task TheWholeSignInThroughTheLoopbackListener()
    {
        var fake = new FakeAuth();
        using var ha = new HttpClient(fake);
        using var browser = new HttpClient();
        string? page = null;
        var t = await SignIn.Run(ha, "http://192.168.1.20:8123", url =>
        {
            // what Home Assistant does after the login: back to redirect_uri with the code and the state
            var q = System.Web.HttpUtility.ParseQueryString(new Uri(url).Query);
            Assert.Equal(SignIn.ClientId(q["redirect_uri"]!), q["client_id"]);
            _ = Task.Run(async () =>
            {
                await browser.GetAsync("http://127.0.0.1:" + new Uri(q["redirect_uri"]!).Port + "/favicon.ico");
                page = await browser.GetStringAsync($"{q["redirect_uri"]}?code=the-code&state={q["state"]}");
            });
        }, "<p>done</p>", TimeSpan.FromSeconds(20));
        Assert.Equal("refresh-1", t.RefreshToken);
        Assert.Equal("access-1", t.AccessToken);
        Assert.StartsWith("http://127.0.0.1:", t.ClientId);
        Assert.Equal("the-code", fake.Forms[0]["code"]);
        Assert.Equal(t.ClientId, fake.Forms[0]["client_id"]);
        for (var i = 0; i < 50 && page is null; i++) await Task.Delay(50);
        Assert.Equal("<p>done</p>", page);
    }

    [Fact]
    public async Task ExchangeRefusedAndRevoke()
    {
        var fake = new FakeAuth();
        using var ha = new HttpClient(fake);
        await Assert.ThrowsAsync<HttpRequestException>(() => SignIn.Exchange(ha, "http://ha", "http://127.0.0.1:1/", "wrong", DateTimeOffset.UtcNow));
        Assert.True(await SignIn.Revoke(ha, "http://ha", "refresh-x"));
        Assert.False(await SignIn.Revoke(ha, "http://ha", ""));
        Assert.Contains("refresh-x", fake.Revoked);
    }

    [Fact]
    public async Task TokensAreRefreshedAndARevokedSignInIsRefused()
    {
        var fake = new FakeAuth();
        using var ha = new HttpClient(fake);
        var now = DateTimeOffset.UtcNow;
        var conn = new Connection(Url: "http://ha", ClientId: "http://127.0.0.1:1/", RefreshToken: "rt");
        var src = new TokenSource(() => conn, ha, () => now);
        var refused = 0;
        src.Refused += () => refused++;
        src.Seed(new SignInTokens("http://127.0.0.1:1/", "rt", "seeded", now.AddMinutes(30)));
        Assert.Equal("seeded", await src.Token());
        Assert.Empty(fake.Forms);
        now = now.AddMinutes(29.5); // less than the margin left: a new one
        Assert.Equal("access-1", await src.Token());
        Assert.Equal("refresh_token", fake.Forms[0]["grant_type"]);
        Assert.Equal("access-1", src.Current);
        fake.Revoked.Add("rt");
        now = now.AddHours(1);
        Assert.Null(await src.Token());
        Assert.Equal(1, refused);
        // a pasted token is used as it is
        var pasted = new TokenSource(() => new Connection(Url: "http://ha", Token: "long-lived"), ha);
        Assert.Equal("long-lived", await pasted.Token());
        Assert.Null(await new TokenSource(() => new Connection(), ha).Token());
    }
}
