# Settings

Every setting of CamAlert, from the one settings schema of all players (`core/camalert_core/schema.py`). The labels
are the English ones; on the player they appear in your menu language. *Players* says which players have a setting
(**all** = Enigma2, Kodi and Android TV); a player with its own default is named next to the default. The
[web player and browser extension](../players/web.md) keep only a few of them in the browser (go2rtc address, *More
go2rtc servers*, default camera, camera names, *Keep cameras ready*, duration, window position and size, text size,
*Doorbell and alarm marking*, chime, Do not disturb and language).

## How the settings screens are organised

- **Enigma2:** the first screen holds the **basic** settings (go2rtc address, default camera, display mode,
  duration, window, active hours, Do not disturb). Below them is one line per section (Display, Rules, Triggers,
  Home Assistant ...) that says what is on there, or how many settings differ from the default; **OK** opens it.
  In a section, **GREEN** goes back (Save on the first screen keeps everything, Cancel there undoes everything) and
  **RED** undoes the changes of that section. **Expert** settings show after **BLUE** (*More settings*) on the
  first screen or in a section, or via MENU; Save on the first screen keeps that choice, Cancel undoes it. The Test
  (*Save and show the default camera*) is in MENU.
- **Kodi:** one tab per section; **advanced** and **expert** follow the level button of Kodi's settings dialog.
- **Android TV:** one screen per section, each with a line saying what is on there; *Show expert settings* on the
  first screen.
- **On every player** a setting that only matters while another one is on is hidden otherwise: the fields of
  Frigate, Foscam, UniFi Protect and MQTT appear once they are turned on, the active hours once *Only between
  certain times* is on, the window settings only for the photo window, the go2rtc fields only with go2rtc. The rules
  are the same everywhere (`core/camalert_core/settingsui.py`).

