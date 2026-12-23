"""The Enigma2 HTTP API adapter (server.Api.render -> camalert_core.api) driven through e2fake with a fake
Twisted request (#30).

The endpoint-by-endpoint behaviour is in tests/contract/test_http_contract.py (same table for Enigma2 and Kodi);
this file checks what only the Twisted adapter does: headers, the threaded camera list, POST bodies, errors.
"""
import unittest

import _paths  # noqa: F401
from enigma2.harness import e2fake
from contract.adapters import Enigma2Adapter, FakeTwistedRequest, Request
from fakes.controller import RecordingController


class TestEnigma2Server(unittest.TestCase):
    def setUp(self):
        self.a = Enigma2Adapter("openatv")

    def tearDown(self):
        self.a.close()

    def test_json_header_and_answer(self):
        ans = self.a.call(Request("/camalert/hide"))
        self.assertEqual((ans.code, ans.content_type, ans.body), (200, "application/json", {"result": True, "action": "hide"}))
        self.assertEqual(ans.ctl.calls, [("hide",)])

    def test_cameras_are_listed_in_a_thread(self):
        self.a.server.all_camera_names = lambda: ["front_door", "garden"]
        self.a.server.camera_urls = lambda n: ("rtsp://x/%s" % n, "http://x/%s.jpg" % n, n.title())
        ctl = RecordingController()
        ans = self.a.call(Request("/camalert/cameras"), ctl)
        self.assertEqual(ans.body["cameras"][1], {"name": "garden", "title": "Garden", "snapshot": True})
        self.assertEqual(ctl._names, ["front_door", "garden"])

    def test_camera_list_failure(self):
        def broken():
            raise OSError("down")
        self.a.server.all_camera_names = broken
        ans = self.a.call(Request("/camalert/cameras"))
        self.assertEqual(ans.body, {"result": False, "error": "camera source not reachable"})

    def test_post_form_and_headers(self):
        ans = self.a.call(Request("/camalert/show", {"cam": "garden"}, method="POST"))
        self.assertEqual((ans.code, ans.body["action"]), (200, "show"))
        self.assertNotIn("deprecation", ans.headers)
        ans = self.a.call(Request("/camalert/show", {"cam": "garden"}))
        self.assertEqual(ans.headers.get("deprecation"), "true")
        tw = FakeTwistedRequest(Request("/camalert/hide", method="POST"))
        self.a.display.Controller.instance = RecordingController()
        self.assertIsInstance(self.a.server.Api().render(tw), bytes)

    def test_internal_error_is_500(self):
        ctl = RecordingController()
        ctl.fail = "hide"
        ans = self.a.call(Request("/camalert/hide"), ctl)
        self.assertEqual((ans.code, ans.body), (500, {"result": False, "error": "internal error"}))

    def test_metrics_are_text(self):
        ans = self.a.call(Request("/camalert/metrics"))
        self.assertEqual(ans.content_type, "text/plain")
        self.assertIn("camalert_uptime_seconds", ans.body)

    def test_spoken_announcement_runs_in_a_thread(self):
        """#89: the WAV is fetched and played in a thread (never on the GUI thread); no url = nothing to play."""
        b = self.a.server.Backend()
        url = "http://192.168.1.20:8123/api/tts_proxy/abc.wav"
        before = len(self.a.env.reactor.deferred)
        self.assertTrue(b.speak(url, "Someone is at the door", "high"))
        new = self.a.env.reactor.deferred[before:]
        self.assertEqual([d.fn.__name__ for d in new], ["_say"])
        self.assertEqual(new[0].args, (url,))
        self.assertFalse(b.speak(None, "Someone is at the door", "high"))  # a receiver has no speech engine
        self.assertEqual(len(self.a.env.reactor.deferred), before + 1)
        self.assertEqual(self.a.c.speak.value, "high")

    def test_webhook_is_saved(self):
        ans = self.a.call(Request("/camalert/webhook", {"url": "http://192.168.1.20:8123/api/webhook/x"},
                                  settings={"ha_webhook": ""}))
        self.assertEqual(ans.body, {"result": True, "webhook": True, "signed": False})
        self.assertEqual(self.a.c.ha_webhook.value, "http://192.168.1.20:8123/api/webhook/x")
        self.assertIn("configfile.save", self.a.env.rec.names())

    def test_webhook_secret_is_saved_and_signs_keys(self):
        """#82: the secret from Home Assistant is saved, and colour keys to the webhook carry a signature."""
        ans = self.a.call(Request("/camalert/webhook", {"url": "http://192.168.1.20:8123/api/webhook/x",
                                                        "secret": "ab" * 32}, settings={"ha_webhook": ""}))
        self.assertEqual(ans.body, {"result": True, "webhook": True, "signed": True})
        self.assertEqual(self.a.c.ha_webhook_secret.value, "ab" * 32)

    def test_setup_from_home_assistant(self):
        """#122: the go2rtc address and camera are saved, the camera list refreshed and a message shown."""
        ans = self.a.call(Request("/camalert/setup", {"server": "http://192.168.1.10:1984", "camera": "garden"},
                                  method="POST", settings={"server": "", "camera": ""}))
        self.assertEqual((ans.code, ans.body["configured"]), (200, True))
        self.assertEqual((self.a.c.server.value, self.a.c.camera.value), ("http://192.168.1.10:1984", "garden"))
        self.assertIn("configfile.save", self.a.env.rec.names())
        popups = [c for c in self.a.env.rec.calls if c[0] == "AddPopup"]
        self.assertEqual(popups[-1][1][0], "Settings received from Home Assistant")
        st = self.a.call(Request("/camalert/status", settings={"server": "http://192.168.1.10:1984"})).body
        self.assertTrue(st["configured"])


class TestAccessLog(unittest.TestCase):
    def test_requests_are_not_in_the_log_of_enigma2(self):
        """Twisted writes the whole address of every request in the debug log of Enigma2, with ?token=... in it."""
        ca = e2fake.install("openatv").camalert
        try:
            site = ca.server.site_of(object())
            self.assertIsNone(site.log(None))  # Twisted's own log() would need a request
        finally:
            e2fake.uninstall()


if __name__ == "__main__":
    unittest.main()
