// CamAlert - show IP cameras on your TV.
// Copyright (C) 2026 CamAlert developers. Licensed under the GNU GPL v2 (see LICENSE).
//
// The browser player's screen (#92, #127): photo window, live window, several cameras, mosaic, notification and a
// short notice, drawn into a shadow root so the page's own styles (a Home Assistant dashboard) never mix in.
// Geometry, colours and texts come from the core (generated.js, i18n.js): the same window as on the TV.
import { DATA } from "./generated.js";
import { TEXTS } from "./i18n.js";
import { parseReady, urls } from "./pictures.js";

const FRAME_EVERY_MS = 1000; // a new frame.jpeg while no warm feed exists
const LIVE_TIMEOUT_MS = 6000; // WebRTC must show video by then, else MJPEG
const STREAM_TIMEOUT_MS = 8000; // #138: an MJPEG stream must bring a complete frame every so often
const FIRST_FRAME_MS = 8000; // a warm feed (<camera>_jpeg: ffmpeg waits for a keyframe) brings its first frame within a few s
const PLACEHOLDER_MS = 1000; // no frame of the warm feed by then: one single frame until it comes
const PROBE_MS = 1500; // the camera's own stream.mjpeg (no warm feed): an H264 camera brings none, so short
const DIAG_MS = 500; // the diagnostics overlay is drawn again this often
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
.diag { position: absolute; left: 4px; bottom: 4px; z-index: 3; max-width: calc(100% - 8px); box-sizing: border-box;
  padding: .3em .5em; background: rgba(0,0,0,.75); color: #fff; font: 12px/1.35 monospace; white-space: pre-wrap;
  pointer-events: none; }
.diag-btn { margin-left: .5em; padding: 0 .5em; border-radius: 1em; border: 1px solid #888; background: transparent;
  color: inherit; font: inherit; font-size: .7em; cursor: pointer; }
.diag-btn::after { content: "i"; }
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
  if (typeof Image !== "function") return null;
  const im = new Image();
  im.src = url;
  if (im.decode) await im.decode();
  return im;
}

/** The address of a picture for the diagnostics: path and the stream name only (no host, token or signature). */
export function safeSource(url) {
  try {
    const u = new URL(url, "http://x");
    const src = u.searchParams.get("src");
    return u.pathname.replace(/^\/api\/camalert\/go2rtc\/[a-z0-9]+/, "") + (src ? `?src=${src}` : "");
  } catch (e) {
    return "";
  }
}

/** Waits until the offer has its ICE candidates (go2rtc gets no trickle ICE), at most 1.5 s. */
function gathered(pc) {
  return new Promise((r) => {
    if (pc.iceGatheringState === "complete") return r();
    pc.onicegatheringstatechange = () => pc.iceGatheringState === "complete" && r();
    setTimeout(r, 1500);
  });
}

/** {frames, w, h, fps} of the received video from RTCPeerConnection.getStats() (#143); fps from the decoder's
 *  own number, else from the frames since the previous reading. null when there is no video yet. */
export function inboundVideo(report, prev = null) {
  if (!report) return null;
  let v = null;
  report.forEach((x) => { if (x.type === "inbound-rtp" && (x.kind || x.mediaType) === "video") v = x; });
  if (!v) return null;
  const frames = v.framesDecoded || 0;
  let fps = typeof v.framesPerSecond === "number" ? v.framesPerSecond : null;
  if (fps === null && prev && v.timestamp > prev.t) fps = ((frames - prev.frames) * 1000) / (v.timestamp - prev.t);
  return { frames, w: v.frameWidth || 0, h: v.frameHeight || 0, fps, t: v.timestamp || 0 };
}

/** Whether go2rtc's WebRTC brings video to this browser (#143, the options page's go2rtc test): an offer, go2rtc's
 *  answer, then a track and a connected ICE path (port 8555 reachable, the right candidates) within timeoutMs.
 *  fetcher(url, opts) adds the token where needed. {ok, error, status}. */
