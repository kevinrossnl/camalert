"""MQTT: Home Assistant and Frigate over the broker, no broker at all, a wrong password, and a broker that restarts."""
import json
import time

import pytest
from dvb_testfarm.wait import wait_until

import farm

pytestmark = pytest.mark.dut("enigma2.python", "kind=pc", impact="reversible")


def seen(camalert):
    return camalert.fakes.ask("broker_seen")


def start(camalert, user=None, password=None, **settings):
    port = camalert.fakes.ask("broker_start", user=user, password=password)
    camalert.start(mqtt_enabled="true", mqtt_host="127.0.0.1", mqtt_port=port, **settings)
    return port


def topic(camalert, name):
    return next(t for t in seen(camalert)["retained"] if t.endswith("/availability")).replace("availability", name)


def online(camalert):
    return any(t.endswith("/availability") and p == "online" for t, p in seen(camalert)["retained"].items())


def test_home_assistant_over_mqtt(camalert):
    start(camalert, "viewer", "right-password", mqtt_user="viewer", mqtt_password="right-password")
    wait_until(lambda: online(camalert), 15, "CamAlert at the broker")
    wait_until(lambda: any(t.startswith("homeassistant/") for t in seen(camalert)["retained"]), 15, "the discovery")
    found = {t: p for t, p in seen(camalert)["retained"].items() if t.startswith("homeassistant/")}
    assert all(json.loads(p) for p in found.values())
    assert sum("garden" in t for t in found) >= 1

    show, state = topic(camalert, "show"), topic(camalert, "state")
    camalert.fakes.ask("broker_publish", topic=show, payload=json.dumps({"cam": "garden", "sec": 60}))
    camalert.wait_for_window(lambda w: w["camera"] == "garden" and w["error"] is None)
    wait_until(lambda: seen(camalert)["retained"][state] == "garden", 5, "the state")
    camalert.fakes.ask("broker_publish", topic=topic(camalert, "hide"), payload="")
    camalert.wait_until_gone()
    wait_until(lambda: seen(camalert)["retained"][state] == "none", 5, "the state")


@pytest.mark.parametrize("payload", ["", "{", "[]", "null", "42", '{"cam": 5}', '{"cam": null, "sec": "x"}',
                                     '{"cam": "garden", "sec": -1}', "\x00\x01", "x" * 70000],
                         ids=["empty", "half", "list", "null", "number", "number as camera", "no camera", "negative",
                              "control letters", "long"])
def test_strange_messages(camalert, payload):
    start(camalert)
    wait_until(lambda: online(camalert), 15, "CamAlert at the broker")
    for name in ("show", "mosaic", "dnd/set", "hide"):
        camalert.fakes.ask("broker_publish", topic=topic(camalert, name), payload=payload)
    camalert.fakes.ask("broker_publish", topic=topic(camalert, "dnd/set"), payload="OFF")
    camalert.fakes.ask("broker_publish", topic=topic(camalert, "show"), payload="driveway")
    camalert.wait_for_window(lambda w: w["camera"] == "driveway")
    assert len(seen(camalert)["connects"]) == 1, "CamAlert lost its connection to the broker"


def test_frigate_sees_a_person(camalert):
    start(camalert, frigate_enabled="true", frigate_map="", frigate_labels="person")
    wait_until(lambda: online(camalert), 15, "CamAlert at the broker")
    event = {"id": "1.2-abc", "camera": "garden", "label": "person", "top_score": 0.9, "score": 0.9,
             "false_positive": False, "start_time": time.time(), "end_time": None, "stationary": False}
    camalert.fakes.ask("broker_publish", topic="frigate/events",
                       payload=json.dumps({"type": "new", "before": event, "after": event}))
    window = camalert.wait_for_window(lambda w: w["camera"] == "garden")
    assert "Person" in window["title"]


def test_no_broker(camalert):
    camalert.start(mqtt_enabled="true", mqtt_host="127.0.0.1", mqtt_port="1")
    camalert.show("front_door", sec="60")
    camalert.wait_for_window(lambda w: w["error"] is None)
    assert camalert.status()["mqtt"] is False
    time.sleep(10)
    tries = [line for line in camalert.log() if "MQTT connection failed" in line]
    assert 1 <= len(tries) <= 8


def test_wrong_password(camalert):
    start(camalert, "viewer", "right-password", mqtt_user="viewer", mqtt_password="wrong-password")
    wait_until(lambda: any("MQTT connection refused" in line for line in camalert.log()), 15, "a line in the log")
    time.sleep(10)
    assert camalert.status()["mqtt"] is False
    assert len(seen(camalert)["connects"]) <= 8, "CamAlert keeps knocking without a pause"
    assert not any("wrong-password" in line for line in camalert.log())


def test_broker_that_restarts(camalert):
    port = start(camalert)
    wait_until(lambda: online(camalert), 15, "CamAlert at the broker")
    camalert.fakes.ask("broker_stop")
    wait_until(lambda: camalert.status()["mqtt"] is False, 10, "CamAlert to notice")
    camalert.fakes.ask("broker_start", port=port)
    wait_until(lambda: camalert.status()["mqtt"] is True, 30, "CamAlert to come back")
    camalert.fakes.ask("broker_publish", topic=topic(camalert, "show"), payload="garden")
    camalert.wait_for_window(lambda w: w["camera"] == "garden")


def test_new_broker_in_the_settings(camalert):
    """The settings screen starts MQTT again, without a restart of enigma2."""
    camalert.start(mqtt_enabled="true", mqtt_host="127.0.0.1", mqtt_port="1")
    port = camalert.fakes.ask("broker_start")
    settings = farm.Settings(camalert)
    settings.open_section("home_assistant")
    settings.go_to("mqtt_port")
    settings.now.press(*"%05d" % port)
    assert settings.value("mqtt_port") == port
    settings.back("green")
    settings.now.press("green")
    wait_until(lambda: online(camalert), 15, "CamAlert at the new broker")


def test_new_frigate_settings_without_a_restart(camalert):
    """Switching Frigate on in the settings must work at once: its events come over the open connection."""
    start(camalert)
    wait_until(lambda: online(camalert), 15, "CamAlert at the broker")
    settings = farm.Settings(camalert)
    settings.open_section("triggers")
    settings.go_to("frigate_enabled")
    settings.now.press("right")
    settings.back("green")
    settings.now.press("green")
    wait_until(lambda: not settings.main.is_open(), 10, "the settings to close")
    time.sleep(3)
    event = {"id": "1.2-abc", "camera": "garden", "label": "person", "top_score": 0.9, "score": 0.9,
             "false_positive": False, "start_time": time.time(), "end_time": None, "stationary": False}
    camalert.fakes.ask("broker_publish", topic="frigate/events",
                       payload=json.dumps({"type": "new", "before": event, "after": event}))
    camalert.wait_for_window(lambda w: w["camera"] == "garden", timeout=8)
