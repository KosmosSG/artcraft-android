"""Run with python3 -m unittest discover -s test -p test_hybrid_layout.py."""

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "lib"))
from hybrid_layout import EXPORT, MARK, activity, launcher
from patch_egui_winit_safe_area import hybrid_viewport


class Patches(unittest.TestCase):
    def test_launchers(self):
        for app in EXPORT:
            with self.subTest(app=app):
                if app in ("photocraft", "vectorcraft"):
                    source = (ROOT / "adapters" / app / "src/lib.rs").read_text()
                else:
                    source = """struct AndroidShell {
    inner: Editor,
}
impl AndroidShell {
    fn new(inner: Editor, app: AndroidApp) -> Self { Self { inner, app, } }
    fn open_incoming(&mut self, path: &str) {}
}
impl eframe::App for AndroidShell {
    fn logic(&mut self, ctx: &egui::Context, frame: &mut eframe::Frame) {}
    fn ui(&mut self, ui: &mut egui::Ui, frame: &mut eframe::Frame) {
        self.inner.ui(ui, frame);
    }
    fn raw_input_hook(&mut self, ctx: &egui::Context, raw: &mut egui::RawInput) {}
}"""
                patched = launcher(source, app)
                self.assertEqual(launcher(patched, app), patched)
                self.assertEqual(patched.count(MARK), 1)
                self.assertLess(
                    patched.index("if self.hybrid_frame(ui)"),
                    patched.index("self.inner.ui(ui"),
                )
                self.assertEqual(patched.count("hybrid_shell: Default::default()"), 1)
                with self.assertRaises(ValueError):
                    launcher(
                        source.replace("self.inner.ui(ui", "self.inner.layout(ui"), app
                    )

    def test_insets(self):
        java = activity((ROOT / "templates/android/SafActivity.java").read_text())
        self.assertEqual(activity(java), java)
        self.assertIn("Math.max(bottom, keyboard)", java)
        self.assertIn("unregisterOnBackInvokedCallback", java)
        window = hybrid_viewport((ROOT / "vendor/egui-winit/src/lib.rs").read_text())
        self.assertEqual(hybrid_viewport(window), window)
        self.assertIn("Rect::from_min_size(Pos2::ZERO, screen_size_in_points)", window)
        self.assertNotIn("screen_size_in_points.y - safe_insets_points.bottom", window)


if __name__ == "__main__":
    unittest.main()
