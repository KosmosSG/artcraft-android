"""Static tests for the generated Activity's Back-only lifecycle change."""
import unittest
from patch_back_minimize import rewrite, rewrite_native_queue, rewrite_winit, NATIVE_ANCHOR, WINIT_ANCHOR, LIB_INSERT

FIXTURE = """public final class __CLASS__ extends NativeActivity {
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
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
    def test_background_and_callback_lifetime(self):
        result=rewrite(FIXTURE)
        for marker in ("moveTaskToBack(true)", "void onBackPressed()", "Build.VERSION.SDK_INT >= 33",
                       "PRIORITY_DEFAULT", "registerOnBackInvokedCallback", "unregisterOnBackInvokedCallback",
                       "ecUnregisterBack.run()", "super.onDestroy()", "WindowInsets.Type.ime()", "imeHide()"):
            self.assertIn(marker,result)
        for forbidden in ("finish()", "finishAndRemoveTask()", "System.exit", "PRIORITY_OVERLAY"):
            self.assertNotIn(forbidden,result)
    def test_only_back_is_intercepted(self):
        result=rewrite(FIXTURE)
        self.assertIn("event.getKeyCode() == KeyEvent.KEYCODE_BACK", result)
        self.assertIn("event.getAction() == KeyEvent.ACTION_UP && !event.isCanceled()", result)
        self.assertIn("ecConsumeDialogKey(event) || ecConsumePhysicalShortcut(event)",result)
        self.assertIn("return super.dispatchKeyEvent(event)",result)
    def test_physical_keyboard_back_is_escape_not_background(self):
        result=rewrite(FIXTURE)
        self.assertIn("event.getScanCode() != 0",result)
        self.assertIn("event.getDeviceId() >= 0",result)
        self.assertIn("event.isFromSource(android.view.InputDevice.SOURCE_KEYBOARD)",result)
        self.assertIn("event.getAction(), KeyEvent.KEYCODE_ESCAPE",result)
        self.assertIn("if (ecKeyboardBack(event)) {",result)
        self.assertIn("event = ecBackAsEscape(event);",result)
        self.assertLess(result.index("event = ecBackAsEscape(event);"),
                        result.index("ecConsumeDialogKey(event) || ecConsumePhysicalShortcut(event)"))
        self.assertIn("} else {\n                if (event.getAction() == KeyEvent.ACTION_UP && !event.isCanceled()) ecBackgroundTask();",result)

    def test_native_physical_back_reaches_editor(self):
        result=rewrite_native_queue(NATIVE_ANCHOR)
        self.assertIn("AKeyEvent_getScanCode(raw)",result)
        self.assertIn("AInputEvent_getSource(raw)",result)
        self.assertIn("ec_scan != 0 || (id >= 0 && (ec_source & 0x101) == 0x101)",result)
        self.assertIn("if code == 4 && !ec_keyboard_back {",result)
        self.assertLess(result.index("if code == 4 && !ec_keyboard_back {"),
                        result.index(NATIVE_ANCHOR))
        self.assertNotIn("if code == 111",result)

    def test_fail_closed_on_existing_handler(self):
        with self.assertRaisesRegex(RuntimeError,"existing Back handler"):
            rewrite(rewrite(FIXTURE))
    def test_fail_closed_on_missing_lifecycle(self):
        with self.assertRaisesRegex(RuntimeError,"anchor drift"):
            rewrite(FIXTURE.replace("super.onCreate(savedInstanceState);","other();"))

    def test_native_queue_intercepts_only_system_back(self):
        result=rewrite_native_queue(NATIVE_ANCHOR)
        self.assertIn("if code == 4",result)
        self.assertIn("action == 1 && repeat == 0",result)
        self.assertIn("(flags & (0x20 | 0x100)) == 0",result)
        self.assertIn("queue.finish_event(ndk_event, true);",result)
        self.assertLess(result.index("if code == 4"),result.index(NATIVE_ANCHOR))
        self.assertIn("ec_stylus_native_capture",result)
    def test_native_bridge_drains_after_queue_and_posts_to_ui(self):
        result=rewrite_winit(WINIT_ANCHOR)
        self.assertTrue(result.startswith(WINIT_ANCHOR))
        self.assertIn("android_app.ec_drain_native_back_to_background();",result)
        self.assertIn("EC_NATIVE_BACK_PENDING.swap(false",LIB_INSERT)
        self.assertIn("ecNativeBackToBackground",LIB_INSERT)
        self.assertIn("runOnUiThread(this::ecBackgroundTask)",rewrite(FIXTURE))
    def test_native_anchor_drift_rejected(self):
        for transform in (rewrite_native_queue,rewrite_winit):
            with self.assertRaises(RuntimeError):
                transform("unexpected source")
