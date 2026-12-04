// Geometry and texts of the browser player's screen (#92): the same numbers as layout.py and style.py.
import assert from "node:assert/strict";
import { test } from "node:test";
import { grid, language, markedTitle, translator, windowGeometry } from "../../core/ui.js";

test("window geometry like layout.window_geometry", () => {
  assert.deepEqual(windowGeometry("top_right", "medium", 1920, 1080), { x: 1240, y: 40, w: 640, h: 360, title: 40 });
  assert.deepEqual(windowGeometry("bottom_left", "small", 1280, 720, "large"),
                   { x: 27, y: 720 - (180 + 33) - 27, w: 320, h: 180, title: 33 });
});

test("grid like layout.grid", () => {
  assert.equal(grid(1, 1920, 1080).length, 1);
  const g = grid(5, 1920, 1080);
  assert.equal(g.length, 5);
  assert.ok(g.every((t) => t.w > 0 && t.h > 0 && t.x >= 0 && t.y >= 0));
});

test("marked title and language", () => {
  const nl = translator("nl");
  assert.equal(markedTitle("Front door", "high", "steady", nl), `${nl("Doorbell")} · Front door`);
  assert.equal(markedTitle("Front door", "normal", "steady", nl), "Front door");
  assert.equal(markedTitle("Front door", "alarm", "off", nl), "Front door");
  assert.equal(language("de"), "de");
  assert.equal(language("system", { language: "fr-FR" }), "fr");
  assert.equal(language("system", { language: "xx" }), "en");
  assert.notEqual(nl("Loading picture..."), "Loading picture...");
  assert.equal(translator("en")("Loading picture..."), "Loading picture...");
});

test("clock in the player's language: 24 hours except English (#98 screenshot)", async () => {
  const { clockText } = await import("../../core/ui.js");
  const d = new Date(2026, 10, 28, 14, 8);
  for (const lang of ["nl", "de", "fr", "it", "pl"]) assert.match(clockText(d, lang), /^14[:.]08$/, lang);
  assert.ok(!/PM|AM/.test(clockText(d, "nl")));
});

test("talk-back (#98): microphone to go2rtc's talk stream over WebRTC, stops by itself and on stop()", async () => {
  const { Talk } = await import("../../core/ui.js");
  assert.equal(Talk.possible(undefined, true), false);
  assert.equal(Talk.possible({ getUserMedia() {} }, false), false); // http page: no microphone
  assert.equal(Talk.possible({ getUserMedia() {} }, true), true);
  const stopped = [];
  const track = { kind: "audio", stop: () => stopped.push("mic") };
  const media = { getUserMedia: async (c) => { assert.ok(c.audio); return { getAudioTracks: () => [track], getTracks: () => [track] }; } };
  const peers = [];
  class Peer {
    constructor() { this.tx = []; this.iceGatheringState = "complete"; peers.push(this); }
    addTransceiver(t, o) { this.tx.push([t, o.direction]); }
    async createOffer() { return { type: "offer", sdp: "v=0 offer" }; }
    async setLocalDescription(d) { this.localDescription = d; }
    async setRemoteDescription(d) { this.remote = d; }
    close() { this.closed = true; }
  }
  const calls = [];
  const player = { base: () => "http://ha/api/camalert/go2rtc/web1",
                   authFetch: async (url, o) => { calls.push([url, o.method, o.body]); return { ok: true, text: async () => "v=0 answer" }; } };
  const t = new Talk(player, "front_door_talk", { media, Peer });
  await t.start();
  assert.equal(t.on, true);
  assert.deepEqual(peers[0].tx, [[track, "sendonly"]]);
  assert.deepEqual(calls, [["http://ha/api/camalert/go2rtc/web1/api/webrtc?src=front_door_talk", "POST", "v=0 offer"]]);
  assert.equal(peers[0].remote.sdp, "v=0 answer");
  t.stop();
  assert.equal(t.on, false);
  assert.ok(peers[0].closed);
  assert.deepEqual(stopped, ["mic"]);
  const bad = new Talk({ base: player.base, authFetch: async () => ({ ok: false, status: 403 }) }, "x_talk", { media, Peer });
  await assert.rejects(bad.start(), /403/);
  assert.equal(bad.on, false);
});

