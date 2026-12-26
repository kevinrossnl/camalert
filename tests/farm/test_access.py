"""Who may use the API: a wrong token, no token, and what stays secret."""
import json

import pytest


pytestmark = pytest.mark.dut("enigma2.python", "kind=pc", impact="reversible")
TOKEN = "token-of-this-test"
ROUTES = ["status", "cameras", "show?cam=front_door", "hide", "mosaic", "tour", "events", "log", "metrics", "settings_export"]


@pytest.mark.parametrize("given", [None, "", "wrong", TOKEN[:-1], TOKEN + "x", TOKEN.upper(), "tök€n"],
                         ids=["none", "empty", "wrong", "too short", "too long", "capitals", "letters"])
def test_wrong_token(camalert, given):
    camalert.start(token=TOKEN)
    for method in ("GET", "POST"):
        for route in ROUTES:
            if given and not given.isascii():
                from urllib.parse import quote
                path = "%s%stoken=%s" % (route, "&" if "?" in route else "?", quote(given))
                answer = camalert.api(path, method)
            else:
                answer = camalert.api(route, method, token=given)
            assert answer["status"] in (403, 429), (method, route, answer)
            assert TOKEN not in answer["text"]
    assert camalert.window() is None
    assert camalert.api("status", token=TOKEN)["status"] in (200, 429)


def test_right_token(camalert):
    camalert.start(token=TOKEN)
    answer = camalert.api("show", "POST", token=TOKEN, cam="front_door", test="1")
    assert json.loads(answer["text"])["result"] is True
    camalert.wait_for_window(lambda w: w["error"] is None)


def test_secrets_stay_out_of_answers_and_logs(camalert):
    secrets = {"token": TOKEN, "mqtt_password": "password-of-this-test", "ha_webhook_secret": "secret-of-this-test"}
    camalert.start(server="http://%s:%s@127.0.0.1:1984" % ("viewer", "camera-password"), mqtt_enabled="true", mqtt_host="127.0.0.1",
                   mqtt_port="1", log_level="verbose", **secrets)
    camalert.api("show?cam=front_door&token=%s" % TOKEN)
    camalert.wait_for_window(lambda w: w["error"] is not None or w["error"] is None)
    camalert.fakes.cameras(fail=True)
    camalert.wait_for_window(lambda w: w["error"] is not None)
    texts = {route: camalert.api(route, token=TOKEN)["text"]
             for route in ("status", "events", "log", "metrics", "report", "settings_export", "cameras")}
    texts["exported settings"] = camalert.dut.read(camalert.python(
        "from Plugins.Extensions.CamAlert import settingsio\nresult = settingsio.export()")).decode()
    texts["log of CamAlert"] = "\n".join(camalert.log())
    texts["log of enigma2"] = camalert.dut.read("/tmp/enigma2.log").decode("utf-8", "replace")
    found = [(where, secret) for where, text in texts.items()
             for secret in [*secrets.values(), "camera-password"] if secret in text]
    assert found == []


def test_switched_off(camalert):
    camalert.start(enabled="true")
    camalert.python("c.enabled.value = False")
    answer = camalert.api("show", "POST", cam="front_door", test="1")
    assert json.loads(answer["text"]) == {"result": False, "error": "disabled"}
    assert camalert.window() is None
