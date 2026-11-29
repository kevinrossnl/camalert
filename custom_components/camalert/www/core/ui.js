// CamAlert - show IP cameras on your TV.
// Copyright (C) 2026 CamAlert developers. Licensed under the GNU GPL v2 (see LICENSE).
//
// The browser player's screen (#92, #127): photo window, live window, several cameras, mosaic, notification and a
// short notice, drawn into a shadow root so the page's own styles (a Home Assistant dashboard) never mix in.
// Geometry, colours and texts come from the core (generated.js, i18n.js): the same window as on the TV.
import { DATA } from "./generated.js";
import { TEXTS } from "./i18n.js";
import { pictureSources, urls } from "./pictures.js";

const FRAME_EVERY_MS = 1000; // a new frame.jpeg while no warm feed exists
const LIVE_TIMEOUT_MS = 6000; // WebRTC must show video by then, else MJPEG
const STREAM_TIMEOUT_MS = 8000; // #138: an MJPEG stream must bring a complete frame every so often
const FIRST_FRAME_MS = 3000; // a warm feed brings its first frame quickly; none by then: single frames at once
const NOTICE_MS = 4000;

/** The language of the player's texts: the setting, else the browser's, else English. */
export function language(setting, nav = globalThis.navigator) {
  if (setting && setting !== "system" && TEXTS[setting]) return setting;
  const l = String((nav && nav.language) || "en").slice(0, 2).toLowerCase();
  return TEXTS[l] ? l : "en";
}

/** The clock text "14:08" in the player's language (24 hours except English), not the browser's locale. */
export function clockText(date, lang) {
  const opts = { hour: "2-digit", minute: "2-digit" };
  if (lang !== "en") opts.hourCycle = "h23";
  return date.toLocaleTimeString(lang || "en", opts);
}

export function translator(lang) {
  const t = TEXTS[lang] || {};
  return (msgid) => t[msgid] || msgid;
}

/** (x, y, w, h, titleH) of the window for a screen size, as layout.window_geometry() in the core. */
export function windowGeometry(position, size, screenW, screenH, textSize = "normal") {
  const f = screenW / 1920;
  const [bw, bh] = DATA.sizes[size] || DATA.sizes.medium;
  const w = Math.round(bw * f);
  const h = Math.round(bh * f);
  const title = Math.round(DATA.titleSizes.normal[0] * f * (DATA.textSizes[textSize] || 1));
  const margin = Math.round(40 * f);
  const x = ["top_left", "bottom_left"].includes(position) ? margin : screenW - w - margin;
  const y = ["top_left", "top_right"].includes(position) ? margin : screenH - (h + title) - margin;
  return { x, y, w, h, title };
}

/** Tiles {x, y, w, h} for n cameras in a 1x1, 2x2 or 3x3 grid with 16:9 tiles, centred (layout.grid()). */
export function grid(n, screenW, screenH, gap = 8) {
  const cols = n <= 1 ? 1 : n <= 4 ? 2 : 3;
  const rows = Math.ceil(n / cols);
  let w = Math.floor((screenW - gap * (cols + 1)) / cols);
  let h = Math.floor(w * 9 / 16);
  if (h * rows + gap * (rows + 1) > screenH) {
    h = Math.floor((screenH - gap * (rows + 1)) / rows);
    w = Math.floor(h * 16 / 9);
  }
  const x0 = Math.floor((screenW - (w * cols + gap * (cols - 1))) / 2);
  const y0 = Math.floor((screenH - (h * rows + gap * (rows - 1))) / 2);
  return Array.from({ length: n }, (_, i) => ({
    x: x0 + (i % cols) * (w + gap), y: y0 + Math.floor(i / cols) * (h + gap), w, h,
  }));
}

/** The title with the priority word in front (style.marked_title). */
export function markedTitle(title, priority, border, tr) {
  if (!["steady", "flash"].includes(border) || !DATA.priorityMarks[priority]) return title;
  const word = tr(DATA.priorityMarks[priority]);
  return title ? `${word} · ${title}` : word;
}