test("MJPEG parts (#138): only complete frames, with or without Content-Length, split anywhere", async () => {
  const { MjpegParts, boundaryOf } = await import("../../core/ui.js");
  assert.equal(boundaryOf("multipart/x-mixed-replace; boundary=frame"), "frame");
  assert.equal(boundaryOf('multipart/x-mixed-replace;boundary="--myboundary"'), "myboundary");
  assert.equal(boundaryOf(null), "frame");
  const jpeg = (n) => new Uint8Array([0xff, 0xd8, n, 0x0d, 0x0a, n, 0xff, 0xd9]);
  const te = new TextEncoder();
  const part = (n, withLength = true) => {
    const head = te.encode(`--frame\r\nContent-Type: image/jpeg\r\n${withLength ? "Content-Length: 8\r\n" : ""}\r\n`);
    return new Uint8Array([...head, ...jpeg(n), 13, 10]);
  };
  const stream = new Uint8Array([...part(1), ...part(2), ...part(3)]);
  for (const size of [1, 7, 64, stream.length]) { // every way the network may cut it
    const p = new MjpegParts("frame");
    const got = [];
    for (let i = 0; i < stream.length; i += size) got.push(...p.push(stream.subarray(i, i + size)));
    assert.deepEqual(got.map((f) => [...f]), [[...jpeg(1)], [...jpeg(2)], [...jpeg(3)]], `chunks of ${size}`);
  }
  // half a frame (a stalled stream): nothing to draw yet
  const half = new MjpegParts("frame");
  assert.deepEqual(half.push(part(1).subarray(0, 60)), []);
  // no Content-Length: a frame ends at the next boundary (the last one waits for it)
  const nolen = new MjpegParts("frame");
  const got = nolen.push(new Uint8Array([...part(4, false), ...part(5, false)]));
  assert.deepEqual(got.map((f) => [...f]), [[...jpeg(4)]]);
  assert.deepEqual(nolen.push(te.encode("--frame\r\n")).map((f) => [...f]), [[...jpeg(5)]]);
  // a part that never ends is not kept for ever
  const big = new MjpegParts("frame", 100);
  assert.throws(() => big.push(new Uint8Array([...te.encode("--frame\r\nContent-Length: 999\r\n\r\n"), ...new Uint8Array(200)])),
                /too large/);
});

test("MJPEG parts: every frame byte for byte, at random chunk boundaries; only whole JPEGs count", async () => {
  const { MjpegParts, completeJpeg } = await import("../../core/ui.js");
  const te = new TextEncoder();
  let seed = 7;
  const rnd = () => (seed = (seed * 1103515245 + 12345) % 2147483648) / 2147483648;
  const frames = [];
  for (let n = 0; n < 12; n++) { // real sizes: 20-120 kB, bytes like CR LF and "--" inside the picture data
    const body = new Uint8Array(20000 + Math.floor(rnd() * 100000));
    for (let i = 0; i < body.length; i++) body[i] = Math.floor(rnd() * 256);
    body.set([0x0d, 0x0a, 0x2d, 0x2d], 100);
    body.set([0xff, 0xd8], 0);
    body.set([0xff, 0xd9], body.length - 2);
    frames.push(body);
  }
  const chunks = [];
  for (const f of frames) {
    chunks.push(te.encode(`--frame\r\nContent-Type: image/jpeg\r\nContent-Length: ${f.length}\r\n\r\n`), f, te.encode("\r\n"));
  }
  const stream = new Uint8Array(chunks.reduce((n, c) => n + c.length, 0));
  let at = 0;
  for (const c of chunks) { stream.set(c, at); at += c.length; }
  for (let round = 0; round < 5; round++) {
    const p = new MjpegParts("frame");
    const got = [];
    for (let i = 0; i < stream.length;) {
      const size = 1 + Math.floor(rnd() * (round === 0 ? 50 : 70000));
      got.push(...p.push(stream.subarray(i, i + size)));
      i += size;
    }
    assert.equal(got.length, frames.length);
    got.forEach((g, i) => assert.ok(Buffer.from(g).equals(Buffer.from(frames[i])), `frame ${i}, round ${round}`));
    assert.ok(got.every(completeJpeg));
  }
  assert.equal(completeJpeg(frames[0].subarray(0, 5000)), false); // cut off: never drawn
  assert.equal(completeJpeg(new Uint8Array([0xff, 0xd9])), false);
});

