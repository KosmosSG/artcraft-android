"""Source-overlay checks for the v0.25.2 migration, without a legacy canvas checkout.

These test patch isolation, not actual Android gesture behavior. The candidate
must still pass the real generated-tree and Rust behavioral gates before ARM64.
"""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from patch_android5_first_pinch_menu import patch_menu
from patch_android7_trackpad_relaunch import patch_trackpad, patch_startup
from test_android7_startup import ACTIVITY_FRAGMENTS


ADAPTER = """        // PhotoCraft parity: do NOT rewrite Android native wheel sources
        // into Trackpad. Let egui-winit deliver original wheel phase/delta;
        // this avoids competing inertial scroll paths on MagicOS.
        // Trigger high-refresh redraws only during actual gestures
        vc_quit_after_native
"""


class OverlayIsolation(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.adapter = self.root / "adapters/vectorcraft/src/lib.rs"
        self.adapter.parent.mkdir(parents=True)
        self.adapter.write_text(ADAPTER)
        self.activity = self.root / "adapters/vectorcraft/java/com/artcraft/vectorcraft/VectorCraftActivity.java"
        self.activity.parent.mkdir(parents=True)
        self.activity.write_text(ACTIVITY_FRAGMENTS)

    def test_menu_only_preserves_touch_exclusion_and_horizontal_axis(self):
        patch_menu(self.root)
        result = self.adapter.read_text()
        self.assertIn("if egui::Popup::is_any_open(ctx)", result)
        self.assertIn("egui::Event::Touch { .. }", result)
        self.assertIn("unit: egui::MouseWheelUnit::Point", result)
        self.assertEqual(result.count("delta.y = -delta.y;"), 1)
        self.assertNotIn("delta.x =", result)
        self.assertEqual(self.activity.read_text(), ACTIVITY_FRAGMENTS)

    def test_trackpad_is_separate_and_preserves_menu(self):
        patch_menu(self.root)
        patch_trackpad(self.root)
        result = self.adapter.read_text()
        self.assertEqual(result.count("delta.y = -delta.y;"), 1)
        self.assertEqual(result.count("delta.x *= -1.15;"), 1)
        self.assertEqual(result.count("delta.y *= -1.15;"), 1)
        self.assertIn("if !modifiers.any()", result)
        self.assertEqual(result.count("egui::Event::Touch { .. }"), 2)
        self.assertEqual(self.activity.read_text(), ACTIVITY_FRAGMENTS)
        self.assertFalse((self.root / "source").exists())

    def test_startup_runs_independently_without_canvas_or_adapter_mutation(self):
        patch_menu(self.root)
        patch_trackpad(self.root)
        before = self.adapter.read_text()
        patch_startup(self.root)
        self.assertEqual(self.adapter.read_text(), before)
        java = self.activity.read_text()
        self.assertIn("main_looper_max_delay_ms", java)
        self.assertIn("removeCallbacks(vcMainWatchTick)", java)
        self.assertIn("postDelayed(this::dismissStartupCover, 120)", java)

    def test_menu_anchor_drift_fails_without_writing(self):
        changed = ADAPTER.replace("PhotoCraft parity", "Changed")
        self.adapter.write_text(changed)
        with self.assertRaises(ValueError):
            patch_menu(self.root)
        self.assertEqual(self.adapter.read_text(), changed)


if __name__ == "__main__":
    unittest.main()
