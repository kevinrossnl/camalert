# -*- coding: utf-8 -*-
# CamAlert - show IP cameras on an Enigma2 receiver.
# Copyright (C) 2026 CamAlert developers. Licensed under the GNU GPL v2 (see LICENSE).
"""Cameras instead of the radio picture while the receiver plays a radio station (#149).

RadioBackground decides (once a second from the controller, and at once when the channel changes) whether the
cameras belong on screen; RadioScreen shows them. The screen lies above the radio picture (openATV: zPosition -20) and
the radio text panel (-2) of the image and below channel info, volume and menus (0), and takes no keys. When a station
sends radio text (artist, title), the cameras stay above its panel. Pictures only, never a stream: a
stream would take over the player that plays the radio."""
from urllib.parse import quote

from enigma import eTimer, getDesktop
from Components.config import config
from Components.Label import Label
from Components.Pixmap import Pixmap
from Screens.Screen import Screen

from .camalert_core.cameras import parse_cams
from .camalert_core.layout import grid
from .display import Masks, Tile, camera_urls, error_widget, guest_filter, log, mask_skin, tf
from .services import is_media_ref, is_radio_ref

MAX_CAMERAS = 9
MINIMUM_DELAY = 2  # seconds between two pictures of a camera: the radio may play all day
# A TV stream has no video size yet when it starts: wait this many checks (seconds) before a stream that the channel
# list does not mark as radio counts as radio.
CHECKS_WITHOUT_VIDEO = 3
Z_POSITION = -1


class RadioScreen(Screen):
    """The cameras: all in a grid, or full screen one after the other (every `interval` seconds)."""

    def __init__(self, session, cams, single=False, interval=8, height=None):
        """cams: list of (name, title, snapshot url); height: lines from the top to use (None = the whole screen)."""
        size = getDesktop(0).size()
        sw, sh = size.width(), height or size.height()
        f = sw / 1920.0
        self.cams, self.single, self.interval, self.index = cams, single and len(cams) > 1, interval, 0
        self.boxes = grid(1 if self.single else len(cams), sw, sh)
        if len(self.boxes) == 1:
            self.boxes = [(0, 0, sw, sh)]
        parts = ['<screen name="CamAlertRadio" position="0,0" size="%d,%d" zPosition="%d" flags="wfNoBorder" '
                 'backgroundColor="#000000">' % (sw, sh, Z_POSITION)]
        for i, (x, y, w, h) in enumerate(self.boxes):
            parts.append('<widget name="radiotile%d" position="%d,%d" size="%d,%d" alphatest="off" />' % (i, x, y, w, h))
            parts.append(error_widget("radioerror%d" % i, x, y, w, h, f))
            parts.append(mask_skin("mask%d_" % i, 3))
            parts.append('<widget name="label%d" position="%d,%d" size="%d,%d" font="Regular;%d" foregroundColor="#ffffff" '
                         'backgroundColor="#202020" noWrap="1" zPosition="5" />'
                         % (i, x + int(8 * f), y + int(8 * f), w // (4 if len(self.boxes) == 1 else 2),
                            int(34 * tf(f)), int(24 * tf(f))))
        parts.append("</screen>")
        self.skin = "".join(parts)
        Screen.__init__(self, session)
        self.masks = []
        for i in range(len(self.boxes)):
            self["radiotile%d" % i] = Pixmap()
            self["radioerror%d" % i] = Label("")
            self["label%d" % i] = Label(" %s " % cams[i][1])
            self.masks.append(Masks(self, "mask%d_" % i))
        self.active = False
        self.timer = eTimer()
        self.timer.callback.append(self.step)
        self.tiles = [self.make_tile(i, cams[i]) for i in range(len(self.boxes))]

    def make_tile(self, i, cam, quiet=False):
        """The tile of camera cam in box i; quiet: the picture of the previous camera stays until this one is there."""
        name, _title, url = cam
        x, y, w, h = self.boxes[i]
        if "/api/frame.jpeg" in url:
            url = url.replace("width=640", "width=%d" % min(1280 if len(self.boxes) == 1 else 960, w))
        return Tile(self, "radiotile%d" % i, name, url, (w, h), (x, y, w, h), self.masks[i], background=True,
                    minimum=MINIMUM_DELAY, quiet=quiet, on_result=self.result,
                    path="/tmp/camalert_radio_%s.jpg" % quote(name, safe=""))  # a late download never lands under another camera

    def start(self):
        self.active = True
        self.show()
        for t in self.tiles:
            t.fetch()

    def stop(self):
        self.active = False
        self.timer.stop()
        for t in self.tiles:
            t.stop()
        self.hide()

    def result(self, tile):
        """A picture is on screen, or its camera is not reachable: only now the name changes and the time starts."""
        if self.single and tile is self.tiles[0] and not self.timer.isActive():
            self["label0"].setText(" %s " % self.cams[self.index][1])
            self.timer.start(self.interval * 1000, True)

    def step(self):
        if not self.active:
            return
        self.tiles[0].stop()
        self.index = (self.index + 1) % len(self.cams)
        self.tiles[0] = self.make_tile(0, self.cams[self.index], quiet=True)
        self.tiles[0].fetch()


