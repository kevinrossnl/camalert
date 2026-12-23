"""Showing a camera: the window with its picture, notifications, several cameras, and the keys."""
import json

import pytest
from dvb_testfarm.wait import wait_until

import farm

pytestmark = pytest.mark.dut("enigma2.python", "kind=pc", impact="reversible")


def has_picture(window):
    return window["error"] is None


def test_window_with_a_picture_that_refreshes_and_closes(camalert, screens):
    camalert.start()
    assert camalert.show("front_door", sec="20")["result"] is True
    window = camalert.wait_for_window(has_picture)

    assert (window["kind"], window["camera"], window["title"]) == ("PhotoWindow", "front_door", "Front door")
    assert farm.share_of_colour(screens.picture("the window"), window["box"], "front_door") > 0.7
    first = camalert.fakes.frames("front_door")
    wait_until(lambda: camalert.fakes.frames("front_door") > first + 1, 15, "a fresh picture")
    camalert.wait_until_gone()
    assert farm.share_of_colour(screens.picture("after it"), window["box"], "front_door") < 0.05


@pytest.mark.parametrize("size", ["small", "medium", "large"])
@pytest.mark.parametrize("position", ["top_right", "top_left", "bottom_right", "bottom_left"])
def test_place_and_size(camalert, screens, position, size):
    camalert.start(position=position, size=size, text_size="xlarge", title_size="large")
    camalert.show("garden", priority="alarm", sec="60")
    x, y, w, h = camalert.wait_for_window(has_picture)["box"]

    assert x >= 0 and y >= 0 and x + w <= 1280 and y + h <= 720
    assert (x + w / 2 > 640) == position.endswith("right") and (y + h / 2 > 360) == position.startswith("bottom")
    assert farm.share_of_colour(screens.picture("the window"), (x, y, w, h), "garden") > 0.5


def test_hide(camalert):
    camalert.start()
    camalert.show("front_door", sec="0")
    camalert.wait_for_window(has_picture)
    assert camalert.status()["screen"] == "photo"
    assert camalert.api("hide", "POST")["status"] == 200
    camalert.wait_until_gone(timeout=5)


def test_notification_with_a_picture(camalert, screens):
    camalert.start()
    before = camalert.watch_tv()
    camalert.show("driveway", mode="notify", priority="high", label="Person", sec="6")
    notice = camalert.wait_for_window(has_picture, name="notice")

    assert notice["title"] == "Camera: Person · Driveway  ·  High"
    assert farm.share_of_colour(screens.picture("the notification"), notice["box"], "driveway") > 0.7
    assert before.is_open(), "a notification must not take the remote control"
    camalert.wait_until_gone("notice")


def test_keys_of_the_window(camalert, screens):
    camalert.start()
    main = camalert.watch_tv()
    camalert.show("front_door", sec="60")
    camalert.wait_for_window(has_picture)
    wait_until(lambda: camalert.python("result = len(ctl._names)") == 4, 10, "the list of cameras")

    main.press("right")
    camalert.wait_for_window(lambda w: w["camera"] != "front_door")
    main.press("left")
    window = camalert.wait_for_window(lambda w: w["camera"] == "front_door" and w["title"] == "Front door")
    wait_until(lambda: farm.share_of_colour(screens.picture(), window["box"], "front_door") > 0.7, 10, "its picture")
    main.press("exit")
    camalert.wait_until_gone(timeout=5)
    assert main.is_open()


def test_colour_key_goes_to_home_assistant(camalert, screens):
    camalert.start(ha_webhook="http://127.0.0.1:8123/api/webhook/farm", ha_webhook_secret="signing-key-of-the-test")
    camalert.show("front_door", sec="60")
    camalert.wait_for_window(has_picture)
    screens.current().press("green")

    wait_until(lambda: camalert.fakes.ask("home_received"), 10, "the webhook")
    [got] = camalert.fakes.ask("home_received")
    said = json.loads(got["body"])
    assert got["path"] == "/api/webhook/farm"
    assert (said["camera"], said["button"]) == ("front_door", "green")
    assert "signing-key-of-the-test" not in got["body"]


def test_three_cameras_in_one_window(camalert, screens):
    camalert.start()
    camalert.show("front_door,garden,driveway", sec="60")
    window = camalert.wait_for_window(lambda w: w["tiles"] == [None] * 3)
    assert window["kind"] == "StripWindow"
    png = screens.picture("three cameras")
    for camera in ("front_door", "garden", "driveway"):
        assert farm.share_of_colour(png, window["box"], camera) > 0.15


def test_mosaic(camalert, screens):
    camalert.start()
    wait_until(lambda: camalert.fakes.ask("call", method="GET", path="cameras")["status"] == 200, 10, "the cameras")
    mosaic = screens.open("camalert mosaic")

    def all_there():
        png = screens.picture()
        return all(farm.share_of_colour(png, (0, 0, 1280, 720), camera) > 0.15 for camera in farm.CAMERAS)

    wait_until(all_there, 20, "four pictures")
    assert mosaic.read().cut_off == []
    mosaic.picture("the mosaic")
    mosaic.close()


def test_tour(camalert, screens):
    camalert.start(tour_interval="3")
    tour = screens.open("camalert tour")
    camera = "result = session.current_dialog.current_camera()"
    first = camalert.python(camera)
    wait_until(lambda: camalert.python(camera) != first, 10, "the next camera")
    tour.press("ok")  # hold
    held = camalert.python(camera)
    wait_until(lambda: farm.share_of_colour(screens.picture(), (0, 100, 1280, 620), held) > 0.9, 10, "its picture")
    tour.picture("the tour")
    assert camalert.python(camera) == held
    tour.press("left")
    assert camalert.python(camera) != held
    tour.close()


def test_do_not_disturb(camalert):
    camalert.start(dnd="true")
    assert camalert.show("front_door")["result"] is False
    assert camalert.window() is None
    camalert.show("front_door", priority="alarm")
    camalert.wait_for_window(has_picture)


def test_one_after_the_other_quickly(camalert, screens):
    """Twenty requests in a row, as with several sensors at once: one window stays, with the last camera."""
    camalert.start(max_windows="1")
    for number in range(20):
        camalert.show(list(farm.CAMERAS)[number % 4], sec="60", mode="photo")
    window = camalert.wait_for_window(lambda w: w["camera"] == "back_door" and has_picture(w))
    wait_until(lambda: farm.share_of_colour(screens.picture(), window["box"], "back_door") > 0.7, 10, "its picture")
    camalert.api("hide", "POST")
    camalert.wait_until_gone()
    assert camalert.status()["screen"] in (None, "none")
