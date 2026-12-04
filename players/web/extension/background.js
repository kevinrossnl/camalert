// CamAlert - show IP cameras on your TV.
// Copyright (C) 2026 CamAlert developers. Licensed under the GNU GPL v2 (see LICENSE).
//
// The browser extension's player (#127): the shared core in the Manifest V3 service worker (Chrome, Edge) or the
// background page (Firefox, #131). It keeps the Home Assistant WebSocket open (an active WebSocket keeps the worker
// alive, Chrome 116+), or with MQTT over WebSocket the broker connection (#131), answers the CamAlert API and shows
// windows as small popup windows (alert.html). The chime plays from an offscreen document (Chrome) or from the
// background page itself (Firefox has no offscreen documents but its background page may play sound).
import { DATA } from "./core/generated.js";
import { ext } from "./ext.js";
import { Player } from "./core/player.js";
import { Store, clean, defaults } from "./core/store.js";
import { MqttLink } from "./core/mqtt.js";
import { HaSocket } from "./core/transport.js";
import { windowGeometry } from "./core/ui.js";
import { browserName, diagnosticsText } from "./core/report.js";
import { TokenSource } from "./core/signin.js";

const KEY = "player"; // settings of the player (no token)
// {mode: "ha" | "mqtt", url, token, auth: {client_id, refresh_token} (#136, signed in), signin_expired, mqtt: {url, user,
// password}}: local only, never synced
const HA_KEY = "ha";

let cache = {};
let ha = {};
// #136: the access token: the pasted one, or one from the sign-in's refresh token (kept in memory, refreshed here)
const tokens = new TokenSource({
  get: () => ha,
  onRefused: async () => { // the sign-in was revoked in Home Assistant: sign in again (the options page says so)
    const cur = (await ext.storage.local.get(HA_KEY))[HA_KEY] || {};
    if (!cur.auth) return;
    const next = Object.assign({}, cur, { signin_expired: true });
    delete next.auth;
    await ext.storage.local.set({ [HA_KEY]: next });
  },
});
const accessToken = () => (mode() === "mqtt" ? Promise.resolve("") : tokens.token().catch(() => ""));
let player = null;
let link = null;
let popup = null; // {id, spec}
let state = "closed";
let startedAt = 0;
let testNext = false;
const TEST_SECONDS = 30;
const streamless = new Set(); // cameras whose MJPEG stream brought nothing: single frames (while the worker runs)
const noWebrtc = new Set(); // #143: cameras whose WebRTC brought no video: MJPEG / single frames (while the worker runs)
let ready = null; // start() running: messages wait for it (a woken service worker gets the message first)

async function ensureOffscreen() {
  if (await ext.offscreen.hasDocument()) return;
  await ext.offscreen.createDocument({ url: "offscreen.html", reasons: ["AUDIO_PLAYBACK"],
                                          justification: "doorbell chime of a CamAlert alert" });
}

async function closePopup() {
  if (!popup) return;
  const id = popup.id;
  popup = null;
  try {
    await ext.windows.remove(id);
  } catch (e) {
    /* closed by the user */
  }
}

/** Position and size of the alert window on a screen (or, until the window knows its screen, a browser window). */
function popupBox(spec, s, screen) {
  if (spec.kind === "mosaic") return { left: screen.left, top: screen.top, width: screen.width, height: screen.height };
  const size = spec.kind === "notification" ? "small" : s.size;
  const g = windowGeometry(s.position, size, screen.width, screen.height, s.text_size);
  return { left: screen.left + g.x, top: screen.top + g.y, width: g.w + 16, height: g.h + g.title + 48 };
}

async function openPopup(spec) {
  const s = player.settings();
  let screen = { left: 0, top: 0, width: 1920, height: 1080 };
  try {
    // a normal browser window: the last focused one may be our own (small) alert window, which shrank every next alert
    const w = await ext.windows.getLastFocused({ windowTypes: ["normal"] });
    screen = { left: w.left, top: w.top, width: w.width, height: w.height };
  } catch (e) {
    /* no window yet */
  }
  const box = popupBox(spec, s, screen);
  await closePopup();
  const front = inFront(spec.priority);
  const base = { url: "alert.html", type: "popup", focused: front };
  let w;
  try {
    w = await ext.windows.create(Object.assign({}, base, box));
  } catch (e) { // bounds outside the visible screen (another monitor layout): let the browser place it
    w = await ext.windows.create({ url: base.url, type: base.type, focused: front, width: box.width,
                                   height: box.height });
  }
  popup = { id: w.id, spec };
  await raise(w.id, front);
}

