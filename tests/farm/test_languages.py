"""Every CamAlert screen in every language of CamAlert, and in Arabic, which CamAlert does not have: does the text fit?"""
from importlib.resources import files as package_files

import pytest
from dvb_testfarm.wait import wait_until

import farm
from farm import settingsui
from test_settings import ALL_ON

pytestmark = pytest.mark.dut("enigma2.python", "kind=pc", impact="reversible")

LANGUAGES = ["en_US", "nl_NL", "de_DE", "fr_FR", "it_IT", "pl_PL", "ar_EG"]
OWN_NAMES = {"nl_NL": "Tuinhek", "ar_EG": "الباب الأمامي", "pl_PL": "Drzwi wejściowe"}

# Look at every line of the settings: the help of each line, and whether its label and its value fit next to each other.
EVERY_LINE = """
import re
from enigma import eLabel, eSize, gFont
d = session.current_dialog
part, began = d["config"], d["config"].getCurrentIndex()
box, room = part.instance, eSize(5000, 200)
wide = lambda font, text: eLabel.calculateTextSize(font, text, room, True).width()
# The fonts of the list as the skin sets them (skin.py has the same defaults). enigma2 does not tell which it uses.
skin = "".join(open(path, errors="replace").read() for path in glob.glob("/usr/share/enigma2/MetrixHD/**/*.xml", recursive=True))
name = lambda which, default: re.findall('<configList[^>]*%s="([^"]+)"' % which, skin, re.I)[:1] or [default]
font = lambda text: gFont(text.split(";")[0], int(text.split(";")[1]))
entry, value_font = font(name("entryFont", "Regular;20")[0]), font(name("valueFont", "Regular;18")[0])
bad = []
for number, (label, element) in enumerate(part.list):
    part.setCurrentIndex(number)
    value = str(element.getText()) if hasattr(element, "getText") else ""
    needs, has = wide(entry, label) + wide(value_font, value), box.size().width()
    if needs > has:
        bad.append("line: %s | %s needs %d, has %d" % (label, value, needs, has))
    bad += ["%s: %s needs %s, has %s" % (x["name"], x["text"], x["needs"], x["has"]) for x in cut_off(d)
            if x["needs"][0] > x["has"][0] + 3 or x["needs"][1] > x["has"][1] * 1.5]  # less is no letter
part.setCurrentIndex(began)
result = sorted(set(bad))
"""


def does_not_fit(camalert):
    look = package_files("dvb_testfarm.screens").joinpath("inside.py").read_text("utf-8")
    return camalert.dut.python(look + EVERY_LINE)


def start(camalert, language, **settings):
    """enigma2 in this language, with CamAlert in it."""
    code, country = language.split("_")
    camalert.start(titles="front_door=%s" % OWN_NAMES[language] if language in OWN_NAMES else "", **settings)
    with camalert.screens.stopped():
        text = camalert.dut.read(farm.SETTINGS).decode()
        kept = [line for line in text.splitlines() if not line.startswith(("config.misc.locale=", "config.misc.language=",
                                                                           "config.misc.country="))]
        camalert.dut.write(farm.SETTINGS, "\n".join([*kept, "config.misc.locale=" + language, "config.misc.language=" + code,
                                                     "config.misc.country=" + country, ""]).encode())
    used = camalert.dut.python("from Components.International import international\nresult = international.getLocale()")
    assert used == language


@pytest.mark.parametrize("language", LANGUAGES)
def test_settings_fit(camalert, screens, language):
    start(camalert, language, **ALL_ON)
    settings = farm.Settings(camalert)
    settings.main.picture("the first screen")
    if language == "nl_NL":
        assert settings.now.read().selected == "CamAlert inschakelen"
    problems = {"first screen": does_not_fit(camalert)}
    for section in settingsui.sections("enigma2"):
        settings.open_section(section)
        settings.now.picture(section)
        problems[section] = does_not_fit(camalert)
        settings.back("red")
    assert {where: found for where, found in problems.items() if found} == {}


@pytest.mark.parametrize("language", LANGUAGES)
def test_other_screens_fit(camalert, screens, language):
    start(camalert, language, text_size="xlarge", tour_interval="60")
    camalert.show("front_door", sec="60", priority="high", label="Person")
    window = camalert.wait_for_window(lambda w: w["error"] is None)
    screens.picture("the window")
    if language in OWN_NAMES:
        assert OWN_NAMES[language] in window["title"]
    cut = {"window": in_window(camalert, "window")}
    camalert.show("garden", mode="notify", sec="60", priority="alarm", label="Person")
    camalert.wait_for_window(lambda w: w["error"] is None, name="notice")
    screens.picture("the notification")
    cut["notice"] = in_window(camalert, "notice")
    camalert.api("hide", "POST")
    camalert.wait_until_gone()
    for name in ("camalert mosaic", "camalert tour", "camalert events"):
        shown = screens.open(name)
        shown.picture(name)
        cut[name] = [part["text"] for part in shown.read().cut_off]
        shown.close()
    settings = farm.Settings(camalert)
    menu = settings.now.press("menu", opens="choice list")
    menu.picture("the menu")
    menu.press("down", "ok")
    shown = screens.wait_for("camalert diagnostics")
    wait_until(lambda: "4" in shown.read().texts["text"] and "8099" in shown.read().texts["text"], 15, "the diagnostics")
    shown.picture("the diagnostics")
    cut["diagnostics"] = [part["text"] for part in shown.read().cut_off]
    assert {where: found for where, found in cut.items() if found} == {}


def in_window(camalert, name):
    """The same as cut_off of a screen, for a window that is not the one with the remote control."""
    look = package_files("dvb_testfarm.screens").joinpath("inside.py").read_text("utf-8")
    return camalert.python(look + "\nresult = [part['text'] for part in cut_off(ctl.%s)]" % name)
