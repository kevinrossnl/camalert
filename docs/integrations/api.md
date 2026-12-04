# HTTP API

CamAlert listens on port **8099** (configurable) on every player (Enigma2 receiver, Kodi and Android TV); all answer
exactly the same (one implementation in `core/camalert_core/api.py`, ported to Kotlin for Android TV and checked
against it by the contract tests). Answers are JSON (`metrics`: Prometheus text). The
[web player and browser extension](../players/web.md) have no port of their own: Home Assistant sends them the same
requests over its WebSocket and they answer the same way (`core/api.js`), with fewer capabilities (see below).

**API version 1:**
- Actions (they change something) use **`POST`**: `show`, `mosaic`, `tour`, `hide`, `dnd` with `on`, `ptz`,
  `settings`, `setup`, `update`, `webhook`, `settings_import`, `settings_undo`. Parameters as a JSON object body, a
  form body or in the query string.
- Reads use **`GET`**: `status`, `cameras`, `dnd` (state), `settings` (state), `events`, `log`, `metrics`,
  `report`, `settings_export`.
- `GET` for an action still works for now, but is **deprecated**: the answer has the header `Deprecation: true`
  and the player logs it once per caller. The settings file routes (`settings_export`, `settings_import`,
  `settings_undo`) only answer their own method (`405` with an `Allow` header otherwise).
- The access token goes in the header **`X-CamAlert-Token`**. `?token=` in the URL still works but is deprecated
  (logged once, always removed from logs).

