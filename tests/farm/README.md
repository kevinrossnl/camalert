# The Enigma2 plugin in enigma2 itself

The tests in `tests/enigma2/` use a fake Enigma2. The tests here use the real one, in containers, with
dvb-testfarm, a pytest plugin that is not public yet ("the test farm" below): openATV enigma2 built for the pc, and an image of a
receiver. They open the screens, press the keys of the remote control, read the texts and look at the picture. No
receiver, camera, MQTT broker or Home Assistant is involved: `fakes/serve.py` pretends to be those, and the containers
have no network.

```sh
DVB_TESTFARM=../testfarm CAMALERT_FARM_IMAGE=~/images/example_usb.zip sh tests/farm/run.sh
```

`run.sh` names its settings. It needs Python 3.11 or newer and Docker; the first run builds enigma2, which takes
minutes. A whole round takes about 45 minutes. One file, or one test: `sh tests/farm/run.sh test_mqtt.py -k broker`.
The report is `tests/farm/out/report/report.html`, with pictures and the steps to repeat a failure. The normal
`python3 -m pytest` does not collect this folder.

| File | What it tests |
|---|---|
| `test_settings.py` | Every setting: change it with the remote control, save, restart, read it back; Cancel; broken values; export, import, undo |
| `test_lists.py` | The lists with cameras, the channel list, the first-start wizard |
| `test_windows.py` | The window with its picture, notification, several cameras, mosaic, tour, keys, do not disturb |
| `test_trouble.py` | A camera that is gone, slow, silent, or sends something that is no picture; no go2rtc |
| `test_mqtt.py` | Home Assistant and Frigate over MQTT, strange messages, no broker, wrong password, a broker that restarts |
| `test_access.py` | A wrong token on every route, and secrets that must stay out of answers and logs |
| `test_languages.py` | Every screen in every language of CamAlert, and in Arabic: does the text fit? |
| `test_package.py` | Install, use, update from a feed and remove, in the image of a receiver: what stays behind? |

| Helper | What it does |
|---|---|
| `farm.py` | `CamAlert` (install, settings, API, the window), `Settings` (the settings screen with the remote control) |
| `conftest.py` | The fixtures `camalert` and `fakes` |
| `fakes/serve.py`, `fakes/ctl.py` | The pretended cameras (`tests/fakes/go2rtc.py`), broker (`tests/fakes/broker.py`) and webhook |

What this does not test: live view (there is no video on the pc), sound, HDMI-CEC, the front display, and how fast a
receiver is.

## CI

`.forgejo/workflows/testfarm.yml` runs everything at every push that changes the plugin, the core or these tests; a
change of only documentation starts nothing. It runs on the workstation, in two parts of about 25 minutes, and a new
push to the same branch stops the round that is busy. It is not part of `gate`. The reports are artifacts of the run.

The job runs in an image that is made by hand on that computer, once and after a change of the test farm:

```sh
sh tests/farm/ci/build.sh ~/testfarm ~/images/rootfs.tar.bz2 2   # then use this tag in testfarm.yml
```
