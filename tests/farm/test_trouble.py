"""Cameras that do not answer, answer slowly, or send something that is no picture."""
import time

import pytest
from dvb_testfarm.wait import wait_until

import farm

pytestmark = pytest.mark.dut("enigma2.python", "kind=pc", impact="reversible")
UNREACHABLE = "Camera not reachable"


def slowest_answer(camalert, seconds):
    """How long enigma2 lets us wait at most, during this time. A network call in its main loop shows here."""
    slowest, end = 0, time.monotonic() + seconds
    while time.monotonic() < end:
        began = time.monotonic()
        camalert.dut.python("result = 1")
        slowest = max(slowest, time.monotonic() - began)
    return slowest


def test_camera_that_is_gone_and_comes_back(camalert, screens):
    camalert.start()
    camalert.fakes.cameras(unreachable=["front_door"])
    camalert.show("front_door", sec="120")
    window = camalert.wait_for_window(lambda w: w["error"] == UNREACHABLE)
    assert window["title"] == "Front door - camera not reachable"
    screens.picture("not reachable")

    camalert.fakes.cameras(unreachable=[])
    window = camalert.wait_for_window(lambda w: w["error"] is None)
    assert window["title"] == "Front door"
    assert farm.share_of_colour(screens.picture("back again"), window["box"], "front_door") > 0.7


def test_camera_that_goes_away_while_it_is_shown(camalert):
    camalert.start()
    camalert.show("front_door", sec="120")
    camalert.wait_for_window(lambda w: w["error"] is None)
    camalert.fakes.cameras(unreachable=["front_door"])
    camalert.wait_for_window(lambda w: w["error"] == UNREACHABLE)


def test_slow_camera(camalert, screens):
    camalert.start()
    camalert.fakes.cameras(latency=6)
    camalert.show("front_door", sec="120")
    camalert.wait_for_window(lambda w: w["error"] == "Loading picture...", timeout=3)
    screens.picture("still loading")
    assert slowest_answer(camalert, 4) < 3, "enigma2 stood still while it waited for the camera"
    window = camalert.wait_for_window(lambda w: w["error"] is None)
    assert farm.share_of_colour(screens.picture("the picture"), window["box"], "front_door") > 0.7


def test_camera_that_never_answers(camalert):
    camalert.start()
    camalert.fakes.cameras(hang=True)
    camalert.show("front_door", sec="120")
    assert slowest_answer(camalert, 4) < 3, "enigma2 stood still while it waited for the camera"
    camalert.wait_for_window(lambda w: w["error"] == UNREACHABLE, timeout=30)


@pytest.mark.parametrize("mode", ["photo", "notify"])
@pytest.mark.parametrize("kind", ["cut off", "empty", "garbage", "web page"])
def test_broken_picture(camalert, screens, kind, mode):
    """The viewer must see that something is wrong, not an empty window."""
    camalert.start()
    camalert.fakes.cameras(broken={"front_door": kind})
    camalert.show("front_door", mode=mode, sec="120")
    name = "window" if mode == "photo" else "notice"
    wait_until(lambda: camalert.fakes.frames("front_door") >= (3 if mode == "photo" else 1), 60, "a broken picture")
    time.sleep(1)  # nothing more to wait for: the test is about what stays on the display
    screens.picture("a broken picture")
    window = camalert.window(name)
    drawn = farm.share_of_colour(screens.picture(), window["box"], "front_door")
    assert window["error"] == UNREACHABLE or drawn > 0.05, "an empty window, without a word about it"

    camalert.fakes.cameras(broken={})
    if mode == "photo":
        camalert.wait_for_window(lambda w: w["error"] is None)
        wait_until(lambda: farm.share_of_colour(screens.picture(), window["box"], "front_door") > 0.7, 10, "a picture")


def test_broken_picture_among_others(camalert, screens):
    camalert.start()
    camalert.fakes.cameras(broken={"garden": "garbage"}, unreachable=["driveway"])
    camalert.show("front_door,garden,driveway", sec="120")
    window = camalert.wait_for_window(lambda w: w["tiles"][2] == UNREACHABLE and w["tiles"][0] is None)
    wait_until(lambda: camalert.fakes.frames("garden") >= 3, 60, "the broken picture")
    window = camalert.window()
    screens.picture("one good, one broken, one gone")
    assert window["tiles"] == [None, UNREACHABLE, UNREACHABLE]


def test_no_go2rtc_at_all(camalert, screens):
    camalert.start(server="http://127.0.0.1:1")
    camalert.show("front_door", sec="120")
    camalert.wait_for_window(lambda w: w["error"] == UNREACHABLE)
    mosaic = camalert.api("mosaic", "POST")
    assert mosaic["status"] == 200
    settings = farm.Settings(camalert)
    settings.go_to("camera")
    settings.now.press("ok")
    said = screens.wait_for("message").read().texts["text"]
    assert said.startswith("Could not reach go2rtc")


def test_unknown_camera(camalert):
    camalert.start()
    wait_until(lambda: camalert.api("cameras")["status"] == 200, 10, "the cameras")
    answer = camalert.show("no_such_camera")
    assert answer["result"] is False
    assert camalert.window() is None


def test_diagnostics_with_everything_wrong(camalert, screens):
    camalert.start(server="http://127.0.0.1:1", mqtt_enabled="true", mqtt_host="127.0.0.1", mqtt_port="1")
    settings = farm.Settings(camalert)
    menu = settings.now.press("menu", opens="choice list")
    menu.press("down", "ok")
    shown = screens.wait_for("camalert diagnostics")
    wait_until(lambda: "go2rtc not reachable" in shown.read().texts["text"], 15, "the diagnostics")
    assert "MQTT not connected" in shown.read().texts["text"]
    shown.picture("the diagnostics")
