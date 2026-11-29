// The browser extension (#127) loaded in Chromium against the fake Home Assistant.
import { execFileSync } from "node:child_process";
import { mkdtempSync, readFileSync, writeFileSync } from "node:fs";
import os from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { chromium, expect, test } from "@playwright/test";
import { FakeHA, TOKEN } from "../fake/server.mjs";

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../../../..");
let fake;
let ctx;
let sw;

test.beforeAll(async () => {
  fake = await new FakeHA().start();
  const dir = mkdtempSync(path.join(os.tmpdir(), "camalert-ext-"));
  execFileSync("python3", [path.join(ROOT, "tools", "build_web.py"), "unpacked", dir]);
  // test only: grant the fake Home Assistant without the options page's permission prompt
  const m = JSON.parse(readFileSync(path.join(dir, "manifest.json"), "utf8"));
  m.host_permissions = ["http://127.0.0.1/*"];
  writeFileSync(path.join(dir, "manifest.json"), JSON.stringify(m));
  ctx = await chromium.launchPersistentContext("", {
    channel: "chromium", headless: true,
    args: [`--disable-extensions-except=${dir}`, `--load-extension=${dir}`],
  });
  sw = ctx.serviceWorkers()[0] || (await ctx.waitForEvent("serviceworker"));
});

test.afterAll(async () => {
  await ctx.close();
  await fake.stop();
});

test("the extension connects, opens an alert window and closes it", async () => {
  await sw.evaluate(([url, token]) => chrome.storage.local.set({
    player: { id: "webext00000001", name: "Desk", settings: { server: "http://192.168.1.10:1984", camera: "front_door" } },
    ha: { url, token },
  }), [fake.url, TOKEN]);
  expect(await fake.connected()).toBe("webext00000001");
  expect(fake.hellos.at(-1)).toMatchObject({ name: "Desk", server: "http://192.168.1.10:1984" });
  const st = await fake.request("status");
  expect(st.body).toMatchObject({ platform: "browser", screen: "none", id: "webext00000001" });

  const popup = ctx.waitForEvent("page");
  const r = await fake.request("show", { cam: "garden", priority: "alarm" });
  expect(r.body).toEqual({ result: true, action: "show", cam: "garden" });
  const page = await popup;
  expect(page.url()).toMatch(/alert\.html$/);
  const win = page.locator("camalert-layer .win");
  await expect(win).toHaveAttribute("data-screen", "photo");
  await expect(win.locator(".bar")).toHaveText("ALARM · Garden");
  await expect(win.locator("img")).toHaveAttribute("src", /^blob:/);

  const closed = page.waitForEvent("close");
  await fake.request("hide");
  await closed;
  expect((await fake.request("status")).body.screen).toBe("none");

  const mosaic = ctx.waitForEvent("page");
  await fake.request("mosaic", {});
  const mp = await mosaic;
  await expect(mp.locator("camalert-layer .mosaic .tile")).toHaveCount(2);
  await fake.request("hide");
});

/** Share of the tile's pixels that are not black (screenshot decoded in the page). */
async function painted(page) {
  const shot = await page.locator("camalert-layer .win .tile").screenshot();
  return page.evaluate(async (b64) => {
    const im = new Image();
    im.src = `data:image/png;base64,${b64}`;
    await im.decode();
    const c = new OffscreenCanvas(im.width, im.height);
    const g = c.getContext("2d");
    g.drawImage(im, 0, 0);
    const d = g.getImageData(0, 0, im.width, im.height).data;
    let n = 0;
    for (let i = 0; i < d.length; i += 4) if (d[i] + d[i + 1] + d[i + 2] > 60) n += 1;
    return n / (d.length / 4);
  }, shot.toString("base64"));
}

test("alert window comes to the front for every priority (#138, #139)", async () => {
  await sw.evaluate(() => {
    globalThis.calls = [];
    const { create, update } = chrome.windows;
    chrome.windows.create = (o) => { calls.push(["create", o.focused]); return create.call(chrome.windows, o); };
    chrome.windows.update = (id, o) => { calls.push(["update", o]); return update.call(chrome.windows, id, o); };
  });
  for (const [priority, created, updated] of [
    ["normal", true, { focused: true, drawAttention: true }],
    ["high", true, { focused: true, drawAttention: true }],
    ["alarm", true, { focused: true, drawAttention: true }],
  ]) {
    await sw.evaluate(() => { calls.length = 0; });
    const popup = ctx.waitForEvent("page");
    await fake.request("show", { cam: "garden", priority });
    const page = await popup;
    await expect(page.locator("camalert-layer .win")).toHaveAttribute("data-priority", priority);
    // a create may be repeated without bounds (another monitor layout); then an update that raises the window
    // (and, when it is still not focused, a minimise + restore); the window's own "place" update only moves it
    await expect.poll(() => sw.evaluate(() => calls.filter((c) => c[0] === "update" && "drawAttention" in c[1])))
      .toEqual([["update", updated]]);
    const calls = await sw.evaluate(() => calls);
    expect(calls.filter((c) => c[0] === "create").map((c) => c[1])).toContain(created);
    expect(calls.filter((c) => c[0] === "create" && c[1] !== created)).toEqual([]);
    const closed = page.waitForEvent("close");
    await fake.request("hide");
    await closed;
  }
});

