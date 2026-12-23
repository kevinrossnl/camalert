import os
import re
import time
import unittest

import _paths  # noqa: E402
from enigma2.harness import e2fake

SRC = os.path.join(_paths.ENIGMA2, "__init__.py")


class TestDefaultTimes(unittest.TestCase):
    def test_active_hours_in_every_time_zone(self):
        """ConfigClock takes a moment and shows it in local time: 07:00 was 08:00 in Amsterdam and 02:00 in New York."""
        before = os.environ.get("TZ")
        try:
            for zone in ("UTC", "CET-1CEST,M3.5.0,M10.5.0/3", "EST5EDT,M3.2.0,M11.1.0", "IST-5:30", "NZST-12NZDT,M9.5.0,M4.1.0/3"):
                os.environ["TZ"] = zone
                time.tzset()
                c = e2fake.install("openatv").config.plugins.camalert
                self.assertEqual((c.from_time.value, c.until_time.value), ([7, 0], [23, 0]), zone)
                e2fake.uninstall()
        finally:
            os.environ.pop("TZ", None)
            if before is not None:
                os.environ["TZ"] = before
            time.tzset()


class TestSettingsAreGuarded(unittest.TestCase):
    def test_every_setting_goes_through_add(self):
        """A broken saved value must not stop the plugin from loading (found on a receiver: ConfigClock)."""
        text = open(SRC, encoding="utf-8").read()
        self.assertFalse(re.search(r"^c\.[a-z_]+ = Config", text, re.M), "use _add(name, lambda: Config...)")
        self.assertGreater(len(re.findall(r'^_add\("', text, re.M)), 30)
