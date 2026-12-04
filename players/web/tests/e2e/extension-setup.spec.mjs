// The browser extension (#127) as a new user gets it: no settings, Home Assistant's setup step sends the go2rtc
// address, messages in the alert window are readable, a refused token stops the requests (follow-up of #138).
import { execFileSync } from "node:child_process";
import { mkdtempSync, readFileSync, writeFileSync } from "node:fs";
import os from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { chromium, expect, test } from "@playwright/test";
import { FakeHA, TOKEN } from "../fake/server.mjs";

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../../../..");
const SERVER = "http://192.168.1.10:1984";
let fake;
let ctx;
let extId;

test.beforeAll(async () => {
  fake = await new FakeHA().start();
  const dir = mkdtempSync(path.join(os.tmpdir(), "camalert-ext-"));
  execFileSync("python3", [path.join(ROOT, "tools", "build_web.py"), "unpacked", dir]);
  const m = JSON.parse(readFileSync(path.join(dir, "manifest.json"), "utf8"));
  m.host_permissions = ["http://127.0.0.1/*"]; // test only: no permission prompt for the fake Home Assistant
  writeFileSync(path.join(dir, "manifest.json"), JSON.stringify(m));
  // viewport null: the alert window gets the size background.js gives it, as in a real browser
  ctx = await chromium.launchPersistentContext("", {
    channel: "chromium", headless: true, viewport: null,
    args: [`--disable-extensions-except=${dir}`, `--load-extension=${dir}`],
  });
  const sw = ctx.serviceWorkers()[0] || (await ctx.waitForEvent("serviceworker"));
  extId = sw.url().split("/")[2];
});

test.afterAll(async () => {
  await ctx.close();
  await fake.stop();
});

/** The picture requests to go2rtc: without the alert window's WebRTC try (#143; the fake refuses WebRTC). */
const pictures = () => fake.go2rtcRequests.filter((x) => !x.includes("api/webrtc"));

let reader = null; // an extension page to read chrome.storage with (survives a stopped service worker)

async function stored(key) {
  if (!reader || reader.isClosed()) {
    reader = await ctx.newPage();
    await reader.goto(`chrome-extension://${extId}/popup.html`);
  }
  return reader.evaluate(async (k) => (await chrome.storage.local.get(k))[k], key);
}

/** Opens an alert window with a show request; returns its page. */
async function alert(cam = "front_door") {
  const popup = ctx.waitForEvent("page");
  await fake.request("show", { cam, priority: "high" });
  const page = await popup;
  await expect(page.locator("camalert-layer .win")).toHaveCount(1);
  return page;
}

async function hide(page) {
  const closed = page.waitForEvent("close");
  await fake.request("hide");
  await closed;
}

/** Share of the tile's pixels brighter than `min` (sum of r, g, b), from a screenshot decoded in the page. */
async function bright(page, min) {
  const shot = await page.locator("camalert-layer .win .tile").screenshot();
  return page.evaluate(async ([b64, limit]) => {
    const im = new Image();
    im.src = `data:image/png;base64,${b64}`;
    await im.decode();
    const c = new OffscreenCanvas(im.width, im.height);
    const g = c.getContext("2d");
    g.drawImage(im, 0, 0);
    const d = g.getImageData(0, 0, im.width, im.height).data;
    let n = 0;
    for (let i = 0; i < d.length; i += 4) if (d[i] + d[i + 1] + d[i + 2] > limit) n += 1;
    return n / (d.length / 4);
  }, [shot.toString("base64"), min]);
}

/** The message of the tile is readable: in the tile, light text of a sensible size, really drawn. */
async function readable(page, text, hint) {
  const msg = page.locator("camalert-layer .win .tile .msg");
  await expect(msg.locator(".text")).toHaveText(text);
  if (hint) await expect(msg.locator(".hint")).toHaveText(hint);
  const st = await msg.evaluate((el) => {
    const cs = getComputedStyle(el);
    const r = el.getBoundingClientRect();
    const t = el.parentNode.getBoundingClientRect();
    return { color: cs.color, size: parseFloat(cs.fontSize), visible: cs.visibility, opacity: cs.opacity,
             inside: r.width > 0 && r.height > 0 && r.left >= t.left - 1 && r.right <= t.right + 1 };
  });
  expect(st).toMatchObject({ color: "rgb(255, 255, 255)", visible: "visible", opacity: "1", inside: true });
  expect(st.size).toBeGreaterThanOrEqual(14);
  // white text on black: some pixels of the tile must be light (a black window has none)
  await expect.poll(() => bright(page, 600)).toBeGreaterThan(0.001); // the tile fills the window (#139): a smaller share
}

