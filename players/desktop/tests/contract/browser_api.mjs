// CamAlert - show IP cameras on your TV.
// Copyright (C) 2026 CamAlert developers. Licensed under the GNU GPL v2 (see LICENSE).
//
// Contract of the desktop player's Home Assistant API (#144): a table of request sequences run through the browser
// player's JS core (players/web/core: api.js + controller.js + store.js, the reference), written to
// browser_api.json. The C# tests (ContractTests.cs) run the same table through BrowserApi + Controller + PlayerStore
// and must give the same answers and the same view calls.
//
//   node players/desktop/tests/contract/browser_api.mjs          write browser_api.json
//   node players/desktop/tests/contract/browser_api.mjs --check  exit 1 when it is not up to date
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { handle } from "../../../web/core/api.js";
import { Controller } from "../../../web/core/controller.js";
import { Store } from "../../../web/core/store.js";
import * as report from "../../../web/core/report.js";
import * as mqtt from "../../../web/core/mqtt.js";
import { jpegHelpers, overviewCameras, parseReady, parseTitles, streamInfo, titleFor, withHelpers } from "../../../web/core/pictures.js";

const HERE = path.dirname(fileURLToPath(import.meta.url));
const OUT = path.join(HERE, "browser_api.json");
const NOW = 1767225600000; // 2026-01-01, the fake clock
const CAMERAS = [{ name: "front_door", title: "Front door", snapshot: true }, { name: "garden", title: "garden", snapshot: true }];

// [name, initial settings, [[action, params], ...]]
const CASES = [
  ["status", {}, [["status", {}]]],
  ["status configured", { server: "http://192.168.1.10:1984", camera: "garden", dnd: true }, [["status", {}]]],
  ["show default camera", { camera: "front_door", chime: "all" }, [["show", {}], ["status", {}]]],
  ["show without camera", {}, [["show", {}]]],
  ["show camera, seconds, priority", { chime: "high" }, [["show", { cam: "garden", sec: 12, priority: "high" }]]],
  ["show the same camera extends", { chime: "all" }, [["show", { cam: "garden" }], ["show", { cam: "garden", sec: "20" }],
                                                      ["show", { cam: "garden", priority: "alarm" }]]],
  ["show other camera replaces", {}, [["show", { cam: "garden" }], ["show", { cam: "front_door" }]]],
  ["show several cameras", {}, [["show", { cam: "garden, front_door" }], ["status", {}]]],
  ["show live and strip", {}, [["show", { cam: "garden", mode: "live" }], ["status", {}], ["show", { cam: "garden", mode: "strip" }]]],
  ["show notify", { chime: "all" }, [["show", { cam: "garden,front_door", mode: "notify", label: "Parcel" }]]],
  ["show until hide", {}, [["show", { cam: "garden", sec: "0" }]]],
  ["show seconds clamped", {}, [["show", { cam: "garden", sec: "999" }], ["show", { cam: "front_door", sec: "1" }],
                               ["show", { cam: "garden", sec: "abc" }], ["show", { cam: "garden", sec: "10.5" }]]],
  ["show invalid camera", {}, [["show", { cam: "bad/name" }], ["show", { cam: "a b c", mode: "live" }]]],
  ["show invalid mode or priority", {}, [["show", { cam: "garden", mode: "fullscreen" }], ["show", { cam: "garden", priority: "urgent" }]]],
  ["camalert alias and test", { chime: "all" }, [["camalert", { cam: "garden", test: "1" }], ["show", { cam: "garden", test: "maybe" }]]],
  ["do not disturb", { camera: "garden" }, [["dnd", { on: "1" }], ["show", {}], ["show", { priority: "high" }], ["dnd", {}],
                                            ["dnd", { on: "off" }], ["dnd", { on: "x" }], ["dnd", { on: true }]]],
  ["settings", {}, [["settings", { position: "bottom_left", size: "large" }], ["settings", {}], ["settings", { size: "huge" }],
                    ["status", {}]]],
  ["setup", {}, [["setup", { server: "192.168.1.10:1984", camera: "garden" }], ["status", {}],
                 ["setup", { server: "http://203.0.113.5:1984" }], ["setup", { server: "http://nas.local:1984/x" }]]],
  ["setup refused", {}, [["setup", { server: "ftp://192.168.1.10" }], ["setup", {}], ["setup", { server: "http://u:p@192.168.1.10" }],
                         ["setup", { server: "http://192.168.1.10:1984", camera: "a,b" }]]],
  ["mosaic and hide", {}, [["mosaic", {}], ["status", {}], ["mosaic", { cam: "garden,front_door", sec: "20" }], ["hide", {}],
                           ["status", {}], ["mosaic", { sec: "x" }]]],
  ["events and log", { camera: "garden" }, [["show", { label: "Ring" }], ["dnd", { on: "1" }], ["show", {}], ["events", {}],
                                            ["log", { lines: "2" }], ["log", { lines: "x" }]]],
  ["cameras", {}, [["cameras", {}]]],
  ["unknown action", {}, [["reboot", {}]]],
];

