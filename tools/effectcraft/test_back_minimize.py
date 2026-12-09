"""Source contracts for EffectCraft Android keyboard and gesture isolation."""
import unittest
from patch_back_minimize import rewrite, rewrite_native_queue, rewrite_winit, NATIVE_ANCHOR, WINIT_ANCHOR, LIB_INSERT

FIXTURE = """public final class __CLASS__ extends NativeActivity {
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
    }
    @Override public void onWindowFocusChanged(boolean hasFocus) {
        super.onWindowFocusChanged(hasFocus);
    }
    @Override public boolean dispatchKeyEvent(android.view.KeyEvent event) {
        if (ecConsumeDialogKey(event) || ecConsumePhysicalShortcut(event)) return true;
        return super.dispatchKeyEvent(event);
    }
    @Override protected void onDestroy() {
        super.onDestroy();
    }
}
"""
class BackMinimizeTests(unittest.TestCase):
    def test_gesture_positive_evidence_only(self):
        result = rewrite(FIXTURE)
        for marker in ("moveTaskToBack(true)", "OnBackAnimationCallback", "onBackProgressed",
                       "if (gesture) activity.ecBackgroundTask()", "unregisterOnBackInvokedCallback",
                       "ecUnregisterBack.run()", "WindowInsets.Type.ime()"):
            self.assertIn(marker, result)
        self.assertNotIn("finishAndRemoveTask()", result)
        self.assertIn("void onBackPressed() {\n        ecQueueEditorAction(4);",result)
    def test_keys_stay_editor_and_restore_focus(self):
        result = rewrite(FIXTURE)
        self.assertIn("event.getKeyCode() == KeyEvent.KEYCODE_ESCAPE", result)
        self.assertIn("event.getKeyCode() == KeyEvent.KEYCODE_BACK", result)
        self.assertIn("ecQueueEditorAction(4);", result)
        self.assertIn("ecCtrlKeys.clear(); ecDialogKeys.clear();", result)
        self.assertIn("if (imeWanted && !ecDialogActive) imeShow();", result)
    def test_native_keys_and_save_as(self):
        result = rewrite_native_queue(NATIVE_ANCHOR)
        self.assertIn("4 | 111 => 1", result)
        self.assertIn("47 if ctrl && !alt && !meta", result)
        self.assertIn("43 if ctrl", result)
        self.assertIn("42 if ctrl && alt", result)
        self.assertIn("EC_NATIVE_EDITOR_HELD.fetch_and", result)
        self.assertIn("EC_NATIVE_EDITOR_PENDING.fetch_or", result)
        self.assertIn("queue.finish_event(ndk_event, true)", result)
        self.assertNotIn("EC_NATIVE_BACK_PENDING.store", result)
        self.assertIn("ecNativeEditorKeys", LIB_INSERT)
        self.assertIn("EC_NATIVE_EDITOR_PENDING.swap", LIB_INSERT)
        self.assertIn("android_app.ec_drain_native_back_to_background();", rewrite_winit(WINIT_ANCHOR))
    def test_anchor_drift(self):
        with self.assertRaises(RuntimeError):
            rewrite(rewrite(FIXTURE))
        for transform in (rewrite_native_queue, rewrite_winit):
            with self.assertRaises(RuntimeError):
                transform("unexpected source")