test("a new player: readable 'not set' message, then the go2rtc address of Home Assistant's setup step persists and shows the picture", async () => {
  const options = await ctx.newPage();
  await options.goto(`chrome-extension://${extId}/options.html`);
  await options.fill("#url", fake.url);
  await expect(options.locator("#token")).toBeHidden(); // #136: signing in comes first, the token is the alternative
  await options.click("#token-box summary");
  await options.fill("#token", TOKEN);
  await options.click("button[type=submit]");
  const bid = await fake.connected();
  expect(fake.hellos.at(-1)).toMatchObject({ browser_id: bid, server: "" });
  await expect(options.locator("#state")).toHaveText("Connected to Home Assistant");

  // no go2rtc address yet: the window says so, readably, and where to set it
  let page = await alert();
  await readable(page, "go2rtc address not set", "Set the go2rtc address in the extension options.");
  await hide(page);

  // Home Assistant's discovery flow: status (not set up), then the setup step sends the address and a camera
  expect((await fake.request("status")).body).toMatchObject({ configured: false, capabilities: expect.arrayContaining(["setup"]) });
  expect((await fake.request("setup", { server: SERVER, camera: "front_door" })).body).toEqual({ result: true });
  await expect.poll(() => fake.hellos.at(-1).server).toBe(SERVER); // a new hello: the view knows the address
  await expect.poll(async () => (await stored("player")).settings).toMatchObject({ server: SERVER, camera: "front_door" });
  // the options page that was open all the time follows, and saving another field keeps the address
  await expect(options.locator("#server")).toHaveValue(SERVER);
  await options.selectOption("#size", "large");
  await options.click("button[type=submit]");
  await expect.poll(async () => (await stored("player")).settings).toMatchObject({ server: SERVER, size: "large" });

  page = await alert();
  await expect(page.locator("camalert-layer .win .tile img")).toHaveAttribute("src", /^blob:/);
  await expect.poll(() => bright(page, 60)).toBeGreaterThan(0.9);
  await expect(page.locator("camalert-layer .win .tile .msg")).toHaveCount(0);
  await hide(page);
  await options.close();
});

test("settings survive a stopped service worker: the options page and the alert window get them", async () => {
  const hellos = fake.hellos.length;
  await stored("player");
  const cdp = await ctx.newCDPSession(reader);
  await cdp.send("ServiceWorker.enable");
  await cdp.send("ServiceWorker.stopAllWorkers");
  await cdp.detach();
  // the options page wakes the worker: it shows the stored settings, not the defaults
  const options = await ctx.newPage();
  await options.goto(`chrome-extension://${extId}/options.html`);
  await expect(options.locator("#server")).toHaveValue(SERVER);
  await expect(options.locator("#size")).toHaveValue("large");
  await expect.poll(() => fake.hellos.length, { timeout: 20000 }).toBeGreaterThan(hellos);
  expect(fake.hellos.at(-1).server).toBe(SERVER);
  await options.fill("#name", "Desk");
  await options.click("button[type=submit]");
  await expect.poll(async () => (await stored("player"))).toMatchObject({ name: "Desk", settings: { server: SERVER } });
  await options.close();
  await expect.poll(() => fake.subs.size, { timeout: 20000 }).toBe(1);
  const page = await alert();
  await expect.poll(() => bright(page, 60)).toBeGreaterThan(0.9);
  await hide(page);
});

test("a refused token: the window says so and asks Home Assistant no more (ip_ban_enabled)", async () => {
  fake.go2rtcStatus = 401;
  fake.go2rtcRequests.length = 0;
  const page = await alert();
  await readable(page, "Home Assistant refused the access token", "Check the access token in the extension options.");
  const asked = fake.go2rtcRequests.length;
  expect(asked).toBeGreaterThanOrEqual(1);
  await page.waitForTimeout(3000); // single frames would come every second
  expect(fake.go2rtcRequests.length).toBe(asked);
  await hide(page);
  fake.go2rtcStatus = null;
});