function run(settings, steps) {
  let saved = { id: "pc0123456789ab", name: "Desk", settings };
  const store = new Store({ load: () => saved, save: (o) => { saved = o; } });
  const calls = [];
  const view = {
    window: (x) => calls.push(["window", x.cams, x.mode, x.priority, x.label ?? null, x.seconds]),
    mosaic: (c, s) => calls.push(["mosaic", c, s]),
    notification: (x) => calls.push(["notification", x.cam, x.priority, x.label ?? null, x.seconds]),
    hide: () => calls.push(["hide"]),
    chime: () => calls.push(["chime"]),
    toast: (c) => calls.push(["toast", c]),
  };
  const clock = { setTimeout: () => 1, clearTimeout: () => {}, now: () => NOW };
  const controller = new Controller(() => store.settings(), view, clock);
  const lines = [];
  const player = {
    controller, settings: () => store.settings(), set: (v) => store.set(v), configured: () => !!store.settings().server,
    node: () => [store.id, store.name], events: () => controller.events.slice(), link: { direct: false },
    cameras: async () => CAMERAS, logTail: (n) => lines.slice(-n), log: (m) => lines.push(m),
  };
  const out = [];
  return (async () => {
    for (const [action, params] of steps) {
      const before = calls.length;
      const r = await handle(player, action, params);
      out.push({ action, params, code: r.code, body: r.body, calls: calls.slice(before) });
    }
    return out;
  })();
}

// go2rtc stream lists -> cameras (pictures.js): helpers, <camera>_jpeg, composites, talk-back streams
const STREAMS = [
  ["plain", { front_door: { producers: [{ url: "rtsp://192.168.1.30/1" }] }, garden: { producers: [{ url: "onvif://x" }] } }],
  ["helpers", { front_door: { producers: [{ url: "rtsp://192.168.1.30/1" }] },
                front_door_jpeg: { producers: [{ url: "ffmpeg:front_door#video=mjpeg" }] },
                front_door_sub: { producers: [{ url: "rtsp://127.0.0.1:8554/front_door?video" }] },
                front_door_talk: { producers: [{ url: "exec:ffmpeg -i - #backchannel=1" }] },
                garden: { producers: [{ url: "rtsp://192.168.1.31/1" }] },
                "bad name": { producers: [{ url: "rtsp://x" }] }, empty: {} }],
  ["composite", { a: { producers: [{ url: "rtsp://192.168.1.30/1" }] }, b: { producers: [{ url: "rtsp://192.168.1.31/1" }] },
                  all: { producers: [{ url: "exec:ffmpeg -i rtsp://127.0.0.1:8554/a -i 'rtsp://127.0.0.1:8554/b' -filter_complex x" }] },
                  one: { producers: [{ url: "exec:ffmpeg -i rtsp://127.0.0.1:8554/a -i rtsp://127.0.0.1:8554/a" }] } }],
  ["ready", { cam: { producers: [{ url: "rtsp://192.168.1.30/1" }] }, cam_warm: { producers: [{ url: "rtsp://192.168.1.30/2" }] } }],
  ["not an object", [1, 2]],
];
const READY = { ready: "cam=cam_warm" };
function pictures() {
  const out = [];
  for (const [name, data] of STREAMS) {
    const info = streamInfo(data, READY[name] || "");
    const helpers = data && !Array.isArray(data) ? jpegHelpers(Object.keys(data)) : {};
    const hide = new Set(Object.values(helpers));
    out.push({ name, data, ready: READY[name] || "", names: info.names.filter((n) => !hide.has(n)),
               composites: [...info.composites].sort(), talks: info.talks, helpers,
               overview: overviewCameras({ names: info.names.filter((n) => !hide.has(n)), composites: info.composites }) });
  }
  return out;
}
const TEXTS = ["front_door=Front door|garden = Garden |bad name=x|empty=", "", "a=b=c"];
const READIES = ["front_door=front_door_jpeg|garden", "a, b=c ,", ""];

const table = { generated: "players/desktop/tests/contract/browser_api.mjs (never edit by hand)", now: NOW / 1000,
                cameras: CAMERAS, cases: [] };
table.pictures = pictures();
table.titles = TEXTS.map((t) => ({ text: t, titles: parseTitles(t), front_door: titleFor("front_door", parseTitles(t)),
                                    garden_cam: titleFor("garden-cam_2", parseTitles(t)) }));
