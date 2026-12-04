#!/usr/bin/env python3
# CamAlert - show IP cameras on your TV.
# Copyright (C) 2026 CamAlert developers. Licensed under the GNU GPL v2 (see LICENSE).
"""Desktop player for Windows and Linux (#144, #145; macOS later, #146): generated data and packages.

    python3 tools/build_desktop.py update      writes players/desktop/src/CamAlert.Desktop.Core/core.json (rules,
                                               choices, sizes and colours from the Python core)
    python3 tools/build_desktop.py check       exit 1 when a generated file is not up to date (tests run this)
    python3 tools/build_desktop.py dist DIR [win-x64|linux-x64 ...]
                                               dotnet publish (self-contained) and DIR/camalert-desktop-<version>-<rid>.zip
                                               (Windows) or .tar.gz (Linux); for Windows also DIR/msix-win-x64/ (the
                                               files plus AppxManifest.xml and the Store logos) for makeappx
    python3 tools/build_desktop.py manifest    prints the MSIX AppxManifest.xml (Microsoft Store identity below)
    python3 tools/build_desktop.py flatpak DIR [--no-sources]
                                               the Flathub files (#145) in DIR: the manifest and the metainfo for this
                                               version, the live555 patches and nuget-sources.json (every NuGet package
                                               of the offline linux-x64 build with its sha512; needs dotnet)

Needs the .NET SDK of players/desktop/global.json for dist (tools/ci.sh desktop installs it).
"""
import base64
import datetime
import gzip
import json
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
import zipfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
DESKTOP = os.path.join(ROOT, "players", "desktop")
APP = os.path.join(DESKTOP, "src", "CamAlert.Desktop")
CORE_JSON = os.path.join(DESKTOP, "src", "CamAlert.Desktop.Core", "core.json")
PACKAGING = os.path.join(DESKTOP, "packaging")
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.insert(0, os.path.join(ROOT, "core"))

import build_web  # noqa: E402

# the settings of the desktop player: those of the browser player plus the RTSP port of go2rtc (LibVLC plays RTSP)
SETTINGS = build_web.SETTINGS + ("rtsp_port",)
RIDS = ("win-x64", "linux-x64")
APP_ID = "io.github.kevinrossnl.CamAlert"  # Flathub (#145): reverse DNS of the GitHub Pages domain
LINUX = os.path.join(PACKAGING, "linux")
NUGET = "https://api.nuget.org/v3-flatcontainer"

# Microsoft Store (Partner Center) identity of the reserved app name "CamAlert". Not secret. PUBLISHER_DISPLAY_NAME
# must equal the publisher display name in Partner Center at submission time (one place: change it here only).
STORE = {
    "identity_name": "CamAlert.CamAlert",
    "publisher": "CN=9F355CAC-64CF-45D9-9932-AB72972D61DD",
    "publisher_display_name": "CamAlert",
    "package_family_name": "CamAlert.CamAlert_e3cketg8xr8sy",
    "store_id": "9NH0QD380ZJZ",
}
STORE_URL = "https://apps.microsoft.com/detail/" + STORE["store_id"]
STARTUP_TASK_ID = "CamAlertStartup"  # = Autostart.TaskId in the app


def version():
    return build_web.version()


def data():
    d = build_web.data()
    settings = {}
    for key in SETTINGS:
        settings[key] = {"default": ""} if key == "server" else build_web._setting(key)
    d["settings"] = settings
    d["store"] = dict(STORE, url=STORE_URL)
    return d


def core_json():
    return json.dumps(data(), indent=2, sort_keys=True) + "\n"


def outputs():
    return {CORE_JSON: core_json().encode("utf-8")}


def stale():
    bad = []
    for path, body in outputs().items():
        try:
            with open(path, "rb") as f:
                if f.read() != body:
                    bad.append(path)
        except IOError:
            bad.append(path)
    return bad