test("a camera that go2rtc cannot give: 'Camera not reachable', readable", async () => {
  fake.go2rtcStatus = 500;
  const page = await alert("garden");
  await readable(page, "Camera not reachable");
  await hide(page);
  fake.go2rtcStatus = null;
});

test("a warm feed that brings nothing (H264 without MJPEG): single frames within 2 s, then frames at once", async () => {
  const sw = ctx.serviceWorkers().at(-1);
  await sw.evaluate(() => camalert.player.set({ ready_cameras: "front_door=front_door_jpeg" }));
  fake.mjpeg = "empty";
  fake.go2rtcRequests.length = 0;
  const t0 = Date.now();
  let page = await alert();
  await expect.poll(() => fake.go2rtcRequests.some((x) => x.includes("frame.jpeg")), { timeout: 2000 }).toBe(true);
  expect(Date.now() - t0).toBeLessThan(4000);
  expect(pictures()[0]).toBe("GET api/stream.mjpeg?src=front_door_jpeg");
  await expect.poll(() => bright(page, 60)).toBeGreaterThan(0.9);
  await hide(page);
  // the next window of that camera does not try the stream again
  fake.go2rtcRequests.length = 0;
  page = await alert();
  await expect.poll(() => bright(page, 60)).toBeGreaterThan(0.9);
  expect(fake.go2rtcRequests.filter((x) => x.includes("stream.mjpeg"))).toEqual([]);
  await hide(page);
  fake.mjpeg = "ok";
  await sw.evaluate(() => camalert.player.set({ ready_cameras: "" }));
});

test("options page: go2rtc check (reachable with the camera count, camera missing, single frames only, not reachable)", async () => {
  const options = await ctx.newPage();
  await options.goto(`chrome-extension://${extId}/options.html`);
  const box = options.locator("#go2rtc-state");
  const check = async () => {
    await options.click("#go2rtc-test");
    await expect(box).not.toHaveText("Checking go2rtc...");
  };
  await check(); // front_door has front_door_jpeg (the <camera>_jpeg convention): that one
  await expect(box).toHaveAttribute("data-state", "helper");
  await expect(box).toHaveText(/go2rtc reachable: 3 cameras\s*Pictures: moving via front_door_jpeg/);
  await expect(box).toHaveClass(/\bok\b/); // no WebRTC (#143) is no problem: the pictures come
  await expect(box).toHaveAttribute("data-webrtc", "failed");
  await expect(box).toContainText("No live video over WebRTC: go2rtc must publish port 8555 (TCP and UDP) and set its WebRTC candidates");
  expect(await options.locator("#cams option").evaluateAll((o) => o.map((x) => x.value))).toEqual(["all", "front_door", "garden"]);
  fake.mjpegEmpty.add("front_door_jpeg"); // the helper brings nothing: the camera's own MJPEG
  await check();
  await expect(box).toHaveAttribute("data-state", "mjpeg");
  await expect(box).toContainText("Pictures: moving (MJPEG)");
  fake.mjpegEmpty.clear();

  fake.mjpeg = "empty"; // an H264 camera: no MJPEG, frame.jpeg works
  await check();
  await expect(box).toHaveAttribute("data-state", "frames");
  await expect(box).toContainText("Pictures: single frames (this camera has no MJPEG, for example an H264 stream)");
  fake.mjpeg = "ok";

  await options.fill("#camera", "back_yard"); // saving runs the check as well
  await options.click("button[type=submit]");
  await expect(box).toHaveAttribute("data-state", "camera_missing", { timeout: 10000 });
  await expect(box).toContainText("Camera back_yard not found");
  await expect(box).toHaveClass(/\bwarn\b/);
  await options.fill("#camera", "front_door");
  await options.click("button[type=submit]");
  await expect(box).toHaveAttribute("data-state", "helper", { timeout: 10000 });

  fake.go2rtcStatus = 502;
  await check();
  await expect(box).toHaveAttribute("data-state", "unreachable");
  await expect(box).toHaveText("go2rtc not reachable");
  await expect(box).toHaveClass(/\bbad\b/);
  fake.go2rtcStatus = null;
  await options.close();
});

