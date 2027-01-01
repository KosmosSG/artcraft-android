"""Source contracts for EffectCraft Android keyboard and gesture isolation."""
import unittest
from patch_back_minimize import rewrite, rewrite_native_queue, rewrite_winit, NATIVE_ANCHOR, WINIT_ANCHOR, LIB_INSERT, MOTION_ANCHOR, rewrite_native_motion, preserve_navigation_java, preserve_navigation_rust_shell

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
        for marker in ("void ecConsumeEdgeBack()", "OnBackAnimationCallback", "onBackProgressed",
                       "if (gesture) activity.ecConsumeEdgeBack()", "unregisterOnBackInvokedCallback",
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
    def test_native_edge_swipe_is_finger_only_and_commit_only(self):
        result = rewrite_native_motion(MOTION_ANCHOR)
        self.assertIn("AMotionEvent_getEventTime(raw)", result)
        self.assertIn("ec_native_edge_swipe(device, source, tool, action, count, x, y, event_time)", result)
        self.assertIn("queue.finish_event(ndk_event, true)", result)
        for marker in ("(source & 0x1002) != 0x1002 || tool != 1",
                       "x >= width - edge", "x <= edge", "count != 1",
                       "(width * 0.035).clamp(36.0, 64.0)",
                       "(swipe.width * 0.035).clamp(72.0, 144.0)",
                       "kind == 1 && swipe.valid && dx >= threshold",
                       "kind == 1 || kind == 3", "EC_NATIVE_EDITOR_PENDING.fetch_or(128",
                       "window.width() as u32", "elapsed > 1_200_000_000",
                       "dy <= dx * 0.70"):
            self.assertIn(marker, LIB_INSERT)
        self.assertNotIn("fetch_or(128", rewrite_native_queue(NATIVE_ANCHOR))
        activity = rewrite(FIXTURE)
        self.assertIn("progressed = fromEdge(event);", activity)
        self.assertNotIn("event.getTouchY() > 0f", activity)
        self.assertIn("event.getSwipeEdge() == android.window.BackEvent.EDGE_LEFT", activity)
        self.assertIn("event.getSwipeEdge() == android.window.BackEvent.EDGE_RIGHT", activity)
        self.assertNotIn("else activity.ecQueueEditorAction(4);", activity)
        self.assertIn("if ((actions & 128) != 0) ecConsumeEdgeBack();", activity)
        self.assertIn("!hasWindowFocus() || ecDialogActive", activity)
        self.assertNotIn("ecLastBackground", activity)
        self.assertNotIn("moveTaskToBack(", activity)
        self.assertNotIn("Toast", activity)
        self.assertNotIn('Log.i(TAG, "EffectCraft system Back received")', activity)
        self.assertIn("event.getKeyCode() == KeyEvent.KEYCODE_ESCAPE", activity)

    def test_navigation_is_not_hidden_by_either_fullscreen_handler(self):
        java = "controller.hide(WindowInsets.Type.systemBars());\n                            | View.SYSTEM_UI_FLAG_HIDE_NAVIGATION\n"
        patched = preserve_navigation_java(java)
        self.assertIn("controller.show(WindowInsets.Type.navigationBars());", patched)
        self.assertNotIn("SYSTEM_UI_FLAG_HIDE_NAVIGATION", patched)
        rust = "0x0000_0100 | 0x0000_0002 | 0x0000_0004 | 0x0000_0200 | 0x0000_0400 | 0x0000_1000;"
        self.assertNotIn("0x0000_0002", preserve_navigation_rust_shell(rust))

    def test_anchor_drift(self):
        with self.assertRaises(RuntimeError):
            rewrite(rewrite(FIXTURE))
        for transform in (rewrite_native_queue, rewrite_winit):
            with self.assertRaises(RuntimeError):
                transform("unexpected source")
