# players/desktop/ – desktop app for Windows and Linux (#144, #145; macOS later, #146)

Read the root [DEVELOPMENT.md](../../DEVELOPMENT.md) first (privacy, how we work, CI). User documentation:
[docs/players/windows.md](../../docs/players/windows.md) (stack decision, Microsoft Store steps included) and
[docs/players/linux.md](../../docs/players/linux.md) (Flathub, desktops).

## Rules
- .NET 10 (LTS, `global.json`) + Avalonia 11 (Fluent theme) + LibVLC. One code base for Windows and Linux: no
  Windows-only call without an `OperatingSystem.IsWindows()` guard (`Platform.cs` holds them).
- **No UI and no operating system in `CamAlert.Desktop.Core`** (net10.0): it is tested on the Linux runners. The app
  (`CamAlert.Desktop`) only draws, plays video, keeps files and starts with the system.
- The player logic is a port of the browser player's core (`players/web/core`: `api.js`, `controller.js`,
  `store.js`, `pictures.js`, `mqtt.js`, `report.js`). `tests/contract/browser_api.mjs` runs a table through the JS
  core and writes `browser_api.json`; `ContractTests.cs` must give the same answers. A change in `players/web/core`
  that changes the table: run `node players/desktop/tests/contract/browser_api.mjs` and make the port follow.
- Rules, choices, sizes, colours and the Microsoft Store identity come from `core.json`
  (`python3 tools/build_desktop.py update`), never typed in twice. The Store identity lives in
  `tools/build_desktop.py` (`STORE`) only.
- Texts: `T("...")` / `_t("...")` with English text; list it in `i18n/strings.json`, then
  `python3 tools/i18n/i18n.py update`, translate, `build` (writes `src/CamAlert.Desktop/Assets/i18n.json`).
  `tests/test_desktop.py` checks that every text of the code is listed.
- Secrets (access token, MQTT password) only in the connection file of the app (`AppFiles`), through `ISecretProtector` (DPAPI on Windows);
  never in the player file, a log line, the diagnostics or the report (`Report.Redact`/`Scrub` and the explicit
  replacement of the secrets).
- LibVLC on Windows: only the plugins of `CamAlert.Desktop.csproj` (`VlcWindowsX64IncludeFiles`). A camera format that
  does not play: add its plugin there, not the whole folder.
- Pictures go straight to go2rtc (`PictureSources`): RTSP first, then MJPEG, then single frames.

## Files

| Path | What |
|---|---|
| `src/CamAlert.Desktop.Core/` | `Store.cs` (settings), `Controller.cs`, `BrowserApi.cs` (answers), `HaLink.cs` (Home Assistant WebSocket), `Mqtt.cs` (MQTT and discovery), `DesktopPlayer.cs` (all together, go2rtc), `Pictures.cs`, `PictureSources.cs`, `MjpegReader.cs`, `Report.cs`, `Layout.cs`, `CoreData.cs` + `core.json` (generated), `Files.cs` + `Connection.cs` (files, secrets), `Texts.cs` + `Labels.cs` (texts), `AppArgs.cs` |
| `src/CamAlert.Desktop/` | `App.axaml(.cs)` (notification area, alert windows), `App.Player.cs` (the player and its view), `AlertWindow`, `CameraTile.cs` (LibVLC, MJPEG, frames), `SettingsWindow`, `Platform.cs` (paths, secrets, start with the system, Win32), `Vlc.cs`, `SingleInstance.cs`, `App.Snapshots.cs` (pictures for the docs), `Assets/` (icon, `i18n.json`) |
| `tests/CamAlert.Desktop.Tests/` | xUnit: `CoreTests.cs`, `ContractTests.cs` |
| `tests/contract/` | `browser_api.mjs` (writes `browser_api.json` from the JS core) |
| `tests/e2e/run.mjs` | the published Linux app against the fake Home Assistant (`xvfb-run`) |
| `packaging/` | `AppxManifest.xml` (MSIX template, filled by `tools/build_desktop.py`), `installer.iss` (Inno Setup) |
| `packaging/linux/` | desktop entry, AppStream metainfo and Flatpak manifest of `io.github.kevinrossnl.CamAlert` (#145), live555 patches (from Flathub's VLC) |
| `i18n/strings.json` | the English texts of the app |

## CI and release
- Area `desktop` (`sh tools/ci.sh desktop`): generated files everywhere; .NET tests, packages and the end-to-end test
  on the workstation runner only (`DESKTOP_SKIP` on the NAS).
- `.github/workflows/release.yml`: job `desktop` (Linux: tests, zip, tar.gz, MSIX folder), job `desktop-windows`
  (`windows-latest`: `makeappx`, Inno Setup, signing when the secrets exist). The Store MSIX stays a workflow artifact.
