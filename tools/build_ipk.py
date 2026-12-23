#!/usr/bin/env python3
# Builds enigma2-plugin-extensions-camalert_<version>_all.ipk without opkg tools.
# Copyright (C) 2026 CamAlert developers, GPL v2.
import gzip
import io
import os
import re
import sys
import tarfile

sys.path.insert(0, os.path.dirname(__file__))
from msgfmt import make_mo, parse_po  # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
SRC = os.path.join(ROOT, "players", "enigma2", "CamAlert")
PO = os.path.join(ROOT, "players", "enigma2", "po")  # generated from core/i18n/ (tools/i18n/i18n.py build)
CORE = os.path.join(ROOT, "core", "camalert_core")  # copied whole into the plugin as CamAlert/camalert_core/
DEST = "usr/lib/enigma2/python/Plugins/Extensions/CamAlert"
PKG = "enigma2-plugin-extensions-camalert"
# Fixed timestamps: the same sources always give the same ipk (sha256), like the Kodi zip (#28).
STAMP = int(os.environ.get("SOURCE_DATE_EPOCH", "1767225600"))  # 2026-01-01 00:00:00 UTC


def version():
    return re.search(r'__version__ = "([^"]+)"', open(os.path.join(SRC, "__init__.py")).read()).group(1)


def add(tar, name, data, mode=0o644):
    info = tarfile.TarInfo(name)
    info.size, info.mode, info.mtime, info.uid, info.gid = len(data), mode, STAMP, 0, 0
    tar.addfile(info, io.BytesIO(data))


def add_dir(tar, name):
    info = tarfile.TarInfo(name)
    info.type, info.mode, info.mtime = tarfile.DIRTYPE, 0o755, STAMP
    tar.addfile(info)


def core_files():
    """Relative paths of the core package (folders end with '/'), sorted, without caches."""
    out = []
    for d, dirs, files in os.walk(CORE):
        dirs[:] = sorted(x for x in dirs if x != "__pycache__")
        rel = os.path.relpath(d, CORE).replace(os.sep, "/")
        prefix = "" if rel == "." else rel + "/"
        if prefix:
            out.append(prefix)
        out += [prefix + f for f in sorted(files) if f.endswith(".py")]
    return out


def targz(builder):
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w", format=tarfile.GNU_FORMAT) as tar:
        builder(tar)
    return gzip.compress(buf.getvalue(), 9, mtime=0)


def data(tar):
    parts = DEST.split("/")
    for i in range(1, len(parts) + 1):
        add_dir(tar, "./" + "/".join(parts[:i]))
    for f in sorted(os.listdir(SRC)):
        if f.endswith((".py", ".png", ".wav")):
            add(tar, "./%s/%s" % (DEST, f), open(os.path.join(SRC, f), "rb").read())
    add_dir(tar, "./%s/camalert_core" % DEST)
    for rel in core_files():
        if rel.endswith("/"):
            add_dir(tar, "./%s/camalert_core/%s" % (DEST, rel.rstrip("/")))
        else:
            add(tar, "./%s/camalert_core/%s" % (DEST, rel), open(os.path.join(CORE, rel), "rb").read())
    add_dir(tar, "./%s/locale" % DEST)
    for po in sorted(os.listdir(PO)):
        if po.endswith(".po"):
            lang = po[:-3]
            add_dir(tar, "./%s/locale/%s" % (DEST, lang))
            add_dir(tar, "./%s/locale/%s/LC_MESSAGES" % (DEST, lang))
            mo = make_mo(parse_po(open(os.path.join(PO, po), encoding="utf-8").read()))
            add(tar, "./%s/locale/%s/LC_MESSAGES/CamAlert.mo" % (DEST, lang), mo)


CONTROL = """Package: %(pkg)s
Version: %(ver)s
Description: CamAlert - show IP cameras (via go2rtc) on your TV
 Shows a camera as a photo window, switches to the live stream or shows a
 notification when called over HTTP (for example from Home Assistant on motion).
Section: extra
Priority: optional
Maintainer: CamAlert developers
License: GPL-2.0-only
Architecture: all
Homepage: https://github.com/CAMALERT_OWNER/camalert
Depends: enigma2, python3-twisted-web
Recommends: python3-pillow
Source: https://github.com/CAMALERT_OWNER/camalert
"""
POSTINST = """#!/bin/sh
echo "CamAlert installed. Restart the GUI (Menu > Standby > Restart GUI) and open CamAlert in the plugin menu."
exit 0
"""
POSTRM = """#!/bin/sh
rm -rf /usr/lib/enigma2/python/Plugins/Extensions/CamAlert
rm -f /etc/avahi/services/camalert.service  # network announcement (#121); the plugin writes it again at start
if [ "$1" != upgrade ]; then
  rm -f /etc/enigma2/camalert.crt /etc/enigma2/camalert.key  # made by the plugin for https
  rm -rf /etc/enigma2/camalert-backups  # copies of the settings, with passwords (#161)
  # The camera channel list and its line in the list of lists, only when it is still as CamAlert made it (#167)
  list=/etc/enigma2/userbouquet.camalert.tv
  made=/etc/enigma2/camalert_bouquet.md5
  if [ -f $list ]; then
    if [ -s $made ] && [ "$(md5sum < $list)" = "$(cat $made)" ]; then
      rm -f $list
      [ -f /etc/enigma2/bouquets.tv ] && sed -i '/"userbouquet[.]camalert[.]tv"/d' /etc/enigma2/bouquets.tv
    else
      echo "CamAlert: $list stays, because it may hold changes of your own."
    fi
  fi
  rm -f $made
  # Files the user wrote stay; say so, because they can hold passwords
  for file in /etc/enigma2/camalert_devices.conf /etc/enigma2/camalert_cameras.conf; do
    [ -f $file ] && echo "CamAlert: $file stays. It can hold passwords of your cameras: delete it if you no longer need it."
  done
fi
exit 0
"""


def control(tar, owner):
    add(tar, "./control", (CONTROL % {"pkg": PKG, "ver": version()}).replace("CAMALERT_OWNER", owner).encode())
    add(tar, "./postinst", POSTINST.encode(), 0o755)
    add(tar, "./postrm", POSTRM.encode(), 0o755)


def ar(members):
    out = b"!<arch>\n"
    for name, payload in members:
        hdr = "%-16s%-12d%-6d%-6d%-8s%-10d`\n" % (name, STAMP, 0, 0, "100644", len(payload))
        out += hdr.encode() + payload + (b"\n" if len(payload) % 2 else b"")
    return out


def build(outdir, owner="kevinrossnl"):
    os.makedirs(outdir, exist_ok=True)
    path = os.path.join(outdir, "%s_%s_all.ipk" % (PKG, version()))
    blob = ar([("debian-binary", b"2.0\n"), ("control.tar.gz", targz(lambda t: control(t, owner))),
               ("data.tar.gz", targz(data))])
    with open(path, "wb") as f:
        f.write(blob)
    return path


if __name__ == "__main__":
    print(build(sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "dist"),
                os.environ.get("CAMALERT_OWNER", "kevinrossnl")))
