"""The package in the image of a receiver: install, use, update from the feed, remove. What stays behind?"""
import io
import json
import re
import tarfile

import pytest
from dvb_testfarm.wait import wait_until

import build_feed
import build_ipk
import farm

pytestmark = [pytest.mark.image,
              pytest.mark.dut("kind=image", "opkg", "files", "enigma2.restart", "enigma2.python", impact="reversible")]

NAME = build_ipk.PKG
# What enigma2 and opkg change by themselves.
EXPECTED = re.compile(r"/var/volatile/tmp(/.*)?|/tmp/.*|/home/root/logs(/.*)?|/etc/enigma2/settings|/var/local/profile"
                      r"|/var/lib/opkg/(lists|status).*|/var/volatile/cache/opkg/.*|/etc/enigma2/(timers|epg).*")
# What the user made with CamAlert: like his settings, it is still there when he installs CamAlert again.
OF_THE_USER = re.compile(r"/etc/enigma2/camalert_cameras\.conf|/(home/root|media/hdd|media/usb)/camalert-settings\.json")
DEVICES = "/etc/enigma2/camalert_devices.conf"
MENU = """
from Components.PluginComponent import plugins
from Plugins.Plugin import PluginDescriptor
result = sorted(str(p.name) for p in plugins.getPlugins(PluginDescriptor.WHERE_PLUGINMENU))
"""


def package(version, tmp_path, more=()):
    """The package as tools/build_ipk.py makes it, with another version, and maybe a file that a later one lacks."""
    def data(tar):
        build_ipk.data(tar)
        for path, content in more:
            build_ipk.add(tar, "./%s/%s" % (build_ipk.DEST, path), content)

    def control(tar):
        text = io.BytesIO()
        with tarfile.open(fileobj=text, mode="w") as inner:
            build_ipk.control(inner, "kevinrossnl")
        text.seek(0)
        with tarfile.open(fileobj=text) as inner:
            for member in inner:
                content = inner.extractfile(member).read()
                if member.name.endswith("control"):
                    content = re.sub(rb"(?m)^Version: .*$", b"Version: " + version.encode(), content)
                build_ipk.add(tar, member.name, content, member.mode)

    path = tmp_path / ("%s_%s_all.ipk" % (NAME, version))
    path.write_bytes(build_ipk.ar([("debian-binary", b"2.0\n"), ("control.tar.gz", build_ipk.targz(control)),
                                   ("data.tar.gz", build_ipk.targz(data))]))
    return path


def opkg(dut, *words):
    done = dut.run(["opkg", *words], timeout=180)
    assert done.code == 0, done.stdout + done.stderr
    return done.stdout


def installed(dut):
    return dict(re.findall(r"^(Version|Status): (.*)$", dut.run(["opkg", "status", NAME]).stdout, re.M))


def restart(dut):
    """Stop enigma2 in the usual way and start it. An eTimer stops it: `dut.restart()` alone uses a delayed call of
    Twisted, and enigma2 can miss that one while nothing else happens."""
    dut.python("import builtins\nfrom enigma import eTimer, quitMainloop\n"
               "builtins.farm_timer = eTimer()\nbuiltins.farm_timer.callback.append(lambda: quitMainloop(3))\n"
               "builtins.farm_timer.start(300, True)")
    dut.wait_for_the_end(120)
    dut.restart(120)


def left_behind(before, after):
    return sorted(path for path in before.keys() | after.keys()
                  if before.get(path) != after.get(path) and not EXPECTED.fullmatch(path))


@pytest.fixture
def image(dut):
    """The image after its first start: it then finishes the packages it came with."""
    opkg(dut, "configure")
    restart(dut)
    return dut


def install(dut, path):
    dut.write("/tmp/camalert.ipk", path.read_bytes())
    return opkg(dut, "install", "/tmp/camalert.ipk")


def ask(fakes, path, **more):
    answer = fakes.ask("call", path=path, **{"method": "GET", **more})
    return json.loads(answer["text"]) if answer["status"] == 200 else answer


def use(dut, fakes):
    """Work with CamAlert as a user does: settings, https, a channel list, a backup, a camera on the screen."""
    assert ask(fakes, "setup", method="POST", body={"server": farm.GO2RTC, "camera": "front_door"})["result"] is True
    wait_until(lambda: ask(fakes, "status").get("result") is not None, 20, "the API")
    dut.python("""
from Plugins.Extensions.CamAlert import bouquet, server, settingsio
from Components.config import config
c = config.plugins.camalert
c.update_check.value = False
bouquet.update(True, lambda *a: None, lambda *a: None)
settingsio.backups().save(settingsio.current(), "enigma2", "import", None)
settingsio.export()
server.ensure_certificate()
""", 120)
    assert ask(fakes, "show", method="POST", body={"cam": "front_door", "sec": 60, "test": "1"})["result"] is True
    wait_until(lambda: fakes.frames("front_door") > 0, 30, "a picture")
    wait_until(lambda: dut.run(["test", "-e", "/etc/enigma2/userbouquet.camalert.tv"]).code == 0, 30, "the channel list")


