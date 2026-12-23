# Features

Everything on this page works the same on an [Enigma2 receiver](../players/enigma2.md), on
[Kodi](../players/kodi.md) and in the [Android TV / Fire TV app](../players/androidtv.md), unless it says otherwise.
The [web player and browser extension](../players/web.md) show the photo window, the multi-camera window, live view,
notifications and the mosaic, with Do not disturb, the chime and several go2rtc servers; they have no extra windows
with an id, rules such as active hours, colour keys, camera control or tour. Every setting is listed in
[settings](settings.md).

## Priorities

| Priority | Use for | On the player |
|---|---|---|
| `normal` | motion around the house | follows the rules below: do not disturb, active hours, cooldown, not while playing |
| `high` | doorbell, person at the door | always (never in standby); *Do not disturb blocks* can block it too |
| `alarm` | alarm goes off | always; wakes the player from standby (Enigma2) or switches the screen on (Kodi, HDMI-CEC) with *Wake up on alarm* |

## Do not disturb and other rules

*Do not disturb* (setting, API `POST /camalert/dnd`, MQTT `camalert/<id>/dnd/set`, switch in Home Assistant) blocks
requests with priority `normal`. *Do not disturb blocks* can also block `high` (doorbell); `alarm` always comes
through. Ignored requests are still listed in the event list, with the reason.

- *Only between certain times* (*From* / *Until*): normal requests outside these hours are ignored.
- *Cooldown per camera* (`*=30` or `front_door=60`): the same camera is not shown again within that time; a camera
  that is still on screen is extended instead.
- *Not while playing*: off / while a recording or video plays / while anything plays (Enigma2: except a camera
  channel). Enigma2 also has *Not during a recording*.

## Multi-camera window

A request with 2–4 cameras (`cam=front_door,garden`, or a list in `camalert.show`) shows them together in one
**multi-camera window**, so the TV stays visible. *Multi-camera window layout*: automatic (2–3 below each other, 4 as
2 x 2), below each other, next to each other or 2 x 2. More than 4 cameras, or `/camalert/mosaic`, opens the
full-screen [mosaic](mosaic.md).

## Several windows

