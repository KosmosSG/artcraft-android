import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import patch_unsaved_dcs

GOOD = """impl WordApp {
    /// Answer the Save Changes prompt of the running close operation.
    pub(crate) fn answer_save_changes(&mut self, answer: CloseAnswer) -> Result<Value, String> {
        self.apply_close_answer(answer, false)
    }

    pub(crate) fn pump_close_prompt(&mut self) {
        let Some((window, id)) = self.closing.as_ref().and_then(|c| c.prompt.map(|id| (c.window, id))) else { return };
        let Some(result) = self.window_dialog_host_mut(window).and_then(|host| host.take_by_id::<HostedUnsavedChangesDialog>(id)) else { return };
        if let Some(ctx) = self.ctx.as_ref() {
            crate::dialogs::chrome::forget_nudge(ctx, id);
        }
    }
}
"""

class WordcraftV0200DcsTest(unittest.TestCase):
    def _fixture(self, source):
        tmp = tempfile.TemporaryDirectory()
        root = Path(tmp.name)
        target = root / "crates/ui-egui/src/app/files.rs"
        target.parent.mkdir(parents=True)
        target.write_text(source, encoding="utf-8")
        return tmp, root, target

    def test_craft_hosted_prompt_routes_dcs_through_existing_close_guard(self):
        tmp, root, target = self._fixture(GOOD)
        self.addCleanup(tmp.cleanup)
        patch_unsaved_dcs.apply(root)
        result = target.read_text(encoding="utf-8")
        self.assertIn("WC_ANDROID_CRAFT_UI_DCS_V1", result)
        self.assertIn("android_unsaved_dcs_active", result)
        self.assertIn("remove_temp::<u8>", result)
        self.assertIn("wordcraft.unsaved.dcs", result)
        self.assertIn("CloseAnswer::DontSave", result)
        self.assertIn("CloseAnswer::Cancel", result)
        self.assertIn("CloseAnswer::Save", result)
        self.assertIn("self.answer_save_changes(answer)", result)

    def test_input_recovery_routes_touch_and_generic_motion_to_native_activity(self):
        source = (Path(__file__).parent / "WordCraftExtension.java.inc").read_text(encoding="utf-8")
        self.assertIn("WC_ANDROID_INPUT_RECOVERY_PASSTHROUGH_V1", source)
        self.assertIn("if (wcInputRecoveryPassthrough()) return super.dispatchTouchEvent(event);", source)
        self.assertIn("if (wcInputRecoveryPassthrough()) return super.dispatchGenericMotionEvent(event);", source)
        self.assertLess(source.index("if (wcInputRecoveryPassthrough()) return super.dispatchTouchEvent(event);"), source.index("if (wcDispatchClassifiedTrackpad(event)) return true;"))
        self.assertLess(source.index("if (wcInputRecoveryPassthrough()) return super.dispatchGenericMotionEvent(event);"), source.index("if (wcDispatchClassifiedTrackpad(event)) return true;", source.index("@Override public boolean dispatchGenericMotionEvent")))

    def test_missing_framework_anchor_fails_without_mutating_file(self):
        source = "impl WordApp { pub(crate) fn pump_close_prompt(&mut self) {} }"
        tmp, root, target = self._fixture(source)
        self.addCleanup(tmp.cleanup)
        before = target.read_text(encoding="utf-8")
        with self.assertRaises(RuntimeError):
            patch_unsaved_dcs.apply(root)
        self.assertEqual(target.read_text(encoding="utf-8"), before)

if __name__ == "__main__":
    unittest.main()