def test_install_and_remove_without_using_it(image, tmp_path):
    dut = image
    names = dut.python(MENU)
    before = dut.files()
    said = install(dut, package("9.0.1", tmp_path))
    assert "Restart the GUI" in said
    restart(dut)
    assert "CamAlert" in dut.python(MENU)

    opkg(dut, "remove", NAME)
    restart(dut)
    assert dut.python(MENU) == names
    assert left_behind(before, dut.files()) == []
    # One line stays on purpose: it tells a next CamAlert that these settings are not from version 1.
    assert set(farm.stored(dut.read(farm.SETTINGS).decode())) <= {"foscam_enabled"}


def test_remove_after_using_it(image, fakes, tmp_path):
    dut = image
    before = dut.files()
    lists = dut.run(["cat", "/etc/enigma2/bouquets.tv"]).stdout.splitlines()
    install(dut, package("9.0.1", tmp_path))
    restart(dut)
    use(dut, fakes)
    dut.write(DEVICES, b"front_door|onvif|192.0.2.30:80|user|password\n")
    assert b"userbouquet.camalert.tv" in dut.read("/etc/enigma2/bouquets.tv")

    opkg(dut, "remove", NAME)
    restart(dut)
    assert dut.run(["cat", "/etc/enigma2/bouquets.tv"]).stdout.splitlines() == lists
    left = left_behind(before, dut.files())
    # bouquets.tv has the same lines (checked above); writing the channel list changed its line endings.
    assert [path for path in left if not OF_THE_USER.fullmatch(path) and path != "/etc/enigma2/bouquets.tv"] == []


def test_update_from_the_feed(image, fakes, tmp_path, tmp_path_factory):
    dut = image
    install(dut, package("9.0.1", tmp_path_factory.mktemp("old"), [("old_module.py", b"# only in the old version\n")]))
    restart(dut)
    use(dut, fakes)
    settings = farm.stored(dut.read(farm.SETTINGS).decode())
    channels = dut.read("/etc/enigma2/userbouquet.camalert.tv")
    bouquets = dut.read("/etc/enigma2/bouquets.tv")
    key = dut.read("/etc/enigma2/camalert.key")
    devices = b"front_door|onvif|192.0.2.30:80|user|password\n"
    dut.write(DEVICES, devices)
    assert settings["server"] == farm.GO2RTC

    feed = tmp_path / "feed"
    feed.mkdir()
    package("9.0.2", feed)
    build_feed.build(str(feed))
    dut.run(["mkdir", "-p", "/tmp/feed"])
    for file in feed.iterdir():
        dut.write("/tmp/feed/%s" % file.name, file.read_bytes())
    conf = dut.run(["sh", "-c", "cat /etc/opkg/arch.conf /etc/opkg/opkg.conf"]).stdout
    dut.write("/tmp/opkg.conf", (conf + "\nsrc/gz camalert file:///tmp/feed\noption lists_dir /tmp/lists\n").encode())
    opkg(dut, "-f", "/tmp/opkg.conf", "update")
    backups = dut.run(["ls", "/etc/enigma2/camalert-backups"]).stdout
    opkg(dut, "-f", "/tmp/opkg.conf", "upgrade", NAME)
    assert backups and dut.run(["ls", "/etc/enigma2/camalert-backups"]).stdout == backups, "the update removed the backups"

    assert installed(dut)["Version"] == "9.0.2"
    assert dut.run(["test", "-e", "%s/plugin.py" % farm.PLUGIN]).code == 0, "the update removed the plugin"
    assert dut.run(["test", "-e", "%s/old_module.py" % farm.PLUGIN]).code == 1, "a file of the old version is still there"
    restart(dut)
    wait_until(lambda: ask(fakes, "status").get("result") is not None, 30, "the API after the update")
    assert ask(fakes, "show", method="POST", body={"cam": "garden", "sec": 60, "test": "1"})["result"] is True
    after = farm.stored(dut.read(farm.SETTINGS).decode())
    assert {k: v for k, v in after.items() if k in settings} == settings
    assert dut.read("/etc/enigma2/userbouquet.camalert.tv") == channels
    assert dut.read("/etc/enigma2/bouquets.tv") == bouquets
    assert dut.read(DEVICES) == devices, "an update must keep the logins of the cameras"
    assert dut.read("/etc/enigma2/camalert.key") == key, "an update must keep the key: Home Assistant may trust it"


def test_install_again_after_removing(image, fakes, tmp_path):
    dut = image
    path = package("9.0.1", tmp_path)
    install(dut, path)
    restart(dut)
    use(dut, fakes)
    restart(dut)  # writes the settings
    opkg(dut, "remove", NAME)
    restart(dut)
    install(dut, path)
    restart(dut)
    wait_until(lambda: ask(fakes, "status").get("result") is not None, 30, "the API")
    assert farm.stored(dut.read(farm.SETTINGS).decode())["server"] == farm.GO2RTC


def test_every_module_loads_in_the_image(image, tmp_path):
    """The Python of the image, not the one of the pc."""
    dut = image
    install(dut, package("9.0.1", tmp_path))
    restart(dut)
    failed = dut.python("""
import importlib, pkgutil, traceback
import Plugins.Extensions.CamAlert as top
result = {}
for found in pkgutil.walk_packages(top.__path__, top.__name__ + "."):
    if ".locale" not in found.name:
        try:
            importlib.import_module(found.name)
        except Exception:
            result[found.name] = traceback.format_exc()[-300:]
""", 120)
    assert failed == {}
