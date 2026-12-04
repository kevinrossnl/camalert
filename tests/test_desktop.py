"""Desktop app for Windows and Linux (#144, #145): generated files up to date, the MSIX manifest with the Microsoft
Store identity, every text of the C# code in the catalogue, the contract table of the JS reference, the CI and
release jobs. The C# tests themselves run in the CI area desktop (dotnet test)."""
import json
import os
import re
import subprocess
import sys
import unittest
import xml.etree.ElementTree as ET

import _paths

ROOT = _paths.ROOT
DESKTOP = os.path.join(ROOT, "players", "desktop")
sys.path.insert(0, os.path.join(ROOT, "tools"))
import build_desktop  # noqa: E402


def sources():
    for base, dirs, files in os.walk(os.path.join(DESKTOP, "src")):
        dirs[:] = [d for d in dirs if d not in ("bin", "obj")]
        for f in files:
            if f.endswith((".cs", ".axaml")):
                yield os.path.join(base, f)


class TestDesktop(unittest.TestCase):
    def test_generated_core_json_up_to_date(self):
        self.assertEqual(build_desktop.stale(), [], "run python3 tools/build_desktop.py update")
        data = json.loads(build_desktop.core_json())
        self.assertIn("rtsp_port", data["settings"])
        self.assertEqual(data["version"], build_desktop.version())

    def test_msix_manifest_has_the_store_identity(self):
        """The reserved Microsoft Store name: identity, publisher, publisher display name in one place (STORE)."""
        m = build_desktop.manifest("1.5.0")
        self.assertNotIn("{", m.split("-->", 1)[1], "a placeholder is left")
        ns = {"m": "http://schemas.microsoft.com/appx/manifest/foundation/windows10",
              "d": "http://schemas.microsoft.com/appx/manifest/desktop/windows10"}
        root = ET.fromstring(m)
        ident = root.find("m:Identity", ns)
        self.assertEqual(ident.get("Name"), "CamAlert.CamAlert")
        self.assertEqual(ident.get("Publisher"), "CN=9F355CAC-64CF-45D9-9932-AB72972D61DD")
        self.assertEqual(ident.get("Version"), "1.5.0.0")
        self.assertEqual(root.find("m:Properties/m:PublisherDisplayName", ns).text, build_desktop.STORE["publisher_display_name"])
        task = root.find(".//d:StartupTask", ns)
        self.assertEqual(task.get("TaskId"), build_desktop.STARTUP_TASK_ID)
        self.assertEqual(build_desktop.msix_version("1.5.0-beta.2"), "1.5.0.0")
        self.assertEqual(build_desktop.msix_version("2"), "2.0.0.0")
        text = open(os.path.join(ROOT, "docs", "players", "windows.md"), encoding="utf-8").read()
        for v in ("CamAlert.CamAlert", build_desktop.STORE["publisher"], build_desktop.STORE["package_family_name"],
                  build_desktop.STORE["store_id"]):
            self.assertIn(v, text, "docs/players/windows.md names the Store identity")

    def test_every_text_of_the_code_is_in_the_catalogue(self):
        with open(os.path.join(DESKTOP, "i18n", "strings.json"), encoding="utf-8") as f:
            listed = set(json.load(f))
        used = set()
        for p in sources():
            text = open(p, encoding="utf-8").read()
            used |= set(re.findall(r'(?<![A-Za-z])(?:_t|t|T)\("((?:[^"\\]|\\.)*)"\)', text))
        self.assertEqual(sorted(used - listed), [], "add them to players/desktop/i18n/strings.json, then i18n.py update")
        with open(os.path.join(DESKTOP, "src", "CamAlert.Desktop", "Assets", "i18n.json"), encoding="utf-8") as f:
            cat = json.load(f)
        self.assertEqual(set(cat), {"en", "nl", "de", "fr", "it", "pl"})

    def test_contract_table_follows_the_js_reference(self):
        """browser_api.json is written from players/web/core: a change there needs the C# port to follow."""
        r = subprocess.run(["node", os.path.join(DESKTOP, "tests", "contract", "browser_api.mjs"), "--check"],
                           cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        self.assertEqual(r.returncode, 0, r.stdout.decode())

    def test_no_secret_in_logs_or_settings(self):
        """The token and the MQTT password never go into player.json, a log line or a report (the code paths)."""
        files = open(os.path.join(DESKTOP, "src", "CamAlert.Desktop.Core", "Files.cs"), encoding="utf-8").read()
        self.assertIn("protector.Protect(c.Token)", files)
        self.assertIn("protector.Protect(c.MqttPassword)", files)
        app = open(os.path.join(DESKTOP, "src", "CamAlert.Desktop", "App.axaml.cs"), encoding="utf-8").read()
        self.assertIn("Report.Redact(line)", app)
        player = open(os.path.join(DESKTOP, "src", "CamAlert.Desktop.Core", "DesktopPlayer.cs"), encoding="utf-8").read()
        self.assertIn("Report.Redact(message)", player)

    def test_versions_and_packages(self):
        props = open(os.path.join(DESKTOP, "Directory.Build.props"), encoding="utf-8").read()
        self.assertIn("<Version Condition=\"'$(Version)' == ''\">0.0.0</Version>", props)
        with open(os.path.join(DESKTOP, "global.json"), encoding="utf-8") as f:
            self.assertTrue(json.load(f)["sdk"]["version"].startswith("10."))
        csproj = open(os.path.join(DESKTOP, "src", "CamAlert.Desktop", "CamAlert.Desktop.csproj"), encoding="utf-8").read()
        self.assertIn("<VlcWindowsX86Enabled>false</VlcWindowsX86Enabled>", csproj, "x64 only: keeps the package small")
        iss = open(os.path.join(DESKTOP, "packaging", "installer.iss"), encoding="utf-8").read()
        self.assertIn("PrivilegesRequired=lowest", iss)
        self.assertIn("uninsdeletevalue", iss)

    def test_release_jobs(self):
        try:
            import yaml
        except ImportError:
            self.skipTest("pyyaml missing")
        with open(os.path.join(ROOT, ".github", "workflows", "release.yml"), encoding="utf-8") as f:
            jobs = yaml.safe_load(f)["jobs"]
        self.assertIn("tools/build_desktop.py dist dist", json.dumps(jobs["desktop"]))
        win = jobs["desktop-windows"]
        self.assertEqual(win["runs-on"], "windows-latest")
        text = json.dumps(win)
        self.assertIn("makeappx", text)
        self.assertIn("installer.iss", text)
        self.assertNotIn(".msix", json.dumps(win["steps"][-1]), "the Store MSIX is not a release asset")


if __name__ == "__main__":
    unittest.main()
