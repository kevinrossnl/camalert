"""What the tests in this folder share: put CamAlert in an enigma2 and work with it as a viewer does."""
import io
import json
import re
import sys
import uuid
from pathlib import Path

from dvb_testfarm.screens import Description
from dvb_testfarm.services.container import Container, build
from dvb_testfarm.wait import wait_until
from PIL import Image

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(REPO / "core"))
sys.path.insert(0, str(REPO / "tools"))
import build_ipk  # noqa: E402
from camalert_core import schema, settingsui  # noqa: E402

SETTINGS = "/etc/enigma2/settings"
PLUGIN = "/usr/lib/enigma2/python/Plugins/Extensions/CamAlert"
GO2RTC = "http://127.0.0.1:1984"
CAMERAS = {"front_door": (0, 92, 140), "garden": (0, 110, 80), "driveway": (150, 100, 0), "back_door": (120, 60, 100)}

SETUP = Description("camalert settings", shows="CamAlertSetup",
                    opens="from Plugins.Extensions.CamAlert.plugin import main\nmain(session)")
LIST = Description("choice list", shows="ChoiceBox")
DIAGNOSTICS = Description("camalert diagnostics", shows="DiagnosticsScreen")
EVENTS = Description("camalert events", shows="EventsScreen",
                     opens="from Plugins.Extensions.CamAlert.plugin import events\nevents(session)")
REPORT = Description("camalert report", shows="ReportScreen")
MOSAIC = Description("camalert mosaic", shows="MosaicScreen",
                     opens="from Plugins.Extensions.CamAlert.plugin import mosaic\nmosaic(session)")
TOUR = Description("camalert tour", shows="TourScreen",
                   opens="from Plugins.Extensions.CamAlert.plugin import tour\ntour(session)")
DESCRIPTIONS = (SETUP, LIST, DIAGNOSTICS, EVENTS, REPORT, MOSAIC, TOUR)


class Fakes:
    """The pretended cameras, MQTT broker and Home Assistant, next to one enigma2 (fakes/serve.py)."""

    def __init__(self, dut, prefix):
        image = build(prefix, HERE / "fakes/image")
        self.container = Container(prefix, uuid.uuid4().hex)
        files = {name: (HERE / "fakes" / name).read_bytes() for name in ("serve.py", "ctl.py")}
        for path in [REPO / "tests/_paths.py", *(REPO / "tests/fakes").glob("*.py"),
                     *(REPO / "core/camalert_core").rglob("*.py")]:
            files["repo/%s" % path.relative_to(REPO)] = path.read_bytes()
        self.container.start(image, "python3", "/opt/dvb-testfarm/serve.py", files=files,
                             options=["--network=container:%s" % dut.container, "--cpus=1", "--memory=512m",
                                      "--memory-swap=512m"])
        self.container.expect(1, 60, "the pretended cameras")

    def ask(self, name, **arguments):
        done = self.container.execute(["python3", "/opt/dvb-testfarm/ctl.py"], 60,
                                      input=json.dumps([name, arguments]).encode())
        assert done.returncode == 0, done.stderr.decode()
        answer = json.loads(done.stdout)
        assert "error" not in answer, answer
        return answer["result"]

    def cameras(self, **values):
        self.ask("cameras_set", **values)

    def frames(self, camera):
        """How many pictures of this camera were asked for."""
        return sum("/api/frame.jpeg?src=%s" % camera in path for path in self.ask("cameras_asked"))


def stored(text):
    """{name: value} of the CamAlert lines in the settings file of enigma2."""
    found = re.findall(r"^config\.plugins\.camalert\.(\w+)=(.*)$", text, re.M)
    return dict(found)


