// CamAlert - show IP cameras on your TV.
// Copyright (C) 2026 CamAlert developers. Licensed under the GNU GPL v2 (see LICENSE).
//
// End-to-end test of the desktop app (#144) on Linux: the published app (linux-x64) against the fake Home Assistant
// of the web player tests (players/web/tests/fake/server.mjs, which also answers as go2rtc). It runs under a virtual
// screen (xvfb-run) with its own HOME:
//   xvfb-run -a node players/desktop/tests/e2e/run.mjs <published app folder> [screenshot folder]
// Checks: Home Assistant discovers the player (camalert/browser/connect with its id and name), the API answers like
// the other players, an alert opens a window and Hide closes it, the token is in no file in plain text and in no log.
import assert from "node:assert/strict";
import { spawn, execFileSync } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { FakeHA, TOKEN } from "../../../web/tests/fake/server.mjs";

const app = path.resolve(process.argv[2] || "dist/publish-linux-x64");
const shots = process.argv[3] ? path.resolve(process.argv[3]) : null;
const home = fs.mkdtempSync(path.join(os.tmpdir(), "camalert-e2e-"));
const conf = path.join(home, ".config", "camalert");
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

const fake = await new FakeHA().start();
fs.mkdirSync(conf, { recursive: true });
fs.writeFileSync(path.join(conf, "connection.json"), JSON.stringify({ mode: "ha", url: fake.url,
  token: "b64:" + Buffer.from(TOKEN).toString("base64") }));
fs.writeFileSync(path.join(conf, "player.json"), JSON.stringify({ id: "pce2e000000001", name: "Desktop test",
  settings: { server: fake.url, camera: "front_door" } }));
fs.writeFileSync(path.join(conf, "app.json"), JSON.stringify({ started: true }));

const proc = spawn(path.join(app, "CamAlert"), ["--autostart"], { env: Object.assign({}, process.env, { HOME: home,
  XDG_CONFIG_HOME: path.join(home, ".config") }), stdio: ["ignore", "pipe", "pipe"] });
let out = "";
proc.stdout.on("data", (d) => { out += d; });
proc.stderr.on("data", (d) => { out += d; });
let failed = null;
try {
  const bid = await fake.connected(30000);
  assert.equal(bid, "pce2e000000001");
  const hello = fake.hellos.at(-1);
  assert.equal(hello.name, "Desktop test");
  assert.equal(hello.server, fake.url);
  const st = await fake.request("status");
  assert.equal(st.code, 200);
  assert.equal(st.body.platform, "browser");
  assert.equal(st.body.configured, true);
  const cams = await fake.request("cameras");
  assert.deepEqual(cams.body.cameras.map((c) => c.name), ["all", "front_door", "garden"]);
  const show = await fake.request("show", { cam: "garden", sec: 20, priority: "high" });
  assert.deepEqual(show.body, { result: true, action: "show", cam: "garden" });
  await sleep(5000);
  assert.equal((await fake.request("status")).body.window, "garden");
  if (shots) {
    fs.mkdirSync(shots, { recursive: true });
    try {
      execFileSync("import", ["-window", "root", path.join(shots, "desktop-alert.png")]);
    } catch (e) {
      console.log(`no screenshot: ${e.message}`);
    }
  }
  assert.equal((await fake.request("hide")).body.action, "hide");
  assert.equal((await fake.request("status")).body.screen, "none");
  // the full-screen mosaic has its title bar with the close button (#174): the top right corner is not black
  assert.equal((await fake.request("mosaic", { sec: 20 })).body.action, "show");
  await sleep(4000);
  if (shots) {
    try {
      execFileSync("import", ["-window", "root", path.join(shots, "desktop-mosaic.png")]);
    } catch (e) {
      console.log(`no screenshot: ${e.message}`);
    }
  }
  assert.equal((await fake.request("hide")).body.action, "hide");
  // a second start of the same version opens the settings and ends; the running app stays (#170)
  execFileSync(path.join(app, "CamAlert"), [], { timeout: 20000, env: Object.assign({}, process.env, { HOME: home,
    XDG_CONFIG_HOME: path.join(home, ".config") }) });
  assert.equal((await fake.request("status")).code, 200);
  assert.equal(proc.exitCode, null);
  const set = await fake.request("settings", { position: "bottom_left" });
  assert.equal(set.body.position, "bottom_left");
  const stored = JSON.parse(fs.readFileSync(path.join(conf, "player.json"), "utf8"));
  assert.equal(stored.settings.position, "bottom_left");
  for (const f of fs.readdirSync(conf)) {
    const p = path.join(conf, f);
    if (fs.statSync(p).isFile()) assert.ok(!fs.readFileSync(p, "utf8").includes(TOKEN), `token in plain text in ${f}`);
  }
  console.log("desktop end-to-end: ok");
} catch (e) {
  failed = e;
} finally {
  proc.kill();
  await sleep(500);
  await fake.stop();
  const log = path.join(conf, "camalert.log");
  if (fs.existsSync(log)) console.log(fs.readFileSync(log, "utf8"));
  if (failed) console.log(out.slice(-4000));
  fs.rmSync(home, { recursive: true, force: true });
}
if (failed) {
  console.error(failed);
  process.exit(1);
}