def update():
    for path, body in outputs().items():
        with open(path, "wb") as f:
            f.write(body)


def msix_version(v=None):
    """MSIX wants four numbers: 1.5.0 -> 1.5.0.0 (a pre-release suffix is dropped)."""
    nums = [int("".join(c for c in p if c.isdigit()) or 0) for p in (v or version()).split("-")[0].split(".")][:3]
    while len(nums) < 3:
        nums.append(0)
    return ".".join(str(n) for n in nums + [0])


def manifest(v=None):
    with open(os.path.join(PACKAGING, "AppxManifest.xml"), encoding="utf-8") as f:
        text = f.read()
    values = dict(STORE, version=msix_version(v), startup_task=STARTUP_TASK_ID)
    for k, val in values.items():
        text = text.replace("{%s}" % k, val)
    return text


def store_logos(target):
    """The MSIX logos (drawn like the Home Assistant brand icon, tools/make_brand.py)."""
    import make_brand
    os.makedirs(target, exist_ok=True)
    for name, size in (("StoreLogo.png", 50), ("Square44x44Logo.png", 44), ("Square150x150Logo.png", 150),
                       ("Square44x44Logo.targetsize-256_altform-unplated.png", 256)):
        make_brand.draw(size).save(os.path.join(target, name))
    wide = make_brand.draw(150)
    from PIL import Image
    canvas = Image.new("RGBA", (310, 150), (0, 0, 0, 0))
    canvas.paste(wide, (80, 0), wide)
    canvas.save(os.path.join(target, "Wide310x150Logo.png"))


def metainfo(v=None, date=None):
    with open(os.path.join(LINUX, APP_ID + ".metainfo.xml"), encoding="utf-8") as f:
        text = f.read()
    return text.replace("{version}", v or version()).replace("{date}", date or datetime.date.today().isoformat())


def flatpak_manifest(v=None):
    with open(os.path.join(LINUX, APP_ID + ".yml"), encoding="utf-8") as f:
        return f.read().replace("{version}", v or version())


def nuget_sources(packages):
    """flatpak-builder sources of every package in a NuGet packages folder (as flatpak-dotnet-generator writes)."""
    out = []
    for name in sorted(os.listdir(packages)):
        for ver in sorted(os.listdir(os.path.join(packages, name))):
            folder = os.path.join(packages, name, ver)
            sha = [f for f in os.listdir(folder) if f.endswith(".nupkg.sha512")]
            if not sha:
                continue
            with open(os.path.join(folder, sha[0])) as f:
                digest = base64.b64decode(f.read().strip()).hex()
            file_name = "%s.%s.nupkg" % (name, ver)
            out.append({"type": "file", "url": "%s/%s/%s/%s" % (NUGET, name, ver, file_name), "sha512": digest,
                        "dest": "nuget-sources", "dest-filename": file_name})
    return out


def flatpak(target, sources=True):
    """The Flathub files of this version in target; returns the manifest path."""
    os.makedirs(target, exist_ok=True)
    path = os.path.join(target, APP_ID + ".yml")
    with open(path, "w", encoding="utf-8") as f:
        f.write(flatpak_manifest())
    with open(os.path.join(target, APP_ID + ".metainfo.xml"), "w", encoding="utf-8") as f:
        f.write(metainfo())
    for name in os.listdir(LINUX):
        if name.endswith(".patch"):
            shutil.copy(os.path.join(LINUX, name), target)
    if sources:
        if shutil.which("dotnet") is None:
            raise SystemExit("dotnet not found: install the .NET SDK (players/desktop/global.json)")
        with tempfile.TemporaryDirectory() as packages:
            subprocess.run(["dotnet", "restore", os.path.join(APP, "CamAlert.Desktop.csproj"), "-r", "linux-x64",
                            "-p:PublishReadyToRun=false", "-p:SelfContained=true", "--packages", packages], check=True)
            with open(os.path.join(target, "nuget-sources.json"), "w", encoding="utf-8") as f:
                json.dump(nuget_sources(packages), f, indent=2)
                f.write("\n")
    return path