const CSS = `
:host { all: initial; }
.layer { position: fixed; inset: 0; pointer-events: none; z-index: 2147483000; font-family: sans-serif; }
.win, .mosaic, .note, .notice { position: fixed; background: ${DATA.background}; color: ${DATA.textColour};
  pointer-events: auto; box-sizing: border-box; overflow: hidden; }
.win { border: 4px solid transparent; box-shadow: 0 4px 24px rgba(0,0,0,.6); }
.win.flash { animation: flash ${DATA.flashMs * 2}ms step-end infinite; }
@keyframes flash { 50% { border-color: transparent; } }
.bar { display: flex; align-items: center; padding: 0 .6em; white-space: nowrap; overflow: hidden;
  text-overflow: ellipsis; }
.body { position: relative; display: grid; gap: 2px; background: #000; }
.tile { position: relative; background: #000; overflow: hidden; }
.tile img, .tile video { width: 100%; height: 100%; object-fit: contain; display: block; }
.tile .msg { position: absolute; inset: 0; z-index: 2; box-sizing: border-box; display: flex; flex-direction: column;
  align-items: center; justify-content: center; gap: .4em; padding: .5em; text-align: center; line-height: 1.3;
  color: ${DATA.textColour}; font-size: clamp(14px, 5vmin, 28px); background: rgba(0,0,0,.55);
  text-shadow: 0 1px 2px #000; }
.tile .msg .hint { font-size: .7em; color: #ddd; }
.tile .name { position: absolute; left: 0; right: 0; bottom: 0; padding: .2em .5em; background: rgba(0,0,0,.55); }
.mosaic { inset: 0; background: #000; }
.note { right: 2vw; bottom: 3vh; width: 28vw; min-width: 260px; border-radius: 6px; padding: .5em;
  border: 4px solid transparent; }
.note img { width: 100%; display: block; margin-top: .4em; }
.talk { margin-left: auto; padding: .1em .8em; border-radius: 1em; border: 0; font: inherit; font-size: .8em;
  background: #444; color: #fff; cursor: pointer; }
.talk.on { background: #c0392b; }
.notice { left: 50%; bottom: 6vh; transform: translateX(-50%); padding: .6em 1.2em; border-radius: 6px; }
`;

const enc = new TextEncoder();
const dec = new TextDecoder();

function indexOf(buf, pat, from = 0) {
  outer: for (let i = from; i <= buf.length - pat.length; i++) {
    for (let j = 0; j < pat.length; j++) if (buf[i + j] !== pat[j]) continue outer;
    return i;
  }
  return -1;
}

/** The boundary of a multipart Content-Type ("multipart/x-mixed-replace; boundary=frame" -> "frame"). */
export function boundaryOf(contentType) {
  const m = /boundary="?([^";]+)"?/i.exec(String(contentType || ""));
  return m ? m[1].replace(/^--/, "") : "frame";
}

/** #138: splits a multipart/x-mixed-replace MJPEG stream into complete JPEG frames. push(bytes) returns the frames
 *  that are complete so far; a part is complete at its Content-Length, or (without one) at the next boundary. Only
 *  complete frames are drawn, so a stream that stops in the middle of a frame never shows half a picture. */
export class MjpegParts {
  constructor(boundary = "frame", maxBytes = 8 * 1024 * 1024) {
    this.mark = enc.encode(`--${boundary}`);
    this.max = maxBytes;
    this.buf = new Uint8Array(0);
  }

  push(chunk) {
    const joined = new Uint8Array(this.buf.length + chunk.length);
    joined.set(this.buf);
    joined.set(chunk, this.buf.length);
    this.buf = joined;
    const out = [];
    for (;;) {
      const start = indexOf(this.buf, this.mark);
      if (start < 0) break;
      const headEnd = indexOf(this.buf, enc.encode("\r\n\r\n"), start);
      if (headEnd < 0) break;
      const head = dec.decode(this.buf.subarray(start, headEnd));
      const len = /content-length:\s*(\d+)/i.exec(head);
      const body = headEnd + 4;
      let end;
      if (len) {
        end = body + Number(len[1]);
        if (this.buf.length < end) break;
      } else {
        end = indexOf(this.buf, this.mark, body);
        if (end < 0) break;
        while (end > body && (this.buf[end - 1] === 10 || this.buf[end - 1] === 13)) end -= 1;
      }
      out.push(this.buf.slice(body, end));
      this.buf = this.buf.slice(end);
    }
    if (this.buf.length > this.max) throw new Error("frame too large");
    return out;
  }
}

