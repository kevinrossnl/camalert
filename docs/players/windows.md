# Windows app (desktop player)

CamAlert for Windows is a desktop player (#144): an icon in the notification area that starts with Windows and shows
a camera in a window on top of everything (also over full-screen video) when Home Assistant asks. It talks to Home
Assistant like the [browser extension](web.md) does, so Home Assistant discovers it by itself, and it plays the
camera straight from go2rtc over RTSP: full resolution and frame rate, decoded by the graphics card. The same code
base builds the [Linux app](linux.md) (#145); macOS follows later (#146).

## Install

| From | How | Updates |
|---|---|---|
| Microsoft Store | search for **CamAlert** in the Microsoft Store, or open <https://apps.microsoft.com/detail/9NH0QD380ZJZ> (once it is published) | by the Store |
| Installer | `camalert-desktop-X.Y.Z-win-x64-setup.exe` from the [latest release](https://github.com/kevinrossnl/camalert/releases/latest); installs for your user only (no administrator), with a Start menu entry and an uninstaller | install the next release over it |
| Zip | `camalert-desktop-X.Y.Z-win-x64.zip` from the same release: unpack it anywhere and start `CamAlert.exe` | unpack the next one over it |

Windows 10 (version 2004 or newer) or Windows 11, 64-bit (x64). Nothing else is needed: .NET and LibVLC come with
the app. An installer or zip that is not signed makes Windows SmartScreen ask once (**More info** › **Run anyway**).

## Set up

1. Start CamAlert. The first time the settings window opens (later: click the CamAlert icon in the notification area,
   or start CamAlert again).
2. **Connection: Home Assistant.** Enter the address of Home Assistant (`http://192.168.1.20:8123`) and press
   **Sign in with Home Assistant**: Home Assistant's own login page opens in your browser (with two-factor
   authentication if you use it), and CamAlert stays signed in from then on (#136, as the browser extension).
   Preferably sign in as a separate user that is not an administrator. **Sign out** also removes the sign-in in Home
   Assistant (and Home Assistant's profile page lists it under *Refresh tokens*). Instead of signing in you can paste
   a long-lived access token (*Access token instead (advanced)*), created in your Home Assistant profile (Security).
3. Enter the **go2rtc address** (`http://192.168.1.10:1984`) and, when your go2rtc does not use port 8554 for RTSP,
   the **go2rtc RTSP port**. Leave the address empty to let Home Assistant send it when you add the player (#122).
4. **Name** is what Home Assistant calls this player; empty = `CamAlert` and the name of the computer. Press **Save**.
   In Home Assistant, go to **Settings › Devices & services**: the player is listed as discovered.
   Add it. From then on it has the same buttons, selects, actions and blueprints as the other players (platform
   `browser`, like the browser extension).
5. Press **Test go2rtc** and **Test alert** to check the picture.

**MQTT instead of Home Assistant** (#131). Choose **MQTT broker over WebSocket** under **Connection** and enter the
broker's address: `mqtt://192.168.1.20:1883` (plain MQTT, as the TV players use) or a WebSocket address
(`ws://192.168.1.20:1884/mqtt`). The app uses the same topics as the other players and announces itself through
Home Assistant MQTT discovery ([MQTT](../integrations/mqtt.md)).

## What you see

- **Notification area.** The icon's menu shows the connection, and has **Hide camera**,
  **Test alert**, **Do not disturb**, **Settings** and **Quit**. A click on the icon opens the settings.
- **Alert window.** A photo window in the corner of the screen of the setting *Window position* and *Window size*,
  on the screen you are looking at (the one with the active window), always on top: also over a full-screen video in
  a browser or a media player and over games in borderless or windowed mode. It has no taskbar button and does not
  take the keyboard focus, so typing or playing goes on. The title bar shows the camera and the priority (frame in
  the priority colour, blinking with *Priority border: flash*); drag it to move the window. **i** (or the D key)
  shows the diagnostics: how the picture comes, resolution, frame rate, fallbacks, last error. **✕** closes it and
  tells Home Assistant (the player's screen is `none` again).
- **Several cameras** share one window; the **mosaic** fills the screen the user looks at (close it with **✕** in its
  title bar, or **Hide camera** in the menu of the icon); a **notification** is a
  small window with one picture of the camera that closes by itself.
- **Live view** (mode `live`) is the same window with the camera's sound.
- **Doorbell chime**: played by the app for high and alarm requests (setting *Doorbell chime*).

**Which picture.** At once go2rtc's last frame (at most 10 s old), then the camera over RTSP
(`rtsp://<go2rtc>:8554/<camera>`). When that brings no video within 6 seconds: go2rtc's MJPEG stream (the warm feed
of *Keep cameras ready* or the `<camera>_jpeg` helper when there is one, else the camera's own), and when that does
not come either: single frames, about one a second. A camera whose MJPEG brought nothing stays on single frames for
the rest of the session.

**Start with Windows.** On after the first start. Installer and zip: the switch in the settings (it writes the
`Run` entry of your user; the uninstaller removes it). A CamAlert you start from another folder takes that entry over,
and another version than the running one replaces it (#170). Microsoft Store: Windows manages it (**Settings › Apps ›
Startup**, or the Task Manager).

## Settings and files

The settings are the same as on the other players ([Settings](../user/settings.md)); the window shows those a desktop
player uses. Home Assistant can change *Window position*, *Window size*, *Do not disturb* and the go2rtc address as on
the other players.

Files are in `%LOCALAPPDATA%\CamAlert` (the Microsoft Store version keeps them in its own app data): `player.json`
(id, name, settings), `connection.json` (the connection; the sign-in, the access token and the MQTT password are encrypted with
Windows' data protection for your user, so another user or computer cannot read them), `camalert.log` (without
tokens or passwords). Uninstalling keeps them; delete the folder to start fresh.

## Help

**Copy diagnostics** in the settings copies a plain text report (versions, connection, go2rtc, the default camera
and how its picture comes, the open alert window, the last log lines) without the token, passwords or addresses
with credentials. **Report a problem** opens a pre-filled GitHub issue in your browser; **Save the report** saves the
full report (no passwords or tokens) to paste into it ([troubleshooting](../user/troubleshooting.md)).

**Limits.**
- A game in *exclusive* full-screen mode hides every other window, also this one (switch the game to borderless).
- The app talks to go2rtc directly, so the PC must reach go2rtc in the local network (HTTP port 1984 and RTSP port
  8554). A firewall in between: allow them, or the app falls back to single frames.
- Several go2rtc servers (*More go2rtc servers*, #131) and talking back (#98) are not in the desktop app yet.
- The desktop app connects to Home Assistant (or the MQTT broker) itself and opens no port of its own: it has no
  HTTP API and is not announced with zeroconf like the TV players, so Windows asks no firewall question and Home
  Assistant lists it once (as the browser extension).

## Why this stack

Decision of #144 (Windows) and #145 (Linux): **.NET 10 (LTS) with Avalonia UI 11 and LibVLC**.

- **A real desktop app** on Windows and Linux from one C# code base: Avalonia's Fluent theme follows the light/dark
  setting of the system, with a real notification-area icon and menu, a settings window and an alert window that
  stays on top without taking the focus.
- **Video from LibVLC**: RTSP straight from go2rtc at full resolution and frame rate with hardware decoding, no
  browser engine. A Windows package carries only the LibVLC plugins a camera needs (RTSP, HTTP, H.264/H.265, MJPEG,
  audio): about 65 MB zipped.
- **The same answers as every other player.** The player logic (API, controller, settings, MQTT and discovery,
  problem report) is a C# port of the browser player's core (`players/web/core`), and contract tests run the same
  table through both: requests and answers, picture sources, the problem report and MQTT packets
  (`players/desktop/tests/contract/`).
- **Builds and tests on Linux**: the Forgejo runners build both packages, run the C# tests and an end-to-end test of
  the Linux app (under a virtual screen) against the fake Home Assistant of the web player tests. Only the MSIX and
  the installer need Windows tools; the GitHub release job makes them on `windows-latest`.
- Not chosen: WPF or WinUI (Windows only; WinUI does not build on Linux), Tauri or Electron (the window would be a web
  page; Electron is over 100 MB), a WebView2 wrapper around the extension (not a desktop app, and WebRTC through
  Home Assistant instead of direct RTSP).
- .NET 10 instead of .NET 8: .NET 8 is out of support since November 2026.

## For developers

| Path | What |
|---|---|
| `players/desktop/src/CamAlert.Desktop.Core/` | everything without UI (net10.0): settings store, controller, API, Home Assistant and MQTT links, cameras, report; `core.json` is generated from the Python core |
| `players/desktop/src/CamAlert.Desktop/` | the Avalonia app: notification area, settings and alert windows, LibVLC pictures, start with Windows / at sign-in |
| `players/desktop/tests/CamAlert.Desktop.Tests/` | xUnit tests, including the contract table |
| `players/desktop/tests/contract/` | `browser_api.mjs` writes `browser_api.json` from the JS core (the reference) |
| `players/desktop/tests/e2e/run.mjs` | the Linux app against the fake Home Assistant |
| `players/desktop/packaging/` | MSIX manifest template and the Inno Setup installer |

- Generated data: `python3 tools/build_desktop.py update` (the settings of a desktop player, sizes, colours, the
  Store identity). Texts: English in the code (`T("...")`), listed in `players/desktop/i18n/strings.json`, then
  `python3 tools/i18n/i18n.py update`, translate, `build` (writes `Assets/i18n.json`).
- A change of the browser player's API in `players/web/core` changes the contract table: run
  `node players/desktop/tests/contract/browser_api.mjs` and make the C# port follow (CI area `desktop` checks both).
- Tests and packages: `sh tools/ci.sh desktop` (installs the .NET SDK of `players/desktop/global.json` when it is
  missing; the end-to-end test needs `xvfb-run` and libvlc). Packages: `python3 tools/build_desktop.py dist dist`
  writes `camalert-desktop-X.Y.Z-win-x64.zip`, `camalert-desktop-X.Y.Z-linux-x64.tar.gz` and `dist/msix-win-x64/`.
- Pictures for the docs: `CAMALERT_SNAPSHOT_DIR=<folder>` makes the app save its settings window and a test alert
  there and quit (demo cameras only, [screenshots](../dev/screenshots.md)).

## Microsoft Store

The app name **CamAlert** is reserved in Partner Center (the owner's developer account). The reservation lapses when
nothing is submitted within three months. The identity of the package (in `tools/build_desktop.py`, `STORE`, and so
in every MSIX):

| Field | Value |
|---|---|
| Package/Identity/Name | `CamAlert.CamAlert` |
| Package/Identity/Publisher | `CN=9F355CAC-64CF-45D9-9932-AB72972D61DD` |
| Package/Properties/PublisherDisplayName | `CamAlert` (must equal the publisher display name in Partner Center at submission time; change it in `STORE` only) |
| Package Family Name | `CamAlert.CamAlert_e3cketg8xr8sy` |
| Store ID | `9NH0QD380ZJZ` (<https://apps.microsoft.com/detail/9NH0QD380ZJZ>) |

**Submit** (owner, Partner Center):

1. Take `camalert-desktop-X.Y.Z-win-x64.msix` from the artifact `desktop-windows` of the GitHub workflow run of the
   release tag. It is not signed: the Store signs it.
2. Partner Center › Apps and games › CamAlert › Start your submission. Packages: upload the MSIX. Availability:
   markets, free. Properties: category *Utilities & tools* (or *Photo & video*), privacy policy URL (the repository's
   privacy notes). Age ratings: the questionnaire (no user content, no purchases).
3. The app declares `runFullTrust` (a desktop app) and `privateNetworkClientServer` (cameras and Home Assistant in
   the local network). Explain in *Submission options › Restricted capabilities*: "Desktop app that shows the user's
   own IP cameras from their local network on top of other windows when their Home Assistant asks."
4. Store listing per language: description, at least one screenshot (1366x768 or larger) with demo cameras.
5. Submit for certification.

**Test an MSIX before the Store (sideload).** An MSIX must be signed with a certificate whose subject equals the
Publisher above. For a local test only, in PowerShell on the test PC (never commit the `.pfx`):

```powershell
$cert = New-SelfSignedCertificate -Type Custom -Subject "CN=9F355CAC-64CF-45D9-9932-AB72972D61DD" `
  -KeyUsage DigitalSignature -FriendlyName "CamAlert test" -CertStoreLocation Cert:\CurrentUser\My `
  -TextExtension @("2.5.29.37={text}1.3.6.1.5.5.7.3.3", "2.5.29.19={text}")
Export-Certificate -Cert $cert -FilePath camalert-test.cer
Import-Certificate -FilePath camalert-test.cer -CertStoreLocation Cert:\LocalMachine\TrustedPeople   # as administrator
& "C:\Program Files (x86)\Windows Kits\10\bin\<version>\x64\signtool.exe" sign /fd SHA256 /sha1 $cert.Thumbprint camalert-desktop-X.Y.Z-win-x64.msix
Add-AppxPackage .\camalert-desktop-X.Y.Z-win-x64.msix
```

**Code signing of the installer** (optional): put a code-signing certificate in the GitHub secrets
`WINDOWS_CERT_PFX_B64` (the `.pfx` in base64) and `WINDOWS_CERT_PASSWORD`; the release job then signs the installer.
Without them it is unsigned.
