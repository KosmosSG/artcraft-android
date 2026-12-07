#!/usr/bin/env python3
"""EffectCraft-only Android Back: move the task to background, never finish it.

Apply to the disposable generated Activity template after all existing overlays.
Native dialogs and IME retain system priority; physical Escape and editor
shortcuts are unaffected. No swipe recognizer or background service is added.
"""
from pathlib import Path
import sys

METHODS = r'''
    // Android system Back (both edge gestures) is task minimisation, not Quit.
    private Runnable ecUnregisterBack;
    private void ecBackgroundTask() {
        if (isFinishing() || isDestroyed()) return;
        // Normally the IME handles Back first. Retain keyboard dismissal if
        // a device dispatches Back directly to the Activity while it is visible.
        if (Build.VERSION.SDK_INT >= 30) {
            Window window = getWindow();
            WindowInsets insets = window == null ? null : window.getDecorView().getRootWindowInsets();
            if (insets != null && insets.isVisible(WindowInsets.Type.ime())) {
                imeHide();
                return;
            }
        } else if (imeWanted) {
            imeHide();
            return;
        }
        if (!moveTaskToBack(true)) {
            Log.w(TAG, "Back: task could not move to background; editor kept open");
        }
    }

    // Legacy system Back and devices that opt out of predictive Back.
    @Override public void onBackPressed() {
        ecBackgroundTask();
    }

    // Keep references to API 33 classes out of the legacy Activity path.
    private static final class EcBackApi33 {
        static Runnable register(__CLASS__ activity) {
            android.window.OnBackInvokedDispatcher dispatcher = activity.getOnBackInvokedDispatcher();
            android.window.OnBackInvokedCallback callback = activity::ecBackgroundTask;
            dispatcher.registerOnBackInvokedCallback(
                android.window.OnBackInvokedDispatcher.PRIORITY_DEFAULT, callback);
            return () -> dispatcher.unregisterOnBackInvokedCallback(callback);
        }
    }
'''

def once(s, old, new):
    if s.count(old) != 1:
        raise RuntimeError("STOP: back gesture Activity anchor drift: " + old)
    return s.replace(old, new, 1)

def rewrite(source):
    for forbidden in ("void onBackPressed(", "registerOnBackInvokedCallback(", "ecBackgroundTask("):
        if forbidden in source:
            raise RuntimeError("STOP: existing Back handler must be reviewed: " + forbidden)
    source = once(source, "        super.onCreate(savedInstanceState);",
        "        super.onCreate(savedInstanceState);\n"
        "        if (Build.VERSION.SDK_INT >= 33) {\n"
        "            ecUnregisterBack = EcBackApi33.register(this);\n"
        "        }")
    source = once(source, "    @Override protected void onDestroy() {",
        "    @Override protected void onDestroy() {\n"
        "        if (ecUnregisterBack != null) {\n"
        "            ecUnregisterBack.run();\n"
        "            ecUnregisterBack = null;\n"
        "        }")
    # In the NativeActivity legacy path, prevent KEYCODE_BACK from falling
    # through to the native event queue as an editor Escape/close action.
    # IME receives its normal pre-IME dispatch before this Activity path.
    source = once(source, "    @Override public boolean dispatchKeyEvent(android.view.KeyEvent event) {",
        "    @Override public boolean dispatchKeyEvent(android.view.KeyEvent event) {\n"
        "        if (event != null && event.getKeyCode() == KeyEvent.KEYCODE_BACK) {\n"
        "            if (event.getAction() == KeyEvent.ACTION_UP && !event.isCanceled()) ecBackgroundTask();\n"
        "            return true;\n"
        "        }")
    if not source.rstrip().endswith("}"):
        raise RuntimeError("STOP: expected Activity class closing brace")
    return source.rstrip()[:-1] + METHODS + "\n}\n"

def apply(root):
    activity=Path(root)/"templates/android/SafActivity.java"
    activity.write_text(rewrite(activity.read_text(encoding="utf-8")),encoding="utf-8")
    print("PASS: API 33+ Back callback, legacy Back fallback and native key isolation; no finish or task removal")

if __name__ == "__main__":
    apply(sys.argv[1])