class CamAlert:
    """CamAlert in the enigma2 of one test."""

    def __init__(self, dut, screens, fakes):
        self.dut, self.screens, self.fakes = dut, screens, fakes
        for description in DESCRIPTIONS:
            screens.describe(description)

    # Installing: the content of the package, in its place

    def start(self, **settings):
        """Put the plugin in enigma2 (first time), give it these settings, and start enigma2 again."""
        values = {"server": GO2RTC, "camera": "front_door", "wizard_done": "true", "update_check": "false",
                  "foscam_enabled": "false", **settings}  # foscam_enabled: without it CamAlert sees settings of version 1
        with self.screens.stopped():
            if self.dut.run(["test", "-d", PLUGIN]).code:
                self.dut.write("/tmp/camalert.tar.gz", build_ipk.targz(build_ipk.data))
                done = self.dut.run(["tar", "-xzf", "/tmp/camalert.tar.gz", "-C", "/"])
                assert done.code == 0, done.stderr
            self.screens.files.settings(
                # Without this line enigma2 opens its channel list a moment after its first start.
                SETTINGS, {"config.misc.initialchannelselection": "false",
                           **{"config.plugins.camalert.%s" % key: str(value) for key, value in values.items()}})
        wait_until(lambda: self.api("status", token=settings.get("token"))["status"] == 200, 30, "the API of CamAlert")

    def restart(self):
        with self.screens.stopped():
            pass

    def watch_tv(self):
        """Wait until the main screen is open without a menu, and return it."""
        return self.screens.wait_for("picture", timeout=30)

    def stored(self):
        return stored(self.dut.read(SETTINGS).decode("utf-8", "replace"))

    # As Home Assistant

    def api(self, path, method="GET", token=None, **body):
        return self.fakes.ask("call", method=method, path=path, token=token, body=body)

    def show(self, camera=None, **more):
        """Ask for a camera, as Home Assistant does. `test` keeps the doorbell quiet."""
        answer = self.api("show", "POST", **{**({"cam": camera} if camera else {}), "test": "1", **more})
        assert answer["status"] == 200, answer
        return json.loads(answer["text"])

    def status(self):
        return json.loads(self.api("status")["text"])

    def log(self):
        return self.dut.python("from Plugins.Extensions.CamAlert.camalert_core.obs.camlog import LOG\n"
                               "result = LOG.tail(200)")

    # Inside enigma2

    def python(self, source):
        return self.dut.python("from Plugins.Extensions.CamAlert.display import Controller, config\n"
                               "ctl, c = Controller.instance, config.plugins.camalert\n" + source)

    def window(self, name="window"):
        """What the window (or `notice`) of CamAlert says now, or None when there is none."""
        return self.python("""
w = ctl.%s
if w is not None:
    p, s = w.instance.position(), w.instance.size()
    label = lambda n: w[n].getText() if n in w and w[n].visible else None
    result = {"kind": type(w).__name__, "camera": w.stream, "title": label("title"), "hint": label("hint"),
              "error": label("error"), "box": [p.x(), p.y(), s.width(), s.height()],
              "tiles": [label("error%%d" %% i) for i in range(4) if "tile%%d" %% i in w]}
""" % name)

    def wait_for_window(self, check, timeout=20, name="window", what=None):
        """Wait until the window is there and `check(window)` is true, and return it."""
        last = {}

        def ready():
            last["window"] = self.window(name)
            return last["window"] and check(last["window"])

        try:
            wait_until(ready, timeout, what or "the window of CamAlert")
        except TimeoutError as error:
            raise AssertionError("%s; it says %s" % (error, last["window"])) from None
        return last["window"]

    def wait_until_gone(self, name="window", timeout=20):
        wait_until(lambda: self.window(name) is None, timeout, "the window of CamAlert to close")


def share_of_colour(png, box, camera, spare=30):
    """Which part of this box of the display has the colour of this camera, from 0 to 1."""
    x, y, w, h = box
    part = Image.open(io.BytesIO(png)).convert("RGB").crop((x, y, x + w, y + h)).resize((80, 60))
    wanted = CAMERAS[camera]
    raw = part.tobytes()
    pixels = list(zip(raw[0::3], raw[1::3], raw[2::3]))
    return sum(all(abs(a - b) <= spare for a, b in zip(p, wanted)) for p in pixels) / len(pixels)


