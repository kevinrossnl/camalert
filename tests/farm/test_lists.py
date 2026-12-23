"""The lists with cameras in the settings, the channel list, and the first-start wizard."""
import pytest
from dvb_testfarm.wait import wait_until

import farm

pytestmark = pytest.mark.dut("enigma2.python", "kind=pc", impact="reversible")


def choose(screens, text):
    """Go to this line of the list that is open, and press OK."""
    shown = screens.wait_for("choice list")
    for _ in range(shown.read().rows + 1):
        if (shown.read().selected or "").startswith(text):
            shown.press("ok")
            return
        shown.press("down")
    raise AssertionError("%r is not in the list; it ends with %r" % (text, shown.read().selected))


def open_on(camalert, section, sid):
    settings = farm.Settings(camalert)
    if section:
        settings.open_section(section)
    settings.go_to(sid)
    settings.now.press("ok")
    return settings


def save(settings, section):
    settings.now = settings.screens.wait_for("camalert settings")
    if section:
        settings.back("green")
    settings.now.press("green")
    wait_until(lambda: not settings.main.is_open(), 10, "the settings to close")


def test_default_camera(camalert, screens):
    camalert.start()
    settings = open_on(camalert, None, "camera")
    screens.wait_for("choice list").picture("the cameras")
    choose(screens, "Garden")
    save(settings, None)
    assert camalert.stored()["camera"] == "garden"
    camalert.show()
    camalert.wait_for_window(lambda w: w["camera"] == "garden")


def test_leaving_a_list_changes_nothing(camalert, screens):
    camalert.start()
    settings = open_on(camalert, None, "camera")
    screens.wait_for("choice list").press("exit")
    save(settings, None)
    assert camalert.stored()["camera"] == "front_door"


@pytest.mark.parametrize("sid", ["mosaic", "radio_cameras"])
def test_several_cameras(camalert, screens, sid):
    camalert.start(radio_view="grid")
    section = farm.schema.BY_ID[sid].section
    settings = open_on(camalert, section, sid)
    for name in ("Driveway", "Front door"):
        choose(screens, name)
        wait_until(lambda: name in screens.wait_for("choice list").read().title
                   or any(name in t for t in screens.current().read().texts.values()), 5, "the next question")
    choose(screens, "Done")
    save(settings, section)
    assert camalert.stored()[sid] == "driveway,front_door"


def test_own_name_of_a_camera(camalert, screens):
    camalert.start()
    settings = open_on(camalert, "general", "titles")
    choose(screens, "garden")
    board = screens.wait_for("text input")
    camalert.python("session.current_dialog['text'].setText('Tuin: achter, \\u00e9\\u00e9n')")
    board.press("green")
    save(settings, "general")
    camalert.restart()
    camalert.show("garden", sec="60")
    window = camalert.wait_for_window(lambda w: w["error"] is None)
    assert window["title"].startswith("Tuin") and window["title"].endswith("\u00e9\u00e9n")


@pytest.mark.parametrize("sid, line, stored", [("orientation", "upside down", "garden=flip"),
                                               ("refresh", "every 5 seconds", "garden=5")])
def test_setting_per_camera(camalert, screens, sid, line, stored):
    camalert.start()
    settings = open_on(camalert, "display", sid)
    choose(screens, "Garden")
    choose(screens, line)
    save(settings, "display")
    assert camalert.stored()[sid] == stored
    camalert.show("garden", sec="60")
    window = camalert.wait_for_window(lambda w: w["error"] is None)
    assert farm.share_of_colour(screens.picture("the window"), window["box"], "garden") > 0.7


def test_go2rtc_without_cameras(camalert, screens):
    camalert.start()
    camalert.fakes.cameras(empty=True)
    open_on(camalert, None, "camera")
    assert screens.wait_for("message").read().texts["text"] == "go2rtc has no cameras configured."


@pytest.mark.parametrize("sid", ["titles", "orientation", "refresh", "mosaic", "radio_cameras"])
def test_other_lists_without_cameras(camalert, screens, sid):
    """OK must not do nothing at all: the viewer has to know why no list opens."""
    camalert.start(radio_view="grid")
    camalert.fakes.cameras(empty=True)
    asked = len(camalert.fakes.ask("cameras_asked"))
    settings = open_on(camalert, farm.schema.BY_ID[sid].section, sid)
    wait_until(lambda: len(camalert.fakes.ask("cameras_asked")) > asked, 10, "the question for the cameras")
    screens.wait_for("message", timeout=5)
    assert settings


def test_channel_list(camalert, screens):
    camalert.start(picons="true")
    camalert.dut.write("/etc/enigma2/bouquets.tv", b'#NAME Bouquets (TV)\n#SERVICE 1:7:1:0:0:0:0:0:0:0:FROM BOUQUET '
                       b'"userbouquet.favourites.tv" ORDER BY bouquet\n')
    settings = farm.Settings(camalert)
    settings.now.press("yellow")
    said = screens.wait_for("message")
    assert said.read().texts["text"] == "Channel list 'Cameras' with 4 cameras created."
    said.press("ok")
    channels = camalert.dut.read("/etc/enigma2/userbouquet.camalert.tv").decode()
    assert channels.count("#SERVICE") == 4 and "rtspt%3a//127.0.0.1%3a8554/garden" in channels
    bouquets = camalert.dut.read("/etc/enigma2/bouquets.tv").decode()
    assert "userbouquet.favourites.tv" in bouquets and bouquets.count("userbouquet.camalert.tv") == 1

    settings.now = screens.wait_for("camalert settings")
    settings.now.press("yellow")
    screens.wait_for("message")
    assert camalert.dut.read("/etc/enigma2/bouquets.tv").decode() == bouquets


def test_first_start(camalert, screens):
    """The wizard: no go2rtc found, type its address, choose a camera, see it, done."""
    camalert.start(server="", camera="", wizard_done="false")
    camalert.watch_tv()
    camalert.dut.python("from Plugins.Extensions.CamAlert.plugin import main\nmain(session)")
    screens.wait_for("choice list", timeout=60).picture("nothing found")
    found = screens.current().read()
    if not (found.selected or "").startswith("http"):
        choose(screens, "Enter the address yourself")
        board = screens.wait_for("text input")
        camalert.python("session.current_dialog['text'].setText('127.0.0.1')")
        board.press("green")
    else:
        choose(screens, "http")
    wait_until(lambda: "Which camera" in str(screens.wait_for("choice list").read()), 15, "the cameras")
    choose(screens, "garden")
    right = screens.wait_for("message")
    camalert.wait_for_window(lambda w: w["camera"] == "garden" and w["error"] is None)
    right.picture("is this the right camera?")
    right.press("ok")
    wait_until(lambda: "test notification" in str(screens.wait_for("message").read()), 10, "the next question")
    screens.wait_for("message").press("ok")
    camalert.wait_for_window(lambda n: n["error"] is None, name="notice")
    wait_until(lambda: "Ready!" in str(screens.wait_for("message").read()), 10, "the end")
    stored = camalert.stored()
    assert (stored["server"], stored["camera"], stored["wizard_done"]) == (farm.GO2RTC, "garden", "True")


def test_leaving_the_wizard(camalert, screens):
    camalert.start(server="", camera="", wizard_done="false")
    camalert.watch_tv()
    camalert.dut.python("from Plugins.Extensions.CamAlert.plugin import main\nmain(session)")
    screens.wait_for("choice list", timeout=60).press("exit")
    screens.wait_for("camalert settings").close()
    assert camalert.stored()["wizard_done"] == "True"