test("options page: the connection state on top, a refused token stops the logins, saving again connects", async () => {
  const options = await ctx.newPage();
  await options.goto(`chrome-extension://${extId}/options.html`);
  const state = options.locator("#state");
  await expect(state).toHaveText("Connected to Home Assistant");
  await expect(state).toHaveClass(/\bok\b/);
  await expect(options.locator("#token-row")).toBeVisible(); // a token is saved, never shown
  await expect(options.locator("#token")).toHaveValue("");
  expect(await options.locator("#token").getAttribute("placeholder")).toBe("••••••••");
  await expect(options.locator("#name")).toHaveAttribute("placeholder", /.+/);
  // a wrong token: refused once, said so in red, and no login loop (ip_ban_enabled)
  await options.fill("#token", "wrong-token");
  await options.click("button[type=submit]");
  await expect(state).toHaveText("Home Assistant refused the access token", { timeout: 10000 });
  await expect(state).toHaveClass(/\bbad\b/);
  const tries = fake.authAttempts;
  await options.waitForTimeout(3500);
  expect(fake.authAttempts).toBe(tries);
  // the right token again: connected at once
  await options.fill("#token", TOKEN);
  await options.click("button[type=submit]");
  await expect(state).toHaveText("Connected to Home Assistant", { timeout: 10000 });
  await expect.poll(async () => (await stored("ha")).token).toBe(TOKEN);
  await options.close();
});

test("picture order: the <camera>_jpeg helper, else the camera's MJPEG, else single frames (H264 without MJPEG)", async () => {
  const names = (await fake.request("cameras")).body.cameras.map((c) => c.name);
  expect(names).not.toContain("front_door_jpeg"); // the helper is not a camera of its own
  fake.go2rtcRequests.length = 0;
  let page = await alert("front_door"); // (1) front_door_jpeg exists: its MJPEG, without any setting
  await expect.poll(() => bright(page, 60)).toBeGreaterThan(0.9);
  expect(pictures()[0]).toBe("GET api/stream.mjpeg?src=front_door_jpeg");
  await hide(page);
  fake.go2rtcRequests.length = 0;
  page = await alert("garden"); // (2) no helper: garden's own MJPEG
  await expect.poll(() => bright(page, 60)).toBeGreaterThan(0.9);
  expect(pictures()[0]).toBe("GET api/stream.mjpeg?src=garden");
  expect(fake.go2rtcRequests.filter((x) => x.includes("frame.jpeg"))).toEqual([]);
  await hide(page);
  fake.mjpegEmpty.add("all"); // (3) an H264 camera: stream.mjpeg answers 200 with nothing
  fake.go2rtcRequests.length = 0;
  const t0 = Date.now();
  page = await alert("all");
  await expect.poll(() => fake.go2rtcRequests.some((x) => x.includes("frame.jpeg?src=all")), { timeout: 2000 }).toBe(true);
  expect(Date.now() - t0).toBeLessThan(4000);
  await expect.poll(() => bright(page, 60)).toBeGreaterThan(0.9);
  await hide(page);
  fake.mjpegEmpty.clear();
});

test("test alert from the options page and the popup: the real window, diagnostics on, no Home Assistant needed", async () => {
  const options = await ctx.newPage();
  await options.goto(`chrome-extension://${extId}/options.html`);
  await expect(options.locator("#test-cam option")).toHaveCount(3);
  await expect(options.locator("#test-cam")).toHaveValue("front_door"); // the default camera first
  await options.selectOption("#test-cam", "garden");
  await options.selectOption("#test-prio", "alarm");
  let popup = ctx.waitForEvent("page");
  await options.click("#test-alert");
  let page = await popup;
  const win = page.locator("camalert-layer .win");
  await expect(win).toHaveAttribute("data-priority", "alarm");
  await expect(win.locator(".bar")).toHaveText("ALARM · Garden");
  const diag = win.locator(".diag");
  await expect(diag).toContainText("Picture: moving (MJPEG)");
  await expect(diag).toContainText("Source: /api/stream.mjpeg?src=garden");
  await expect.poll(async () => Number(/Frames: (\d+)/.exec(await diag.textContent())[1])).toBeGreaterThan(1);
  await expect(diag).toContainText(/Resolution: \d+x\d+/);
  expect(await diag.textContent()).not.toContain(TOKEN);
  expect(await diag.textContent()).not.toContain("127.0.0.1");
  await page.keyboard.press("d"); // D: diagnostics off and on
  await expect(diag).toHaveCount(0);
  await page.keyboard.press("d");
  await expect(diag).toHaveCount(1);
  const status = (await fake.request("events")).body.events[0]; // newest first
  expect(status).toMatchObject({ camera: "garden", priority: "alarm", source: "test" });
  await hide(page);
  // the toolbar popup
  const bar = await ctx.newPage();
  await bar.goto(`chrome-extension://${extId}/popup.html`);
  await expect(bar.locator("#test-cam")).toHaveValue("front_door");
  popup = ctx.waitForEvent("page");
  await bar.click("#test-alert");
  page = await popup;
  await expect(page.locator("camalert-layer .win")).toHaveAttribute("data-priority", "normal");
  await expect(page.locator("camalert-layer .win .diag")).toContainText("Picture: moving via front_door_jpeg");
  await hide(page);
  await bar.close();
  // Copy diagnostics: plain text, never the token
  await options.click("#copy-diag");
  await expect.poll(() => options.evaluate(() => globalThis.camalertDiagnostics || "")).toContain("go2rtc: ok");
  const text = await options.evaluate(() => globalThis.camalertDiagnostics);
  expect(text).toContain("Home Assistant reachable: yes");
  expect(text).toContain("picture: moving via front_door_jpeg");
  expect(text).not.toContain(TOKEN);
  await options.close();
});