# The settings screen


class Settings:
    """The settings screen of CamAlert, worked with the keys of the remote control."""

    def __init__(self, camalert):
        self.camalert, self.screens = camalert, camalert.screens
        self.main = self.screens.open("camalert settings")
        self.now = self.main

    def rows(self):
        """[(id of the setting, or section:NAME, or None; label; text of the value; help)] of the open screen."""
        return self.camalert.python("""
from Plugins.Extensions.CamAlert.camalert_core import schema
d = session.current_dialog
ids = {id(getattr(c, s.key("enigma2"))): s.id for s in schema.for_platform("enigma2")}
for name, sid in (("names_entry", "titles"), ("orientation_entry", "orientation"), ("refresh_entry", "refresh")):
    if hasattr(d, name):
        ids[id(getattr(d, name))] = sid
result = [(ids.get(id(row[1])) or ("section:" + d.section_rows[id(row[1])] if id(row[1]) in d.section_rows else None),
           row[0], str(row[1].getText()) if hasattr(row[1], "getText") else "", d.help_texts[i])
          for i, row in enumerate(d["config"].list)]
""")

    def go_to(self, wanted):
        """Move to a line with UP and DOWN."""
        rows = [row[0] for row in self.rows()]
        assert wanted in rows, "%s is not on this screen: %s" % (wanted, rows)
        steps = rows.index(wanted) - self.now.read().row
        if steps:
            self.now.press(*["down" if steps > 0 else "up"] * abs(steps))
        assert self.now.read().row == rows.index(wanted)

    def open_section(self, section):
        self.go_to("section:" + section)
        self.now.press("ok")
        wait_until(lambda: self.section() == section, 10, "the section %s" % section)
        self.now = self.screens.wait_for("camalert settings")

    def section(self):
        return self.camalert.python("result = getattr(session.current_dialog, 'section', '-')")

    def back(self, key):
        """Leave a section with this key: green (OK) or red (Cancel)."""
        self.now.press(key)
        wait_until(lambda: self.section() is None, 10, "the first screen")
        self.now = self.main

    def value(self, sid):
        key = schema.BY_ID[sid].key("enigma2")
        return self.camalert.python("v = c.%s.value\nresult = list(v) if isinstance(v, (list, tuple)) else v" % key)

    def type_text(self, text):
        """OK on a text opens the keyboard of enigma2; put the text in and press GREEN."""
        board = self.now.press("ok", opens="text input")
        self.camalert.python("session.current_dialog['text'].setText(%r)" % text)
        board.press("green")
        self.now = self.screens.wait_for("camalert settings")

    def change(self, sid):
        """Give this setting another value with the remote control, and return the new value."""
        s = schema.BY_ID[sid]
        self.go_to(sid)
        before = self.value(sid)
        if s.type in ("text", "password"):
            self.type_text({"server": "http://192.0.2.10:1984", "event_folder": "/tmp/other"}.get(sid, "farm_%s" % sid))
        elif s.type == "time":
            self.now.press(*"1230")
        elif sid in ("http_port", "rtsp_port", "mqtt_port"):
            self.now.press(*"12345"[:5])
        else:
            self.now.press("left" if before == s.max else "right")
        after = self.value(sid)
        assert after != before, "%s stays %r" % (sid, before)
        if s.type == "time":
            assert after == [12, 30], "typed 12:30"
        if sid.endswith("_port"):
            assert after == 12345, "typed 12345"
        return after


def depth(sid):
    """How many other settings must have a certain value before this one shows."""
    return 0 if sid not in settingsui.DEPENDS else 1 + depth(settingsui.DEPENDS[sid][0])


def of_section(section):
    """The settings in this section's screen (None: the first screen), those that depend on others first."""
    found = [s.id for s in schema.for_platform("enigma2") if s.level != "internal"
             and ((s.level == "basic") if section is None else (s.section == section and s.level != "basic"))]
    return sorted(found, key=lambda sid: -depth(sid))