/** A whole JPEG: starts with SOI (FF D8) and ends with EOI (FF D9). A cut-off picture still has its full size in the
 *  header, and a browser draws the missing part black: such a frame is never shown (#138 follow-up). */
export function completeJpeg(bytes) {
  const n = bytes.length;
  return n >= 4 && bytes[0] === 0xff && bytes[1] === 0xd8 && bytes[n - 2] === 0xff && bytes[n - 1] === 0xd9;
}

/** Decodes a picture off screen first, so the visible one is only swapped for a picture that is ready (the old
 *  frame stays on screen meanwhile, never an empty or half-decoded image). */
async function decoded(url) {
  if (typeof Image !== "function") return;
  const im = new Image();
  im.src = url;
  if (im.decode) await im.decode();
}

class Tile {
  constructor(view, cam, el, live) {
    this.view = view;
    this.cam = cam;
    this.el = el;
    this.live = live;
    this.stopped = false;
    this.timer = null;
    this.urlObj = null;
    this.pc = null;
    this.fails = 0;
    this.abort = null; // the MJPEG fetch (#138)
    this.watch = null;
    this.streamImg = null;
    this.fellBack = false;
    this.refused = false;
    this.msg = document.createElement("div");
    this.msg.className = "msg";
    this._say("Loading picture...");
  }

  /** A message over the tile, readable on any picture; shown again when a picture was there before. */
  _say(msgid, hint = null) {
    const tr = this.view.tr;
    this.msg.textContent = "";
    const text = document.createElement("div");
    text.className = "text";
    text.textContent = tr(msgid);
    this.msg.appendChild(text);
    if (hint) {
      const h = document.createElement("div");
      h.className = "hint";
      h.textContent = tr(hint);
      this.msg.appendChild(h);
    }
    if (this.msg.parentNode !== this.el) this.el.appendChild(this.msg);
  }

  /** Adds a picture element under the message (the message may already be gone). */
  _add(node) {
    if (this.msg.parentNode === this.el) this.el.insertBefore(node, this.msg);
    else this.el.appendChild(node);
  }

  /** Home Assistant refused the token (401/403): no more requests from this window. With ip_ban_enabled every
   *  refused request counts as a failed login, so polling on would get the computer banned. */
  _refuse(status) {
    if (this.refused) return;
    this.refused = true;
    this._stopStream();
    if (this.timer) clearTimeout(this.timer);
    this.timer = null;
    if (this.pc) this.pc.close();
    this.pc = null;
    this.view.player.log(`picture ${this.cam}: Home Assistant refused the access token (HTTP ${status})`, "error");
    this._say("Home Assistant refused the access token", (this.view.deps.hints || {}).refused);
  }

  async start() {
    const p = this.view.player;
    if (!p.configured()) {
      this._say("go2rtc address not set", (this.view.deps.hints || {}).not_set);
      return;
    }
    if (this.live) {
      try {
        await this._webrtc();
        return;
      } catch (e) {
        if (e.status === 401 || e.status === 403) return this._refuse(e.status);
        p.log(`live ${this.cam}: WebRTC failed (${e.message}), MJPEG instead`);
      }
      const at = source(p, this.cam);
      await this._stream(urls(at.base, this.cam, "", at.stream).mjpeg);
      return;
    }
    const at = source(p, this.cam);
    const src = pictureSources(at.base, this.cam, p.settings().ready_cameras, at.stream);
    if (src.stream && !this.view.streamless.has(this.cam)) await this._stream(src.stream);
    else if (src.stream) this._frames(urls(at.base, this.cam, "", at.stream).cached, urls(at.base, this.cam, "", at.stream).frame);
    else this._frames(src.first, src.next);
  }

  /** #138: single frames when a stream brings no (more) complete frames, as the other players do. */
  _fallback(why) {
    if (this.stopped || this.fellBack || this.refused) return;
    this.fellBack = true;
    if (!this.live) this.view.noStream(this.cam); // its warm feed did not work: single frames from now on
    this._stopStream();
    this.view.player.log(`picture ${this.cam}: MJPEG ${why}, single frames instead`);
    const at = source(this.view.player, this.cam);
    const u = urls(at.base, this.cam, "", at.stream);
    this._frames(u.cached, u.frame);
  }