class RadioBackground(object):
    """Opens and closes the RadioScreen. ctl = the display controller."""

    def __init__(self, ctl):
        self.ctl, self.session = ctl, ctl.session
        self.screen = None
        self.shown = None  # what the open screen shows, see wanted()
        self.no_video = 0  # checks in a row without video (streams)
        self.text_top = None  # top of the radio text panel, once this station sent text
        try:
            from enigma import iPlayableService
            self.events = [getattr(iPlayableService, n) for n in ("evStart", "evVideoSizeChanged")
                           if hasattr(iPlayableService, n)]
        except ImportError:
            self.events = []

    def service_event(self, ev):
        if ev in self.events:
            if ev == self.events[0]:
                self.no_video = 0
                self.text_top = None
            self.update()

    def tick(self):
        """Once a second."""
        self.no_video += 1
        self.update()

    def video_width(self):
        try:
            from enigma import iServiceInformation
            service = self.session.nav.getCurrentService()
            info = service and service.info()
            width = info.getInfo(iServiceInformation.sVideoWidth) if info else -1
            return width if 0 < width < 65535 else 0
        except Exception:  # noqa: BLE001 - not every service type answers
            return 0

    def radio_plays(self):
        ref = self.session.nav.getCurrentlyPlayingServiceReference()
        text = ref.toString() if ref else ""
        if not text or is_media_ref(text) or self.ctl.current_stream() is not None:
            return False
        if text.startswith("1:"):  # a DVB service: the service type says it
            return is_radio_ref(text)
        if self.video_width():
            self.no_video = 0
            return False
        if is_radio_ref(text):
            return True
        lastmode = getattr(getattr(config, "servicelist", None), "lastmode", None)
        return getattr(lastmode, "value", "") == "radio" and self.no_video >= CHECKS_WITHOUT_VIDEO

    def height(self):
        """Lines the cameras may use: down to the image's radio text panel once the station sent text, else all."""
        if self.text_top is None:
            try:
                from Screens.InfoBar import InfoBar
                rds = getattr(InfoBar.instance, "rds_display", None)
                if rds is not None and any(n in rds and rds[n].visible and rds[n].text for n in ("RadioText", "RtpText")):
                    top, screen = rds.instance.position().y(), getDesktop(0).size().height()
                    self.text_top = top if screen // 2 < top < screen else screen
            except Exception as e:  # noqa: BLE001 - another image: the cameras fill the screen
                log("radio text panel:", e, level="verbose")
        return self.text_top

    def wanted(self):
        """(single, cameras, interval, height, privacy masks, text size) to show now, or None."""
        from Screens.Standby import inStandby
        c = config.plugins.camalert
        view = c.radio_view.value
        if view == "off" or not c.enabled.value or inStandby is not None or self.ctl.live_stream is not None \
                or self.ctl.fullscreens or not self.radio_plays():
            return None
        names = guest_filter(parse_cams(c.radio_cameras.value) or parse_cams(c.camera.value))
        cams = tuple((n, u[2], u[1]) for n, u in ((n, camera_urls(n)) for n in names) if u and u[1])[:MAX_CAMERAS]
        if not cams:
            return None
        return (view == "single", cams, int(c.tour_interval.value), self.height(), c.privacy_masks.value, c.text_size.value)

    def update(self):
        try:
            want = self.wanted()
            if want == self.shown:
                return
            self.close()
            if want is not None:
                self.shown = want  # first: a screen that fails is not tried again every second
                self.screen = self.session.instantiateDialog(RadioScreen, list(want[1]), want[0], want[2],
                                                              want[3])
                self.screen.start()
                log("radio: showing", ",".join(n for n, _t, _u in want[1]), level="verbose")
        except Exception as e:  # noqa: BLE001 - never let the timer or the channel change die
            log("radio cameras failed:", e)

    def close(self):
        s, self.screen, self.shown = self.screen, None, None
        if s is not None:
            s.stop()
            self.session.deleteDialog(s)
