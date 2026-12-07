"""Preserve Android.18 host and Android.8 stylus/vendor overlays independently.

Only the obsolete canvas implementation is separated. These checks ensure
the split does not discard source transformations. The original legacy
entry points continue applying the same stages in the same order.
"""
from pathlib import Path
from unittest.mock import patch
import unittest
import tempfile

import patch_android18_modal_and_gestures as a18
import patch_android8_wheel_touch as a8


class OverlaySeparation(unittest.TestCase):
    def test_android18_order(self):
        calls = []
        with patch.object(a18, "patch_host", side_effect=lambda root: calls.append(("host", root))), \
             patch.object(a18, "patch_legacy_canvas", side_effect=lambda root: calls.append(("canvas", root))):
            a18.patch(Path("dummy"))
        self.assertEqual(calls, [("host", Path("dummy")), ("canvas", Path("dummy"))])

    def test_android8_order(self):
        calls = []
        with patch.object(a8, "patch_stylus", side_effect=lambda root: calls.append("stylus")), \
             patch.object(a8, "patch_legacy_canvas", side_effect=lambda root: calls.append("canvas")), \
             patch.object(a8, "install_vendor_hook", side_effect=lambda root: calls.append("vendor")):
            a8.patch(Path("dummy"))
        self.assertEqual(calls, ["stylus", "canvas", "vendor"])

    def test_vendor_hook_without_legacy_canvas(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "tools").mkdir()
            (root / "lib").mkdir()
            shell = root / "lib/build-common.sh"
            shell.write_text('cp -a "$ROOT/vendor/android-activity" "$SRC/vendor/android-activity"\n')
            a8.install_vendor_hook(root)
            source = shell.read_text()
            self.assertIn('patch_android8_wheel_touch.py" "$SRC" --vendor', source)
            self.assertIn('patch_android8_ime_reset.py" "$SRC" --vendor', source)
            for name in ("patch_android8_wheel_touch.py", "patch_android8_ime_reset.py", "stylus_native.rs"):
                self.assertEqual((root / "tools" / name).read_bytes(), (Path(a8.__file__).parent / name).read_bytes())
            self.assertFalse((root / "source").exists())


if __name__ == "__main__":
    unittest.main()
