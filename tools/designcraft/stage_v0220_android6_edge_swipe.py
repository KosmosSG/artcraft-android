#!/usr/bin/env python3
"""DesignCraft Build 11: bounded, touch-only edge swipe fallback."""
from pathlib import Path
import sys

def once(path, old, new):
    source = path.read_text()
    assert source.count(old) == 1, (str(path), old[:160], source.count(old))
    path.write_text(source.replace(old, new, 1))

def main(android):
    assert android.name == "designcraft-android" and android.parents[1].name == "designcraft"
    java, = (android / "java").rglob("DesignCraftActivity.java")
    policy = Path(__file__).with_name("DcEdgeSwipePolicy.java")
    (java.parent / policy.name).write_bytes(policy.read_bytes())
    once(java, '''            dcBackCallback = DcBackApi33.register(this);
        }''', '''            dcBackCallback = DcBackApi33.register(this);
        }
        // NativeActivity has a touch surface; two narrow View targets allow
        // confirmed gestures even if the OEM omits predictive Back progress.
        dcInstallEdgeSwipeFallback();''')
    once(java, "    private void dcBackgroundTask(boolean confirmedEdgeSwipe) {", """    private void dcInstallEdgeSwipeFallback() {
        // Each exclusion is only 160dp tall (Android limits exclusions per side).
        // Center the strips to avoid the top toolbar and bottom navigation area.
        dcAddEdgeSwipeTarget(true);
        dcAddEdgeSwipeTarget(false);
    }

    private void dcAddEdgeSwipeTarget(boolean left) {
        final float density = getResources().getDisplayMetrics().density;
        final int width = Math.max(1, Math.round(12f * density));
        final int height = Math.max(1, Math.round(160f * density));
        final android.view.View target = new android.view.View(this);
        target.setBackgroundColor(android.graphics.Color.TRANSPARENT);
        target.setFocusable(false);
        target.setImportantForAccessibility(android.view.View.IMPORTANT_FOR_ACCESSIBILITY_NO);
        final DcEdgeSwipePolicy policy = new DcEdgeSwipePolicy(left);
        target.setOnTouchListener((view, event) -> {
            final int action = event.getActionMasked();
            final int count = event.getPointerCount();
            if (action == android.view.MotionEvent.ACTION_DOWN) {
                final boolean finger = event.getToolType(0) == android.view.MotionEvent.TOOL_TYPE_FINGER
                    && event.isFromSource(android.view.InputDevice.SOURCE_TOUCHSCREEN);
                policy.start(event.getRawX() / density, event.getRawY() / density, finger, count);
                return finger;
            }
            if (action == android.view.MotionEvent.ACTION_CANCEL
                    || action == android.view.MotionEvent.ACTION_POINTER_DOWN
                    || action == android.view.MotionEvent.ACTION_POINTER_UP) {
                policy.cancel();
                return true;
            }
            if (action == android.view.MotionEvent.ACTION_MOVE) {
                policy.move(event.getRawX() / density, event.getRawY() / density, count);
                return true;
            }
            if (action == android.view.MotionEvent.ACTION_UP) {
                if (policy.finish(event.getRawX() / density, event.getRawY() / density, count)) {
                    android.util.Log.i("DesignCraftBack", "Confirmed app-owned touch edge: " + (left ? "LEFT" : "RIGHT"));
                    dcBackgroundTask(true);
                }
                return true;
            }
            return true;
        });
        if (android.os.Build.VERSION.SDK_INT >= 29) {
            target.addOnLayoutChangeListener((view, l, t, r, b, ol, ot, or, ob) ->
                view.setSystemGestureExclusionRects(java.util.Collections.singletonList(
                    new android.graphics.Rect(0, 0, view.getWidth(), view.getHeight()))));
        }
        final int gravity = android.view.Gravity.CENTER_VERTICAL
            | (left ? android.view.Gravity.LEFT : android.view.Gravity.RIGHT);
        addContentView(target, new android.widget.FrameLayout.LayoutParams(width, height, gravity));
    }

    private void dcBackgroundTask(boolean confirmedEdgeSwipe) {""")
    # OEM touch coordinates sometimes remain fixed through animation; a real
    # edge-start with valid touch Y and nonzero progress is sufficient.
    once(java, '''                    started = Float.isFinite(startX) && Float.isFinite(event.getTouchY())
                        && (edge == android.window.BackEvent.EDGE_LEFT || edge == android.window.BackEvent.EDGE_RIGHT);''', '''                    started = Float.isFinite(startX) && Float.isFinite(event.getTouchY())
                        && event.getTouchY() > 0f
                        && (edge == android.window.BackEvent.EDGE_LEFT || edge == android.window.BackEvent.EDGE_RIGHT);''')
    once(java, '''                    if (inward > 2f && event.getProgress() > 0f) moved = true;''', '''                    if ((inward > 2f && event.getProgress() > 0f)
                            || (event.getProgress() >= 0.12f && event.getTouchY() > 0f)) moved = true;''')
    s = java.read_text()
    assert s.count("moveTaskToBack(true)") == 1
    assert "if (!confirmedEdgeSwipe)" in s
    assert "dcBackgroundTask(false)" in s
    assert "dcBackgroundTask(swipe)" in s
    assert "dcBackgroundTask(true)" in s
    assert "dcHandleEscape(event)" in s
    print("PASS: bounded left/right touch edge fallback and predictive Back; ambiguous callbacks remain editor Escape")

if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve())