test("WebRTC check (#143): offer to go2rtc, works with a track and a connected path; refused, no video, no path", async () => {
  const { webrtcWorks } = await import("../../core/ui.js");
  const peers = [];
  const make = (behaviour) => class Peer {
    constructor() { this.iceGatheringState = "complete"; this.iceConnectionState = "new"; this.tx = []; peers.push(this); }
    addTransceiver(t, o) { this.tx.push([t, o.direction]); }
    async createOffer() { return { type: "offer", sdp: "v=0 offer" }; }
    async setLocalDescription(d) { this.localDescription = d; }
    async setRemoteDescription(d) {
      this.remote = d;
      setTimeout(() => {
        if (behaviour !== "silent") this.ontrack({});
        this.iceConnectionState = behaviour === "ok" ? "connected" : behaviour === "blocked" ? "failed" : "checking";
        this.oniceconnectionstatechange();
      }, 5);
    }
    close() { this.closed = true; }
  };
  const calls = [];
  const fetcher = async (url, o) => { calls.push([url, o.method, o.body]); return { ok: true, text: async () => "v=0 answer" }; };
  const url = "http://ha/api/camalert/go2rtc/web1/api/webrtc?src=front_door";
  assert.deepEqual(await webrtcWorks(fetcher, url, { Peer: make("ok") }), { ok: true });
  assert.deepEqual(calls, [[url, "POST", "v=0 offer"]]);
  assert.deepEqual(peers[0].tx, [["video", "recvonly"]]);
  assert.equal(peers[0].remote.sdp, "v=0 answer");
  assert.ok(peers[0].closed);
  const blocked = await webrtcWorks(fetcher, url, { Peer: make("blocked") });
  assert.equal(blocked.ok, false);
  assert.match(blocked.error, /8555/);
  assert.match((await webrtcWorks(fetcher, url, { Peer: make("silent"), timeoutMs: 50 })).error, /no video/);
  assert.match((await webrtcWorks(fetcher, url, { Peer: make("checking"), timeoutMs: 50 })).error, /8555/);
  const refused = await webrtcWorks(async () => ({ ok: false, status: 500 }), url, { Peer: make("ok") });
  assert.deepEqual(refused, { ok: false, error: "HTTP 500", status: 500 });
  assert.ok(peers.every((p) => p.closed));
  assert.equal((await webrtcWorks(fetcher, url, { Peer: null })).ok, false);
});

test("WebRTC video statistics (#143): frames, resolution and frame rate of the received video", async () => {
  const { inboundVideo } = await import("../../core/ui.js");
  const report = (o) => new Map([["a", { type: "inbound-rtp", kind: "audio", framesDecoded: 99 }],
                                 ["v", Object.assign({ type: "inbound-rtp", kind: "video" }, o)]]);
  assert.equal(inboundVideo(null), null);
  assert.equal(inboundVideo(new Map([["a", { type: "inbound-rtp", kind: "audio" }]])), null);
  assert.deepEqual(inboundVideo(report({ framesDecoded: 50, frameWidth: 1920, frameHeight: 1080, framesPerSecond: 25, timestamp: 2000 })),
                   { frames: 50, w: 1920, h: 1080, fps: 25, t: 2000 });
  const first = inboundVideo(report({ framesDecoded: 10, timestamp: 1000 })); // Firefox: no framesPerSecond
  assert.equal(first.fps, null);
  assert.equal(inboundVideo(report({ framesDecoded: 22, timestamp: 1500 }), first).fps, 24);
});