table.ready = READIES.map((t) => ({ text: t, ready: parseReady(t),
                                     with: withHelpers(t, { front_door: "front_door_jpeg", z: "z_jpeg" }) }));
// Report a problem (#132) and the scrubbing of every text that leaves the player
const SCRUB = ["rtsp://admin:<password>@192.168.1.30:554/x token=abc123 password: hunter2", "http://user@cam.example.com/a?pwd=1&x=2",
               "mail me@example.org from 8.8.8.8 or 192.168.1.10, 300.1.1.1", "Authorization: Bearer abc.def", '{"token": "t1"}',
               "https://ha.local/api/webhook/abcDEF-123 http://[fd00::1]:1984 http://[2001:db8::1]/ nas.lan box"];
const STATUS = { result: true, version: "1.5.0", id: "pc0123456789ab", name: "Desk", platform: "browser", screen: "none",
                 capabilities: ["show"], go2rtc: "ok", mqtt: false, home_assistant: "", dnd: true };
const SETTINGS = { server: "http://192.168.1.10:1984", camera: "garden", titles: "garden=Garden at http://public.example.com",
                   token: "x", mqtt_password: "y" };
const LOG = ["2026-01-01 10:00:00 INFO  started", "2026-01-01 10:00:01 ERROR go2rtc http://203.0.113.9:1984 failed",
             ...Array.from({ length: 120 }, (_, i) => `line ${i} error ${"é".repeat(i % 3)}`)];
const EXTRA = { os: "Windows 11 (10.0.26100)", model: "CamAlert desktop", browser: "" };
function reports() {
  const r = report.build(STATUS, SETTINGS, LOG, EXTRA, NOW / 1000);
  return { scrub: SCRUB.map((t) => [t, report.scrub(t)]), status: STATUS, settings: SETTINGS, log: LOG, extra: EXTRA,
           report: r, summary: report.summary(r), url: report.issueUrl(r), text: report.text(r) };
}
table.report = reports();
// MQTT packets and topics (#131)
const hex = (b) => Buffer.from(b).toString("hex");
const two = new Uint8Array([...mqtt.publish("camalert/x/show", "garden"), ...mqtt.publish("a/b", "é", true), 0x30, 5, 0]);
const split = mqtt.split(two);
const qos1 = new Uint8Array([0, 3, 97, 47, 98, 0, 7, ...new TextEncoder().encode("hi")]);
table.mqtt = {
  connect: [hex(mqtt.connect("camalert-pc1", {})), hex(mqtt.connect("camalert-pc1", { user: "u", password: "p", willTopic: "camalert/pc1/availability" })),
            hex(mqtt.connect("c", { user: "u" }))],
  publish: [hex(mqtt.publish("t", "")), hex(mqtt.publish("camalert/pc1/state", "x".repeat(200), true))],
  subscribe: hex(mqtt.subscribe(1, ["camalert/pc1/show", "homeassistant/+/camalert_pc1/+/config"])),
  split: { input: hex(two), packets: split.packets.map((p) => [p.type, p.flags, hex(p.body)]), rest: hex(split.rest) },
  qos1: { flags: 2, body: hex(qos1), parsed: mqtt.parsePublish(2, qos1) },
  show: ["front_door", " ", '{"cam": "garden", "sec": 10, "mode": null, "priority": "high", "x": 1, "label": true}', "{bad", "[1]",
         '{"cam": ["a", "b"]}'].map((t) => [t, mqtt.showParams(t)]),
  discovery: mqtt.discovery("pc1", "Desk", [["front_door", "Front door"], ["garden", "Garden"]]),
  stale: [["homeassistant/button/camalert_pc1/show_old/config", false], ["homeassistant/button/camalert_pc1/show_garden/config", true],
          ["homeassistant/switch/camalert_pc1/dnd/config", true], ["homeassistant/button/camalert_pc2/show_old/config", true]]
    .map(([t]) => [t, mqtt.discovery && (() => { const p = t.split("/"); return p.length === 5 && p[2] === "camalert_pc1" && p[4] === "config"
      && p[1] === "button" && p[3].startsWith("show_") && !new Set(["garden"]).has(p[3].slice(5)); })()]),
};
for (const [name, settings, steps] of CASES) table.cases.push({ name, settings, steps: await run(settings, steps) });
const text = JSON.stringify(table, null, 1) + "\n";
if (process.argv.includes("--check")) {
  const old = fs.existsSync(OUT) ? fs.readFileSync(OUT, "utf8") : "";
  if (old !== text) {
    console.log("not up to date: players/desktop/tests/contract/browser_api.json (run node players/desktop/tests/contract/browser_api.mjs)");
    process.exit(1);
  }
} else {
  fs.writeFileSync(OUT, text);
}
