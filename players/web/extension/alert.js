// CamAlert - show IP cameras on your TV.
// Copyright (C) 2026 CamAlert developers. Licensed under the GNU GPL v2 (see LICENSE).
//
// The extension's alert window (#127): asks the service worker what to show and draws it with the shared DomView.
import { DomView } from "./core/ui.js";
import { ext } from "./ext.js";

const ask = (msg) => ext.runtime.sendMessage(Object.assign({ target: "background" }, msg));

async function main() {
  const r = await ask({ type: "screen" });
  if (!r) return window.close();
  const sc = globalThis.screen || {}; // the screen this window is on (#139): its size, not the browser window's
  ask({ type: "place", screen: { left: sc.availLeft || 0, top: sc.availTop || 0, width: sc.availWidth,
                                  height: sc.availHeight } }).catch(() => {});
  let token = r.token;
  if (token) { // an access token of a sign-in lasts 30 minutes (#136): a fresh one now and then
    setInterval(() => ask({ type: "token" }).then((t) => { if (t && t.token) token = t.token; }, () => {}), 5 * 60000);
  }
  const shim = {
    settings: () => r.settings,
    readyText: () => (r.ready !== undefined ? r.ready : r.settings.ready_cameras),
    configured: () => !!r.settings.server,
    title: (c) => r.titles[c] || c,
    base: () => r.base,
    src: (c) => { // the go2rtc server of a camera (#131)
      const at = (r.sources || {})[c] || { base: r.base, streams: {} };
      return { base: at.base, stream: (n) => at.streams[n] || n };
    },
    log: () => {},
    authFetch: (url, opts = {}) => fetch(url, Object.assign({}, opts, {
      headers: Object.assign({}, opts.headers || {}, token ? { Authorization: `Bearer ${token}` } : {}) })),
    talkStream: async () => null,
    overview: async () => r.spec.cams || [],
    controller: { hide: () => ask({ type: "hide" }) },
  };
  const link = { direct: !!r.direct }; // pictures come with authFetch (Bearer token), nothing to sign (#138)
  const view = new DomView(document.body.appendChild(document.createElement("camalert-layer")), shim, {
    link, haUrl: r.haUrl, fill: true, soundAllowed: () => true,
    streamless: r.streamless || [], diagnostics: !!r.spec.test, diagnosticsButton: true, onNoStream: (cam) => ask({ type: "no_stream", cam }),
    webrtc: true, noWebrtc: r.noWebrtc || [], onNoWebrtc: (cam) => ask({ type: "no_webrtc", cam }),
    hints: { not_set: "Set the go2rtc address in the extension options.",
             refused: "Check the access token in the extension options." },
  });
  const spec = r.spec;
  if (spec.kind === "mosaic") view.mosaic(spec.cams, spec.seconds);
  else if (spec.kind === "notification") view.window({ cams: [spec.cam], mode: "photo", priority: spec.priority,
                                                       label: spec.label });
  else view.window(spec);
  document.title = spec.cams ? spec.cams.map((c) => shim.title(c)).join(", ") : "CamAlert";
  document.addEventListener("keydown", (e) => { // D: the diagnostics on or off (#139)
    if ((e.key === "d" || e.key === "D") && !e.ctrlKey && !e.altKey && !e.metaKey) view.toggleDiagnostics();
  });
  globalThis.camalert = { view, spec };
}

main();
