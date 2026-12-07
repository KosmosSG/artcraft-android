"""Static tests for the generated Activity's Back-only lifecycle change."""
import unittest
from patch_back_minimize import rewrite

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
    def test_fail_closed_on_existing_handler(self):
        with self.assertRaisesRegex(RuntimeError,"existing Back handler"):
            rewrite(rewrite(FIXTURE))
    def test_fail_closed_on_missing_lifecycle(self):
        with self.assertRaisesRegex(RuntimeError,"anchor drift"):
            rewrite(FIXTURE.replace("super.onCreate(savedInstanceState);","other();"))