/** #138, #139: every alert comes to the front, whatever its priority: a camera picture is shown to be seen. */
function inFront() {
  return true;
}

/** Windows may refuse focus to a window created from the background (it then opens behind the active window):
 *  ask again with windows.update, which also works for a window that already exists. */
async function raise(id, front) {
  try {
    await ext.windows.update(id, front ? { focused: true, drawAttention: true } : { drawAttention: true });
    if (!front) return;
    // Windows' foreground lock: while another program is active, a window of the browser stays behind (only its
    // taskbar button flashes). Minimising and restoring it is allowed and brings it to the front.
    const w = await ext.windows.get(id);
    if (!w.focused) {
      await ext.windows.update(id, { state: "minimized" });
      await ext.windows.update(id, { state: "normal", focused: true });
    }
  } catch (e) {
    /* closed meanwhile */
  }
}

function shown(p) {
  return p.catch((e) => player && player.log(`alert window: ${e.message}`, "error"));
}

const view = {
  window: (x) => {
    const test = testNext; // a test alert (#139): diagnostics always on in its window
    testNext = false;
    return shown(openPopup(Object.assign({ kind: "window", test }, x)));
  },
  mosaic: async (cams, seconds) => {
    let names = cams;
    if (!names) names = await player.overview().catch(() => []);
    await shown(openPopup({ kind: "mosaic", cams: names, seconds, priority: "normal" }));
  },
  notification: (x) => {
    shown(openPopup(Object.assign({ kind: "notification" }, x)));
    setTimeout(() => popup && popup.spec.kind === "notification" && closePopup(), (x.seconds || 10) * 1000);
  },
  hide: () => closePopup(),
  chime: async () => {
    if (!ext.offscreen) { // Firefox (#131): the background page plays it
      new Audio(ext.runtime.getURL("chime.wav")).play().catch(() => {});
      return;
    }
    await ensureOffscreen();
    ext.runtime.sendMessage({ target: "offscreen", type: "chime" }).catch(() => {});
  },
  toast: () => {},
};

/** The way to Home Assistant: its WebSocket (default) or an MQTT broker over WebSocket (#131). */
function mode() {
  return ha.mode === "mqtt" ? "mqtt" : "ha";
}

/** (Re)connects with the stored connection. Runs one at a time (wake-up, storage change, alarm and the options
 *  page may ask at once). An unchanged connection that works is left alone; the options page forces a new attempt
 *  when it is not connected, so saving the same token again also retries after Home Assistant refused it. */
function start(force = false) {
  ready = Promise.resolve(ready).catch(() => {}).then(() => begin(force));
  return ready;
}

async function begin(force) {
  const got = await ext.storage.local.get([KEY, HA_KEY]);
  const next = got[HA_KEY] || {};
  const same = JSON.stringify(next) === JSON.stringify(ha);
  const fresh = Date.now() - startedAt < 3000; // just (re)connected for the same change (storage event)
  // forced (options page saved): only when it is not connected; a working connection with the same values stays
  if (same && link && !link.stopped && !link.refused && (!force || fresh || state === "connected")) return;
  startedAt = Date.now();
  cache = got[KEY] || null;
  ha = next;
  if (link) link.stop();
  link = null;
  const mq = ha.mqtt || {};
  if (mode() === "mqtt" ? !mq.url : !ha.url || !(ha.token || (ha.auth && ha.auth.refresh_token))) {
    state = mode() !== "mqtt" && ha.signin_expired ? "auth_failed" : "not_set";
    return;
  }
  const store = new Store({ load: () => cache, save: (obj) => { cache = obj; ext.storage.local.set({ [KEY]: obj }); } });
  const haUrl = (ha.url || "").replace(/\/$/, "");
  const log = (m, l) => player && player.log(m, l);
  let mine = null;
  const onState = (s) => { if (link === mine) state = s; }; // a stopped old link does not change the state
  if (mode() === "mqtt") {
    link = mine = new MqttLink({
      url: mq.url, user: mq.user || "", password: async () => mq.password || "", WebSocket, log, onState,
      cameras: async () => (await player.cameras()).map((c) => [c.name, c.title]),
      screen: () => { const st = player.controller.status(); return st.window || st.live || "none"; },
      dnd: () => !!player.settings().dnd,
    });
  } else {
    link = mine = new HaSocket({ url: haUrl.replace(/^http/, "ws") + "/api/websocket", token: () => tokens.token(),
                                 WebSocket, log, onState });
  }
  player = new Player({ store, link, haUrl, token: () => tokens.token(), direct: mode() === "mqtt" });
  player.setView(view);
  player.store.onChange((keys) => { // another go2rtc or other warm feeds: try their streams again
    if (["server", "more_servers", "ready_cameras"].some((k) => keys.includes(k))) { streamless.clear(); noWebrtc.clear(); }
  });
  player.start();
}

