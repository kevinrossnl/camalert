// The Home Assistant link of the browser player (#92, #127) against the fake Home Assistant.
import assert from "node:assert/strict";
import { after, before, test } from "node:test";
import { Player } from "../../core/player.js";
import { Store } from "../../core/store.js";
import { HaSocket } from "../../core/transport.js";
import { FakeHA, TOKEN } from "../fake/server.mjs";

const haveWs = typeof globalThis.WebSocket === "function";
let fake;

before(async () => { fake = await new FakeHA().start(); });
after(async () => { await fake.stop(); });

function mem() {
  let v = null;
  return { load: () => v, save: (o) => { v = o; } };
}

test("connect, answer requests, reconnect with a new hello", { skip: !haveWs && "needs Node 22 (WebSocket)" }, async () => {
  const store = new Store(mem());
  store.setName("Test player");
  store.set({ server: "http://192.168.1.10:1984", camera: "front_door" });
  const states = [];
  const link = new HaSocket({ url: fake.url.replace("http", "ws") + "/api/websocket", token: async () => TOKEN,
                              WebSocket, onState: (s) => states.push(s) });
  const player = new Player({ store, link, haUrl: fake.url, token: async () => TOKEN });
  const shown = [];
  player.setView({ window: (x) => shown.push(x), mosaic: () => {}, notification: () => {}, hide: () => shown.push("hide"),
                   chime: () => {}, toast: () => {} });
  player.start();
  const bid = await fake.connected();
  assert.equal(bid, store.id);
  assert.equal(fake.hellos[0].name, "Test player");
  assert.equal(fake.hellos[0].server, "http://192.168.1.10:1984");
  const st = await fake.request("status");
  assert.equal(st.code, 200);
  assert.equal(st.body.platform, "browser");
  const r = await fake.request("show", { cam: "garden", sec: 10 });
  assert.deepEqual(r.body, { result: true, action: "show", cam: "garden" });
  assert.equal(shown[0].cams[0], "garden");
  const cams = await fake.request("cameras");
  assert.deepEqual(cams.body.cameras.map((c) => c.name), ["all", "front_door", "garden"]);
  assert.equal(await link.sign("/api/x"), "/api/x?authSig=fake");
  store.set({ server: "http://192.168.1.20:1984" });
  for (let i = 0; i < 100 && fake.hellos.length < 2; i++) await new Promise((res) => setTimeout(res, 50));
  assert.equal(fake.hellos.at(-1).server, "http://192.168.1.20:1984");
  assert.ok(states.includes("connected"));
  player.stop();
});

test("a new hello keeps the connection: no request gets lost", { skip: !haveWs && "needs Node 22 (WebSocket)" }, async (t) => {
  // #163: the player closed its connection for a new name or go2rtc address; an alert in that moment was lost
  const ha = await new FakeHA().start();
  let name = "Old";
  const got = [];
  const link = new HaSocket({ url: ha.url.replace("http", "ws") + "/api/websocket", token: async () => TOKEN, WebSocket });
  t.after(async () => { link.stop(); await ha.stop(); });
  link.start(() => ({ browser_id: "web000000000003", name }), async (action) => { got.push(action); return { code: 200, body: {} }; });
  await ha.connected();
  for (let i = 0; i < 100 && link.state !== "connected"; i++) await new Promise((res) => setTimeout(res, 20));
  const answers = [];
  name = "New";
  link.restart();
  for (let i = 0; i < 20; i++) { // the first ones go out before Home Assistant has the new hello
    answers.push(ha.request(`a${i}`));
    await new Promise((res) => setTimeout(res, i < 5 ? 0 : 10));
  }
  await Promise.race([Promise.all(answers), new Promise((res) => setTimeout(res, 3000))]);
  assert.equal(got.length, 20);
  assert.equal(ha.hellos.at(-1).name, "New");
  assert.equal(ha.sockets.size, 1);
  assert.equal(link.state, "connected");
});

test("a new hello while waiting for a retry opens one connection, not two", async () => {
  const timers = [];
  const opened = [];
  class Ws { constructor() { this.readyState = 0; opened.push(this); } close() { this.closed = true; } send() {} }
  const link = new HaSocket({ url: "ws://x", token: async () => "t", WebSocket: Ws,
                              clock: { setTimeout: (f) => { timers.push(f); return timers.length; },
                                       clearTimeout: (n) => { timers[n - 1] = null; } } });
  link.start(() => ({}), async () => ({}));
  opened[0].onclose(); // Home Assistant restarts: a retry is planned
  link.restart();
  for (const f of timers) if (f) f();
  assert.equal(opened.filter((w, i) => i > 0 && !w.closed).length, 1);
  link.stop();
});

test("a refused token is auth_failed, not a reconnect loop", { skip: !haveWs && "needs Node 22 (WebSocket)" }, async () => {
  const states = [];
  const link = new HaSocket({ url: fake.url.replace("http", "ws") + "/api/websocket", token: async () => "wrong",
                              WebSocket, onState: (s) => states.push(s) });
  link.start(() => ({ browser_id: "web000000000001" }), async () => ({ code: 200, body: {} }));
  for (let i = 0; i < 100 && !states.includes("auth_failed"); i++) await new Promise((res) => setTimeout(res, 50));
  assert.ok(states.includes("auth_failed"));
  // Home Assistant closed the connection: no new login with the refused token (ip_ban_enabled counts each one)
  const tries = fake.authAttempts;
  await new Promise((res) => setTimeout(res, 3500));
  assert.equal(fake.authAttempts, tries);
  assert.equal(link.refused, true);
  link.restart(); // a new hello does not retry either; only start() (a new token) does
  await new Promise((res) => setTimeout(res, 300));
  assert.equal(fake.authAttempts, tries);
  link.stop();
  const none = new HaSocket({ url: fake.url.replace("http", "ws") + "/api/websocket", token: async () => null,
                              WebSocket, onState: (s) => states.push(s) });
  none.start(() => ({ browser_id: "web000000000002" }), async () => ({ code: 200, body: {} }));
  for (let i = 0; i < 100 && states.filter((s) => s === "auth_failed").length < 2; i++) {
    await new Promise((res) => setTimeout(res, 50));
  }
  none.stop();
  assert.equal(states.filter((s) => s === "auth_failed").length, 2);
});
