// Sign-in of the browser extension with Home Assistant (#136): the login address, the answer, the tokens and
// their refresh, against the fake Home Assistant of the end-to-end tests.
import assert from "node:assert/strict";
import { test } from "node:test";
import { FakeHA, TOKEN } from "../fake/server.mjs";
import { REFRESH_MARGIN_MS, TokenSource, authorizeUrl, clientId, codeFrom, exchange, newState, revoke } from "../../core/signin.js";

const REDIRECT = "https://abcdefghijklmnopabcdefghijklmnop.chromiumapp.org/";

test("login address: client_id is the redirect address's own host (nothing to host, no internet for Home Assistant)", () => {
  assert.equal(clientId(REDIRECT), REDIRECT);
  assert.equal(clientId("https://0123abcd.extensions.allizom.org/cb"), "https://0123abcd.extensions.allizom.org/");
  const u = new URL(authorizeUrl("http://192.168.1.20:8123/", REDIRECT, "s1"));
  assert.equal(u.origin + u.pathname, "http://192.168.1.20:8123/auth/authorize");
  assert.deepEqual(Object.fromEntries(u.searchParams), { response_type: "code", client_id: REDIRECT, redirect_uri: REDIRECT, state: "s1" });
  assert.equal(codeFrom(`${REDIRECT}?code=abc&state=s1`, "s1"), "abc");
  assert.throws(() => codeFrom(`${REDIRECT}?code=abc&state=other`, "s1"), /does not belong/);
  assert.throws(() => codeFrom(`${REDIRECT}?code=abc`, ""), /does not belong/);
  assert.throws(() => codeFrom(`${REDIRECT}?error=access_denied&state=s1`, "s1"), /access_denied/);
  const a = newState();
  assert.match(a, /^[0-9a-f]{32}$/);
  assert.notEqual(a, newState());
});

test("code for tokens, refresh shortly before the end, one refresh at a time, sign-out, a revoked sign-in", async () => {
  const fake = await new FakeHA().start();
  try {
    const login = await fetch(authorizeUrl(fake.url, REDIRECT, "s1"), { redirect: "manual" });
    assert.equal(login.status, 302);
    const code = codeFrom(login.headers.get("location"), "s1");
    let now = 1_000_000;
    const t = await exchange(fetch, fake.url, clientId(REDIRECT), code, now);
    assert.equal(t.access_token, TOKEN);
    assert.equal(t.client_id, REDIRECT);
    assert.equal(t.expires, now + 1800 * 1000);
    await assert.rejects(exchange(fetch, fake.url, clientId(REDIRECT), "wrong"), /HTTP 400/);

    let ha = { url: fake.url, token: "", auth: { client_id: t.client_id, refresh_token: t.refresh_token } };
    let refused = 0;
    const src = new TokenSource({ get: () => ha, now: () => now, onRefused: () => { refused += 1; } });
    src.seed(t);
    fake.tokenRequests.length = 0;
    assert.equal(await src.token(), TOKEN);
    assert.deepEqual(fake.tokenRequests, [], "the access token of the sign-in is used first");
    now += 1800 * 1000 - REFRESH_MARGIN_MS + 1; // less than a minute left: a new one
    const [a, b] = await Promise.all([src.token(), src.token()]);
    assert.equal(a, TOKEN);
    assert.equal(b, TOKEN);
    assert.deepEqual(fake.tokenRequests.map((r) => r.grant_type), ["refresh_token"]);
    assert.equal(fake.tokenRequests[0].client_id, REDIRECT);
    assert.equal(src.current(), TOKEN);

    assert.equal(await revoke(fetch, fake.url, t.refresh_token), true); // signing out
    assert.deepEqual(fake.revoked, [t.refresh_token]);
    now += 1800 * 1000;
    assert.equal(await src.token(), null, "a revoked refresh token: sign in again");
    assert.equal(refused, 1);
    assert.equal(await revoke(fetch, "http://127.0.0.1:9", "x"), false, "never throws");

    ha = { url: fake.url, token: "long-lived" }; // a pasted token: as it is, no requests
    fake.tokenRequests.length = 0;
    assert.equal(await src.token(), "long-lived");
    assert.deepEqual(fake.tokenRequests, []);
    ha = { url: "http://127.0.0.1:9", auth: { client_id: REDIRECT, refresh_token: "r" } }; // Home Assistant down
    await assert.rejects(src.token());
  } finally {
    await fake.stop();
  }
});
