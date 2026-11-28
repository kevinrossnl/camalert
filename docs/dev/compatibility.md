# Compatibility

What is tested where. **CI** = automated tests with fake modules built from the real API of that image/version
(`tests/enigma2/`, `tests/kodi/`) or, for Android TV and the browsers, the CI areas `androidtv` and `web`, **box** = tested on a real receiver/player, **untested** = neither.

## Enigma2 images

| Image | Profile | Python | Status | Notes |
|---|---|---|---|---|
| openATV 7.x / 8.x | `openatv` | 3.12 (7.x), 3.13 (8.x) | CI + box (openATV 8.0.1 on Vu+ Uno 4K SE, Duo 4K, Uno 4K, Solo 4K) | |
| OpenPLi 9.x / develop | `openpli` | 3.12+ | CI | |
| OpenBH 5.x | `openbh` | 3.12+ | CI | |
| VTi (Vu+) | `vti` | unknown | CI (assumed API) | VTi sources are not public; modelled with the OpenPLi API |
| DreamOS (Dreambox OE 2.5 / 2.6) | `dreamos` | 2.7 | not supported | Python 2.7; `eTimer` has no `callback` list (only `timeout.connect`); no `eActionMap.unbindAction`; `ConfigListScreen` creates no `HelpWindow`/`VKeyIcon`; no `getCurrentlyPlayingServiceOrGroup` |

The API snapshots (`tests/enigma2/harness/fixtures/e2api/*.json`) are made with `tools/e2_api_snapshot.py` from the
enigma2 sources of each image; the source and commit are in each file. Not covered by the fakes: the C++ part
(`enigma` module, only the known differences are modelled), real skin rendering, remote control, video.

## Kodi

| Kodi | Status | Notes |
|---|---|---|
| 19 Matrix, 20 Nexus, 21 Omega, 22 Piers | CI: every Kodi call checked against Kodistubs of that version (`tests/kodi/compat/test_kodi_versions.py`) and strict stubs per version (`tests/kodi/stubs.py`) | #25 fixed (mosaic) |
| Minimum | `xbmc.python` 3.0.0 = **Kodi 19 Matrix**; the docs say "Kodi 19 or newer" everywhere (`tests/test_docs.py`) | no real Kodi 19/20 box tested yet |
| LibreELEC 12.2 (Kodi 21.3) | 2 boxes: fresh install, upgrades, e2e runner (#18, #35) | |
| Windows 11 (Kodi 21.2) | box: install from zip, e2e runner (#18) | |
| Fire TV / Android | untested (#19) | different paths (`special://` only), no ffmpeg |

## Android TV / Fire TV

| Android | Status | Notes |
|---|---|---|
| Minimum | Android 7.1 (API 25) = Fire OS 6 | `minSdk`; Java APIs from Android 8 are not used (they crashed Fire OS 6) |
| Fire OS 6 (Fire TV Stick 4K, 1st generation) | box (Fire TV Stick 4K) | |
| Android TV / Google TV | untested on a real device | |
| CI | `sh tools/ci.sh androidtv` (workstation runner only): the pure Kotlin `api/` with the contract tests against the Python core, and the app build | |

## Browsers (web player and browser extension)

| Browser | Status | Notes |
|---|---|---|
| Chrome / Chromium 116 or newer | CI: Playwright runs the web player and the extension in Chromium against a fake Home Assistant (`sh tools/ci.sh web`, workstation runner) | `minimum_chrome_version` of the Manifest V3 extension |
| Edge | the same package as Chrome | no separate test in CI |
| Firefox 140 (ESR) or newer | CI: the generated Manifest V2 package is checked (`tests/test_web.py`); the shared core runs the Node unit tests | `strict_min_version` (`FIREFOX_MIN` in `tools/build_web.py`) |
| Smart-TV and tablet browsers (web player) | untested | without WebRTC, live view is MJPEG |

Python versions (#21): the CI area `pymatrix` runs the core, Enigma2, Kodi and contract tests on Python 3.8, 3.9,
3.10, 3.11, 3.12 and 3.13 (one uv venv each, workstation runner only; the NAS fallback skips it). The nightly
workflow (`.forgejo/workflows/nightly.yml`) repeats it with the long property-test profile (#34).
Every night the job `kodi-smoke` of the same workflow runs the add-on in a real, headless Kodi 21 (#37): a Debian
trixie container with Xvfb, workstation only. `tests/kodi_container/smoke.py` builds the add-on zip, starts Kodi
with a temporary profile and the fake go2rtc, enables the add-on over JSON-RPC, sends it the fake go2rtc with
`/camalert/setup`, opens and hides the photo window and the mosaic (`test=1`) and fails on any Python exception of
the add-on in `kodi.log`. Run it yourself on a computer with `kodi` and `xvfb-run` installed:
`python3 tests/kodi_container/smoke.py` (never touches your own Kodi profile).
