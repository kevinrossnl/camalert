// One browser player (core/player.js): settings that Home Assistant sends stay (follow-up of #138).
import assert from "node:assert/strict";
import { test } from "node:test";
import { Player } from "../../core/player.js";
import { localStorageBackend, Store } from "../../core/store.js";

function backend() {
  let saved = null;
  return { load: () => (saved ? JSON.parse(saved) : null), save: (o) => { saved = JSON.stringify(o); } };
}

function player(store) {
  const link = { restarts: 0, start() {}, stop() {}, restart() { this.restarts += 1; } };
  return new Player({ store, link, haUrl: "http://192.168.1.20:8123", token: async () => "t" });
}

test("the go2rtc address of Home Assistant's setup step is stored, survives a restart and goes into the hello", async () => {
  const b = backend();
  const p = player(new Store(b));
  p.controller.notice = () => {};
  assert.equal(p.configured(), false);
  assert.equal((await p.request("status")).body.configured, false);
  const r = await p.request("setup", { server: "192.168.1.10:1984", camera: "front_door" });
  assert.deepEqual(r, { code: 200, body: { result: true } });
  assert.equal(p.settings().server, "http://192.168.1.10:1984");
  assert.equal(p.hello().server, "http://192.168.1.10:1984");
  // a new player on the same storage (service worker or page started again) has it
  const again = player(new Store(b));
  assert.deepEqual([again.settings().server, again.settings().camera], ["http://192.168.1.10:1984", "front_door"]);
  assert.equal(again.store.id, p.store.id);
  assert.equal((await again.request("status")).body.configured, true);
  // a later change from Home Assistant's options (local address) is taken as well
  again.controller.notice = () => {};
  await again.request("setup", { server: "http://192.168.1.11:1984" });
  assert.equal(player(new Store(b)).settings().server, "http://192.168.1.11:1984");
  assert.equal(player(new Store(b)).settings().camera, "front_door");
});

test("an old copy in another tab never writes its settings back over newer ones", () => {
  const m = new Map();
  const storage = { getItem: (k) => (m.has(k) ? m.get(k) : null), setItem: (k, v) => m.set(k, v) };
  const listeners = [];
  globalThis.addEventListener = (type, f) => type === "storage" && listeners.push(f);
  try {
    const page = new Store(localStorageBackend("camalert.player", storage));
    const dashboard = new Store(localStorageBackend("camalert.player", storage)); // the dashboard module
    page.set({ server: "http://192.168.1.10:1984" }); // e.g. Home Assistant's setup step on the page's link
    const seen = [];
    dashboard.onChange((keys) => seen.push(...keys));
    for (const f of listeners) f({ key: "camalert.player", storageArea: storage }); // the browser's storage event
    assert.equal(dashboard.settings().server, "http://192.168.1.10:1984");
    assert.ok(seen.includes("server"));
    // without the event (same tab): a set() merges into the stored values first
    page.set({ camera: "garden" });
    dashboard.set({ size: "large" });
    const fresh = new Store(localStorageBackend("camalert.player", storage)).settings();
    assert.deepEqual([fresh.server, fresh.camera, fresh.size], ["http://192.168.1.10:1984", "garden", "large"]);
  } finally {
    delete globalThis.addEventListener;
  }
});

test("checkGo2rtc: reachable with the cameras, missing camera, MJPEG or single frames, refused, not reachable", async () => {
  const jpeg = new Uint8Array([0xff, 0xd8, 1, 2, 3, 0xff, 0xd9]);
  const part = new Uint8Array([...new TextEncoder().encode(`--frame\r\nContent-Length: ${jpeg.length}\r\n\r\n`), ...jpeg, 13, 10]);
  let mode = "ok";
  const fetch = async (url) => {
    if (mode === "401" || mode === "403" || mode === "404" || mode === "502") return new Response("", { status: Number(mode) });
    if (mode === "down") throw new TypeError("Failed to fetch");
    if (url.includes("/api/streams")) return Response.json({ front_door: { producers: [] }, garden: { producers: [] } });
    if (url.includes("stream.mjpeg")) {
      return new Response(mode === "h264" ? "" : part, { headers: { "Content-Type": "multipart/x-mixed-replace; boundary=frame" } });
    }
    if (url.includes("frame.jpeg")) return new Response(jpeg, { headers: { "Content-Type": "image/jpeg" } });
    return new Response("", { status: 404 });
  };
  const store = new Store(backend());
  const link = { start() {}, stop() {}, restart() {} };
  const p = new Player({ store, link, haUrl: "http://192.168.1.20:8123", token: async () => "t", fetch });
  assert.equal((await p.checkGo2rtc()).state, "not_set");
  store.set({ server: "http://192.168.1.10:1984", camera: "front_door" });
  assert.deepEqual(await p.checkGo2rtc(), { state: "ok", cameras: ["front_door", "garden"], camera: "front_door",
                                            found: true, method: "mjpeg",
                                            webrtc: `http://192.168.1.20:8123/api/camalert/go2rtc/${p.store.id}/api/webrtc?src=front_door` });
  mode = "h264";
  assert.equal((await p.checkGo2rtc()).method, "frames");
  mode = "ok";
  store.set({ camera: "back_yard" });
  assert.deepEqual(await p.checkGo2rtc(), { state: "ok", cameras: ["front_door", "garden"], camera: "back_yard",
                                            found: false, method: null });
  for (const [m, state] of [["401", "refused"], ["403", "forbidden"], ["404", "not_added"], ["502", "unreachable"], ["down", "unreachable"]]) {
    mode = m;
    assert.equal((await p.checkGo2rtc()).state, state, m);
  }
});

