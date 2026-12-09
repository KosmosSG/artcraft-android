package com.artcraft.designcraft.test;
public final class DcEdgeSwipePolicyTest {
    private static void check(boolean value, String name) {
        if (!value) throw new AssertionError(name);
    }
    public static void main(String[] args) {
        for (boolean left : new boolean[] {true, false}) {
            DcEdgeSwipePolicy p = new DcEdgeSwipePolicy(left);
            float x = left ? 1 : 999, sign = left ? 1 : -1;
            check(!p.finish(x + sign * 80, 500, 1), "no touch cannot commit");
            p.start(x, 500, true, 1); p.move(x + sign * 25, 504, 1);
            check(p.finish(x + sign * 70, 508, 1), "edge swipe");
            p.start(x, 500, true, 1); check(!p.finish(x+sign*5, 501, 1), "tap");
            p.start(x, 500, true, 1); check(!p.finish(x-sign*70, 501, 1), "outward");
            p.start(x, 500, true, 1); p.move(x+sign*5, 555, 1);
            check(!p.finish(x+sign*70, 555, 1), "vertical");
            p.start(x, 500, false, 1); check(!p.finish(x+sign*70, 500, 1), "pen/mouse");
            p.start(x, 500, true, 1); p.move(x+sign*25, 500, 2);
            check(!p.finish(x+sign*70, 500, 1), "multitouch");
            p.start(x, 500, true, 1); p.cancel();
            check(!p.finish(x+sign*70, 500, 1), "cancel");
            p.start(x, 500, true, 1); p.move(x+sign*70, 500, 1);
            check(!p.finish(x+sign*10, 500, 1), "reversed swipe");
            check(!p.finish(x+sign*70, 500, 1), "no duplicate commit");
        }
        System.out.println("PASS: both edge swipes; tap, outward, vertical, stylus, multitouch, cancellation and duplicate rejection");
    }
}