A request with its own window id (`id` in the API and MQTT, `window_id` in `camalert.show`) opens an extra photo
window next to the normal one, for example the garden next to the front door; `hide` with that id closes only that
window. *Windows at the same time* (1–3, default 2) limits the number; with 1 every request uses the one window, as
before. Details: [HTTP API › several windows](../integrations/api.md#several-windows).

## Video in the photo window (Kodi)

When Kodi plays nothing, its photo window can play the camera's live stream as smooth video instead of a picture
every second; *Video in the photo window* can also pause a film or live TV for the window and play on afterwards.
See [Kodi › what you see](../players/kodi.md#what-you-see).

## Spoken announcement

`camalert.show` with `announce` makes Home Assistant speak a text after the chime, for example "Someone is at the
door"; the setting *Spoken announcement* decides for which priorities (default: doorbell and alarm). See
[Home Assistant](../integrations/home-assistant.md#what-you-get-per-player).

## Who / what in the title

`label` (API, MQTT JSON, `camalert.show`, blueprints) is shown before the camera name: "Person · Front door".
Frigate events use the sub label (a recognised face or plate) or the object label; Foscam alarms show "Motion".

## Camera names

*Camera names* (OK on the row): give a camera its own name (`front_door` → "Front door (street)"). Without one,
CamAlert makes a name from the go2rtc name ("front_door" → "Front door"). The name is used everywhere: channel list,
photo window, mosaic, tour and Home Assistant.

## Privacy masks and guest mode

**Privacy masks** (setting *Privacy masks*, #11) put black boxes over parts of a camera picture, for example a
neighbour's window or garden, on every CamAlert screen of that camera: the photo window, the multi-camera window,
notifications, the mosaic, the tour, the still picture while live view opens, live video, and Kodi's video in the
window. A box is given in fractions of the picture (0 = left / top, 1 = right / bottom) as `x1,y1,x2,y2`, several
boxes with `+`, several cameras with `|`:

    garden=0,0,0.3,0.5+0.7,0,1,0.4|front_door=0.6,0.6,1,1

The boxes are drawn on screen over the picture as CamAlert shows it (after turning or mirroring); the picture files
themselves are not changed. Live video gets its boxes from the size of the camera's last picture (16:9 until there
was one); while a live view opens, the first fraction of a second of video can show before the boxes are in place
on Kodi. Pictures that do not pass through CamAlert are **not** masked: Home Assistant camera entities, phone
notifications and go2rtc's own pages. Use the masks of your camera or NVR for those.

**Guest mode** (setting *Guest mode*, also the **Guest mode** switch in Home Assistant and `guest_mode` in the API)
hides the cameras in *Guest mode cameras* (empty = all cameras): requests for them are ignored with the reason
*Guest mode* - also alarm - and the mosaic and tour leave them out. The cameras stay in the player's own camera lists
and in Home Assistant.

## Turning and mirroring the image

*Turn or mirror image* (OK on the row): per camera *mirror*, *upside down (flip)* or *turned 180 degrees*. It is
applied to the snapshots in the photo window, the multi-camera window, the mosaic and the tour (Enigma2 needs
python3-pillow). Live view is never turned by the player: turn the stream itself in go2rtc, which then also fixes it
for every other viewer:

```yaml
streams:
  garden: ffmpeg:rtsp://user:password@192.168.1.20/stream1#video=h264#raw=-vf transpose=2,transpose=2
```

(`#raw=-vf hflip` mirrors, `vflip` flips; this costs CPU on the go2rtc host because the video is re-encoded.)

## Refresh interval

*Refresh interval* (OK on the row): per camera how often the snapshot is fetched (default as fast as possible, about
every 0.2–0.3 s). Useful for slow cameras or a weak network; used by the photo window, the multi-camera window, the
mosaic and the tour. A camera that does not answer twice in a row shows *Camera not reachable* in its tile.

## Cameras during radio

Enigma2 only. *Cameras during radio* (settings › Display) shows your cameras instead of the radio picture while a
radio station plays, from satellite, cable or the internet:

- **All at once**: up to 9 cameras next to each other; one camera fills the screen.
- **One after the other**: full screen, each camera for the time of *Tour: seconds per camera*.

*Cameras for the radio* (OK on the row) chooses the cameras; empty = the default camera. Channel info, volume and menus
appear on top and every key does what it always does. The cameras go when you switch to a TV channel or to standby;
doorbell and alarm windows come on top. When a station sends radio text (artist, title), it stays readable below the
cameras. You see pictures, not video: about every 2 seconds, or less often with the
*Refresh interval* of a camera. The radio sound is never interrupted.

Many internet radio stations are marked as TV in channel lists. CamAlert then recognises them after about 3 seconds
without video, when you started them from the radio list.

## Colour keys to Home Assistant

While a camera is on screen (photo window, multi-camera window, live view, mosaic, tour) the colour keys send an
event to Home Assistant (via the integration's webhook and, with MQTT, `camalert/<id>/button`). In the photo window
and live view the key is used for this only; in the mosaic and tour the screen keeps its own function too (GREEN =
live view in the tour). The *Camera control (PTZ) key* (default BLUE) is not sent for cameras that have PTZ: it
switches camera control on. Turn the whole feature off with *Colour keys to Home Assistant*. Example:
[remote keys › colour keys](keys.md#colour-keys-to-home-assistant).

## Doorbell chime

*Doorbell chime*: off / for high and alarm requests / for every request. Enigma2 plays its own ding-dong next to the
TV sound ([details](../players/enigma2.md#doorbell-chime)); Kodi follows Kodi's volume. On both, a muted player
plays no chime, and a test request (`test=1`, see the [API](../integrations/api.md)) never does.

## Event list and diagnostics

The **event list** shows the last 20 requests with time, camera, who/what, source (API, Home Assistant, MQTT,
Frigate, Foscam), priority, what CamAlert did and why, and a small snapshot. OK shows that camera again.
**Diagnostics** checks go2rtc, a snapshot of every camera, the API port, MQTT, the last API call (and whether it came
from Home Assistant), the devices file and do not disturb, and shows the end of the log. Where to find them:
[Enigma2](../players/enigma2.md#what-you-see), [Kodi](../players/kodi.md#settings).

## Report a problem

Every player has **Report a problem** (Enigma2 and Kodi: CamAlert menu; Android TV: settings; web player: the
**⚙** panel): a summary and a QR code that opens a pre-filled GitHub issue, and the full report without passwords
or tokens to paste into it. Home Assistant has a **Problem report** button per player. See
[troubleshooting](troubleshooting.md).

## Updates

- **Enigma2:** with the CamAlert opkg feed every release comes through the software update of the Enigma2 receiver
  ([Enigma2 › updates](../players/enigma2.md#updates)).
- **Kodi:** installed from the CamAlert repository, Kodi updates CamAlert by itself ([Kodi › updates](../players/kodi.md#updates)).
- **Android TV / Fire TV:** the APK of the new release with `adb install -r` ([Android TV › install](../players/androidtv.md#install-sideload-with-adb)).
- **Enigma2, Kodi and Android TV** also install a new release from the **Install** button of the update entity in Home Assistant, unless
  *Allow updates from Home Assistant* is off ([details](../integrations/home-assistant.md#what-you-get-per-player)).
- **Web player:** comes with the Home Assistant integration and is updated with it. **Browser extension:** a new
  zip from the release (Load unpacked again).

## Logging

CamAlert writes its own log `camalert.log` (2 x 1 MB). *Log level*: off / errors only / normal (every request with
source, decision and reason) / verbose. Passwords, tokens and `user:password@` in addresses are always removed.
*Remote syslog*: `host:port` to also send it via UDP (RFC 5424, facility local0), e.g. to Grafana Alloy / Loki or
rsyslog ([monitoring](../integrations/monitoring.md)). Read it on the TV (diagnostics), via `/camalert/log`, or with
*Download diagnostics* in Home Assistant.

## Frigate and Foscam without Home Assistant

See [Frigate](../integrations/frigate.md) and [camera control and Foscam alarms](devices.md).