test("<camera>_jpeg helpers: found, hidden from the camera list, used first; Keep cameras ready wins", async () => {
  const { jpegHelpers, withHelpers } = await import("../../core/pictures.js");
  assert.deepEqual(jpegHelpers(["front_door", "front_door_jpeg", "garden", "driveway_jpeg"]), { front_door: "front_door_jpeg" });
  assert.equal(withHelpers("", { front_door: "front_door_jpeg" }), "front_door=front_door_jpeg");
  assert.equal(withHelpers("front_door=front_door_sub|garden", { front_door: "front_door_jpeg" }),
               "front_door=front_door_sub|garden");
  const fetch = async () => Response.json({ front_door: { producers: [{ url: "rtsp://192.168.1.10/1" }] },
                                            front_door_jpeg: { producers: [{ url: "rtsp://192.168.1.10/2" }] },
                                            garden: { producers: [] } });
  const store = new Store(backend());
  store.set({ server: "http://192.168.1.10:1984" });
  const p = new Player({ store, link: { start() {}, stop() {}, restart() {} }, haUrl: "http://192.168.1.20:8123",
                         token: async () => "t", fetch });
  assert.deepEqual((await p.cameras()).map((c) => c.name), ["front_door", "garden"]);
  assert.equal(p.readyText(), "front_door=front_door_jpeg");
});

test("a fresh alert window loads the stream list before the first picture, so the <camera>_jpeg helper is used", async () => {
  let calls = 0;
  const fetch = async () => { calls += 1; return Response.json({ front_door: {}, front_door_jpeg: {} }); };
  const store = new Store(backend());
  store.set({ server: "http://192.168.1.10:1984" });
  const p = new Player({ store, link: { start() {}, stop() {}, restart() {} }, haUrl: "http://192.168.1.20:8123",
                         token: async () => "t", fetch });
  assert.equal(p.readyText(), "");
  await p.ensureStreamInfo();
  assert.equal(p.readyText(), "front_door=front_door_jpeg");
  await p.ensureStreamInfo();
  assert.equal(calls, 1, "once per session");
  const slow = new Player({ store, link: { start() {}, stop() {}, restart() {} }, haUrl: "http://192.168.1.20:8123",
                            token: async () => "t", fetch: () => new Promise(() => {}) });
  const t0 = Date.now();
  await slow.ensureStreamInfo(50);
  assert.ok(Date.now() - t0 < 1000, "never waits long for a hanging go2rtc");
});

test("diagnostics text and picture sources never carry the token, a password or a host", async () => {
  const { diagnosticsText } = await import("../../core/report.js");
  const { safeSource } = await import("../../core/ui.js");
  const token = "eyJhbGciOiJIUzI1NiJ9.secret-token-value";
  const text = diagnosticsText({
    version: "1.4.1", browser: "Chrome 143", mode: "ha", state: "connected",
    check: { state: "ok", cameras: ["front_door"], camera: "front_door", found: true, method: "helper", stream: "front_door_jpeg" },
    ready: "front_door=front_door_jpeg", streamless: ["garden"], noWebrtc: ["garden"],
    log: [`token ${token}`, "go2rtc http://admin:pw@192.168.1.10:1984/api?token=abc", `Authorization: Bearer ${token}`],
  }, [token, "mqtt-password"]);
  assert.ok(!text.includes(token) && !text.includes("secret-token-value"));
  assert.ok(!text.includes("admin:pw") && !text.includes("token=abc"));
  assert.match(text, /Home Assistant reachable: yes/);
  assert.match(text, /picture: moving via front_door_jpeg/);
  assert.match(text, /No WebRTC video: garden/); // #143
  assert.equal(safeSource("https://ha.example:8123/api/camalert/go2rtc/web0123456789ab/api/stream.mjpeg?src=garden&authSig=x"),
               "/api/stream.mjpeg?src=garden");
  assert.equal(safeSource("http://192.168.1.10:1984/api/frame.jpeg?src=front_door&token=abc"), "/api/frame.jpeg?src=front_door");
});

test("the browser in the diagnostics is name, major version and OS: a full version is no address", async () => {
  const { browserName, scrub } = await import("../../core/report.js");
  const chrome = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/158.0.0.0 Safari/537.36";
  assert.equal(browserName(chrome), "Chrome 158 (Windows)");
  assert.equal(scrub(`Browser: ${browserName(chrome)}`), "Browser: Chrome 158 (Windows)");
  assert.equal(browserName(`${chrome} Edg/158.0.0.0`), "Edge 158 (Windows)");
  assert.equal(browserName("Mozilla/5.0 (X11; Linux x86_64; rv:140.0) Gecko/20100101 Firefox/140.0"), "Firefox 140 (Linux)");
  assert.equal(browserName(""), "?");
});