| Request | What it does |
|---|---|
| `POST /camalert/show` | Show the default camera with the default settings |
| `POST /camalert/show` `{"cam": "garden", "sec": 20, "mode": "live", "priority": "high"}` | Show a specific camera; every parameter is optional |
| `POST /camalert/show` `{"cam": "front_door,garden"}` | 2–4 cameras together in one multi-camera window (TV stays visible); more than 4 = mosaic |
| `POST /camalert/tour` `{"cam": "front_door,garden", "interval": 8}` | Full-screen camera tour (◀ ▶ = previous/next, OK = hold, GREEN/PLAY = live, EXIT/BACK) |
| `POST /camalert/mosaic` `{"cam": "front_door,garden", "sec": 60}` | Full-screen photo mosaic (up to 9 cameras; without `cam` the *Mosaic cameras* setting) |
| `POST /camalert/hide` | Close the photo window, multi-camera window, mosaic and tour / return from live view now |
| `POST /camalert/show` `{"cam": "garden", "id": "garden"}` | Open an extra photo window with its own id next to the normal one (see *Several windows* below) |
| `POST /camalert/hide` `{"id": "garden"}` | Close only the window with that id |
| `POST /camalert/dnd` `{"on": 1}` / `{"on": 0}` | Do not disturb on/off; `GET /camalert/dnd` only reports the state |
| `POST /camalert/ptz` `{"cam": "garden", "move": "left"}` | Move a PTZ camera (`up`, `down`, `left`, `right`, `zoom_in`, `zoom_out`, `home`, `stop`); see [camera control](../user/devices.md) |
| `POST /camalert/settings` `{"position": "top_left", "size": "small"}` | Window position (`top_right`, `top_left`, `bottom_right`, `bottom_left`) and/or size (`small`, `medium`, `large`) of the photo window; saved on the player and used by the next window. `GET /camalert/settings` only reports them (capability `settings`). `{"guest_mode": true}` switches guest mode (#11, capability `guest`): the player then ignores requests for its guest cameras and leaves them out of the mosaic and tour; `/camalert/status` reports `guest_mode` |
| `POST /camalert/update` `{"version": "1.4.0"}` | Installs that CamAlert release on the player (capability `update`, #126), as the **Install** button of the Home Assistant update entity does. The player downloads only from CamAlert's own GitHub release (a fixed address), only a version newer than its own (`400` `not newer than the installed version`; not `X.Y.Z`: `400` `invalid version`), and only a file listed with the right checksum in the release's `SHA256SUMS`. It answers at once; `/camalert/status` reports `update_state` (`idle`, `downloading`, `installing`, `waiting`, `failed`), `update_version` and `update_error`. `403` `updates from Home Assistant are off` when the setting *Allow updates from Home Assistant* is off; `409` `update in progress` while one runs. Enigma2 installs in standby without a (coming) recording, Kodi when nothing plays, Android TV opens the system installer (confirm on the TV) |
| `POST /camalert/setup` `{"server": "http://192.168.1.10:1984", "camera": "front_door"}` | Sets the go2rtc address (and optionally the default camera) of the player, as Home Assistant does after adding it (capability `setup`). A player that was **never set up** (no go2rtc address, not *without go2rtc*, first-start wizard not finished) takes any http(s) address; a player that **is set up** only an address in the local network (the same rule as the webhook), otherwise `409` `{"result": false, "error": "already set up"}`. An invalid address is always `400`. The token and *Allowed callers* apply as for every action; the player shows *Settings received from Home Assistant* |
| `POST /camalert/webhook` `{"url": "...", "secret": "<64 hex>"}` | Where to post remote control colour keys (set automatically by the Home Assistant integration; empty `url` removes it). Must point into the local network. With `secret` (32–128 hex characters, capability `signed_buttons`, #82) every key press is signed (see below); the answer says `"signed": true` and the status `"button_signing": true` |
| `GET /camalert/status` | What is on screen (`screen`: `none`, `photo`, `strip`, `notification`, `live`, `mosaic` or `tour`; `window` / `live`: the camera), do-not-disturb state, version, `platform` (`enigma2`, `kodi`, `androidtv` or `browser`), `api_version`, `capabilities`, `min_ha_version`, `mqtt`, `position`, `size`, `configured` (`false` while the player was never set up) |
| `GET /camalert/cameras` | List of cameras (name, title, has snapshot) |
| `GET /camalert/events` | The last 20 requests: time, camera, label, source, priority, what CamAlert did and why |
| `GET /camalert/metrics` | Prometheus metrics (see [monitoring](monitoring.md)) |
| `GET /camalert/log?lines=200` | The end of `camalert.log` (passwords and tokens are always removed) |
| `GET /camalert/settings_export` | The settings file of the player (#147, capability `settings_file`): the same `camalert-settings.json` as **Export settings** in the player's menu (see [Settings file](#settings-file) below), with the header `Content-Disposition: attachment; filename="camalert-settings.json"`. Without passwords and the access token; `?secrets=1` adds them, only on a player that has an access token (`403` `secrets need an access token` otherwise) |
| `POST /camalert/settings_import` | Imports a settings file (the request body, `Content-Type: application/json`) like **Import settings** in the menu: the current settings are backed up first, then the file is applied. Answers what changed (see below); `400` `not a settings file`, `409` `made by a newer CamAlert` (nothing changed) |
| `POST /camalert/settings_undo` | Back to the settings from before the last import, like **Undo the last import** in the menu; `409` `no backup` when there is none |
| `GET /camalert/report` | The problem report (#132, capability `report`): `report` with the version, platform, player versions, status, the settings (passwords, tokens and secrets removed, addresses with their user and password removed) and the last 100 log lines, and `issue_url`, the pre-filled GitHub issue that the players show as a QR code |

Parameters: `cam` (go2rtc stream name, or several separated by commas; only letters, digits, `_`, `.`, `-`),
`sec` (5–300; `0` = until `hide` or a new `show`, at most 600 s, capability `hold`, #81), `mode` (`photo`, `live`, `notify`, `strip` = multi-camera window), `label` (optional
who/what shown before the camera name in the title, e.g. `Person`), `say` and `say_url` (optional spoken
announcement, capability `speak`, #89: `say` is the text, at most 300 characters; `say_url` a WAV file in the local
network, an IP address or a `.local` name, that the player plays next to the TV sound; the answer then has
`"spoken": true/false`; the player setting `speak` = off / high / all decides, never for a test), `priority` (`normal` follows the player's
active hours and rules, `high` always, `alarm` always and may wake the player / screen), `test` (`1` on any
request: a test, e.g. of the [end-to-end runner](../dev/e2e.md): never plays the doorbell chime and is shown with
the source *Test request* in the event list; Home Assistant automations can skip such events).

Errors: `400` `{"result": false, "error": "invalid camera name"}` (also invalid `mode`, `priority`, `on`, `test`, `position`, `size`, `secrets`, PTZ
move or webhook url), `403` forbidden (address or token), `404` unknown action, `405` other HTTP methods,
`429` too many requests (30 per 10 s per caller), `500` internal error. A disabled CamAlert answers
`{"result": false, "error": "disabled"}`.

Answer of `show`: `{"result": true, "action": "show", "cam": "garden"}`. `action` is

- `show` – shown now,
- `wake` – priority alarm: the player is being woken up, the camera follows a few seconds later,
- `extend` – was already on screen, the time is extended,
- `ignore` – not shown: the player is in standby, you are already watching that camera, or a rule blocked it (do not disturb, active hours, recording, playing a recording or video). `/camalert/events` and `camalert.log` say which one,
- `error` – no valid go2rtc address configured.

Calling `show` again while the camera is on screen extends the time, so repeated motion events keep it open.

## Capabilities per player

`GET /camalert/status` lists `capabilities`; Home Assistant only offers what a player reports.

| Player | Capabilities |
|---|---|
| Enigma2, Kodi, Android TV (1.5) | the list of 1.4 and `settings_file` (#147) |
| Enigma2, Kodi, Android TV (1.4) | `cameras`, `dnd`, `events`, `guest`, `header_token`, `hide`, `hold`, `log`, `metrics`, `mosaic`, `post`, `ptz`, `report`, `screen`, `settings`, `setup`, `show`, `signed_buttons`, `speak`, `status`, `strip`, `test`, `tour`, `update`, `webhook`, `windows` |
| Web player, browser extension | `cameras`, `dnd`, `events`, `hide`, `hold`, `log`, `mosaic`, `screen`, `settings`, `setup`, `show`, `status`, `test`: no camera control, tour, colour keys (webhook), updates, problem report (`report`) or extra windows (`windows`) |

Older players report fewer; a player that reports no `capabilities` at all (an old version) is treated as having everything.

## HTTPS

Turn on **Use HTTPS for the API** in the settings. CamAlert then creates a self-signed certificate (Enigma2: `/etc/enigma2/camalert.crt`, Kodi: in the add-on data folder; valid 10 years) and answers on `https://<player>:8099/...`. Callers must accept that certificate: `curl -k`; in the Home Assistant integration turn off *Check certificates* (the REST command package already accepts it; set `https: true` in the action data).

If your go2rtc address starts with `https://` (for example behind a reverse proxy) and uses a self-signed certificate, turn off **Check certificates**.

## Security

- By default (*Allowed callers: local network only*) only these addresses are accepted: 10.0.0.0/8,
  172.16.0.0/12, 192.168.0.0/16, 100.64.0.0/10 (CGNAT, also used by Tailscale), loopback (127.0.0.0/8, ::1),
  link-local (169.254.0.0/16, fe80::/10) and IPv6 unique local addresses (fc00::/7). Everything else is refused,
  including the documentation ranges (192.0.2.0/24, 198.51.100.0/24, 203.0.113.0/24, 2001:db8::/32).
- Set an **access token** in the settings if other people use your network; send it in the `X-CamAlert-Token`
  header. Tokens are compared in constant time.
- `log`, `report`, `events`, `metrics` and the settings file routes (`settings_export`, `settings_import`,
  `settings_undo`) never answer callers outside the local network unless a token is set (even with
  *Allowed callers: any address*).
- `settings_export` gives passwords and the access token only when asked (`secrets=1`) **and** only on a player
  with an access token: a player that anyone in the network may call never hands out its passwords. An import can
  change every setting, the token and *Allowed callers* included: set a token if other people use your network.
- CamAlert only fetches pictures and streams of the configured cameras (go2rtc server or camera file): requests
  name a camera, never a URL. The webhook must point into the local network: the caller's address, an address
  from the list above, a local host name (no dots, or ending in `.local`, `.lan`, `.home`, `.home.arpa`,
  `.internal`), or a host name that resolves **only** to such addresses (for example a split-DNS name of Home
  Assistant). The name is resolved when the webhook is set and again before every post; if it resolves to any
  other address, the request is refused (400) or the post is skipped.
- Colour keys can start actions such as opening a gate, so they are **signed** (#82). The Home Assistant integration
  gives the player a fresh random secret with the webhook every time it starts. Every key press then carries `ts`
  (Unix time), a one-time `nonce` (32 hex) and `sig` = HMAC-SHA256(secret, `receiver|camera|button|ts|nonce`), in
  hex. The integration accepts a press only with the right signature, at most 60 seconds old and with a nonce it has
  not seen; anything else on the network cannot fake or replay a key press. The secret is sent once, in the
  `/camalert/webhook` request: use HTTPS or a token if you do not trust your network. MQTT button payloads are
  not signed (the broker has its own login). A player without `signed_buttons` still works, its key presses are
  marked `verified: false`.
- Never forward port 8099 to the internet.

### Where passwords and tokens are stored

| Secret | Enigma2 | Kodi | Android TV | Home Assistant |
|---|---|---|---|---|
| API access token | `/etc/enigma2/settings` | `settings.xml` in the add-on data folder | app settings (private app storage) | the integration's config entry (`.storage/core.config_entries`) |
| MQTT password | `/etc/enigma2/settings` | `settings.xml` in the add-on data folder | app settings (private app storage) | – |
| Camera logins (PTZ, Foscam, UniFi Protect console) | `/etc/enigma2/camalert_devices.conf` | `devices.conf` in the add-on data folder, including the default camera password (#55: a password typed in *Camera password (default)* is moved there and the field is emptied); only the default camera user name stays in `settings.xml` | – (no camera control yet) | – |

- These are plain text files on the player, like every other setting of the image, Kodi or Android. Anyone who can
  read them (root or ssh access to an Enigma2 receiver, the Kodi `userdata` folder, for example over a network share or in
  a Kodi backup) can read the secrets. The Android TV app keeps its settings in private storage and is excluded
  from Android backups.
- CamAlert never writes them to `camalert.log`, `/camalert/log`, the event list, diagnostics or MQTT: everything
  logged goes through one redaction function.
- Use separate logins with as few rights as possible: a camera user that may only view/move, a UniFi Protect user
  with *View Only* and *Restrict to local access only*, an MQTT user only for CamAlert. On Enigma2 make the devices
  file readable for root only (`chmod 600`); the Kodi add-on writes its `devices.conf` readable for Kodi's user only
  (0600 on Linux and LibreELEC). Locations of the Kodi add-on data folder per system:
  [Kodi](../players/kodi.md#where-things-are).

## Examples

```sh
curl -X POST -H "X-CamAlert-Token: $TOKEN" -d cam=front_door -d sec=30 http://192.168.1.30:8099/camalert/show
curl -H "X-CamAlert-Token: $TOKEN" http://192.168.1.30:8099/camalert/status
```

Settings file (#147): copy the settings of one player to another, or keep them in a backup.

```sh
curl -H "X-CamAlert-Token: $TOKEN" -o camalert-settings.json http://192.168.1.30:8099/camalert/settings_export
curl -X POST -H "X-CamAlert-Token: $TOKEN" -H "Content-Type: application/json" --data-binary @camalert-settings.json http://192.168.1.31:8099/camalert/settings_import
curl -X POST -H "X-CamAlert-Token: $TOKEN" http://192.168.1.31:8099/camalert/settings_undo
```

Node-RED: *http request* node, method POST, URL `http://192.168.1.30:8099/camalert/show`, payload
`{"cam": "front_door"}`, header `X-CamAlert-Token`.

## Settings file

`GET /camalert/settings_export`, `POST /camalert/settings_import` and `POST /camalert/settings_undo` (#147) do
through the API what **Export settings**, **Import settings** and **Undo the last import** do in the player's menu
([guide](../user/guide.md#copy-the-settings-to-another-player-export-and-import)), with the same file, checks and
backups on every player:

- The file is a JSON object: `format` (`camalert-settings`), `format_version`, `schema_version` (the version of
  the settings schema), `platform` (the player that wrote it), `player` (its name), `created`, `secrets` (whether
  passwords and the token are in it) and `settings` (`{setting id: value}`, the ids of the
  [settings table](../user/settings.md)). Internal settings (the Home Assistant webhook, the first-start wizard, update
  checks) are never in it.
- **Import** checks the file against the settings schema. A file of an older CamAlert (lower `schema_version`) is
  updated first; a file of a newer CamAlert is refused (`409`). A setting the file does not hold keeps its value, so
  a file without secrets keeps the passwords and the token of the player; settings of another kind of player are
  skipped, an invalid value keeps the current one. Before anything changes, the player saves its current settings
  as a backup (the last 5 stay, the same folder as the menu import). Then it applies the file the way the menu
  does (when something changed, Enigma2 restarts the API, MQTT and the camera list a second after the answer; Kodi and Android TV pick the
  changes up as after any settings change).
- Answer of `settings_import` and `settings_undo`: `{"result": true, "changed": [...], "problems": [...],
  "skipped": [...], "unknown": [...], "secrets": false, "backup": "settings-backup-20261204-201500.json"}`:
  the ids that changed, that had an invalid value (not imported), that belong to another kind of player and that
  this CamAlert does not know; `secrets` = the file held passwords and the token; `backup` = the backup made before
  the import (for an undo: the backup that was restored).
- **Undo** restores the newest backup and first saves the current settings as a backup, so a second undo goes back
  again.

## Several windows

Players that report the capability `windows` can show several single-camera photo windows at once. Give
`show` an `id` (`A-Z a-z 0-9 _ . -`, at most 32 characters; anything else is answered with 400
`invalid window id`). The same id updates its window; a new id opens a new window, stacked from the
corner towards the centre of the screen. `hide` with an `id` closes only that window; `hide` without an
id closes everything, as before.

- The normal window (no id) always keeps its own place and is never closed to make room.
- The setting *Windows at the same time* (1–3, default 2) limits the total number of windows including the normal
  one. When it is full, the oldest id window with the lowest priority is closed. With 1, an id is ignored
  and every request uses the normal window (the old behaviour).
- Id windows are photo windows only and take no keys. Live view, the strip, the mosaic and the tour close
  them; notifications ignore the id.
- `GET /camalert/status` lists the open id windows as `"windows": [{"id": ..., "camera": ...}]`.