/** "Copy diagnostics" (#139): versions, connection, go2rtc and how each camera's picture comes. Scrubbed, and
 *  the token and the MQTT password are taken out whatever happens. */
async function diagnostics() {
  const check = player ? await player.checkGo2rtc().catch(() => ({ state: "unreachable", cameras: [] }))
    : { state: "not_set", cameras: [] };
  return diagnosticsText({
    version: DATA.version, browser: browserName((globalThis.navigator && navigator.userAgent) || ""), mode: mode(),
    state: link && link.refused ? "refused" : state, check, ready: player ? player.readyText() : "",
    streamless: [...streamless], noWebrtc: [...noWebrtc], log: player ? player.logTail(20) : [],
  }, [ha.token, tokens.current(), (ha.auth || {}).refresh_token, (ha.mqtt || {}).password]);
}

function cams(spec) {
  return (spec.cams || [spec.cam]).filter(Boolean);
}

/** {camera: {base, streams: {name: stream}}} for the alert window (#131): every camera's go2rtc server and the
 *  stream names it needs (the camera and its Keep cameras ready stream). */
function sources(names) {
  const ready = player.readyText() || "";
  const out = {};
  for (const c of names) {
    const at = player.src(c);
    const streams = { [c]: at.stream(c) };
    for (const part of ready.replace(/,/g, "|").split("|")) {
      const [cam, st] = part.split("=").map((x) => (x || "").trim());
      if (cam === c && st) streams[st] = at.stream(st);
    }
    out[c] = { base: at.base, streams };
  }
  return out;
}

ext.runtime.onMessage.addListener((msg, sender, reply) => {
  if (!msg || msg.target !== "background") return false;
  // the options page or the popup may wake the service worker: answer only with the stored settings loaded,
  // or the options page shows (and saves) the defaults over them
  Promise.resolve(ready).catch(() => {}).then(() => answer(msg, sender, reply));
  return true;
});

/** Merges settings from the options page into the stored ones (also without a running player). */
function saveSettings(name, settings) {
  if (player) {
    if (typeof name === "string" && name !== player.store.name) player.store.setName(name);
    player.set(settings || {});
    if (link && link.announce) setTimeout(() => link.announce(), 1000); // MQTT discovery of the cameras (#131)
    return;
  }
  const old = cache || {};
  cache = Object.assign({}, old, { settings: Object.assign({}, old.settings || {}, settings || {}) });
  if (typeof name === "string") cache.name = name;
  ext.storage.local.set({ [KEY]: cache });
}

