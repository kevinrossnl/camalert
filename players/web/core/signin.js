// CamAlert - show IP cameras on your TV.
// Copyright (C) 2026 CamAlert developers. Licensed under the GNU GPL v2 (see LICENSE).
//
// Sign-in of the browser extension with Home Assistant (#136): Home Assistant's own login (OAuth 2 authorization
// code, IndieAuth), so no long-lived token has to be pasted. The browser opens Home Assistant's login page
// (identity.launchWebAuthFlow) and catches the redirect to the extension's own redirect address
// (identity.getRedirectURL(): https://<id>.chromiumapp.org/ in Chrome and Edge, https://<hash>.extensions.allizom.org/
// in Firefox). That address is the client_id as well: Home Assistant accepts a redirect_uri on the client_id's own
// host without fetching a page from the internet, so there is nothing to host and it works for every build.
// The refresh token is kept in extension storage; access tokens (30 minutes) live in memory and are refreshed here.
export const REFRESH_MARGIN_MS = 60000; // a new access token when the current one has less than this left

/** The client_id for a redirect address: its origin with a "/" path. */
export function clientId(redirectUrl) {
  const u = new URL(redirectUrl);
  return `${u.protocol}//${u.host}/`;
}

/** Home Assistant's login page for this sign-in. */
export function authorizeUrl(haUrl, redirectUrl, state) {
  const q = new URLSearchParams({ response_type: "code", client_id: clientId(redirectUrl), redirect_uri: redirectUrl,
                                  state });
  return `${haUrl.replace(/\/$/, "")}/auth/authorize?${q}`;
}

/** The code from the address Home Assistant sent the browser to; throws when the state differs or there is none. */
export function codeFrom(responseUrl, state) {
  const u = new URL(responseUrl);
  if (!state || u.searchParams.get("state") !== state) throw new Error("the sign-in answer does not belong to this sign-in");
  const code = u.searchParams.get("code");
  if (!code) throw new Error(`sign-in cancelled (${u.searchParams.get("error") || "no code"})`);
  return code;
}

/** A random state for one sign-in. */
export function newState(crypto = globalThis.crypto) {
  const b = crypto.getRandomValues(new Uint8Array(16));
  return Array.from(b, (x) => x.toString(16).padStart(2, "0")).join("");
}

async function post(fetchImpl, url, form) {
  return fetchImpl(url, { method: "POST", headers: { "Content-Type": "application/x-www-form-urlencoded" },
                          body: new URLSearchParams(form).toString() });
}

/** The code for tokens: {client_id, refresh_token, access_token, expires} (expires in ms since the epoch). */
export async function exchange(fetchImpl, haUrl, client, code, now = Date.now()) {
  const r = await post(fetchImpl, `${haUrl.replace(/\/$/, "")}/auth/token`,
                       { grant_type: "authorization_code", code, client_id: client });
  if (!r.ok) throw Object.assign(new Error(`Home Assistant refused the sign-in (HTTP ${r.status})`), { status: r.status });
  const t = await r.json();
  if (!t.access_token || !t.refresh_token) throw new Error("Home Assistant sent no tokens");
  return { client_id: client, refresh_token: t.refresh_token, access_token: t.access_token,
           expires: now + (t.expires_in || 1800) * 1000 };
}

/** Signing out: Home Assistant forgets the refresh token (and its access tokens). Never throws. */
export async function revoke(fetchImpl, haUrl, refreshToken) {
  if (!refreshToken) return false;
  try {
    const r = await post(fetchImpl, `${haUrl.replace(/\/$/, "")}/auth/revoke`, { token: refreshToken });
    return r.ok;
  } catch (e) {
    return false;
  }
}

/**
 * The access token of the connection: a pasted long-lived token as it is, or one from the refresh token of a
 * sign-in, refreshed shortly before it expires (one request at a time). get() returns the stored connection
 * ({url, token, auth: {client_id, refresh_token}}). onRefused(): Home Assistant no longer accepts the refresh token
 * (signed out in the profile, user removed): the extension must sign in again. A network error throws (try later).
 */
export class TokenSource {
  constructor({ get, fetch: fetchImpl = (...a) => fetch(...a), now = () => Date.now(), onRefused = () => {} }) {
    this.get = get;
    this.fetch = fetchImpl;
    this.now = now;
    this.onRefused = onRefused;
    this.access = null; // {token, expires, rt}
    this.pending = null;
  }

  /** Keeps the access token that came with the sign-in (saves one refresh). */
  seed(t) {
    if (t && t.access_token && t.refresh_token) this.access = { token: t.access_token, expires: t.expires, rt: t.refresh_token };
  }

  /** The current access token without asking Home Assistant (for scrubbing logs), or "". */
  current() {
    return (this.access && this.access.token) || "";
  }

  async token() {
    const ha = this.get() || {};
    const auth = ha.auth;
    if (!(auth && auth.refresh_token)) return ha.token || null;
    const a = this.access;
    if (a && a.rt === auth.refresh_token && a.expires - this.now() > REFRESH_MARGIN_MS) return a.token;
    if (!this.pending) this.pending = this._refresh(ha).finally(() => { this.pending = null; });
    return this.pending;
  }

  async _refresh(ha) {
    const rt = ha.auth.refresh_token;
    const r = await post(this.fetch, `${String(ha.url || "").replace(/\/$/, "")}/auth/token`,
                         { grant_type: "refresh_token", refresh_token: rt, client_id: ha.auth.client_id });
    if ([400, 401, 403].includes(r.status)) { // invalid_grant: the refresh token is gone
      this.access = null;
      await this.onRefused();
      return null;
    }
    if (!r.ok) throw new Error(`token refresh failed (HTTP ${r.status})`);
    const t = await r.json();
    this.access = { token: t.access_token, expires: this.now() + (t.expires_in || 1800) * 1000, rt };
    return t.access_token;
  }
}
