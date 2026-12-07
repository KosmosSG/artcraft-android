"""Cheap generated-source checks for the isolated v0.25.2 overlay."""
import argparse
from pathlib import Path
from tempfile import TemporaryDirectory
import shutil
import unittest

from patch_v0252_android1_canvas_input import CHANGES, patch


class SourceOverlayTests(unittest.TestCase):
    def test_pinned_tree_and_fail_closed(self):
        with TemporaryDirectory() as temp:
            tree = Path(temp)
            paths = {relative for relative, _, _ in CHANGES}
            for relative in paths:
                dst = tree / relative
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(UPSTREAM / relative, dst)
            original = {p: (tree / p).read_text() for p in paths}
            patch(tree)
            generated = {p: (tree / p).read_text() for p in paths}
            for p in paths:
                self.assertNotEqual(original[p], generated[p], p)
            runtime = generated["source/craft-libs/crates/ui-contract/src/runtime/wheel.rs"]
            canvas = generated["source/craft-libs/crates/ui-canvas/src/canvas/mod.rs"]
            host = generated["source/vectorcraft/crates/ui-egui/src/canvas.rs"]
            self.assertIn("vc_canvases.len() == 1", runtime)
            self.assertIn("state.shares.is_empty()", runtime)
            self.assertIn("native || competing", runtime)
            self.assertIn("frame.as_ref().is_some_and(|f| f.multi_touch.is_some())", runtime)
            self.assertIn("hover.is_none() && !vc_native", runtime)
            self.assertIn("!vc_pointer_down && !vc_other_input", runtime)
            self.assertIn("!vc_overlay && !vc_field", runtime)
            self.assertIn("OpenFilter::Modal", runtime)
            self.assertIn("vc_android_input: false", canvas)
            self.assertIn("wheel.at.unwrap_or_else(|| view.rect.center())", canvas)
            self.assertIn("kind == BodyKind::Live", host)
            self.assertIn("!app.any_dialog_open()", host)
            self.assertNotIn("app.ui.dialog.is_none()", host)
            # Failed reapplication must not write even one file.
            with self.assertRaises(ValueError):
                patch(tree)
            self.assertEqual(generated, {p: (tree / p).read_text() for p in paths})
            # A late anchor failure must leave all previous files untouched.
            for p, source in original.items():
                (tree / p).write_text(source)
            p, anchor, _ = CHANGES[-1]
            changed = original[p].replace(anchor, "unexpected source drift", 1)
            (tree / p).write_text(changed)
            original[p] = changed
            with self.assertRaises(ValueError):
                patch(tree)
            self.assertEqual(original, {p: (tree / p).read_text() for p in paths})


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("builder", type=Path)
    UPSTREAM = parser.parse_args().builder
    unittest.main(argv=[__file__])
