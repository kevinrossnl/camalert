# Web player and browser extension

Two more players for screens without an Enigma2 receiver, Kodi or Android TV app (#92, #127). They are served and
driven by the **CamAlert Home Assistant integration**: there is nothing else to install on a server.

| | Web player | Browser extension |
|---|---|---|
| For | wall tablets (Fully Kiosk), smart-TV browsers, any browser | desktop PCs (Chrome, Edge, Firefox) |
| Shows alerts | while the page (or a Home Assistant dashboard tab) is open | while the browser runs, no tab needed |
| Sign-in | Home Assistant's own login | Home Assistant's own login (#136), or a long-lived access token |
| Sound | after one tap on the page | yes |

Both are players like the others: Home Assistant shows them as devices with the same buttons, selects, actions and
blueprints. Their platform is `browser`, their model "Web browser".

## How it works

- The browser connects to Home Assistant's WebSocket and subscribes as a CamAlert player. Home Assistant sends the
  normal CamAlert requests (show, hide, mosaic, Do not disturb, settings, ...) over that connection and the browser
  answers like the other players do (see the [HTTP API](../integrations/api.md)).
- A browser that connects for the first time is listed under **Settings › Devices & services** as discovered.
  Nothing is shown in a browser that was not added.
- Camera pictures come from go2rtc through Home Assistant (`/api/camalert/go2rtc/...`, with login). Home Assistant
  only forwards to a go2rtc address in the local network, the same rule as for the webhook. So the browser needs
  neither direct access to go2rtc nor plain HTTP next to an HTTPS Home Assistant.
- Pictures come in the same order as on the other players where a browser can follow it: the warm feed of a
  camera in *Keep cameras ready*, go2rtc's cached frame, then new frames. UniFi Protect pictures are not used in a
  browser, because the Protect login would have to be in the browser.
- Live view uses go2rtc's WebRTC (smooth, with sound after a tap); when that does not start within a few seconds,
  the MJPEG stream. The browser extension also tries WebRTC first in the photo window (#143, see
  [Which picture a window shows](#which-picture-a-window-shows)). WebRTC needs go2rtc's port 8555 (TCP and UDP)
  reachable from the browser and the right candidates ([Cameras](../user/cameras.md#live-video-in-the-browser-webrtc)).
- A camera that is an own mosaic in go2rtc (#125) and the helper streams of *Keep cameras ready* (#117) are left out
  of the mosaic, as on the other players.

## Web player

1. Open `http://<home-assistant>:8123/camalert_static/page/player.html` in the browser of the tablet or TV.
2. Sign in to Home Assistant when asked. A browser that is already signed in to Home Assistant on the same address
   uses that login.
3. Press **⚙** and give the player a name. Enter the go2rtc address, or leave it empty and let Home Assistant send
   it when you add the player (#122). Press **Save**.
4. In Home Assistant, go to **Settings › Devices & services**: the player is listed as discovered. Add it.
5. Tap the page once (**Tap to enable sound**), so the chime and live sound may play.

**On a Home Assistant dashboard.** Tick **Also show alerts on Home Assistant dashboards in this browser** in the
settings of the web player. From then on every Home Assistant page in that browser shows the CamAlert windows on
top of the dashboard, using the dashboard's own login. This only works in the browser where you ticked it, never
for every user. The module is loaded by the integration (`/camalert_static/page/frontend.js`) and does nothing
elsewhere.

**Report a problem.** The panel (**⚙**) has **Report a problem**: a QR code to a pre-filled GitHub issue and a
download of the report without passwords or tokens ([troubleshooting](../user/troubleshooting.md)).

**More go2rtc servers** (#131) works as on the other players: `garden=http://192.168.1.20:1984` shows the cameras
of that server as `garden.<name>`; without a prefix they keep their names (`s2.<name>` when the main server has the
same name). Home Assistant forwards to each of them under the same local-network rule.

**Limits.** A background tab or a tablet with its screen off gets nothing (Fully Kiosk can wake the screen on
motion or with its own Home Assistant integration). Smart-TV browsers without WebRTC show live view as MJPEG.

## Browser extension

1. Install CamAlert from the store of your browser; it then updates by itself:
   - Chrome (and Brave, Vivaldi, Opera and other Chromium browsers): [Chrome Web Store](https://chromewebstore.google.com/detail/camalert/mkgplmdefbmoeanomlbicdafpmmljlmi)
   - Edge: [Microsoft Edge Add-ons](https://microsoftedge.microsoft.com/addons/detail/camalert/fhceiahaaakejgpmfglcchicnkpodanc)
   - Firefox 140 or newer: [Firefox Add-ons](https://addons.mozilla.org/firefox/addon/camalert/)
2. Without a store: download `camalert-browser-X.Y.Z.zip` (Chrome, Edge) or `camalert-browser-firefox-X.Y.Z.zip`
   (Firefox) from the [latest release](https://github.com/kevinrossnl/camalert/releases/latest). Chrome or Edge:
   unpack the zip, open `chrome://extensions`, turn on **Developer mode**, press **Load unpacked** and choose the
   unpacked folder. Firefox: open `about:debugging`, **This Firefox**, **Load Temporary Add-on** and choose the zip
   (it stays until Firefox restarts).
3. Open the extension's options. Enter the address of Home Assistant and press **Sign in with Home Assistant**
   (#136). Allow the extension access to that address when the browser asks; Home Assistant's own login page opens
   (with two-factor authentication if you use it), preferably for a separate user that is not an administrator. The
   extension then stays signed in. Instead of signing in you can paste a long-lived access token under **Access
   token instead (advanced)** (create it in your Home Assistant profile, Security).
4. Add the player in Home Assistant as above.

An alert opens a small window in the corner of the screen (in front of the other windows,
#138, #139). A mosaic fills the
screen. The chime plays from the extension itself. The token stays in the browser's local extension storage; it is
never synced and never logged.

**Signing in** (#136) uses Home Assistant's OAuth 2 login, like the companion app. The browser opens
`/auth/authorize` of your Home Assistant in a small window (`identity.launchWebAuthFlow`) and catches the answer
at the extension's own redirect address (`https://<extension id>.chromiumapp.org/` in Chrome and Edge,
`https://<hash>.extensions.allizom.org/` in Firefox). That address is also the client ID, so Home Assistant does
not need internet access and no web page has to be hosted for it; Home Assistant lists the sign-in under your
profile's *Refresh tokens* with that address. Only the refresh token is stored (local extension storage, like the
token); the access token (30 minutes) stays in memory and is renewed by the extension. **Sign out** removes the
refresh token in Home Assistant as well. When Home Assistant no longer accepts it (removed in the profile), the
options page says *Sign in to Home Assistant*. Typing a token and saving replaces the sign-in; another Home
Assistant address needs a new sign-in.

**Options page** (#139). The connection state is shown on top: green when connected, red when Home Assistant
refused the token (the extension then does not try again until a new token is saved, so Home Assistant's
`ip_ban_enabled` never blocks the computer). A saved token is never shown; leave the field empty to keep it, or use
**Remove token**. **Test go2rtc** (also after Save) says whether go2rtc is reachable and how many cameras it has,
whether the default camera exists (the camera field suggests the names), and how its picture comes: *moving via
`<camera>_jpeg`*, *moving (MJPEG)* or *single frames* (a camera without MJPEG, for example an H264 stream). It also
says whether live video over WebRTC works for the default camera (#143): an offer to go2rtc, its answer and a
connected path to port 8555. Without WebRTC the alert window uses the picture named above.

**Test alert** (#139). In the options page and in the window of the toolbar button: pick a camera and a priority and press **Test
alert**. The real alert window opens, as for an alert from Home Assistant (position, size, focus), for 30 seconds,
without Home Assistant and without the chime. Its diagnostics are on: how the picture comes, its source (path and
stream name only), frames, frame rate, age of the last frame, resolution, fallbacks and the last error. In any alert
window the **i** button in the title bar or the **D** key shows or hides them. **Copy diagnostics** copies a plain
text report (versions, browser, connection, go2rtc, the default camera and its picture) for an issue: without the
token, passwords, addresses with credentials or pictures.

**MQTT instead of Home Assistant** (#131). Under **Connection** choose **MQTT broker over WebSocket** and enter the
broker's WebSocket address (Mosquitto: a `listener 1884` with `protocol websockets`, so `ws://192.168.1.20:1884/mqtt`
or `wss://` behind HTTPS), user and password. The extension then uses the same topics as the other players
(`camalert/<id>/show`, `mosaic`, `hide`, `dnd/set`; it publishes `state`, `dnd` and `availability`) and announces
itself through Home Assistant MQTT discovery: a device with a button per camera. Pictures come straight from go2rtc,
so the extension asks for access to the go2rtc addresses too. Without the Home Assistant connection there is no
CamAlert device in the integration (no actions, blueprints or talk-back); the password stays in the browser's local
extension storage like the token.

**Limits.** Only while the browser runs. In Firefox the extension is a Manifest V2 add-on with a background page:
Firefox stops a Manifest V3 background after a short idle time, which would close the connection that brings the
alerts.

## Which picture a window shows

In the **browser extension** a photo window first plays the camera's own stream over **WebRTC** (#143): full
resolution and frame rate, no transcoding in go2rtc. While it connects (more than a second) a single frame
(`frame.jpeg?cache=10s`) stands in. When no video plays within 6 seconds, or go2rtc refuses the offer, the window
goes on with the order below, and the extension remembers that camera (until the go2rtc settings change or the
browser restarts the extension), so the next window of it starts with the order below at once. A WebRTC connection
that fails later (go2rtc restarted) also switches to the order below. The diagnostics show *live (WebRTC)*, the
resolution and the frame rate of the decoded video; **Copy diagnostics** lists the cameras without WebRTC. The
mosaic does not use WebRTC (many full-resolution videos at once would load the computer); it keeps the order below.

The **web page** (web player and dashboard module) keeps the order below for photo windows and uses WebRTC only
for live view. It is often opened from outside the home network (through Home Assistant's remote access) or on a
wall tablet or smart TV, where go2rtc's port 8555 is not reachable or the decoder is weak; there every photo window
would wait for WebRTC before its picture comes.

Otherwise, and in the web page, a photo window asks go2rtc for its picture in this order (#139):

1. a **warm feed**: the stream of *Keep cameras ready* for that camera, or else, without any setting, the
   **`<camera>_jpeg` convention**: a go2rtc stream named `<camera>_jpeg` next to `<camera>` is its MJPEG version
   (for example `front_door_jpeg: ffmpeg:front_door#video=mjpeg`, see [Cameras](../user/cameras.md)). An alert for
   `front_door` then shows `front_door_jpeg`; the helper is not listed as a camera of its own;
2. else the camera's own `api/stream.mjpeg`;
3. else single frames (`api/frame.jpeg`, about one a second, the next one only when the last one is on screen). A
   stream that ends, brings nothing (go2rtc answers an H264 stream without MJPEG with an empty 200) or no complete
   frame in time (3 s for a warm feed, 1.5 s for the camera's own stream) switches at once; that camera then uses
   single frames for the rest of the session.

Only complete pictures (JPEG start to end) are shown, and a new frame replaces the old one only once it is decoded.

## For developers

The shared core is plain JavaScript (`players/web/core/`, ES modules, no dependencies). Its rules, choices,
colours and texts are generated from the Python core (`python3 tools/build_web.py update`, texts with
`python3 tools/i18n/i18n.py build`). Packages: `python3 tools/build_web.py dist dist` (Chrome/Edge and Firefox); the Chrome Web Store listing, permission
justifications and screenshots are in [docs/dev/webstore/](../dev/webstore/README.md).
Tests: `node --test players/web/tests/unit/*.test.mjs` and, with Playwright,
`cd players/web && npm ci && npx playwright test` (the web page and the extension in Chromium against a fake
Home Assistant). CI area: `sh tools/ci.sh web`.

## Talking to the door

When go2rtc has a talk-back stream `<camera>_talk`, the window of that camera has a **Talk** button: the
browser's microphone goes to the camera's speaker. It needs the page over HTTPS. See
[Talking back](../integrations/talk-back.md).
