"""Exercise the generated Python and resulting Rust field, not just patch text."""
import re
import tempfile
import unittest
from pathlib import Path
from patch_craft_runtime_v0201 import transform


FIXTURE = '''    (staging_dir / "Cargo.toml").write_text(manifest)
    app_upper = re.sub(r"[^A-Za-z0-9]", "_", app).upper()
    (staging_dir / "src" / "lib.rs").write_text(entry)'''
ENTRY = """struct AndroidShell {
    inner: WordApp,
}
Self { inner, app, ime,
Box::new(move |_cc| Ok(Box::new(shell)))
embed::before_input
embed::before_ui
embed::logic
panels.pump_with
"""


class CraftRuntimeGeneratorTest(unittest.TestCase):
    def generate(self, app):
        with tempfile.TemporaryDirectory() as directory:
            stage = Path(directory)
            (stage / "src").mkdir()
            scope = dict(app=app, staging_dir=stage,
                         manifest="[dependencies]\n", entry=ENTRY, re=re)
            exec(compile("if True:\n" + transform(FIXTURE),
                         "<generated-launcher-fixture>", "exec"), scope)
            return (stage / "src" / "lib.rs").read_text(), (stage / "Cargo.toml").read_text(), scope

    def test_wordcraft_field_has_real_newline_and_lifecycle(self):
        source, manifest, scope = self.generate("wordcraft")
        self.assertIn("inner: WordApp,\n    wc_file_panels: Option<craft::dialogs::service::FilePanels>,", source)
        self.assertNotIn(r"inner: WordApp,\n", source)
        self.assertIn("Self { inner, wc_file_panels: None, app, ime,", source)
        self.assertIn("embed::install(ctx, spec", source)
        self.assertIn("craft = { workspace = true", manifest)
        self.assertIn("embed::before_input", scope["inner_hook"])
        self.assertIn("embed::logic", scope["inner_logic"])
        self.assertIn("embed::before_ui", scope["inner_ui"])

    def test_other_apps_unchanged(self):
        source, manifest, scope = self.generate("photocraft")
        self.assertEqual(source, ENTRY)
        self.assertEqual(manifest, "[dependencies]\n")
        self.assertNotIn("inner_hook", scope)

    def test_changed_anchor_fails_closed(self):
        with self.assertRaises(RuntimeError):
            transform(FIXTURE.replace("app_upper", "unknown_anchor"))


if __name__ == "__main__":
    unittest.main()
