"""#149: cameras instead of the radio picture while the receiver plays a radio station."""
import sys
import types
import unittest

import _paths  # noqa: F401
from enigma2.harness import e2fake

TV = "1:0:19:2B66:3F3:1:C00000:0:0:0:"
RADIO = "1:0:2:6DCA:44D:1:C00000:0:0:0:"
RADIO_AAC = "1:0:A:6DCA:44D:1:C00000:0:0:0:"
WEB_RADIO = "4097:0:2:0:0:0:0:0:0:0:http%3a//radio.example/live.mp3:Station"
WEB_AS_TV = "4097:0:1:0:0:0:0:0:0:0:http%3a//radio.example/live.mp3:Station"
CAMERA = "4097:0:1:DC01:0:0:0:0:0:0:rtsp%3a//192.168.1.10%3a8554/front_door:Front door"
FILM = "4097:0:0:0:0:0:0:0:0:0:/media/hdd/movie/film.mkv:Film"
ERR = types.SimpleNamespace(getErrorMessage=lambda: "timed out")


class TestRadio(unittest.TestCase):
    profile = "openatv"

    def setUp(self):
        self.env = e2fake.install(self.profile)
        self.addCleanup(e2fake.uninstall)
        self.d = self.env.camalert.display
        self.session = self.env.Session()
        self.env.InfoBar(self.session)
        self.c = self.env.config.plugins.camalert
        self.c.server.value = "http://192.168.1.10:1984"
        self.c.camera.value = "front_door"
        self.env.config.servicelist = types.SimpleNamespace(lastmode=types.SimpleNamespace(value="tv"))
        self.width = -1
        info = types.SimpleNamespace(getInfo=lambda what: self.width)
        type(self.session.nav).getCurrentService = lambda nav: types.SimpleNamespace(info=lambda: info)
        self.env.camalert.plugin.sessionstart(0, session=self.session)
        self.ctl = self.d.Controller.instance
        self.radio = self.ctl.radio
        standby = sys.modules["Screens.Standby"]
        self.addCleanup(setattr, standby, "inStandby", None)
        self.standby = standby

    def play(self, ref):
        self.session.current_ref = sys.modules["enigma"].eServiceReference(ref) if ref else None
        for fn in self.session.nav.event:
            fn(0)  # evStart

    def cams(self):
        s = self.radio.screen
        return [t.stream for t in s.tiles] if s else None

    # --- when ---------------------------------------------------------------------------------------------
    def test_off_by_default(self):
        self.assertEqual(self.c.radio_view.value, "off")
        self.play(RADIO)
        self.ctl.warm_tick()
        self.assertIsNone(self.radio.screen)

    def test_shown_for_radio_and_gone_for_tv(self):
        self.c.radio_view.value = "grid"
        for ref in (RADIO, RADIO_AAC, WEB_RADIO):
            self.play(ref)
            self.assertEqual(self.cams(), ["front_door"], ref)
            self.play(TV)
            self.assertIsNone(self.radio.screen, ref)
        self.assertEqual(self.session.dialogs, [])

    def test_not_for_recordings_cameras_or_nothing(self):
        self.c.radio_view.value = "grid"
        self.env.config.servicelist.lastmode.value = "radio"
        for ref in (TV, FILM, CAMERA, None):
            self.play(ref)
            for _ in range(5):
                self.ctl.warm_tick()
            self.assertIsNone(self.radio.screen, ref)

    def test_stream_without_radio_type_needs_radio_mode_and_no_video(self):
        """Many lists mark radio streams as TV: radio mode of the channel list decides, after 3 s without video."""
        self.c.radio_view.value = "grid"
        self.play(WEB_AS_TV)
        for _ in range(5):
            self.ctl.warm_tick()
        self.assertIsNone(self.radio.screen)
        self.env.config.servicelist.lastmode.value = "radio"
        self.play(WEB_AS_TV)
        self.ctl.warm_tick()
        self.assertIsNone(self.radio.screen)  # too early to know
        for _ in range(3):
            self.ctl.warm_tick()
        self.assertEqual(self.cams(), ["front_door"])
        self.width = 1280  # the stream has video after all
        self.ctl.warm_tick()
        self.assertIsNone(self.radio.screen)

    def test_video_in_a_radio_stream_is_never_covered(self):
        self.c.radio_view.value = "grid"
        self.play(WEB_RADIO)
        self.assertIsNotNone(self.radio.screen)
        self.width = 640
        self.ctl.warm_tick()
        self.assertIsNone(self.radio.screen)

    def test_zapping_between_stations_keeps_the_screen(self):
        self.c.radio_view.value = "grid"
        self.play(RADIO)
        first = self.radio.screen
        self.play(RADIO_AAC)
        self.assertIs(self.radio.screen, first)

    def test_standby_off_and_disabled(self):
        self.c.radio_view.value = "grid"
        self.play(RADIO)
        self.standby.inStandby = object()
        self.ctl.warm_tick()
        self.assertIsNone(self.radio.screen)
        self.standby.inStandby = None
        self.ctl.warm_tick()
        self.assertIsNotNone(self.radio.screen)
        self.c.enabled.value = False
        self.ctl.warm_tick()
        self.assertIsNone(self.radio.screen)
        self.c.enabled.value = True
        self.ctl.warm_tick()
        self.c.radio_view.value = "off"
        self.ctl.warm_tick()
        self.assertIsNone(self.radio.screen)

    def test_makes_way_for_mosaic_and_live_view(self):
        self.c.radio_view.value = "grid"
        self.play(RADIO)
        self.ctl.fullscreens.append(object())
        self.ctl.warm_tick()
        self.assertIsNone(self.radio.screen)
        self.ctl.fullscreens.pop()
        self.ctl.live_stream = "front_door"
        self.ctl.warm_tick()
        self.assertIsNone(self.radio.screen)
        self.ctl.live_stream = None
        self.ctl.warm_tick()
        self.assertIsNotNone(self.radio.screen)

    def test_an_error_never_stops_the_timer(self):
        self.radio.wanted = lambda: (_ for _ in ()).throw(RuntimeError("boom"))
        self.ctl.warm_tick()
        self.play(RADIO)

    # --- which cameras ------------------------------------------------------------------------------------
    def test_own_list_up_to_nine_and_no_camera(self):
        self.c.radio_view.value = "grid"
        self.c.radio_cameras.value = ",".join("cam%d" % i for i in range(12))
        self.play(RADIO)
        self.assertEqual(self.cams(), ["cam%d" % i for i in range(9)])
        self.c.radio_cameras.value = "garden,drive"  # a change shows at the next tick
        self.ctl.warm_tick()
        self.assertEqual(self.cams(), ["garden", "drive"])
        self.c.radio_cameras.value = self.c.camera.value = ""
        self.ctl.warm_tick()
        self.assertIsNone(self.radio.screen)

    def test_guest_mode(self):
        self.c.radio_view.value = "grid"
        self.c.radio_cameras.value = "garden,drive"
        self.play(RADIO)
        self.c.guest_cameras.value = "garden"
        self.c.guest_mode.value = True
        self.ctl.warm_tick()
        self.assertEqual(self.cams(), ["drive"])
        self.c.guest_cameras.value = ""  # empty = every camera
        self.ctl.warm_tick()
        self.assertIsNone(self.radio.screen)

    def test_picker_in_the_settings(self):
        """OK on the row chooses cameras for the radio and leaves the mosaic cameras alone."""
        self.c.radio_view.value = "grid"
        self.c.mosaic.value = "drive"
        screen = self.env.camalert.setup.CamAlertSetup(self.session, "display")
        els = [e[1] for e in screen["config"].list]
        screen["config"].setCurrentIndex([i for i, e in enumerate(els) if e is self.c.radio_cameras][0])
        self.env.reactor.deferred[:] = []
        screen.ok()
        self.env.reactor.deferred[-1].fire(["front_door", "garden", "drive"])
        screen.mosaic_chosen(("Garden", "garden"))
        screen.mosaic_chosen(("Front door", "front_door"))
        screen.mosaic_chosen(None)
        self.assertEqual((self.c.radio_cameras.value, self.c.mosaic.value), ("garden,front_door", "drive"))

    def test_each_camera_has_its_own_file(self):
        """A late download never lands under another camera (nor under its privacy masks)."""
        self.c.radio_view.value = "grid"
        self.c.radio_cameras.value = "cam-1,cam.1,cam_1"
        self.play(RADIO)
        self.assertEqual(len({t.path for t in self.radio.screen.tiles}), 3)

    # --- the screen ---------------------------------------------------------------------------------------
    def test_below_channel_info_and_without_keys(self):
        self.c.radio_view.value = "grid"
        self.play(RADIO)
        self.assertIn('zPosition="-1"', self.radio.screen.skin.split(">")[0])
        self.assertNotIn("actions", self.radio.screen)
        self.assertEqual(self.session.opened, [])  # a dialog next to the others, never the active screen

    def test_makes_room_for_radio_text_once_there_is_any(self):
        """The image's radio text (artist, title) has a panel at the bottom: covered while it is empty."""
        enigma = sys.modules["enigma"]
        sh = enigma.getDesktop(0).size().height()
        text = types.SimpleNamespace(visible=False, text="")
        rds = type("Rds", (dict,), {})(RadioText=text)
        rds.instance = types.SimpleNamespace(position=lambda: enigma.ePoint(0, sh - 112))
        self.env.InfoBar.instance.rds_display = rds
        self.c.radio_view.value = "grid"

        def height():
            return int(self.radio.screen.skin.split('size="')[1].split('"')[0].split(",")[1])
        self.play(RADIO)
        self.assertEqual(height(), sh)
        text.visible, text.text = True, "Artist - Title"
        self.ctl.warm_tick()
        self.assertEqual(height(), sh - 112)
        text.visible = False  # between two songs: no jumping up and down
        self.ctl.warm_tick()
        self.assertEqual(height(), sh - 112)
        self.play(RADIO_AAC)
        self.assertEqual(height(), sh)
        text.visible = True
        rds.instance = types.SimpleNamespace(position=lambda: enigma.ePoint(0, 0))  # a skin with its own place for it
        self.ctl.warm_tick()
        self.assertEqual(height(), sh)

    def finish(self, tile, path="/dev/null"):
        tile.path = path
        tile.loaded(None)
        for fn in list(tile.picload.PictureData.get()):
            fn(None)

    def test_decodes_in_the_background_and_waits(self):
        self.c.radio_view.value = "grid"
        self.play(RADIO)
        tile = self.radio.screen.tiles[0]
        self.assertTrue(self.radio.screen["radioerror0"].visible)
        tile.path = "/dev/null"
        self.env.reactor.calls[:] = []
        tile.loaded(None)
        self.assertTrue(self.radio.screen["radioerror0"].visible)  # not decoded yet
        self.assertFalse([c for c in self.env.reactor.calls if c.fn == tile.fetch])
        self.assertTrue(tile.picload.asynchronous)
        for fn in list(tile.picload.PictureData.get()):
            fn(None)
        self.assertFalse(self.radio.screen["radioerror0"].visible)
        self.assertEqual([c.delay for c in self.env.reactor.calls if c.fn == tile.fetch], [2])

    def test_a_decoder_that_never_answers_does_not_stop_the_tile(self):
        self.c.radio_view.value = "grid"
        self.play(RADIO)
        tile = self.radio.screen.tiles[0]
        tile.path = "/dev/null"
        self.env.reactor.calls[:] = []
        self.env.reactor.deferred[:] = []
        tile.loaded(None)
        for call in list(self.env.reactor.calls):
            call.fn(*call.a)
        self.assertEqual(len(self.env.reactor.deferred), 1)  # asked for the next picture

    def test_refresh_interval_can_only_be_slower(self):
        self.c.radio_view.value = "grid"
        for text, want in (("front_door=10", 10), ("front_door=1", 2)):
            self.c.refresh.value = text
            self.play(RADIO)
            self.env.reactor.calls[:] = []
            tile = self.radio.screen.tiles[0]
            self.finish(tile)
            self.assertEqual([c.delay for c in self.env.reactor.calls if c.fn == tile.fetch], [want])
            self.play(TV)

    def test_unreachable_camera(self):
        self.c.radio_view.value = "grid"
        self.play(RADIO)
        s = self.radio.screen
        s.tiles[0].failed(ERR)
        s.tiles[0].failed(ERR)
        self.assertEqual(s["radioerror0"].text, "Camera not reachable")

    def test_late_answers_after_closing(self):
        self.c.radio_view.value = "grid"
        self.play(RADIO)
        tile = self.radio.screen.tiles[0]
        tile.path = "/dev/null"
        tile.loaded(None)
        self.play(TV)
        self.env.reactor.calls[:] = []
        for fn in list(tile.picload.PictureData.get()):
            fn(None)
        tile.failed(ERR)
        tile.loaded(None)
        self.assertFalse([c for c in self.env.reactor.calls if c.fn == tile.fetch])

    def test_one_after_the_other(self):
        self.c.radio_view.value = "single"
        self.c.tour_interval.value = 12
        self.c.radio_cameras.value = "garden,drive"
        self.play(RADIO)
        s = self.radio.screen
        self.assertEqual(self.cams(), ["garden"])
        self.assertFalse(s.timer.active)  # the time starts with the picture
        first = s.tiles[0]
        self.finish(first)
        self.assertEqual((s.timer.interval, s["label0"].text.strip()), (12000, "Garden"))
        s.timer.fire()
        self.assertEqual(self.cams(), ["drive"])
        self.assertEqual(s["label0"].text.strip(), "Garden")  # the old picture stays until the new one is there
        self.assertTrue(s["radiotile0"].visible)
        self.assertNotEqual(first.path, s.tiles[0].path)
        first.loaded(None)  # a late picture of the previous camera is dropped
        self.assertEqual(s["label0"].text.strip(), "Garden")
        s.tiles[0].failed(ERR)
        s.tiles[0].failed(ERR)  # an unreachable camera is named and does not stop the round
        self.assertEqual((s["label0"].text.strip(), s.timer.active), ("Drive", True))
        s.timer.fire()
        self.assertEqual(self.cams(), ["garden"])

    def test_single_with_one_camera_has_no_timer(self):
        self.c.radio_view.value = "single"
        self.play(RADIO)
        self.finish(self.radio.screen.tiles[0])
        self.assertFalse(self.radio.screen.timer.active)


class TestRadioPli(TestRadio):
    profile = "openpli"


if __name__ == "__main__":
    unittest.main()