  _stopStream() {
    if (this.watch) clearTimeout(this.watch);
    this.watch = null;
    if (this.abort) this.abort.abort();
    this.abort = null;
    if (this.streamImg) {
      this.streamImg.removeAttribute("src");
      this.streamImg.remove();
    }
    this.streamImg = null;
  }

  /** An MJPEG stream (#138): read with fetch and drawn frame by frame, not as a multipart <img>. A browser draws a
   *  multipart <img> as the bytes arrive (half a frame: a strip, then black when the stream stalls) and gives no
   *  way to see that it stalled. Here only complete frames are drawn, and no complete frame for
   *  STREAM_TIMEOUT_MS switches to single frames. */
  async _stream(url) {
    if (this.stopped) return;
    const img = document.createElement("img");
    img.alt = "";
    this.streamImg = img;
    this._add(img);
    const ctrl = new AbortController();
    this.abort = ctrl;
    const watchdog = (why, ms = STREAM_TIMEOUT_MS) => {
      if (this.watch) clearTimeout(this.watch);
      this.watch = setTimeout(() => this._fallback(why), ms);
    };
    watchdog("brought no frame", FIRST_FRAME_MS);
    let shown = null;
    let drawing = false;
    img.onload = () => {
      this.msg.remove();
      watchdog("stalled");
    };
    try {
      const r = await this.view.player.authFetch(url, { signal: ctrl.signal, cache: "no-store" });
      if (r.status === 401 || r.status === 403) return this._refuse(r.status);
      if (!r.ok || !r.body) throw new Error(`HTTP ${r.status}`);
      const parts = new MjpegParts(boundaryOf(r.headers.get("Content-Type")));
      const reader = r.body.getReader();
      for (;;) {
        const { done, value } = await reader.read();
        if (done || this.stopped || this.abort !== ctrl) break;
        const frames = parts.push(value).filter(completeJpeg);
        if (!frames.length || drawing) continue; // still decoding the last one: skip to the newest next time
        const obj = URL.createObjectURL(new Blob([frames[frames.length - 1]], { type: "image/jpeg" }));
        drawing = true;
        decoded(obj).then(() => {
          if (this.stopped || this.abort !== ctrl) return URL.revokeObjectURL(obj);
          img.src = obj; // decoded already: the old frame is replaced at once
          if (shown) URL.revokeObjectURL(shown);
          shown = obj;
        }, () => URL.revokeObjectURL(obj)).finally(() => { drawing = false; });
      }
      if (!this.stopped && this.abort === ctrl) this._fallback("ended");
    } catch (e) {
      if (!this.stopped && this.abort === ctrl) this._fallback(`failed (${e.message})`);
    } finally {
      if (shown) setTimeout(() => URL.revokeObjectURL(shown), 1000);
    }
  }

  _frames(first, next) {
    const img = document.createElement("img");
    img.alt = "";
    this._add(img);
    const load = async (url) => {
      if (this.stopped || this.refused) return;
      const t0 = Date.now();
      try {
        const r = await this.view.player.authFetch(url);
        if (r.status === 401 || r.status === 403) return this._refuse(r.status);
        if (!r.ok) throw new Error(`HTTP ${r.status}`);
        const bytes = new Uint8Array(await r.arrayBuffer());
        if (this.stopped) return;
        if (!completeJpeg(bytes)) throw new Error(`incomplete picture (${bytes.length} bytes)`);
        const obj = URL.createObjectURL(new Blob([bytes], { type: "image/jpeg" }));
        try {
          await decoded(obj); // a broken picture counts as a failure, not as shown
        } catch (err) {
          URL.revokeObjectURL(obj);
          throw err;
        }
        if (this.stopped) return URL.revokeObjectURL(obj);
        img.src = obj;
        if (this.urlObj) URL.revokeObjectURL(this.urlObj);
        this.urlObj = obj;
        this.fails = 0;
        this.msg.remove();
      } catch (e) {
        this.fails += 1;
        if (this.fails === 1) this.view.player.log(`picture ${this.cam}: ${e.message}`, "error");
        if (this.fails >= 2) this._say("Camera not reachable");
      }
      if (!this.stopped && !this.refused) this.timer = setTimeout(() => load(next), Math.max(50, FRAME_EVERY_MS - (Date.now() - t0)));
    };
    load(first);
  }

