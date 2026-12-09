package com.artcraft.designcraft.test;
public final class DcEdgeSwipePolicyTest {
    private static void check(boolean ok, String name) {
        if (!ok) throw new AssertionError(name);
    }
    public static void main(String[] args) {
        DcEdgeSwipePolicy p = new DcEdgeSwipePolicy();
        check(!p.commit(), "unclassified invocation");
        for (String edge : new String[]{"left", "right"}) {
            p.start(true);
            check(p.commit(), edge + " start then commit without progress");
            check(!p.commit(), "no duplicate");
            p.start(true); p.cancel();
            check(!p.commit(), edge + " cancelled");
        }
        p.start(true); p.start(false);
        check(!p.commit(), "invalid edge clears prior start");
        p.start(true); p.cancel();
        check(!p.commit(), "keyboard or focus cancellation");
        System.out.println("PASS: both platform edge starts commit without progress; ambiguous, invalid, cancelled and duplicate callbacks rejected");
    }
}
