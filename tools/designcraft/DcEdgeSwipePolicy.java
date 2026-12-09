package com.artcraft.designcraft.test;

/** Pure touch classification. No keyboard event can arm this recognizer. */
final class DcEdgeSwipePolicy {
    private final int direction;
    private boolean armed;
    private float startX, startY, maxVertical, peak;
    DcEdgeSwipePolicy(boolean left) { direction = left ? 1 : -1; }
    void start(float x, float y, boolean finger, int pointers) {
        armed = finger && pointers == 1 && Float.isFinite(x) && Float.isFinite(y);
        startX = x; startY = y; maxVertical = 0; peak = 0;
    }
    void cancel() { armed = false; }
    void move(float x, float y, int pointers) {
        if (!armed) return;
        if (pointers != 1 || !Float.isFinite(x) || !Float.isFinite(y)) { cancel(); return; }
        float inward = direction * (x - startX);
        maxVertical = Math.max(maxVertical, Math.abs(y - startY));
        peak = Math.max(peak, inward);
        if (inward < -12f || maxVertical > Math.max(30f, 0.8f * peak)) cancel();
    }
    boolean finish(float x, float y, int pointers) {
        move(x, y, pointers);
        float inward = direction * (x - startX);
        boolean commit = armed && inward >= 48f && inward >= 1.5f * maxVertical;
        cancel();
        return commit;
    }
}