test("the options page keeps the stored token when only the address changes", async () => {
  const other = await new FakeHA().start();
  try {
    const options = await ctx.newPage();
    await options.goto(`chrome-extension://${extId}/options.html`);
    await expect(options.locator("#token")).toHaveValue("");
    await options.fill("#url", other.url);
    await options.click("button[type=submit]");
    await expect.poll(async () => (await stored("ha"))).toMatchObject({ url: other.url, token: TOKEN });
    await other.connected(); // signed in with the kept token
    await options.fill("#url", fake.url);
    await options.click("button[type=submit]");
    await fake.connected();
    await options.close();
  } finally {
    await other.stop();
  }
});

test("sign in with Home Assistant instead of a token (#136): the login page, tokens, sign out", async () => {
  const options = await ctx.newPage();
  await options.goto(`chrome-extension://${extId}/options.html`);
  await expect(options.locator("#signed-row")).toBeHidden();
  fake.tokenRequests.length = 0;
  fake.authorized.length = 0;
  await options.click("#signin");
  await expect(options.locator("#signed-row")).toBeVisible({ timeout: 15000 });
  const redirect = `https://${extId}.chromiumapp.org/`; // the extension's own redirect address is the client_id
  expect(fake.authorized).toHaveLength(1);
  expect(fake.authorized[0]).toMatchObject({ response_type: "code", client_id: redirect, redirect_uri: redirect });
  expect(fake.authorized[0].state).toMatch(/^[0-9a-f]{32}$/);
  expect(fake.tokenRequests[0]).toEqual({ grant_type: "authorization_code", code: "fake-code", client_id: redirect });
  const ha = await stored("ha");
  expect(ha).toMatchObject({ mode: "ha", url: fake.url, token: "", auth: { client_id: redirect } });
  expect(ha.auth.refresh_token).toMatch(/^fake-refresh-/);
  expect(JSON.stringify(ha)).not.toContain(TOKEN); // the access token is never stored
  await fake.connected(); // connected with the access token of the sign-in
  await expect(options.locator("#state")).toHaveText("Connected to Home Assistant", { timeout: 10000 });
  await expect(options.locator("#token-row")).toBeHidden(); // the pasted token was replaced
  // an alert window gets the access token too
  const page = await alert("garden");
  await expect(page.locator("camalert-layer .win img[src^=\"blob:\"]").first()).toHaveAttribute("src", /^blob:/, { timeout: 15000 });
  await hide(page);
  // Save keeps the sign-in
  await options.click("button[type=submit]");
  await expect.poll(async () => (await stored("ha")).auth).toEqual(ha.auth);

  await options.click("#signout"); // Home Assistant forgets the refresh token
  await expect.poll(() => fake.revoked).toContain(ha.auth.refresh_token);
  await expect.poll(async () => (await stored("ha")).auth).toBeUndefined();
  await expect(options.locator("#signed-row")).toBeHidden();
  await expect(options.locator("#state")).toHaveText("Not connected");

  await options.locator("#token-box").evaluate((d) => { d.open = true; }); // back to the token for the tests after this
  await options.fill("#token", TOKEN);
  await options.click("button[type=submit]");
  await fake.connected();
  await options.close();
});
