# Linux app (desktop player)

The [Windows app](windows.md) for Linux (#145): the same code base and the same behaviour, an icon in the
notification area, a window on top of the others when Home Assistant asks, the camera straight from go2rtc over
RTSP. This page has what is different on Linux; everything else (setting up, what you see, settings, help) is on the
[Windows app](windows.md) page.

## Install

| From | How | Updates |
|---|---|---|
| Flathub | `flatpak install flathub io.github.kevinrossnl.CamAlert` (once it is published), or search for **CamAlert** in GNOME Software / KDE Discover | by Flatpak |
| Tarball | `camalert-desktop-X.Y.Z-linux-x64.tar.gz` from the [latest release](https://github.com/kevinrossnl/camalert/releases/latest) | unpack the next one over it |

**Tarball.** It holds the app (.NET comes with it) but uses the system's LibVLC: install it first
(Debian/Ubuntu: `sudo apt install libvlc5 vlc-plugin-base`; Fedora: `sudo dnf install vlc-libs`, from RPM Fusion;
Arch: `sudo pacman -S vlc`). Then:

```sh
mkdir -p ~/.local/opt && tar -xzf camalert-desktop-X.Y.Z-linux-x64.tar.gz -C ~/.local/opt
mkdir -p ~/.local/bin ~/.local/share/applications ~/.local/share/icons/hicolor/256x256/apps
ln -sf ~/.local/opt/camalert/CamAlert ~/.local/bin/camalert
cp ~/.local/opt/camalert/io.github.kevinrossnl.CamAlert.desktop ~/.local/share/applications/
cp ~/.local/opt/camalert/io.github.kevinrossnl.CamAlert.png ~/.local/share/icons/hicolor/256x256/apps/
```

Without LibVLC the app still works, with single frames only (the diagnostics say *LibVLC not available*).

Settings are in `~/.config/camalert` (Flatpak: `~/.var/app/io.github.kevinrossnl.CamAlert/config/camalert`), the
connection file is readable by your user only. **Start when I sign in** writes an autostart entry in
`~/.config/autostart`.

## Desktops

| | Notification-area icon | Window on top |
|---|---|---|
| KDE Plasma (X11 and Wayland) | yes | yes (see below for full-screen windows) |
| GNOME (Wayland, default) | with the *AppIndicator and KStatusNotifierItem Support* extension (Ubuntu has it already) | over normal windows; not always over a full-screen Wayland app |
| Xfce, Cinnamon, MATE, Budgie (X11) | yes | yes |

The app draws through X11 (on a Wayland session through XWayland) and asks the window manager to keep the alert
window above the others. Wayland lets the compositor decide, so a full-screen Wayland-native app (a video player,
a browser in full screen) may stay on top of it. Without the notification-area icon, start CamAlert again to open its
settings.

**KDE window rule** (keeps it on top, also over full-screen windows): **System Settings › Window Management ›
Window Rules › Add New**, *Window class* = `CamAlert` (substring match), *Window title* contains `CamAlert`; add the
properties **Keep above other windows** = *Force* / *Yes* and **Accept focus** = *Force* / *No*. Apply.

## For developers

The code, tests and CI are those of the Windows app ([For developers](windows.md#for-developers)); the end-to-end test
of the CI runs the Linux build. Linux files: `players/desktop/packaging/linux/` (desktop entry, AppStream metainfo,
Flatpak manifest, the two live555 patches of Flathub's VLC). The Flatpak builds LibVLC with only what a camera needs
(live555 for RTSP, FFmpeg with the H.264, H.265, MJPEG and audio decoders, PulseAudio, VA-API).

**Flathub submission** (owner): `python3 tools/build_desktop.py flatpak DIR` writes the manifest and the metainfo of
this version, the patches and `nuget-sources.json` (every NuGet package of the offline .NET build with its sha512);
the release job keeps them as the artifact `flathub`. Make `nuget-sources.json` with the .NET SDK version of the
Flatpak SDK extension `org.freedesktop.Sdk.Extension.dotnet10` (its runtime packs must match). Then follow
[Flathub's submission](https://docs.flathub.org/docs/for-app-authors/submission): a pull request with these files to
`flathub/flathub` (branch `new-pr`); local test with
`flatpak-builder --user --install --force-clean build io.github.kevinrossnl.CamAlert.yml`. The app id is the reverse
domain of the project site (`kevinrossnl.github.io`), so no domain has to be verified.