function answer(msg, sender, reply) {
  if (msg.type === "screen") {
    if (!(popup && sender.tab && sender.tab.windowId === popup.id)) {
      reply(null);
      return;
    }
    // the stream list once per session (the <camera>_jpeg helpers), at most 2 s: then without it
    const known = player.configured() ? Promise.race([player.knownStreams().catch(() => null),
                                                      new Promise((r) => setTimeout(r, 2000))]) : Promise.resolve();
    Promise.all([known, accessToken()]).then(([, token]) => reply({
      spec: popup.spec, settings: player.settings(), ready: player.readyText(),
      titles: Object.fromEntries(cams(popup.spec).map((c) => [c, player.title(c)])),
      sources: sources(cams(popup.spec)), base: player.base(), haUrl: ha.url, token,
      direct: mode() === "mqtt", streamless: [...streamless], noWebrtc: [...noWebrtc],
    }));
    return;
  }
  if (msg.type === "cameras") { // the camera lists of the options page and the popup (stream list of the session)
    if (!player || !player.configured()) {
      reply({ cameras: [], camera: "" });
      return;
    }
    player.knownStreams().then((info) => reply({ cameras: info.names, camera: player.settings().camera }),
                               () => reply({ cameras: [], camera: player.settings().camera }));
    return;
  }
  if (msg.type === "test_alert") { // the options page or the popup: a real alert window without Home Assistant
    if (!player) {
      reply({ ok: false });
      return;
    }
    const prio = ["normal", "high", "alarm"].includes(msg.priority) ? msg.priority : "normal";
    testNext = true;
    const res = player.controller.show(typeof msg.cam === "string" && msg.cam ? msg.cam : null, TEST_SECONDS, null,
                                       prio, "test", null);
    player.log(`test alert from the extension: camera=${msg.cam || "-"} priority=${prio} -> ${res}`);
    reply({ ok: ["show", "extend"].includes(res), action: res });
    return;
  }
  if (msg.type === "diagnostics") { // "Copy diagnostics": plain text, never the token
    diagnostics().then((text) => reply({ text }), () => reply({ text: "" }));
    return;
  }
  if (msg.type === "place") { // the alert window knows its screen: size and place it after the screen, not after
    // the browser window the alert was started from (a service worker cannot see the screen)
    const sc = msg.screen || {};
    const ok = ["left", "top", "width", "height"].every((k) => Number.isFinite(sc[k])) && sc.width >= 320 && sc.height >= 240;
    if (popup && sender.tab && sender.tab.windowId === popup.id && ok) {
      ext.windows.update(popup.id, popupBox(popup.spec, player.settings(), sc)).catch(() => {}).then(() => reply({}));
    } else reply({});
    return;
  }
  if (msg.type === "hide") {
    if (player) player.controller.hide();
    reply(null);
    return;
  }
  if (msg.type === "get_settings") {
    const conn = { mode: mode(), url: ha.url || "", mqtt: { url: (ha.mqtt || {}).url || "", user: (ha.mqtt || {}).user || "" } };
    const stored = Object.assign(defaults(), clean((cache || {}).settings));
    reply(player ? { settings: player.settings(), name: player.store.name, ha: conn }
      : { settings: stored, name: (cache || {}).name || "", ha: conn });
    return;
  }
  if (msg.type === "set_settings") {
    saveSettings(msg.name, msg.settings);
    reply({ ok: true });
    return;
  }
  if (msg.type === "check_go2rtc") { // the options page: go2rtc, the default camera and its picture
    if (!player) {
      reply({ state: "not_set", cameras: [] });
      return;
    }
    // the page tries WebRTC itself (#143: a service worker has no RTCPeerConnection), with the alert window's token
    player.checkGo2rtc().then(async (r) => reply(Object.assign(r, { token: await accessToken() })),
                              () => reply({ state: "unreachable", cameras: [] }));
    return;
  }
  if (msg.type === "no_webrtc") {
    if (typeof msg.cam === "string" && msg.cam.length <= 64) noWebrtc.add(msg.cam);
    reply({});
    return;
  }
  if (msg.type === "no_stream") {
    if (typeof msg.cam === "string" && msg.cam.length <= 64) streamless.add(msg.cam);
    reply(null);
    return;
  }
  if (msg.type === "token") { // an alert window that stays open longer than an access token lasts (#136)
    if (!(popup && sender.tab && sender.tab.windowId === popup.id)) {
      reply({ token: "" });
      return;
    }
    accessToken().then((token) => reply({ token }));
    return;
  }
  if (msg.type === "signed_in") { // the options page signed in (#136): its access token saves one refresh
    tokens.seed(msg.tokens);
    reply({});
    return;
  }
  if (msg.type === "connect") { // the options page saved the connection
    start(true).then(() => reply({ ok: true }), () => reply({ ok: false }));
    return;
  }
  if (msg.type === "state") {
    // "refused": Home Assistant refused the token; the link waits for a new one (no retry loop, ip_ban_enabled)
    reply({ state: link && link.refused ? "refused" : state, name: player ? player.node()[1] : "", version: DATA.version });
    return;
  }
  reply(null);
}

ext.windows.onRemoved.addListener((id) => {
  if (popup && popup.id === id) {
    popup = null;
    if (player && player.controller.screen !== "none") player.controller.hide();
  }
});
ext.storage.onChanged.addListener((changes, area) => {
  if (area === "local" && changes[HA_KEY]) start();
});
ext.alarms.create("camalert-keepalive", { periodInMinutes: 0.5 });
ext.alarms.onAlarm.addListener(() => {
  if (!link || link.stopped) start();
});
start();
globalThis.camalert = { get player() { return player; }, get state() { return state; }, start };