export async function webrtcWorks(fetcher, url, { Peer = globalThis.RTCPeerConnection, timeoutMs = LIVE_TIMEOUT_MS } = {}) {
  if (!Peer) return { ok: false, error: "no WebRTC in this browser" };
  const pc = new Peer({ iceServers: [] });
  let timer = null;
  try {
    pc.addTransceiver("video", { direction: "recvonly" });
    let track = false;
    const connected = new Promise((resolve, reject) => {
      const check = () => {
        if (track && ["connected", "completed"].includes(pc.iceConnectionState)) resolve();
        if (pc.iceConnectionState === "failed") reject(new Error("no connection (port 8555 or candidates)"));
      };
      pc.ontrack = () => { track = true; check(); };
      pc.oniceconnectionstatechange = check;
      timer = setTimeout(() => reject(new Error(track ? "no connection (port 8555 or candidates)" : "no video")),
                         timeoutMs);
    });
    connected.catch(() => {});
    await pc.setLocalDescription(await pc.createOffer());
    await gathered(pc);
    const r = await fetcher(url, { method: "POST", headers: { "Content-Type": "application/sdp" },
                                   body: pc.localDescription.sdp });
    if (!r.ok) return { ok: false, error: `HTTP ${r.status}`, status: r.status };
    await pc.setRemoteDescription({ type: "answer", sdp: await r.text() });
    await connected;
    return { ok: true };
  } catch (e) {
    return { ok: false, error: e.message || String(e) };
  } finally {
    clearTimeout(timer);
    pc.close();
  }
}