def publish(rid, out):
    if shutil.which("dotnet") is None:
        raise SystemExit("dotnet not found: install the .NET SDK (players/desktop/global.json)")
    cmd = ["dotnet", "publish", os.path.join(APP, "CamAlert.Desktop.csproj"), "-c", "Release", "-r", rid,
           "--self-contained", "true", "-p:Version=%s" % version(), "-p:DebugType=none", "-o", out]
    subprocess.run(cmd, check=True)


def _zip(folder, path, prefix):
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for base, dirs, files in os.walk(folder):
            dirs.sort()
            for name in sorted(files):
                p = os.path.join(base, name)
                info = zipfile.ZipInfo(prefix + "/" + os.path.relpath(p, folder).replace(os.sep, "/"),
                                       date_time=(2026, 1, 1, 0, 0, 0))
                info.compress_type = zipfile.ZIP_DEFLATED
                info.external_attr = (0o755 if os.access(p, os.X_OK) else 0o644) << 16
                with open(p, "rb") as f:
                    z.writestr(info, f.read())


def _tar(folder, path, prefix):
    with open(path, "wb") as raw, gzip.GzipFile(fileobj=raw, mode="wb", mtime=0) as gz, \
            tarfile.open(fileobj=gz, mode="w", format=tarfile.PAX_FORMAT) as t:
        for base, dirs, files in os.walk(folder):
            dirs.sort()
            for name in sorted(files):
                p = os.path.join(base, name)
                info = t.gettarinfo(p, prefix + "/" + os.path.relpath(p, folder).replace(os.sep, "/"))
                info.mtime, info.uid, info.gid, info.uname, info.gname = 1767225600, 0, 0, "", ""
                with open(p, "rb") as f:
                    t.addfile(info, f)


def dist(target, rids=RIDS):
    os.makedirs(target, exist_ok=True)
    made = []
    for rid in rids:
        out = os.path.join(target, "publish-" + rid)
        shutil.rmtree(out, ignore_errors=True)
        publish(rid, out)
        name = "camalert-desktop-%s-%s" % (version(), rid)
        if rid.startswith("win"):
            path = os.path.join(target, name + ".zip")
            _zip(out, path, "CamAlert")
            msix = os.path.join(target, "msix-" + rid)
            shutil.rmtree(msix, ignore_errors=True)
            shutil.copytree(out, msix)
            with open(os.path.join(msix, "AppxManifest.xml"), "w", encoding="utf-8") as f:
                f.write(manifest())
            store_logos(os.path.join(msix, "Assets", "Store"))
        else:
            # the desktop entry and the icon next to the app (docs/players/linux.md: install for one user)
            shutil.copy(os.path.join(LINUX, APP_ID + ".desktop"), out)
            shutil.copy(os.path.join(APP, "Assets", "camalert-256.png"), os.path.join(out, APP_ID + ".png"))
            path = os.path.join(target, name + ".tar.gz")
            _tar(out, path, "camalert")
        made.append(path)
    return made


def main(argv):
    cmd = argv[1] if len(argv) > 1 else "check"
    if cmd == "update":
        update()
        return 0
    if cmd == "check":
        bad = stale()
        for p in bad:
            print("not up to date: %s (run python3 tools/build_desktop.py update)" % os.path.relpath(p, ROOT))
        return 1 if bad else 0
    if cmd == "manifest":
        sys.stdout.write(manifest())
        return 0
    if cmd == "flatpak":
        print(flatpak(argv[2], "--no-sources" not in argv))
        return 0
    if cmd == "dist":
        target = argv[2] if len(argv) > 2 else os.path.join(ROOT, "dist")
        for p in dist(target, tuple(argv[3:]) or RIDS):
            print(p)
        return 0
    sys.stderr.write(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
