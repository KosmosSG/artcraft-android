"""Verify reduced-privilege updater against the original approved bridge fixture."""
import unittest
from pathlib import Path
from patch_v0260_browser_updater import rewrite

class BrowserUpdaterTests(unittest.TestCase):
    def fixture(self):
        return (Path(__file__).parent / "UpdaterBridge.java.inc").read_text() + "\n    public String ecWheelDeviceIds() { return \"\"; }\n"

    def test_browser_only(self):
        result = rewrite(self.fixture())
        for value in ('expected.equals(link)', 'ecVersion(version)', 'setPositiveButton("View Release"',
                      'Intent.ACTION_VIEW', 'setNeutralButton("Skip This Version"', 'release_notes',
                      'ecWheelDeviceIds', 'getBoolean("startup", false)'):
            self.assertIn(value, result)
        for value in ("ecBeginDownload", "PackageInstaller", "canRequestPackageInstalls",
                      "ACTION_MANAGE_UNKNOWN_APP_SOURCES", 'setPositiveButton("Install"'):
            self.assertNotIn(value, result)

    def test_reject_direct_installer(self):
        with self.assertRaisesRegex(RuntimeError, "direct APK installer"):
            rewrite(self.fixture() + "\necBeginDownload(result);")

    def test_reject_missing_stylus_boundary(self):
        with self.assertRaisesRegex(RuntimeError, "boundary drift"):
            rewrite(self.fixture().replace("ecWheelDeviceIds", "missing"))
