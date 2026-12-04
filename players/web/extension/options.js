// CamAlert - show IP cameras on your TV.
// Copyright (C) 2026 CamAlert developers. Licensed under the GNU GPL v2 (see LICENSE).
//
// Options of the extension (#127, #131): the connection (Home Assistant address + token, or an MQTT broker over
// WebSocket with user + password; ext.storage.local only) and the player settings (kept by the background).
import { DATA } from "./core/generated.js";
import { ext } from "./ext.js";
import { language, translator, webrtcWorks } from "./core/ui.js";
import { authorizeUrl, clientId, codeFrom, exchange, newState, revoke } from "./core/signin.js";

const $ = (id) => document.getElementById(id);
const ask = (msg) => ext.runtime.sendMessage(Object.assign({ target: "background" }, msg));
const LABELS = {
  position: { top_right: "Top right", top_left: "Top left", bottom_right: "Bottom right", bottom_left: "Bottom left" },
  size: { small: "Small", medium: "Medium", large: "Large" },
  text_size: { normal: "Normal", large: "Large", xlarge: "Extra large" },
  chime: { off: "Off", high: "Doorbell and alarm", all: "Every request" },
};
const STATES = { connecting: "Connecting to Home Assistant...", connected: "Connected to Home Assistant",
                 auth_failed: "Sign in to Home Assistant", closed: "Not connected", not_set: "Not connected",
                 refused: "Home Assistant refused the access token" };
const MQTT_STATES = { connecting: "Connecting to the MQTT broker...", connected: "Connected to the MQTT broker",
                      auth_failed: "Not connected", closed: "Not connected", not_set: "Not connected" };
const FIELDS = ["server", "more_servers", "camera", "duration", "position", "size", "text_size", "chime", "language"];

let saved = {}; // the stored connection, read when the page loads
let shown = {}; // the player settings as the form showed them: only fields the user changed are saved

function showMode() {
  $("ha-box").hidden = $("mode").value !== "ha";
  $("mqtt-box").hidden = $("mode").value !== "mqtt";
}

function fill(t, s) {
  for (const key of Object.keys(LABELS)) {
    $(key).textContent = "";
    for (const v of DATA.settings[key].choices) $(key).append(new Option(t(LABELS[key][v]), v));
  }
  $("language").textContent = "";
  for (const v of DATA.settings.language.choices) {
    $("language").append(new Option(v === "system" ? t("System language") : DATA.languageNames[v], v));
  }
  for (const key of FIELDS) {
    const el = $(key);
    if (el.tagName === "SELECT" || untouched(key)) el.value = s[key] ?? "";
    loadedValue[key] = String(el.value);
  }
  $("dnd").checked = !!s.dnd;
  shown = formValues();
}

const loadedValue = {}; // what load() put into each text field last time

/** A text field the user has not typed in since it was filled (typing before the page finished loading counts). */
function untouched(id) {
  const v = String($(id).value);
  return v === "" || v === loadedValue[id];
}

function put(id, value) {
  if (untouched(id)) $(id).value = value;
  loadedValue[id] = String($(id).value);
}

function formValues() {
  const out = Object.fromEntries(FIELDS.map((k) => [k, String($(k).value)]));
  out.dnd = $("dnd").checked;
  return out;
}

/** The fields the user changed since the form was filled. Home Assistant may have sent other settings meanwhile
 *  (the go2rtc address of the setup step): an untouched field never writes its old value over them. */
function changedSettings() {
  const now = formValues();
  return Object.fromEntries(Object.entries(now).filter(([k, v]) => v !== shown[k]));
}

/** Settings changed elsewhere (Home Assistant, another options page): untouched fields follow. */
function follow(s) {
  const now = formValues();
  for (const key of FIELDS) {
    if (now[key] === shown[key] && s[key] !== undefined) $(key).value = s[key] ?? "";
  }
  if (now.dnd === shown.dnd && s.dnd !== undefined) $("dnd").checked = !!s.dnd;
  shown = Object.assign({}, shown, Object.fromEntries(FIELDS.filter((k) => s[k] !== undefined).map((k) => [k, String(s[k] ?? "")])),
                        s.dnd !== undefined ? { dnd: !!s.dnd } : {});
}