  async _webrtc() {
    const video = document.createElement("video");
    video.autoplay = true;
    video.playsInline = true;
    video.muted = !this.view.soundAllowed();
    const pc = new RTCPeerConnection({ iceServers: [] });
    this.pc = pc;
    pc.addTransceiver("video", { direction: "recvonly" });
    pc.addTransceiver("audio", { direction: "recvonly" });
    const shown = new Promise((resolve, reject) => {
      pc.ontrack = (e) => {
        if (!video.srcObject) video.srcObject = e.streams[0] || new MediaStream([e.track]);
      };
      video.onplaying = resolve;
      setTimeout(() => reject(new Error("no video")), LIVE_TIMEOUT_MS);
    });
    await pc.setLocalDescription(await pc.createOffer());
    await new Promise((r) => {
      if (pc.iceGatheringState === "complete") return r();
      pc.onicegatheringstatechange = () => pc.iceGatheringState === "complete" && r();
      setTimeout(r, 1500);
    });
    const at = source(this.view.player, this.cam);
    const r = await this.view.player.authFetch(urls(at.base, this.cam, "", at.stream).webrtc, {
      method: "POST", headers: { "Content-Type": "application/sdp" }, body: pc.localDescription.sdp,
    });
    if (!r.ok) throw Object.assign(new Error(`HTTP ${r.status}`), { status: r.status });
    await pc.setRemoteDescription({ type: "answer", sdp: await r.text() });
    this._add(video);
    try {
      await shown;
      this.msg.remove();
    } catch (e) {
      video.remove();
      pc.close();
      this.pc = null;
      throw e;
    }
  }

  stop() {
    this.stopped = true;
    this._stopStream();
    if (this.timer) clearTimeout(this.timer);
    if (this.urlObj) URL.revokeObjectURL(this.urlObj);
    if (this.pc) this.pc.close();
    for (const m of this.el.querySelectorAll("img,video")) {
      m.removeAttribute("src");
      if (m.srcObject) m.srcObject = null;
    }
  }
}

/** {base, stream(name)} of a camera: its go2rtc server (#131); a player without src() has one server. */
export function source(player, cam) {
  return player.src ? player.src(cam) : { base: player.base(), stream: (n) => n };
}

const TALK_MAX_MS = 60000; // talking stops by itself after a minute

/** Talking to a camera from the browser's microphone (#98): WebRTC to go2rtc's "<camera>_talk" stream, whose
 *  exec backchannel sends the audio to the camera's speaker. Needs a secure page (HTTPS) for the microphone. */
export class Talk {
  constructor(player, stream, deps = {}) {
    this.player = player;
    this.stream = stream;
    this.base = deps.base || null; // the go2rtc server of the camera (#131); default the main one
    this.media = deps.media || (globalThis.navigator && globalThis.navigator.mediaDevices);
    this.Peer = deps.Peer || globalThis.RTCPeerConnection;
    this.pc = null;
    this.mic = null;
    this.timer = null;
  }

  static possible(media = globalThis.navigator && globalThis.navigator.mediaDevices, secure = globalThis.isSecureContext) {
    return Boolean(secure && media && media.getUserMedia);
  }

  get on() {
    return this.pc !== null;
  }

  async start() {
    if (this.pc) return;
    this.mic = await this.media.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true } });
    const pc = new this.Peer({ iceServers: [] });
    this.pc = pc;
    for (const t of this.mic.getAudioTracks()) pc.addTransceiver(t, { direction: "sendonly" });
    await pc.setLocalDescription(await pc.createOffer());
    await new Promise((r) => {
      if (pc.iceGatheringState === "complete") return r();
      pc.onicegatheringstatechange = () => pc.iceGatheringState === "complete" && r();
      setTimeout(r, 1500);
    });
    const r = await this.player.authFetch(urls(this.base || this.player.base(), this.stream).webrtc, {
      method: "POST", headers: { "Content-Type": "application/sdp" }, body: pc.localDescription.sdp,
    });
    if (!r.ok) {
      this.stop();
      throw new Error(`HTTP ${r.status}`);
    }
    await pc.setRemoteDescription({ type: "answer", sdp: await r.text() });
    this.timer = setTimeout(() => this.stop(), TALK_MAX_MS);
  }

  stop() {
    if (this.timer) clearTimeout(this.timer);
    this.timer = null;
    if (this.mic) for (const t of this.mic.getTracks()) t.stop();
    this.mic = null;
    if (this.pc) this.pc.close();
    this.pc = null;
  }
}

