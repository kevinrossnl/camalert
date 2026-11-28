# Troubleshooting

**Report a problem**
- Every player has **Report a problem**: in the CamAlert menu on Enigma2 (after *Diagnostics*) and Kodi, in the
  settings of the Android TV / Fire TV app, and as a button on the web player's panel. It shows a short summary and
  a QR code: scan it with your phone and a GitHub issue opens with the player and the versions already filled in.
- Save the full report (Enigma2: GREEN, into the export folder; Kodi: choose a folder; Android TV: the app's files
  folder; web player: a download) and paste it into the issue. The browser extension has no report of its own yet:
  open the web player in the same browser, or describe the extension, browser and version in the issue. Passwords, tokens, secrets and the user and password in
  camera addresses are removed; read it once before you post it anyway.
- In Home Assistant the **Problem report** button of a player writes the player's report and the diagnostics into
  one file under `/config/camalert_reports/` and shows a notification with the issue link.
- Scripts can fetch the same report with `GET /camalert/report` ([API](../integrations/api.md)).

**The photo window or test shows nothing**
- Diagnostics say *go2rtc address not set* or *No valid go2rtc address*? Enter the address of your go2rtc server in
  the settings (there is no default address, #73); until then CamAlert has no cameras and contacts nothing.
- Open `http://<go2rtc>:1984/api/frame.jpeg?src=<camera>` in a browser. No picture? Then go2rtc cannot reach the camera: check the RTSP address in `go2rtc.yaml`.
- Snapshots need ffmpeg; it is included in the official go2rtc image and app.

**Black picture when zapping to a camera (Enigma2)**
- CamAlert uses `rtspt://` (RTSP over TCP) towards go2rtc. Do not use go2rtc's `stream.ts` HTTP links in channel lists: many Enigma2 receivers play them with a black picture.
- Check that port 8554 of go2rtc is reachable from the player (firewall between networks: allow TCP 8554).

**It takes 2–5 seconds before the camera appears**
- The player waits for the next key frame. Set the camera's I-frame interval (GOP) to 1–2 s, use the sub stream, and add the camera to `preload` in go2rtc.

**Home Assistant triggers, but nothing appears**
- Is the player in standby? CamAlert ignores requests in standby.
- Are you already watching that camera? Then the request is ignored too.
- Call `http://<player>:8099/camalert/status` from the Home Assistant machine. `forbidden` means the caller is not in your local network or the token is wrong.

**The motion sensor never turns on**
- Motion detection must be enabled in the camera / NVR (for UniFi Protect: `switch.<camera>_detections_motion`).

**HTTP 429 from UniFi OS (UniFi Protect events)**
- UniFi OS answers *HTTP 429* (too many requests) after many logins in a short time, for example after a wrong
  password on several players. CamAlert then waits before it logs in again (30 s, 1 min, 2 min, 5 min, then every
  15 min, or as long as the console asks); the diagnostics show the error and the *next login attempt*.
- *login refused (check user/password)*: fix the user or password of the `unifi` line in the devices file. Saving the
  file starts a new login at the next check, without a wait.
- Still 429 after a fix? Leave the players alone for a few minutes: every login attempt during the block can make it
  last longer. Use one local *View Only* user for all players.

**Why not real picture-in-picture?**
- The PiP decoder of Enigma2 receivers only plays TV channels, not network streams. The photo window works on every player.

**Logs**
- Set *Log level* to *verbose*; read the end of `camalert.log` in Diagnostics, via `/camalert/log`, or with *Download
  diagnostics* in Home Assistant. Every request is logged with its source, decision and reason; the event list shows the
  same for the last 20 requests.

**The camera channel list does not change (Enigma2)**
- CamAlert only rewrites the list when the cameras or names changed, at most every 30 minutes. Press **yellow** in the settings to update it now.
- If go2rtc is unreachable, the existing list is kept on purpose.

**The Install button of the update entity does nothing**
- The player installs only when it is idle: Enigma2 in standby without a (coming) recording, Kodi when nothing
  plays; Android TV waits for someone to confirm **Install** on the TV. The update entity shows *in progress*
  meanwhile, and `/camalert/status` reports `update_state` and `update_error`
  ([API](../integrations/api.md)).
- *updates from Home Assistant are off*: turn on *Allow updates from Home Assistant* on the player.

**Web player or browser extension shows nothing**
- Was the browser added in Home Assistant (**Settings › Devices & services**, discovered)? A browser that was not
  added shows nothing. A background tab or a tablet with its screen off gets nothing either; see
  [web player › limits](../players/web.md#web-player).

**Kodi, Android TV**
- See [Kodi › troubleshooting](../players/kodi.md#troubleshooting) and
  [Android TV › logs and diagnostics](../players/androidtv.md#logs-and-diagnostics).
