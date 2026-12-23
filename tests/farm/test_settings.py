"""Every settings screen: open it, change every setting with the remote control, save, and read it back after a restart."""
import pytest
from dvb_testfarm.wait import wait_until

import farm
from farm import schema, settingsui

pytestmark = pytest.mark.dut("enigma2.python", "kind=pc", impact="reversible")

# Everything that hides other settings is on, so every setting can be reached.
ALL_ON = {name: "true" for name in ("limit_hours", "mqtt_enabled", "frigate_enabled", "foscam_enabled", "unifi_enabled",
                                    "all_settings")}
ALL_ON["radio_view"] = "grid"
SECTIONS = [None] + settingsui.sections("enigma2")
# Shown only in another display mode, with another camera source or with https (settingsui.DEPENDS, HTTPS_ONLY).
OTHERWISE_HIDDEN = {"live_return": {"mode": "live"}, "live_volume": {"mode": "live"},
                    "verify_ssl": {"server": "https://127.0.0.1:1984"}}
# These open a list with cameras; test_lists.py changes them.
WITH_A_LIST = {"camera", "mosaic", "radio_cameras", "titles", "orientation", "refresh"}


@pytest.mark.parametrize("section", SECTIONS, ids=lambda s: s or "first screen")
def test_change_save_and_read_back(camalert, section):
    camalert.start(**ALL_ON)
    settings = farm.Settings(camalert)
    if section:
        settings.open_section(section)
    ids = [sid for sid in farm.of_section(section) if sid not in WITH_A_LIST and sid not in OTHERWISE_HIDDEN]
    assert set(ids) <= {row[0] for row in settings.rows()}

    changed = {sid: settings.change(sid) for sid in ids}

    if section:
        settings.back("green")
    settings.now.press("green")
    wait_until(lambda: not settings.main.is_open(), 10, "the settings to close")
    camalert.restart()
    again = {sid: settings.value(sid) for sid in ids}
    assert again == changed


@pytest.mark.parametrize("sid", sorted(OTHERWISE_HIDDEN))
def test_a_setting_that_only_shows_with_another_one(camalert, sid):
    camalert.start(**{**ALL_ON, **OTHERWISE_HIDDEN[sid]})
    settings = farm.Settings(camalert)
    settings.open_section(schema.BY_ID[sid].section)

    new = settings.change(sid)

    settings.back("green")
    settings.now.press("green")
    wait_until(lambda: not settings.main.is_open(), 10, "the settings to close")
    camalert.restart()
    assert settings.value(sid) == new


def test_every_setting_is_in_one_of_these_tests():
    known = set(OTHERWISE_HIDDEN) | WITH_A_LIST | {sid for section in SECTIONS for sid in farm.of_section(section)}
    assert {s.id for s in schema.for_platform("enigma2") if s.level != "internal"} == known


@pytest.mark.parametrize("section", SECTIONS, ids=lambda s: s or "first screen")
def test_cancel_undoes_everything(camalert, section):
    camalert.start(**ALL_ON)
    before = camalert.stored()
    settings = farm.Settings(camalert)
    if section:
        settings.open_section(section)
    ids = [sid for sid in farm.of_section(section) if sid not in WITH_A_LIST and sid not in OTHERWISE_HIDDEN]
    old = {sid: settings.value(sid) for sid in ids}
    for sid in ids:
        settings.change(sid)

    if section:
        settings.back("red")
    else:
        settings.now.press("red")
        wait_until(lambda: not settings.main.is_open(), 10, "the settings to close")

    assert {sid: settings.value(sid) for sid in ids} == old
    assert camalert.stored() == before


def test_values_that_are_broken_in_the_file(camalert):
    """Broken by hand or written by another version: CamAlert still starts, with a value that exists."""
    camalert.start(duration="abc", mode="hologram", http_port="many", from_time="late", foscam_interval="-3", size="")
    settings = farm.Settings(camalert)
    for sid in ("duration", "foscam_interval"):
        assert schema.BY_ID[sid].min <= settings.value(sid) <= schema.BY_ID[sid].max
    for sid in ("mode", "size"):
        assert settings.value(sid) in schema.BY_ID[sid].choices
    assert settings.value("http_port") == 8099
    assert settings.value("from_time") == [7, 0]


def test_export_import_and_undo(camalert, screens):
    camalert.start(duration="45", token="secret-of-the-test")
    settings = farm.Settings(camalert)

    def menu():
        return settings.now.press("menu", opens="choice list")

    def choose(screen, text):
        """Move to this line of a choice list and press OK."""
        for _ in range(screen.read().rows):
            if screen.read().selected == text:
                break
            screen.press("down")
        assert screen.read().selected == text
        screen.press("ok")

    choose(menu(), "Export settings")
    choose(screens.wait_for("choice list"), "Without passwords and access token")
    said = screens.wait_for("message")
    text = said.read().texts["text"]
    said.press("ok")
    path = text.rsplit(" ", 1)[-1]
    exported = camalert.dut.read(path).decode()
    assert '"duration": 45' in exported and "secret-of-the-test" not in exported

    camalert.dut.write(path, exported.replace('"duration": 45', '"duration": 90').encode())
    settings.now = screens.wait_for("camalert settings")
    choose(menu(), "Import settings")
    screens.wait_for("message").press("ok")
    wait_until(lambda: settings.value("duration") == 90, 10, "the import")
    screens.wait_for("message").press("ok")
    assert camalert.stored()["duration"] == "90"
    assert settings.value("token") == "secret-of-the-test"

    settings.now = screens.wait_for("camalert settings")
    choose(menu(), "Undo the last import")
    screens.wait_for("message").press("ok")
    wait_until(lambda: settings.value("duration") == 45, 10, "the undo")