export class DomView {
  /**
   * @param {HTMLElement} host   element that gets the shadow root (appended to document.body when not attached)
   * @param {Player} player
   * @param {object} deps        link ({direct}), chimeUrl, soundAllowed(), haUrl, hints ({not_set, refused}: an
   *                             extra line under those messages that says where to fix it)
   */
  constructor(host, player, deps) {
    this.player = player;
    this.link = deps.link;
    this.deps = deps;
    this.root = host.shadowRoot || host.attachShadow({ mode: "open" });
    const style = document.createElement("style");
    style.textContent = CSS;
    this.layer = document.createElement("div");
    this.layer.className = "layer";
    this.root.append(style, this.layer);
    this.tiles = [];
    this.current = null;
    this.noteTimer = null;
    this.streamless = new Set(deps.streamless || []); // cameras whose MJPEG stream failed in this session
  }

  /** A camera's MJPEG stream brought nothing: remember it (the extension keeps it for every alert window). */
  noStream(cam) {
    this.streamless.add(cam);
    if (this.deps.onNoStream) this.deps.onNoStream(cam);
  }

  get tr() {
    return translator(language(this.player.settings().language));
  }

  soundAllowed() {
    return this.deps.soundAllowed ? this.deps.soundAllowed() : false;
  }

  _clear() {
    if (this.talk) this.talk.stop();
    this.talk = null;
    for (const t of this.tiles) t.stop();
    this.tiles = [];
    if (this.current) this.current.remove();
    this.current = null;
  }

  _tiles(body, cams, live, names) {
    for (const cam of cams) {
      const el = document.createElement("div");
      el.className = "tile";
      el.dataset.camera = cam;
      if (names) {
        const n = document.createElement("div");
        n.className = "name";
        n.textContent = this.player.title(cam);
        el.appendChild(n);
      }
      body.appendChild(el);
      const t = new Tile(this, cam, el, live);
      this.tiles.push(t);
      t.start();
    }
  }

  window({ cams, mode, priority, label }) {
    this._clear();
    const s = this.player.settings();
    const W = globalThis.innerWidth || 1920;
    const H = globalThis.innerHeight || 1080;
    let g = windowGeometry(s.position, s.size, W, H, s.text_size);
    if (this.deps.fill) {  // the extension's own popup window: the window fills it
      const t = Math.round(DATA.titleSizes.normal[0] * (DATA.textSizes[s.text_size] || 1) * 0.75);
      g = { x: 0, y: 0, w: W - 8, h: H - t - 8, title: t };
    }
    const el = document.createElement("div");
    el.className = "win";
    el.dataset.screen = mode === "live" ? "live" : cams.length > 1 ? "strip" : "photo";
    el.dataset.priority = priority;
    Object.assign(el.style, { left: `${g.x}px`, top: `${g.y}px`, width: `${g.w + 8}px` });
    const colour = DATA.priorityColours[priority];
    if (colour && s.priority_border !== "off") {
      el.style.borderColor = colour;
      if (s.priority_border === "flash") el.classList.add("flash");
    }
    const bar = document.createElement("div");
    bar.className = "bar";
    Object.assign(bar.style, { height: `${g.title}px`, fontSize: `${Math.round(g.title * 0.62)}px` });
    const title = cams.map((c) => this.player.title(c)).join(", ");
    bar.textContent = markedTitle(label ? `${title} · ${label}` : title, priority, s.priority_border, this.tr);
    const body = document.createElement("div");
    body.className = "body";
    const cols = cams.length <= 1 ? 1 : cams.length <= 4 ? 2 : 3;
    Object.assign(body.style, { height: `${g.h}px`, gridTemplateColumns: `repeat(${cols}, 1fr)` });
    el.append(bar, body);
    el.addEventListener("click", () => this.player.controller.hide());
    this.layer.appendChild(el);
    this.current = el;
    this._tiles(body, cams, mode === "live", cams.length > 1);
    if (cams.length === 1) this._talkButton(el, bar, cams[0]);
  }