async function load() {
  const r = await ask({ type: "get_settings" });
  const s = r.settings || Object.fromEntries(Object.entries(DATA.settings).map(([k, v]) => [k, v.default]));
  const t = translator(language(s.language));
  for (const el of document.querySelectorAll("[data-t]")) el.textContent = t(el.dataset.t);
  fill(t, s);
  put("name", r.name || "");
  put("url", r.ha.url || "");
  saved = (await ext.storage.local.get("ha")).ha || {};
  $("token").placeholder = saved.token ? "••••••••" : ""; // a stored token stays when the field is left empty
  $("token-row").hidden = !saved.token; // never the token itself, only that one is saved
  $("signed-row").hidden = !signedIn(saved); // #136
  if (saved.token) $("token-box").open = true;
  $("mode").value = r.ha.mode || "ha";
  put("mqtt_url", (r.ha.mqtt && r.ha.mqtt.url) || "");
  put("mqtt_user", (r.ha.mqtt && r.ha.mqtt.user) || "");
  showMode();
  const st = await ask({ type: "state" });
  $("name").placeholder = st.name || ""; // the name Home Assistant gets while the field is empty
  showState(t, r.ha.mode, st.state);
}

/** The connection state at the top (green when connected, red when refused) and next to Save. */
function showState(t, mode, state) {
  const text = t(((mode === "mqtt" ? MQTT_STATES : STATES)[state]) || STATES.closed);
  $("state").textContent = text;
  $("state").classList.toggle("ok", state === "connected");
  $("state").classList.toggle("bad", ["refused", "auth_failed"].includes(state));
  $("save-state").textContent = text;
}

/** #136: signed in with Home Assistant (a refresh token is kept). */
function signedIn(ha) {
  return !!(ha && ha.auth && ha.auth.refresh_token);
}

const bare = (u) => String(u || "").trim().replace(/\/$/, "");

/** The origin of an address ("ws://host:1884/mqtt" -> "http://host:1884" for the permission), or null. */
function origin(text, ws = false) {
  try {
    const u = new URL(text);
    if (ws ? !["ws:", "wss:"].includes(u.protocol) : !["http:", "https:"].includes(u.protocol)) return null;
    return u.origin.replace(/^ws/, "http");
  } catch (e) {
    return null;
  }
}

