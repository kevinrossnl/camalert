# Changelog

All notable changes to CamAlert are listed here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and CamAlert uses
[Semantic Versioning](https://semver.org/): within a major version the HTTP API, MQTT topics, Home Assistant
actions and blueprint inputs stay backwards compatible.

## [Unreleased]

## [1.5.0] - YYYY-MM-DD

### Added

- **Enigma2:** cameras during radio: while a radio station plays, the TV shows your cameras instead of the radio
  picture, all at once or one after the other (settings › Display › *Cameras during radio*, off by default). Channel
  info, volume and menus stay on top, and the pictures are decoded in the background so slow receivers keep
  responding (#149).
- **HTTP API (Enigma2, Kodi, Android TV):** settings export, import and undo through the API:
  `GET /camalert/settings_export` gives the same `camalert-settings.json` as **Export settings** in the menu
  (passwords and access token only with `secrets=1`, and only on a player with an access token),
  `POST /camalert/settings_import` imports such a file like **Import settings** (checked, a file of an older
  CamAlert updated, a file of a newer one refused, the current settings backed up first) and
  `POST /camalert/settings_undo` goes back like **Undo the last import**. New capability `settings_file`; never
  from outside the local network without a token (#147).
- **Android TV / Fire TV:** **Export settings**, **Import settings** and **Undo the last import** in the app's
  settings, with the same `camalert-settings.json` as Enigma2 and Kodi (passwords and access token only when chosen;
  a file of a newer CamAlert is refused). The file goes to the device's Download folder, so the settings survive the
  uninstall needed to switch between a self-built and a release APK (#134).
- **Browser extension:** the alert window plays the camera's own video over WebRTC: full resolution and frame rate,
  without converting the stream in go2rtc. A single picture stands in while it connects; a camera without WebRTC
  shows the moving picture or single frames as before. **Test go2rtc** in the options says whether WebRTC works, and
  the diagnostics show the resolution and frame rate of the video. go2rtc must make port 8555 (TCP and UDP)
  reachable and announce its address (`webrtc` `candidates`), see the camera documentation (#143).
- **Home Assistant:** setting up a new player (also a discovered player or a browser) offers the go2rtc servers your
  other players use, filled in when there is only one, and a list of that go2rtc's cameras for the default camera,
  with the camera most players use filled in. Typing another address or camera stays possible. The same lists are in
  the player's options and in the form of a TV with a notification app. A browser player without a name of its own
  is called after the browser and system, e.g. *CamAlert Chrome (Windows)* (#137).
- **Browser extension:** **Sign in with Home Assistant** in the options: Home Assistant's own login page (with
  two-factor authentication if you use it) instead of creating and pasting a long-lived access token. The extension
  stays signed in by itself; **Sign out** also removes the sign-in in Home Assistant. Pasting a token still works
  (*Access token instead (advanced)*). The extension asks for the new `identity` permission for this (#136).
- **Browser extension:** the privacy policy is a page on the project site
  (`https://kevinrossnl.github.io/camalert/privacy.html`), linked from the store listings and the start page (#140).
- **Windows app** (new player, #144): CamAlert in the notification area, starting with Windows. An alert shows the
  camera in a window on top of everything, also over full-screen video, without taking the keyboard focus; the
  picture comes straight from go2rtc over RTSP (full resolution and frame rate), else MJPEG or single frames. Home
  Assistant discovers it like the browser extension (access token), or it uses MQTT with discovery. Settings window
  with test alert, diagnostics and Report a problem; light and dark like Windows. Installer and zip in the release;
  Microsoft Store to follow. Sign in with Home Assistant (its own login page) instead of pasting a token.
- **Linux app** (new player, #145): the same desktop app for Linux, as a tarball in the release (Flathub to follow).
  Notification-area icon on KDE, Xfce and GNOME (with the AppIndicator extension); the alert window stays on top
  where the desktop allows it (KDE: a window rule keeps it above full-screen windows too).

### Fixed

- **Enigma2:** removing the package also removes the camera channel list, when it is still as CamAlert made it. A list
  with changes of your own stays, and so do `camalert_devices.conf` and `camalert_cameras.conf`; the package says that
  they can hold passwords (#167).
- **Browser extension and web player:** an alert that came in just after the name or the go2rtc address was changed
  could get lost, or show no picture: the player closed its connection to Home Assistant for a moment to sign on
  again. It now stays connected (#163).
- **Android TV:** the help of the setting *go2rtc RTSP port* no longer mentions a camera list (the app has none); it
  now says the port is used for live view in the RTSP format, as in Kodi (#133).
- **Enigma2:** after an update from Home Assistant the TV stayed black (no picture, no sound) once the receiver was
  switched on, until a reboot. The receiver now goes back to standby only once its main screen is up (#141).

## [1.4.2] - 2026-12-24

This release only repairs faults.

### Security

- **Enigma2 (1.0.0 to 1.4.1):** if a request to CamAlert had the access token in its address (`?token=...`), that token
  could end up in the debug log of Enigma2. It no longer does. If you shared such a log, choose a new access token. Home
  Assistant and other callers that send the token in the `X-CamAlert-Token` header were not affected.
- **Enigma2 and Kodi (1.3.0 to 1.4.1):** a settings export without passwords still held a login that was part of an
  address, such as `http://user:password@...` for go2rtc or Frigate. Such an address is now left out. If you shared an
  exported file with a login in an address, change that password.

### Fixed

- **Enigma2:** the picture in the camera window could stand still when nothing else happened on the receiver.
- **Enigma2:** the first-start wizard disappeared after searching for go2rtc, and OK on "Is this the right camera?"
  opened the live view.
- **Enigma2:** "Only between certain times" starts with 07:00 to 23:00 in every time zone.
- **Enigma2:** switching Frigate on works without a restart, and a port number can be typed with the number keys.
- **Enigma2:** clear messages when a camera sends no picture or go2rtc has no cameras; titles fit with extra large text.
- **Enigma2:** removing the package also removes the backups of the settings, because they hold passwords, and the key
  and certificate CamAlert made for https. Your settings, the camera channel list and your own camera files stay.
- **Enigma2 and Kodi:** an access token with a letter like é works.

The Android TV app, the browser extension, the web player and the Home Assistant integration have no changes.

## [1.4.1] - 2026-11-29

### Fixed

- **Browser extension:** the alert window now comes to the front, also on Windows where it opened behind the
  active window or behind another program (#138, #139).
- **Browser extension:** the alert window is sized after the screen, not after the browser window it was started
  from, and the picture follows the window when it is resized (#139).
- **Web player and browser extension:** a camera with *Keep cameras ready* no longer shows a black picture with
  only a strip of the camera picture. The MJPEG stream is now read frame by frame and only complete frames are
  drawn; a stream that brings no frame for 8 seconds switches to single frames, like the other players (#138).
- **Home Assistant:** black or half pictures in the web player and the browser extension. Home Assistant passed on
  only the first part of a camera picture (often a few kilobytes of a 100-300 kB frame) to the browser, which drew
  the rest black; also long camera lists could arrive cut off. Pictures now arrive whole (#139).
- **Home Assistant:** a browser player that was deleted is offered again (*Discovered*) when it is still connected
  or connects again, not only after a restart of Home Assistant; an ignored one stays ignored (#139).
- **Web player and browser extension:** the go2rtc address that Home Assistant sends (setup step after adding the
  player, or the player's options) is kept: the options page of the extension and the settings panel of the web page
  only save the fields that were changed, the options page shows the stored settings also right after the browser
  woke the extension, and a web page with the dashboard module open in another tab no longer writes older settings
  back (#139).
- **Web player and browser extension:** messages in the window (*go2rtc address not set*, *Camera not reachable*,
  *Loading picture...*) are large and readable on any picture; the extension adds where to fix it. A camera picture
  that arrives incomplete is never shown, a new frame replaces the old one only once it is decoded, and a warm feed
  that brings nothing (an H264 stream without MJPEG) switches to single frames and is not tried again for that
  camera. A warm feed gets 8 seconds for its first frame (go2rtc's ffmpeg waits for a keyframe), with a single frame
  on screen meanwhile (#139).
- **Web player and browser extension:** when Home Assistant refuses the access token, the window says so and asks
  no more, and the extension no longer tries to sign in again and again (with `ip_ban_enabled` Home Assistant would
  block the computer). The options page shows the connection state on top (green, or red when the token was
  refused), shows that a token is saved (never the token) with *Remove token*, keeps it when the field is left
  empty, and connects again at once when saved (#139).
- **Web player and browser extension:** the picture order of a photo window is now: a warm feed (*Keep cameras
  ready*, or without any setting a go2rtc stream named `<camera>_jpeg`, which is no longer listed as a camera of its
  own), else the camera's own MJPEG, else single frames (#139).

### Added

- **Browser extension:** **Test alert** in the options page and the toolbar button (camera and priority; the real
  alert window for 30 seconds, without Home Assistant), diagnostics in the alert window (**i** button or **D** key,
  always on in a test alert: how the picture comes, frames, frame rate, resolution, fallbacks, last error),
  **Copy diagnostics** (a plain text report without token, passwords or pictures, also shown in a box) and
  **Test go2rtc** in the options page (reachable, number of cameras, default camera present, moving picture or single
  frames; a player not yet added in Home Assistant is named as such) (#139).

## [1.4.0] - 2026-11-28

### Added

- **All players:** several photo windows at once. `show` with an `id` (API, MQTT, Home Assistant
  `window_id`) opens a separate window per id; `hide` with that id closes only that window. The new setting
  *Windows at the same time* (1–3, default 2) limits the number; without an id everything works as before (#87).
- **All players:** **Report a problem** (#132). Enigma2 and Kodi (CamAlert menu), the Android TV / Fire TV app
  (settings) and the web player show a short summary and a QR code that opens a pre-filled GitHub issue (player and
  versions); the full report (settings, status and the last log lines, without passwords, tokens or secrets) can be
  saved and pasted into the issue. Also as `GET /camalert/report` (capability `report`, local network or token only).
  See [Troubleshooting](docs/user/troubleshooting.md).
- **Home Assistant:** a **Problem report** button per player (#132): the player's report and the diagnostics in one
  file under `/config/camalert_reports/`, with a notification and the issue link.
- **GitHub:** the bug report form matches the report, new reports get a label per player and one friendly question
  when the version or report is missing; nothing is ever closed automatically (#132).
- **All players:** shorter settings screens. On Enigma2 the first screen shows the basic settings and one line per
  section (with what is on there); OK opens a section, BLUE shows the expert settings on every settings screen
  (Save keeps that choice, Cancel undoes it) and the Test is in MENU (*Save and show the default camera*). On every
  player the fields of Frigate, Foscam, UniFi Protect, MQTT and the active hours only appear once they are turned on (#130).
- **Home Assistant:** a TV without CamAlert as a light player (#95): **Add integration › CamAlert › A TV with a
  notification app** with PiPup, TvOverlay or Home Assistant's Notifications for Android TV / Fire TV. The TV fetches
  the camera picture (and with PiPup or TvOverlay the live video) from go2rtc. `camalert.show`, `camalert.hide`, the
  doorbell option, the blueprints, Do not disturb, window position and size and active hours work; mosaic, tour,
  camera control, colour keys and updates do not. See [Home Assistant](docs/integrations/home-assistant.md#a-tv-with-a-notification-app-no-camalert-on-the-tv).
- **Home Assistant:** quick replies from the TV (#98). In a player's options, choose the doorbell camera's speaker
  (or any media player) and give a colour key a text, e.g. *I'm coming.*: pressing that key while a camera is on
  screen speaks the text there. Only signed key presses count; every reply also fires `camalert_reply`.
- **Web player:** **Talk** to the door from a phone, tablet or PC (#98). With a go2rtc stream `<camera>_talk` (an
  `exec` back-channel to the camera's speaker; `tools/talkback.py` writes the line and reads UniFi Protect's
  talk-back settings), the camera's window has a Talk button. Needs the page over HTTPS for the microphone. See
  [Talking back](docs/integrations/talk-back.md). A `_talk` stream is never shown as a camera on any player.
- **All players and Home Assistant:** a spoken announcement with a camera (#89). `camalert.show` has the fields
  `announce` (text), `tts` (TTS engine) and `language`: Home Assistant makes a WAV with its text-to-speech and the
  player plays it after the chime, when the new setting *Spoken announcement* allows it (default: doorbell and
  alarm). The Android TV app can also speak the text with Android's own speech engine. The doorbell blueprint has
  the inputs `announce`, `announce_speakers` (speak it on media players too) and `tts_engine`.
- **All players:** several go2rtc servers at once (#15). The main server stays in *go2rtc address*; *More go2rtc
  servers* lists the others with an optional prefix (`garden=http://192.168.1.20:1984`), whose cameras are called
  `garden.<name>`. Names of the main server do not change. See [cameras](docs/user/cameras.md#several-go2rtc-servers).
- **Web player** (#92): a page served by the Home Assistant integration for wall tablets (Fully Kiosk) and smart-TV
  browsers, and optionally CamAlert windows on top of Home Assistant dashboards in a chosen browser. It signs in with
  Home Assistant's own login and is added as a player like the others (discovered under Devices & services). See
  [Web player and browser extension](docs/players/web.md).
- **Browser extension** (#127): the same player for Chrome and Edge on a desktop PC, without an open tab: an alert
  opens a small window, a mosaic fills the screen, with the chime. Every release has `camalert-browser-X.Y.Z.zip`
  (Load unpacked).
- **Browser players** (#131): a Firefox build of the extension (`camalert-browser-firefox-X.Y.Z.zip`), the Chrome
  extension ready for the Chrome Web Store (16/48/128 px icons, listing texts in `docs/dev/webstore/`), *More go2rtc
  servers* in the web player and the extension (cameras as `<prefix>.<name>`, like the other players; Home Assistant
  forwards to the n-th server of the player), and MQTT over WebSocket as an alternative to the Home Assistant
  connection in the extension (the same topics and Home Assistant discovery as the other players; pictures straight
  from go2rtc).
- **All players:** privacy masks and guest mode (#11). *Privacy masks* puts black boxes over parts of a camera
  picture (for example a neighbour's window) on every CamAlert screen: photo window, multi-camera window,
  notification, mosaic, tour, the still picture of live view, live video, and Kodi's video in the window. Boxes are
  given in 0..1 of the picture: `garden=0,0,0.3,0.5+0.7,0,1,0.4`. Pictures outside CamAlert (Home Assistant camera
  entities, phone notifications, go2rtc's own pages) are not masked. *Guest mode* hides chosen cameras (or all):
  requests for them are ignored with the reason *Guest mode* (also alarm), and the mosaic and tour leave them out.
  Switch it on the player, over the API (`POST /camalert/settings` with `guest_mode`) or with the new **Guest mode**
  switch per player in Home Assistant.
- **Home Assistant:** a doorbell without an automation. Choose the doorbell (event entity or binary sensor) and an
  optional camera in the player's options (**Configure**): every ring shows the camera on that player with priority
  high (#90).
- **Home Assistant:** phone notifications in the doorbell, motion and alarm blueprints: several phones, the camera
  picture, the buttons **Show on TV** and **Do not disturb 1 h**, and an optional critical notification (on by
  default for the alarm). Motion now also reaches the phone when nobody is home (#128).
- **Home Assistant:** an **Install** button on the update entity of every player (#126). The player downloads the
  release from CamAlert's own GitHub release (fixed address), only a newer version, checked against the new
  `SHA256SUMS` of the release, and reports the progress. Enigma2 installs in standby without a (coming) recording
  and restarts its GUI quietly; Kodi installs when nothing plays; Android TV opens the system installer, to be
  confirmed on the TV. New setting *Allow updates from Home Assistant* (on), new API route `POST /camalert/update`.
- **Kodi:** smooth **video in the photo window** (#129). When Kodi plays nothing, the photo window plays the camera's
  live stream as video instead of a picture every second; Kodi stays where it is. The new setting *Video in the photo
  window* can also **pause what plays**: a film or live TV stops for the window and plays on from where it was
  afterwards (an alarm always does this unless the setting is off). Music, turned cameras and a stream that does
  not start keep the pictures.
- **Android TV:** cameras without go2rtc (#124): *Cameras via: Directly from the cameras* with a camera list in the
  app (the lines of the other players' camera file, kept in private storage). Snapshot urls with a login work with
  Basic and Digest; a camera without snapshot url opens live view.
- **Android TV:** the event list is a list now (#124): OK shows the camera of an event, and with a Frigate address an
  event from Frigate offers *Play Frigate clip* in a full-screen player.
- **Docs:** screenshots of the Android TV app with demo cameras (photo window, multi-camera window, mosaic, tour,
  settings) in [Android TV and Fire TV](docs/players/androidtv.md#what-you-see) (#69).

### Security

- **Home Assistant and all players:** colour keys are signed (#82). The integration gives every player a fresh secret
  with the webhook; each key press carries a time, a one-time number and an HMAC, and Home Assistant accepts it only
  once and only while it is fresh. Something else on the network can no longer fake or replay a key press (GREEN
  may open a gate). Players from before 1.4 keep working; their presses arrive with `verified: false`.

### Fixed

- **Core:** a show request with an infinite duration no longer raises an error (`show_seconds`, like
  `clamp_seconds` in #34).
- **Web player:** the clock follows the player's language (24 hours in Dutch, German, French, Italian and Polish)
  instead of the browser's locale.
- **Android TV:** choosing a language in *Settings › General › Language* applies at once again (also back to the
  system language): the settings were only rebuilt after a restart of the app, because the language picker had
  already closed the section screen when the choice was made (#10).
- **Android TV:** camera control via ONVIF and UniFi Protect's "retry later" with a date no longer crash the app on
  Android 7 (Fire OS 6): they used Java APIs that only exist from Android 8.
- **Translations:** one wording per concept in every player and Home Assistant (#43). Example camera names in the
  help texts stay `front_door` and `garden` in every language (they are go2rtc names), *photo window* is no longer
  capitalised inside a sentence (nl, fr, it, pl), Italian uses the impersonal form for *pause*, Polish says *podgląd
  na żywo* for the live stream format, and the Kodi help of the RTSP port says that it is used for live view in the
  RTSP format.

## [1.3.1] - 2026-11-27

### Fixed

- **Android TV:** the app no longer stops right after the start on Android 7 (Fire OS 6, for example Fire TV Stick 4K
  of the first generation). 1.3.0 used a regular expression that Android does not support when it announced the
  player on the network.

## [1.3.0] - 2026-11-27

### Added

- **Enigma2 and Kodi:** export and import the settings as one file (`camalert-settings.json`), to copy them to
  another player. Passwords and the access token only when you choose so; the file is checked against the settings
  schema, an older file is updated, a newer one refused. Before every import (and before an update changes the
  settings) the current settings are saved, and *Undo the last import* brings them back (#7).
- **Android TV:** the action menu. Fire TV remotes have no colour keys: **MENU** (≡) in the photo window or the live
  view opens a list with the colour-key actions for Home Assistant (e.g. open the gate) and camera control; ▲ ▼
  chooses, OK does it, BACK or MENU closes it. Remotes with colour keys keep working as before (#118).
- **Android TV:** camera control (PTZ via ONVIF or Foscam) and Foscam motion and sound alarms, with a list of
  camera devices in the app's own private storage (same lines as `devices.conf`); `/camalert/ptz` works on Android
  TV too (#66).
- **All players:** a window can stay as long as there is motion: `sec` 0 on `show` (API, MQTT, Home Assistant
  `seconds: 0`) keeps it until `hide` or a new `show`, at most 10 minutes, so a missed `hide` never leaves it on
  screen. The motion blueprint has a new option **Until the motion ends** (`until_motion_ends`) that hides the camera
  when every sensor is off again. Capability `hold`; older players get the longest fixed duration (#81).
- **All players:** a **Text size** (normal, large, extra large) for every CamAlert screen: window titles, key hints,
  camera control, tour, mosaic and lists; the title bar grows with it (#48).
- **All players:** **Doorbell and alarm marking**: a window for a request with priority high gets an orange frame and
  the word *Doorbell* in its title, alarm a red-orange frame and *ALARM*. Colours from the Okabe-Ito palette (safe
  for colour blindness) and never colour alone; *Flashing* flashes once per second, *Off* turns it off (#48).
- **All players:** **Simple settings** in one step: large text, large window, 60 seconds, camera control key off,
  doorbell chime for doorbell and alarm (Enigma2: MENU in the settings; Kodi and Android TV: in the display
  settings) (#48).
- **All players:** a **Language** per player: CamAlert's texts in English, Dutch, German, French, Italian or Polish
  whatever the language of the receiver, Kodi or Android device (#10). Enigma2 setting names follow after a restart
  of the GUI; Kodi's settings dialog itself stays in Kodi's language; Android TV's overlay follows after a restart
  of the app.
- **Enigma2 and Kodi:** *Look at the door*: one key that shows the default camera at once, without chime
  ([Remote keys](docs/user/keys.md#look-at-the-door-one-key-for-the-default-camera)) (#13).
- **Home Assistant:** sets up a new player. Right after adding a player that has no go2rtc address yet, Home
  Assistant offers to send its go2rtc address (and a default camera); **Configure** on the entry sends one later. A
  player that was never set up takes any address, a player that is set up only one in the local network. New API
  route `/camalert/setup` (capability `setup`); `/camalert/status` reports `configured` (#122).
- **Home Assistant:** selects **Window position** and **Window size** per player, to change where the photo window
  appears and how big it is from Home Assistant or an automation. New API route `/camalert/settings` (capability
  `settings`); `/camalert/status` also reports `position` and `size` (#84).
- **Home Assistant:** players are found automatically. Every player announces itself on the local network
  (`_camalert._tcp`, without a token), Home Assistant shows it as *Discovered* and adds it with one click; it asks for
  the access token only when the player has one, and takes over a new IP address of a player it knows (#121).
- **All players:** a wizard on the first start (no go2rtc address yet): it looks for go2rtc in your network
  (`homeassistant.local`, your Home Assistant, the own network on port 1984), lets you choose the default camera
  with a preview, shows a test notification without chime and tells you how to add the player in Home Assistant.
  It never opens again by itself; *Start the wizard again* is in the menu (#120).
- **Home Assistant:** the player's device is shown under the device of the TV or Enigma2 receiver it runs on, found
  automatically by address from the Enigma2, Kodi or Android TV integration. **Configure** on the CamAlert entry
  (*Show under device*) chooses another device or turns this off.
- **Home Assistant:** a notify entity *Notification* per player: `notify.send_message` shows the message as a
  notification on the TV, with the picture of the camera named in the title (otherwise the default camera).
- **Home Assistant:** an update entity *CamAlert* per player shows when a newer CamAlert release is out, with a
  link to the release notes. GitHub is checked at most every 6 hours, without a token; installing stays on the
  player.
- **Kodi:** CamAlert can be Kodi's screensaver: while Kodi is idle it shows the mosaic cameras (or all cameras,
  up to 9); any key closes it. Choose it under *Settings › Interface › Screensaver › Screensaver mode*
  ([Kodi](docs/players/kodi.md#as-screensaver)).
- **All players:** live view shows a still picture of the camera at once and switches to the moving picture as
  soon as the stream runs, instead of a black screen while it opens. The picture comes from the fastest source
  there is: the warm feed of a ready camera, UniFi Protect, go2rtc's cache, else a new frame (#91). On an
  Enigma2 receiver the stream starts right after the picture is on screen (at most 1.5 s later), because opening a
  stream holds the receiver for a moment.

### Fixed

- **All players:** a live mosaic stream of your own in go2rtc (one stream that combines other streams of the same
  go2rtc) no longer shows up as a tile in the photo mosaic, the tour, the Kodi screensaver and the camera list of the
  Kodi video add-on: no more mosaic inside the mosaic. It stays a camera you can show or choose (#125).
- **Kodi:** a CamAlert window (photo window, live view, notification; every priority) first ends a running
  screensaver, CamAlert's own or another one, so it no longer opens hidden behind it (#119).
- **All players:** a helper stream that only transcodes another camera of the same go2rtc
  (`ffmpeg:<camera>#...`, as *Keep cameras ready* and the live substreams make) is no longer listed as a camera,
  also on players where that setting is off. The Home Assistant button for it disappears at the next reconnect
  (#116, #117).
- **Kodi repository:** the icon and fanart of the add-ons are published next to the zips, so the add-on browser
  shows them instead of an empty box (#123).

## [1.2.0] - 2026-11-27

### Added

- **Android TV / Fire TV:** every release now has a signed app (`camalert-androidtv-X.Y.Z.apk`) to install with
  a downloader app; updates install over it. A test build installed earlier has to be uninstalled once.
- **All players:** *Keep cameras ready* – for the cameras you choose, the player keeps a small MJPEG stream from
  go2rtc open while it is on, so the photo window shows the camera at once. Closed in standby, with the screen off
  or with CamAlert off; go2rtc then stops transcoding by itself. Off by default ([cameras](docs/user/cameras.md#keep-cameras-ready)).
- **All players:** UniFi Protect cameras get the pictures of the photo window, the multi-camera window, the mosaic
  and the tour straight from the UniFi Protect console in the devices file: a fresh picture at once instead of
  waiting 2–5 seconds for the camera's next key frame in go2rtc. New setting *Pictures from UniFi Protect* (on);
  other cameras and a console that does not answer use go2rtc ([devices](docs/user/devices.md#pictures-from-unifi-protect)).
- **Kodi:** a **Choose per camera** button below each per-camera setting (camera names, turn or mirror image,
  refresh interval, cooldown per camera, live view substreams): pick a camera, then a value from a list, instead of
  typing `name=value|...`. **Choose cameras** ticks up to 9 mosaic cameras.
- **Android TV / Fire TV:** UniFi Protect events without Home Assistant, like on Enigma2 and Kodi: the same
  settings and rules, the console login in its own private storage (*Triggers › UniFi Protect console*), login
  backoff and diagnostics ([Android TV](docs/players/androidtv.md#settings)).
- **Android TV / Fire TV:** *Use HTTPS for the API* (self-signed certificate in the Android KeyStore) and
  *Remote syslog* (RFC 5424 over UDP), like on Enigma2 and Kodi.
- **Home Assistant blueprints:** *Only when someone is home* (new optional input `presence`) in the doorbell, LG TV
  and motion blueprints: pick persons, device trackers or `zone.home`, empty = always (as before).
- **Home Assistant blueprints:** the doorbell and LG TV blueprints can also notify a phone (Companion app, new
  optional inputs `phone_notify` and `phone_camera`): the picture of the camera, tapping opens it; also when nobody is
  home.
- **Home Assistant blueprints:** new blueprint *CamAlert - doorbell on the players and other screens*: live view on
  a Chromecast / Google TV (stopped after the duration) and a notification with a picture on an Android TV / Fire TV.
- **Home Assistant blueprints:** the LG TV blueprint can show live view in the TV's browser and then return to the
  input or app the TV showed before (new optional input `webos_live_url`).

### Changed

- **Home Assistant:** the integration, its translations and the blueprints now name the Android TV / Fire TV app
  as a player next to Enigma2 receivers and Kodi (the blueprint inputs themselves are unchanged).
- **Enigma2:** the install guide installs through the opkg feed first, so the receiver's software update keeps
  CamAlert up to date; receivers installed from an `.ipk` add the feed once (the `.ipk` stays as a fallback).
- **Photo window, multi-camera window, mosaic and tour:** a tile shows *Loading picture...* at once instead of a
  black or empty picture, and the first picture asks go2rtc for a cached frame (`cache=10s`, go2rtc 1.9.14 or newer;
  older versions ignore it): a camera that was shown a moment ago appears at once instead of after 2–5 seconds.
- **Kodi:** the camera list (*Videos › Video add-ons › CamAlert*) keeps its own order – mosaic, tour, cameras,
  event list, settings – instead of *Sort by: Date*, and every item has a short description in the info panel.
- **Docs:** the [settings list](docs/user/settings.md) now also shows which settings the Android TV / Fire TV
  player has, and its own defaults (live volume 0).

### Fixed

- **MQTT / Home Assistant:** discovery now removes the button of a camera that is gone (renamed, removed, or a helper
  stream of *Keep cameras ready*); turning discovery off removes all of the player's entities. Old leftovers are
  cleaned up the next time the player connects.

## [1.1.0] - 2026-11-26

### Added

- **Kodi:** opening CamAlert from *Add-ons › Program add-ons* (or from a favourite) now shows a choice list – show
  mosaic, start tour, show a camera, event list, diagnostics, settings – instead of going straight to the settings.
- **Kodi:** CamAlert is now also a video add-on, so the cameras can be opened from the home screen:
  *Videos › Video add-ons › CamAlert* lists the mosaic, the tour, every camera with a fresh snapshot (live view,
  or the photo window from the context menu), the event list and the settings. Add any of them to your favourites.

### Changed

- **Kodi:** the install guide explains that an add-on installed from a zip is updated once through *Install from
  repository*; after that Kodi updates it by itself (Kodi 20 and newer only update from the repository an add-on came from).
- **Home Assistant:** CamAlert is now in the HACS default list. Install it with *Settings › Marketplace*: search for
  **CamAlert**. Adding the custom repository is only needed as a fallback.
- **Settings:** the help of *Access token* now says to send the token in the `X-CamAlert-Token` header; `?token=`
  in the address still works in 1.x but is deprecated.
- **Translations (Dutch):** the same word for the same thing everywhere (for example *Camera kiezen*,
  *beginstand*, *zelfondertekend certificaat*, *ontvanger*).

## [1.0.1] - 2026-11-24

### Fixed

- **Home Assistant:** the integration now lists its categories (*Security & safety › Cameras* and *Media &
  entertainment › TV & streaming*), so the HACS check no longer warns about missing categories.
- **Project website:** <https://kevinrossnl.github.io/camalert/> showed "404 Not Found". It now has a small start page
  with the install steps for each player (opkg feed for Enigma2, Kodi repository, HACS custom repository) and links
  to the latest release; no cookies, no tracking, nothing loaded from other sites.

### Changed

- **Enigma2:** the `.ipk` download example in the [install guide](docs/players/enigma2.md#install) points to the
  current release.
- Enigma2 plugin, Kodi add-on and Home Assistant integration are now version 1.0.1; nothing else changed for them.

## [1.0.0] - 2026-11-24

First public release. CamAlert shows your IP cameras on the TV of a **player**: an Enigma2 receiver or a Kodi
device (Kodi 19 or newer), controlled by Home Assistant, MQTT, Frigate, UniFi Protect or its HTTP API.

### Notable for users

- **No default go2rtc server.** A new install has an empty *go2rtc address* and makes no network calls until you
  enter yours; the diagnostics say *go2rtc address not set*. Earlier test builds used `http://192.168.1.10:1984`
  as default: if your go2rtc really runs there and you never changed it, enter it once. A saved address is kept.
- **HTTP API version 1:** actions are sent with `POST` and the access token in the `X-CamAlert-Token` header.
  `GET` requests and `?token=` in the URL still work in 1.x but are deprecated (the answer has a `Deprecation`
  header and the player logs it once); the Home Assistant integration and the YAML package already use `POST`.
- **Local network only by default:** the API only answers callers in private address ranges; `log`, `events` and
  `metrics` never answer the internet without a token. Set an access token if other people use your network.
- Blueprint inputs are frozen for 1.x. If you made automations from a test copy of the blueprints: `receivers` is
  now `players` and the doorbell input `triggers_in` is now `doorbell`; re-save those automations.

### Enigma2 plugin

- Photo window in a corner of the screen (four positions, three sizes) with a fresh picture every 1–2 seconds
  while you keep watching TV; OK = live view, ◀ ▶ = other camera.
- Multi-camera window with 2 to 4 cameras (automatic, below each other, next to each other or 2 x 2).
- Live view full screen that returns to your channel afterwards, notification with a snapshot, mosaic of up to 9
  cameras, camera tour, and a channel list with all your cameras (updated automatically, optional picons).
- Priorities *normal*, *high* (doorbell, always comes through) and *alarm* (can wake the receiver from standby);
  do not disturb, active hours, cooldown per camera, not during a recording, not while a video plays, pause TV
  meanwhile, lower volume during live view, doorbell chime (silent when the receiver is muted).
- Per camera: turn or mirror the picture and choose the refresh interval; substreams for live view (H.265/4K).
- Cameras through a go2rtc server or directly from the cameras; IPv6 addresses supported.
- Settings screen in sections (General, Display, Rules, Triggers, Camera control, Home Assistant, API, Channel
  list, Log and diagnostics) that follows the image's setup level, with HELP on every CamAlert screen.
- *Camera not reachable* tiles instead of a frozen or black picture.
- Event list (with snapshots and Frigate clip replay) and a diagnostics screen; own log `camalert.log` with levels
  and optional remote syslog, passwords and tokens always removed.
- Updates through the receiver's software update (opkg feed) and a daily update check against the GitHub
  releases.

### Kodi add-on

- Add-on `service.camalert` for **Kodi 19 or newer** (LibreELEC, CoreELEC, OSMC, Windows, Linux, Android) with the
  same features, HTTP API, MQTT topics and Home Assistant integration as the Enigma2 plugin: photo window,
  multi-camera window, live view that resumes your film at the same position or returns to the same TV channel,
  notification, mosaic, tour, do not disturb, triggers, camera control, colour keys, event list and diagnostics.
- Settings with levels (basic / standard / advanced), so Kodi's settings level hides the expert settings; title
  sizes that work on every skin.
- CamAlert repository add-on: install it once and Kodi updates CamAlert by itself.
- The default camera password is no longer kept in Kodi's `settings.xml`: a password typed in *Camera password
  (default)* moves into `devices.conf` and the field is emptied (passwords saved by test builds move on the first
  start); **Change camera password (default)** shows whether one is stored and changes or removes it.

### Android TV / Fire TV app (preview, not part of the 1.0.0 release)

- A third player without Kodi for Android TV and Fire TV (Android 7.1 / Fire OS 6 or newer) is in development in
  `players/androidtv/` ([status](docs/players/androidtv.md)). It has the same HTTP API, MQTT topics and Home
  Assistant integration. There is no release APK yet: only unsigned debug builds for testers, until release
  signing is set up (#65).

### Home Assistant integration and blueprints

- Integration set up in the UI (no YAML), installable through HACS as a custom repository; Home Assistant 2025.1 or
  newer. Buttons per camera, a *Camera on screen* sensor, a do-not-disturb switch, a colour-key event entity and
  only the entities your player supports; *Reconfigure* for address, port, HTTPS and token.
- Actions `camalert.show` (one or several cameras), `camalert.mosaic`, `camalert.hide` (also closes the mosaic and
  the tour) and `camalert.ptz`; translated error messages; redacted diagnostics download.
- Ready-made blueprints: doorbell or person, motion when armed or at set times, alarm, remote button (colour keys,
  for example GREEN opens the gate), show a camera, and doorbell on the players plus a notification on an LG webOS
  TV. For the LG TV use *Snapshot URL* for a small picture: the TV refuses pictures over 100 KB.
- A REST-command package for setups without the integration, and a zip of the integration on every release for a
  manual install without HACS. The integration has its own icon.

### Triggers, API and other systems

- MQTT with Home Assistant discovery (no integration needed).
- Frigate events straight from MQTT, without Home Assistant (labels, name mapping, priority, clip replay).
- UniFi Protect events without Home Assistant on the Enigma2 plugin and the Kodi add-on (ring, person, vehicle,
  animal, package, motion) through a local view-only Protect user, with rules per event type and per camera
  (priority, display mode, duration) and a *Log only* display mode. A refused or rate-limited login (HTTP 401/403/429)
  is not retried at every check: the login backs off from 30 s to 15 min (honouring *Retry-After*), the session is
  kept between checks and the diagnostics show the next login attempt.
- Foscam motion and sound alarms; camera control (PTZ) for ONVIF and Foscam cameras from the remote, the API and
  Home Assistant.
- HTTP API for Node-RED, openHAB and scripts: `/camalert/status` reports the platform, API version, capabilities
  and what is on screen; `test=1` marks a request as a test (no chime).
- Prometheus metrics (`/camalert/metrics`) and a Grafana dashboard.

### Security and privacy

- Access token compared in constant time, rate limiting, warning when the API is reachable from outside without a
  token, webhook only into the local network, certificate checks on by default in Home Assistant.
- Camera passwords only in the devices file (readable for root only on Enigma2, for Kodi's user only on Kodi), never
  in settings or logs – on Kodi the default camera password too (#55); logs, diagnostics and the Home Assistant
  diagnostics download are redacted. Where every password and token is stored:
  [docs](docs/integrations/api.md#where-passwords-and-tokens-are-stored).
- Report vulnerabilities privately: see [SECURITY.md](SECURITY.md).

### Translations

- Every player and the Home Assistant integration in English, Dutch, German, French, Italian and Polish, from one
  master catalogue with a shared glossary ([Translating](docs/dev/translating.md)).

[Unreleased]: https://github.com/kevinrossnl/camalert/compare/v1.5.0...HEAD
[1.5.0]: https://github.com/kevinrossnl/camalert/releases/tag/v1.5.0
[1.4.2]: https://github.com/kevinrossnl/camalert/releases/tag/v1.4.2
[1.4.1]: https://github.com/kevinrossnl/camalert/releases/tag/v1.4.1
[1.4.0]: https://github.com/kevinrossnl/camalert/releases/tag/v1.4.0
[1.3.1]: https://github.com/kevinrossnl/camalert/releases/tag/v1.3.1
[1.3.0]: https://github.com/kevinrossnl/camalert/releases/tag/v1.3.0
[1.2.0]: https://github.com/kevinrossnl/camalert/releases/tag/v1.2.0
[1.1.0]: https://github.com/kevinrossnl/camalert/releases/tag/v1.1.0
[1.0.1]: https://github.com/kevinrossnl/camalert/releases/tag/v1.0.1
[1.0.0]: https://github.com/kevinrossnl/camalert/releases/tag/v1.0.0