  /** #98: a "Talk" button in the title bar when go2rtc has a talk-back stream for the camera. */
  async _talkButton(el, bar, cam) {
    const stream = await this.player.talkStream(cam);
    if (!stream || this.current !== el) return;
    const btn = document.createElement("button");
    btn.className = "talk";
    btn.textContent = this.tr("Talk");
    btn.addEventListener("click", async (e) => {
      e.stopPropagation(); // a click on the window closes it; this one must not
      if (!Talk.possible(this.deps.media, this.deps.secure ?? globalThis.isSecureContext)) {
        this.toast(this.tr("Talking needs the page over HTTPS"));
        return;
      }
      if (this.talk && this.talk.on) {
        this.talk.stop();
      } else {
        this.talk = new Talk(this.player, stream, { media: this.deps.media, Peer: this.deps.Peer,
                                                    base: source(this.player, cam).base });
        try {
          await this.talk.start();
        } catch (err) {
          this.player.log(`talk ${cam}: ${err.message}`);
          this.toast(this.tr("Talking did not start"));
        }
      }
      const on = Boolean(this.talk && this.talk.on);
      btn.classList.toggle("on", on);
      btn.textContent = this.tr(on ? "Stop talking" : "Talk");
    });
    bar.appendChild(btn);
  }

  async mosaic(cams, _seconds) {
    this._clear();
    const el = document.createElement("div");
    el.className = "mosaic";
    el.dataset.screen = "mosaic";
    el.addEventListener("click", () => this.player.controller.hide());
    this.layer.appendChild(el);
    this.current = el;
    let names = cams;
    if (!names) {
      try {
        names = await this.player.overview();
      } catch (e) {
        names = [];
      }
    }
    if (this.current !== el) return;
    const W = globalThis.innerWidth || 1920;
    const H = globalThis.innerHeight || 1080;
    const cells = grid(names.length, W, H);
    names.forEach((cam, i) => {
      const c = cells[i];
      const tile = document.createElement("div");
      tile.className = "tile";
      tile.dataset.camera = cam;
      Object.assign(tile.style, { position: "absolute", left: `${c.x}px`, top: `${c.y}px`, width: `${c.w}px`,
                                   height: `${c.h}px` });
      const n = document.createElement("div");
      n.className = "name";
      n.textContent = this.player.title(cam);
      tile.appendChild(n);
      el.appendChild(tile);
      const t = new Tile(this, cam, tile, false);
      this.tiles.push(t);
      t.start();
    });
  }

  async notification({ cam, priority, label, seconds }) {
    if (this.note) this.note.remove();
    if (this.noteTimer) clearTimeout(this.noteTimer);
    const s = this.player.settings();
    const el = document.createElement("div");
    el.className = "note";
    el.dataset.screen = "notification";
    const colour = DATA.priorityColours[priority];
    if (colour && s.priority_border !== "off") el.style.borderColor = colour;
    const title = this.player.title(cam);
    el.textContent = markedTitle(label ? `${title} · ${label}` : title, priority, s.priority_border, this.tr);
    el.addEventListener("click", () => this._closeNote());
    this.layer.appendChild(el);
    this.note = el;
    this.noteTimer = setTimeout(() => this._closeNote(), (seconds || 10) * 1000);
    try {
      const at = source(this.player, cam);
      const r = await this.player.authFetch(urls(at.base, cam, "", at.stream).cached);
      if (r.ok && this.note === el) {
        const img = document.createElement("img");
        img.alt = "";
        img.src = URL.createObjectURL(await r.blob());
        el.appendChild(img);
      }
    } catch (e) {
      /* the text alone */
    }
  }

  _closeNote() {
    if (this.note) this.note.remove();
    this.note = null;
  }

  hide() {
    this._clear();
  }

  chime() {
    if (!this.deps.chimeUrl) return;
    try {
      const a = new Audio(this.deps.chimeUrl);
      const p = a.play();
      if (p && p.catch) p.catch(() => {});
    } catch (e) {
      /* sound blocked until the page was tapped once */
    }
  }

  toast(code) {
    const text = code === "settings_received" ? this.tr("Settings received from Home Assistant") : code;
    const el = document.createElement("div");
    el.className = "notice";
    el.textContent = text;
    this.layer.appendChild(el);
    setTimeout(() => el.remove(), NOTICE_MS);
  }

  status() {
    return this.current ? this.current.dataset.screen : this.note ? "notification" : "none";
  }
}
