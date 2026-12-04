# CamAlert documentation

CamAlert shows IP cameras on the TV of a **player**: an Enigma2 receiver, a Kodi device (Kodi 19 or newer), an
Android TV / Fire TV device with the CamAlert app, or a browser with the web player or the browser extension. The
words used on screen and in these pages are listed in the [glossary](user/glossary.md).

## Users

| Page | What |
|---|---|
| [Step-by-step guide](user/guide.md) | From nothing to a camera in the photo window on your TV |
| [go2rtc as Home Assistant app](user/go2rtc-home-assistant.md) | Easiest if you already run Home Assistant OS |
| [go2rtc in Docker / TrueNAS / Synology](user/go2rtc-docker.md) | Run go2rtc as its own container |
| [Camera stream addresses](user/cameras.md) | RTSP addresses for popular camera brands |
| [Without go2rtc](user/without-go2rtc.md) | Connect the player directly to the cameras |
| [Features](user/features.md) | Do not disturb, multi-camera window, several windows, privacy masks, colour keys, updates, event list, logging |
| [Several cameras at once](user/mosaic.md) | Photo mosaic or live mosaic channel |
| [Camera control and Foscam alarms](user/devices.md) | PTZ (ONVIF, Foscam) and Foscam motion/sound alarms |
| [Remote keys](user/keys.md) | Which key does what on Enigma2, Kodi and Android TV (generated from the key map) |
| [Settings](user/settings.md) | Every setting with its default (generated from the settings schema) |
| [Recipes](user/recipes.md) | VLANs, several sites, H.265, NVRs, doorbells, other systems |
| [Troubleshooting](user/troubleshooting.md) | Report a problem, black picture, slow start, nothing appears, ... |
| [Glossary](user/glossary.md) | The CamAlert terms in English, Dutch, German, French, Italian and Polish |

## Players

| Page | What |
|---|---|
| [Enigma2 receiver](players/enigma2.md) | Install, update feed, settings screen, channel list, picons, chime, files |
| [Kodi](players/kodi.md) | Install, settings, what you see, platforms, differences with Enigma2 |
| [Android TV and Fire TV](players/androidtv.md) | The app without Kodi: sideload with ADB, overlay permission, start at boot |
| [Web player and browser extension](players/web.md) | Wall tablets, TV browsers and desktop browsers, served by the Home Assistant integration |
| [Windows app](players/windows.md) | Desktop player in the notification area: alert window on top of everything, Microsoft Store, installer |
| [Linux app](players/linux.md) | The desktop player on Linux: Flathub, tarball, GNOME and KDE (tray, window on top) |

## Integrations

| Page | What |
|---|---|
| [Home Assistant](integrations/home-assistant.md) | Integration, update entity, problem report, actions, priorities, blueprints, REST command |
| [Blueprint inputs](../homeassistant/blueprints/README.md) | Every input of the blueprints and its default (frozen within 1.x) |
| [MQTT](integrations/mqtt.md) | Topics and Home Assistant discovery (no integration needed) |
| [Frigate](integrations/frigate.md) | Frigate events straight from MQTT, without Home Assistant |
| [HTTP API](integrations/api.md) | For other systems and scripts; capabilities per player |
| [Monitoring](integrations/monitoring.md) | Prometheus metrics, Grafana dashboard, remote syslog |
| [Loxone, KNX, ioBroker, openHAB, Homey](integrations/smart-home.md) | The doorbell on the TV from other smart-home systems, with examples |
| [Apple TV](integrations/apple-tv.md) | No CamAlert player, but the doorbell through Apple Home and Home Assistant's HomeKit Bridge |
| [Talking back](integrations/talk-back.md) | Answer the door: quick replies with a colour key, or talk from a phone, tablet or PC |

## Developers

| Page | What |
|---|---|
| [Compatibility](dev/compatibility.md) | Which Enigma2 images, Kodi versions, Android versions and browsers are tested, and how |
| [Translating](dev/translating.md) | The master catalogue and how to add or improve a language ([catalogue README](../core/i18n/README.md)) |
| [Privacy checklist](dev/privacy.md) | What CI checks, and what you check before adding text or images |
| [Screenshots](dev/screenshots.md) | How the screenshots are made without camera or TV content |
| [Chrome Web Store](dev/webstore/README.md) | Listing texts, permission justifications and images of the browser extension |
| [End-to-end tests](dev/e2e.md) | Scenarios on a real Enigma2 receiver, Kodi player or Android TV device: quiet test requests, state restored |
| [Docs](dev/docs.md) | Structure of these pages, generated parts, docs tests |

Repository rules for contributors: [DEVELOPMENT.md](../DEVELOPMENT.md); tests: [tests/README.md](../tests/README.md).
