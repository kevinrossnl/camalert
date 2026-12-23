"""Enigma2 settings screen (#40, #130): basic settings and one screen per section, hidden what is off, BLUE for expert settings, HELP key,
title without key hints, the Test (MENU) asks before saving, Cancel undoes everything."""
import types
import unittest

import _paths  # noqa: F401
from enigma2.harness import e2fake


class TestSetupScreen(unittest.TestCase):
    def setUp(self):
        self.env = e2fake.install("openatv")
        self.ca = self.env.camalert
        self.schema = self.ca.camalert_core.schema
        self.session = self.env.Session()
        self.env.InfoBar(self.session)
        self.c = self.env.config.plugins.camalert
        self.c.server.value = "http://192.168.1.10:1984"
        self.ca.plugin.sessionstart(0, session=self.session)

    def tearDown(self):
        e2fake.uninstall()

    def open(self, level=None):
        if level is not None:
            self.env.config.usage = types.SimpleNamespace(setup_level=types.SimpleNamespace(index=level))
        self.ca.plugin.main(self.session)
        return self.session.opened[-1]

    def labels(self, screen):
        return [row[0] for row in screen["config"].list]

    def test_title_and_skin(self):
        s = self.open()
        self.assertEqual(s.title, "CamAlert")
        self.assertEqual(s.skinName, ["CamAlertSetup", "Setup"])
        self.assertTrue(s["footnote"].text.startswith("CamAlert 1."))
        self.assertIn("description", s)

    def test_asks_for_the_go2rtc_address(self):
        """#73: no default address; the setup starts on the go2rtc address and its help line says it is not set."""
        self.c.server.value = ""
        self.c.wizard_done.value = True  # wizard skipped (#120): the settings open
        s = self.open()
        for fn in s.onLayoutFinish:
            fn()
        i = s["config"].getCurrentIndex()
        self.assertIs(s["config"].list[i][1], self.c.server)
        self.assertTrue(s["description"].text.startswith("go2rtc address not set. Address of your go2rtc server"),
                        s["description"].text)
        self.c.server.value = "ftp://x"
        s = self.open()
        self.assertTrue(any(t.startswith("No valid go2rtc address. ") for t in s.help_texts))

    def test_typing_a_number_keeps_the_list(self):
        """A new list at every digit marked the whole number again, so each digit replaced the one before."""
        self.c.mqtt_enabled.value = True
        s = self.session.open(self.ca.setup.CamAlertSetup, "home_assistant")
        s.shown = True  # Enigma2 itself sets this on every screen that it shows
        before = s["config"].list
        self.c.mqtt_port.value = 18
        s.on_change()
        self.assertIs(s["config"].list, before)
        self.c.mqtt_enabled.value = False  # hides the other MQTT settings: that does need a new list
        s.on_change()
        self.assertIsNot(s["config"].list, before)
        self.assertNotIn(self.c.mqtt_port, [row[1] for row in s["config"].list])

    def test_help_of_the_address_follows_what_is_typed(self):
        s = self.open()
        self.c.server.value = "ftp://x"
        s.on_change()
        self.assertTrue(any(t.startswith("No valid go2rtc address. ") for t in s.help_texts))

    def test_frigate_starts_mqtt_again(self):
        """The topics of Frigate are only asked for when CamAlert connects to the broker."""
        self.c.mqtt_enabled.value = True
        for name in ("frigate_enabled", "frigate_prefix"):
            for el in self.c.content.items.values():
                el.isChanged = lambda el=el, old=el.value: el.value != old
            started = []
            self.ca.setup.mqtt.start = lambda: started.append(name)
            s = self.open()
            getattr(self.c, name).value = True if name == "frigate_enabled" else "nvr"
            s.save()
            self.assertEqual(started, [name])

    def test_lists_say_that_there_are_no_cameras(self):
        """OK on a list of cameras did nothing when go2rtc had none, and the mosaic lost its cameras."""
        self.c.mosaic.value = "front_door,garden"
        s = self.open()
        s.map_setting = "orientation"
        for fn in (s.choose_camera, s.choose_title_camera, s.choose_map_camera, s.choose_mosaic):
            n = len(self.session.opened)
            fn([])
            self.assertEqual(len(self.session.opened), n + 1, fn.__name__)
            self.assertEqual(type(self.session.opened[-1]).__name__, "MessageBox")
        self.assertEqual(self.c.mosaic.value, "front_door,garden")

    def test_configured_address_is_not_asked_for(self):
        s = self.open()
        for fn in s.onLayoutFinish:
            fn()
        self.assertEqual(s["config"].getCurrentIndex(), 0)
        self.assertFalse([t for t in s.help_texts if "not set" in t])

    def section(self, first, name):
        first.open_section(name)
        return self.session.opened[-1]

    def test_first_screen_basic_settings_then_sections(self):
        """#130: basic settings, then one line per section (in schema order) with a summary."""
        s = self.open()
        labels = self.labels(s)
        self.assertEqual(labels[:4], ["Enable CamAlert", "Cameras via", "go2rtc address", "Default camera"])
        sections = ["General", "Display", "Rules", "Triggers", "Camera control", "Home Assistant", "API",
                    "Channel list", "Log and diagnostics"]
        self.assertEqual(labels[-len(sections):], sections)
        self.assertEqual(labels[-len(sections) - 1], "-- Sections --")
        self.assertLessEqual(len(labels), 20)
        self.assertEqual(s.help_texts[0], "Turn the HTTP API and the camera display on or off.")
        values = self.ca.setup.values
        self.assertEqual(s.summary("log", values(self.c)), "default")
        self.c.foscam_enabled.value = True
        self.c.tour_interval.value = 12
        self.assertEqual(s.summary("triggers", values(self.c)), "Foscam")
        self.assertEqual(s.summary("display", values(self.c)), "1 changed")

    def test_section_screen_and_ok(self):
        s = self.open()
        rows = self.labels(s)
        s["config"].setCurrentIndex(rows.index("Display"))
        s.ok()
        d = self.session.opened[-1]
        self.assertEqual((d.title, d.section), ("CamAlert - Display", "display"))
        self.assertNotIn("Window position", self.labels(d))  # basic: on the first screen
        self.assertEqual(d["key_green"].text, "OK")

    def test_hide_what_is_off(self):
        """#130: Foscam, UniFi Protect, MQTT and Frigate show their fields only while they are on."""
        s = self.open()
        trig = self.section(s, "triggers")
        self.assertEqual(self.labels(trig), ["   Foscam", "Foscam motion and sound alarms", "   UniFi Protect",
                                             "UniFi Protect events"])
        self.c.foscam_enabled.value = self.c.unifi_enabled.value = True
        trig.build()
        labels = self.labels(trig)
        self.assertGreater(len(labels), 8)
        self.assertNotIn("   Frigate", labels)  # Frigate needs MQTT (Home Assistant section)
        self.c.mqtt_enabled.value = self.c.frigate_enabled.value = True
        trig.build()
        labels = self.labels(trig)
        self.assertEqual(labels[0], "   Frigate")
        self.assertTrue(all(l != "   Frigate" for l in labels[labels.index("   Foscam"):]))
        ha = self.section(s, "home_assistant")
        self.assertIn("MQTT broker", " ".join(self.labels(ha)))

    def blue(self, screen):
        """The callback of BLUE in the screen's ColorActions map."""
        self.assertEqual(screen["colour_actions"].contexts, ["ColorActions"])
        return screen["colour_actions"].actions["blue"]

    def test_more_settings_with_blue(self):
        """#130: expert settings only after BLUE; Save on the first screen keeps the choice."""
        s = self.open()
        log = self.section(s, "log")
        self.assertNotIn("Remote syslog (host:port)", self.labels(log))
        self.assertEqual(log["key_blue"].text, "More settings")
        self.assertIn("more settings with BLUE", log["footnote"].text)
        self.blue(log)()
        self.assertIn("Remote syslog (host:port)", self.labels(log))
        self.assertEqual((log["key_blue"].text, self.c.all_settings.value), ("Fewer settings", True))
        self.assertFalse(self.c.all_settings.saved_value)  # not written before Save
        log.save()
        s.save()
        self.assertTrue(self.c.all_settings.saved_value)
        again = self.section(self.open(), "log")
        self.assertIn("Remote syslog (host:port)", self.labels(again))

    def test_blue_on_the_first_screen(self):
        """BLUE is More settings / Fewer settings on the first screen too, not the Test (pre-release test of 1.4)."""
        s = self.open()
        self.assertEqual(s["key_blue"].text, "More settings")
        self.assertIn("more settings with BLUE", s["footnote"].text)
        self.assertIs(self.blue(s).__func__, type(s).toggle_expert)
        opened = len(self.session.opened)
        self.blue(s)()
        self.assertEqual(len(self.session.opened), opened)  # no question, nothing saved
        self.assertEqual((self.c.all_settings.value, self.c.all_settings.saved_value), (True, None))
        self.assertEqual(s["key_blue"].text, "Fewer settings")
        self.assertNotIn("more settings with BLUE", s["footnote"].text)
        log = self.section(s, "log")
        self.assertIn("Remote syslog (host:port)", self.labels(log))
        s.cancel()  # Cancel on the first screen undoes the choice
        self.assertFalse(self.c.all_settings.value)

    def test_expert_choice_undone_by_cancel_in_a_section(self):
        s = self.open()
        log = self.section(s, "log")
        self.blue(log)()
        self.assertTrue(self.c.all_settings.value)
        log.cancel()
        self.assertFalse(self.c.all_settings.value)
        self.assertFalse(self.c.all_settings.saved_value)
        log = self.section(s, "log")
        self.assertNotIn("Remote syslog (host:port)", self.labels(log))
        log.menu_chosen(("More settings", "expert"))  # via MENU: the same
        self.assertTrue(self.c.all_settings.value)
        log.cancel()
        self.assertFalse(self.c.all_settings.value)

    def test_section_cancel_and_ok(self):
        """RED in a section undoes only that section; GREEN keeps the values for Save on the first screen."""
        s = self.open()
        disp = self.section(s, "display")
        self.c.tour_interval.value = 20
        self.c.duration.value = 90  # on the first screen
        disp.cancel()
        self.assertEqual((self.c.tour_interval.value, self.c.duration.value), (8, 90))
        disp = self.section(s, "display")
        self.c.tour_interval.value = 20
        disp.save()
        self.assertEqual((self.c.tour_interval.value, self.c.tour_interval.saved_value), (20, None))
        s.save()
        self.assertEqual(self.c.tour_interval.saved_value, 20)

    def test_help_key(self):
        s = self.open()
        texts = [h[3] for h in s.helpList]
        self.assertNotIn("Save and show the default camera", texts)  # in MENU now
        self.assertIn("More settings / fewer settings", texts)
        self.assertIn("Close without saving", texts)
        tour = self.session.open(self.ca.display.TourScreen, [("garden", "Garden", "http://x/g.jpg")], 8)
        self.assertEqual(sorted({h[3] for h in tour.helpList}), ["close", "live", "other camera", "pause"])

    def test_menu_test_asks_before_saving(self):
        self.c.camera.value = "garden"
        s = self.open()
        self.c.duration.value = 60
        lists, real = [], self.session.openWithCallback
        self.session.openWithCallback = lambda cb, cls, *a, **kw: (lists.append(kw.get("list")), real(cb, cls, *a, **kw))[1]
        s.menu()
        self.assertEqual(lists[-1][0], ("Save and show the default camera", "test"))
        self.section(s, "log").menu()
        self.assertNotIn("test", [c[1] for c in lists[-1]])  # only on the first screen
        s.menu_chosen(lists[0][0])
        box = self.session.opened[-1]
        self.assertEqual(type(box).__name__, "MessageBox")
        self.assertEqual(self.c.duration.saved_value, None)  # nothing saved yet
        shown = []
        self.ca.display.Controller.instance.show = lambda *a: shown.append(a)
        s.test_confirmed(False)
        self.assertEqual((shown, self.c.duration.saved_value), ([], None))
        s.test_confirmed(True)
        self.assertEqual(self.c.duration.saved_value, 60)
        self.assertEqual(shown, [("garden", 15, "photo")])

    def test_cancel_undoes_everything(self):
        s = self.open()
        self.c.duration.value = 90
        for setting, camera, value in (("orientation", "garden", "flip"), ("refresh", "garden", "5")):
            s.map_setting, s.map_camera = setting, camera
            s.map_value_chosen(("x", value))
        self.c.titles.value = "garden=Back garden"
        self.c.mosaic.value = "garden"
        self.assertEqual(self.c.orientation.value, "garden=flip")
        s.cancel()
        self.assertEqual((self.c.duration.value, self.c.orientation.value, self.c.refresh.value, self.c.titles.value,
                          self.c.mosaic.value), (30, "", "", "", ""))


if __name__ == "__main__":
    unittest.main()
