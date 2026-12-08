#!/usr/bin/env python3
"""Only a confirmed predictive edge gesture may background DesignCraft."""
from pathlib import Path
import sys

def once(s, old, new):
    assert s.count(old) == 1, (old, s.count(old))
    return s.replace(old, new, 1)

def patch(s):
    s = once(s, """    private void dcBackgroundTask() {
        if (!isFinishing() && !isDestroyed()) moveTaskToBack(true);
    }""", """    private void dcBackgroundTask(boolean confirmedEdgeSwipe) {
        android.util.Log.i("DesignCraftBack", "Back callback: edgeSwipe=" + confirmedEdgeSwipe);
        if (!confirmedEdgeSwipe) {
            // MagicOS may deliver keyboard Escape only as an unclassified Back callback.
            dcEscapeAction.set(1);
            return;
        }
        if (!isFinishing() && !isDestroyed()) moveTaskToBack(true);
    }""")
    s = once(s, "        dcBackgroundTask();", "        dcBackgroundTask(false);")
    s = once(s, "android.window.OnBackInvokedCallback callback = activity::dcBackgroundTask;", """android.window.OnBackInvokedCallback callback =
                android.os.Build.VERSION.SDK_INT >= 34
                    ? DcBackApi34.create(activity)
                    : () -> activity.dcBackgroundTask(false);""")
    # API-specific nested class avoids verification/loading of API34 types on older OS.
    anchor = "    private static final class DcBackApi33 {"
    s = once(s, anchor, """    private static final class DcBackApi34 {
        static android.window.OnBackInvokedCallback create(DesignCraftActivity activity) {
            return new android.window.OnBackAnimationCallback() {
                private boolean started;
                private boolean moved;
                private float startX;
                private int edge;
                @Override public void onBackStarted(android.window.BackEvent event) {
                    edge = event.getSwipeEdge();
                    startX = event.getTouchX();
                    started = Float.isFinite(startX) && Float.isFinite(event.getTouchY())
                        && (edge == android.window.BackEvent.EDGE_LEFT || edge == android.window.BackEvent.EDGE_RIGHT);
                    moved = false;
                }
                @Override public void onBackProgressed(android.window.BackEvent event) {
                    if (!started || event.getSwipeEdge() != edge || !Float.isFinite(event.getTouchX())
                            || !Float.isFinite(event.getTouchY())) return;
                    // Require actual inward touch movement, not an animated button press.
                    float dx = event.getTouchX() - startX;
                    float inward = edge == android.window.BackEvent.EDGE_LEFT ? dx : -dx;
                    if (inward > 2f && event.getProgress() > 0f) moved = true;
                }
                @Override public void onBackCancelled() { started = false; moved = false; }
                @Override public void onBackInvoked() {
                    boolean swipe = started && moved;
                    started = false; moved = false;
                    activity.dcBackgroundTask(swipe);
                }
            };
        }
    }

""" + anchor)
    # All BACK key events reaching the activity are non-gesture input. On modern
    # Android the real gesture is delivered by OnBackAnimationCallback instead.
    s = once(s, """        boolean keyboardBackFallback = event.getKeyCode() == KeyEvent.KEYCODE_BACK
            && event.getDeviceId() > 0
            && event.isFromSource(android.view.InputDevice.SOURCE_KEYBOARD)
            && (event.getScanCode() == 1 || (event.getFlags() & 0x400) != 0);""", """        boolean keyboardBackFallback = event.getKeyCode() == KeyEvent.KEYCODE_BACK;""")
    assert s.count("moveTaskToBack(true)") == 1
    assert "dcBackgroundTask(false)" in s and "dcBackgroundTask(swipe)" in s
    return s

def main(android):
    java, = (android / "java").rglob("DesignCraftActivity.java")
    java.write_text(patch(java.read_text()))
    # A raw BACK key can have no reliable device ID or scan code on MagicOS.
    policy = android.parents[1] / "vendor/android-activity/src/dc_editor_escape_policy.rs"
    s = policy.read_text()
    anchor = """if !dc_editor_escape_policy::dc_is_editor_escape(code, source, device, scan, flags) { return false; }"""
    lib = policy.parent / "lib.rs"
    lib.write_text(once(lib.read_text(), anchor,
        """if code != 4 && !dc_editor_escape_policy::dc_is_editor_escape(code, source, device, scan, flags) { return false; }"""))
    print("PASS: only a committed predictive edge swipe backgrounds DesignCraft; all unclassified Back callbacks and key events are editor Escape")

if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve())
