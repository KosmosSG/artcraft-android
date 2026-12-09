#!/usr/bin/env python3
"""Build 15: CADCraft-style system navigation, no app-owned edge interception."""
from pathlib import Path
import sys

def once(path, old, new):
    s = path.read_text()
    assert s.count(old) == 1, (str(path), old[:160], s.count(old))
    path.write_text(s.replace(old, new, 1))

def main(android):
    assert android.name == "designcraft-android" and android.parents[1].name == "designcraft"
    java, = (android / "java").rglob("DesignCraftActivity.java")
    policy = Path(__file__).with_name("DcEdgeSwipePolicy.java")
    (java.parent / policy.name).write_bytes(policy.read_bytes())
    # Both fullscreen routes must keep navigation visible, including focus refresh.
    once(java, "controller.hide(WindowInsets.Type.systemBars());",
         "controller.hide(WindowInsets.Type.statusBars());\n                controller.show(WindowInsets.Type.navigationBars());")
    once(java, "                            | View.SYSTEM_UI_FLAG_HIDE_NAVIGATION\n", "")
    shell = android / "src/lib.rs"
    once(shell,
         "0x0000_0100 | 0x0000_0002 | 0x0000_0004 | 0x0000_0200 | 0x0000_0400 | 0x0000_1000;",
         "0x0000_0100 | 0x0000_0004 | 0x0000_0200 | 0x0000_0400 | 0x0000_1000;")
    once(java, "    private Object dcBackCallback;",
         "    private Object dcBackCallback;\n    private final DcEdgeSwipePolicy dcEdgePolicy = new DcEdgeSwipePolicy();")
    once(java, '''                private boolean started;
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
                }''', '''                @Override public void onBackStarted(android.window.BackEvent event) {
                    int edge = event.getSwipeEdge();
                    activity.dcEdgePolicy.start(edge == android.window.BackEvent.EDGE_LEFT
                        || edge == android.window.BackEvent.EDGE_RIGHT);
                    android.util.Log.i("DesignCraftBack", "DC_SYSTEM_EDGE_STARTED edge=" + edge);
                }
                @Override public void onBackProgressed(android.window.BackEvent event) {
                    // MagicOS can omit progress callbacks; committed platform edge start is enough.
                }
                @Override public void onBackCancelled() {
                    activity.dcEdgePolicy.cancel();
                }
                @Override public void onBackInvoked() {
                    boolean swipe = activity.dcEdgePolicy.commit();
                    if (swipe) android.util.Log.i("DesignCraftBack", "DC_SYSTEM_EDGE_CONFIRMED");
                    activity.dcBackgroundTask(swipe);
                }''')
    # Reset on observed physical key input and focus loss; native Escape is
    # still intercepted before IME dispatch by the existing protected policy.
    once(java, "        if (event.getKeyCode() != KeyEvent.KEYCODE_ESCAPE && !keyboardBackFallback) return false;",
         "        if (event.getKeyCode() != KeyEvent.KEYCODE_ESCAPE && !keyboardBackFallback) return false;\n        dcEdgePolicy.cancel();")
    once(java, "        super.onWindowFocusChanged(hasFocus);",
         "        super.onWindowFocusChanged(hasFocus);\n        if (!hasFocus) dcEdgePolicy.cancel();")
    s = java.read_text()
    assert s.count("moveTaskToBack(true)") == 1
    assert "if (!confirmedEdgeSwipe)" in s and "dcBackgroundTask(false)" in s
    assert "dcBackgroundTask(swipe)" in s and "dcHandleEscape(event)" in s
    assert "setSystemGestureExclusionRects" not in s and "dcInstallEdgeSwipeFallback" not in s
    print("PASS: Java and Rust keep system navigation visible; confirmed left/right edge starts commit without progress; ESC and cancelled/unclassified Back remain protected")

if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve())