class Tile {
  /** opts.webrtc: a photo window tries the camera's own stream over WebRTC first (#143). */
  constructor(view, cam, el, live, opts = {}) {
    this.view = view;
    this.webrtc = !!opts.webrtc;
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
    // diagnostics (#139): how the picture comes, how well, and what went wrong
    this.d = { method: null, source: "", frames: 0, times: [], last: 0, w: 0, h: 0, fallbacks: [], error: "" };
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
    this.d.error = `HTTP ${status}: Home Assistant refused the access token`;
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
        await this._webrtc(() => this._liveMjpeg());
        return;
      } catch (e) {
        if (e.status === 401 || e.status === 403) return this._refuse(e.status);
        if (this.stopped) return;
        this.d.fallbacks.push(`WebRTC ${e.message}`);
        p.log(`live ${this.cam}: WebRTC failed (${e.message}), MJPEG instead`);
      }
      await this._liveMjpeg();
      return;
    }
    // the order of the photo window: the warm feed (Keep cameras ready, or the <camera>_jpeg helper), else the
    // camera's own MJPEG, else single frames; a camera whose stream brought nothing goes to single frames at once
    if (p.ensureStreamInfo) await p.ensureStreamInfo();
    if (this.stopped) return;
    const at = source(p, this.cam);
    const u = urls(at.base, this.cam, p.readyText ? p.readyText() : p.settings().ready_cameras, at.stream);
    // #143: where the player plays video itself (browser extension), the camera's own stream over WebRTC first:
    // full resolution and frame rate without transcoding; a single frame stands in while it connects. A camera
    // whose WebRTC brought no video goes the usual way from now on (remembered like a stream without MJPEG).
    if (this.webrtc && !this.view.noWebrtc.has(this.cam)) {
      const ph = setTimeout(() => this._placeholder(u.cached), PLACEHOLDER_MS);
      try {
        await this._webrtc(() => this._photo(u));
        return;
      } catch (e) {
        clearTimeout(ph);
        if (e.status === 401 || e.status === 403) return this._refuse(e.status);
        if (this.stopped) return;
        this.d.fallbacks.push(`WebRTC ${e.message}`);
        p.log(`picture ${this.cam}: WebRTC failed (${e.message}), MJPEG instead`);
        this.view.noWebrtcFor(this.cam);
      }
    }
    await this._photo(u);
  }

  /** The live window without WebRTC: the camera's own MJPEG, else single frames. */
  async _liveMjpeg() {
    if (this.stopped || this.refused) return;
    const at = source(this.view.player, this.cam);
    this.d.method = "mjpeg";
    await this._stream(urls(at.base, this.cam, "", at.stream).mjpeg, PROBE_MS);
  }

  /** The photo window without WebRTC: warm feed, else the camera's own MJPEG, else single frames. */
  async _photo(u) {
    const p = this.view.player;
    if (this.stopped || this.refused) return;
    if (this.view.streamless.has(this.cam)) return this._frames(u.cached, u.frame);
    const ready = parseReady(p.readyText ? p.readyText() : p.settings().ready_cameras)[this.cam];
    this.d.method = ready && ready !== this.cam ? `helper:${ready}` : "mjpeg";
    // a warm feed may need a few s (ffmpeg waits for a keyframe): one single frame meanwhile, only when its
    // first frame is late (a single frame of an H264 camera costs go2rtc an ffmpeg run too)
    if (ready) setTimeout(() => this._placeholder(u.cached), PLACEHOLDER_MS);
    await this._stream(ready ? u.warm : u.mjpeg, ready ? FIRST_FRAME_MS : PROBE_MS);
  }

  /** A frame is on screen (diagnostics). */
  _frame(im) {
    const now = Date.now();
    this.d.frames += 1;
    this.d.last = now;
    this.d.times = this.d.times.filter((t) => now - t < 5000).concat([now]);
    if (im && im.naturalWidth) [this.d.w, this.d.h] = [im.naturalWidth, im.naturalHeight];
  }

  /** #138: single frames when a stream brings no (more) complete frames, as the other players do. */
  _fallback(why) {
    if (this.stopped || this.fellBack || this.refused) return;
    this.fellBack = true;
    this.d.fallbacks.push(`MJPEG ${why}`);
    this.d.error = `MJPEG ${why}`;
    if (!this.live) this.view.noStream(this.cam); // its warm feed did not work: single frames from now on
    this._stopStream();
    this.view.player.log(`picture ${this.cam}: MJPEG ${why}, single frames instead`);
    const at = source(this.view.player, this.cam);
    const u = urls(at.base, this.cam, "", at.stream);
    this._frames(u.cached, u.frame);
  }

  /** One single frame on screen while a warm feed starts; the first frame of the stream replaces it. */
  async _placeholder(url) {
    if (this.ph || this.stopped || this.refused || this.fellBack || this.d.frames > 0 || this.d.method === "webrtc") return;
    try {
      const r = await this.view.player.authFetch(url);
      if (!r.ok) return;
      const bytes = new Uint8Array(await r.arrayBuffer());
      if (this.stopped || this.d.frames > 0 || this.fellBack || this.d.method === "webrtc" || !completeJpeg(bytes)) return;
      const obj = URL.createObjectURL(new Blob([bytes], { type: "image/jpeg" }));
      const im = await decoded(obj).catch(() => null);
      if (!im || this.ph || this.stopped || this.d.frames > 0 || this.fellBack || this.d.method === "webrtc") {
        return URL.revokeObjectURL(obj);
      }
      const img = document.createElement("img");
      img.alt = "";
      img.src = obj;
      this.ph = { img, obj };
      this._add(img);
      this.msg.remove();
    } catch (e) {
      /* the stream or the single frames show the picture or the error */
    }
  }

  _dropPlaceholder() {
    if (!this.ph) return;
    this.ph.img.remove();
    URL.revokeObjectURL(this.ph.obj);
    this.ph = null;
  }

  _stopStream() {
    this._dropPlaceholder();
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
  async _stream(url, firstMs = FIRST_FRAME_MS) {
    if (this.stopped) return;
    this.d.source = safeSource(url);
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
    watchdog("brought no frame", firstMs);
    let shown = null;
    let drawing = false;
    img.onload = () => {
      this._dropPlaceholder();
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
        decoded(obj).then((im) => {
          if (this.stopped || this.abort !== ctrl) return URL.revokeObjectURL(obj);
          img.src = obj; // decoded already: the old frame is replaced at once
          this._frame(im);
          if (shown) URL.revokeObjectURL(shown);
          shown = obj;
        }, () => URL.revokeObjectURL(obj)).finally(() => { drawing = false; });
      }
      if (!this.stopped && this.abort === ctrl) this._fallback(shown ? "ended" : "empty");
    } catch (e) {
      if (!this.stopped && this.abort === ctrl) this._fallback(`failed (${e.message})`);
    } finally {
      if (shown) setTimeout(() => URL.revokeObjectURL(shown), 1000);
    }
  }

  _frames(first, next) {
    this.d.method = "frames";
    this.d.source = safeSource(next);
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
        let im;
        try {
          im = await decoded(obj); // a broken picture counts as a failure, not as shown
        } catch (err) {
          URL.revokeObjectURL(obj);
          throw err;
        }
        if (this.stopped) return URL.revokeObjectURL(obj);
        img.src = obj;
        this._dropPlaceholder();
        this._frame(im);
        if (this.urlObj) URL.revokeObjectURL(this.urlObj);
        this.urlObj = obj;
        this.fails = 0;
        this.msg.remove();
      } catch (e) {
        this.fails += 1;
        this.d.error = e.message;
        if (this.fails === 1) this.view.player.log(`picture ${this.cam}: ${e.message}`, "error");
        if (this.fails >= 2) this._say("Camera not reachable");
      }
      if (!this.stopped && !this.refused) this.timer = setTimeout(() => load(next), Math.max(50, FRAME_EVERY_MS - (Date.now() - t0)));
    };
    load(first);
  }

  /** The camera's own stream over WebRTC (go2rtc's /api/webrtc, through Home Assistant or straight): resolves when
   *  the video plays, rejects when none comes within LIVE_TIMEOUT_MS. lost(): the connection failed later on. */
  async _webrtc(lost = null) {
    const video = document.createElement("video");
    video.autoplay = true;
    video.playsInline = true;
    video.muted = !this.view.soundAllowed();
    const pc = new RTCPeerConnection({ iceServers: [] });
    this.pc = pc;
    pc.addTransceiver("video", { direction: "recvonly" });
    pc.addTransceiver("audio", { direction: "recvonly" });
    let timer = null;
    const shown = new Promise((resolve, reject) => {
      pc.ontrack = (e) => {
        if (!video.srcObject) video.srcObject = e.streams[0] || new MediaStream([e.track]);
      };
      video.onplaying = resolve;
      timer = setTimeout(() => reject(new Error("no video")), LIVE_TIMEOUT_MS);
    });
    shown.catch(() => {}); // the offer or the answer may fail first
    const at = source(this.view.player, this.cam);
    const url = urls(at.base, this.cam, "", at.stream).webrtc;
    try {
      await pc.setLocalDescription(await pc.createOffer());
      await gathered(pc);
      const r = await this.view.player.authFetch(url, {
        method: "POST", headers: { "Content-Type": "application/sdp" }, body: pc.localDescription.sdp,
      });
      if (!r.ok) throw Object.assign(new Error(`HTTP ${r.status}`), { status: r.status });
      await pc.setRemoteDescription({ type: "answer", sdp: await r.text() });
      if (this.stopped) throw new Error("stopped");
      this._add(video);
      await shown;
    } catch (e) {
      clearTimeout(timer);
      video.remove();
      video.srcObject = null;
      pc.close();
      if (this.pc === pc) this.pc = null;
      throw e;
    }
    clearTimeout(timer);
    this._dropPlaceholder();
    this.d.method = "webrtc";
    this.d.source = safeSource(url);
    this.msg.remove();
    this._videoStats(video, pc);
    pc.onconnectionstatechange = () => { // e.g. go2rtc restarted: the other way instead of a frozen picture
      if (pc.connectionState !== "failed" || this.stopped || this.pc !== pc) return;
      this.d.fallbacks.push("WebRTC lost");
      this.d.error = "WebRTC connection lost";
      this.view.player.log(`picture ${this.cam}: WebRTC connection lost, MJPEG instead`);
      pc.close();
      this.pc = null;
      video.remove();
      video.srcObject = null;
      this.d.method = null;
      if (lost) lost();
    };
  }

  /** Diagnostics of a WebRTC video (#143): every decoded frame counts (requestVideoFrameCallback), else the
   *  receiver's statistics once a second; the resolution is the video's own. */
  _videoStats(video, pc) {
    const alive = () => !this.stopped && this.pc === pc;
    if (typeof video.requestVideoFrameCallback === "function") {
      const tick = (now, meta) => {
        if (!alive()) return;
        this._frame(null);
        [this.d.w, this.d.h] = [(meta && meta.width) || video.videoWidth, (meta && meta.height) || video.videoHeight];
        video.requestVideoFrameCallback(tick);
      };
      video.requestVideoFrameCallback(tick);
      return;
    }
    let prev = null;
    const poll = async () => {
      if (!alive()) return;
      const s = inboundVideo(await pc.getStats().catch(() => null), prev);
      if (s) {
        prev = s;
        Object.assign(this.d, { frames: s.frames, w: s.w || video.videoWidth, h: s.h || video.videoHeight,
                                fps: s.fps, last: s.frames > this.d.frames ? Date.now() : this.d.last });
      }
      setTimeout(poll, 1000);
    };
    poll();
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
   * @param {object} deps        link ({direct}), chimeUrl, soundAllowed(), haUrl, webrtc (photo windows, not the
   *                             mosaic, try WebRTC first, #143), noWebrtc / onNoWebrtc, hints ({not_set, refused}: an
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
    this.noWebrtc = new Set(deps.noWebrtc || []); // #143: cameras whose WebRTC brought no video
    this._diagOn = !!deps.diagnostics;
  }

  /** Diagnostics over the window (#139): how each picture comes and how well. D key or the "i" button. */
  get diagnostics() {
    return !!this._diagOn;
  }

  toggleDiagnostics(on = !this._diagOn) {
    this._diagOn = on;
    if (on) this._showDiagnostics();
    else {
      if (this.diagTimer) clearInterval(this.diagTimer);
      this.diagTimer = null;
      if (this.diagEl) this.diagEl.remove();
      this.diagEl = null;
    }
  }

  _showDiagnostics() {
    if (!this.current || this.diagEl) return;
    this.diagEl = document.createElement("div");
    this.diagEl.className = "diag";
    this.current.appendChild(this.diagEl);
    const draw = () => { if (this.diagEl) this.diagEl.textContent = this.diagnosticsLines().join("\n"); };
    draw();
    this.diagTimer = setInterval(draw, DIAG_MS);
  }

  /** The diagnostics as text lines (also for "Copy diagnostics"): never a token or a host name. */
  diagnosticsLines(now = Date.now()) {
    const tr = this.tr;
    const out = [];
    for (const t of this.tiles) {
      const d = t.d;
      const m = d.method || "";
      const method = m.startsWith("helper:") ? tr("moving via {name}").replace("{name}", m.slice(7))
        : m === "mjpeg" ? tr("moving (MJPEG)") : m === "frames" ? tr("single frames")
          : m === "webrtc" ? tr("live (WebRTC)") : "-";
      const fps = typeof d.fps === "number" ? d.fps.toFixed(1)
        : d.times.length > 1 ? ((d.times.length - 1) / ((d.times.at(-1) - d.times[0]) / 1000)).toFixed(1) : "-";
      if (this.tiles.length > 1) out.push(`[${t.cam}]`);
      out.push(`${tr("Picture")}: ${method}`, `${tr("Source")}: ${d.source || "-"}`,
               `${tr("Frames")}: ${d.frames}`, `${tr("Frame rate")}: ${fps}`,
               `${tr("Last frame")}: ${d.last ? `${((now - d.last) / 1000).toFixed(1)} s` : "-"}`,
               `${tr("Resolution")}: ${d.w ? `${d.w}x${d.h}` : "-"}`,
               `${tr("Fallbacks")}: ${d.fallbacks.join(", ") || "-"}`, `${tr("Last error")}: ${d.error || "-"}`);
    }
    return out;
  }

  /** #143: WebRTC brought no video for this camera: MJPEG / single frames for it from now on (this session). */
  noWebrtcFor(cam) {
    this.noWebrtc.add(cam);
    if (this.deps.onNoWebrtc) this.deps.onNoWebrtc(cam);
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
    if (this.diagTimer) clearInterval(this.diagTimer);
    this.diagTimer = null;
    this.diagEl = null;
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
      const t = new Tile(this, cam, el, live, { webrtc: !live && !!this.deps.webrtc }); // not in the mosaic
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
    if (this.deps.fill) { // follows the window when it is resized (#139: placed after its screen once open)
      el.style.width = "100vw";
      body.style.height = `calc(100vh - ${g.title + 8}px)`;
    }
    el.append(bar, body);
    el.addEventListener("click", () => this.player.controller.hide());
    this.layer.appendChild(el);
    this.current = el;
    this._tiles(body, cams, mode === "live", cams.length > 1);
    if (cams.length === 1) this._talkButton(el, bar, cams[0]);
    if (this.deps.diagnosticsButton) {
      const b = document.createElement("button");
      b.className = "diag-btn"; // the "i" comes from CSS: the title bar's text stays the title
      b.title = this.tr("Diagnostics");
      b.addEventListener("click", (e) => {
        e.stopPropagation();
        this.toggleDiagnostics();
      });
      bar.appendChild(b);
    }
    if (this.diagnostics) this._showDiagnostics();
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