test("alert window paints the MJPEG picture of a ready camera, and single frames when it stalls (#138)", async () => {
  await sw.evaluate(() => camalert.player.set({ ready_cameras: "front_door=front_door_jpeg" }));
  await expect.poll(() => sw.evaluate(() => camalert.player.settings().ready_cameras)).toBe("front_door=front_door_jpeg");
  for (const mode of ["ok", "stall"]) {
    fake.mjpeg = mode;
    fake.go2rtcRequests.length = 0;
    const popup = ctx.waitForEvent("page");
    await fake.request("show", { cam: "front_door", priority: "high" });
    const page = await popup;
    const img = page.locator("camalert-layer .win .tile img[src^=\"blob:\"]").first(); // a single frame may stand in until the feed's first frame (#139)
    await expect(img).toHaveAttribute("src", /^blob:/, { timeout: 20000 });
    await expect.poll(() => painted(page), { timeout: 20000 }).toBeGreaterThan(0.9);
    expect(fake.go2rtcRequests[0]).toBe("GET api/stream.mjpeg?src=front_door_jpeg");
    const frames = fake.go2rtcRequests.filter((x) => x.includes("frame.jpeg"));
    if (mode === "ok") {
      expect(frames).toEqual([]);
      await page.waitForTimeout(2000); // still moving: no switch to single frames
      expect(fake.go2rtcRequests.filter((x) => x.includes("frame.jpeg"))).toEqual([]);
    } else {
      expect(frames[0]).toBe("GET api/frame.jpeg?src=front_door&cache=10s");
    }
    const closed = page.waitForEvent("close");
    await fake.request("hide");
    await closed;
  }
  fake.mjpeg = "ok";
});

test("options page saves the player settings", async () => {
  const id = sw.url().split("/")[2];
  const page = await ctx.newPage();
  await page.goto(`chrome-extension://${id}/options.html`);
  await expect(page.locator("#url")).toHaveValue(fake.url);
  await expect(page.locator("#state")).toHaveText("Connected to Home Assistant");
  await page.selectOption("#size", "large");
  await page.fill("#name", "Desk 2");
  await page.click("button[type=submit]");
  await expect.poll(async () => sw.evaluate(async () => (await chrome.storage.local.get("player")).player))
    .toMatchObject({ name: "Desk 2", settings: { size: "large" } });
  await page.close();
});

test("MQTT over WebSocket instead of Home Assistant: commands, state, discovery, pictures from go2rtc (#131)", async () => {
  const broker = fake.url.replace("http", "ws") + "/mqtt";
  await sw.evaluate(([url, server]) => chrome.storage.local.set({
    player: { id: "webext00000002", name: "Desk", settings: { server, camera: "front_door" } },
    ha: { mode: "mqtt", mqtt: { url, user: "cam", password: "pw" } },
  }), [broker, fake.url]);
  await fake.mqttConnected();
  expect(fake.mqtt.connects.at(-1).includes("camalert/webext00000002/availability")).toBe(true);
  await expect.poll(() => fake.mqtt.published.map((m) => m.topic))
    .toContain("homeassistant/button/camalert_webext00000002/show_garden/config");
  expect(fake.mqtt.published).toContainEqual({ topic: "camalert/webext00000002/availability", payload: "online",
                                               retain: true });

  fake.go2rtcRequests.length = 0;
  const popup = ctx.waitForEvent("page");
  fake.mqttPublish("camalert/webext00000002/show", '{"cam": "garden", "priority": "high"}');
  const page = await popup;
  const win = page.locator("camalert-layer .win");
  await expect(win.locator(".bar")).toHaveText("Doorbell · Garden");
  await expect(win.locator("img")).toHaveAttribute("src", /^blob:/);
  expect(fake.go2rtcRequests).toContain("GET direct api/stream.mjpeg?src=garden"); // its own MJPEG first (#139)
  await expect.poll(() => fake.mqtt.published.filter((m) => m.topic === "camalert/webext00000002/state").map((m) => m.payload))
    .toContain("garden");

  const closed = page.waitForEvent("close");
  fake.mqttPublish("camalert/webext00000002/hide", "");
  await closed;
  fake.mqttPublish("camalert/webext00000002/dnd/set", "ON");
  await expect.poll(() => fake.mqtt.published.some((m) => m.topic === "camalert/webext00000002/dnd" && m.payload === "ON"))
    .toBe(true);
  // back to Home Assistant for the other tests
  await sw.evaluate(([url, token]) => chrome.storage.local.set({ ha: { url, token } }), [fake.url, TOKEN]);
});
