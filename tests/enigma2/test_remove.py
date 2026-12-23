"""#167: what the package leaves behind when it is removed: the script of the package itself, on a pretended receiver."""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

import _paths
from enigma2.harness import e2fake

sys.path.insert(0, os.path.join(_paths.ROOT, "tools"))
import build_ipk  # noqa: E402

LIST, LISTS, MADE = "userbouquet.camalert.tv", "bouquets.tv", "camalert_bouquet.md5"
OWN = '#NAME Bouquets (TV)\n#SERVICE 1:7:1:0:0:0:0:0:0:0:FROM BOUQUET "userbouquet.favourites.tv" ORDER BY bouquet\n'


class TestRemove(unittest.TestCase):
    def setUp(self):
        self.env = e2fake.install("openatv")
        self.env.config.plugins.camalert.server.value = "http://192.168.1.10:1984"
        import CamAlert.bouquet as bouquet
        self.bouquet = bouquet
        self.dir = tempfile.mkdtemp() + "/"
        bouquet.E2 = self.dir
        self.write(LISTS, OWN)
        self.bouquet.apply(["front_door", "garden"])

    def tearDown(self):
        shutil.rmtree(self.dir)
        e2fake.uninstall()

    def write(self, name, text):
        with open(self.dir + name, "w") as f:
            f.write(text)

    def read(self, name):
        with open(self.dir + name) as f:
            return f.read()

    def remove(self, *words):
        root = self.dir + "root"  # nothing outside the folder of this test
        script = build_ipk.POSTRM.replace("/etc/enigma2/", self.dir)
        for path in ("/usr/lib/", "/etc/avahi/"):
            script = script.replace(path, root + path)
        done = subprocess.run(["sh", "-c", script, "postrm"] + list(words), capture_output=True, text=True)
        self.assertEqual((done.returncode, done.stderr), (0, ""))
        return done.stdout

    def test_the_list_that_camalert_made_goes(self):
        self.assertIn(LIST, self.read(LISTS))
        self.remove("remove")
        self.assertEqual(os.listdir(self.dir), [LISTS])
        self.assertEqual(self.read(LISTS), OWN)

    def test_a_list_with_something_of_the_user_stays(self):
        self.write(LIST, self.read(LIST) + "#SERVICE 1:64:0:0:0:0:0:0:0:0::My own line\n")
        said = self.remove("remove")
        self.assertIn("My own line", self.read(LIST))
        self.assertIn(LIST, self.read(LISTS))
        self.assertIn(LIST + " stays", said)
        self.assertFalse(os.path.exists(self.dir + MADE))

    def test_a_list_of_unknown_origin_stays(self):
        """Written by an older CamAlert, which did not note what it made, or empty by accident."""
        for note in (None, ""):
            if note is None:
                os.remove(self.dir + MADE)
            else:
                self.write(MADE, note)
            self.remove("remove")
            self.assertIn("front_door", self.read(LIST))
            self.assertIn(LIST, self.read(LISTS))

    def test_a_list_of_an_older_camalert_is_known_after_the_next_check(self):
        os.remove(self.dir + MADE)
        self.assertEqual(self.bouquet.apply(["front_door", "garden"]), (False, 2))
        self.remove("remove")
        self.assertFalse(os.path.exists(self.dir + LIST))

    def test_files_of_the_user_stay_and_it_says_so(self):
        for name in ("camalert_devices.conf", "camalert_cameras.conf"):
            self.assertNotIn(name, self.remove("upgrade"))
            self.write(name, "garden|onvif|192.0.2.30:80|user|password\n")
        said = self.remove("remove")
        for name in ("camalert_devices.conf", "camalert_cameras.conf"):
            self.assertIn("password", self.read(name))
            self.assertIn(name + " stays. It can hold passwords", said)

    def test_an_update_keeps_everything(self):
        self.write("camalert_devices.conf", "x")
        before = {name: self.read(name) for name in os.listdir(self.dir)}
        self.assertEqual(self.remove("upgrade"), "")
        self.assertEqual({name: self.read(name) for name in os.listdir(self.dir)}, before)


if __name__ == "__main__":
    unittest.main()