How the settings look: [Enigma2 receiver](../players/enigma2.md#settings), [Kodi](../players/kodi.md#settings),
[Android TV](../players/androidtv.md#settings).

<!-- BEGIN generated: settings (tools/docs.py) -->
### General

| Setting | Default | Values | Level | Players | What it does |
|---|---|---|---|---|---|
| Enable CamAlert | Yes |  | basic | all | Turn the HTTP API and the camera display on or off. |
| Cameras via | `go2rtc` | `go2rtc` / `direct` | basic | all | go2rtc is recommended. Without go2rtc, list your cameras in the camera file |
| go2rtc address | – |  | basic | all | Address of your go2rtc server, e.g. http://192.168.1.10:1984 |
| More go2rtc servers | – |  | advanced | all | Other go2rtc servers, separated by commas, each with an optional prefix: garden=http://192.168.1.20:1984. Their cameras are called garden.<name>; without a prefix they keep their names (s2.<name> if the main server has the same name). |
| go2rtc RTSP port | `8554` | 1–65535 | expert | all | Enigma2: Usually 8554. Used for live view and the camera list. Kodi, Android TV: Usually 8554. Used for live view in the RTSP format. |
| Default camera | – |  | basic | all | Press OK to choose from the cameras in go2rtc. |
| Check certificates | Yes |  | expert | all | Turn off for a self-signed certificate (only in your own network). |
| Mosaic cameras | – |  | advanced | all | Press OK to choose up to 9 cameras for the mosaic. Empty = all. |
| Camera names | – |  | advanced | all | Press OK to give a camera its own name (empty = automatic). |
| Live view substreams | – |  | expert | all | For cameras the receiver cannot play (H.265/4K): front_door=front_door_sub uses that go2rtc stream for live view. |
| Language | `system` | `system` / `en` / `nl` / `de` / `fr` / `it` / `pl` | advanced | all | Language of the CamAlert texts on this device. System language: the language of the device itself. |
| Camera file (direct mode) | – |  | expert | Kodi | Empty = cameras.conf in the add-on data folder. One camera per line: name \| rtsp-url \| snapshot-url |

### Display

| Setting | Default | Values | Level | Players | What it does |
|---|---|---|---|---|---|
| Display mode | `photo` | `photo` / `live` / `notify` | basic | all | Photo window keeps watching TV; live switches the channel to the camera. |
| Duration (seconds) | `30` s | 5–300, step 5 | basic | all | How long the camera stays on screen. |
| Window position | `top_right` | `top_right` / `top_left` / `bottom_right` / `bottom_left` | basic | all |  |
| Window size | `medium` | `small` / `medium` / `large` | basic | all |  |
| Return to what was playing | Yes |  | advanced | Enigma2, Kodi | Switch back to what you were watching when the time is up. |
| Video in the photo window | `idle` | `off` / `idle` / `pause` | advanced | Kodi | Smooth video instead of photos. When nothing plays: only while Kodi plays nothing. Also pause what plays: a film or live TV stops for the window and plays on from where it was afterwards. |
| Pause what is playing meanwhile | No |  | advanced | Enigma2, Kodi | Pauses the channel (timeshift) while the camera is shown. Needs a hard disk or USB stick for timeshift. |
| Volume during live view (%) | `100`% (Android TV: `0`) | 0–100, step 10 | advanced | all | Percentage of the current volume while the camera is shown. 100 = unchanged. |
| Remote control in photo window | Yes |  | advanced | all | OK = live, LEFT/RIGHT = other camera, EXIT = close. Any other key closes it too. |
| Tour: seconds per camera | `8` s | 3–60 | advanced | all |  |
| Cameras during radio | `off` | `off` / `grid` / `single` | advanced | Enigma2 | Shows your cameras instead of the radio picture while a radio station plays. One after the other: as long as the tour shows a camera. |
| Cameras for the radio | – |  | advanced | Enigma2 | Press OK to choose up to 9 cameras for the radio. Empty = the default camera. |
| Turn or mirror image | – |  | advanced | all | Press OK to turn a camera that hangs upside down (needs python3-pillow). |
| Pictures from UniFi Protect | Yes |  | advanced | all | UniFi cameras get their pictures from the UniFi Protect console in the devices file: faster than go2rtc. |
| Keep cameras ready | – |  | advanced | all | Only while this player is on: keeps the MJPEG stream of these cameras open so the photo window shows them at once, e.g. front_door=front_door_jpeg. Empty = off. |
| Privacy masks | – |  | advanced | all | Black boxes over parts of a camera picture, on every CamAlert screen and over live video: camera=x1,y1,x2,y2 in 0..1 of the picture, several boxes with +, several cameras with \|, e.g. garden=0,0,0.3,0.5. Not applied to pictures outside CamAlert. |
| Refresh interval | – |  | advanced | all | Press OK to fetch a camera's photos less often (seconds), e.g. for a slow camera. |
| Windows at the same time | `2` | 1–3 | advanced | all | Photo windows with their own id (window_id in Home Assistant) appear next to each other, up to this number. 1 = one window that every request replaces. Each window fetches its own pictures. |
| Multi-camera window layout | `auto` | `auto` / `vertical` / `horizontal` / `grid` | advanced | all | A request with 2-4 cameras shows them together in one multi-camera window. |
| Title size | `normal` | `small` / `normal` / `large` | advanced | all |  |
| Text size | `normal` | `normal` / `large` / `xlarge` | advanced | all | All CamAlert texts: window titles, key hints, camera control, tour, mosaic and lists. |
| Doorbell and alarm marking | `steady` | `off` / `steady` / `flash` | advanced | all | Priority high: orange frame and the word Doorbell. Alarm: red-orange frame and the word ALARM. Flashing: once per second. |
| Doorbell chime | `off` | `off` / `high` / `all` | advanced | all | Plays a short ding-dong for requests with priority high or alarm (doorbell). |
| Spoken announcement | `high` | `off` / `high` / `all` | advanced | all | Plays the text Home Assistant sends with a request (for example "Someone is at the door"), for doorbell and alarm (high) or all requests. Never for a test. |
| Picons for the camera channels | No |  | advanced | Enigma2 | Makes a simple picon (camera + name) for every camera channel; existing picons are never replaced. |
| Live stream format | `mp4` | `mp4` / `hls` / `rtsp` | expert | Kodi, Android TV | MP4 over HTTP works with every go2rtc set-up; RTSP needs go2rtc's RTSP port; HLS is the most robust but lags a few seconds. |

### Rules

| Setting | Default | Values | Level | Players | What it does |
|---|---|---|---|---|---|
| Not during a recording | No |  | advanced | Enigma2 | Ignore normal requests while the receiver is recording. |
| Only between certain times | No |  | basic | all | Ignore normal requests outside the chosen times. High and alarm always come through. |
| From | `07:00` |  | basic | all |  |
| Until | `23:00` |  | basic | all | May pass midnight, e.g. 07:00 to 23:00. |
| Wake up on alarm | No |  | advanced | all | Requests with priority 'alarm' switch the receiver (and TV via HDMI-CEC) on. |
| Do not disturb | No |  | basic | all | Ignores requests with normal priority (with 'Do not disturb blocks' also high). Alarm always comes through. Also via the API, MQTT and Home Assistant. |
| Guest mode | No |  | advanced | all | Hides the guest mode cameras: no windows for them and not in the mosaic or the tour. Also via the API and Home Assistant. |
| Guest mode cameras | – |  | advanced | all | The cameras guest mode hides, e.g. garden\|living_room. Empty = all cameras. |
| Do not disturb blocks | `normal` | `normal` / `high` | advanced | all |  |
| Cooldown per camera | – |  | expert | all | Seconds before the same camera is shown again, e.g. *=30\|garden=120 (* = all cameras). Alarm always. |
| Not while playing | `off` | `off` / `video` / `all` | advanced | all | Ignore normal requests while a video or recording plays (video) or while anything plays (all). High and alarm always come through. |

### Triggers

| Setting | Default | Values | Level | Players | What it does |
|---|---|---|---|---|---|
| Frigate events | No |  | advanced | all | Shows the camera when Frigate detects something (via MQTT, without Home Assistant). |
| Frigate MQTT prefix | `frigate` |  | expert | all | Usually 'frigate'. |
| Frigate objects | `person` |  | advanced | all | Comma separated, e.g. person,car. Empty = all objects. |
| Frigate camera names | – |  | advanced | all | Only if the names differ from go2rtc: frigate=go2rtc\|other=other_stream |
| Frigate priority | `normal` | `normal` / `high` / `alarm` | advanced | all |  |
| Foscam motion and sound alarms | No |  | advanced | all | Asks the Foscam cameras in the camera file for motion and sound alarms. |
| Foscam priority | `normal` | `normal` / `high` / `alarm` | advanced | all |  |
| Frigate address (for clips) | – |  | expert | all | Optional, e.g. http://192.168.1.10:5000 - lets you play the clip of an event from the event list. |
| Display mode | `photo` | `photo` / `live` / `notify` | advanced | all |  |
| Duration (seconds) | `30` s | 5–300, step 5 | advanced | all |  |
| Check every (seconds) | `2` s | 1–60 | expert | all |  |
| Display mode | `photo` | `photo` / `live` / `notify` | advanced | all |  |
| Duration (seconds) | `30` s | 5–300, step 5 | advanced | all |  |
| UniFi Protect events | No |  | advanced | all | Asks the UniFi Protect consoles in the camera file for events (doorbell, person, vehicle, ...). |
| UniFi Protect event types | `ring,person` |  | advanced | all | Comma separated: ring, person, vehicle, animal, package, motion. |
| UniFi Protect camera names | – |  | advanced | all | Only if the names differ from go2rtc: protect=go2rtc\|other=other_stream |
| UniFi Protect priority | `normal` | `normal` / `high` / `alarm` | advanced | all | A doorbell ring always gets at least the priority High. |
| Display mode | `photo` | `photo` / `live` / `notify` / `log` | advanced | all |  |
| Duration (seconds) | `30` s | 5–300, step 5 | advanced | all |  |
| Check every (seconds) | `5` s | 2–60 | expert | all |  |
| Per event type | – |  | expert | all | Optional: type=priority/mode/camera, e.g. ring=alarm/live\|motion=normal/log |
| Per camera | – |  | expert | all | Optional, wins over the event type: camera=priority/mode/seconds, e.g. front_door=high/photo/30\|driveway=normal/log |

### Camera control

| Setting | Default | Values | Level | Players | What it does |
|---|---|---|---|---|---|
| Camera control (PTZ) key | `blue` | `blue` / `yellow` / `red` / `green` / `off` | advanced | all | For cameras with PTZ in the camera file: this key switches PTZ mode on (arrows, CH+/CH-, OK = home). |
| Colour keys to Home Assistant | Yes |  | advanced | all | While a camera is on screen the colour keys send an event to Home Assistant (e.g. open the gate). |
| Camera user (default) | – |  | advanced | Kodi | Used when devices.conf has no user or password for a camera. |
| Camera password (default) | – |  | advanced | Kodi | Used when devices.conf has no user or password for a camera. |

### Home Assistant / MQTT

| Setting | Default | Values | Level | Players | What it does |
|---|---|---|---|---|---|
| MQTT (Home Assistant without YAML) | No |  | advanced | all | Connects to your MQTT broker; with discovery the receiver appears in Home Assistant automatically. |
| MQTT broker address | – |  | advanced | all | IP address or name of the MQTT broker, e.g. 192.168.1.10 |
| MQTT port | `1883` | 1–65535 | advanced | all | Usually 1883. |
| MQTT user | – |  | advanced | all |  |
| MQTT password | – |  | advanced | all |  |
| Home Assistant discovery | Yes |  | advanced | all | Creates a device with a button per camera in Home Assistant. |
| Name in Home Assistant | – |  | advanced | all | Empty = CamAlert + the receiver's host name. |

### API

| Setting | Default | Values | Level | Players | What it does |
|---|---|---|---|---|---|
| Use HTTPS for the API | No |  | expert | all | Uses a self-signed certificate; callers must turn off certificate checking. |
| HTTP port | `8099` | 1024–65535 | expert | all | Port of the CamAlert API on this receiver (default 8099). |
| Allowed callers | `lan` | `lan` / `any` | advanced | all | 'Local network only' is recommended. |
| Access token (optional) | – |  | advanced | all | If set, callers must send it in the X-CamAlert-Token header; ?token=... in the address still works but is deprecated. |

### Channel list (Enigma2)

| Setting | Default | Values | Level | Players | What it does |
|---|---|---|---|---|---|
| Camera list name | `Cameras` |  | advanced | Enigma2 | Name of the channel list created with the yellow button. |
| Update camera list automatically | Yes |  | advanced | Enigma2 | Checks every 30 minutes for new or removed cameras and updates the channel list. |
| Camera list position | `keep` | `keep` / `bottom` / `top` | expert | Enigma2 | Where the camera list appears among your channel lists. |

### Log and diagnostics

| Setting | Default | Values | Level | Players | What it does |
|---|---|---|---|---|---|
| Log level | `normal` | `off` / `errors` / `normal` / `verbose` | advanced | all | camalert.log in /home/root/logs (or /tmp). Passwords and tokens are never logged. |
| Remote syslog (host:port) | – |  | expert | all | Optional: also send the log via UDP (RFC 5424), e.g. to Loki/Alloy. |
| Event snapshots folder | `/tmp/camalert_events` |  | expert | Enigma2 | Small photos of the last 20 events (default /tmp/camalert_events). |
| Allow updates from Home Assistant | Yes |  | advanced | all | Home Assistant can install a new CamAlert release on this player (only the official release, only a newer version, checked with its checksum). |
| Check for updates | Yes |  | advanced | Enigma2 | Looks once a day on GitHub for a new version and shows a message. |
<!-- END generated: settings -->
