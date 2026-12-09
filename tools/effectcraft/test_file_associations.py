"""EffectCraft Android file-manager integration source contracts."""
import sys
import tomllib
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "lib"))
import file_associations

class FileManagerTests(unittest.TestCase):
    def test_project_types_and_share_filters(self):
        filters = tomllib.loads("intent_filter = " + file_associations.intent_filter_toml("effectcraft"))["intent_filter"]
        self.assertEqual(filters[0]["actions"], ["android.intent.action.MAIN"])
        mimes = {"application/x-effectcraft-project", "application/x-effectcraft-project+xml",
                 "application/x-effectcraft-template"}
        for action in ("VIEW", "SEND", "SEND_MULTIPLE"):
            offered = {d.get("mime_type") for f in filters
                       if "android.intent.action." + action in f["actions"]
                       for d in f.get("data", [])}
            self.assertTrue(mimes <= offered)
        patterns = [d for f in filters for d in f.get("data", []) if "path_pattern" in d]
        for ext in ("ecproj", "ecprojx", "ectemplate", "ECPROJ", "ECPROJX", "ECTEMPLATE"):
            for scheme in ("content", "file"):
                self.assertTrue(any(d["path_pattern"].endswith("." + ext)
                                    and d["scheme"] == scheme and d["host"] == "*"
                                    for d in patterns))
        self.assertFalse(any(d.get("scheme") in ("http", "https")
                             for f in filters for d in f.get("data", [])))

    def test_external_open_uses_guarded_ui(self):
        source = (ROOT / "lib/build-common.sh").read_text()
        self.assertIn('"ecproj" | "ecprojx" => "file.open"', source)
        self.assertIn('"ectemplate" => "essential.importTemplate"', source)
        self.assertIn("effectcraft_ui_egui::menus::invoke(&mut self.inner, _ctx, command", source)
        self.assertIn("self.inner.dialog.is_some() { return; }", source)
        self.assertIn('incoming_count = 1 if app == "effectcraft" else 16', source)

    def test_external_working_copy_and_mime(self):
        source = (ROOT / "templates/android/SafActivity.java").read_text()
        self.assertIn("newIncomingEffectCraftStage(name, uri)", source)
        self.assertIn("if (!first.exists()) return first;", source)
        self.assertIn('!"content".equals(scheme) && !"file".equals(scheme)', source)
        self.assertIn('lower.endsWith(".ecprojx")', source)
        self.assertIn("application/x-effectcraft-project+xml", source)

    def test_save_as_dialog(self):
        source = (ROOT / "templates/android/SafActivity.java").read_text()
        for marker in ("ecShowProjectSaveDialog", "Project file name", "Spinner.MODE_DROPDOWN",
                       "Choose location", "startSaveDocument(id, raw + selected)", "setOnKeyListener",
                       "Untitled Project", "body.requestFocus()", "getSelectedItemPosition()"):
            self.assertIn(marker, source)

    def test_save_as_selected_format_highlight(self):
        source = (ROOT / "templates/android/SafActivity.java").read_text()
        for marker in ("pos == formats.getSelectedItemPosition()", "selected ? selectedFill : panel",
                       'selected ? "✓  " : "     "', "state_hovered", "state_focused",
                       "state_pressed", 'selected ? ", selected" : ""',
                       "formats.setDropDownWidth(right - left)"):
            self.assertIn(marker, source)

if __name__ == "__main__":
    unittest.main()