$("mode").addEventListener("change", showMode);
$("f").addEventListener("submit", async (ev) => {
  ev.preventDefault();
  // permissions.request first, before any await: Firefox only allows it directly in the click (#131)
  const mode = $("mode").value === "mqtt" ? "mqtt" : "ha";
  const url = $("url").value.trim().replace(/\/$/, "");
  const token = $("token").value.trim();
  const mqttUrl = $("mqtt_url").value.trim();
  const origins = [];
  if (mode === "ha") {
    if (!origin(url)) return $("url").focus();
    if (!token && !saved.token && !(signedIn(saved) && bare(saved.url) === url)) return $("signin").focus();
    origins.push(`${origin(url)}/*`);
  } else {
    if (!origin(mqttUrl, true)) return $("mqtt_url").focus();
    origins.push(`${origin(mqttUrl, true)}/*`);
    // pictures come straight from go2rtc then: the extension needs access to every go2rtc server
    for (const text of [$("server").value].concat($("more_servers").value.split(/[,\n;]+/))) {
      const addr = text.includes("=") && !text.split("=")[0].includes("://") ? text.split("=").slice(1).join("=") : text;
      const o = origin(/^[a-z]+:\/\//i.test(addr.trim()) ? addr.trim() : `http://${addr.trim()}`);
      if (addr.trim() && o) origins.push(`${o}/*`);
    }
  }
  if (!(await ext.permissions.request({ origins }))) { // not allowed: nothing saved, and say so
    $("state").textContent = translator(language($("language").value))("Allow access to this Home Assistant");
    return;
  }
  const old = (await ext.storage.local.get("ha")).ha || {};
  await ask({ type: "set_settings", name: $("name").value.trim(), settings: changedSettings() });
  shown = formValues();
  const mqtt = { url: mqttUrl, user: $("mqtt_user").value.trim(),
                 password: $("mqtt_password").value || (old.mqtt && old.mqtt.password) || "" };
  const next = { mode, url: url || old.url || "", token: token || old.token || "", mqtt };
  // the sign-in stays for the same Home Assistant until a token is typed instead (#136)
  if (signedIn(old) && !token && bare(old.url) === bare(next.url)) next.auth = old.auth;
  else if (signedIn(old)) revoke((...a) => fetch(...a), bare(old.url), old.auth.refresh_token);
  await ext.storage.local.set({ ha: next });
  await ask({ type: "connect" }); // reconnect now with these values, also when they did not change
  for (const id of FIELDS.concat(["name", "url", "mqtt_url", "mqtt_user"])) loadedValue[id] = String($(id).value);
  $("token").value = "";
  $("mqtt_password").value = "";
  setTimeout(load, 1500);
  setTimeout(() => { checkGo2rtc().catch(() => {}); }, 2000); // after the new hello reached Home Assistant
});
/** #136: Home Assistant's own login page (identity.launchWebAuthFlow), then the code for tokens. */
$("signin").addEventListener("click", async () => {
  const t = translator(language($("language").value));
  const url = bare($("url").value);
  const o = origin(url);
  if (!o) return $("url").focus();
  const note = $("signin-state");
  // permissions.request first, before any await: Firefox only allows it directly in the click (#131)
  if (!(await ext.permissions.request({ origins: [`${o}/*`] }))) {
    note.textContent = t("Allow access to this Home Assistant");
    return;
  }
  note.textContent = t("Signing in...");
  try {
    const redirect = ext.identity.getRedirectURL();
    const state = newState();
    const back = await ext.identity.launchWebAuthFlow({ url: authorizeUrl(url, redirect, state), interactive: true });
    const tk = await exchange((...a) => fetch(...a), url, clientId(redirect), codeFrom(back, state));
    const old = (await ext.storage.local.get("ha")).ha || {};
    if (signedIn(old)) revoke((...a) => fetch(...a), bare(old.url), old.auth.refresh_token);
    await ask({ type: "signed_in", tokens: tk });
    await ext.storage.local.set({ ha: { mode: "ha", url, token: "", mqtt: old.mqtt || {},
                                        auth: { client_id: tk.client_id, refresh_token: tk.refresh_token } } });
    $("mode").value = "ha";
    showMode();
    loadedValue.url = url;
    await ask({ type: "connect" });
    note.textContent = "";
    await load();
    setTimeout(() => { checkGo2rtc().catch(() => {}); }, 2000);
  } catch (e) {
    note.textContent = `${t("Sign-in failed")} (${e.message})`;
  }
});
$("signout").addEventListener("click", async () => {
  const old = (await ext.storage.local.get("ha")).ha || {};
  const next = Object.assign({}, old);
  delete next.auth;
  delete next.signin_expired;
  await ext.storage.local.set({ ha: next });
  if (signedIn(old)) await revoke((...a) => fetch(...a), bare(old.url), old.auth.refresh_token);
  await ask({ type: "connect" });
  await load();
});
$("token-remove").addEventListener("click", async () => {
  const old = (await ext.storage.local.get("ha")).ha || {};
  await ext.storage.local.set({ ha: Object.assign({}, old, { token: "" }) });
  await ask({ type: "connect" });
  await load();
});
const GO2RTC = {
  not_set: ["bad", "go2rtc address not set"],
  refused: ["bad", "Home Assistant refused the access token"],
  forbidden: ["bad", "Home Assistant does not pass this go2rtc on: the address is not in the local network"],
  not_added: ["warn", "Add this player in Home Assistant first (Settings › Devices & services), then test again"],
  unreachable: ["bad", "go2rtc not reachable"],
};
const METHODS = {
  mjpeg: "Pictures: moving (MJPEG)",
  frames: "Pictures: single frames (this camera has no MJPEG, for example an H264 stream)",
  none: "No picture from this camera",
};

/** go2rtc on the options page: reachable (how many cameras), the default camera there, and how its picture
 *  comes (the same way the alert window gets it: through Home Assistant, or straight with MQTT). */
async function checkGo2rtc() {
  const t = translator(language($("language").value));
  const box = $("go2rtc-state");
  box.hidden = false;
  box.className = "state";
  box.textContent = t("Checking go2rtc...");
  const r = await ask({ type: "check_go2rtc" });
  const lines = [];
  let level = "ok";
  if (r.state !== "ok") {
    [level] = GO2RTC[r.state] || GO2RTC.unreachable;
    lines.push(t((GO2RTC[r.state] || GO2RTC.unreachable)[1]));
  } else {
    lines.push(t("go2rtc reachable: {count} cameras").replace("{count}", String(r.cameras.length)));
    if (r.camera && !r.found) {
      level = "warn";
      lines.push(t("Camera {name} not found").replace("{name}", r.camera));
    } else if (r.method === "helper") {
      lines.push(t("Pictures: moving via {name}").replace("{name}", r.stream || ""));
    } else if (r.method) {
      if (r.method === "none") level = "warn";
      lines.push(t(METHODS[r.method]));
    }
  }
  // #143: the alert window tries the camera's own video over WebRTC first; only a page can try it (not the worker)
  let live = null;
  if (r.state === "ok" && r.found && r.webrtc) {
    const token = r.token;
    live = await webrtcWorks((url, o) => fetch(url, Object.assign({}, o, {
      headers: Object.assign({}, o.headers, token ? { Authorization: `Bearer ${token}` } : {}) })), r.webrtc);
    lines.push(t(live.ok ? "Live video over WebRTC: works"
      : "No live video over WebRTC: go2rtc must publish port 8555 (TCP and UDP) and set its WebRTC candidates"));
    if (live.ok && r.method === "none") level = "ok";
  }
  $("cams").textContent = "";
  for (const name of r.cameras || []) $("cams").append(new Option(name, name));
  box.textContent = "";
  for (const l of lines) box.append(Object.assign(document.createElement("div"), { textContent: l }));
  box.classList.add(level);
  box.dataset.state = r.state === "ok" ? (r.camera && !r.found ? "camera_missing" : r.method || "ok") : r.state;
  box.dataset.webrtc = live ? (live.ok ? "ok" : "failed") : "";
  fillTestCameras().catch(() => {});
}

/** The cameras of the test alert: the stream list of the session, the default camera first. */
async function fillTestCameras() {
  const r = await ask({ type: "cameras" });
  const sel = $("test-cam");
  const keep = sel.value;
  sel.textContent = "";
  for (const name of r.cameras || []) sel.append(new Option(name, name));
  sel.value = (r.cameras || []).includes(keep) ? keep : (r.cameras || []).includes(r.camera) ? r.camera : (r.cameras || [])[0] || "";
}

$("test-alert").addEventListener("click", () => {
  ask({ type: "test_alert", cam: $("test-cam").value, priority: $("test-prio").value }).catch(() => {});
});
$("copy-diag").addEventListener("click", async () => {
  const t = translator(language($("language").value));
  const state = $("copy-state");
  state.textContent = t("Collecting diagnostics...");
  const r = await ask({ type: "diagnostics" }); // tests go2rtc: may take some seconds
  const text = r.text || "";
  globalThis.camalertDiagnostics = text; // for the end-to-end test (the clipboard is not readable there)
  const box = $("diag-text");
  box.value = text; // always visible too: the clipboard refuses once the click is a few seconds old
  box.hidden = false;
  try {
    await navigator.clipboard.writeText(text);
    state.textContent = t("Diagnostics copied");
  } catch (e) {
    box.focus();
    box.select();
    state.textContent = t("Press Ctrl+C to copy the selected diagnostics");
  }
});
$("go2rtc-test").addEventListener("click", () => { checkGo2rtc().catch(() => {}); });
ext.storage.onChanged.addListener((changes, area) => {
  const p = area === "local" && changes.player && changes.player.newValue;
  if (p && p.settings) follow(p.settings);
});
load().then(fillTestCameras).catch(() => {});
setInterval(async () => { // the state follows the connection (connecting, connected, refused)
  const [r, st] = [await ask({ type: "get_settings" }), await ask({ type: "state" })];
  showState(translator(language(r.settings && r.settings.language)), r.ha.mode, st.state);
}, 2000);
